"""Zimmer-Endpoints (Sprint 8.4).

CRUD:
    POST    /api/v1/rooms
    GET     /api/v1/rooms
    GET     /api/v1/rooms/{room_id}
    PATCH   /api/v1/rooms/{room_id}
    DELETE  /api/v1/rooms/{room_id}    — 409 wenn aktive Belegungen
"""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request, status
from sqlalchemy import Integer, cast, func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from heizung.auth.dependencies import require_admin, require_mitarbeiter, require_user
from heizung.db import get_session
from heizung.models.enums import RoomStatus
from heizung.models.event_log import EventLog
from heizung.models.occupancy import Occupancy
from heizung.models.room import Room
from heizung.models.room_type import RoomType
from heizung.models.user import User
from heizung.rules.tagesplan import TagesFenster, lade_fenster
from heizung.schemas.event_log import EventLogRead
from heizung.schemas.room import (
    BetriebszeitUpdate,
    RoomCreate,
    RoomOverrideBlockUpdate,
    RoomRead,
    RoomUpdate,
)
from heizung.schemas.room_history import (
    HistoryPunkt,
    HistoryZone,
    NachtBand,
    NachtFenster,
    RoomHistoryRead,
)
from heizung.schemas.tagesplan import (
    TagesplanFensterRead,
    TagesplanRead,
    TagesplanUpdate,
)
from heizung.services import (
    betriebszeit,
    child_lock,
    override_service,
    raumtyp_regel,
)
from heizung.services import boost as boost_service
from heizung.services import tagesplan as tagesplan_service
from heizung.services.business_audit_service import record_business_action
from heizung.services.event_log import (
    lies_soll_stand,
)
from heizung.services.exceptions import RoomHasHistory
from heizung.services.referenzzone import referenzzonen_pro_zimmer
from heizung.services.room_history import lade_verlauf
from heizung.services.zone_aggregates import (
    geraete_anzahl_pro_zimmer,
    latest_mean_temp_per_zone,
)

INT4_MAX = 2_147_483_647

RoomIdPath = Path(  # noqa: B008
    ...,
    gt=0,
    le=INT4_MAX,
    description="Zimmer-ID",
)

router = APIRouter(prefix="/rooms", tags=["rooms"])


async def _get_or_404(session: AsyncSession, room_id: int) -> Room:
    room = await session.get(Room, room_id)
    if room is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Zimmer {room_id} nicht gefunden",
        )
    return room


async def _als_read(session: AsyncSession, room: Room) -> RoomRead:
    """Ein Zimmer mit der Bereichs-Marke (Sprint 24d).

    Eine Abfrage auf den Raumtyp statt der Beziehung: ein Lazy-Load auf
    ``room.room_type`` endet unter asyncpg in ``MissingGreenlet``, und die
    Liste loest das ohnehin gebuendelt (§5.38).
    """
    buchbar = await session.scalar(
        select(RoomType.is_bookable).where(RoomType.id == room.room_type_id)
    )
    ist_bereich = buchbar is False
    # Die Betriebszeit nur fuer einen Bereich lesen: bei einem
    # Gaestezimmer waere dieselbe Zeile das Nacht-Fenster, und sie unter
    # dem Namen „Betriebszeit" auszuliefern hiesse, zwei Dinge gleich zu
    # nennen, die verschieden gemeint sind.
    zeit = (
        await betriebszeit.lade(session, room.id)
        if ist_bereich
        else betriebszeit.Betriebszeit(von=None, bis=None)
    )
    return RoomRead.model_validate(room).model_copy(
        update={
            "ist_allgemeinbereich": ist_bereich,
            "betriebszeit_von": zeit.von,
            "betriebszeit_bis": zeit.bis,
        }
    )


async def _ensure_room_type_exists(session: AsyncSession, room_type_id: int) -> None:
    rt = await session.get(RoomType, room_type_id)
    if rt is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"room_type_id={room_type_id} existiert nicht",
        )


@router.post(
    "",
    response_model=RoomRead,
    status_code=status.HTTP_201_CREATED,
    summary="Zimmer anlegen",
)
async def create_room(
    payload: RoomCreate,
    _admin: User = Depends(require_admin),  # noqa: B008
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> Room:
    await _ensure_room_type_exists(session, payload.room_type_id)
    room = Room(**payload.model_dump())
    session.add(room)
    try:
        await session.commit()
    except IntegrityError as e:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Zimmer-Nummer '{payload.number}' existiert bereits",
        ) from e
    await session.refresh(room)
    return room


@router.get(
    "",
    response_model=list[RoomRead],
    summary="Zimmer-Liste",
)
async def list_rooms(
    room_type_id: int | None = Query(default=None, gt=0),  # noqa: B008
    status_filter: RoomStatus | None = Query(default=None, alias="status"),  # noqa: B008
    floor: int | None = Query(default=None),  # noqa: B008
    limit: int = Query(default=100, ge=1, le=1000),  # noqa: B008
    offset: int = Query(default=0, ge=0),  # noqa: B008
    _user: User = Depends(require_user),  # noqa: B008
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> list[RoomRead]:
    stmt = select(Room)
    if room_type_id is not None:
        stmt = stmt.where(Room.room_type_id == room_type_id)
    if status_filter is not None:
        stmt = stmt.where(Room.status == status_filter)
    if floor is not None:
        stmt = stmt.where(Room.floor == floor)
    # Sortierung: primaer floor ASC (Etage 0 zuerst; Integer, kein String-
    # Vergleich), sekundaer number numerisch aufsteigend. number ist VARCHAR
    # ("101A" moeglich), daher numerischer Prefix via regexp statt String-Sort
    # (sonst "101" vor "99"). Nicht-numerische Nummern -> NULL -> NULLS LAST,
    # number als Tiebreak ("101" vor "101A"). floor NULL ebenfalls ans Ende.
    numeric_prefix = cast(
        func.nullif(func.regexp_replace(Room.number, "[^0-9].*$", ""), ""),
        Integer,
    )
    stmt = (
        stmt.order_by(
            Room.floor.asc().nullslast(),
            numeric_prefix.asc().nullslast(),
            Room.number.asc(),
        )
        .offset(offset)
        .limit(limit)
    )
    rooms = list((await session.execute(stmt)).scalars().all())

    # Sprint 14d (R-A/R-D): EIN Batch-Aggregat fuer den Override-Indikator,
    # KEIN per-room-Lookup (kein N+1 wie devices._build_device_read).
    # 02.11.2026: **eine** Abfrage fuer beide Fragen — „laeuft eine" und
    # „welche gilt". Die zweite braucht die Spalte seit der
    # Boost-Kennzeichnung mit Endzeit.
    uebersteuerungen = await override_service.stand_je_zimmer(session, [room.id for room in rooms])

    # Die Boost-Lage als Mengenzugriff: vier Abfragen fuer die ganze Seite
    # und nicht vier je Zimmer (§5.73). Der Stand von oben wird
    # mitgegeben, damit es bei **einer** ``manual_override``-Abfrage
    # bleibt (R-D).
    boostlagen = await boost_service.lage_je_zimmer(
        session,
        rooms,
        aktive={rid: eintrag.zimmerweite for rid, eintrag in uebersteuerungen.items()},
    )

    # Sprint 24d: welche Raumtypen Allgemeinbereiche sind — eine Abfrage
    # fuer die ganze Seite, nicht eine je Zeile.
    bereich_typen = await raumtyp_regel.nicht_buchbare_typ_ids(session)

    # Ist und Soll der Referenzzone (15.10.2026). Drei Aggregate fuer die
    # ganze Seite, keine Abfrage je Zimmer — dieselbe Regel wie oben.
    room_ids = [room.id for room in rooms]
    referenzzonen = await referenzzonen_pro_zimmer(session, room_ids)
    ist_pro_zone = await latest_mean_temp_per_zone(session, referenzzonen.values())
    # Befund des Betreibers, 31.10.2026: der Soll der **Referenzzone**, nicht
    # der des Zimmers. Begruendung in ``_mit_ist_und_soll``.
    soll_stand = await lies_soll_stand(session, room_ids)
    geraete = await geraete_anzahl_pro_zimmer(session, room_ids)

    def _mit_ist_und_soll(room: Room) -> RoomRead:
        zone_id = referenzzonen.get(room.id)
        # Zimmer ohne Referenzzone: kein Ist. Der Soll bleibt trotzdem, er
        # haengt am Zimmer und nicht an der Zone — die Oberflaeche zeigt dann
        # „–" nur in der Ist-Spalte.
        zonen_ist = ist_pro_zone.get(zone_id) if zone_id is not None else None
        ist = zonen_ist.mittel if zonen_ist is not None else None
        # **Ist und Soll muessen dieselbe Zone meinen** (Befund des
        # Betreibers aus dem Rad-Test, 31.10.2026). Das Ist war seit dem
        # 15.10. das der Referenzzone, der Soll der des **Zimmers** — und
        # bei einer Zonen-Uebersteuerung sind das verschiedene Zahlen. In
        # Zimmer 107 stand „Soll 21,0 °C" neben einer aktiven
        # Uebersteuerung auf 23; die Spalte sprach vom Zimmer, die
        # daneben von der Zone, und niemand konnte das sehen.
        #
        # Der Rueckfall auf den Zimmerwert bleibt fuer zwei Faelle: ein
        # Zimmer ohne Referenzzone (dann gibt es keinen Zonenwert, der
        # gemeint sein koennte) und die erste Minute nach einem Deploy,
        # bevor der Engine-Lauf den Zonenwert geschrieben hat.
        #
        # **Seit dem 15.11.2026 ueber ``SollStand.fuer``** — derselbe
        # Helfer, den der Relais-Regler benutzt. Der Rueckfall ist
        # unveraendert, er steht jetzt an einer Stelle statt an drei.
        soll = soll_stand.fuer(room.id, zone_id)
        return RoomRead.model_validate(room).model_copy(
            update={
                "has_active_override": (
                    stand.aktiv if (stand := uebersteuerungen.get(room.id)) else False
                ),
                "uebersteuerung_quelle": (
                    stand.zimmerweite.source if stand and stand.zimmerweite else None
                ),
                "uebersteuerung_ende": (
                    stand.zimmerweite.expires_at if stand and stand.zimmerweite else None
                ),
                "boost_moeglich": lage.moeglich if (lage := boostlagen.get(room.id)) else False,
                "boost_grund": lage.grund if lage else None,
                "boost_hinweis": lage.hinweis if lage else None,
                "boost_ende": lage.ende if lage else None,
                "reference_zone_id": zone_id,
                "mean_temperature_c": ist,
                "engine_setpoint_c": soll,
                "ist_allgemeinbereich": room.room_type_id in bereich_typen,
                "geraete_anzahl": geraete.get(room.id, 0),
            }
        )

    return [_mit_ist_und_soll(room) for room in rooms]


@router.get(
    "/{room_id}",
    response_model=RoomRead,
    summary="Einzelnes Zimmer",
)
async def get_room(
    room_id: int = RoomIdPath,
    _user: User = Depends(require_user),  # noqa: B008
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> RoomRead:
    return await _als_read(session, await _get_or_404(session, room_id))


@router.patch(
    "/{room_id}",
    response_model=RoomRead,
    summary="Zimmer partiell aktualisieren",
)
async def update_room(
    request: Request,
    payload: RoomUpdate,
    room_id: int = RoomIdPath,
    user: User = Depends(require_admin),  # noqa: B008
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> Room:
    room = await _get_or_404(session, room_id)
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Mindestens ein Feld zur Aktualisierung erforderlich",
        )
    if "room_type_id" in updates:
        await _ensure_room_type_exists(session, updates["room_type_id"])
    # Sprint 14e T4 (R4): Audit nur fuer ``room_type_id`` — Engine-Wirkung via
    # RuleConfig-Scope (engine.py:856) macht den Wechsel zur fachlich
    # heizverhaltens-relevanten Aktion. Andere PATCH-Felder (number,
    # display_name, floor, orientation, status, notes) bleiben Audit-frei
    # (bewusste 14e-Scope-Eingrenzung, Phase-0 R4).
    old_room_type_id = room.room_type_id
    room_type_changed = "room_type_id" in updates and updates["room_type_id"] != old_room_type_id
    for field, value in updates.items():
        setattr(room, field, value)
    if room_type_changed:
        await record_business_action(
            session,
            user_id=user.id,
            action="ROOM_TYPE_CHANGED",
            target_type="room",
            target_id=room_id,
            old_value={"room_type_id": old_room_type_id},
            new_value={
                "room_type_id": updates["room_type_id"],
                # Engine-Wirkungs-Hinweis: naechster Tick (~60s) zieht die
                # RuleConfigs des neuen room_type.
                "engine_effect": "rule_config_scope_room_type",
            },
            request_ip=request.client.host if request.client else None,
        )
    try:
        await session.commit()
    except IntegrityError as e:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Eindeutigkeitsverletzung (Nummer?)",
        ) from e
    await session.refresh(room)
    return room


@router.patch(
    "/{room_id}/betriebszeit",
    response_model=RoomRead,
    summary="Betriebszeit eines Allgemeinbereichs setzen (Admin, mit Audit)",
)
async def set_betriebszeit(
    payload: BetriebszeitUpdate,
    room_id: int = RoomIdPath,
    admin: User = Depends(require_admin),  # noqa: B008
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> RoomRead:
    """Setzt oder loescht die Betriebszeit — nur bei einem Bereich.

    **Warum der Endpunkt auf einen nicht buchbaren Raumtyp besteht.**
    Intern sind es die Grenzen des Nacht-Fensters. An einem Gaestezimmer
    wuerde dieselbe Eingabe die Nachtabsenkung dieses Zimmers umstellen —
    unter einem Namen, der etwas anderes sagt. Das waere ein Schalter, der
    etwas anderes tut, als auf ihm steht.

    ``require_admin``, weil die Betriebszeit zu den Stammdaten gehoert
    (dieselbe Rolle wie Zimmer, Raumtypen und Heizzonen; `rechte.ts`
    spiegelt das als ``darfStammdatenAendern``).
    """
    room = await _get_or_404(session, room_id)
    await _verlange_allgemeinbereich(
        session,
        room,
        hinweis=(
            "Betriebszeiten gibt es nur fuer Allgemeinbereiche "
            "(Raumtyp nicht buchbar). Ein Gaestezimmer folgt dem "
            "Nachtfenster seines Raumtyps."
        ),
    )

    try:
        von = betriebszeit.parse_uhrzeit(payload.von) if payload.von is not None else None
        bis = betriebszeit.parse_uhrzeit(payload.bis) if payload.bis is not None else None
        vorher = await betriebszeit.lade(session, room_id)
        neu = await betriebszeit.setze(session, room_id, von=von, bis=bis)
    except betriebszeit.BetriebszeitError as e:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(e)) from e

    await record_business_action(
        session,
        user_id=admin.id,
        action="ROOM_OPERATING_HOURS_SET",
        target_type="room",
        target_id=room_id,
        old_value={
            "von": vorher.von.isoformat() if vorher.von else None,
            "bis": vorher.bis.isoformat() if vorher.bis else None,
        },
        new_value={
            "von": neu.von.isoformat() if neu.von else None,
            "bis": neu.bis.isoformat() if neu.bis else None,
        },
    )
    await session.commit()
    await session.refresh(room)
    return await _als_read(session, room)


# ---------------------------------------------------------------------------
# Tagesplan (21.11.2026)
# ---------------------------------------------------------------------------


async def _verlange_allgemeinbereich(session: AsyncSession, room: Room, *, hinweis: str) -> None:
    """422, wenn das Zimmer ein Gaestezimmer ist.

    **Eine Stelle entscheidet, was ein Bereich ist** (§5.53): die Spalte
    ``room_type.is_bookable``. Zwei Endpunkte haengen daran, und sie sollen
    nicht eines Tages verschiedener Meinung sein — nur der **Hinweis**
    unterscheidet sich, weil er sagt, was gerade abgelehnt wurde.

    ``is not False`` und nicht ``is True``, wortgleich mit dem
    Betriebszeit-Endpunkt: ``scalar`` liefert ``None``, wenn die Abfrage
    keine Zeile findet. Heute ist dieser Fall **nicht erreichbar** —
    ``room.room_type_id`` ist ``NOT NULL`` und zeigt per Fremdschluessel auf
    eine vorhandene Zeile. Die Form bleibt trotzdem, weil sie im Zweifel
    **ablehnt**; ``is True`` wuerde bei einem fehlenden Raumtyp durchlassen.
    """
    buchbar = await session.scalar(
        select(RoomType.is_bookable).where(RoomType.id == room.room_type_id)
    )
    if buchbar is not False:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=hinweis)


def _als_tagesplan(room_id: int, fenster: list[TagesFenster]) -> TagesplanRead:
    """Die Fenster in der Form der Antwort — Uhrzeiten als ``HH:MM``."""
    return TagesplanRead(
        room_id=room_id,
        fenster=[
            TagesplanFensterRead(
                id=f.id,
                von=f.von_text,
                bis=f.bis_text,
                temperatur=f.temperatur,
            )
            for f in fenster
        ],
    )


@router.get(
    "/{room_id}/tagesplan",
    response_model=TagesplanRead,
    summary="Tagesplan eines Allgemeinbereichs lesen (21.11.2026)",
)
async def get_tagesplan(
    room_id: int = RoomIdPath,
    _user: User = Depends(require_user),  # noqa: B008
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> TagesplanRead:
    """Die Zeitfenster dieses Zimmers, nach Beginn geordnet.

    **Ein Gaestezimmer wird hier nicht abgewiesen**, anders als beim
    Schreiben: es hat keinen Plan, und „keiner" ist eine Antwort und kein
    Fehler. Die Oberflaeche fragt den Plan auf jeder Zimmerseite ab; eine
    422 waere dort ein roter Kasten fuer einen Normalfall.
    """
    await _get_or_404(session, room_id)
    return _als_tagesplan(room_id, await lade_fenster(session, room_id))


@router.put(
    "/{room_id}/tagesplan",
    response_model=TagesplanRead,
    summary="Tagesplan eines Allgemeinbereichs setzen (Admin, mit Audit)",
)
async def set_tagesplan(
    payload: TagesplanUpdate,
    room_id: int = RoomIdPath,
    admin: User = Depends(require_admin),  # noqa: B008
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> TagesplanRead:
    """Ersetzt den Plan durch die geschickte Liste. Leere Liste = kein Plan.

    **Nur fuer Allgemeinbereiche.** Technisch koennte die Tabelle an jedem
    Zimmer haengen, und die Engine liest sie auch dort (``layer_temporal``).
    Die Schranke steht hier, weil ein Tagesplan an einem Gaestezimmer eine
    Aussage ueber den Gast waere: dort bestimmt nicht die Uhr, sondern die
    Belegung und das Rad an der Wand. Wer es doch braucht, braucht vorher
    eine Entscheidung und keinen Endpunkt, der es stillschweigend zulaesst.

    **``require_admin``** wie bei der Betriebszeit: der Plan setzt den
    Sollwert eines ganzen Bereichs und gehoert damit zu den Stammdaten.

    Die Ueberschneidungspruefung hat Pydantic schon gemacht
    (``TagesplanUpdate``). Die ``EXCLUDE``-Bedingung der Tabelle faengt,
    was zwei gleichzeitige Anfragen daraus machen koennten — deshalb der
    ``IntegrityError``-Zweig: er ist kein toter Code, sondern der Fall, in
    dem zwei Admins im selben Augenblick speichern.
    """
    room = await _get_or_404(session, room_id)
    await _verlange_allgemeinbereich(
        session,
        room,
        hinweis=(
            "Einen Tagesplan gibt es nur fuer Allgemeinbereiche (Raumtyp "
            "nicht buchbar). Ein Gaestezimmer folgt seiner Belegung und "
            "dem Nachtfenster seines Raumtyps."
        ),
    )

    vorher = await lade_fenster(session, room_id)
    try:
        neu = await tagesplan_service.ersetze(
            session,
            room_id,
            [
                tagesplan_service.NeuesFenster(
                    von_minute=f.von_minute,
                    bis_minute=f.bis_minute,
                    temperatur=f.temperatur,
                )
                for f in payload.fenster
            ],
        )
    except IntegrityError as e:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Der Plan konnte nicht gespeichert werden — zwei Fenster "
                "ueberschneiden sich. Laden Sie die Seite neu: vermutlich "
                "hat jemand anderes gerade gespeichert."
            ),
        ) from e

    await record_business_action(
        session,
        user_id=admin.id,
        action="ROOM_DAY_PLAN_SET",
        target_type="room",
        target_id=room_id,
        old_value={"fenster": tagesplan_service.als_audit_wert(vorher)},
        new_value={"fenster": tagesplan_service.als_audit_wert(neu)},
    )
    await session.commit()
    return _als_tagesplan(room_id, neu)


@router.patch(
    "/{room_id}/override-block-state",
    response_model=RoomRead,
    summary="Uebersteuerungs-Sperre togglen (Sprint 12c, AE-58)",
)
async def set_override_block_state(
    request: Request,
    payload: RoomOverrideBlockUpdate,
    room_id: int = RoomIdPath,
    user: User = Depends(require_mitarbeiter),  # noqa: B008
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> Room:
    """Setzt ``room.guest_override_blocked`` auf den Ziel-Wert.

    Sprint 12c (AE-58): Toggle-On (False -> True) revoked **alle** aktiven
    Overrides des Raums (source-agnostic) via
    ``override_service.revoke_all_active_overrides`` mit
    ``reason="room_override_blocked"``. Toggle-Off (True -> False) laesst
    die Override-Tabelle unangetastet — bestehende Overrides bleiben
    revoked, neue koennen wieder angelegt werden.

    Idempotenz (§S2): wenn ``old == new``, kein Audit, kein Revoke, 200
    mit aktuellem Room-Stand.

    Audit: BusinessAudit-Action ``ROOM_OVERRIDE_BLOCK_TOGGLED`` mit
    ``new_value.revoked_overrides_count``. Override-IDs werden NICHT im
    Audit gefuehrt — rekonstruierbar via
    ``revoked_reason='room_override_blocked'``-Filter auf
    ``manual_override``.

    Begriffstrennung: ``guest_override_blocked`` ist **nicht** identisch
    mit ``RoomStatus.BLOCKED`` (das ist „Zimmer aus Engine genommen").
    Hier laeuft die Engine normal, nur die Override-Eingabe ist gesperrt.

    **Sprint 23 T4-A: ``bis_checkout``.** Mit ``true`` endet die Sperre
    beim Uebergang OCCUPIED -> VACANT von selbst
    (``services/gast_sperre``). Das ist der Regelfall fuer einen Gast, der
    die Einstellung verstellt: eine dauerhafte Sperre, die niemand
    zuruecknimmt, hinterlaesst dem **naechsten** Gast ein Rad, das nichts
    bewirkt — und an der Rezeption keine Erklaerung dafuer.

    Der Standard bleibt ``false`` und damit das bisherige Verhalten. Zwei
    Faelle werden mit 422 abgewiesen: ``bis_checkout`` ohne ``blocked``,
    und ``bis_checkout`` fuer einen Allgemeinbereich (der hat keine
    Abreise, die Sperre wuerde nie enden). Begruendungen stehen im Code
    daneben.
    """
    room = await _get_or_404(session, room_id)

    # Sprint 23 T4-A: zwei Abweisungen, bevor irgendetwas geschrieben wird.
    #
    # 1. ``bis_checkout`` ohne ``blocked`` ist kein Zustand. Es waere eine
    #    Sperre, die endet, ohne begonnen zu haben — und sie wuerde beim
    #    naechsten Setzen eine Absicht vorspiegeln, die niemand geaeussert
    #    hat.
    if payload.bis_checkout and not payload.blocked:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                '„Bis Check-out" setzt eine Sperre voraus. Entweder sperren '
                "und bis Check-out, oder aufheben."
            ),
        )

    # 2. Ein Allgemeinbereich hat keinen Check-out. ``sync_room_status``
    #    laesst den Status eines nicht buchbaren Raumtyps stehen (Sprint
    #    24d), der Uebergang OCCUPIED -> VACANT tritt dort nie ein — eine
    #    Sperre „bis Check-out" wuerde also **nie** enden. Dass der
    #    Loese-Dienst sie nie zu sehen bekaeme, ist kein Ersatz fuer diese
    #    Abweisung, sondern der Grund dafuer: ein Versprechen, das niemand
    #    einloest, darf nicht annehmbar sein (Paragraph 5.77).
    if payload.bis_checkout:
        buchbar = await session.scalar(
            select(RoomType.is_bookable).where(RoomType.id == room.room_type_id)
        )
        if buchbar is False:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=(
                    "Ein Allgemeinbereich hat keine Abreise — eine Sperre „bis "
                    'Check-out" wuerde dort nie enden. Hier gilt nur die '
                    "dauerhafte Sperre."
                ),
            )

    old_blocked = room.guest_override_blocked
    old_bis_checkout = room.guest_block_bis_checkout
    # Idempotenz (Paragraph S2) vergleicht **beide** Felder. Vorher stand
    # hier nur ``blocked``; damit haette ein Wechsel von „dauerhaft" auf
    # „bis Check-out" nichts getan und 200 gemeldet.
    if old_blocked == payload.blocked and old_bis_checkout == payload.bis_checkout:
        return room

    revoked_count = 0
    # Widerrufen wird beim **Beginn** der Sperre, nicht bei jeder
    # Aenderung: wer von „dauerhaft" auf „bis Check-out" umstellt, hat
    # schon gesperrt, und ein zweiter Widerruf traefe nichts.
    if payload.blocked and not old_blocked:
        revoked_count = await override_service.revoke_all_active_overrides(
            session,
            room_id=room_id,
            reason=override_service.REVOKE_REASON_ROOM_BLOCKED,
        )

    room.guest_override_blocked = payload.blocked
    # Beim Aufheben faellt die Absicht mit — sonst stuende sie beim
    # naechsten Setzen noch da (dieselbe Regel wie im Loese-Dienst).
    room.guest_block_bis_checkout = payload.bis_checkout if payload.blocked else False

    # Sprint 23 T4-B: der Funkbefehl. Bis hierher war die Sperre eine
    # Entscheidung **im System** — sie verhindert die Eingabe, aber das Rad
    # am Heizkoerper liess sich weiter drehen. Der Rad-Test von Zimmer 107
    # hat genau das gezeigt: ``childLock: false`` im Frame von 11:49,
    # waehrend die Sperre stand.
    #
    # Gesendet wird nur, wenn sich der gewollte Zustand aendert — ein
    # Wechsel von „dauerhaft" auf „bis Check-out" laesst das Rad gesperrt
    # und schickt nichts (Paragraph 0 S4).
    befehle = await child_lock.sende_bei_aenderung(
        session,
        room_id=room_id,
        sperre_vorher=old_blocked,
        sperre_nachher=payload.blocked,
    )

    await record_business_action(
        session,
        user_id=user.id,
        action="ROOM_OVERRIDE_BLOCK_TOGGLED",
        target_type="room",
        target_id=room_id,
        old_value={"blocked": old_blocked, "bis_checkout": old_bis_checkout},
        new_value={
            "blocked": payload.blocked,
            "bis_checkout": room.guest_block_bis_checkout,
            "revoked_overrides_count": revoked_count,
            # Was an die Geraete ging. Eine leere Liste heisst „nichts zu
            # tun" — bei einem Wechsel der Form oder bei einem Zimmer, in
            # dem nur Fuehler haengen. Das muss von „Befehl gescheitert"
            # unterscheidbar bleiben, und dafuer steht der Fehler drin.
            "kindersicherung": child_lock.fuer_audit(befehle),
        },
        request_ip=request.client.host if request.client else None,
    )
    await session.commit()
    await session.refresh(room)
    return room


@router.get(
    "/{room_id}/engine-trace",
    response_model=list[EventLogRead],
    summary="Engine-Pipeline-Trace fuer einen Raum (Sprint 9.5)",
)
async def engine_trace(
    room_id: int = RoomIdPath,
    limit: int = Query(default=50, ge=1, le=500),  # noqa: B008
    _user: User = Depends(require_user),  # noqa: B008
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> list[EventLog]:
    """Liest die letzten N event_log-Eintraege fuer einen Raum.

    Sortierung: neueste zuerst. Im Frontend (Sprint 9.10) gruppiert das
    Engine-Decision-Panel die Eintraege per ``evaluation_id`` zu einem
    Layer-Trace pro Engine-Run.
    """
    await _get_or_404(session, room_id)
    stmt = (
        select(EventLog)
        .where(EventLog.room_id == room_id)
        .order_by(EventLog.time.desc())
        .limit(limit)
    )
    return list((await session.execute(stmt)).scalars().all())


@router.get(
    "/{room_id}/history",
    response_model=RoomHistoryRead,
    summary="Verlauf eines Zimmers je Heizzone (Sprint 21 A1)",
)
async def room_history(
    room_id: int = RoomIdPath,
    bereich: Literal["24h", "7d"] = Query(default="24h", alias="range"),  # noqa: B008
    _user: User = Depends(require_user),  # noqa: B008
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> RoomHistoryRead:
    """Ist-Temperatur und Sollwert je Heizzone, serverseitig zusammengefasst.

    ``range=24h`` liefert Zehn-Minuten-Eimer (144 Punkte je Zone),
    ``range=7d`` Stunden-Eimer (168). Die Zusammenfassung liegt hier und
    nicht im Diagramm: eine Woche rohe Messwerte sind bei vier Geraeten
    rund 4000 Zeilen je Zimmer.

    Die Antwort traegt ``range_from``/``range_to`` (UTC, halboffen),
    ``timezone`` und das aufgeloeste ``night_window`` in Ortszeit mit — die
    Oberflaeche rechnet nichts davon selbst nach. Das Nachtfenster kommt
    durch dieselbe Kette wie bei der Engine (``rules/config_resolve``),
    sonst zeichnete die Anzeige ein Band, nach dem gar nicht geregelt wird.

    Belegungs-Baender holt die Oberflaeche aus
    ``GET /occupancies?room_id=&from=&to=`` — der Endpunkt existiert, und
    ein zweiter Weg zu denselben Zeilen waere eine zweite Wahrheit fuer
    nichts.
    """
    room = await _get_or_404(session, room_id)
    verlauf = await lade_verlauf(session, room=room, bereich=bereich)
    fenster = (
        NachtFenster(start=verlauf.night_start, end=verlauf.night_end)
        if verlauf.night_start is not None and verlauf.night_end is not None
        else None
    )
    return RoomHistoryRead(
        room_id=verlauf.room_id,
        range=verlauf.bereich,
        bucket_minutes=verlauf.bucket_minutes,
        range_from=verlauf.von,
        range_to=verlauf.bis,
        timezone=verlauf.timezone,
        night_window=fenster,
        night_bands=[NachtBand(start=b.start, end=b.end) for b in verlauf.night_bands],
        zones=[
            HistoryZone(
                zone_id=z.zone_id,
                name=z.name,
                kind=z.kind,
                points=[
                    HistoryPunkt(t=pt.t, temperature=pt.temperature, setpoint=pt.setpoint)
                    for pt in z.points
                ],
            )
            for z in verlauf.zones
        ],
    )


#: Die Tabellen, die an ``room.id`` mit ``ON DELETE CASCADE`` haengen.
#:
#: **Diese Liste ist der S3-Punkt vom 27.11.2026.** Ein Zimmer zu loeschen
#: nimmt seinen **ganzen Engine-Trace** mit — und zwar lautlos: die
#: Datenbank fuehrt den Cascade aus, niemand schreibt etwas darueber, und
#: hinterher ist die Frage „warum war das Zimmer kalt" fuer alle
#: vergangenen Tage nicht mehr beantwortbar. Paragraph 0 S3 verlangt, dass
#: jede Sollwert-Entscheidung im Trace steht; eine Loeschung, die den
#: Trace entfernt, ohne sich selbst zu protokollieren, ist der Weg daran
#: vorbei.
#:
#: Gegen den stillen Verlust steht seit dem 27.11.2026 die
#: Audit-Zeile unten: **was** verloren geht, mit **Zahlen**, **vor** dem
#: Loeschen und in derselben Transaktion. ``business_audit`` haengt
#: ausdruecklich **nicht** an ``room`` — die Zeile ueberlebt also das
#: Zimmer, dessen Loeschung sie beschreibt.
#:
#: **Was sie nicht ist: eine Sperre.** Ob ein Zimmer mit Trace ueberhaupt
#: loeschbar bleiben soll, ist eine Entscheidung des Betreibers und keine
#: Entscheidung dieses PR. Die beiden Wege dorthin — 409 im Endpunkt oder
#: ``ON DELETE RESTRICT`` in einer Migration — stehen im Statuseintrag;
#: der zweite waere eine **nicht additive** Migration (AE-77).
CASCADE_TABELLEN: tuple[str, ...] = (
    "event_log",
    "heating_zone",
    "manual_override",
    "occupancy",
    "rule_config",
    "scenario_assignment",
    "tagesplan_fenster",
)

#: Die Teilmenge, die **Verlauf** ist und nicht Einrichtung — und damit
#: die Sperre ausloest (Entscheidung des Betreibers vom 27.11.2026).
#:
#: Die Trennung ist der ganze Punkt dieser Liste: ``heating_zone``,
#: ``rule_config``, ``scenario_assignment`` und ``tagesplan_fenster``
#: beschreiben, **wie** das Zimmer eingerichtet ist. Das darf mit dem
#: Zimmer verschwinden; es ist wiederherstellbar, und jedes Zimmer hat
#: davon etwas — eine Sperre darauf waere eine Sperre auf alles.
#:
#: Diese drei beschreiben, **was passiert ist**:
#:
#: * ``event_log`` — der Engine-Trace. Jede Sollwert-Entscheidung mit
#:   Schicht, Grund und Zeitstempel (Paragraph 0 S3).
#: * ``occupancy`` — wer wann im Zimmer war. Grundlage jeder
#:   nachtraeglichen Frage zur Abrechnung.
#: * ``manual_override`` — jeder Eingriff am Drehrad und aus der
#:   Oberflaeche. Der Trace verweist darauf.
#:
#: **Folge, und sie ist gewollt:** ein Zimmer, das einen Tag im Betrieb
#: war, ist ueber die Oberflaeche nicht mehr loeschbar — der Regler
#: schreibt jede Minute eine Trace-Zeile. Der Weg fuer ein versehentlich
#: angelegtes Zimmer steht im RUNBOOK (Paragraph 10bk): Verlauf sichern,
#: Verlauf loeschen, dann das Zimmer.
VERLAUF_TABELLEN: tuple[str, ...] = (
    "event_log",
    "occupancy",
    "manual_override",
)

#: Lesbare Namen fuer die Meldung. Ein Administrator liest „event_log"
#: nicht als „Verlauf der Steuerung".
VERLAUF_KLARTEXT: dict[str, str] = {
    "event_log": "Verlaufszeilen der Steuerung",
    "occupancy": "Belegungen",
    "manual_override": "Uebersteuerungen",
}


async def _was_mitgeht(session: AsyncSession, room_id: int) -> dict[str, int]:
    """Zaehlt je Tabelle die Zeilen, die der Cascade mitnimmt.

    **Vor** dem Loeschen, denn danach gibt es nichts mehr zu zaehlen. Die
    Namen stehen in ``CASCADE_TABELLEN`` und nicht in der Abfrage, damit
    eine neue Tabelle mit ``room_id`` an **einer** Stelle nachzutragen
    ist.
    """
    zahlen: dict[str, int] = {}
    for tabelle in CASCADE_TABELLEN:
        # Tabellennamen kommen aus der Modulkonstante, nicht aus der
        # Anfrage — gebunden wird die Zimmer-Kennung.
        anzahl = await session.scalar(
            text(f"SELECT count(*) FROM {tabelle} WHERE room_id = :r"),  # noqa: S608
            {"r": room_id},
        )
        zahlen[tabelle] = int(anzahl or 0)
    return zahlen


@router.delete(
    "/{room_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Zimmer loeschen (nur ohne aktive Belegungen)",
)
async def delete_room(
    room_id: int = RoomIdPath,
    _admin: User = Depends(require_admin),  # noqa: B008
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> None:
    """Loescht ein Zimmer — und nur, wenn es keinen Verlauf hat.

    **Zwei Schranken.** Die aeltere ist die aktive Belegung. Die zweite,
    seit dem 27.11.2026: ein Zimmer mit Verlaufsdaten wird **nicht**
    geloescht, sondern mit 409 und ``ROOM_HAS_HISTORY`` abgewiesen. Was
    als Verlauf gilt, steht in ``VERLAUF_TABELLEN`` — und warum die
    Einrichtung nicht dazugehoert, steht dort auch.

    Die Audit-Zeile ``ROOM_DELETED`` bleibt. **Ihr schlimmster Fall ist
    damit unerreichbar geworden**, und das ist der Zweck der Sperre: sie
    hielt fest, dass vierzehntausend Trace-Zeilen verschwinden, und jetzt
    verschwinden sie nicht mehr. Was sie weiter festhaelt, ist die
    Einrichtung — Zonen, Regeln, Zuordnungen.
    """
    room = await _get_or_404(session, room_id)

    active_occupancies = await session.scalar(
        select(func.count())
        .select_from(Occupancy)
        .where(Occupancy.room_id == room_id, Occupancy.is_active.is_(True))
    )
    if active_occupancies and active_occupancies > 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(f"Zimmer hat {active_occupancies} aktive Belegung(en). Zuerst stornieren."),
        )

    # **Die Zahlen werden einmal geholt und zweimal benutzt** — fuer die
    # Sperre und, falls sie nicht greift, fuer die Audit-Zeile. Zweimal
    # zu zaehlen waere nicht nur teurer, sondern eine zweite Wahrheit:
    # zwischen den beiden Abfragen koennte eine Zeile dazukommen, und
    # dann sperrte die eine, waehrend die andere etwas anderes
    # protokolliert (Paragraph 5.53).
    mitgeht = await _was_mitgeht(session, room_id)
    verlauf = {t: n for t in VERLAUF_TABELLEN if (n := mitgeht[t]) > 0}
    if verlauf:
        raise RoomHasHistory(
            f"Zimmer {room.number} hat Verlaufsdaten und wird deshalb nicht geloescht: "
            + ", ".join(
                f"{anzahl} {VERLAUF_KLARTEXT[tabelle]}"
                for tabelle, anzahl in sorted(verlauf.items())
            )
            + ". Diese Daten haengen am Zimmer und wuerden mit ihm verschwinden."
        )

    await record_business_action(
        session,
        user_id=_admin.id,
        action="ROOM_DELETED",
        target_type="room",
        target_id=room_id,
        old_value={
            "number": room.number,
            "room_type_id": room.room_type_id,
            # Die Zahlen sind der Punkt: ohne sie sagt die Zeile „ein
            # Zimmer wurde geloescht" und nicht „die Zonen und zwei
            # Regelsaetze sind weg". Seit der Sperre oben koennen hier
            # keine Verlaufszeilen mehr stehen — die Zeile bleibt
            # trotzdem vollstaendig, damit sie auch dann noch stimmt,
            # wenn die Sperre eines Tages anders gezogen wird.
            "mit_geloescht": mitgeht,
        },
        # ``{"deleted": True}`` und nicht ``None``, wie ``users.py`` beim
        # Loeschen eines Benutzers. Der Unterschied ist nicht kosmetisch:
        # ``new_value`` ist ``JSONB NOT NULL``, und SQLAlchemy schreibt
        # Python-``None`` dort als **JSON-null** (``JSON.none_as_null`` ist
        # standardmaessig ``False``). Die Zeile entsteht also — sie sagt
        # aber nichts, und die Annotation ``BusinessAudit.new_value``
        # schliesst ``None`` aus. Ein Wert, der die Annotation erfuellt und
        # den Vorgang nennt, loest beides an der einzigen Stelle, an der es
        # auftrat (Paragraph 5.53: nicht zwei Schreibweisen fuer denselben
        # Vorgang).
        new_value={"deleted": True},
    )

    await session.delete(room)
    await session.commit()

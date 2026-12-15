"""Devices-Endpoints.

CRUD (Sprint 6.10):
    POST   /api/v1/devices
    GET    /api/v1/devices
    GET    /api/v1/devices/{device_id}
    PATCH  /api/v1/devices/{device_id}

Zeitreihen (Sprint 5.8):
    GET    /api/v1/devices/{device_id}/sensor-readings

Geraete-Zone-Zuordnung (Sprint 9.11a):
    PUT    /api/v1/devices/{device_id}/heating-zone
    DELETE /api/v1/devices/{device_id}/heating-zone
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from heizung.auth.dependencies import require_admin, require_user
from heizung.db import get_session
from heizung.models.business_audit import BusinessAudit
from heizung.models.device import Device
from heizung.models.heating_zone import HeatingZone
from heizung.models.sensor_reading import SensorReading
from heizung.models.user import User
from heizung.rules.constants import WINDOW_STALE_THRESHOLD_MIN
from heizung.schemas.device import (
    DeviceActiveOverrideRead,
    DeviceAssignZoneRequest,
    DeviceAssignZoneResponse,
    DeviceCreate,
    DeviceLatestReadingRead,
    DeviceRead,
    DeviceReplaceFromPoolRequest,
    DeviceRetireRequest,
    DeviceUpdate,
    HardwareStatusResponse,
    PaketverlustAntwort,
)
from heizung.schemas.sensor_reading import SensorReadingRead
from heizung.services import override_service, paketverlust
from heizung.services.battery_health import BatteryVerdict, battery_verdicts
from heizung.services.business_audit_service import record_business_action
from heizung.services.child_lock import (
    Sperrmeldung,
    child_lock_state,
    child_lock_verdict,
    child_lock_verdicts,
    gast_sperren_je_geraet,
    soll_kindersicherung,
)
from heizung.services.device_service import (
    assign_zone,
    get_device_with_relations,
    get_latest_reading,
    get_pool_devices,
    list_devices_with_relations,
    replace_device,
    retire_device,
)
from heizung.services.geraete_fehler import (
    UNBEURTEILT,
    Fehlerbefund,
    fehler_befunde,
    wird_geprueft,
)
from heizung.services.geraetegrenzen import (
    Grenzbefund,
    Grenzen,
    ist_grenzen_je_geraet,
    soll_grenzen_je_zone,
)
from heizung.services.valve_health import ValveVerdict, valve_verdicts
from heizung.tasks.engine_tasks import evaluate_room

logger = logging.getLogger(__name__)

# Postgres int4-Range. IDs > 2^31-1 wuerden DataError werfen → 500.
# Mit Path-Validierung kommt FastAPI sauberer mit 422 zurueck.
INT4_MAX = 2_147_483_647

DeviceIdPath = Path(  # noqa: B008 (FastAPI-Idiom)
    ...,
    gt=0,
    le=INT4_MAX,
    description="Device-ID (positive Integer, Postgres int4-Range)",
)

router = APIRouter(prefix="/devices", tags=["devices"])


# ---------------------------------------------------------------------------
# Hilfsfunktionen
# ---------------------------------------------------------------------------


async def _get_or_404(session: AsyncSession, device_id: int) -> Device:
    device = await session.get(Device, device_id)
    if device is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Device {device_id} nicht gefunden",
        )
    return device


async def _ensure_zone_exists(session: AsyncSession, zone_id: int | None) -> None:
    if zone_id is None:
        return
    zone = await session.get(HeatingZone, zone_id)
    if zone is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"heating_zone_id={zone_id} existiert nicht",
        )


async def _build_device_read(
    session: AsyncSession,
    device: Device,
    verdict: BatteryVerdict,
    ventil: ValveVerdict,
    fehler: Fehlerbefund,
    kindersicherung: Sperrmeldung | None,
    gast_sperre: bool,
    grenzen_soll: Grenzen | None,
    grenzen_ist: Grenzbefund | None,
) -> DeviceRead:
    """Assembliert ein ``DeviceRead`` inkl. Nested-Zuordnung + active_override
    + latest_reading (Sprint 14a, D2) + battery_state (Sprint 15d, AE-65).

    Erwartet ein Device mit eager-geladener ``heating_zone``-Kette (via
    ``list_devices_with_relations`` / ``get_device_with_relations``), sonst
    Lazy-Load-Fehler im async-Pfad. ``heating_zone`` (Nested),
    ``hardware_number`` und die Basis-Felder kommen via ``model_validate``
    (from_attributes); ``active_override`` + ``latest_reading`` +
    ``battery_state`` werden nachgesetzt, weil sie keine ORM-Attribute sind.

    Hinweis (D3): pro Device je eine Override- + eine Reading-Query (N+1).
    Bewusst akzeptiert bei < 200 Geraeten; Optimierung im Backlog falls noetig.

    ``verdict`` ist ein **Pflicht-Argument** und kein Default (Sprint 20,
    AE-72): die Batterie-Bewertung laeuft ueber ein 24-h-Fenster und wird
    fuer alle Geraete des Requests in **einer** Query geholt
    (``battery_verdicts``). Ein Default wie ``UNBEKANNT`` waere bequem und
    wuerde genau den Fehler zulassen, den er verdeckt — eine Liste, die
    stillschweigend "unbekannt" fuer jedes Geraet ausgibt, weil jemand das
    Argument vergessen hat.

    ``grenzen_soll`` und ``grenzen_ist`` ebenso (Sprint 23 T1), und hier
    ist die Trennung der Punkt: ``soll`` kommt aus dem Raumtyp (bei einer
    Bad-Zone aus dem der Vorlage), ``ist`` aus der Antwort auf ``0x15``.
    Beides als Pflicht-Argument und aus je **einer** Aggregat-Abfrage vor
    der Schleife. ``grenzen_ist is None`` heisst "noch keine Antwort" —
    und die Oberflaeche sagt "nicht bestaetigt", nicht "falsch".

    ``kindersicherung`` ebenso (Sprint 24c): der gemeldete Sperr-Zustand
    kommt aus **einer** Abfrage fuer alle Geraete des Requests
    (``child_lock_verdicts``). ``None`` heisst hier "keine Zeile, die das
    Feld fuehrt" -- und ist nicht dasselbe wie "Rad frei". Deshalb
    ``Sperrmeldung | None`` und kein ``bool``: ein Default ``False`` wuerde
    eine ausstehende Bestaetigung als Fehlschlag anzeigen.

    Seit Sprint 24d traegt die Meldung ihre **Zeit** mit. Sie wird gegen
    ``device.child_lock_commanded_at`` gehalten: eine Meldung von vor dem
    Befehl ist keine Antwort darauf, sondern der Zustand davor. Ohne
    diesen Vergleich stand direkt nach dem Umschalten ein roter Befund auf
    der Geraeteseite (Befund des Betreibers, 24.10.2026).

    ``ventil`` ebenso (Sprint 20e, T7/T10): das Ventil-Urteil kommt aus dem
    2-h-Fenster, auch in einer Query fuer alle Geraete
    (``valve_verdicts``). Hier waere ein Default besonders schaedlich —
    "unbekannt" sieht in der Oberflaeche aus wie "noch keine Daten" und
    nicht wie "vergessen".
    """
    read = DeviceRead.model_validate(device)

    override_read: DeviceActiveOverrideRead | None = None
    if device.heating_zone is not None:
        active = await override_service.get_active(
            session,
            device.heating_zone.room_id,
            heating_zone_id=device.heating_zone_id,
        )
        if active is not None:
            override_read = DeviceActiveOverrideRead(
                source=active.source,
                setpoint_celsius=active.setpoint,
                started_at=active.created_at,
                expires_at=active.expires_at,
            )

    reading = await get_latest_reading(session, device.id)
    reading_read: DeviceLatestReadingRead | None = None
    if reading is not None:
        reading_read = DeviceLatestReadingRead(
            valve_position=reading.valve_position,
            open_window=reading.open_window,
            attached_backplate=reading.attached_backplate,
            temperature=reading.temperature,
            battery_voltage=reading.battery_voltage,
            recorded_at=reading.time,
        )

    # Einmal gerechnet, zweimal gebraucht: fuer das Urteil und fuer die
    # Frage, ob die Karte den Status zeigt. Zwei Aufrufe waeren zwei
    # Gelegenheiten, verschiedene Gruende einzusetzen.
    rad_gesperrt_gewollt = soll_kindersicherung(
        measure_only=device.measure_only, gast_sperre=gast_sperre
    )
    return read.model_copy(
        update={
            "active_override": override_read,
            "latest_reading": reading_read,
            # Sprint 20 (AE-72): Stufe und Zahl kommen aus demselben Verdict,
            # damit sie nicht auseinanderlaufen koennen.
            "battery_state": verdict.stage,
            "battery_voltage_median": verdict.median_v,
            # Sprint 20e (T7/T10): Urteil und gemessener Abstand aus
            # demselben Verdict, damit sie nicht auseinanderlaufen.
            "valve_state": ventil.state,
            "valve_delta_k": ventil.delta_k,
            # 15.12.2026: die Hardware-Fehler und die Zahlen dahinter,
            # alle aus **einem** Befund -- so koennen Pille und
            # Hinweistext nicht auseinanderlaufen.
            #
            # ``list(...)`` macht aus dem unveraenderlichen Tupel des
            # Dienstes die Liste, die das Schema fuehrt. Der Dienst gibt
            # ein Tupel, weil ein Befund nichts ist, woran der Aufrufer
            # herumschreiben soll.
            "hardware_fehler": list(fehler.fehler),
            "hardware_messungen": fehler.messungen,
            "stunden_ohne_rueckplatte": fehler.ohne_rueckplatte_h,
            "leerlauf_anteil_pct": fehler.leerlauf_pct,
            "motor_position": fehler.motor_position,
            "motor_range": fehler.motor_range,
            # Sprint 24c: gewollt gegen gemeldet, in einer reinen Funktion.
            #
            # **Sprint 23 T4-B: der gewollte Zustand hat zwei Gruende.**
            # ``soll_kindersicherung`` ist die einzige Stelle, die sie
            # zusammenfuehrt. Wer hier ``measure_only`` direkt einsetzte,
            # bekaeme fuer ein gast-gesperrtes Normalgeraet
            # "fehlgeschlagen" — einen roten Befund im Normalfall
            # (Paragraph 5.79). ``gast_sperre`` ist Pflicht-Argument und
            # kommt aus einer Aggregat-Abfrage vor der Schleife.
            "child_lock_state": child_lock_state(
                gewollt=rad_gesperrt_gewollt,
                gemeldet=kindersicherung.gesperrt if kindersicherung is not None else None,
                # Nicht die Zeit, sondern die Anzahl: bei Class A ist auch
                # die erste Meldung nach dem Befehl noch keine Antwort
                # darauf. Begruendung samt Zeitlinie in ``child_lock_state``.
                nach_befehl=kindersicherung.nach_befehl if kindersicherung is not None else 0,
                befehl_um=device.child_lock_commanded_at,
            ),
            # Sprint 23 T4-B: der gewollte Zustand geht **mit** hinaus.
            # Die Karte entscheidet daran, ob sie den Sperr-Status
            # ueberhaupt zeigt — bis T4-B hing das an ``measure_only``
            # allein, und ein gast-gesperrtes Normalgeraet zeigte nichts.
            # Begruendung am Feld im Schema.
            "rad_gesperrt_gewollt": rad_gesperrt_gewollt,
            # 20e-b: gegen was 3b verglichen hat. Vollstaendig durchgereicht,
            # nicht nur bei ``zimmer_zu_warm`` — wer wissen will, warum ein
            # warmes Zimmer *keinen* Hinweis traegt, braucht die Referenz
            # gerade dann.
            "valve_referenz": ventil.referenz,
            "valve_referenz_median_c": ventil.referenz_median_c,
            "valve_referenz_delta_k": ventil.referenz_delta_k,
            "battery_jump_at": verdict.jump_at,
            "battery_last_voltage": verdict.last_v,
            "battery_last_at": verdict.last_at,
            # Sprint 23 T1: Soll und Ist getrennt. Eine Anzeige, die das
            # **Gesendete** zeigt, waere eine Zusicherung ohne Deckung —
            # genau die, die wir vor Sprint 20f fuer den Sollwert hatten.
            "grenzen_soll_min_c": None if grenzen_soll is None else grenzen_soll.min_c,
            "grenzen_soll_max_c": None if grenzen_soll is None else grenzen_soll.max_c,
            "grenzen_ist_min_c": None if grenzen_ist is None else grenzen_ist.grenzen.min_c,
            "grenzen_ist_max_c": None if grenzen_ist is None else grenzen_ist.grenzen.max_c,
            "grenzen_bestaetigt_um": None if grenzen_ist is None else grenzen_ist.gemeldet_um,
        }
    )


async def _grenzen_soll_fuer(session: AsyncSession, device: Device) -> Grenzen | None:
    """Soll-Grenzen fuer ein einzelnes Geraet.

    ``None`` fuer ein Geraet ohne Zone: ohne Einsatzort gibt es keine
    Grenzen, und das ist eine Aussage und kein fehlender Wert.
    """
    if device.heating_zone_id is None:
        return None
    return (await soll_grenzen_je_zone(session, [device.heating_zone_id])).get(
        device.heating_zone_id
    )


async def _ventil_fuer(session: AsyncSession, device_id: int) -> ValveVerdict:
    """Ventil-Urteil fuer ein einzelnes Geraet.

    Gegenstueck zu ``_verdict_fuer``: ``valve_verdicts`` liefert garantiert
    einen Eintrag je angefragter ID, der Index-Zugriff ist also sicher.
    """
    return (await valve_verdicts(session, [device_id]))[device_id]


async def _fehler_fuer(session: AsyncSession, device: Device) -> Fehlerbefund:
    """Hardware-Fehler fuer ein einzelnes Geraet (Einzel-Endpoints).

    Die Auswahl trifft ``wird_geprueft`` und nicht der Dienst: ein Relais,
    ein Fuehler im Reserve-Pool und ein Geraet, das nur misst, haben keine
    Rueckplatte und keinen Motor, der ins Leere laufen koennte (Auftrag
    vom 15.12.2026, Punkt 7). Fuer sie ist ``UNBEURTEILT`` die richtige
    Antwort -- nicht "keine Fehler", denn geprueft wurde nichts.
    """
    if not wird_geprueft(device):
        return UNBEURTEILT
    return (await fehler_befunde(session, [device.id]))[device.id]


async def _verdict_fuer(session: AsyncSession, device_id: int) -> BatteryVerdict:
    """Batterie-Verdict fuer ein einzelnes Geraet (Einzel-Endpoints).

    ``battery_verdicts`` liefert garantiert einen Eintrag je angefragter ID,
    der Zugriff ist also nicht optional — ein ``.get(...)`` mit Default waere
    hier eine Absicherung gegen etwas, das nicht vorkommt, und wuerde einen
    echten Fehler verdecken.
    """
    return (await battery_verdicts(session, [device_id]))[device_id]


async def _reload_device_read(session: AsyncSession, device_id: int) -> DeviceRead:
    """Laedt ein Geraet mit Relations frisch und baut das ``DeviceRead``.

    Fuer Mutations-Endpoints, deren Response ``DeviceRead`` ist: nach
    ``commit``/``refresh`` ist ``device.heating_zone`` nicht eager-geladen,
    ein direktes ``model_validate`` wuerde im async-Pfad einen Lazy-Load
    (MissingGreenlet) ausloesen. Daher Reload via ``get_device_with_relations``.
    """
    device = await get_device_with_relations(session, device_id)
    if device is None:  # pragma: no cover — direkt nach erfolgreichem commit
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Device {device_id} nicht gefunden",
        )
    grenzen_soll = await _grenzen_soll_fuer(session, device)
    return await _build_device_read(
        session,
        device,
        await _verdict_fuer(session, device_id),
        await _ventil_fuer(session, device_id),
        await _fehler_fuer(session, device),
        await child_lock_verdict(session, device_id),
        (await gast_sperren_je_geraet(session, [device_id]))[device_id],
        grenzen_soll,
        (await ist_grenzen_je_geraet(session, [device_id]))[device_id],
    )


# ---------------------------------------------------------------------------
# CRUD
# ---------------------------------------------------------------------------


@router.post(
    "",
    response_model=DeviceRead,
    status_code=status.HTTP_201_CREATED,
    summary="Geraet anlegen",
)
async def create_device(
    payload: DeviceCreate,
    _admin: User = Depends(require_admin),  # noqa: B008
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> DeviceRead:
    await _ensure_zone_exists(session, payload.heating_zone_id)

    device = Device(**payload.model_dump())
    session.add(device)
    try:
        await session.commit()
    except IntegrityError as e:
        await session.rollback()
        # UNIQUE-Verletzung auf dev_eui ist der haeufige Fall
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"DevEUI '{payload.dev_eui}' existiert bereits",
        ) from e
    await session.refresh(device)
    # Sprint 14a (D2): enriched DeviceRead inkl. Nested-Zuordnung (reload
    # mit Eager-Load, weil refresh die Relation nicht laedt).
    return await _reload_device_read(session, device.id)


@router.get(
    "",
    response_model=list[DeviceRead],
    summary="Geraete-Liste (paginiert)",
)
async def list_devices(
    include_retired: bool = Query(  # noqa: B008
        default=False,
        description=(
            "Wenn False (Default): nur aktive Geraete (retired_at IS NULL). "
            "True liefert retired Devices mit (Audit-Sicht)."
        ),
    ),
    vendor: str | None = Query(default=None),  # noqa: B008
    limit: int = Query(default=100, ge=1, le=1000),  # noqa: B008
    offset: int = Query(default=0, ge=0),  # noqa: B008
    _user: User = Depends(require_user),  # noqa: B008
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> list[DeviceRead]:
    # Sprint 14a (D2/D3): Eager-Load der Zuordnungs-Kette + Nested-Response
    # (heating_zone.name/health_state, room.number, room_type.name) plus
    # active_override + latest_reading. Lifecycle-Filter AE-57 unveraendert
    # (retired_at IS NULL per Default, include_retired fuer Audit-Sicht).
    devices = await list_devices_with_relations(
        session,
        include_retired=include_retired,
        vendor=vendor,
        limit=limit,
        offset=offset,
    )
    # Sprint 20 (AE-72): EINE Aggregat-Query fuer die Batterie-Stufen aller
    # Geraete der Seite, vor der Schleife. Ein Aufruf je Geraet waere bei
    # 104 Geraeten ein dritter N+1-Pfad neben Override und Reading.
    ids = [d.id for d in devices]
    verdicts = await battery_verdicts(session, ids)
    # Sprint 20e (T7/T10): dieselbe Form fuer die Ventil-Hinweise — eine
    # Aggregat-Query fuer die ganze Seite, vor der Schleife.
    ventile = await valve_verdicts(session, ids)
    # Sprint 24c: dieselbe Form -- eine Abfrage fuer die ganze Seite.
    sperren = await child_lock_verdicts(session, ids)
    # Sprint 23 T1: zwei weitere Aggregat-Abfragen vor der Schleife —
    # Soll je Zone und Gemeldetes je Geraet. Eine Abfrage je Zeile waere
    # bei 104 Geraeten der vierte und fuenfte N+1-Pfad.
    soll_je_zone = await soll_grenzen_je_zone(
        session, [d.heating_zone_id for d in devices if d.heating_zone_id is not None]
    )
    grenzen_ist = await ist_grenzen_je_geraet(session, ids)
    # Sprint 23 T4-B: der zweite Grund fuer eine gesperrte Kindersicherung,
    # ebenfalls gehoben. Eine Abfrage je Zeile waere bei 104 Geraeten der
    # sechste N+1-Pfad fuer eine Spalte (Paragraph 5.73).
    gast_sperren = await gast_sperren_je_geraet(session, ids)
    # 15.12.2026: die Hardware-Fehler, ebenfalls in **einer** Abfrage vor
    # der Schleife (Auftrag Punkt 9 -- die Seite darf nicht langsamer
    # werden, Lehre aus #465). Gefragt wird nur fuer die Geraete, die
    # diese Pruefungen bekommen (Punkt 7): ein Relais hat keine
    # Rueckplatte, ein Pool-Geraet keinen Heizkoerper. Fuer die uebrigen
    # steht ``UNBEURTEILT`` -- "nicht geprueft" und nicht "in Ordnung".
    fehler = await fehler_befunde(session, [d.id for d in devices if wird_geprueft(d)])
    return [
        await _build_device_read(
            session,
            d,
            verdicts[d.id],
            ventile[d.id],
            fehler.get(d.id, UNBEURTEILT),
            sperren[d.id],
            gast_sperren[d.id],
            soll_je_zone.get(d.heating_zone_id) if d.heating_zone_id is not None else None,
            grenzen_ist[d.id],
        )
        for d in devices
    ]


class DeviceAuditEintrag(BaseModel):
    """Eine Zeile der Geraete-Historie (Sprint 24c).

    **Nur die Felder, die ein Mensch liest.** ``request_ip`` und die
    vollstaendigen JSONB-Werte bleiben draussen: die Historie soll sagen,
    *wer wann was* getan hat, und nicht ein Protokoll fuer die
    Fehlersuche sein. Wer mehr braucht, liest ``business_audit`` direkt.

    ``benutzer`` ist die E-Mail-Adresse und ``None``, wenn der Eintrag
    von einem Systempfad kommt (``user_id IS NULL``). Das ist eine
    Aussage und kein fehlender Wert -- die Oberflaeche schreibt dafuer
    "System".
    """

    ts: datetime
    action: str
    benutzer: str | None
    alt: Any | None
    neu: Any | None


@router.get(
    "/{device_id}/audit",
    response_model=list[DeviceAuditEintrag],
    summary="Historie der Handgriffe an einem Geraet",
)
async def get_device_audit(
    device_id: int = DeviceIdPath,
    limit: int = Query(default=20, ge=1, le=100),
    _user: User = Depends(require_user),  # noqa: B008
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> list[DeviceAuditEintrag]:
    """Die juengsten Audit-Eintraege zu diesem Geraet, neueste zuerst.

    **Lesen darf jeder angemeldete Nutzer.** Die Historie ist der
    Gegenpol zu den Admin-Handgriffen: wer sie nicht ausfuehren darf,
    soll trotzdem sehen koennen, dass und von wem sie ausgefuehrt wurden.
    Eine Rollensperre auf dem Lesen wuerde die Nachvollziehbarkeit genau
    dort wegnehmen, wo sie gebraucht wird.

    Gefiltert auf ``target_type = 'device'`` und diese ``target_id``.
    Eintraege, die ein Geraet nur **mittelbar** betreffen (etwa ein
    Zonen-Umbau), tauchen hier nicht auf -- sie tragen eine andere
    ``target_id``, und sie hier mitzufuehren waere eine Vermutung
    darueber, was zusammengehoert.
    """
    stmt = (
        select(BusinessAudit, User.email)
        .outerjoin(User, User.id == BusinessAudit.user_id)
        .where(BusinessAudit.target_type == "device")
        .where(BusinessAudit.target_id == device_id)
        .order_by(BusinessAudit.ts.desc())
        .limit(limit)
    )
    zeilen = (await session.execute(stmt)).all()
    return [
        DeviceAuditEintrag(
            ts=eintrag.ts,
            action=eintrag.action,
            benutzer=email,
            alt=eintrag.old_value,
            neu=eintrag.new_value,
        )
        for eintrag, email in zeilen
    ]


@router.get(
    "/pool",
    response_model=list[DeviceRead],
    summary="Reserve-Pool-Devices (heating_zone_id IS NULL, retired_at IS NULL)",
)
async def list_pool_devices(
    _user: User = Depends(require_user),  # noqa: B008
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> list[DeviceRead]:
    """Liefert alle aktiven Reserve-Vickis sortiert ``created_at DESC``
    (neueste zuerst). Frontend nutzt das fuer den Pool-Dropdown beim
    Tausch (13b.2).

    Sprint 13b.1 (AE-57): MUSS vor ``GET /{device_id}`` registriert sein,
    sonst matched FastAPI ``/{device_id}`` mit ``device_id="pool"`` -> 422.

    Sprint 14a (D2): Response ist jetzt das enriched ``DeviceRead``. Pool-
    Geraete haben ``heating_zone IS NULL`` -> ``heating_zone``/
    ``active_override`` sind null; ``latest_reading`` kann gesetzt sein.
    """
    pool = await get_pool_devices(session)
    pool_ids = [d.id for d in pool]
    verdicts = await battery_verdicts(session, pool_ids)
    ventile = await valve_verdicts(session, pool_ids)
    sperren = await child_lock_verdicts(session, pool_ids)
    # Pool-Geraete haben keine Zone und damit keine Soll-Grenzen — das ist
    # kein Sonderfall, sondern die Aussage: ohne Einsatzort gibt es keine.
    grenzen_ist = await ist_grenzen_je_geraet(session, pool_ids)
    # Ein Pool-Geraet hat keine Zone und damit kein Zimmer — die
    # Gast-Sperre ist dort immer aus. Die Abfrage steht trotzdem hier und
    # nicht als ``False``-Konstante: ein Pool-Geraet **mit** Zone waere ein
    # Datenfehler, und den soll die Anzeige zeigen, nicht verdecken.
    gast_sperren = await gast_sperren_je_geraet(session, pool_ids)
    return [
        await _build_device_read(
            session,
            d,
            verdicts[d.id],
            ventile[d.id],
            # 15.12.2026: **keine** Abfrage, und das ist die Aussage, nicht
            # eine Abkuerzung. Ein Pool-Geraet hat keine Zone, faellt also
            # durch ``wird_geprueft`` -- jede Abfrage haette hier
            # ausnahmslos ``UNBEURTEILT`` ergeben. Ein Pool-Geraet **mit**
            # Zone waere ein Datenfehler; der faellt eine Zeile weiter
            # unten bei der Gast-Sperre auf, die genau darauf prueft.
            UNBEURTEILT,
            sperren[d.id],
            gast_sperren[d.id],
            None,
            grenzen_ist[d.id],
        )
        for d in pool
    ]


@router.get(
    "/{device_id}",
    response_model=DeviceRead,
    summary="Einzelnes Geraet",
)
async def get_device(
    device_id: int = DeviceIdPath,
    _user: User = Depends(require_user),  # noqa: B008
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> DeviceRead:
    # Sprint 14a (D2): Detail-Response mit Nested-Zuordnung + active_override
    # + latest_reading (Quelle fuer Karten + Diagnose-Kacheln der Detail-Seite).
    device = await get_device_with_relations(session, device_id)
    if device is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Device {device_id} nicht gefunden",
        )
    grenzen_soll = await _grenzen_soll_fuer(session, device)
    return await _build_device_read(
        session,
        device,
        await _verdict_fuer(session, device_id),
        await _ventil_fuer(session, device_id),
        await _fehler_fuer(session, device),
        await child_lock_verdict(session, device_id),
        (await gast_sperren_je_geraet(session, [device_id]))[device_id],
        grenzen_soll,
        (await ist_grenzen_je_geraet(session, [device_id]))[device_id],
    )


@router.patch(
    "/{device_id}",
    response_model=DeviceRead,
    summary="Geraet partiell aktualisieren",
)
async def update_device(
    payload: DeviceUpdate,
    device_id: int = DeviceIdPath,
    _admin: User = Depends(require_admin),  # noqa: B008
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> DeviceRead:
    device = await _get_or_404(session, device_id)
    updates = payload.model_dump(exclude_unset=True)

    if "heating_zone_id" in updates:
        await _ensure_zone_exists(session, updates["heating_zone_id"])

    for field, value in updates.items():
        setattr(device, field, value)

    try:
        await session.commit()
    except IntegrityError as e:
        await session.rollback()
        # Sprint 14a (D1): Partial-Unique-Index auf hardware_number — bei
        # Inline-Edit-Kollision (zwei Geraete, gleiche Nummer) sauberes 409
        # statt 500.
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Hardware-Nummer '{updates.get('hardware_number')}' ist bereits vergeben",
        ) from e
    await session.refresh(device)
    # Sprint 14a (D2): enriched DeviceRead (reload mit Eager-Load).
    return await _reload_device_read(session, device.id)


# ---------------------------------------------------------------------------
# Geraete-Zone-Zuordnung (Sprint 9.11a)
# ---------------------------------------------------------------------------


@router.put(
    "/{device_id}/heating-zone",
    response_model=DeviceAssignZoneResponse,
    status_code=status.HTTP_200_OK,
    summary="Geraet einer Heizzone zuweisen oder neu zuordnen",
)
async def assign_device_to_zone(
    payload: DeviceAssignZoneRequest,
    device_id: int = DeviceIdPath,
    user: User = Depends(require_admin),  # noqa: B008
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> Device:
    """Sprint 17 (C8): Logik liegt jetzt in ``device_service.assign_zone``.

    Der Endpoint war bis Sprint 16 inline implementiert und schrieb **kein**
    Audit — die einzige Spur einer Zonen-Zuordnung war eine Logzeile. Mit dem
    ``assign``-CLI kam ein zweiter Schreibpfad dazu; beide nutzen jetzt
    dieselbe Funktion und erzeugen dasselbe ``DEVICE_ZONE_ASSIGNED``-Audit.

    Fehler kommen als ``DeviceNotFound`` / ``ZoneNotFound`` (AE-59) mit
    ``error_code`` im Body statt als nackte 404-``detail``-Strings.
    """
    device, changed = await assign_zone(
        session,
        device_id=device_id,
        heating_zone_id=payload.heating_zone_id,
        user_id=user.id,
        source="api",
    )
    if not changed:
        return device

    zone = await session.get(HeatingZone, payload.heating_zone_id)
    assert zone is not None  # assign_zone haette sonst ZoneNotFound geworfen
    await session.commit()
    await session.refresh(device)

    logger.info(
        "device_zone_changed",
        extra={
            "device_id": device.id,
            "dev_eui": device.dev_eui,
            "heating_zone_id_new": device.heating_zone_id,
        },
    )

    # Sprint HF-9.13a-2: Engine-Tick triggern, damit der Layer-4-Detached-
    # Trace und das Engine-Decision-Panel sofort den neuen Stand zeigen
    # (sonst erst beim naechsten 60-s-Beat-Tick). AE-47 Hardware-First
    # bleibt: Engine sieht weiter die sensor_reading-Frame-Historie.
    evaluate_room.delay(zone.room_id)
    logger.info(
        "engine_tick_triggered",
        extra={
            "device_id": device.id,
            "room_id": zone.room_id,
            "trigger": "device_zone_changed",
        },
    )
    return device


@router.delete(
    "/{device_id}/heating-zone",
    response_model=DeviceAssignZoneResponse,
    status_code=status.HTTP_200_OK,
    summary="Geraet von Heizzone trennen (Detach)",
)
async def detach_device_from_zone(
    device_id: int = DeviceIdPath,
    admin: User = Depends(require_admin),  # noqa: B008
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> Device:
    device = await session.get(Device, device_id)
    if device is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="device_not_found",
        )

    if device.heating_zone_id is None:
        return device

    prev = device.heating_zone_id
    vorher_montiert = device.mounted_confirmed_at
    device.heating_zone_id = None

    # Sprint 20e (T12): der Montage-Nachweis gehoert zur Zuordnung.
    #
    # "Montiert" ist eine Aussage ueber einen Heizkoerper, nicht ueber ein
    # Geraet (siehe ``_maybe_confirm_mounted``). Wer das Geraet von der Zone
    # trennt, nimmt es von genau diesem Heizkoerper ab — der Nachweis gilt
    # danach fuer nichts mehr. Bleibt er stehen, kommt das Geraet als
    # Pool-Reserve mit einem Nachweis zurueck, den niemand erbracht hat, und
    # Layer 4 nimmt es nach dem naechsten Einbau sofort aus der
    # Detached-Pruefung, ohne dass je ein Frame die Montage belegt hat.
    device.mounted_confirmed_at = None

    # **Die Spur fuer das Trennen** (14.11.2026). Bis dahin hinterliess
    # dieser Endpunkt **nur** die Logzeile unten -- und damit nichts, was
    # ueber die Aufbewahrung des Container-Logs hinaus Bestand hat.
    #
    # **Der Anlass, 12.11.2026.** Beim Tausch der vertauschten Relais
    # stehen in ``business_audit`` zwei ``DEVICE_ZONE_ASSIGNED``-Zeilen,
    # beide mit ``vorher: {"heating_zone_id": null}``. Dass Relais 109
    # vorher in der Zone Eingang hing, steht **nirgends** -- im Audit
    # sieht es aus, als waere es aus dem Nichts an die Bar gekommen. Ein
    # Audit, das nur Zuordnungen kennt und keine Trennungen, erzaehlt die
    # halbe Geschichte, und die fehlende Haelfte ist genau die, die man
    # bei einer Verwechslung braucht.
    #
    # Dieselbe Form wie ``device_service.assign_zone``: ``old_value``
    # traegt die Zone, aus der getrennt wurde, ``new_value`` das
    # ``null``. Der Montage-Nachweis kommt mit in die Spur, weil er hier
    # ebenfalls zuruecksetzt -- sonst steht spaeter ein Nachweis auf
    # ``null``, dessen Verschwinden keine Zeile erklaert.
    await record_business_action(
        session,
        user_id=admin.id,
        action="DEVICE_ZONE_DETACHED",
        target_type="device",
        target_id=device.id,
        old_value={
            "heating_zone_id": prev,
            "mounted_confirmed_at": (
                vorher_montiert.isoformat() if vorher_montiert is not None else None
            ),
        },
        new_value={
            "heating_zone_id": None,
            "mounted_confirmed_at": None,
            "dev_eui": device.dev_eui,
            "source": "api",
        },
    )

    await session.commit()
    await session.refresh(device)

    logger.info(
        "device_zone_detached",
        extra={
            "device_id": device.id,
            "dev_eui": device.dev_eui,
            "heating_zone_id_prev": prev,
        },
    )

    # Sprint HF-9.13a-2: Engine-Tick fuer das ALTE Zimmer triggern. Es hat
    # jetzt ein Geraet weniger; Layer-4-Detached-Aggregation aendert sich
    # (z.B. von "1 von 2 detached" zu "no_devices_in_zone"). Symmetrisch
    # zum PUT-Handler.
    old_zone = await session.get(HeatingZone, prev)
    if old_zone is not None:
        evaluate_room.delay(old_zone.room_id)
        logger.info(
            "engine_tick_triggered",
            extra={
                "device_id": device.id,
                "room_id": old_zone.room_id,
                "trigger": "device_zone_detached",
            },
        )
    return device


# ---------------------------------------------------------------------------
# Zeitreihen-Readings (Sprint 5.8)
# ---------------------------------------------------------------------------


@router.get(
    "/{device_id}/sensor-readings",
    response_model=list[SensorReadingRead],
    summary="Zeitreihen-Readings eines Geraets",
)
async def list_sensor_readings(
    device_id: int = DeviceIdPath,
    from_: datetime | None = Query(  # noqa: B008
        default=None,
        alias="from",
        description="Start-Zeit (inklusive, ISO 8601). Default: keine Untergrenze.",
    ),
    to: datetime | None = Query(  # noqa: B008
        default=None,
        description="End-Zeit (exklusive, ISO 8601). Default: keine Obergrenze.",
    ),
    limit: int = Query(  # noqa: B008
        default=100, ge=1, le=1000, description="Max. Anzahl Eintraege."
    ),
    _user: User = Depends(require_user),  # noqa: B008
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> list[SensorReading]:
    await _get_or_404(session, device_id)

    stmt = select(SensorReading).where(SensorReading.device_id == device_id)
    if from_ is not None:
        stmt = stmt.where(SensorReading.time >= from_)
    if to is not None:
        stmt = stmt.where(SensorReading.time < to)
    stmt = stmt.order_by(SensorReading.time.desc()).limit(limit)

    result = await session.execute(stmt)
    return list(result.scalars().all())


# ---------------------------------------------------------------------------
# Hardware-Status (Sprint 9.13c, B-LT-2-followup-1)
# ---------------------------------------------------------------------------


@router.get(
    "/{device_id}/hardware-status",
    response_model=HardwareStatusResponse,
    summary="Hardware-Status (attached_backplate) im 30-Min-Fenster",
)
async def get_hardware_status(
    device_id: int = DeviceIdPath,
    _user: User = Depends(require_user),  # noqa: B008
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> HardwareStatusResponse:
    """Binaerer Hardware-Status fuer das Frontend-Badge.

    **Sprint 20e (T5): ein zugeordnetes Geraet mit Montage-Nachweis ist
    montiert, Punkt.** ``status="active"``, ``source="mounted_confirmed"``,
    ohne das Fenster zu befragen — dieselbe Umkehrung wie in Engine-Layer 4
    (``rules/engine.layer_device_detached``), damit Oberflaeche und Engine
    nicht verschiedene Dinge behaupten. Zwei Urteile zur selben Frage waeren
    die Sorte Drift, die §5.53 beschreibt.

    Sonst wie bisher ``sensor_reading.attached_backplate`` der letzten
    ``WINDOW_STALE_THRESHOLD_MIN`` Minuten, ``source="window"``:
      - ``status="active"`` wenn mindestens ein Frame ``attached_backplate=True``
        existiert; ``last_seen`` ist dessen Zeitstempel.
      - ``status="inactive"`` sonst (alle False, alle NULL, oder keine Frames).
      - ``frames_in_window`` zaehlt Frames mit ``attached_backplate IS NOT NULL``
        (NULL-Frames aus FW < 4.1 / Recovery-Daten werden bewusst ausgeschlossen,
        konsistent zu Layer 4 Detached, siehe ``rules/engine.py``).

    **Der Pool-Pfad ist unberuehrt**, und zwar durch zwei Bedingungen: ein
    Pool-Geraet bekommt keinen Nachweis (``_maybe_confirm_mounted`` verlangt
    eine Zuordnung), und ``detach`` loescht ihn. Die Abfrage auf
    ``heating_zone_id`` hier ist die dritte Absicherung — ohne sie haenge
    das Urteil daran, dass die beiden Schreibpfade vollstaendig sind.

    **Die Fensterwerte kommen in beiden Faellen mit.** Bei einem sticky
    Geraet sind sie die eigentliche Diagnose: "Urteil montiert, Taster
    meldet seit zwei Tagen false" ist die Information, mit der ein
    Hausmeister arbeiten kann.

    Reine Lese-Aggregation, kein Engine-Pfad und kein Cache. AE-47
    Hardware-First bleibt unveraendert.
    """
    device = await _get_or_404(session, device_id)
    sticky = device.heating_zone_id is not None and device.mounted_confirmed_at is not None

    now = datetime.now(UTC)
    threshold = now - timedelta(minutes=WINDOW_STALE_THRESHOLD_MIN)

    frames_stmt = select(func.count()).where(
        SensorReading.device_id == device_id,
        SensorReading.time >= threshold,
        SensorReading.attached_backplate.is_not(None),
    )
    frames_in_window = (await session.execute(frames_stmt)).scalar_one()

    last_seen_stmt = select(func.max(SensorReading.time)).where(
        SensorReading.device_id == device_id,
        SensorReading.time >= threshold,
        SensorReading.attached_backplate.is_(True),
    )
    last_seen = (await session.execute(last_seen_stmt)).scalar_one()

    return HardwareStatusResponse(
        status="active" if (sticky or last_seen is not None) else "inactive",
        source="mounted_confirmed" if sticky else "window",
        mounted_confirmed_at=device.mounted_confirmed_at,
        last_seen=last_seen,
        frames_in_window=frames_in_window,
        window_minutes=WINDOW_STALE_THRESHOLD_MIN,
    )


@router.get(
    "/{device_id}/paketverlust",
    response_model=PaketverlustAntwort,
    summary="Paketverlust aus Luecken im Frame-Zaehler",
)
async def get_paketverlust(
    device_id: int = DeviceIdPath,
    stunden: int = Query(24, ge=1, le=168, description="Laenge des Fensters in Stunden"),
    _user: User = Depends(require_user),  # noqa: B008
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> PaketverlustAntwort:
    """Wie viele Uplinks im Fenster verloren gingen.

    **Fuer Relais und Vickis dieselbe Rechnung**, nur eine andere
    Tabelle — beide fuehren ``fcnt``. Die Begruendung und die Behandlung
    von Neustarts stehen in ``services/paketverlust.py``.

    Reine Lese-Aggregation. Keine Engine, kein Cache: die Zahl ist zwei
    Abfragen wert, und ein zwischengespeicherter Wert waere im
    interessanten Moment — jemand steht am Geraet und ruettelt an der
    Antenne — gerade der falsche.
    """
    geraet = await _get_or_404(session, device_id)
    v = await paketverlust.fuer_geraet(session, geraet, stunden=stunden)
    return PaketverlustAntwort(
        empfangen=v.empfangen,
        erwartet=v.erwartet,
        verloren=v.verloren,
        anteil_prozent=v.anteil,
        neustarts=v.neustarts,
        doppelt=v.doppelt,
        ohne_zaehler=v.ohne_zaehler,
        stunden=v.stunden,
        von=v.von,
        bis=v.bis,
    )


# ---------------------------------------------------------------------------
# Lifecycle: Pool-Reassign-Tausch + Retire + Pool-Liste (Sprint 13b.1, AE-57)
# ---------------------------------------------------------------------------
#
# Hinweis: ``GET /pool`` ist weiter oben (vor ``/{device_id}``) registriert
# — sonst matched FastAPI ``/{device_id}`` mit ``device_id="pool"`` und
# liefert 422 statt 200.


@router.post(
    "/{device_id}/replace/from-pool",
    response_model=DeviceRead,
    status_code=status.HTTP_200_OK,
    summary="Vicki via Pool-Device ersetzen (atomarer Tausch)",
)
async def replace_device_from_pool(
    payload: DeviceReplaceFromPoolRequest,
    device_id: int = DeviceIdPath,
    user: User = Depends(require_admin),  # noqa: B008
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> DeviceRead:
    """Atomarer Pool-Reassign-Tausch (AE-57 Entscheidung 6).

    Alt-Vicki bekommt ``retired_at``, ``retired_reason='replaced_by_pool'``,
    ``replaced_by_device_id=new``. Neu-Vicki uebernimmt die Zone. Eine
    ``DEVICE_REPLACED``-BusinessAudit-Row in derselben Transaktion.

    Engine-Tick auf der betroffenen Zone-Room triggert nach Commit
    automatisch (Sprint 9.13a hf2-Pattern), Layer-4 sieht den neuen
    Stand sofort.
    """
    # Engine-Tick-Trigger: alte Zone capturen vor dem Tausch (replace
    # setzt heating_zone_id = NULL).
    old_for_trigger = await session.get(Device, device_id)
    old_zone_id = old_for_trigger.heating_zone_id if old_for_trigger else None

    # B-Sprint13b2-4 (AE-59): LifecycleError-Subklassen propagieren bis
    # zum App-weiten Exception-Handler in heizung.main, der sie als
    # {detail, error_code} mit 404 (DeviceNotFound) oder 409 (sonst)
    # rendert. Kein endpoint-lokales try/except mehr noetig.
    result = await replace_device(
        session,
        old_device_id=device_id,
        new_pool_device_id=payload.new_pool_device_id,
        user_id=user.id,
    )

    await session.commit()
    await session.refresh(result)

    # Engine-Tick triggern, damit Layer 4 + Engine-Decision-Panel den
    # neuen Stand ohne 60-s-Beat-Latenz sehen (Pattern aus Sprint HF-9.13a-2).
    if old_zone_id is not None:
        zone = await session.get(HeatingZone, old_zone_id)
        if zone is not None:
            evaluate_room.delay(zone.room_id)
            logger.info(
                "engine_tick_triggered",
                extra={
                    "device_id": result.id,
                    "room_id": zone.room_id,
                    "trigger": "device_replaced_from_pool",
                },
            )

    # Sprint 14a (D2): enriched DeviceRead des (retired) Alt-Geraets.
    return await _reload_device_read(session, result.id)


@router.post(
    "/{device_id}/retire",
    response_model=DeviceRead,
    status_code=status.HTTP_200_OK,
    summary="Vicki stillsetzen (Retire ohne Ersatz)",
)
async def retire_device_endpoint(
    payload: DeviceRetireRequest,
    device_id: int = DeviceIdPath,
    user: User = Depends(require_admin),  # noqa: B008
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> DeviceRead:
    """Stilllegung ohne Ersatz (AE-57 Entscheidung 6).

    Setzt ``retired_at`` + ``retired_reason``. ``heating_zone_id`` bleibt
    (Historie-Anker fuer sensor_reading-FK). DEVICE_RETIRED-Audit atomar.
    """
    old_for_trigger = await session.get(Device, device_id)
    old_zone_id = old_for_trigger.heating_zone_id if old_for_trigger else None

    # B-Sprint13b2-4 (AE-59): LifecycleError-Propagation (siehe replace-Endpoint).
    result = await retire_device(
        session,
        device_id=device_id,
        reason=payload.reason,
        user_id=user.id,
    )

    await session.commit()
    await session.refresh(result)

    if old_zone_id is not None:
        zone = await session.get(HeatingZone, old_zone_id)
        if zone is not None:
            evaluate_room.delay(zone.room_id)
            logger.info(
                "engine_tick_triggered",
                extra={
                    "device_id": result.id,
                    "room_id": zone.room_id,
                    "trigger": "device_retired",
                },
            )

    # Sprint 14a (D2): enriched DeviceRead des stillgelegten Geraets.
    return await _reload_device_read(session, result.id)

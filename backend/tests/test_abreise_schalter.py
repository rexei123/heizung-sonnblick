"""Die Abreise beendet die Uebersteuerung — hinter einem Schalter (09.12.2026).

**Was hier bewiesen wird, und warum es zwei Haelften hat.**

Der Befund: die beiden Abreise-Haken am Belegungsabgleich verlangten den
Uebergang ``OCCUPIED -> VACANT``. Den gibt es nur ohne weitere Buchung;
liegt eine vor, lautet der abgeleitete Status ``RESERVED``, und eine
Gast-Uebersteuerung ueberlebt die Abreise bis zu 24 Stunden. Die
Untersuchung mit allen Fundstellen steht in
``docs/status/2026-12-09-anreise-abreise-untersuchung.md``.

Die erste Haelfte ist deshalb **die Gegenprobe**: mit ausgeschaltetem
Schalter verhaelt sich alles wie vorher. Ohne diese Tests waere nicht zu
unterscheiden, ob der Schalter wirkt oder ob die Haken jetzt immer
greifen — und das Zweite waere in einem belegten Haus die teurere Form
von gruen (Paragraph 5.55).

Die zweite Haelfte prueft die Grenzen an der Uhr: 11:00 loest aus, 10:59
nicht, und um 14:00 ist das Zimmer wieder belegt. Dazu zwei Tage mit
Zeitumstellung, weil die Zeiten aus der Belegungsliste **Ortszeit** sind
und der Vergleich in UTC laeuft (Paragraph 5.65).

DB-Tests; skip ohne ``TEST_DATABASE_URL`` (Paragraph 5.50, lokal
gelaufen). ``set_child_lock`` ist eine Attrappe — ein Test, der funkt,
haette je nach Broker ein anderes Ergebnis.
"""

from __future__ import annotations

import os
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from heizung.config import Settings, get_settings
from heizung.models.business_audit import BusinessAudit
from heizung.models.device import Device
from heizung.models.enums import (
    DeviceKind,
    DeviceVendor,
    HeatingZoneKind,
    OverrideSource,
    RoomStatus,
)
from heizung.models.heating_zone import HeatingZone
from heizung.models.manual_override import ManualOverride
from heizung.models.occupancy import Occupancy
from heizung.models.room import Room
from heizung.models.room_type import RoomType
from heizung.services import child_lock, gast_sperre, occupancy_service, override_pms_hook
from heizung.services.abreise import ist_abreise
from tests.conftest import purge_test_data_by_prefix

TEST_DB_URL = os.environ.get("TEST_DATABASE_URL")
SKIP_REASON = "TEST_DATABASE_URL nicht gesetzt - DB-Tests brauchen Postgres"

# schema_constraint: room.number = VARCHAR(20) -> "abr-" + 4 hex = 8
PREFIX = "abr"
DEV_EUI_PATTERN = "7cab7c%"

WIEN = ZoneInfo("Europe/Vienna")
SCHALTER = "ABREISE_BEENDET_UEBERSTEUERUNG"

# Kein ``pytestmark = pytest.mark.asyncio`` wie in den Nachbardateien:
# ``asyncio_mode = "auto"`` (pyproject) erkennt die async-Tests selbst, und
# die Halbe dieser Datei ist **sync**. Der Mark wuerde dort nur eine
# Warnung je Test erzeugen.


# ---------------------------------------------------------------------------
# Aufbau
# ---------------------------------------------------------------------------


@pytest_asyncio.fixture
async def db_session() -> AsyncIterator[AsyncSession]:
    if not TEST_DB_URL:
        pytest.skip(SKIP_REASON)
    engine = create_async_engine(TEST_DB_URL)
    sessionmaker = async_sessionmaker(engine, expire_on_commit=False)
    async with sessionmaker() as session:
        await purge_test_data_by_prefix(session, PREFIX, dev_eui_pattern=DEV_EUI_PATTERN)
        try:
            yield session
        finally:
            await session.rollback()
            await purge_test_data_by_prefix(session, PREFIX, dev_eui_pattern=DEV_EUI_PATTERN)
    await engine.dispose()


class Funk:
    """Mitschrift der ``0x07``-Befehle: ``(dev_eui, gesperrt)``."""

    def __init__(self) -> None:
        self.befehle: list[tuple[str, bool]] = []


@pytest.fixture
def funk(monkeypatch: pytest.MonkeyPatch) -> Funk:
    """Faengt ``set_child_lock`` ab, auf dem Modul, das der Dienst benutzt."""
    f = Funk()

    async def _senden(dev_eui: str, enabled: bool, *_a: Any, **_k: Any) -> str:
        f.befehle.append((dev_eui, enabled))
        return f"application/x/device/{dev_eui}/command/down"

    monkeypatch.setattr(child_lock.downlink_adapter, "set_child_lock", _senden)
    return f


@pytest.fixture
def schalter(monkeypatch: pytest.MonkeyPatch) -> Any:
    """Stellt den Schalter fuer die Dauer eines Tests.

    Zweimal ``cache_clear``: einmal, damit der Wert von vorher nicht
    stehen bleibt, einmal, damit der neue gelesen wird. Dasselbe Muster
    wie in ``test_allgemeinbereiche.py``.
    """

    def _stelle(an: bool) -> None:
        get_settings.cache_clear()
        monkeypatch.setenv(SCHALTER, "true" if an else "false")
        get_settings.cache_clear()
        assert get_settings().abreise_beendet_uebersteuerung is an, (
            "der Schalter steht nicht, wie der Test glaubt -- sonst prueft er nichts"
        )

    try:
        yield _stelle
    finally:
        get_settings.cache_clear()


async def _zimmer_mit_abreise(
    session: AsyncSession,
    *,
    abreise: datetime,
    anreise: datetime | None,
    gesperrt: bool = False,
    bis_checkout: bool = False,
) -> tuple[int, int]:
    """Zimmer, belegt bis ``abreise``, danach ggf. gebucht ab ``anreise``.

    ``anreise=None`` ist die Abreise in ein leeres Haus — der Weg, den es
    seit Sprint 9.9 gibt und der unberuehrt bleiben muss.
    """
    marker = uuid.uuid4().hex[:4]
    typ = RoomType(
        name=f"{PREFIX}-typ-{marker}",
        default_t_occupied=Decimal("21.0"),
        default_t_vacant=Decimal("18.0"),
        default_t_night=Decimal("19.0"),
    )
    session.add(typ)
    await session.flush()
    room = Room(
        number=f"{PREFIX}-{marker}",
        room_type_id=typ.id,
        status=RoomStatus.OCCUPIED,
        guest_override_blocked=gesperrt,
        guest_block_bis_checkout=bis_checkout,
    )
    session.add(room)
    await session.flush()
    session.add(
        Occupancy(
            room_id=room.id,
            check_in=abreise - timedelta(days=2),
            check_out=abreise,
            is_active=True,
        )
    )
    if anreise is not None:
        session.add(
            Occupancy(
                room_id=room.id,
                check_in=anreise,
                check_out=anreise + timedelta(days=2),
                is_active=True,
            )
        )
    zone = HeatingZone(room_id=room.id, kind=HeatingZoneKind.BEDROOM, name="Schlafzimmer")
    session.add(zone)
    await session.flush()
    await session.commit()
    return room.id, zone.id


async def _geraet(session: AsyncSession, zone_id: int) -> Device:
    dev = Device(
        dev_eui=f"7cab7c{uuid.uuid4().hex[:10]}",
        kind=DeviceKind.THERMOSTAT,
        vendor=DeviceVendor.MCLIMATE,
        model="Vicki",
        heating_zone_id=zone_id,
        health_state="healthy",
    )
    session.add(dev)
    await session.flush()
    await session.commit()
    return dev


async def _uebersteuerung(session: AsyncSession, room_id: int, *, laeuft_ab: datetime) -> int:
    """Eine Gast-Drehung, 24 Stunden gueltig — die Quelle aus dem Befund."""
    o = ManualOverride(
        room_id=room_id,
        setpoint=Decimal("23.0"),
        source=OverrideSource.DEVICE_MANUAL,
        expires_at=laeuft_ab,
    )
    session.add(o)
    await session.flush()
    await session.commit()
    return int(o.id)


async def _steht_noch(session: AsyncSession, override_id: int) -> bool:
    o = await session.get(ManualOverride, override_id)
    assert o is not None
    await session.refresh(o)
    return o.revoked_at is None


async def _audits(session: AsyncSession, room_id: int) -> list[str]:
    zeilen = (
        await session.scalars(
            select(BusinessAudit.action)
            .where(BusinessAudit.target_type == "room")
            .where(BusinessAudit.target_id == room_id)
            .order_by(BusinessAudit.id)
        )
    ).all()
    return list(zeilen)


# ---------------------------------------------------------------------------
# 1. Die Frage selbst — ohne Datenbank
# ---------------------------------------------------------------------------


def test_die_vorgabe_ist_an() -> None:
    """Ausgeliefert wird der Schalter **an** — seit dem 10.12.2026.

    Bis dahin stand hier ``is False``, mit der Begruendung, der Schalter
    werde erst nach einem Befund an echten Daten eingeschaltet. Der Befund
    liegt vor (Zimmer 310: Geraet bleibt nach ordentlichem Widerruf sechs
    Tage auf 25,0 °C, auch im freien Zimmer), und der Schalter ist an.

    **Dieser Test bleibt stehen, nur gedreht.** Ihn zu loeschen waere das
    naheliegende und das falsche: er ist die Stelle, an der ein
    versehentliches Zuruecksetzen auffaellt. Eine Vorgabe, die niemand
    zusichert, wandert beim naechsten Umbau still zurueck.

    Geprueft wird die Vorgabe im Feld und nicht ``get_settings()``: in
    der Testumgebung koennte eine Umgebungsvariable stehen, und dann
    pruefte der Test die Umgebung statt die Auslieferung.
    """
    assert Settings.model_fields["abreise_beendet_uebersteuerung"].default is True


def test_beide_haken_lesen_dieselbe_stelle() -> None:
    """Eine Frage, eine Funktion.

    Dass die Bedingung zweimal im Code stand, ist der Grund, warum der
    Widerspruch zum Modul-Kopf vierzehn Monate unentdeckt blieb
    (Paragraph 5.53).
    """
    assert override_pms_hook.ist_abreise is ist_abreise
    assert gast_sperre.ist_abreise is ist_abreise


@pytest.mark.parametrize("an", [False, True])
def test_abreise_in_ein_leeres_haus_gilt_immer(an: bool) -> None:
    """``OCCUPIED -> VACANT`` haengt **nicht** am Schalter."""
    einstellung = Settings(abreise_beendet_uebersteuerung=an)
    assert ist_abreise(RoomStatus.OCCUPIED, RoomStatus.VACANT, settings=einstellung) is True


def test_abreise_mit_folgebuchung_haengt_am_schalter() -> None:
    """``OCCUPIED -> RESERVED`` ist der Fall aus dem Befund."""
    aus = Settings(abreise_beendet_uebersteuerung=False)
    an = Settings(abreise_beendet_uebersteuerung=True)
    assert ist_abreise(RoomStatus.OCCUPIED, RoomStatus.RESERVED, settings=aus) is False
    assert ist_abreise(RoomStatus.OCCUPIED, RoomStatus.RESERVED, settings=an) is True


@pytest.mark.parametrize(
    ("vorher", "nachher"),
    [
        (RoomStatus.RESERVED, RoomStatus.VACANT),
        (RoomStatus.VACANT, RoomStatus.RESERVED),
        (RoomStatus.RESERVED, RoomStatus.OCCUPIED),
        (RoomStatus.VACANT, RoomStatus.OCCUPIED),
        (RoomStatus.OCCUPIED, RoomStatus.OCCUPIED),
        (RoomStatus.OCCUPIED, RoomStatus.CLEANING),
        (RoomStatus.OCCUPIED, RoomStatus.BLOCKED),
    ],
)
def test_was_auch_mit_schalter_keine_abreise_ist(vorher: RoomStatus, nachher: RoomStatus) -> None:
    """Der Schalter oeffnet **einen** Uebergang, nicht alle.

    ``OCCUPIED -> CLEANING`` steht bewusst in der Liste: der
    Reinigungsstatus wird von Hand gesetzt, und eine Uebersteuerung daran
    zu beenden waere eine neue Entscheidung. Ohne diesen Test waere ein
    ``previous == OCCUPIED``-Schnellschuss gruen.
    """
    an = Settings(abreise_beendet_uebersteuerung=True)
    assert ist_abreise(vorher, nachher, settings=an) is False


# ---------------------------------------------------------------------------
# 2. Die Gegenprobe: Schalter aus = das Verhalten von vorher
# ---------------------------------------------------------------------------


async def test_schalter_aus_laesst_die_uebersteuerung_die_abreise_ueberleben(
    db_session: AsyncSession, schalter: Any
) -> None:
    """Der Befund selbst, als Test: ohne Schalter bleibt die Zeile stehen.

    Das ist die Mutationsprobe, die der Auftrag verlangt — und sie muss
    gruen bleiben, solange der Schalter aus ausgeliefert wird.
    """
    schalter(False)
    jetzt = datetime.now(tz=UTC)
    room_id, _ = await _zimmer_mit_abreise(
        db_session, abreise=jetzt - timedelta(hours=1), anreise=jetzt + timedelta(hours=2)
    )
    override_id = await _uebersteuerung(db_session, room_id, laeuft_ab=jetzt + timedelta(hours=20))

    widerrufen = await override_pms_hook.auto_revoke_on_checkout(
        db_session, room_id, RoomStatus.OCCUPIED, RoomStatus.RESERVED, jetzt
    )
    await db_session.commit()

    assert widerrufen == 0
    assert await _steht_noch(db_session, override_id) is True
    assert await _audits(db_session, room_id) == []


async def test_schalter_aus_laesst_die_gast_sperre_stehen(
    db_session: AsyncSession, schalter: Any, funk: Funk
) -> None:
    """Dieselbe Gegenprobe fuer die Sperre „bis Check-out"."""
    schalter(False)
    jetzt = datetime.now(tz=UTC)
    room_id, zone_id = await _zimmer_mit_abreise(
        db_session,
        abreise=jetzt - timedelta(hours=1),
        anreise=jetzt + timedelta(hours=2),
        gesperrt=True,
        bis_checkout=True,
    )
    await _geraet(db_session, zone_id)

    geloest = await gast_sperre.loese_bei_checkout(
        db_session, room_id, RoomStatus.OCCUPIED, RoomStatus.RESERVED
    )
    await db_session.commit()

    assert geloest is False
    assert funk.befehle == [], "ohne Schalter geht kein Funkbefehl hinaus"
    room = await db_session.get(Room, room_id)
    assert room is not None
    assert room.guest_override_blocked is True


@pytest.mark.parametrize("an", [False, True])
async def test_die_abreise_ins_leere_haus_bleibt_unberuehrt(
    db_session: AsyncSession, schalter: Any, an: bool
) -> None:
    """``OCCUPIED -> VACANT`` widerruft mit und ohne Schalter.

    Der Weg aus Sprint 9.9 darf sich nicht aendern — weder wegfallen noch
    doppelt greifen.
    """
    schalter(an)
    jetzt = datetime.now(tz=UTC)
    room_id, _ = await _zimmer_mit_abreise(
        db_session, abreise=jetzt - timedelta(hours=1), anreise=None
    )
    override_id = await _uebersteuerung(db_session, room_id, laeuft_ab=jetzt + timedelta(hours=20))

    widerrufen = await override_pms_hook.auto_revoke_on_checkout(
        db_session, room_id, RoomStatus.OCCUPIED, RoomStatus.VACANT, jetzt
    )
    await db_session.commit()

    assert widerrufen == 1
    assert await _steht_noch(db_session, override_id) is False


# ---------------------------------------------------------------------------
# 3. Schalter an: die Luecke ist zu
# ---------------------------------------------------------------------------


async def test_schalter_an_beendet_die_uebersteuerung_bei_folgebuchung(
    db_session: AsyncSession, schalter: Any
) -> None:
    """Der Fall aus dem Befund, mit Schalter: widerrufen, mit Grund und Protokoll."""
    schalter(True)
    jetzt = datetime.now(tz=UTC)
    room_id, _ = await _zimmer_mit_abreise(
        db_session, abreise=jetzt - timedelta(hours=1), anreise=jetzt + timedelta(hours=2)
    )
    override_id = await _uebersteuerung(db_session, room_id, laeuft_ab=jetzt + timedelta(hours=20))

    widerrufen = await override_pms_hook.auto_revoke_on_checkout(
        db_session, room_id, RoomStatus.OCCUPIED, RoomStatus.RESERVED, jetzt
    )
    await db_session.commit()

    assert widerrufen == 1
    o = await db_session.get(ManualOverride, override_id)
    assert o is not None
    await db_session.refresh(o)
    assert o.revoked_at is not None
    assert o.revoked_reason == override_pms_hook.REVOKE_REASON_CHECKOUT, (
        "derselbe Grund wie bei der Abreise ins leere Haus -- sonst findet "
        "die Rekonstruktion ueber revoked_reason die Zeile nicht"
    )
    assert await _audits(db_session, room_id) == ["OVERRIDES_AUTO_REVOKED_ON_CHECKOUT"]


async def test_schalter_an_loest_die_gast_sperre_bei_folgebuchung(
    db_session: AsyncSession, schalter: Any, funk: Funk
) -> None:
    """Mit Schalter endet auch die Sperre — und das Rad wird freigegeben."""
    schalter(True)
    jetzt = datetime.now(tz=UTC)
    room_id, zone_id = await _zimmer_mit_abreise(
        db_session,
        abreise=jetzt - timedelta(hours=1),
        anreise=jetzt + timedelta(hours=2),
        gesperrt=True,
        bis_checkout=True,
    )
    dev = await _geraet(db_session, zone_id)

    geloest = await gast_sperre.loese_bei_checkout(
        db_session, room_id, RoomStatus.OCCUPIED, RoomStatus.RESERVED
    )
    await db_session.commit()

    assert geloest is True
    assert funk.befehle == [(dev.dev_eui, False)]
    room = await db_session.get(Room, room_id)
    assert room is not None
    assert room.guest_override_blocked is False
    assert room.guest_block_bis_checkout is False


async def test_eine_dauerhafte_sperre_ueberlebt_auch_mit_schalter(
    db_session: AsyncSession, schalter: Any, funk: Funk
) -> None:
    """Der Schalter betrifft den **Uebergang**, nicht die Form der Sperre.

    Eine dauerhaft gesetzte Sperre ist eine Entscheidung ueber das Zimmer
    und nicht ueber den Gast — sie bleibt stehen.
    """
    schalter(True)
    jetzt = datetime.now(tz=UTC)
    room_id, zone_id = await _zimmer_mit_abreise(
        db_session,
        abreise=jetzt - timedelta(hours=1),
        anreise=jetzt + timedelta(hours=2),
        gesperrt=True,
        bis_checkout=False,
    )
    await _geraet(db_session, zone_id)

    geloest = await gast_sperre.loese_bei_checkout(
        db_session, room_id, RoomStatus.OCCUPIED, RoomStatus.RESERVED
    )

    assert geloest is False
    assert funk.befehle == []


# ---------------------------------------------------------------------------
# 4. Die Grenzen an der Uhr — durch den ganzen Abgleich
# ---------------------------------------------------------------------------


def _wien(jahr: int, monat: int, tag: int, stunde: int) -> datetime:
    """Ein Zeitpunkt in Ortszeit, als UTC-bewusster Wert."""
    return datetime(jahr, monat, tag, stunde, 0, tzinfo=WIEN)


@pytest.mark.parametrize(
    ("stunde", "erwartet_status", "erwartet_widerrufen"),
    [
        (10, RoomStatus.OCCUPIED, True),
        (11, RoomStatus.RESERVED, False),
        (13, RoomStatus.RESERVED, False),
        (14, RoomStatus.OCCUPIED, True),
    ],
)
async def test_die_grenzen_elf_und_vierzehn(
    db_session: AsyncSession,
    schalter: Any,
    stunde: int,
    erwartet_status: RoomStatus,
    erwartet_widerrufen: bool,
) -> None:
    """Abreise 11:00, Anreise 14:00 — durch ``sync_room_status``.

    Um 10:00 ist das Zimmer noch belegt, um 11:00 reserviert, um 14:00
    wieder belegt. Nur im Fenster dazwischen darf die Uebersteuerung
    enden; davor gehoert sie dem Gast, der noch da ist, danach dem neuen.

    ``erwartet_widerrufen`` meint „die Zeile steht noch" — um 14:00 steht
    sie noch, weil der Abgleich dann von ``OCCUPIED`` nach ``OCCUPIED``
    geht und gar keinen Wechsel sieht.
    """
    schalter(True)
    tag = (2026, 12, 2)
    abreise = _wien(*tag, 11)
    anreise = _wien(*tag, 14)
    room_id, _ = await _zimmer_mit_abreise(db_session, abreise=abreise, anreise=anreise)
    override_id = await _uebersteuerung(db_session, room_id, laeuft_ab=anreise + timedelta(hours=8))

    await occupancy_service.sync_room_status(db_session, room_id, _wien(*tag, stunde))
    await db_session.commit()

    room = await db_session.get(Room, room_id)
    assert room is not None
    await db_session.refresh(room)
    assert room.status == erwartet_status
    assert await _steht_noch(db_session, override_id) is erwartet_widerrufen


@pytest.mark.parametrize(
    ("tag", "was"),
    [
        ((2026, 3, 29), "Beginn der Sommerzeit"),
        ((2026, 10, 25), "Ende der Sommerzeit"),
    ],
)
async def test_die_zeitumstellung_verschiebt_die_abreise_nicht(
    db_session: AsyncSession, schalter: Any, tag: tuple[int, int, int], was: str
) -> None:
    """Auch am Umstellungstag endet die Uebersteuerung um 11:00 **Ortszeit**.

    Die Zeiten der Belegungsliste sind Ortszeit, der Vergleich laeuft in
    UTC (Paragraph 5.65). Haengt irgendwo eine Stunde fest, fiele dieser
    Test an genau zwei Tagen im Jahr — also nie in einem Lauf, der ihn
    bemerkt haette.
    """
    schalter(True)
    abreise = _wien(*tag, 11)
    anreise = _wien(*tag, 14)
    room_id, _ = await _zimmer_mit_abreise(db_session, abreise=abreise, anreise=anreise)
    override_id = await _uebersteuerung(db_session, room_id, laeuft_ab=anreise + timedelta(hours=8))

    await occupancy_service.sync_room_status(db_session, room_id, _wien(*tag, 12))
    await db_session.commit()

    room = await db_session.get(Room, room_id)
    assert room is not None
    await db_session.refresh(room)
    assert room.status == RoomStatus.RESERVED, was
    assert await _steht_noch(db_session, override_id) is False, was

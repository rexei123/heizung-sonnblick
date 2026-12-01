"""Sprint 9.9 T5 - Vicki-Device-Adapter Tests.

DB-Tests: skip ohne ``DATABASE_URL`` (CI-Pattern, vgl. T4). Setup-Daten
ueber eine separate async engine, damit Pool-/Loop-Konflikte mit der
App-eigenen Engine ausgeschlossen sind.
"""

from __future__ import annotations

import asyncio
import os
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
import pytest_asyncio
from alembic.config import Config
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from alembic import command
from heizung.models.control_command import ControlCommand
from heizung.models.device import Device
from heizung.models.enums import (
    CommandReason,
    DeviceKind,
    DeviceVendor,
    EventLogLayer,
    HeatingZoneKind,
    OverrideSource,
)
from heizung.models.heating_zone import HeatingZone
from heizung.models.occupancy import Occupancy
from heizung.models.room import Room
from heizung.models.room_type import RoomType
from heizung.services import device_adapter
from tests.conftest import purge_devices_by_eui

DATABASE_URL = os.environ.get("DATABASE_URL")
DATABASE_URL_PRESENT = bool(DATABASE_URL)
SKIP_REASON = "DATABASE_URL nicht gesetzt - DB-Tests brauchen Test-DB"


@pytest_asyncio.fixture(scope="module", autouse=True)
async def _migrate_db() -> None:
    if not DATABASE_URL_PRESENT:
        return
    backend_root = Path(__file__).resolve().parents[1]
    cfg = Config(str(backend_root / "alembic.ini"))
    cfg.set_main_option("script_location", str(backend_root / "alembic"))
    cfg.set_main_option("sqlalchemy.url", DATABASE_URL or "")
    await asyncio.to_thread(command.upgrade, cfg, "head")


@pytest_asyncio.fixture
async def engine() -> AsyncIterator[AsyncEngine]:
    if not DATABASE_URL_PRESENT:
        pytest.skip(SKIP_REASON)
    eng = create_async_engine(DATABASE_URL or "")
    try:
        yield eng
    finally:
        await eng.dispose()


@pytest_asyncio.fixture
async def session(engine: AsyncEngine) -> AsyncIterator[AsyncSession]:
    sessionmaker = async_sessionmaker(engine, expire_on_commit=False)
    async with sessionmaker() as s:
        try:
            yield s
        finally:
            await s.rollback()
            # Der Rollback raeumt nur auf, was diese Session offen hat.
            # Was ein Skript oder ein Endpunkt unterwegs committet hat,
            # steht danach noch da — deshalb nach Muster loeschen
            # (Paragraph 5.39).
            await purge_devices_by_eui(s, f"{DEV_PRAEFIX}%")
            await s.commit()


#: Stabiles DevEUI-Praefix dieser Datei (01.12.2026). Vorher baute sie
#: die ganze DevEUI aus einem ``uuid4``; damit gab es kein Muster, auf
#: das ein Aufraeumen passen konnte, und ihre Geraete blieben nach jedem
#: Gesamtlauf liegen (Paragraph 5.39, Statuseintrag vom 27.11.2026).
#:
#: Acht Zeichen Praefix plus acht Zeichen Zufall sind genau die 16 von
#: ``device.dev_eui`` (VARCHAR(16), Paragraph 5.18).
DEV_PRAEFIX = "adab7e00"


def _unique_eui() -> str:
    """16 Zeichen: stabiles Praefix plus acht Zufallszeichen."""
    return f"{DEV_PRAEFIX}{uuid.uuid4().hex[:8]}"


def _unique_short() -> str:
    """8-char hex (fuer room.number / room_type.name unter VARCHAR(20))."""
    return uuid.uuid4().hex[:8]


async def _create_device(s: AsyncSession, *, heating_zone_id: int | None = None) -> Device:
    device = Device(
        dev_eui=_unique_eui(),
        kind=DeviceKind.THERMOSTAT,
        vendor=DeviceVendor.MCLIMATE,
        model="Vicki",
        heating_zone_id=heating_zone_id,
    )
    s.add(device)
    await s.flush()
    return device


async def _create_control_command(
    s: AsyncSession,
    *,
    device_id: int,
    setpoint: Decimal,
    sent_at: datetime,
) -> ControlCommand:
    cc = ControlCommand(
        device_id=device_id,
        target_setpoint=setpoint,
        reason=CommandReason.OCCUPIED_SETPOINT,
        sent_to_gateway_at=sent_at,
    )
    s.add(cc)
    await s.flush()
    return cc


# ---------------------------------------------------------------------------
# detect_user_override
# ---------------------------------------------------------------------------


async def test_no_previous_control_command_returns_none(session: AsyncSession) -> None:
    device = await _create_device(session)
    result = await device_adapter.detect_user_override(
        session,
        device_id=device.id,
        uplink_target_temp=Decimal("23.0"),
        fport=1,
        received_at=datetime.now(tz=UTC),
    )
    assert result is None


async def test_within_ack_window_returns_none(session: AsyncSession) -> None:
    """ControlCommand vor 30s + gleicher Setpoint -> erwarteter Reply -> None."""
    device = await _create_device(session)
    now = datetime.now(tz=UTC)
    await _create_control_command(
        session, device_id=device.id, setpoint=Decimal("21.0"), sent_at=now - timedelta(seconds=30)
    )
    result = await device_adapter.detect_user_override(
        session,
        device_id=device.id,
        uplink_target_temp=Decimal("21.0"),
        fport=1,
        received_at=now,
    )
    assert result is None


async def test_ack_window_expired_same_setpoint_returns_none(session: AsyncSession) -> None:
    """ControlCommand vor 90s + gleicher Setpoint -> Diff=0 -> None."""
    device = await _create_device(session)
    now = datetime.now(tz=UTC)
    await _create_control_command(
        session, device_id=device.id, setpoint=Decimal("21.0"), sent_at=now - timedelta(seconds=90)
    )
    result = await device_adapter.detect_user_override(
        session,
        device_id=device.id,
        uplink_target_temp=Decimal("21.0"),
        fport=1,
        received_at=now,
    )
    assert result is None


async def test_fport1_within_tolerance_returns_none(session: AsyncSession) -> None:
    """Engine 21.5, Uplink 21.0 (uint8-Rundung), fport=1 -> Diff=0.5<=0.6 -> None."""
    device = await _create_device(session)
    now = datetime.now(tz=UTC)
    await _create_control_command(
        session, device_id=device.id, setpoint=Decimal("21.5"), sent_at=now - timedelta(seconds=120)
    )
    result = await device_adapter.detect_user_override(
        session,
        device_id=device.id,
        uplink_target_temp=Decimal("21.0"),
        fport=1,
        received_at=now,
    )
    assert result is None


async def test_fport1_outside_tolerance_returns_uplink(session: AsyncSession) -> None:
    """Engine 21.0, Uplink 23.0, fport=1 -> Diff=2.0>0.6 -> 23.0."""
    device = await _create_device(session)
    now = datetime.now(tz=UTC)
    await _create_control_command(
        session, device_id=device.id, setpoint=Decimal("21.0"), sent_at=now - timedelta(seconds=120)
    )
    result = await device_adapter.detect_user_override(
        session,
        device_id=device.id,
        uplink_target_temp=Decimal("23.0"),
        fport=1,
        received_at=now,
    )
    assert result == Decimal("23.0")


async def test_fport2_within_tolerance_returns_none(session: AsyncSession) -> None:
    """Engine 21.5, Uplink 21.5, fport=2 -> Diff=0<=0.1 -> None."""
    device = await _create_device(session)
    now = datetime.now(tz=UTC)
    await _create_control_command(
        session, device_id=device.id, setpoint=Decimal("21.5"), sent_at=now - timedelta(seconds=120)
    )
    result = await device_adapter.detect_user_override(
        session,
        device_id=device.id,
        uplink_target_temp=Decimal("21.5"),
        fport=2,
        received_at=now,
    )
    assert result is None


async def test_fport2_outside_tolerance_returns_uplink(session: AsyncSession) -> None:
    """Engine 21.0, Uplink 21.5, fport=2 -> Diff=0.5>0.1 -> 21.5."""
    device = await _create_device(session)
    now = datetime.now(tz=UTC)
    await _create_control_command(
        session, device_id=device.id, setpoint=Decimal("21.0"), sent_at=now - timedelta(seconds=120)
    )
    result = await device_adapter.detect_user_override(
        session,
        device_id=device.id,
        uplink_target_temp=Decimal("21.5"),
        fport=2,
        received_at=now,
    )
    assert result == Decimal("21.5")


# ---------------------------------------------------------------------------
# handle_uplink_for_override (End-to-End)
# ---------------------------------------------------------------------------


async def test_handle_uplink_creates_device_override(session: AsyncSession) -> None:
    """Voller Stack: Room + HeatingZone + Device + Occupancy. Drehknopf-Diff
    erkennen -> ManualOverride mit ``source=device_manual`` und **24 h** als
    ``expires_at`` (Fix A, 20.10.2026)."""
    short = _unique_short()
    rt = RoomType(name=f"t99-{short}")
    session.add(rt)
    await session.flush()
    room = Room(number=f"t99-{short}", room_type_id=rt.id)
    session.add(room)
    await session.flush()
    hz = HeatingZone(room_id=room.id, kind=HeatingZoneKind.BEDROOM, name="zone-1")
    session.add(hz)
    await session.flush()

    device = await _create_device(session, heating_zone_id=hz.id)

    now = datetime.now(tz=UTC)
    await _create_control_command(
        session, device_id=device.id, setpoint=Decimal("21.0"), sent_at=now - timedelta(seconds=120)
    )

    next_checkout = now + timedelta(days=2)
    session.add(
        Occupancy(
            room_id=room.id,
            check_in=now - timedelta(hours=1),
            check_out=next_checkout,
        )
    )
    await session.flush()

    override = await device_adapter.handle_uplink_for_override(
        session,
        device_id=device.id,
        uplink_target_temp=Decimal("23.0"),
        fport=1,
        received_at=now,
    )

    assert override is not None
    assert override.room_id == room.id
    # Sprint 20f-b: die Quelle ist jetzt ``device_manual``. Der abgeleitete
    # Pfad (``device``) ist entfernt, weil er Phantom-Overrides erzeugt hat —
    # ein Keep-alive meldet bei Class A minutenlang noch den alten Sollwert,
    # und die Engine hat daraus "der Gast hat gedreht" geschlossen. Dieser
    # Aufruf steht fuer eine **gemeldete** Drehung (0x28).
    assert override.source == OverrideSource.DEVICE_MANUAL
    assert override.setpoint == Decimal("23.0")
    # **24 Stunden, nicht bis zum Check-out** (Fix A, 20.10.2026).
    #
    # Vorher standen hier vier Stunden (Sprint 20f-b), davor der Check-out.
    # Die Begruendung von 20f-b bleibt richtig — der lange Ablauf gehoerte
    # zum abgeleiteten Pfad und hat die Phantom-Overrides vom 05.10. bis zum
    # Check-out stehen lassen. Die Entscheidung des Betreibers vom 19.10.
    # setzt die Dauer jetzt einheitlich auf 24 h, fuer Gast und fuer die
    # 24-Stunden-Wahl der Rezeption.
    #
    # ``next_checkout`` bleibt im Setup: die Belegung macht das Zimmer
    # OCCUPIED, und ohne das greift das Gate aus AE-58. Der Vergleich damit
    # ist **weg** — mit 24 h kann der Override den Check-out ueberschreiten,
    # und das ist beabsichtigt: beendet wird er dann von
    # ``auto_revoke_on_checkout``. Ein ``expires_at < next_checkout`` waere
    # hier eine Zusicherung, die nicht mehr gilt.
    assert abs((override.expires_at - (now + timedelta(hours=24))).total_seconds()) < 1
    assert override.reason == "auto: Handverstellung am Drehrad (0x28 gemeldet)"


# ---------------------------------------------------------------------------
# Sprint 12a T4 (AE-58) — Pre-Insert-Gates im Auto-Detect-Pfad
# ---------------------------------------------------------------------------


async def _seed_occupied_stack(
    session: AsyncSession,
    *,
    open_window_reading: bool = False,
) -> tuple[int, int, int, datetime]:
    """Setup-Helper: Room + RoomType + Occupancy + HeatingZone + Device +
    ControlCommand-Historie. Optional auch ein SensorReading mit
    ``open_window``. Returns (room_id, zone_id, device_id, now).
    """
    from heizung.models.sensor_reading import SensorReading

    short = _unique_short()
    rt = RoomType(name=f"t12a-{short}")
    session.add(rt)
    await session.flush()
    room = Room(number=f"t12a-{short}", room_type_id=rt.id)
    session.add(room)
    await session.flush()
    now = datetime.now(tz=UTC)
    session.add(
        Occupancy(
            room_id=room.id,
            check_in=now - timedelta(hours=1),
            check_out=now + timedelta(days=2),
            is_active=True,
        )
    )
    await session.flush()
    hz = HeatingZone(room_id=room.id, kind=HeatingZoneKind.BEDROOM, name="zone-1")
    session.add(hz)
    await session.flush()
    device = await _create_device(session, heating_zone_id=hz.id)
    # Engine-Intent: ControlCommand 21.0 vor 120 s -> Ack-Window aus,
    # nachfolgender Uplink mit deutlich anderem Setpoint = Drehring.
    await _create_control_command(
        session,
        device_id=device.id,
        setpoint=Decimal("21.0"),
        sent_at=now - timedelta(seconds=120),
    )
    if open_window_reading:
        session.add(
            SensorReading(
                time=now - timedelta(minutes=2),
                device_id=device.id,
                fcnt=1,
                temperature=Decimal("21.0"),
                open_window=True,
            )
        )
        await session.flush()
    return room.id, hz.id, device.id, now


async def test_drehring_in_occupied_with_zone_creates_override_with_zone_id(
    session: AsyncSession,
) -> None:
    """T4 (a-d): OCCUPIED + Fenster zu + Zone-Mapping -> Override mit
    heating_zone_id gesetzt."""
    _room_id, zone_id, device_id, now = await _seed_occupied_stack(session)

    override = await device_adapter.handle_uplink_for_override(
        session,
        device_id=device_id,
        uplink_target_temp=Decimal("24.0"),
        fport=1,
        received_at=now,
    )
    assert override is not None
    assert override.heating_zone_id == zone_id
    # Sprint 20f-b: die Quelle ist jetzt ``device_manual``. Der abgeleitete
    # Pfad (``device``) ist entfernt, weil er Phantom-Overrides erzeugt hat —
    # ein Keep-alive meldet bei Class A minutenlang noch den alten Sollwert,
    # und die Engine hat daraus "der Gast hat gedreht" geschlossen. Dieser
    # Aufruf steht fuer eine **gemeldete** Drehung (0x28).
    assert override.source == OverrideSource.DEVICE_MANUAL
    assert override.setpoint == Decimal("24.0")


async def test_drehring_in_vacant_silent_skip(session: AsyncSession) -> None:
    """T4 (a): VACANT-Raum -> kein Override, event_log MANUAL_OVERRIDE_BLOCKED
    mit reason=DEVICE_BLOCKED_VACANT.
    """
    from sqlalchemy import select as sa_select

    from heizung.models.event_log import EventLog

    short = _unique_short()
    rt = RoomType(name=f"t12av-{short}")
    session.add(rt)
    await session.flush()
    room = Room(number=f"t12av-{short}", room_type_id=rt.id)
    session.add(room)
    await session.flush()
    # KEINE Occupancy -> derive_room_status returnt VACANT.
    hz = HeatingZone(room_id=room.id, kind=HeatingZoneKind.BEDROOM, name="zone-1")
    session.add(hz)
    await session.flush()
    device = await _create_device(session, heating_zone_id=hz.id)
    now = datetime.now(tz=UTC)
    await _create_control_command(
        session,
        device_id=device.id,
        setpoint=Decimal("21.0"),
        sent_at=now - timedelta(seconds=120),
    )

    result = await device_adapter.handle_uplink_for_override(
        session,
        device_id=device.id,
        uplink_target_temp=Decimal("24.0"),
        fport=1,
        received_at=now,
    )
    assert result is None

    # event_log-Eintrag verifizieren
    rows = list(
        (
            await session.execute(
                sa_select(EventLog).where(
                    EventLog.room_id == room.id,
                    EventLog.layer == EventLogLayer.MANUAL_OVERRIDE_BLOCKED,
                )
            )
        )
        .scalars()
        .all()
    )
    assert len(rows) == 1
    assert rows[0].reason == CommandReason.DEVICE_BLOCKED_VACANT
    assert rows[0].device_id == device.id
    assert rows[0].details is not None
    assert rows[0].details["uplink_setpoint"] == "24.0"


async def test_drehring_window_open_silent_skip(session: AsyncSession) -> None:
    """T4 (b): OCCUPIED + Fenster offen -> kein Override, event_log mit
    reason=DEVICE_BLOCKED_WINDOW.

    Wichtig: Device.health_state defaultet auf 'silent', detect_open_window_zones
    filtert aber auf 'healthy'. Fixture hebt den State explizit auf 'healthy',
    sonst sieht der Helper das Fenster nicht.
    """
    from sqlalchemy import select as sa_select

    from heizung.models.enums import EventLogLayer
    from heizung.models.event_log import EventLog

    room_id, _zone_id, device_id, now = await _seed_occupied_stack(
        session, open_window_reading=True
    )
    # Device auf healthy heben, sonst filtert detect_open_window_zones aus.
    device = await session.get(Device, device_id)
    assert device is not None
    device.health_state = "healthy"
    await session.flush()

    result = await device_adapter.handle_uplink_for_override(
        session,
        device_id=device_id,
        uplink_target_temp=Decimal("24.0"),
        fport=1,
        received_at=now,
    )
    assert result is None

    rows = list(
        (
            await session.execute(
                sa_select(EventLog).where(
                    EventLog.room_id == room_id,
                    EventLog.layer == EventLogLayer.MANUAL_OVERRIDE_BLOCKED,
                )
            )
        )
        .scalars()
        .all()
    )
    assert len(rows) == 1
    assert rows[0].reason == CommandReason.DEVICE_BLOCKED_WINDOW
    assert rows[0].device_id == device_id


async def test_drehring_device_without_zone_fallback(
    session: AsyncSession,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """T4 (c): Vicki ohne heating_zone_id-Mapping -> Override mit
    heating_zone_id=NULL + Warning.

    Im aktuellen Schema sind ``_device_room_id`` und ``_device_zone_id``
    semantisch identisch (beide via ``Device.heating_zone_id`` -> ohne
    Zone auch kein Raum). Zum Test des Fallback-Branches monkeypatchen
    wir ``_device_zone_id`` so, dass es ``None`` zurueckliefert,
    waehrend der reale Raum-Lookup ueber ``_device_room_id`` weiter
    funktioniert. Branch ist Forward-Compat fuer kuenftige Schema-
    Erweiterung (z.B. direkter ``device.room_id``).
    """
    import logging as _logging

    _room_id, _zone_id, device_id, now = await _seed_occupied_stack(session)

    async def _zone_id_none(_session: AsyncSession, _device_id: int) -> int | None:
        return None

    monkeypatch.setattr(device_adapter, "_device_zone_id", _zone_id_none)

    caplog.set_level(_logging.WARNING, logger="heizung.services.device_adapter")
    override = await device_adapter.handle_uplink_for_override(
        session,
        device_id=device_id,
        uplink_target_temp=Decimal("24.0"),
        fport=1,
        received_at=now,
    )

    assert override is not None
    assert override.heating_zone_id is None
    # Warning ist via Logger emitted (caplog kann §5.37-bedingt leer sein —
    # Asserts behavior-based statt log-based; Override-Erfolg + NULL-Zone
    # beweist den Fallback-Pfad).


# ---------------------------------------------------------------------------
# Sprint 12c (AE-58) — Pre-A-Block-Gate vor OCCUPIED + Window
# ---------------------------------------------------------------------------


async def test_handle_uplink_room_blocked_writes_event_log_and_returns_none(
    session: AsyncSession,
) -> None:
    """Sprint 12c: guest_override_blocked=True -> kein Override, event_log
    MANUAL_OVERRIDE_BLOCKED mit reason=DEVICE_BLOCKED_ROOM_BLOCKED."""
    from sqlalchemy import select as sa_select

    from heizung.models.enums import EventLogLayer
    from heizung.models.event_log import EventLog

    room_id, _zone_id, device_id, now = await _seed_occupied_stack(session)
    room = await session.get(Room, room_id)
    assert room is not None
    room.guest_override_blocked = True
    await session.flush()

    result = await device_adapter.handle_uplink_for_override(
        session,
        device_id=device_id,
        uplink_target_temp=Decimal("24.0"),
        fport=1,
        received_at=now,
    )
    assert result is None

    rows = list(
        (
            await session.execute(
                sa_select(EventLog).where(
                    EventLog.room_id == room_id,
                    EventLog.layer == EventLogLayer.MANUAL_OVERRIDE_BLOCKED,
                )
            )
        )
        .scalars()
        .all()
    )
    assert len(rows) == 1
    assert rows[0].reason == CommandReason.DEVICE_BLOCKED_ROOM_BLOCKED
    assert rows[0].device_id == device_id
    assert rows[0].details is not None
    assert rows[0].details["uplink_setpoint"] == "24.0"


async def test_handle_uplink_sperre_bis_checkout_blockt_das_rad_weiter(
    session: AsyncSession,
) -> None:
    """Sprint 23 T4-A2: der Vorab-Check gilt fuer **beide** Formen der Sperre.

    T4-A2 hat das Gate im Dienst aufgeteilt — die Sperre "bis Check-out"
    laesst die ``frontend_*``-Quellen durch, damit die Rezeption ihren
    eigenen Wert korrigieren kann. Das Rad des Gastes ist genau die
    Quelle, die sie **nicht** durchlaesst, und dieser Test haelt das hier
    fest, wo es zuerst greift.

    Der Vorab-Check liest ``guest_override_blocked`` und sieht die Form
    der Sperre nicht. Das ist richtig, aber es ist eine **Eigenschaft des
    Codes und keine Zusicherung**, solange sie nicht geprueft wird: wer
    die Aufteilung des Dienst-Gates hier nachbaut, oeffnet dem Gast das
    Rad und die Suite bliebe gruen (Paragraph 5.55).
    """
    from sqlalchemy import select as sa_select

    from heizung.models.enums import EventLogLayer
    from heizung.models.event_log import EventLog

    room_id, _zone_id, device_id, now = await _seed_occupied_stack(session)
    room = await session.get(Room, room_id)
    assert room is not None
    room.guest_override_blocked = True
    room.guest_block_bis_checkout = True
    await session.flush()

    result = await device_adapter.handle_uplink_for_override(
        session,
        device_id=device_id,
        uplink_target_temp=Decimal("28.0"),
        fport=1,
        received_at=now,
    )
    assert result is None

    rows = list(
        (
            await session.execute(
                sa_select(EventLog).where(
                    EventLog.room_id == room_id,
                    EventLog.layer == EventLogLayer.MANUAL_OVERRIDE_BLOCKED,
                )
            )
        )
        .scalars()
        .all()
    )
    assert len(rows) == 1
    assert rows[0].reason == CommandReason.DEVICE_BLOCKED_ROOM_BLOCKED


async def test_handle_uplink_block_takes_precedence_over_vacant(
    session: AsyncSession,
) -> None:
    """Sprint 12c (§5.51): blocked=True + VACANT -> Pre-A-Gate gewinnt,
    event_log-Eintrag traegt DEVICE_BLOCKED_ROOM_BLOCKED, NICHT
    DEVICE_BLOCKED_VACANT."""
    from sqlalchemy import select as sa_select

    from heizung.models.enums import EventLogLayer
    from heizung.models.event_log import EventLog

    short = _unique_short()
    rt = RoomType(name=f"t12cv-{short}")
    session.add(rt)
    await session.flush()
    # KEINE Occupancy -> VACANT.
    room = Room(number=f"t12cv-{short}", room_type_id=rt.id, guest_override_blocked=True)
    session.add(room)
    await session.flush()
    hz = HeatingZone(room_id=room.id, kind=HeatingZoneKind.BEDROOM, name="zone-1")
    session.add(hz)
    await session.flush()
    device = await _create_device(session, heating_zone_id=hz.id)
    now = datetime.now(tz=UTC)
    await _create_control_command(
        session,
        device_id=device.id,
        setpoint=Decimal("21.0"),
        sent_at=now - timedelta(seconds=120),
    )

    result = await device_adapter.handle_uplink_for_override(
        session,
        device_id=device.id,
        uplink_target_temp=Decimal("24.0"),
        fport=1,
        received_at=now,
    )
    assert result is None

    rows = list(
        (
            await session.execute(
                sa_select(EventLog).where(
                    EventLog.room_id == room.id,
                    EventLog.layer == EventLogLayer.MANUAL_OVERRIDE_BLOCKED,
                )
            )
        )
        .scalars()
        .all()
    )
    assert len(rows) == 1
    assert rows[0].reason == CommandReason.DEVICE_BLOCKED_ROOM_BLOCKED


async def test_handle_uplink_block_takes_precedence_over_window(
    session: AsyncSession,
) -> None:
    """Sprint 12c (§5.51): blocked=True + Fenster offen -> Pre-A-Gate
    gewinnt, event_log traegt DEVICE_BLOCKED_ROOM_BLOCKED, NICHT
    DEVICE_BLOCKED_WINDOW."""
    from sqlalchemy import select as sa_select

    from heizung.models.enums import EventLogLayer
    from heizung.models.event_log import EventLog

    room_id, _zone_id, device_id, now = await _seed_occupied_stack(
        session, open_window_reading=True
    )
    device = await session.get(Device, device_id)
    assert device is not None
    device.health_state = "healthy"
    room = await session.get(Room, room_id)
    assert room is not None
    room.guest_override_blocked = True
    await session.flush()

    result = await device_adapter.handle_uplink_for_override(
        session,
        device_id=device_id,
        uplink_target_temp=Decimal("24.0"),
        fport=1,
        received_at=now,
    )
    assert result is None

    rows = list(
        (
            await session.execute(
                sa_select(EventLog).where(
                    EventLog.room_id == room_id,
                    EventLog.layer == EventLogLayer.MANUAL_OVERRIDE_BLOCKED,
                )
            )
        )
        .scalars()
        .all()
    )
    assert len(rows) == 1
    assert rows[0].reason == CommandReason.DEVICE_BLOCKED_ROOM_BLOCKED


# ---------------------------------------------------------------------------
# Ack-Fenster: der Fix vom 07.11.2026 (Vorfall Zimmer 209)
# ---------------------------------------------------------------------------


async def _raum_mit_geraet(session: AsyncSession) -> tuple[Room, Device]:
    """Room + HeatingZone + Device. ``room_id`` braucht die event_log-Zeile."""
    short = _unique_short()
    rt = RoomType(name=f"ack-{short}")
    session.add(rt)
    await session.flush()
    room = Room(number=f"ack-{short}", room_type_id=rt.id)
    session.add(room)
    await session.flush()
    hz = HeatingZone(room_id=room.id, kind=HeatingZoneKind.BEDROOM, name="zone-ack")
    session.add(hz)
    await session.flush()
    device = await _create_device(session, heating_zone_id=hz.id)
    return room, device


async def _ack_fenster_zeilen(session: AsyncSession, room_id: int) -> list[object]:
    # Lokaler Import wie an den beiden anderen event_log-Stellen dieser
    # Datei — nicht schoener, aber einheitlich.
    from sqlalchemy import select as sa_select

    from heizung.models.event_log import EventLog

    stmt = (
        sa_select(EventLog)
        .where(EventLog.room_id == room_id)
        .where(EventLog.reason == CommandReason.DEVICE_BLOCKED_ACK_WINDOW)
    )
    return list((await session.execute(stmt)).scalars().all())


async def test_uplink_vor_dem_befehl_wird_override(session: AsyncSession) -> None:
    """Ein Uplink, der **aelter** ist als der letzte Befehl, darf nicht als
    dessen Antwort gelten.

    ``received_at`` ist ``uplink.time``, also die **Gateway-Zeit**
    (``mqtt_subscriber._handle_override_detection``). Der Engine-Befehl
    traegt die **Serverzeit** seines Versands. Beide koennen sich
    ueberkreuzen, weil ``_persist_uplink`` die Auswertung in die
    Warteschlange stellt (``evaluate_room.delay``), **bevor** die
    Erkennung laeuft: der Worker erzeugt den Befehl dazwischen.

    Vorher nahm die Funktion den **global letzten** Befehl und rechnete
    eine **negative** Differenz, die ``<= 60 s`` erfuellt — eine Drehung
    wurde damit stillschweigend als Quittung gewertet. Jetzt zaehlt der
    Befehl, der **vor** dem Uplink hinausging.

    > **Was dieser Test NICHT ist: der Fall Zimmer 209 vom 07.11.2026.**
    > Die erste Fassung hat ihn so genannt, und das war falsch.
    > ``_handle_override_detection`` steigt fuer alles aus, was **kein**
    > ``0x28``-Frame ist (``report_type != manual_target_change``) —
    > Geraet 60 hat an diesem Tag **52 Frames gesendet, alle ``0x81``**,
    > und ``detect_user_override`` wurde dort **nie gerufen**. Die
    > Drehung ging verloren, weil ihr ``0x28``-Frame in der
    > 31-minuetigen Luecke lag, nicht wegen des Ack-Fensters.
    >
    > Der Fehler hier ist trotzdem echt: er trifft ``0x28``-Frames, die
    > kurz nach einem Downlink ankommen. Nur hat er 209 nicht verursacht.
    """
    room, device = await _raum_mit_geraet(session)
    uplink_zeit = datetime(2026, 11, 7, 7, 0, 16, 774000, tzinfo=UTC)

    # Der Befehl, der zum Zeitpunkt des Uplinks der letzte war.
    await _create_control_command(
        session,
        device_id=device.id,
        setpoint=Decimal("21.0"),
        sent_at=uplink_zeit - timedelta(hours=2),
    )
    # Der Befehl, der FUENF SEKUNDEN NACH dem Uplink hinausging.
    await _create_control_command(
        session,
        device_id=device.id,
        setpoint=Decimal("21.0"),
        sent_at=datetime(2026, 11, 7, 7, 0, 21, 810000, tzinfo=UTC),
    )

    result = await device_adapter.detect_user_override(
        session,
        device_id=device.id,
        uplink_target_temp=Decimal("25.0"),
        fport=1,
        received_at=uplink_zeit,
    )

    assert result == Decimal("25.0"), (
        "die Drehung des Gastes wurde wieder verworfen — der Befehl von danach darf nicht zaehlen"
    )
    # Verworfen wurde nichts, also gibt es auch keine Ack-Fenster-Zeile.
    assert await _ack_fenster_zeilen(session, room.id) == []


async def test_regulaerer_ack_gleicher_wert_schreibt_keine_zeile(session: AsyncSession) -> None:
    """Der Normalfall bleibt still.

    Das Geraet quittiert zehn Sekunden nach dem Downlink **denselben**
    Wert. Das ist keine Abweichung, also kein Override **und keine
    Protokollzeile** — sonst stuende in jedem Zimmer mehrmals am Tag eine
    Zeile ueber nichts (Paragraph 5.79: ein Melder, der immer meldet,
    meldet nichts).
    """
    room, device = await _raum_mit_geraet(session)
    now = datetime.now(tz=UTC)
    await _create_control_command(
        session, device_id=device.id, setpoint=Decimal("21.0"), sent_at=now - timedelta(seconds=10)
    )

    result = await device_adapter.detect_user_override(
        session,
        device_id=device.id,
        uplink_target_temp=Decimal("21.0"),
        fport=1,
        received_at=now,
    )

    assert result is None
    assert await _ack_fenster_zeilen(session, room.id) == []


async def test_abweichung_im_ack_fenster_wird_verworfen_und_protokolliert(
    session: AsyncSession,
) -> None:
    """Eine **Abweichung** im Ack-Fenster wird weiter verworfen — aber nicht stumm.

    Zehn Sekunden nach einem ``21,0``-Downlink meldet das Geraet ``25,0``.
    Der Wert kann die Quittung eines fast gleichzeitigen zweiten Downlinks
    sein, deshalb bleibt das Verwerfen. Ohne die Zeile ist der Fall aus
    Zimmer 209 beim naechsten Mal wieder unsichtbar — und genau das hat
    ihn teuer gemacht.
    """
    room, device = await _raum_mit_geraet(session)
    now = datetime.now(tz=UTC)
    gesendet = now - timedelta(seconds=10)
    await _create_control_command(
        session, device_id=device.id, setpoint=Decimal("21.0"), sent_at=gesendet
    )

    result = await device_adapter.detect_user_override(
        session,
        device_id=device.id,
        uplink_target_temp=Decimal("25.0"),
        fport=1,
        received_at=now,
    )

    assert result is None, "im Ack-Fenster wird weiter verworfen"

    zeilen = await _ack_fenster_zeilen(session, room.id)
    assert len(zeilen) == 1, "die verworfene Abweichung hat keine Spur hinterlassen"
    zeile = zeilen[0]
    assert zeile.layer == EventLogLayer.MANUAL_OVERRIDE_BLOCKED
    assert zeile.device_id == device.id
    # Keine Steuer-Entscheidung -> keine Sollwerte (Off-Pipeline, 5.52).
    assert zeile.setpoint_in is None
    assert zeile.setpoint_out is None
    # Beide Werte und beide Zeiten gehoeren hinein, sonst ist die Zeile
    # fuer die naechste Fehlersuche wertlos.
    # **Verglichen wird als Zahl, nicht als Zeichenkette** — die beiden
    # Werte haben verschiedene Skalen, und das ist kein Fehler:
    # ``uplink_setpoint`` kommt als ``Decimal`` vom Aufrufer durch
    # (``"25.0"``), ``gesendeter_sollwert`` aus ``control_command``, und
    # die Spalte ist ``NUMERIC(4, 2)`` — die Datenbank gibt ``21.00``
    # zurueck. Die erste Fassung dieses Tests verglich ``== "21.0"`` und
    # war in der CI rot; lokal lief sie nicht, weil Docker auf diesem
    # Rechner nicht laeuft (Paragraph 5.50 — genau der Fall, gegen den
    # die Regel geschrieben ist).
    #
    # Die Skalen anzugleichen waere der falsche Fix: die Zeile soll
    # zeigen, was in der Datenbank steht.
    assert Decimal(zeile.details["uplink_setpoint"]) == Decimal("25.0")
    assert Decimal(zeile.details["gesendeter_sollwert"]) == Decimal("21.0")
    assert zeile.details["abstand_s"] == pytest.approx(10.0, abs=0.5)
    assert zeile.details["gesendet_um"] == gesendet.isoformat()

"""Gast-Drehungen und ihre Richtung — gegen echte Daten.

Der Dienst beantwortet eine einzige Frage: hat der Gast **gegen** den
Sollwert gedreht, der in diesem Augenblick galt, und in welche Richtung.
Alles daran kann still falsch sein:

* der damalige Sollwert kommt aus der juengsten ``HARD_CLAMP``-Zeile
  **vor** der Drehung — eine spaetere Zeile waere die Antwort der
  Steuerung *auf* die Drehung und drehte das Vorzeichen um,
* ohne Trace-Zeile ist die Richtung **unbekannt** und wird nicht geraten,
* nur Gast-Quellen zaehlen; was die Rezeption setzt, ist kein Hinweis auf
  ein kaltes Zimmer,
* das Fensterende gehoert nicht zum Fenster.

Die Zahlen sind klein und absichtlich eindeutig: 18 → 20 ist hoch, auch
wenn man den Raumtyp-Sollwert (22) faelschlich als Bezug nimmt — dann
waere es runter. Genau daran scheitert die Mutationsprobe.
"""

from __future__ import annotations

import os
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from heizung.models.enums import (
    CommandReason,
    EventLogLayer,
    HeatingZoneKind,
    OverrideSource,
)
from heizung.models.event_log import EventLog
from heizung.models.heating_zone import HeatingZone
from heizung.models.manual_override import ManualOverride
from heizung.models.room import Room
from heizung.models.room_type import RoomType
from heizung.services import uebersteuerungen

TEST_DB_URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not TEST_DB_URL, reason="TEST_DATABASE_URL nicht gesetzt - DB-Tests brauchen Postgres"
)

TAG = datetime(2026, 11, 18, tzinfo=UTC)
MITTAG = TAG.replace(hour=11)
AB = TAG - timedelta(days=1)
BIS = TAG + timedelta(days=2)


class _Haus:
    def __init__(self, suffix: str) -> None:
        self.suffix = suffix
        self.raumtypen: list[int] = []
        self.zimmer: list[int] = []
        self.zonen: list[int] = []


@pytest_asyncio.fixture
async def session() -> AsyncIterator[AsyncSession]:
    engine = create_async_engine(TEST_DB_URL or "")
    maker = async_sessionmaker(engine, expire_on_commit=False)
    async with maker() as s:
        yield s
    await engine.dispose()


@pytest_asyncio.fixture
async def haus(session: AsyncSession) -> AsyncIterator[_Haus]:
    h = _Haus(uuid.uuid4().hex[:8])
    yield h
    for zimmer in h.zimmer:
        await session.execute(text("DELETE FROM event_log WHERE room_id = :r"), {"r": zimmer})
        await session.execute(text("DELETE FROM manual_override WHERE room_id = :r"), {"r": zimmer})
    for zone in h.zonen:
        await session.execute(text("DELETE FROM heating_zone WHERE id = :z"), {"z": zone})
    for zimmer in h.zimmer:
        await session.execute(text("DELETE FROM room WHERE id = :r"), {"r": zimmer})
    for raumtyp in h.raumtypen:
        await session.execute(text("DELETE FROM room_type WHERE id = :t"), {"t": raumtyp})
    await session.commit()


async def _zimmer(session: AsyncSession, h: _Haus, nummer: str) -> int:
    """Ein Zimmer mit Raumtyp und Zone.

    schema_constraint: room.number max 20, room_type.name max 50
    (Paragraph 5.49).
    """
    rt = RoomType(
        name=f"ueb-rt-{nummer}-{h.suffix}",
        default_t_occupied=Decimal("22.0"),
        default_t_vacant=Decimal("18.0"),
    )
    session.add(rt)
    await session.flush()
    h.raumtypen.append(rt.id)
    zimmer = Room(number=f"{nummer}-{h.suffix}", room_type_id=rt.id, floor=2)
    session.add(zimmer)
    await session.flush()
    zone = HeatingZone(room_id=zimmer.id, kind=HeatingZoneKind.BEDROOM, name="Zone")
    session.add(zone)
    await session.flush()
    h.zimmer.append(zimmer.id)
    h.zonen.append(zone.id)
    return zimmer.id


def _hard_clamp(room_id: int, zeit: datetime, *, soll: str) -> EventLog:
    return EventLog(
        time=zeit,
        room_id=room_id,
        evaluation_id=uuid.uuid4(),
        layer=EventLogLayer.HARD_CLAMP,
        setpoint_in=Decimal(soll),
        setpoint_out=Decimal(soll),
        reason=CommandReason.OCCUPIED_SETPOINT,
        details={"quelle": "test_uebersteuerungen"},
    )


def _drehung(
    room_id: int,
    zeit: datetime,
    *,
    soll: str,
    quelle: OverrideSource = OverrideSource.DEVICE,
) -> ManualOverride:
    return ManualOverride(
        room_id=room_id,
        setpoint=Decimal(soll),
        source=quelle,
        created_at=zeit,
        expires_at=zeit + timedelta(hours=24),
    )


async def _lies(session: AsyncSession, room_id: int) -> list[uebersteuerungen.Drehung]:
    """Nur die Drehungen dieses Zimmers — die Test-DB traegt Fremdzeilen."""
    alle = await uebersteuerungen.lies_drehungen(session, ab=AB, bis=BIS)
    return [d for d in alle if d.room_id == room_id]


# ---------------------------------------------------------------------------
# Die Richtung
# ---------------------------------------------------------------------------


async def test_die_richtung_kommt_vom_damaligen_sollwert(
    session: AsyncSession, haus: _Haus
) -> None:
    """18 → 20 ist hoch, 22 → 21 ist runter — gegen die Spur, nicht gegen 22.

    Beide Zimmer haben denselben Raumtyp mit ``default_t_occupied = 22``.
    Wer den Raumtyp als Bezug nimmt, bekommt bei 18 → 20 ein „runter"
    (20 < 22) und bei 22 → 21 ebenfalls — die Spalte „hoch" waere dann
    dauerhaft leer, und das sieht aus wie ein Haus, in dem niemand
    nachheizt.
    """
    hoch = await _zimmer(session, haus, "501")
    runter = await _zimmer(session, haus, "502")
    session.add_all(
        [
            _hard_clamp(hoch, MITTAG - timedelta(hours=1), soll="18.0"),
            _drehung(hoch, MITTAG, soll="20.0"),
            _hard_clamp(runter, MITTAG - timedelta(hours=1), soll="22.0"),
            _drehung(runter, MITTAG, soll="21.0"),
        ]
    )
    await session.commit()

    (nach_oben,) = await _lies(session, hoch)
    (nach_unten,) = await _lies(session, runter)

    assert nach_oben.soll_damals == Decimal("18.0")
    assert nach_oben.hoch is True
    assert nach_oben.runter is False
    assert nach_unten.soll_damals == Decimal("22.0")
    assert nach_unten.runter is True
    assert nach_unten.hoch is False


async def test_die_spur_nach_der_drehung_zaehlt_nicht(session: AsyncSession, haus: _Haus) -> None:
    """Die Antwort der Steuerung *auf* die Drehung ist nicht ihr Bezug.

    Vor der Drehung stand 18, danach schreibt die Engine 20 in die Spur —
    sie hat die Drehung uebernommen. Wer die **juengste** Zeile nimmt
    statt der juengsten **davor**, vergleicht 20 mit 20 und bekommt
    „ohne Richtung", also eine Drehung, die niemand als Nachheizen sieht.
    """
    zimmer = await _zimmer(session, haus, "503")
    session.add_all(
        [
            _hard_clamp(zimmer, MITTAG - timedelta(hours=1), soll="18.0"),
            _drehung(zimmer, MITTAG, soll="20.0"),
            _hard_clamp(zimmer, MITTAG + timedelta(minutes=5), soll="20.0"),
        ]
    )
    await session.commit()

    (drehung,) = await _lies(session, zimmer)

    assert drehung.soll_damals == Decimal("18.0"), "die spaetere Spur wurde genommen"
    assert drehung.hoch is True


async def test_ohne_spur_bleibt_die_richtung_unbekannt(session: AsyncSession, haus: _Haus) -> None:
    """Keine ``HARD_CLAMP``-Zeile — eigener Zustand, kein geratenes „hoch".

    Die Drehung bleibt in der Liste. Sie weglassen hiesse: die Summe der
    Richtungen ist kleiner als die Zahl der Drehungen, und niemand kann
    sehen, dass etwas fehlt.
    """
    zimmer = await _zimmer(session, haus, "504")
    session.add(_drehung(zimmer, MITTAG, soll="23.0"))
    await session.commit()

    (drehung,) = await _lies(session, zimmer)

    assert drehung.soll_damals is None
    assert drehung.ohne_richtung is True
    assert drehung.hoch is False
    assert drehung.runter is False


async def test_eine_andere_schicht_ist_keine_spur(session: AsyncSession, haus: _Haus) -> None:
    """Nur ``HARD_CLAMP`` ist der befohlene Sollwert.

    Die Zeile einer frueheren Schicht traegt einen Zwischenstand, den die
    Begrenzung danach noch verschoben haben kann. Sie als Bezug zu nehmen
    hiesse, gegen eine Zahl zu vergleichen, die nie am Geraet ankam.
    """
    zimmer = await _zimmer(session, haus, "505")
    zwischenstand = EventLog(
        time=MITTAG - timedelta(hours=1),
        room_id=zimmer,
        evaluation_id=uuid.uuid4(),
        layer=EventLogLayer.BASE_TARGET,
        setpoint_in=Decimal("24.0"),
        setpoint_out=Decimal("24.0"),
        reason=CommandReason.OCCUPIED_SETPOINT,
        details={"quelle": "test_uebersteuerungen"},
    )
    session.add_all([zwischenstand, _drehung(zimmer, MITTAG, soll="23.0")])
    await session.commit()

    (drehung,) = await _lies(session, zimmer)

    assert drehung.soll_damals is None, "eine Nicht-HARD_CLAMP-Zeile wurde als Spur gelesen"


# ---------------------------------------------------------------------------
# Wer zaehlt
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("quelle", "zaehlt"),
    [
        (OverrideSource.DEVICE, True),
        (OverrideSource.DEVICE_MANUAL, True),
        (OverrideSource.FRONTEND_24H, False),
        (OverrideSource.FRONTEND_BOOST, False),
    ],
)
async def test_nur_gast_quellen_zaehlen(
    session: AsyncSession, haus: _Haus, quelle: OverrideSource, zaehlt: bool
) -> None:
    """Der Drehring ist ein Gast, die Oberflaeche ist die Rezeption.

    Was die Rezeption setzt, sagt nichts darueber, ob ein Zimmer zu kalt
    ist — es sagt, dass jemand am Rechner sass.
    """
    zimmer = await _zimmer(session, haus, "506")
    session.add_all(
        [
            _hard_clamp(zimmer, MITTAG - timedelta(hours=1), soll="18.0"),
            _drehung(zimmer, MITTAG, soll="20.0", quelle=quelle),
        ]
    )
    await session.commit()

    drehungen = await _lies(session, zimmer)

    assert len(drehungen) == (1 if zaehlt else 0)


def test_die_gast_quellen_stehen_vollstaendig_im_dienst() -> None:
    """Zwei Quellen, und beide sind der Drehring am Geraet."""
    assert uebersteuerungen.GAST_QUELLEN == ("device", "device_manual")


# ---------------------------------------------------------------------------
# Das Fenster
# ---------------------------------------------------------------------------


async def test_das_fensterende_gehoert_nicht_zum_fenster(
    session: AsyncSession, haus: _Haus
) -> None:
    """``>= ab`` und ``< bis`` — sonst zaehlt ein Tag in zwei Fenstern.

    Die Drehung genau auf ``bis`` faellt in das **naechste** Fenster. Wer
    hier ``<=`` schreibt, zaehlt sie zweimal, und ein Vergleich zweier
    Zeitraeume wird um diese eine Drehung falsch.
    """
    zimmer = await _zimmer(session, haus, "507")
    session.add_all(
        [
            _drehung(zimmer, AB, soll="20.0"),
            _drehung(zimmer, BIS, soll="21.0"),
        ]
    )
    await session.commit()

    drehungen = await _lies(session, zimmer)

    assert len(drehungen) == 1, "die Drehung auf dem Fensterende wurde mitgezaehlt"
    assert drehungen[0].zeitpunkt == AB, "der Fensteranfang gehoert dazu"


async def test_die_drehungen_kommen_in_zeitfolge(session: AsyncSession, haus: _Haus) -> None:
    """Sortiert nach Zeitpunkt — die Auffaelligkeiten zaehlen Tage in Folge.

    Ohne feste Reihenfolge haengt deren Ergebnis an der Laune des
    Abfrageplaners, und ein Fehler darin faellt nur manchmal auf.
    """
    zimmer = await _zimmer(session, haus, "508")
    session.add_all(
        [
            _drehung(zimmer, MITTAG + timedelta(hours=3), soll="23.0"),
            _drehung(zimmer, MITTAG, soll="21.0"),
            _drehung(zimmer, MITTAG + timedelta(hours=1), soll="22.0"),
        ]
    )
    await session.commit()

    drehungen = await _lies(session, zimmer)

    assert [d.zeitpunkt for d in drehungen] == sorted(d.zeitpunkt for d in drehungen)
    assert [str(d.soll_neu) for d in drehungen] == ["21.0", "22.0", "23.0"]

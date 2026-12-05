"""Vergleich nach Etage, Himmelsrichtung, Raumtyp — gegen echte Daten.

Jede Zusicherung hier haengt an einem Nenner, und ein falscher Nenner
sieht wie eine Messung aus. Geprueft wird deshalb genau das:

* **belegt mit belegt** — ein freies Zimmer auf 18 Grad darf eine Gruppe
  nicht sparsam aussehen lassen,
* **Heizbedarf je Zimmer** — eine Gruppe mit zwei Zimmern und eine mit
  einem, bei gleichem Verbrauch je Zimmer, muessen denselben Wert haben,
* **die Richtung einer Uebersteuerung** kommt vom damaligen Sollwert aus
  dem ``event_log``, nicht von einer festen Zahl,
* **nur Gast-Uebersteuerungen** — was die Rezeption setzt, ist kein
  Hinweis auf ein kaltes Zimmer,
* **NE gehoert zu N** (die Faltung auf vier Himmelsrichtungen).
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

from heizung.models.device import Device
from heizung.models.enums import (
    CommandReason,
    DeviceKind,
    DeviceVendor,
    EventLogLayer,
    HeatingZoneKind,
    OccupancySource,
    Orientation,
    OverrideSource,
)
from heizung.models.event_log import EventLog
from heizung.models.heating_zone import HeatingZone
from heizung.models.manual_override import ManualOverride
from heizung.models.occupancy import Occupancy
from heizung.models.room import Room
from heizung.models.room_type import RoomType
from heizung.models.sensor_reading import SensorReading
from heizung.services import vergleich

TEST_DB_URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not TEST_DB_URL, reason="TEST_DATABASE_URL nicht gesetzt - DB-Tests brauchen Postgres"
)

TAG = datetime(2026, 11, 18, tzinfo=UTC)
MITTAG = TAG.replace(hour=11)
AB = TAG - timedelta(days=1)
BIS = TAG + timedelta(days=2)


class _Haus:
    """Was der Test angelegt hat, zum Aufraeumen und zum Nachsehen."""

    def __init__(self, suffix: str) -> None:
        self.suffix = suffix
        self.raumtypen: list[int] = []
        self.zimmer: list[int] = []
        self.zonen: list[int] = []
        self.geraete: list[int] = []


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
    for geraet in h.geraete:
        await session.execute(
            text("DELETE FROM sensor_reading WHERE device_id = :g"), {"g": geraet}
        )
        await session.execute(text("DELETE FROM device WHERE id = :g"), {"g": geraet})
    for zimmer in h.zimmer:
        await session.execute(text("DELETE FROM event_log WHERE room_id = :r"), {"r": zimmer})
        await session.execute(text("DELETE FROM manual_override WHERE room_id = :r"), {"r": zimmer})
        await session.execute(text("DELETE FROM occupancy WHERE room_id = :r"), {"r": zimmer})
    for zone in h.zonen:
        await session.execute(text("DELETE FROM heating_zone WHERE id = :z"), {"z": zone})
    for zimmer in h.zimmer:
        await session.execute(text("DELETE FROM room WHERE id = :r"), {"r": zimmer})
    for raumtyp in h.raumtypen:
        await session.execute(text("DELETE FROM room_type WHERE id = :t"), {"t": raumtyp})
    await session.commit()


async def _raumtyp(session: AsyncSession, h: _Haus, name: str) -> int:
    rt = RoomType(
        name=f"{name}-{h.suffix}",
        default_t_occupied=Decimal("22.0"),
        default_t_vacant=Decimal("18.0"),
    )
    session.add(rt)
    await session.flush()
    h.raumtypen.append(rt.id)
    return rt.id


async def _zimmer(
    session: AsyncSession,
    h: _Haus,
    *,
    raumtyp_id: int,
    nummer: str,
    etage: int,
    richtung: Orientation | None = None,
) -> tuple[int, int, int]:
    """Zimmer, Zone und Thermostat in einem Griff.

    schema_constraint: room.number max 20, device.dev_eui max 16
    (Paragraph 5.49).
    """
    zimmer = Room(
        number=f"{nummer}-{h.suffix}",
        room_type_id=raumtyp_id,
        floor=etage,
        orientation=richtung,
    )
    session.add(zimmer)
    await session.flush()
    zone = HeatingZone(room_id=zimmer.id, kind=HeatingZoneKind.BEDROOM, name="Zone")
    session.add(zone)
    await session.flush()
    geraet = Device(
        dev_eui=f"v{nummer[:2]}{h.suffix}{uuid.uuid4().hex[:5]}"[:16],
        kind=DeviceKind.THERMOSTAT,
        vendor=DeviceVendor.MCLIMATE,
        model="vicki",
        label=f"{nummer}-{h.suffix}",
        heating_zone_id=zone.id,
    )
    session.add(geraet)
    await session.flush()
    h.zimmer.append(zimmer.id)
    h.zonen.append(zone.id)
    h.geraete.append(geraet.id)
    return zimmer.id, zone.id, geraet.id


def _belegung(room_id: int, *, von: datetime, bis: datetime) -> Occupancy:
    return Occupancy(room_id=room_id, check_in=von, check_out=bis, source=OccupancySource.MANUAL)


def _messung(device_id: int, zeit: datetime, *, ist: str, soll: str, ventil: int) -> SensorReading:
    return SensorReading(
        time=zeit,
        device_id=device_id,
        fcnt=int(zeit.timestamp()) % 60000,
        temperature=Decimal(ist),
        setpoint=Decimal(soll),
        valve_position=ventil,
    )


def _hard_clamp(room_id: int, zeit: datetime, *, soll: str) -> EventLog:
    """Eine ``HARD_CLAMP``-Zeile — das ist der „damalige Sollwert"."""
    return EventLog(
        time=zeit,
        room_id=room_id,
        evaluation_id=uuid.uuid4(),
        layer=EventLogLayer.HARD_CLAMP,
        setpoint_in=Decimal(soll),
        setpoint_out=Decimal(soll),
        reason=CommandReason.OCCUPIED_SETPOINT,
        details={"quelle": "test_vergleich"},
    )


def _uebersteuerung(
    room_id: int, zeit: datetime, *, soll: str, quelle: OverrideSource
) -> ManualOverride:
    return ManualOverride(
        room_id=room_id,
        setpoint=Decimal(soll),
        source=quelle,
        created_at=zeit,
        expires_at=zeit + timedelta(hours=24),
    )


def _gruppe(
    gruppen: list[vergleich.Vergleichsgruppe], schluessel: str
) -> vergleich.Vergleichsgruppe:
    treffer = [g for g in gruppen if g.schluessel == schluessel]
    assert treffer, f"Gruppe {schluessel} fehlt in {[g.schluessel for g in gruppen]}"
    return treffer[0]


# ---------------------------------------------------------------------------
# Belegt mit belegt
# ---------------------------------------------------------------------------


async def test_freie_zimmer_zaehlen_nicht_mit(session: AsyncSession, haus: _Haus) -> None:
    """Ein freies Zimmer auf 18 Grad darf die Etage nicht kuehlen.

    Zwei Zimmer auf derselben Etage: eines belegt bei 22, eines frei bei
    18. Ohne den Belegungsfilter stuende die Etage bei 20 — eine Zahl, die
    es in keinem Zimmer gab, und die die Etage faelschlich als kalt
    zeigt.
    """
    rt = await _raumtyp(session, haus, "vgl-rt")
    belegt, _, g1 = await _zimmer(session, haus, raumtyp_id=rt, nummer="201", etage=2)
    _frei, _, g2 = await _zimmer(session, haus, raumtyp_id=rt, nummer="202", etage=2)
    session.add(_belegung(belegt, von=MITTAG - timedelta(hours=6), bis=MITTAG + timedelta(hours=6)))
    session.add_all(
        [
            _messung(g1, MITTAG, ist="22.0", soll="22.0", ventil=40),
            _messung(g2, MITTAG, ist="18.0", soll="18.0", ventil=0),
        ]
    )
    await session.commit()

    gruppen = await vergleich.lies_vergleich(
        session, gruppierung=vergleich.Gruppierung.ETAGE, ab=AB, bis=BIS
    )
    etage = _gruppe(gruppen, "2")

    assert etage.innen_mittel_c == Decimal("22.0"), "das freie Zimmer wurde mitgerechnet"
    assert etage.messwerte == 1
    assert etage.zimmer_mit_daten == 1
    assert etage.zimmer == 2, "die Zimmerzahl der Gruppe bleibt zwei"


async def test_der_heizbedarf_steht_je_zimmer(session: AsyncSession, haus: _Haus) -> None:
    """Zwei Zimmer wie eines — gleicher Wert, wenn je Zimmer gerechnet wird.

    Etage 3 hat zwei belegte Zimmer mit je einem Messwert, Etage 4 eines.
    Alle drei Ventile stehen auf 50. Als **Summe** haette Etage 3 den
    doppelten Wert und sähe wie die Problem-Etage aus; je Zimmer sind
    beide gleich.
    """
    rt = await _raumtyp(session, haus, "vgl-rt")
    geraete = []
    for nummer, etage in (("301", 3), ("302", 3), ("401", 4)):
        zimmer, _, geraet = await _zimmer(session, haus, raumtyp_id=rt, nummer=nummer, etage=etage)
        session.add(
            _belegung(zimmer, von=MITTAG - timedelta(hours=6), bis=MITTAG + timedelta(hours=6))
        )
        geraete.append(geraet)
    session.add_all([_messung(g, MITTAG, ist="21.0", soll="22.0", ventil=50) for g in geraete])
    await session.commit()

    gruppen = await vergleich.lies_vergleich(
        session, gruppierung=vergleich.Gruppierung.ETAGE, ab=AB, bis=BIS
    )

    drei = _gruppe(gruppen, "3")
    vier = _gruppe(gruppen, "4")
    # 50 % x 10 min = 8,3 Prozentstunden je Zimmer.
    assert drei.heizbedarf_index_je_zimmer == Decimal("8.3")
    assert vier.heizbedarf_index_je_zimmer == drei.heizbedarf_index_je_zimmer
    assert drei.zimmer_mit_daten == 2


async def test_die_etagen_kommen_als_zahl_sortiert(session: AsyncSession, haus: _Haus) -> None:
    """2 vor 10 — nach Text waere es umgekehrt."""
    rt = await _raumtyp(session, haus, "vgl-rt")
    for nummer, etage in (("a10", 10), ("a02", 2)):
        await _zimmer(session, haus, raumtyp_id=rt, nummer=nummer, etage=etage)
    await session.commit()

    gruppen = await vergleich.lies_vergleich(
        session, gruppierung=vergleich.Gruppierung.ETAGE, ab=AB, bis=BIS
    )
    eigene = [g.schluessel for g in gruppen if g.schluessel in {"2", "10"}]

    assert eigene == ["2", "10"]


# ---------------------------------------------------------------------------
# Himmelsrichtung
# ---------------------------------------------------------------------------


async def test_nordost_gehoert_zu_nord(session: AsyncSession, haus: _Haus) -> None:
    """Die Faltung auf vier Richtungen, an ihrem Grenzfall.

    Acht Orientierungen, vier Gruppen, im Uhrzeigersinn: NE zu N, SE zu O.
    Die Zuordnung ist eine Konvention — und genau deshalb gehoert sie in
    einen Test und nicht nur in einen Kommentar.
    """
    rt = await _raumtyp(session, haus, "vgl-rt")
    nord, _, g_nord = await _zimmer(
        session, haus, raumtyp_id=rt, nummer="n01", etage=1, richtung=Orientation.NORTH
    )
    nordost, _, g_no = await _zimmer(
        session, haus, raumtyp_id=rt, nummer="n02", etage=1, richtung=Orientation.NORTH_EAST
    )
    suedost, _, g_so = await _zimmer(
        session, haus, raumtyp_id=rt, nummer="o01", etage=1, richtung=Orientation.SOUTH_EAST
    )
    for zimmer in (nord, nordost, suedost):
        session.add(
            _belegung(zimmer, von=MITTAG - timedelta(hours=6), bis=MITTAG + timedelta(hours=6))
        )
    session.add_all(
        [
            _messung(g_nord, MITTAG, ist="20.0", soll="22.0", ventil=90),
            _messung(g_no, MITTAG, ist="20.0", soll="22.0", ventil=90),
            _messung(g_so, MITTAG, ist="23.0", soll="22.0", ventil=0),
        ]
    )
    await session.commit()

    gruppen = await vergleich.lies_vergleich(
        session, gruppierung=vergleich.Gruppierung.HIMMELSRICHTUNG, ab=AB, bis=BIS
    )

    n = _gruppe(gruppen, "N")
    o = _gruppe(gruppen, "O")
    assert n.zimmer_mit_daten == 2, "Nord und Nordost sind eine Gruppe"
    assert n.innen_mittel_c == Decimal("20.0")
    assert n.bezeichnung == "Nord"
    assert o.zimmer_mit_daten == 1, "Suedost gehoert zu Ost"
    assert [g.schluessel for g in gruppen] == [
        s for s in vergleich.HIMMELSRICHTUNG_REIHE if s in {"N", "O"}
    ], "die Reihenfolge ist die Himmelsrichtung herum, nicht alphabetisch"


async def test_die_zimmerzahl_wird_mitgefaltet(session: AsyncSession, haus: _Haus) -> None:
    """Auch die **Zimmer** einer Himmelsrichtung landen in der Gruppe.

    Zwei Zimmer ohne jede Messung, Nord und Nordost. Bleibt die Zuordnung
    unge­faltet, zaehlt die Gruppe „N" null Zimmer — und die Gruppe stuende
    mit Messwerten, aber ohne Zimmer da. Das sieht nicht nach einem Fehler
    aus, sondern nach einem leeren Haus.
    """
    rt = await _raumtyp(session, haus, "vgl-rt")
    await _zimmer(session, haus, raumtyp_id=rt, nummer="z01", etage=1, richtung=Orientation.NORTH)
    await _zimmer(
        session, haus, raumtyp_id=rt, nummer="z02", etage=1, richtung=Orientation.NORTH_EAST
    )
    await session.commit()

    gruppen = await vergleich.lies_vergleich(
        session, gruppierung=vergleich.Gruppierung.HIMMELSRICHTUNG, ab=AB, bis=BIS
    )
    nord = _gruppe(gruppen, "N")

    assert nord.zimmer >= 2, "Nord und Nordost zaehlen zusammen"
    assert nord.zimmer_mit_daten == 0, "ohne Messung gibt es keinen Nenner"
    assert nord.innen_mittel_c is None


def test_alle_acht_orientierungen_haben_eine_gruppe() -> None:
    """Keine Orientierung faellt aus der Faltung.

    Kommt eine neunte Richtung ins Enum, faellt dieser Test — und das ist
    sein Zweck: eine Richtung ohne Gruppe verschwindet sonst stillschweigend
    aus dem Vergleich.
    """
    assert set(vergleich.HIMMELSRICHTUNG_GRUPPE) == set(Orientation)
    assert set(vergleich.HIMMELSRICHTUNG_GRUPPE.values()) == set(vergleich.HIMMELSRICHTUNG_REIHE)


# ---------------------------------------------------------------------------
# Richtung der Uebersteuerungen
# ---------------------------------------------------------------------------


async def test_die_richtung_kommt_vom_damaligen_sollwert(
    session: AsyncSession, haus: _Haus
) -> None:
    """Abgesenkt auf 18, Gast dreht auf 20 — das ist ein **Hoch**.

    Der damalige Sollwert ist die juengste ``HARD_CLAMP``-Zeile **vor**
    der Uebersteuerung. Eine feste Zahl waere falsch, sobald die Steuerung
    absenkt, und genau dieser Fall steht hier: gegen die Komforttemperatur
    des Raumtyps (22) gemessen, waere die Drehung auf 20 Grad ein
    „runter" — gegen den damaligen Sollwert (18) ist sie ein „hoch". Nur
    die zweite Lesart beschreibt, was der Gast getan hat.
    """
    rt = await _raumtyp(session, haus, "vgl-rt")
    zimmer, _, _geraet = await _zimmer(session, haus, raumtyp_id=rt, nummer="501", etage=5)
    session.add_all(
        [
            # Die Steuerung hatte abgesenkt (18 Grad) ...
            _hard_clamp(zimmer, MITTAG - timedelta(hours=1), soll="18.0"),
            # ... und der Gast dreht auf 20: hoch, obwohl unter Komfort.
            _uebersteuerung(zimmer, MITTAG, soll="20.0", quelle=OverrideSource.DEVICE),
            # Spaeter steht sie auf 22 und jemand dreht auf 21: runter.
            _hard_clamp(zimmer, MITTAG + timedelta(hours=2), soll="22.0"),
            _uebersteuerung(
                zimmer,
                MITTAG + timedelta(hours=3),
                soll="21.0",
                quelle=OverrideSource.DEVICE_MANUAL,
            ),
        ]
    )
    await session.commit()

    gruppen = await vergleich.lies_vergleich(
        session, gruppierung=vergleich.Gruppierung.ETAGE, ab=AB, bis=BIS
    )
    etage = _gruppe(gruppen, "5")

    assert etage.uebersteuerungen_hoch == 1
    assert etage.uebersteuerungen_runter == 1
    assert etage.ohne_richtung == 0


async def test_ohne_trace_gibt_es_keine_richtung(session: AsyncSession, haus: _Haus) -> None:
    """Ohne ``HARD_CLAMP``-Zeile wird nicht geraten.

    Ein neues Zimmer, eine Uebersteuerung, kein Trace davor. „Hoch" zu
    raten waere eine Zahl, die wie eine Messung aussieht; sie steht
    deshalb getrennt in ``ohne_richtung``.
    """
    rt = await _raumtyp(session, haus, "vgl-rt")
    zimmer, _, _geraet = await _zimmer(session, haus, raumtyp_id=rt, nummer="601", etage=6)
    session.add(_uebersteuerung(zimmer, MITTAG, soll="24.0", quelle=OverrideSource.DEVICE))
    await session.commit()

    etage = _gruppe(
        await vergleich.lies_vergleich(
            session, gruppierung=vergleich.Gruppierung.ETAGE, ab=AB, bis=BIS
        ),
        "6",
    )

    assert etage.ohne_richtung == 1
    assert etage.uebersteuerungen_hoch == 0
    assert etage.uebersteuerungen_runter == 0


async def test_nur_gast_uebersteuerungen_zaehlen(session: AsyncSession, haus: _Haus) -> None:
    """Was die Rezeption setzt, ist kein Hinweis auf ein kaltes Zimmer.

    Zwei Uebersteuerungen auf denselben Wert, eine vom Drehring und eine
    aus der Rezeption. Nur die erste zaehlt — sonst meldet die Analyse
    dem Haus die eigenen Eingriffe zurueck.
    """
    rt = await _raumtyp(session, haus, "vgl-rt")
    zimmer, _, _geraet = await _zimmer(session, haus, raumtyp_id=rt, nummer="701", etage=7)
    session.add_all(
        [
            _hard_clamp(zimmer, MITTAG - timedelta(hours=1), soll="21.0"),
            _uebersteuerung(zimmer, MITTAG, soll="23.0", quelle=OverrideSource.DEVICE),
            _uebersteuerung(
                zimmer,
                MITTAG + timedelta(minutes=5),
                soll="23.0",
                quelle=OverrideSource.FRONTEND_24H,
            ),
        ]
    )
    await session.commit()

    etage = _gruppe(
        await vergleich.lies_vergleich(
            session, gruppierung=vergleich.Gruppierung.ETAGE, ab=AB, bis=BIS
        ),
        "7",
    )

    assert etage.uebersteuerungen_hoch == 1, "die Rezeptions-Uebersteuerung wurde mitgezaehlt"
    assert vergleich.GAST_QUELLEN == ("device", "device_manual")

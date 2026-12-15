r"""Ungueltige Ventilwerte fallen aus der Analyse — gegen echtes Postgres.

Geprueft wird die Bedingung aus ``services/ventilwerte.py`` an allen vier
Lesestellen, und zwar an ihren beiden Kanten:

* ein Wert, der **nicht** gilt, geht nirgends ein, und
* ein Wert mit ``NULL`` in den neuen Spalten geht **doch** ein.

Die zweite Kante ist die wichtigere. ``motor_range`` gibt es erst seit
Migration ``0048`` vom 15.12.2026, und der Backfill reicht sieben Tage
zurueck; jede aeltere Zeile traegt dort ``NULL``. Haette die Bedingung
``!= 0`` statt ``IS DISTINCT FROM 0`` gelautet, waere der gesamte Bestand
davor als ungueltig gezaehlt worden — in SQL ist ``NULL != 0`` nicht
wahr, sondern ``NULL``, und eine ``WHERE``-Bedingung mit ``NULL`` filtert
die Zeile weg. Der Schaden waere lautlos gewesen: die Analyse haette
einfach weniger Daten gezeigt, und das sieht aus wie ein Datenausfall und
nicht wie ein Denkfehler.

**Die Temperatur bleibt.** Ein Thermostat ohne Rueckplatte misst die
Raumtemperatur weiter richtig. Zwei Zusicherungen halten fest, dass die
Bedingung die Ventilspalte trifft und nicht die Zeile — sonst waeren die
Regeln ohne Ventilbezug stillschweigend auf weniger Daten gelaufen.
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

from heizung.auffaelligkeiten import datenlage
from heizung.models.device import Device
from heizung.models.enums import DeviceKind, DeviceVendor, HeatingZoneKind
from heizung.models.heating_zone import HeatingZone
from heizung.models.room import Room
from heizung.models.room_type import RoomType
from heizung.models.sensor_reading import SensorReading
from heizung.services import ventile, ventilwerte

TEST_DB_URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not TEST_DB_URL, reason="TEST_DATABASE_URL nicht gesetzt - DB-Tests brauchen Postgres"
)

TAG = datetime(2026, 12, 15, tzinfo=UTC)
MITTAG = TAG.replace(hour=11)
AB = TAG - timedelta(days=1)
BIS = TAG + timedelta(days=1)


class _Haus:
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
    for zone in h.zonen:
        await session.execute(text("DELETE FROM heating_zone WHERE id = :z"), {"z": zone})
    for zimmer in h.zimmer:
        await session.execute(text("DELETE FROM room WHERE id = :r"), {"r": zimmer})
    for raumtyp in h.raumtypen:
        await session.execute(text("DELETE FROM room_type WHERE id = :t"), {"t": raumtyp})
    await session.commit()


async def _thermostat(session: AsyncSession, h: _Haus, nummer: str) -> tuple[int, int]:
    """Ein Zimmer mit Zone und Thermostat; gibt Zimmer- und Geraete-Id."""
    if not h.raumtypen:
        rt = RoomType(
            name=f"vw-{h.suffix}",
            default_t_occupied=Decimal("22.0"),
            default_t_vacant=Decimal("18.0"),
        )
        session.add(rt)
        await session.flush()
        h.raumtypen.append(rt.id)
    zimmer = Room(number=f"{nummer}-{h.suffix}", room_type_id=h.raumtypen[0], floor=1)
    session.add(zimmer)
    await session.flush()
    zone = HeatingZone(room_id=zimmer.id, kind=HeatingZoneKind.BEDROOM, name=f"Zone {nummer}")
    session.add(zone)
    await session.flush()
    geraet = Device(
        dev_eui=f"w{nummer[:2]}{h.suffix}{uuid.uuid4().hex[:5]}"[:16],
        kind=DeviceKind.THERMOSTAT,
        vendor=DeviceVendor.MCLIMATE,
        model="vicki",
        label=f"Thermostat {nummer}",
        heating_zone_id=zone.id,
    )
    session.add(geraet)
    await session.flush()
    h.zimmer.append(zimmer.id)
    h.zonen.append(zone.id)
    h.geraete.append(geraet.id)
    return zimmer.id, geraet.id


def _messung(
    device_id: int,
    minute: int,
    *,
    ventil: int | None = 95,
    ist: str = "23.0",
    soll: str = "21.0",
    rueckplatte: bool | None = True,
    motor_range: int | None = 492,
    leerlauf: bool | None = False,
) -> SensorReading:
    """Eine Messung. Die Vorgaben sind der **gueltige** Fall."""
    return SensorReading(
        time=MITTAG + timedelta(minutes=minute),
        device_id=device_id,
        fcnt=minute,
        temperature=Decimal(ist),
        setpoint=Decimal(soll),
        valve_position=ventil,
        attached_backplate=rueckplatte,
        motor_range=motor_range,
        low_motor_consumption=leerlauf,
    )


# ---------------------------------------------------------------------------
# Die drei Bedingungen, je eine Zusicherung
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("was", "feld"),
    [
        ("ohne Rueckplatte", {"rueckplatte": False}),
        ("nie eingemessen", {"motor_range": 0}),
        ("Motor laeuft leer", {"leerlauf": True}),
    ],
)
async def test_ungueltige_werte_stehen_nicht_in_den_ventil_listen(
    session: AsyncSession, haus: _Haus, was: str, feld: dict[str, object]
) -> None:
    """Je ein Befund, und das Geraet verschwindet aus ``lies_ventile``.

    Alle vier Messungen stehen am Limit (95 Prozent). Ohne die Bedingung
    stuende das Geraet mit ``anteil_limit_pct = 100`` ganz oben in „Am
    Limit" — genau das war der Zustand bis zum 15.12.2026.
    """
    _zimmer, geraet = await _thermostat(session, haus, "201")
    session.add_all([_messung(geraet, m, **feld) for m in (0, 15, 30, 45)])  # type: ignore[arg-type]
    await session.commit()

    zeilen = await ventile.lies_ventile(session, ab=AB, bis=BIS)
    assert [z for z in zeilen if z.device_id == geraet] == [], (
        f"{was}: das Geraet steht trotzdem in der Liste"
    )


async def test_gueltige_werte_stehen_weiter_drin(session: AsyncSession, haus: _Haus) -> None:
    """Die Gegenprobe: ohne Befund bleibt alles, wie es war."""
    _zimmer, geraet = await _thermostat(session, haus, "202")
    session.add_all([_messung(geraet, m) for m in (0, 15, 30, 45)])
    await session.commit()

    zeilen = await ventile.lies_ventile(session, ab=AB, bis=BIS)
    treffer = [z for z in zeilen if z.device_id == geraet]
    assert len(treffer) == 1
    assert treffer[0].messwerte == 4
    assert treffer[0].anteil_limit_pct == 100


# ---------------------------------------------------------------------------
# Die wichtigere Kante: ``NULL`` ist kein Befund
# ---------------------------------------------------------------------------


async def test_null_in_den_neuen_spalten_bleibt_gueltig(session: AsyncSession, haus: _Haus) -> None:
    """Der Bestand vor Migration ``0048`` zaehlt weiter mit.

    Dies ist die Zusicherung gegen den teuersten denkbaren Fehler dieses
    PRs: ``!=`` statt ``IS DISTINCT FROM`` haette hier null Zeilen
    geliefert, und die Analyse haette ueber Nacht zwei Drittel ihrer
    Historie verloren — ohne Fehlermeldung.
    """
    _zimmer, geraet = await _thermostat(session, haus, "203")
    session.add_all(
        [
            _messung(geraet, m, rueckplatte=None, motor_range=None, leerlauf=None)
            for m in (0, 15, 30, 45)
        ]
    )
    await session.commit()

    zeilen = await ventile.lies_ventile(session, ab=AB, bis=BIS)
    treffer = [z for z in zeilen if z.device_id == geraet]
    assert len(treffer) == 1, "eine Zeile ohne die neuen Felder gilt als gueltig"
    assert treffer[0].messwerte == 4


# ---------------------------------------------------------------------------
# Die Temperatur bleibt
# ---------------------------------------------------------------------------


async def test_die_temperatur_eines_abgefallenen_geraets_zaehlt_weiter(
    session: AsyncSession, haus: _Haus
) -> None:
    """``FILTER`` je Spalte, nicht ``WHERE`` je Zeile (Auffaelligkeiten).

    Das Geraet hat keine Rueckplatte — sein Ventilwert gilt nicht, seine
    gemessene Raumtemperatur schon. In den Stundenwerten muss ``ist``
    deshalb dastehen und ``ventil`` fehlen. Haette die Bedingung in der
    ``WHERE``-Klausel gestanden, waere die Stunde ganz verschwunden, und
    jede Regel ohne Ventilbezug haette ploetzlich weniger Daten gesehen.
    """
    zimmer, geraet = await _thermostat(session, haus, "204")
    session.add_all([_messung(geraet, m, rueckplatte=False) for m in (0, 15, 30, 45)])
    await session.commit()

    zeile = (
        await session.execute(datenlage._STUNDEN_SQL, {"ab": AB, "bis": BIS, "tz": "Europe/Vienna"})
    ).all()
    meine = [z for z in zeile if z.room_id == zimmer]
    assert len(meine) == 1, "genau eine Stunde"
    assert meine[0].messwerte == 4, "die Zeilen sind nicht weggefallen"
    assert meine[0].ist is not None, "die Temperatur muss bleiben"
    assert meine[0].ventil is None, "der Ventilwert darf nicht gelten"


async def test_geraetestunden_ebenso(session: AsyncSession, haus: _Haus) -> None:
    """Dieselbe Trennung in der zweiten Abfrage von ``datenlage``.

    Eigene Zusicherung und keine Schleife ueber beide: die zwei Abfragen
    stehen getrennt im Quelltext, und wer eine davon anfasst, soll hier
    einzeln scheitern und nicht an einer Zusicherung, die beide meint.
    """
    _zimmer, geraet = await _thermostat(session, haus, "205")
    session.add_all([_messung(geraet, m, motor_range=0) for m in (0, 15, 30, 45)])
    await session.commit()

    zeilen = (
        await session.execute(
            datenlage._GERAETESTUNDEN_SQL, {"ab": AB, "bis": BIS, "tz": "Europe/Vienna"}
        )
    ).all()
    meine = [z for z in zeilen if z.device_id == geraet]
    assert len(meine) == 1
    assert meine[0].messwerte == 4
    assert meine[0].soll is not None, "der Sollwert gehoert nicht zum Ventil"
    assert meine[0].ventil is None


# ---------------------------------------------------------------------------
# Das Tagesaggregat (Heizbedarf-Index)
# ---------------------------------------------------------------------------


async def test_das_tagesaggregat_zaehlt_nur_gueltige_ventilwerte(
    session: AsyncSession, haus: _Haus
) -> None:
    """Migration ``0049``, an fuenf Messungen mit allen Faellen auf einmal.

    Die Erwartung, Zeile fuer Zeile:

    * gueltig (90) — zaehlt,
    * ohne Rueckplatte (80) — nicht,
    * nie eingemessen (70) — nicht,
    * Motor laeuft leer (60) — nicht,
    * ``NULL`` in allen drei Feldern (50) — **zaehlt** (Bestand vor
      ``0048``).

    Also ``ventil_messungen = 2`` und ``ventil_summe = 140``.

    ``messungen`` bleibt bei **5**, und das ist die zweite Aussage dieses
    Tests: die Spalte wiegt in ``hausanalyse`` das Temperaturmittel des
    Hauses, und ein Thermostat ohne Rueckplatte misst die Raumtemperatur
    weiter richtig. Haette die Migration auch sie gefiltert, waere die
    Innentemperatur des Hauses verschoben worden — eine Zahl, mit der die
    drei Befunde nichts zu tun haben.

    Gelesen wird direkt aus der Sicht und nicht ueber ``lies_heizbedarf``:
    dort kaeme eine Mittelung ueber Zimmer und Geraete dazwischen, und
    diese Zusicherung gilt der Sicht.
    """
    _zimmer, geraet = await _thermostat(session, haus, "209")
    session.add_all(
        [
            _messung(geraet, 0, ventil=90),
            _messung(geraet, 10, ventil=80, rueckplatte=False),
            _messung(geraet, 20, ventil=70, motor_range=0),
            _messung(geraet, 30, ventil=60, leerlauf=True),
            _messung(geraet, 40, ventil=50, rueckplatte=None, motor_range=None, leerlauf=None),
        ]
    )
    await session.commit()

    # Die Sicht ist ein Echtzeit-Aggregat (``materialized_only = false``),
    # die frischen Zeilen sind also ohne Policy-Lauf schon enthalten —
    # genau die Eigenschaft, auf der die Migration beruht.
    zeile = (
        await session.execute(
            text("""
                SELECT messungen, ventil_messungen, ventil_summe
                FROM tageswerte_geraet
                WHERE device_id = :g
            """),
            {"g": geraet},
        )
    ).one()

    assert zeile.messungen == 5, "``messungen`` wiegt die Temperatur und bleibt ungefiltert"
    assert zeile.ventil_messungen == 2, "nur der gueltige und der mit NULL"
    assert zeile.ventil_summe == 140, "90 + 50"


# ---------------------------------------------------------------------------
# Der Zaehler fuer die Oberflaeche
# ---------------------------------------------------------------------------


async def test_zaehler_nennt_nur_geraete_ganz_ohne_gueltige_werte(
    session: AsyncSession, haus: _Haus
) -> None:
    """Drei Geraete, eines davon zeitweise gueltig — gezaehlt wird eines.

    Die Zahl sagt „diese Geraete tragen zur Ventil-Auswertung gar nichts
    bei". Ein Geraet, das gestern abgefallen war und heute wieder haengt,
    gehoert nicht dazu — seine Werte von gestern bleiben trotzdem
    ausgeschlossen.
    """
    _z1, ganz_ohne = await _thermostat(session, haus, "206")
    _z2, teilweise = await _thermostat(session, haus, "207")
    _z3, gesund = await _thermostat(session, haus, "208")
    session.add_all(
        [_messung(ganz_ohne, m, rueckplatte=False) for m in (0, 15, 30)]
        + [_messung(teilweise, 0, rueckplatte=False), _messung(teilweise, 15)]
        + [_messung(gesund, m) for m in (0, 15, 30)]
    )
    await session.commit()

    # Der Zaehler laeuft ueber **alle** Geraete der Datenbank, nicht nur
    # ueber meine. Deshalb zweimal messen und die Differenz pruefen —
    # dasselbe Muster wie der ``own_ids``-Filter aus Paragraph 5.39.
    ohne = await ventilwerte.zaehle_ohne_gueltige_ventilwerte(session, ab=AB, bis=BIS)
    for geraet in (ganz_ohne, teilweise, gesund):
        await session.execute(
            text("DELETE FROM sensor_reading WHERE device_id = :g"), {"g": geraet}
        )
    await session.commit()
    ohne_ohne_mich = await ventilwerte.zaehle_ohne_gueltige_ventilwerte(session, ab=AB, bis=BIS)

    assert ohne - ohne_ohne_mich == 1, "nur das Geraet ohne jeden gueltigen Wert"

"""Das Fenster von ``funkqualitaet`` -- Anfang, Ende, und keine Meldung doppelt.

**Der Anlass, 30.11.2026.** Die Umstellung der Sendeleistung (RUNBOOK
Paragraph 10bl) wird daran gemessen, ob der Verlust je Geraet nach dem
Rollout kleiner ist als davor. Ein Lauf ueber 96 Stunden mischt beide
Zustaende in **eine** Zahl, die dann nichts mehr belegt; gebraucht werden
zwei Fenster, und das verlangt ein Ende. Vorher war es nur mit einer
SQL-Abfrage von Hand zu bekommen.

**Die Zusicherung, auf die es ankommt, ist die Grenze.** Zwei Fenster,
die an derselben Uhrzeit aneinanderstossen, duerfen keine Meldung
**doppelt** zaehlen und keine verlieren. Deshalb gehoert ``--bis`` nicht
mehr zum Fenster (``time < bis``), und deshalb steht dafuer unten ein
Test mit echter Datenbank: ein ``<=`` statt ``<`` faellt in keiner
reinen Rechnung auf, sondern erst an der Summe zweier Laeufe.

**Warum die absoluten Daten hier kein Ablaufdatum sind** (Paragraph
5.59): in diesem Pfad kommt **keine** Uhr vor. ``_fenster`` bekommt
``jetzt`` als Argument, und die Datenbank-Tests geben beide Grenzen
selbst mit -- ``fuer_geraet`` liest nur dann die Uhr, wenn ``ab`` fehlt.
Die Probe dazu kostet dreissig Sekunden: alle Daten in diesem Modul um
ein Jahr verschieben, der Lauf bleibt gruen.

DB-Skip-Konvention wie ``test_relais_signal`` (Paragraph 5.48, 5.50):
uebersprungen werden nur die Datenbank-Tests, nicht die reinen.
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
from heizung.models.enums import DeviceKind, DeviceVendor
from heizung.models.sensor_reading import SensorReading
from heizung.scripts.funkqualitaet import _empfangsdaten, _fenster
from heizung.services.paketverlust import fuer_geraet

TEST_DB_URL = os.environ.get("TEST_DATABASE_URL")
SKIP_REASON = "TEST_DATABASE_URL nicht gesetzt - DB-Tests brauchen Postgres"
nur_mit_db = pytest.mark.skipif(not TEST_DB_URL, reason=SKIP_REASON)

#: Der Umstellzeitpunkt der Datenrate, in **Ortszeit** getippt wie am
#: Terminal -- und in UTC, wie er in der Datenbank steht. Winterzeit,
#: also eine Stunde Abstand. Die beiden Konstanten sind der eigentliche
#: Gegenstand des ersten Tests: dass die Umrechnung stattfindet.
UMSTELLUNG_ORTSZEIT = "2026-11-28 07:50"
UMSTELLUNG_UTC = datetime(2026, 11, 28, 6, 50, tzinfo=UTC)

#: Irgendein „jetzt" fuer die reinen Rechnungen. Es kommt in keiner
#: Zusicherung als Datum vor, nur als Bezugspunkt.
JETZT = datetime(2026, 11, 30, 12, 0, tzinfo=UTC)


# ------------------------------------------------------- ohne Datenbank


def test_ohne_angaben_endet_das_fenster_jetzt() -> None:
    """Die Vorgabe bleibt, was sie war: die letzten 24 Stunden."""
    ab, bis = _fenster(seit=None, bis=None, stunden=24, jetzt=JETZT)
    assert bis == JETZT
    assert ab == JETZT - timedelta(hours=24)


def test_seit_und_bis_ergeben_genau_das_fenster() -> None:
    """**Beide Grenzen sind Ortszeit**, nicht UTC (Paragraph 5.65).

    Der Mensch tippt die Uhrzeit, die an seiner Wand steht. Das Ende als
    UTC zu lesen waere im Winter eine Stunde daneben -- und eine Stunde
    ist bei sechs Meldungen je Stunde genau der Unterschied, den eine
    Verlustzahl noch sieht.
    """
    ab, bis = _fenster(seit=UMSTELLUNG_ORTSZEIT, bis="2026-11-30 07:50", stunden=24, jetzt=JETZT)
    assert ab == UMSTELLUNG_UTC
    assert bis == datetime(2026, 11, 30, 6, 50, tzinfo=UTC)
    assert bis - ab == timedelta(hours=48), "zwei Tage, nicht 47 oder 49 Stunden"


def test_bis_ohne_seit_nimmt_die_stunden_davor() -> None:
    """``--bis`` verankert das Ende, ``--stunden`` die Laenge.

    Das ist der Griff, fuer den der Schalter gebaut ist: „die 48 Stunden
    **vor** der Umstellung", ohne den Anfang selbst ausrechnen zu
    muessen.
    """
    ab, bis = _fenster(seit=None, bis=UMSTELLUNG_ORTSZEIT, stunden=48, jetzt=JETZT)
    assert bis == UMSTELLUNG_UTC
    assert ab == UMSTELLUNG_UTC - timedelta(hours=48)


@pytest.mark.parametrize(
    ("seit", "bis"),
    [
        (UMSTELLUNG_ORTSZEIT, UMSTELLUNG_ORTSZEIT),
        ("2026-11-30 07:50", UMSTELLUNG_ORTSZEIT),
    ],
    ids=["gleich", "verdreht"],
)
def test_ein_fenster_ohne_dauer_wird_abgewiesen(seit: str, bis: str) -> None:
    """**Eine leere Tabelle waere eine Aussage ueber die Anlage.**

    Ein verdrehtes Fenster liefert null Zeilen, und null Zeilen sehen
    aus wie „kein Funk im ganzen Haus" -- die Ausgabe schreibt dann
    Striche in jede Spalte. Der Fehler sitzt aber in der Eingabe, und
    das muss die Meldung sagen.
    """
    with pytest.raises(ValueError, match="keine Dauer"):
        _fenster(seit=seit, bis=bis, stunden=24, jetzt=JETZT)


# -------------------------------------------------------- mit Datenbank


@pytest_asyncio.fixture
async def geraet_mit_meldungen() -> AsyncIterator[tuple[AsyncSession, Device]]:
    """Ein Pool-Geraet mit sechs Meldungen um den Umstellzeitpunkt.

    Je drei Stunden vor und nach ``UMSTELLUNG_UTC``, der Zaehler laeuft
    lueckenlos von 1 bis 6, und **eine Meldung liegt genau auf der
    Grenze** (``fcnt = 4``). Genau die entscheidet, ob ``<`` oder ``<=``
    im Code steht.

    Kein Zimmer, keine Zone: ``fuer_geraet`` braucht nur Art und Id,
    und ein Geraet ohne Zone ist im Bestand ein Pool-Geraet.
    Aufgeraeumt wird **nach Id**, weil der Test committet (Paragraph
    5.39).
    """
    engine = create_async_engine(TEST_DB_URL or "")
    maker = async_sessionmaker(engine, expire_on_commit=False)
    suffix = uuid.uuid4().hex[:8]
    try:
        async with maker() as session:
            geraet = Device(
                dev_eui=f"deadbeef{suffix}",
                kind=DeviceKind.THERMOSTAT,
                vendor=DeviceVendor.MCLIMATE,
                model="vicki",
                label=f"fw-{suffix}",
            )
            session.add(geraet)
            await session.commit()

            for versatz, fcnt in ((-3, 1), (-2, 2), (-1, 3), (0, 4), (1, 5), (2, 6)):
                session.add(
                    SensorReading(
                        device_id=geraet.id,
                        time=UMSTELLUNG_UTC + timedelta(hours=versatz),
                        fcnt=fcnt,
                        rssi_dbm=-100 if versatz < 0 else -85,
                        snr_db=Decimal("-5.0") if versatz < 0 else Decimal("5.0"),
                    )
                )
            await session.commit()

            yield session, geraet

        async with maker() as aufraeumen:
            await aufraeumen.execute(
                text("DELETE FROM sensor_reading WHERE device_id = :d"), {"d": geraet.id}
            )
            await aufraeumen.execute(text("DELETE FROM device WHERE id = :d"), {"d": geraet.id})
            await aufraeumen.commit()
    finally:
        await engine.dispose()


@nur_mit_db
@pytest.mark.asyncio
async def test_das_ende_gehoert_nicht_mehr_zum_fenster(
    geraet_mit_meldungen: tuple[AsyncSession, Device],
) -> None:
    """Die Meldung **auf** der Grenze zaehlt zum zweiten Fenster.

    Faellt dieser Test mit ``empfangen == 4``, steht im Code ``<=``
    statt ``<`` -- und dann zaehlt jede Grenze eine Meldung doppelt.
    """
    session, geraet = geraet_mit_meldungen
    vorher = await fuer_geraet(
        session,
        geraet,
        stunden=3,
        ab=UMSTELLUNG_UTC - timedelta(hours=3),
        bis=UMSTELLUNG_UTC,
    )
    assert vorher.empfangen == 3, "die Meldung auf der Grenze gehoert nicht dazu"
    assert vorher.erwartet == 3
    assert vorher.anteil == Decimal("0.0")


@nur_mit_db
@pytest.mark.asyncio
async def test_zwei_anschliessende_fenster_zaehlen_jede_meldung_einmal(
    geraet_mit_meldungen: tuple[AsyncSession, Device],
) -> None:
    """**Die Zusicherung, um die es im Vergleich wirklich geht.**

    Sechs Meldungen, zwei Fenster, die an derselben Uhrzeit
    aneinanderstossen: jede Meldung gehoert zu genau einem. Ohne diese
    Eigenschaft ist „vorher gegen nachher" keine Messung, sondern eine
    Schaetzung mit einem Fehler, dessen Vorzeichen niemand kennt.
    """
    session, geraet = geraet_mit_meldungen
    vorher = await fuer_geraet(
        session, geraet, stunden=3, ab=UMSTELLUNG_UTC - timedelta(hours=3), bis=UMSTELLUNG_UTC
    )
    nachher = await fuer_geraet(
        session, geraet, stunden=3, ab=UMSTELLUNG_UTC, bis=UMSTELLUNG_UTC + timedelta(hours=3)
    )
    assert vorher.empfangen + nachher.empfangen == 6
    assert nachher.empfangen == 3


@nur_mit_db
@pytest.mark.asyncio
async def test_ohne_ende_reicht_das_fenster_bis_zur_juengsten_meldung(
    geraet_mit_meldungen: tuple[AsyncSession, Device],
) -> None:
    """``bis=None`` ist der Bestandsweg und bleibt unveraendert.

    Der Schalter ist additiv: die Geraeteseite ruft ``fuer_geraet`` ohne
    Ende auf (``api/v1/devices``), und diese Zusicherung ist der
    Wachposten dafuer, dass sie dabei nicht die Haelfte verliert.
    """
    session, geraet = geraet_mit_meldungen
    alles = await fuer_geraet(session, geraet, stunden=6, ab=UMSTELLUNG_UTC - timedelta(hours=3))
    assert alles.empfangen == 6
    assert alles.verloren == 0


@nur_mit_db
@pytest.mark.asyncio
async def test_rssi_und_snr_bleiben_im_fenster(
    geraet_mit_meldungen: tuple[AsyncSession, Device],
) -> None:
    """**Dieselbe Grenze gilt fuer die Empfangsdaten.**

    Die Spalten RSSI und SNR werden in einer **zweiten** Abfrage geholt,
    und ein fehlendes Ende dort faellt in der Verlustspalte nicht auf:
    die Zahlen daneben stehen einfach still auf dem falschen Zeitraum.
    Im Pruefstand liegen die drei Meldungen davor bei -100 dBm und die
    drei danach bei -85 -- ein Median von -100 beweist, dass die zweite
    Haelfte draussen ist.
    """
    session, geraet = geraet_mit_meldungen
    # Seit dem 01.12.2026 gibt ``_empfangsdaten`` eine Datenklasse
    # zurueck und nicht vier Werte in Klammern: mit der Datenrate waeren
    # es sieben geworden, und ein vertauschtes Paar faellt dann in keiner
    # Pruefung mehr auf.
    empfang = await _empfangsdaten(
        session,
        geraet.id,
        UMSTELLUNG_UTC - timedelta(hours=3),
        UMSTELLUNG_UTC,
        art=DeviceKind.THERMOSTAT,
    )
    assert (empfang.rssi_min, empfang.rssi_median) == (-100, -100)
    assert (empfang.snr_min, empfang.snr_median) == (Decimal("-5.0"), Decimal("-5.0"))

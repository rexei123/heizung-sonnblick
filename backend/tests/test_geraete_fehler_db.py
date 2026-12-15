"""Die Aggregat-Abfrage hinter den Hardware-Fehlern, gegen echtes Postgres.

``tests/test_geraete_fehler.py`` prueft das **Urteil** ohne Datenbank.
Diese Datei prueft, was ``tests/test_geraete_fehler.py`` nicht kann: ob
die Abfrage die Tatsachen richtig einsammelt. Beides getrennt, weil ein
Test, der Regel und SQL zugleich prueft, bei Rot nicht sagt, welches von
beidem kaputt ist.

**Was hier wirklich auf dem Spiel steht** (und warum die Datei nicht
"nur noch mal dasselbe mit DB" ist):

* ``array_agg(x ORDER BY time DESC)[1]`` -- "der juengste Wert" als
  Aggregat. Die Sortierung steht **im** Aggregat; stuende sie am Ende der
  Abfrage, waere sie wirkungslos, weil ``GROUP BY`` die Zeilen laengst
  zusammengefasst hat. Das ist in Python nicht nachstellbar.
* ``bool_and`` und ``bool_or`` auf NULL-haltigen Spalten. ``bool_and``
  liefert NULL, wenn jeder Eingabewert NULL ist -- und NULL ist "keine
  Aussage", nicht "falsch".
* ``motor_range IS NOT NULL`` als Trennung zwischen Messmeldung und
  Befehlsantwort.
* Dass die Zeitachse der Fixture dieselbe ist, die die Abfrage sieht.

DB-Tests skippen ohne ``TEST_DATABASE_URL`` (Paragraph 5.50). Die
Zeitwerte sind **absolut** gegen ``JETZT`` und die Bewertung bekommt
``now=JETZT`` mit -- keine zweite Uhr (Paragraph 5.59, beide Richtungen).
"""

from __future__ import annotations

import os
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
import pytest_asyncio
from sqlalchemy import delete as sa_delete
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from heizung.models.device import Device
from heizung.models.enums import DeviceKind, DeviceVendor, HeatingZoneKind
from heizung.models.heating_zone import HeatingZone
from heizung.models.room import Room
from heizung.models.room_type import RoomType
from heizung.models.sensor_reading import SensorReading
from heizung.services.geraete_fehler import (
    MIN_MESSUNGEN,
    fehler_befunde,
    wird_geprueft,
)

TEST_DB_URL = os.environ.get("TEST_DATABASE_URL")
SKIP_REASON = "TEST_DATABASE_URL nicht gesetzt — DB-Tests brauchen Postgres"

# Eigenes Praefix, damit ``_purge`` nur die eigenen Zeilen trifft und
# nicht die der Nachbardateien (Paragraph 5.39).
EUI_PREFIX = "fe15d012"
RAUM_PREFIX = "gf-"

# Der Hauscheck vom 15.12.2026, 06:54.
JETZT = datetime(2026, 12, 15, 6, 54, tzinfo=UTC)

pytestmark = pytest.mark.asyncio


@pytest_asyncio.fixture
async def db_session() -> AsyncIterator[AsyncSession]:
    if not TEST_DB_URL:
        pytest.skip(SKIP_REASON)
    engine = create_async_engine(TEST_DB_URL)
    sessionmaker = async_sessionmaker(engine, expire_on_commit=False)
    async with sessionmaker() as session:
        try:
            await _purge(session)
            await session.commit()
            yield session
        finally:
            await session.rollback()
            await _purge(session)
            await session.commit()
    await engine.dispose()


async def _purge(session: AsyncSession) -> None:
    device_ids = list(
        (await session.execute(select(Device.id).where(Device.dev_eui.like(f"{EUI_PREFIX}%"))))
        .scalars()
        .all()
    )
    if device_ids:
        await session.execute(
            sa_delete(SensorReading).where(SensorReading.device_id.in_(device_ids))
        )
        await session.execute(sa_delete(Device).where(Device.id.in_(device_ids)))
    await session.execute(
        sa_delete(HeatingZone).where(
            HeatingZone.room_id.in_(select(Room.id).where(Room.number.like(f"{RAUM_PREFIX}%")))
        )
    )
    await session.execute(sa_delete(Room).where(Room.number.like(f"{RAUM_PREFIX}%")))
    await session.execute(sa_delete(RoomType).where(RoomType.name.like(f"{RAUM_PREFIX}%")))


async def _geraet(
    session: AsyncSession,
    *,
    mit_zone: bool = True,
    measure_only: bool = False,
    kind: DeviceKind = DeviceKind.THERMOSTAT,
) -> Device:
    """Ein Geraet, auf Wunsch mit eigenem Zimmer und eigener Zone.

    Laengen nach Paragraph 5.49: ``dev_eui`` ist VARCHAR(16) -- 8 Zeichen
    Praefix plus 8 Hex sind exakt 16. ``room.number`` ist VARCHAR(20) --
    3 plus 8 Hex sind 11.
    """
    suffix = uuid.uuid4().hex[:8]
    zone_id: int | None = None
    if mit_zone:
        rt = RoomType(name=f"{RAUM_PREFIX}{suffix}", default_t_occupied=21, default_t_vacant=18)
        session.add(rt)
        await session.flush()
        room = Room(number=f"{RAUM_PREFIX}{suffix}", room_type_id=rt.id)
        session.add(room)
        await session.flush()
        zone = HeatingZone(room_id=room.id, kind=HeatingZoneKind.BEDROOM, name="Haupt")
        session.add(zone)
        await session.flush()
        zone_id = zone.id

    geraet = Device(
        dev_eui=f"{EUI_PREFIX}{suffix}",
        kind=kind,
        vendor=DeviceVendor.MCLIMATE,
        model="Vicki",
        heating_zone_id=zone_id,
        measure_only=measure_only,
    )
    session.add(geraet)
    await session.flush()
    return geraet


async def _messungen(
    session: AsyncSession,
    device_id: int,
    *,
    anzahl: int = 36,
    stunden: float = 6.0,
    rueckplatte: bool | None = True,
    leerlauf: bool = False,
    motor_range: int = 492,
    motor_position: int = 250,
    ist: str = "21.0",
    soll: str = "21.0",
    bis_vor_h: float = 0.0,
) -> None:
    """Eine Reihe von Messmeldungen, rueckwaerts von ``JETZT - bis_vor_h``.

    ``anzahl=36`` und ``stunden=6`` sind die Zahlen aus dem Hauscheck:
    36 Meldungen in sechs Stunden, also etwa alle zehn Minuten.
    """
    ende = JETZT - timedelta(hours=bis_vor_h)
    schritt = timedelta(hours=stunden) / max(anzahl, 1)
    for i in range(anzahl):
        session.add(
            SensorReading(
                device_id=device_id,
                time=ende - schritt * i,
                temperature=Decimal(ist),
                setpoint=Decimal(soll),
                attached_backplate=rueckplatte,
                low_motor_consumption=leerlauf,
                motor_range=motor_range,
                motor_position=motor_position,
                valve_position=0,
                fcnt=1000 + i,
            )
        )
    await session.flush()


# ---------------------------------------------------------------------------
# Die zehn Problemgeraete vom 15.12.2026
# ---------------------------------------------------------------------------


async def test_ohne_rueckplatte_wird_gefunden(db_session: AsyncSession) -> None:
    """Der Fall der sieben: 36 Meldungen ohne Rueckplatte, ``motor_range`` 0.

    Sechs Stunden Meldungen reichen **nicht** fuer "nicht montiert" -- die
    Schwelle sind 24 Stunden. Der Test setzt deshalb die volle
    Fensterlaenge an und prueft damit genau die Zeitachse, die am
    15.12.2026 vorlag, als die Geraete laenger als einen Tag abgefallen
    waren.
    """
    geraet = await _geraet(db_session)
    await _messungen(
        db_session,
        geraet.id,
        anzahl=140,
        stunden=23.5,
        rueckplatte=False,
        motor_range=0,
        motor_position=0,
    )
    await db_session.commit()

    befund = (await fehler_befunde(db_session, [geraet.id], now=JETZT))[geraet.id]
    assert set(befund.fehler) == {"nicht_montiert", "nicht_eingemessen"}
    assert befund.messungen == 140
    assert befund.motor_range == 0


async def test_motor_laeuft_ins_leere_wird_gefunden(db_session: AsyncSession) -> None:
    """Der Fall von 015, 017 und 065: Leerlauf-Bit in fast jeder Meldung."""
    geraet = await _geraet(db_session)
    await _messungen(db_session, geraet.id, anzahl=30, stunden=5, leerlauf=True, motor_position=0)
    # Drei Meldungen ohne das Bit -- so sieht es echt aus, und "> 50 %"
    # muss das aushalten.
    await _messungen(
        db_session,
        geraet.id,
        anzahl=3,
        stunden=0.5,
        leerlauf=False,
        motor_position=0,
        bis_vor_h=5.2,
    )
    await db_session.commit()

    befund = (await fehler_befunde(db_session, [geraet.id], now=JETZT))[geraet.id]
    assert "motor_laeuft_leer" in befund.fehler
    assert befund.leerlauf_pct == 91


async def test_ein_gesundes_geraet_bleibt_ohne_befund(db_session: AsyncSession) -> None:
    """Die Gegenprobe. Ohne sie prueft keiner der anderen Tests etwas."""
    geraet = await _geraet(db_session)
    await _messungen(db_session, geraet.id, anzahl=140, stunden=23.5)
    await db_session.commit()

    befund = (await fehler_befunde(db_session, [geraet.id], now=JETZT))[geraet.id]
    assert befund.fehler == ()
    assert befund.messungen == 140


# ---------------------------------------------------------------------------
# Was nur die Datenbank beantworten kann
# ---------------------------------------------------------------------------


async def test_der_juengste_wert_gewinnt_nicht_der_groesste(db_session: AsyncSession) -> None:
    """``array_agg(... ORDER BY time DESC)[1]`` liefert den **juengsten** Wert.

    **Der Test, der eine falsche Abfrage findet.** Eine naheliegende
    Variante waere ``max(motor_range)`` gewesen -- bei einem Geraet, das
    frisch eingemessen wurde, stuende dort der alte, groessere Wert, und
    die Anzeige wuerde einen Bereich melden, den das Geraet nicht mehr
    hat. Die Fixture setzt den **kleineren** Wert zuletzt, damit die
    beiden Varianten auseinanderfallen.
    """
    geraet = await _geraet(db_session)
    await _messungen(db_session, geraet.id, anzahl=70, stunden=12, motor_range=800, bis_vor_h=6)
    await _messungen(db_session, geraet.id, anzahl=36, stunden=6, motor_range=492)
    await db_session.commit()

    befund = (await fehler_befunde(db_session, [geraet.id], now=JETZT))[geraet.id]
    assert befund.motor_range == 492, "der juengste Wert, nicht der groesste"


async def test_befehlsantworten_zaehlen_nicht_als_messung(db_session: AsyncSession) -> None:
    """``motor_range IS NOT NULL`` trennt Messmeldung von Befehlsantwort.

    Eine Antwort auf ``0x18`` traegt nur ``raw_payload`` und ``fcnt``;
    alle Messfelder sind NULL. Wuerde sie als Messmeldung zaehlen, waere
    "in allen Messmeldungen" bei jedem Geraet unerfuellbar, sobald einmal
    ein Befehl lief -- Regel 3 waere damit stillgelegt.
    """
    geraet = await _geraet(db_session)
    await _messungen(db_session, geraet.id, anzahl=40, stunden=7, motor_range=0, motor_position=0)
    db_session.add(
        SensorReading(
            device_id=geraet.id,
            time=JETZT - timedelta(minutes=5),
            raw_payload="GAE=",
            fcnt=4711,
        )
    )
    await db_session.commit()

    befund = (await fehler_befunde(db_session, [geraet.id], now=JETZT))[geraet.id]
    assert befund.messungen == 40, "die Befehlsantwort zaehlt nicht mit"
    assert "nicht_eingemessen" in befund.fehler


async def test_messwerte_vor_dem_fenster_zaehlen_nicht(db_session: AsyncSession) -> None:
    """Das Fenster ist 24 Stunden -- was davor liegt, ist vorbei.

    Die Fixture legt **ausserhalb** des Fensters eine volle Reihe
    gesunder Meldungen an und **innerhalb** nichts. Ein Fenster, das zu
    weit zurueckgreift, wuerde hier ein Urteil faellen statt zu
    schweigen.
    """
    geraet = await _geraet(db_session)
    await _messungen(db_session, geraet.id, anzahl=60, stunden=10, bis_vor_h=30)
    await db_session.commit()

    befund = (await fehler_befunde(db_session, [geraet.id], now=JETZT))[geraet.id]
    assert befund.messungen == 0
    assert befund.fehler == ()


async def test_jede_angefragte_kennung_bekommt_einen_eintrag(db_session: AsyncSession) -> None:
    """Auch ein Geraet ohne jede Messmeldung steht im Ergebnis.

    Ein fehlender Schluessel koennte beim Aufrufer still zu "in Ordnung"
    werden -- dieselbe Entscheidung wie bei ``battery_verdicts`` und
    ``valve_verdicts``.
    """
    stumm = await _geraet(db_session)
    laut = await _geraet(db_session)
    await _messungen(db_session, laut.id, anzahl=MIN_MESSUNGEN + 2, stunden=2)
    await db_session.commit()

    befunde = await fehler_befunde(db_session, [stumm.id, laut.id], now=JETZT)
    assert set(befunde) == {stumm.id, laut.id}
    assert befunde[stumm.id].messungen == 0


async def test_mehrere_geraete_in_einer_abfrage(db_session: AsyncSession) -> None:
    """Die Zeilen duerfen sich nicht vermischen (``GROUP BY device_id``).

    Drei Geraete mit **verschiedenen** Befunden in einem Aufruf: ohne die
    Gruppierung je Geraet wuerde ein Mittelwert ueber alle drei entstehen
    und keiner bekaeme sein Urteil.
    """
    gesund = await _geraet(db_session)
    abgefallen = await _geraet(db_session)
    leerlauf = await _geraet(db_session)
    await _messungen(db_session, gesund.id, anzahl=140, stunden=23.5)
    await _messungen(
        db_session,
        abgefallen.id,
        anzahl=140,
        stunden=23.5,
        rueckplatte=False,
        motor_range=0,
        motor_position=0,
    )
    await _messungen(
        db_session, leerlauf.id, anzahl=140, stunden=23.5, leerlauf=True, motor_position=0
    )
    await db_session.commit()

    befunde = await fehler_befunde(db_session, [gesund.id, abgefallen.id, leerlauf.id], now=JETZT)
    assert befunde[gesund.id].fehler == ()
    assert set(befunde[abgefallen.id].fehler) == {"nicht_montiert", "nicht_eingemessen"}
    assert "motor_laeuft_leer" in befunde[leerlauf.id].fehler


async def test_alte_firmware_ohne_rueckplatten_feld(db_session: AsyncSession) -> None:
    """NULL in ``attached_backplate`` heisst unklar, nicht abgefallen (S5).

    ``bool_or(attached_backplate IS NOT NULL)`` ist die Stelle, die das
    entscheidet -- und sie ist nur gegen die Datenbank pruefbar.
    """
    geraet = await _geraet(db_session)
    await _messungen(db_session, geraet.id, anzahl=140, stunden=23.5, rueckplatte=None)
    await db_session.commit()

    befund = (await fehler_befunde(db_session, [geraet.id], now=JETZT))[geraet.id]
    assert befund.fehler == ()
    assert befund.ohne_rueckplatte_h is None


# ---------------------------------------------------------------------------
# Wer geprueft wird (Auftrag Punkt 7)
# ---------------------------------------------------------------------------


async def test_nur_messen_und_pool_und_relais_werden_nicht_geprueft(
    db_session: AsyncSession,
) -> None:
    """Ein Fuehler, ein Pool-Geraet und ein Relais haben keine Rueckplatte.

    ``wird_geprueft`` entscheidet das, und der Test prueft es an echten
    Zeilen statt an einem Doppelgaenger -- ``measure_only`` ist
    ``Boolean | None``, und ``is not True`` verhaelt sich bei NULL anders
    als ``== False``.
    """
    fuehler = await _geraet(db_session, measure_only=True)
    pool = await _geraet(db_session, mit_zone=False)
    relais = await _geraet(db_session, kind=DeviceKind.RELAY)
    normal = await _geraet(db_session)
    await db_session.commit()

    assert wird_geprueft(normal) is True
    assert wird_geprueft(fuehler) is False
    assert wird_geprueft(pool) is False
    assert wird_geprueft(relais) is False


# ---------------------------------------------------------------------------
# Die SSH-Zeile aus Punkt 11: dieselbe Regel, in SQL geschrieben
# ---------------------------------------------------------------------------

SQL_DATEI = (
    Path(__file__).resolve().parents[2]
    / "docs"
    / "sql"
    / "2026-12-15-geraete-fehler-produktion.sql"
)

# Die Zeile, die der Test festnagelt. Steht genau so in der Datei; ein
# Umformulieren dort bricht diesen Test, und das ist der Sinn der Sache.
ZEITANKER = "    SELECT now() AS jetzt"


def _sql_mit_fester_uhr() -> str:
    """Die Abfrage aus ``docs/sql/``, mit ``JETZT`` statt der Serveruhr.

    **Warum nicht die echte Uhr.** Die Fixtures liegen relativ zu
    ``JETZT`` (15.12.2026, 06:54). Liefe die Abfrage gegen ``now()``,
    waere das Ergebnis vom Zeitpunkt des Testlaufs abhaengig: am
    15.12. mittags noch richtig, am 16.12. ausserhalb des Fensters, und
    rot wird die Datei dann in einem PR, der sie nicht angefasst hat
    (Paragraph 5.59, dritter Fall).

    **Warum ueberhaupt die Datei lesen und nicht die Abfrage hier
    hinschreiben.** Eine Kopie im Test prueft die Kopie. Der Zweck ist,
    die Datei zu pruefen, die der Betreiber auf dem Server einfuegt --
    also wird genau sie gelesen.
    """
    roh = SQL_DATEI.read_text(encoding="utf-8")
    assert roh.count(ZEITANKER) == 1, (
        f"Der Zeitanker steht nicht mehr genau einmal in {SQL_DATEI.name}. "
        "Entweder wurde die Zeile umformuliert -- dann gehoert ZEITANKER "
        "nachgezogen -- oder es gibt eine zweite Zeitquelle, und dann ist "
        "die Abfrage selbst das Problem."
    )
    return roh.replace(ZEITANKER, f"    SELECT TIMESTAMPTZ '{JETZT.isoformat()}' AS jetzt", 1)


@pytest.mark.asyncio
async def test_sql_und_python_urteilen_gleich(db_session: AsyncSession) -> None:
    """Die zehn Problemgeraete vom 15.12.2026, zweimal unabhaengig beurteilt.

    Das ist die Gegenprobe zu Punkt 11 des Auftrags. Gesucht ist nicht
    "findet die Abfrage etwas", sondern "findet sie **dasselbe**" --
    sieben Geraete ohne Rueckplatte, drei mit leerlaufendem Motor, und
    kein gesundes dazwischen.

    Stimmen die beiden Formen ueberein, ist die Regel zweimal unabhaengig
    ausgedrueckt und einmal geprueft. Weichen sie ab, ist eine von beiden
    falsch -- und welche, sagt dieser Test nicht. Er sagt nur, dass man
    nachsehen muss.
    """
    # Die sieben ohne Rueckplatte: 36 Meldungen in 6 h, motor_range 0.
    ohne_rueckplatte = [await _geraet(db_session) for _ in range(7)]
    for g in ohne_rueckplatte:
        await _messungen(
            db_session,
            g.id,
            anzahl=36,
            stunden=6,
            rueckplatte=False,
            motor_range=0,
            motor_position=0,
        )

    # Die drei mit leerlaufendem Motor: Lastbit in fast jeder Meldung,
    # Stellung dauerhaft 0, Bereich aber gueltig.
    leerlauf = [await _geraet(db_session) for _ in range(3)]
    for g in leerlauf:
        await _messungen(db_session, g.id, anzahl=20, stunden=4, leerlauf=False, motor_position=0)
        await _messungen(
            db_session, g.id, anzahl=200, stunden=20, leerlauf=True, motor_position=0, bis_vor_h=4
        )

    # Und ein gesundes Geraet, das in **keiner** der beiden Listen
    # auftauchen darf. Ohne dieses waere ein "findet alles"-Fehler in
    # beiden Formen gleichzeitig unsichtbar.
    gesund = await _geraet(db_session)
    await _messungen(db_session, gesund.id, anzahl=140, stunden=23.5)

    # Und ein Geraet, das **vor** dem Fenster kaputt war und seither
    # schweigt: 60 Meldungen ohne Rueckplatte, alle aelter als 30 h,
    # keine einzige im Fenster.
    #
    # **Warum dieses Geraet und nicht einfach aeltere Zeilen am gesunden.**
    # Mutationsprobe 14 (15.12.2026) hat die Fensterbegrenzung aus der
    # Abfrage entfernt -- und der Test blieb zweimal gruen. Beim ersten
    # Anlauf, weil alle Fixtures im Fenster lagen. Beim zweiten, weil die
    # alten Zeilen am gesunden Geraet das Urteil nicht drehen: dessen 140
    # frische Meldungen tragen die Rueckplatte und einen gueltigen
    # Bereich, also bleibt ``letzte_mit_rueckplatte`` frisch und
    # ``bool_and(motor_range = 0)`` falsch, auch wenn man die alten
    # dazunimmt.
    #
    # Erst ein Geraet **ohne** frische Meldungen zeigt die fehlende
    # Grenze: mit ihr hat es keine Messung und faellt heraus, ohne sie
    # steht es als "nicht montiert" in der Liste -- und der Code sagt
    # weiter nichts. Genau diese Abweichung soll der Test sehen.
    schweigt = await _geraet(db_session)
    await _messungen(
        db_session,
        schweigt.id,
        anzahl=60,
        stunden=10,
        rueckplatte=False,
        motor_range=0,
        motor_position=0,
        bis_vor_h=30,
    )
    await db_session.commit()

    erwartet = {g.id for g in ohne_rueckplatte} | {g.id for g in leerlauf}

    # 1. Das Urteil des Produktivcodes.
    alle = [*ohne_rueckplatte, *leerlauf, gesund, schweigt]
    befunde = await fehler_befunde(db_session, [g.id for g in alle], now=JETZT)
    aus_python = {gid for gid, b in befunde.items() if b.hat_fehler}
    assert aus_python == erwartet, "Der Produktivcode findet nicht die zehn"

    # 2. Das Urteil der Abfrage aus docs/sql/, auf denselben Zeilen.
    zeilen = (await db_session.execute(text(_sql_mit_fester_uhr()))).mappings().all()

    # Verglichen wird ueber die Zimmernummer, nicht ueber das Etikett:
    # ``_geraet`` setzt kein ``label``, legt aber jedem Geraet ein
    # eigenes Zimmer an -- die Nummer ist also der eindeutige Schluessel
    # zwischen den beiden Urteilen.
    nummer_je_id: dict[int, str] = {}
    for g in alle:
        zone = await db_session.get(HeatingZone, g.heating_zone_id)
        assert zone is not None
        raum = await db_session.get(Room, zone.room_id)
        assert raum is not None
        nummer_je_id[g.id] = raum.number

    raeume = {z["Zimmer"] for z in zeilen}
    aus_sql = {gid for gid, nummer in nummer_je_id.items() if nummer in raeume}

    assert aus_sql == erwartet, (
        f"Die Abfrage findet {len(aus_sql)} Geraete, der Code {len(aus_python)}. "
        "Abweichung heisst: eine der beiden Formen der Regel ist falsch."
    )

    # 3. Und beide nennen denselben Fehler, nicht nur dieselben Geraete.
    fehler_je_zimmer = {z["Zimmer"]: z["Fehler"] for z in zeilen}
    for g in ohne_rueckplatte:
        befund = fehler_je_zimmer[nummer_je_id[g.id]]
        assert "nicht_montiert" in befund
        assert "nicht_eingemessen" in befund
    for g in leerlauf:
        assert "motor_laeuft_leer" in fehler_je_zimmer[nummer_je_id[g.id]]

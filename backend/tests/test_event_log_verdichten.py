"""event_log verdichten: Trockenlauf, echter Lauf, Rueckweg (27.11.2026).

**Warum das gegen die echte Datenbank laufen muss.** Das Werkzeug redet
mit dem TimescaleDB-Katalog (``timescaledb_information.chunks``,
``chunks_detailed_size``, ``compress_chunk``). Ein Doppelgaenger davon
waere eine Zusicherung ueber meine Vorstellung des Katalogs, nicht ueber
den Katalog — und genau dort lagen die beiden Fehlbefunde, die
Paragraph 5.68 meint.

**Die Groesse ist seit dem 01.12.2026 eine Zusicherung.** Vorher
pruefte jeder Test dieser Datei Anzahl und Kennzeichen — also das, was
das Werkzeug **entscheidet** — und keiner die Bytes, also das, was es
**ausgibt**. Die Abfrage war falsch, in jeder Zeile stand ``0.0 MB``,
und die Suite war gruen. Ein Wert, auf den sich im Code niemand
verlaesst, wird nicht geprueft; der Betreiber liest ihn aber, um zu
entscheiden, ob der Handgriff etwas gebracht hat.

**Der echte Lauf wird im Test zurueckgenommen.** Er faellt in dieselbe
Datenbank, in der 2300 andere Tests arbeiten; ein verdichtetes
``event_log`` und eine stehengebliebene ``compress``-Eigenschaft waeren
genau die Art Rest, die am 27.11.2026 einen fremden Test rot gemacht hat
(Paragraph 5.39). Das ``finally`` packt aus und schaltet ab.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path as FsPath

import pytest
import pytest_asyncio
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from alembic import command
from heizung.models.enums import CommandReason, EventLogLayer
from heizung.models.event_log import EventLog
from heizung.models.room import Room
from heizung.models.room_type import RoomType
from heizung.scripts import event_log_verdichten as werkzeug

DATABASE_URL = os.environ.get("DATABASE_URL")
PREFIX = "t-verd"

pytestmark = pytest.mark.skipif(
    not DATABASE_URL, reason="DATABASE_URL nicht gesetzt - DB-Tests brauchen Postgres"
)


@pytest_asyncio.fixture(scope="module", autouse=True)
async def _migrate_db() -> None:
    if not DATABASE_URL:
        return
    backend_root = FsPath(__file__).resolve().parents[1]
    cfg = Config(str(backend_root / "alembic.ini"))
    cfg.set_main_option("script_location", str(backend_root / "alembic"))
    cfg.set_main_option("sqlalchemy.url", DATABASE_URL)
    await asyncio.to_thread(command.upgrade, cfg, "head")


@pytest_asyncio.fixture(scope="module", autouse=True)
async def _policy_angehalten(_migrate_db: None) -> AsyncIterator[None]:
    """Haelt den Verdichtungs-Auftrag aus Migration ``0043`` fuer diese Datei an.

    Der Auftrag beginnt laut Migration in der naechsten Nacht um 03:00
    Ortszeit und laeuft dann taeglich. Faellt ein Testlauf genau in diese
    Minute, verdichtet er im Hintergrund die Chunks, die der
    Trockenlauf-Test gerade zaehlt — ein roter Test, der von der Uhr
    abhaengt und nicht vom Code. Dieselbe Wurzel wie Paragraph 5.59:
    zwei Zeitquellen in einer Zusicherung, hier die zweite im Scheduler
    der Datenbank.

    Im ``finally`` geht er wieder an. Bricht ein Lauf vorher ab, bleibt
    er in der **Test**-Datenbank angehalten; ``test_event_log_policy``
    sagt in seiner Fehlermeldung, wie man ihn weckt.

    **Dieses Anhalten genuegt allein nicht**, und das war die Ursache des
    fluechtigen Laufs vom 06.12.2026: es wirkt erst ab dem Beginn dieses
    Moduls, und was der Auftrag **vorher** verdichtet hat, nimmt es nicht
    zurueck. Den Zustand stellt deshalb ``alte_zeilen`` her — dort steht
    der Hergang.
    """
    if not DATABASE_URL:
        yield
        return
    engine = create_async_engine(DATABASE_URL)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    async with maker() as session:
        auftrag = await session.scalar(
            text(
                "SELECT job_id FROM timescaledb_information.jobs "
                "WHERE proc_name = 'policy_compression' AND hypertable_name = 'event_log'"
            )
        )
        if auftrag is not None:
            await session.execute(text("SELECT alter_job(:j, scheduled => false)"), {"j": auftrag})
            await session.commit()
    try:
        yield
    finally:
        if auftrag is not None:
            async with maker() as session:
                await session.execute(
                    text("SELECT alter_job(:j, scheduled => true)"), {"j": auftrag}
                )
                await session.commit()
        await engine.dispose()


@pytest_asyncio.fixture
async def setup_engine() -> AsyncIterator[AsyncEngine]:
    engine = create_async_engine(DATABASE_URL or "", poolclass=None)
    yield engine
    await engine.dispose()


# ---------------------------------------------------------------------------
# Die Schalter — reine Pruefung, ohne Datenbank.
# ---------------------------------------------------------------------------


def _args(**kw: object) -> argparse.Namespace:
    grund = {"ausfuehren": False, "zuruecknehmen": False, "aelter_als_tage": 14}
    grund.update(kw)
    return argparse.Namespace(**grund)


def test_beide_schalter_zusammen_sind_kein_lauf(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """``--ausfuehren --zuruecknehmen`` ist ein Tippfehler, kein Lauf.

    Und ein Tippfehler, der die Tabelle zweimal anfasst. Geprueft wird
    ueber ``main``, aber **ohne** ``_verteile`` — ein zweiter Event-Loop
    in der Suite macht Schaden in einer anderen Datei (Paragraph 5.14,
    Nachtrag vom 01.11.).
    """
    monkeypatch.setattr("sys.argv", ["x", "--ausfuehren", "--zuruecknehmen"])
    monkeypatch.setattr(werkzeug, "_verteile", lambda _a: pytest.fail("darf nicht laufen"))
    assert werkzeug.main() == 2
    assert "keinen Lauf" in capsys.readouterr().out


def test_unter_sieben_tagen_bricht_ab(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Sieben Tage ist das Chunk-Intervall — darunter liegt der laufende Chunk.

    Die Engine schreibt dort jede Minute hinein. Ein Werkzeug, das ihn
    verdichtet, weil jemand ``--aelter-als-tage 1`` getippt hat, greift in
    den laufenden Betrieb.
    """
    monkeypatch.setattr("sys.argv", ["x", "--ausfuehren", "--aelter-als-tage", "3"])
    monkeypatch.setattr(werkzeug, "_verteile", lambda _a: pytest.fail("darf nicht laufen"))
    assert werkzeug.main() == 2
    assert "laufenden Chunk" in capsys.readouterr().out


def test_die_vorgabe_ist_der_trockenlauf(monkeypatch: pytest.MonkeyPatch) -> None:
    """Ohne Schalter wird gezaehlt und nichts geaendert.

    Das ist die Zusicherung, auf die sich der Betreiber verlaesst, wenn er
    den Befehl aus dem RUNBOOK ohne Nachdenken eintippt.
    """
    gesehen: list[argparse.Namespace] = []
    monkeypatch.setattr("sys.argv", ["x"])
    monkeypatch.setattr(werkzeug, "_verteile", lambda a: (gesehen.append(a), 0)[1])
    assert werkzeug.main() == 0
    assert gesehen[0].ausfuehren is False
    assert gesehen[0].zuruecknehmen is False
    assert gesehen[0].aelter_als_tage == werkzeug.VORGABE_TAGE


# ---------------------------------------------------------------------------
# Gegen die Datenbank.
# ---------------------------------------------------------------------------


#: Wie weit die Zeilen der Fixture zurueckliegen.
#:
#: **Zweiundzwanzig, nicht zwanzig** (korrigiert am 06.12.2026). Das
#: Werkzeug sieht einen Chunk, wenn dessen **Ende** vor mehr als 14 Tagen
#: liegt. Das Chunk-Intervall ist sieben Tage (Migration ``0003b``), und
#: die Grenzen liegen an Vielfachen von sieben Tagen **seit der Epoche** —
#: nicht relativ zum Einfuegen. Das Ende des Chunks liegt also bis zu
#: sieben Tage **nach** der eingefuegten Zeit; erst jenseits von 21 Tagen
#: ist es in jedem Fall jenseits der Grenze.
#:
#: Mit zwanzig Tagen fiel die Fixture an **einem von sieben** Kalendertagen
#: in den jungen Bereich, und der erste solche Tag war auf den Tag
#: berechenbar: der **09.12.2026** (gerechnet gegen die Testdatenbank am
#: 06.12.2026 — das Chunk-Ende haette dann auf dem 26.11. gelegen, die
#: Grenze auf dem 25.11.). Rot geworden waeren
#: ``test_die_chunk_groesse_steht_nicht_auf_null`` und
#: ``test_die_groesse_nach_dem_lauf_kommt_aus_dem_internen_chunk``, ohne
#: dass jemand eine Zeile geaendert haette.
#:
#: Zweiundzwanzig ist einundzwanzig mit einem Tag Luft. Ein Wert genau auf
#: der Grenze pruefte, wie der Vergleich rundet, nicht was das Werkzeug tut
#: (Paragraph 5.59).
TAGE_ZURUECK = 22


async def _alle_chunks_auspacken(session: AsyncSession) -> int:
    """Packt jeden verdichteten Chunk von ``event_log`` aus; gibt deren Zahl zurueck.

    **Nur wenn es etwas auszupacken gibt.** ``decompress_chunk`` bricht auf
    einer Tabelle ohne eingeschaltete Verdichtung mit „missing
    columnstore-enabled hypertable" ab, und das war der Fehler im
    Aufraeumen des Trockenlauf-Tests, der gar nichts verdichtet.
    """
    verdichtet = await session.scalar(
        text(
            "SELECT count(*) FROM timescaledb_information.chunks "
            "WHERE hypertable_name = 'event_log' AND is_compressed"
        )
    )
    if not verdichtet:
        return 0
    await session.execute(
        text("SELECT decompress_chunk(c, if_compressed => true) FROM show_chunks('event_log') c")
    )
    await session.commit()
    return int(verdichtet)


@pytest_asyncio.fixture
async def alte_zeilen(setup_engine: AsyncEngine) -> AsyncIterator[int]:
    """Ein Zimmer mit Trace-Zeilen, die ``TAGE_ZURUECK`` Tage zurueckliegen.

    Jenseits der Vorgabe von 14, also im Zugriff des Werkzeugs, und in
    einem Chunk, in den der laufende Betrieb nicht mehr schreibt. Warum
    die Zahl 22 ist und nicht 20, steht an der Konstante.

    **Ausgepackt wird am Anfang und am Ende** (06.12.2026). Am Ende, damit
    diese Datei keinen verdichteten Rest hinterlaesst (Paragraph 5.39) —
    und am Anfang, weil sie nicht die einzige Stelle ist, die ``event_log``
    verdichtet: Migration ``0043`` legt einen **Auftrag** dafuer an, und der
    laeuft im Hintergrund der Datenbank.

    ``_policy_angehalten`` haelt ihn fuer die Dauer dieses Moduls an, und
    das genuegt **nicht**. Der Auftrag kann **vor** dem Modul gelaufen
    sein; was er dann verdichtet hat, macht kein Anhalten rueckgaengig. Und
    er hat in dieser Datenbank etwas zu tun, auch wenn ``event_log`` leer
    ist: leere alte Chunks aus frueheren Laeufen bleiben stehen (gemessen
    am 06.12.2026: null Zeilen, zwei Chunks jenseits der Grenze).

    **So entstand der fluechtige Lauf vom 06.12.2026.** Der Container
    stand ueber Nacht; beim Start um 06:06 UTC war der Auftrag seit 03:00
    faellig, der Planer startete ihn zwoelf Sekunden spaeter (gemessen),
    und er verdichtete die beiden leeren Altchunks. Der Gesamtlauf um
    06:37 fand sie vor: ``test_der_trockenlauf_aendert_nichts`` rot, alle
    uebrigen gruen — weil das Aufraeumen hier danach auspackte. Der
    identische zweite Lauf war gruen. Was die Nachschau zusaetzlich
    erschwert hat: ``test_migrations_roundtrip`` legt die Policy spaeter im
    Lauf **neu** an, und damit steht der Auftrag hinterher auf
    ``total_runs = 0`` — die Zahlen entlasten einen Auftrag, den es zur
    Tatzeit nicht mehr gibt.
    """
    maker = async_sessionmaker(setup_engine, expire_on_commit=False)
    short = uuid.uuid4().hex[:6]
    basis = datetime.now(tz=UTC) - timedelta(days=TAGE_ZURUECK)

    async with maker() as session:
        # Der Zustand, den die Tests dieser Datei zusichern, ist „kein
        # Chunk verdichtet". Hergestellt wird er hier, nicht angenommen.
        await _alle_chunks_auspacken(session)

    async with maker() as session:
        rt = RoomType(name=f"{PREFIX}-rt-{short}", default_t_occupied=Decimal("22.0"))
        session.add(rt)
        await session.flush()
        room = Room(number=f"{PREFIX}-{short}", room_type_id=rt.id)
        session.add(room)
        await session.flush()
        session.add_all(
            [
                EventLog(
                    time=basis + timedelta(minutes=i),
                    room_id=room.id,
                    evaluation_id=uuid.uuid4(),
                    layer=EventLogLayer.HARD_CLAMP,
                    setpoint_in=Decimal("21.0"),
                    setpoint_out=Decimal("22.0"),
                    reason=CommandReason.VACANT_SETPOINT,
                    details={"quelle": "test", "nr": i},
                )
                for i in range(50)
            ]
        )
        await session.commit()
        room_id = room.id
        rt_id = rt.id

    try:
        yield room_id
    finally:
        async with maker() as session:
            # Erst auspacken: aus einem verdichteten Chunk zu loeschen
            # ist teuer und im Aufraeumen unnoetig.
            await _alle_chunks_auspacken(session)
            await session.execute(text("ALTER TABLE event_log SET (timescaledb.compress = false)"))
            await session.commit()
            await session.execute(text("DELETE FROM event_log WHERE room_id = :r"), {"r": room_id})
            await session.execute(text("DELETE FROM room WHERE id = :r"), {"r": room_id})
            await session.execute(text("DELETE FROM room_type WHERE id = :i"), {"i": rt_id})
            await session.commit()


async def test_event_log_ist_eine_hypertable(setup_engine: AsyncEngine) -> None:
    """Die Voraussetzung, auf der alles andere steht — geprueft, nicht angenommen."""
    maker = async_sessionmaker(setup_engine, expire_on_commit=False)
    async with maker() as session:
        assert await werkzeug._hypertable_vorhanden(session) is True


async def test_der_trockenlauf_aendert_nichts(
    alte_zeilen: int, setup_engine: AsyncEngine, capsys: pytest.CaptureFixture[str]
) -> None:
    """Zaehlen, nicht anfassen.

    Geprueft wird nicht nur der Rueckgabewert, sondern dass **danach kein
    Chunk verdichtet** ist. Ein Trockenlauf, der am Ende doch etwas tut,
    waere der teuerste Fehler dieses Werkzeugs.
    """
    maker = async_sessionmaker(setup_engine, expire_on_commit=False)
    async with maker() as session:
        eigener = await _eigener_chunk(session, alte_zeilen)
        chunks = await werkzeug.lies_chunks(session, aelter_als_tage=14)
        # **Der eigene Chunk**, nicht „irgendeiner". Jenseits der Grenze
        # stehen in dieser Datenbank auch leere Chunks aus fremdem
        # Aufraeumen; auf ihnen haette die Meldung „Fixture greift nicht"
        # nicht gestimmt, und die Zusicherung haette gehalten, waehrend
        # die Fixture ins Leere greift (Paragraph 5.39).
        assert any(c.name == eigener for c in chunks), (
            f"{eigener} fehlt jenseits von 14 Tagen — Fixture greift nicht"
        )
        assert await werkzeug._trockenlauf(session, tage=14) == 0

    async with maker() as session:
        danach = await werkzeug.lies_chunks(session, aelter_als_tage=14)
    assert not any(c.verdichtet for c in danach)
    ausgabe = capsys.readouterr().out
    assert "Trockenlauf" in ausgabe
    assert "unbekannt" in ausgabe  # noch kein Faktor dieser Datenbank


async def test_der_echte_lauf_verdichtet_und_laesst_die_zeilen_stehen(
    alte_zeilen: int, setup_engine: AsyncEngine
) -> None:
    """Der Kern: kleiner werden, **ohne** eine Zeile zu verlieren.

    Das ist der Unterschied zwischen Verdichten und Loeschen, und er ist
    der Grund, warum dieser Weg mit Paragraph 0 S3 vertraeglich ist.
    """
    maker = async_sessionmaker(setup_engine, expire_on_commit=False)
    async with maker() as session:
        vorher = await session.scalar(
            text("SELECT count(*) FROM event_log WHERE room_id = :r"), {"r": alte_zeilen}
        )
        assert vorher == 50
        assert await werkzeug._ausfuehren(session, tage=14) == 0

    async with maker() as session:
        chunks = await werkzeug.lies_chunks(session, aelter_als_tage=14)
        assert any(c.verdichtet for c in chunks), "kein Chunk verdichtet"
        # **Die Zeilen sind noch da** — aus dem verdichteten Chunk
        # gelesen.
        nachher = await session.scalar(
            text("SELECT count(*) FROM event_log WHERE room_id = :r"), {"r": alte_zeilen}
        )
        assert nachher == 50
        # Und der Inhalt stimmt, nicht nur die Zahl.
        wert = await session.scalar(
            text("SELECT setpoint_out FROM event_log WHERE room_id = :r ORDER BY time LIMIT 1"),
            {"r": alte_zeilen},
        )
        assert wert == Decimal("22.0")


async def test_der_zweite_lauf_findet_nichts_mehr(
    alte_zeilen: int, setup_engine: AsyncEngine, capsys: pytest.CaptureFixture[str]
) -> None:
    """Wiederholbar: ein schon verdichteter Chunk bricht den Lauf nicht ab.

    Im Wartungsfenster wird ein Befehl auch zweimal getippt.
    """
    maker = async_sessionmaker(setup_engine, expire_on_commit=False)
    async with maker() as session:
        assert await werkzeug._ausfuehren(session, tage=14) == 0
    capsys.readouterr()
    async with maker() as session:
        assert await werkzeug._ausfuehren(session, tage=14) == 0
    assert "Nichts zu tun" in capsys.readouterr().out


async def test_der_trockenlauf_nennt_den_faktor_dieser_datenbank(
    alte_zeilen: int, setup_engine: AsyncEngine, capsys: pytest.CaptureFixture[str]
) -> None:
    """Nach dem ersten echten Lauf steht ein **gemessener** Faktor da.

    Vorher steht „unbekannt" — und das ist der Unterschied zwischen einem
    Befund und einer Zahl aus einer Vorpruefung an nachgebauten Daten
    (Paragraph 5.68).
    """
    maker = async_sessionmaker(setup_engine, expire_on_commit=False)
    async with maker() as session:
        await werkzeug._ausfuehren(session, tage=14)
    capsys.readouterr()
    async with maker() as session:
        assert await werkzeug._trockenlauf(session, tage=14) == 0
    ausgabe = capsys.readouterr().out
    assert "Faktor dieser Datenbank" in ausgabe
    assert "unbekannt" not in ausgabe


async def test_der_rueckweg_packt_wieder_aus(alte_zeilen: int, setup_engine: AsyncEngine) -> None:
    """``--zuruecknehmen`` ist der Rueckweg, den das Wartungsfenster braucht."""
    maker = async_sessionmaker(setup_engine, expire_on_commit=False)
    async with maker() as session:
        await werkzeug._ausfuehren(session, tage=14)
    async with maker() as session:
        assert await werkzeug._zuruecknehmen(session, tage=14) == 0
    async with maker() as session:
        chunks = await werkzeug.lies_chunks(session, aelter_als_tage=14)
        assert not any(c.verdichtet for c in chunks)
        nachher = await session.scalar(
            text("SELECT count(*) FROM event_log WHERE room_id = :r"), {"r": alte_zeilen}
        )
        assert nachher == 50


# ---------------------------------------------------------------------------
# Die Groesse — die Zahl, die der Betreiber liest (01.12.2026).
# ---------------------------------------------------------------------------


async def _eigener_chunk(session: AsyncSession, room_id: int) -> str:
    """Der Chunk, in dem die Zeilen dieses Zimmers liegen.

    ``tableoid`` nennt die Relation, aus der eine Zeile kam — bei einer
    Hypertable also den Chunk. Das ist genauer als „irgendein Chunk
    jenseits der Grenze": in derselben Datenbank arbeiten andere Tests,
    und ein leerer Chunk aus einem fremden Aufraeumen darf diese
    Zusicherung nicht tragen (Paragraph 5.39).
    """
    name = await session.scalar(
        text("SELECT DISTINCT tableoid::regclass::text FROM event_log WHERE room_id = :r"),
        {"r": room_id},
    )
    assert name, "keine Zeile des Fixtures gefunden"
    return str(name)


async def test_die_chunk_groesse_steht_nicht_auf_null(
    alte_zeilen: int, setup_engine: AsyncEngine
) -> None:
    """Der Chunk mit 50 Zeilen belegt Platz, und das Werkzeug muss ihn nennen.

    Bis zum 01.12.2026 stand hier ``0.0 MB``: ``chunks_detailed_size``
    wurde mit einem **Chunk** aufgerufen und nimmt eine **Hypertable**.
    Sie gibt dann keine Zeile zurueck und keinen Fehler — die Summe
    daneben wurde ``NULL``, das ``coalesce`` machte eine Null daraus.
    Verdichtet wurde trotzdem richtig; falsch war nur die Zahl, an der
    man es ablesen soll.
    """
    maker = async_sessionmaker(setup_engine, expire_on_commit=False)
    async with maker() as session:
        eigener = await _eigener_chunk(session, alte_zeilen)
        chunks = await werkzeug.lies_chunks(session, aelter_als_tage=14)

    passend = [c for c in chunks if c.name == eigener]
    assert passend, f"{eigener} fehlt in lies_chunks — Fixture oder Grenze passt nicht"
    assert passend[0].bytes_gesamt > 0, (
        "Chunk-Groesse 0: chunks_detailed_size wurde wieder mit einem Chunk "
        "statt mit der Hypertable aufgerufen"
    )
    assert passend[0].schema == "_timescaledb_internal"
    assert passend[0].chunk.startswith("_hyper_")


async def test_die_groesse_nach_dem_lauf_kommt_aus_dem_internen_chunk(
    alte_zeilen: int, setup_engine: AsyncEngine, capsys: pytest.CaptureFixture[str]
) -> None:
    """Nach der Verdichtung liegt der Platz im internen Chunk — und wird gezaehlt.

    ``pg_total_relation_size`` auf den **sichtbaren** Chunk waere der
    kuerzere Weg und der falsche: an diesem Fixture gemessen (50 Zeilen,
    01.12.2026) stehen danach 24 kB im sichtbaren Chunk gegen 90 kB in
    ``chunks_detailed_size`` — ein Gewinn von 99 Prozent, den es nicht
    gibt. Die Zusicherung haelt genau diese zwei Zahlen gegeneinander;
    ein ``> 0`` allein wuerde den kurzen Weg durchlassen.
    """
    maker = async_sessionmaker(setup_engine, expire_on_commit=False)
    async with maker() as session:
        eigener = await _eigener_chunk(session, alte_zeilen)
        assert await werkzeug._ausfuehren(session, tage=14) == 0

    async with maker() as session:
        chunks = await werkzeug.lies_chunks(session, aelter_als_tage=14)
        nachher = [c for c in chunks if c.name == eigener]
        assert nachher and nachher[0].verdichtet, f"{eigener} ist nicht verdichtet"
        sichtbar = await session.scalar(
            text("SELECT pg_total_relation_size(cast(:c AS regclass))"), {"c": eigener}
        )
        # ``_ausfuehren`` druckt die Zahl aus ``_groesse``; sie muss
        # dieselbe Quelle haben wie die Liste, sonst stimmt die Ausgabe
        # nicht mit dem Trockenlauf danach zusammen.
        aus_groesse = await werkzeug._groesse(session, nachher[0])

    assert nachher[0].bytes_gesamt > 0, "nach der Verdichtung null Bytes — Abfrage falsch"
    assert nachher[0].bytes_gesamt > int(sichtbar or 0), (
        "Die Groesse zaehlt den internen Chunk nicht mit — das ist der "
        "pg_total_relation_size-Weg, und der zeigt einen Gewinn, den es nicht gibt"
    )
    assert aus_groesse == nachher[0].bytes_gesamt
    assert eigener in capsys.readouterr().out

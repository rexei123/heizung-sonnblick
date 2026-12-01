"""Die Verdichtungs-Policy aus Migration 0043 (01.12.2026).

**Die Bedingung des Betreibers an diesen PR** lautete: die Migration
darf selbst keinen Grosslauf starten, und das soll belegt sein. Genau
dafuer ist die zweite Haelfte dieser Datei da — sie legt eine **eigene**
Hypertable mit Chunks jenseits der Grenze an, laesst die Anweisungen der
Migration darauf laufen und prueft danach, dass **kein** Chunk
verdichtet ist, der Auftrag aber steht.

**Warum gegen echtes TimescaleDB.** Ob ``add_compression_policy``
sofort verdichtet oder nur eine Zeile in den Auftragskatalog schreibt,
ist eine Eigenschaft der Erweiterung und keine meiner Vorstellung davon
(Paragraph 5.50, Paragraph 5.68). Ein Doppelgaenger haette hier genau
nichts belegt.

**Die Anweisungen werden nicht abgeschrieben**, sondern aus der
Migration gelesen (``ANWEISUNGEN``). Eine Kopie im Test wuerde beim
naechsten Nachjustieren still auseinanderlaufen — und dieser Test ist
dann der letzte, der es merkt.
"""

from __future__ import annotations

import asyncio
import importlib.util
import os
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from pathlib import Path as FsPath
from types import ModuleType

import pytest
import pytest_asyncio
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker, create_async_engine

from alembic import command
from heizung.scripts import event_log_verdichten as werkzeug

DATABASE_URL = os.environ.get("DATABASE_URL")

pytestmark = pytest.mark.skipif(
    not DATABASE_URL, reason="DATABASE_URL nicht gesetzt - DB-Tests brauchen Postgres"
)


def _lies_migration() -> ModuleType:
    """Laedt ``0043`` als Modul — ``alembic/versions`` ist kein Paket."""
    pfad = (
        FsPath(__file__).resolve().parents[1] / "alembic" / "versions" / "0043_event_log_policy.py"
    )
    spec = importlib.util.spec_from_file_location("migration_0043", pfad)
    assert spec and spec.loader, pfad
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


MIGRATION = _lies_migration()


@pytest_asyncio.fixture(scope="module", autouse=True)
async def _migrate_db() -> None:
    if not DATABASE_URL:
        return
    backend_root = FsPath(__file__).resolve().parents[1]
    cfg = Config(str(backend_root / "alembic.ini"))
    cfg.set_main_option("script_location", str(backend_root / "alembic"))
    cfg.set_main_option("sqlalchemy.url", DATABASE_URL)
    await asyncio.to_thread(command.upgrade, cfg, "head")


@pytest_asyncio.fixture
async def setup_engine() -> AsyncIterator[AsyncEngine]:
    engine = create_async_engine(DATABASE_URL or "", poolclass=None)
    yield engine
    await engine.dispose()


# ---------------------------------------------------------------------------
# Eine Wahrheit an zwei Stellen — ohne Datenbank.
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("in_der_migration", "im_werkzeug"),
    [
        (MIGRATION.SEGMENTBY, werkzeug.SEGMENTBY),
        (MIGRATION.ORDERBY, werkzeug.ORDERBY),
        (MIGRATION.NACH_TAGEN, werkzeug.VORGABE_TAGE),
        (MIGRATION.TABELLE, werkzeug.TABELLE),
    ],
)
def test_migration_und_werkzeug_sagen_dasselbe(
    in_der_migration: object, im_werkzeug: object
) -> None:
    """Die Verdichtungs-Eigenschaften stehen an zwei Stellen und muessen gleich sein.

    Die Migration liest **keine** Modulkonstante der Anwendung — sie ist
    ein historisches Stueck und muss in zwei Jahren noch dasselbe tun.
    Der Preis ist eine zweite Stelle, und dieser Test ist die Bremse
    dagegen.

    **Er ist nicht kosmetisch.** ``ALTER TABLE ... SET
    (timescaledb.compress_segmentby = ...)`` nimmt auch andere Werte an,
    wenn schon verdichtete Chunks liegen — ohne Fehler und ohne Warnung
    (gemessen am 01.12.2026 gegen TimescaleDB 2.26.3). Laufen die beiden
    Stellen auseinander, hat die Tabelle danach zwei Formen, je nachdem
    wer zuletzt geschrieben hat, und nichts meldet es.
    """
    assert in_der_migration == im_werkzeug


# ---------------------------------------------------------------------------
# Was die Migration in dieser Datenbank hinterlassen hat.
# ---------------------------------------------------------------------------


async def test_der_auftrag_steht_auf_event_log(setup_engine: AsyncEngine) -> None:
    """Nach ``upgrade head`` gibt es genau einen Verdichtungs-Auftrag fuer ``event_log``.

    Geprueft wird die Grenze (14 Tage, dieselbe wie im Werkzeug), der
    Takt und dass der erste Start **in der Nacht** liegt. Die Nachtstunde
    ist kein Geschmack: ist beim Einspielen noch ein Rueckstand offen,
    holt ihn der erste Lauf in einem Zug.
    """
    maker = async_sessionmaker(setup_engine, expire_on_commit=False)
    async with maker() as session:
        zeilen = (
            await session.execute(
                text(
                    "SELECT job_id, scheduled, schedule_interval, "
                    "       config->>'compress_after' AS nach, "
                    "       extract(hour from initial_start AT TIME ZONE :tz) AS stunde "
                    "FROM timescaledb_information.jobs "
                    "WHERE proc_name = 'policy_compression' AND hypertable_name = :t"
                ),
                {"t": werkzeug.TABELLE, "tz": MIGRATION.ZEITZONE},
            )
        ).all()

    assert len(zeilen) == 1, f"{len(zeilen)} Auftraege statt einem"
    auftrag = zeilen[0]
    assert auftrag.nach == f"{werkzeug.VORGABE_TAGE} days"
    assert auftrag.schedule_interval.days == 1
    assert int(auftrag.stunde) == MIGRATION.STUNDE
    assert auftrag.scheduled is True, (
        "Der Auftrag ist angehalten. In der Test-Datenbank haelt ihn "
        "test_event_log_verdichten.py waehrend seines Laufs an und weckt ihn danach "
        "wieder; ein abgebrochener Lauf laesst ihn schlafen. Wecken: "
        f"SELECT alter_job({auftrag.job_id}, scheduled => true);"
    )


# ---------------------------------------------------------------------------
# Der Beleg: die Migration verdichtet nichts.
# ---------------------------------------------------------------------------


@pytest_asyncio.fixture
async def eigene_hypertable(setup_engine: AsyncEngine) -> AsyncIterator[str]:
    """Eine eigene Hypertable mit Chunks, die 20 bis 60 Tage zurueckliegen.

    **Eigene**, nicht ``event_log``: die Anweisungen der Migration
    laufen hier scharf, und ein Grosslauf auf der echten Trace-Tabelle
    waere im Testlauf genau der Rest, den Paragraph 5.39 meint. Die
    Tabelle traegt die vier Spalten des Primaerschluessels von
    ``event_log``, weil ``ORDERBY`` sie nennt.
    """
    tabelle = f"probe_policy_{uuid.uuid4().hex[:8]}"
    maker = async_sessionmaker(setup_engine, expire_on_commit=False)
    async with maker() as session:
        await session.execute(
            text(f"""
            CREATE TABLE {tabelle} (
                time timestamptz NOT NULL,
                room_id integer NOT NULL,
                evaluation_id uuid NOT NULL,
                layer text NOT NULL,
                details jsonb,
                PRIMARY KEY (time, room_id, evaluation_id, layer)
            )
            """)  # noqa: S608 — der Name ist hier erzeugt, keine Eingabe
        )
        await session.execute(
            text(
                "SELECT create_hypertable(cast(:t AS regclass), 'time', "
                "chunk_time_interval => INTERVAL '7 days')"
            ),
            {"t": tabelle},
        )
        await session.execute(
            text(f"""
            INSERT INTO {tabelle} (time, room_id, evaluation_id, layer, details)
            SELECT now() - make_interval(days => 60) + make_interval(mins => g * 10),
                   (g % 20) + 1,
                   gen_random_uuid(),
                   'HARD_CLAMP',
                   jsonb_build_object('quelle', 'probe', 'nr', g)
            FROM generate_series(0, 5760) g
            """)  # noqa: S608 — derselbe erzeugte Name
        )
        await session.commit()
    try:
        yield tabelle
    finally:
        async with maker() as session:
            # ``DROP TABLE`` nimmt den Auftrag mit (gemessen am
            # 01.12.2026) — kein verwaister Eintrag im Katalog.
            await session.execute(text(f"DROP TABLE IF EXISTS {tabelle}"))  # noqa: S608
            await session.commit()


async def test_die_migration_legt_den_auftrag_an_und_verdichtet_nichts(
    eigene_hypertable: str, setup_engine: AsyncEngine
) -> None:
    """Der Beleg, den der Betreiber verlangt hat.

    Vor dem Lauf liegen Chunks jenseits der 14 Tage — sonst wuerde dieser
    Test nichts zeigen. Nach den beiden Anweisungen der Migration steht
    der Auftrag mit einem Start in der Zukunft, und **kein** Chunk ist
    verdichtet: ``add_compression_policy`` schreibt eine Zeile in den
    Auftragskatalog und faengt nicht an zu arbeiten.
    """
    maker = async_sessionmaker(setup_engine, expire_on_commit=False)
    frage_chunks = text(
        "SELECT count(*) AS gesamt, count(*) FILTER (WHERE is_compressed) AS verdichtet "
        "FROM timescaledb_information.chunks "
        "WHERE hypertable_name = :t AND range_end < now() - make_interval(days => :tage)"
    )
    merkmale = {"t": eigene_hypertable, "tage": werkzeug.VORGABE_TAGE}

    async with maker() as session:
        vorher = (await session.execute(frage_chunks, merkmale)).one()
        assert vorher.gesamt >= 2, f"nur {vorher.gesamt} Chunk(s) jenseits der Grenze"
        assert vorher.verdichtet == 0

        for anweisung in MIGRATION.ANWEISUNGEN:
            await session.execute(text(anweisung.format(tabelle=eigene_hypertable)))
        await session.commit()

    async with maker() as session:
        nachher = (await session.execute(frage_chunks, merkmale)).one()
        auftrag = (
            await session.execute(
                text(
                    "SELECT j.job_id, j.next_start, s.total_runs "
                    "FROM timescaledb_information.jobs j "
                    "LEFT JOIN timescaledb_information.job_stats s USING (job_id) "
                    "WHERE j.proc_name = 'policy_compression' AND j.hypertable_name = :t"
                ),
                {"t": eigene_hypertable},
            )
        ).all()

    assert nachher.gesamt == vorher.gesamt
    assert nachher.verdichtet == 0, (
        f"{nachher.verdichtet} Chunk(s) verdichtet — die Migration hat einen Lauf gestartet"
    )
    assert len(auftrag) == 1
    assert auftrag[0].next_start > datetime.now(tz=UTC)
    assert (auftrag[0].total_runs or 0) == 0


async def test_die_migration_setzt_die_eigenschaften_der_hypertable(
    eigene_hypertable: str, setup_engine: AsyncEngine
) -> None:
    """Segmentiert nach Zimmer, sortiert nach Zeit absteigend — und nach dem Rest des Schluessels.

    ``orderby`` nennt alle uebrigen Spalten des Primaerschluessels, damit
    die Datenbank die Eindeutigkeit nach der Verdichtung weiter pruefen
    kann. Geprueft wird hier der Katalog, nicht die Zeichenkette, die
    hineingegangen ist: TimescaleDB normalisiert sie
    (``"time" DESC,evaluation_id,layer``), und ein Vergleich auf die
    Eingabe wuerde beim naechsten Format-Wechsel grundlos rot.
    """
    maker = async_sessionmaker(setup_engine, expire_on_commit=False)
    async with maker() as session:
        for anweisung in MIGRATION.ANWEISUNGEN:
            await session.execute(text(anweisung.format(tabelle=eigene_hypertable)))
        await session.commit()

        zeilen = (
            await session.execute(
                text(
                    "SELECT attname, segmentby_column_index AS seg, "
                    "       orderby_column_index AS ord, orderby_asc AS aufsteigend "
                    "FROM timescaledb_information.compression_settings "
                    "WHERE hypertable_name = :t"
                ),
                {"t": eigene_hypertable},
            )
        ).all()

    nach_segment = {z.attname: z.seg for z in zeilen if z.seg is not None}
    nach_ordnung = {z.attname: (z.ord, z.aufsteigend) for z in zeilen if z.ord is not None}

    assert nach_segment == {werkzeug.SEGMENTBY: 1}
    assert nach_ordnung == {
        "time": (1, False),
        "evaluation_id": (2, True),
        "layer": (3, True),
    }

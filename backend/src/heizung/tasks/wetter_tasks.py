"""Beat-Tasks: Wetter aufzeichnen (05.12.2026).

Zwei Taktgeber, weil es zwei verschiedene Daten sind:

* ``hole_wetter_messwerte`` — alle zehn Minuten, der Takt der TAWES-
  Stationen. Jeder Lauf holt die letzten ``wetter_rueckblick_h`` Stunden
  erneut; damit **heilt eine Luecke von selbst**, solange die Quelle
  innerhalb dieses Fensters zurueckkommt. Das ist die ganze
  Nachlade-Logik, und sie besteht aus einer Zahl in der Konfiguration
  (Paragraph 0 S6).
* ``hole_wetter_prognose`` — alle drei Stunden, der Takt der Modellaeufe.
  Haeufiger zu fragen liefert denselben Lauf noch einmal; der ``UPSERT``
  wirft ihn weg, aber die Abfrage kostet trotzdem.

**Ein Ausfall der Wetterquelle bricht nichts.** Beide Tasks fangen
``GeoSphereError`` und melden ihn als Protokollzeile. Die Heizung haengt
an keinem dieser Werte — sie regelt gegen Messwerte aus dem Haus, und
das bleibt so, bis der Algorithmus kommt (Spezifikation E). Deshalb
**kein** Alarm und **keine** Mail: ein Melder fuer eine Datenquelle, die
heute nichts steuert, waere ein Melder, den niemand braucht und den
jeder nach drei Wochen ignoriert (Paragraph 5.79).

**Was dafuer ueberwacht wird, ist die Wirkung** (Paragraph 5.76): wie
viele Tage Wetter vorliegen, steht im Reiter „Analyse" und entscheidet,
ob die Regeln mit „braucht Wetter" urteilen. Bleibt die Zahl stehen,
sieht man es dort — und nicht an einem gruenen Task-Status.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from heizung.celery_app import app
from heizung.config import get_settings
from heizung.services import geosphere, wetter

logger = logging.getLogger(__name__)


@contextlib.asynccontextmanager
async def _task_session() -> AsyncIterator[AsyncSession]:
    """Eigene Engine je Lauf — dieselbe Form wie in ``platten_tasks``."""
    settings = get_settings()
    engine = create_async_engine(
        settings.database_url,
        echo=False,
        pool_pre_ping=False,
        pool_size=2,
        max_overflow=0,
    )
    try:
        session_factory = async_sessionmaker(engine, expire_on_commit=False)
        async with session_factory() as session:
            yield session
    finally:
        await engine.dispose()


async def _run_messwerte() -> dict[str, Any]:
    settings = get_settings()
    bis = datetime.now(tz=UTC).replace(second=0, microsecond=0)
    ab = bis - timedelta(hours=settings.wetter_rueckblick_h)

    # Die Strahlungsstation nur, wenn sie konfiguriert und eine andere
    # ist: dieselbe Station zweimal zu fragen ist ein Aufruf zu viel.
    stationen = [settings.wetter_station_id]
    zweite = settings.wetter_strahlung_station_id
    if zweite and zweite != settings.wetter_station_id:
        stationen.append(zweite)

    ergebnis: dict[str, Any] = {"von": ab.isoformat(), "bis": bis.isoformat(), "stationen": {}}
    async with _task_session() as session:
        for station in stationen:
            try:
                werte = await geosphere.lies_messwerte(station, ab, bis)
            except geosphere.GeoSphereError as exc:
                # Kein Alarm, kein Abbruch: die zweite Station soll
                # trotzdem gefragt werden, und der naechste Lauf holt
                # dieselbe Spanne noch einmal.
                logger.warning("wetter_messwerte_ausfall station=%s grund=%s", station, exc)
                ergebnis["stationen"][station] = {"fehler": str(exc)}
                continue
            geschrieben = await wetter.schreibe_messwerte(session, werte)
            ergebnis["stationen"][station] = {"zeilen": geschrieben}
        await session.commit()
    logger.info("wetter_messwerte %s", ergebnis)
    return ergebnis


async def _run_prognose() -> dict[str, Any]:
    settings = get_settings()
    async with _task_session() as session:
        try:
            werte = await geosphere.lies_prognose(settings.hotel_lat, settings.hotel_lon)
        except geosphere.GeoSphereError as exc:
            logger.warning("wetter_prognose_ausfall grund=%s", exc)
            return {"fehler": str(exc)}
        geschrieben = await wetter.schreibe_prognose(session, werte)
        await session.commit()
    ergebnis = {
        "zeilen": geschrieben,
        "lauf": werte[0].ref_time.isoformat() if werte else None,
    }
    logger.info("wetter_prognose %s", ergebnis)
    return ergebnis


@app.task(name="heizung.hole_wetter_messwerte", bind=True)
def hole_wetter_messwerte(self: Any) -> dict[str, Any]:  # noqa: ARG001 - bind=True
    """Zehn-Minuten-Task: Messwerte der Stationen holen und Luecken fuellen."""
    return asyncio.run(_run_messwerte())


@app.task(name="heizung.hole_wetter_prognose", bind=True)
def hole_wetter_prognose(self: Any) -> dict[str, Any]:  # noqa: ARG001 - bind=True
    """Drei-Stunden-Task: den juengsten Modellauf am Hotelstandort holen."""
    return asyncio.run(_run_prognose())

"""Beat-Task: die Auffaelligkeiten vorausrechnen (09.12.2026).

**Warum es diesen Auftrag gibt.** Die zwanzig Regeln brauchen die
Datenlage des Fensters: rund zwanzig Abfragen, plus sechs je Relaiszone,
breitestes Fenster 90 Tage (``auffaelligkeiten/datenlage``). Gemessen am
09.12.2026 auf dem Produktivstand sind das **19,3 Sekunden** — und der
Browser bricht nach 15 ab. Der Unterreiter war damit nicht langsam,
sondern unerreichbar.

Hier laeuft die Rechnung alle dreissig Minuten, und der Abruf liest eine
Zeile (``auffaelligkeiten/schnappschuss``).

**Dreissig Minuten, und warum nicht fuenf.** Das Fenster der Regeln ist
sieben Tage; eine Auffaelligkeit entsteht nicht in einer halben Stunde.
Haeufiger zu rechnen heisst, dieselbe Aussage oefter zu erzeugen und
dabei jedes Mal 19 Sekunden Datenbank zu belegen — neben der Engine, die
jede Minute laeuft. Seltener heisst, dass ein Wegklicken-Rueckweg und
eine behobene Ursache lange im Bild bleiben.

**Was dieser Auftrag ausserdem tut: aufraeumen.** Wegklick-Zeilen, deren
Fall nicht mehr auftritt, werden geloescht — „endet die Auffaelligkeit
und tritt spaeter neu auf, ist das ein neuer Fall" (Spezifikation). Das
stand bis zum 09.12.2026 im Abruf, und damit **schrieb ein Lesevorgang
in die Datenbank**. Hier gehoert es hin: der Abruf ist seither
schreibfrei.

**Ein Ausfall bricht nichts.** Faellt der Lauf, bleibt der alte
Schnappschuss stehen und die Oberflaeche zeigt sein Alter („Stand:
13:30"). Der Betreiber sieht also, dass etwas nicht mehr rechnet —
und zwar an der Wirkung und nicht an einem gruenen Task-Status
(Paragraph 5.76). Deshalb **kein** Alarm und keine Mail: die Heizung
haengt an keiner dieser Zahlen, sie regelt gegen Messwerte.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from collections.abc import AsyncIterator
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from heizung.auffaelligkeiten import schnappschuss
from heizung.auffaelligkeiten.dienst import gesehene_faelle, rechne, vergessene_wegklicks
from heizung.celery_app import app
from heizung.config import get_settings

logger = logging.getLogger(__name__)


@contextlib.asynccontextmanager
async def _task_session() -> AsyncIterator[AsyncSession]:
    """Eigene Engine je Lauf — dieselbe Form wie in ``wetter_tasks``."""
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


async def _run() -> dict[str, Any]:
    begonnen = time.monotonic()
    async with _task_session() as session:
        ergebnis = await rechne(session)
        dauer_ms = int((time.monotonic() - begonnen) * 1000)
        berechnet_am = await schnappschuss.schreibe_stand(session, ergebnis, dauer_ms=dauer_ms)
        vergessen = await vergessene_wegklicks(session, gesehene_faelle(ergebnis))
        await session.commit()
    bericht = {
        "faelle": len(ergebnis.faelle),
        "wartend": len(ergebnis.wartend),
        "vergessen": vergessen,
        "dauer_ms": dauer_ms,
        "berechnet_am": berechnet_am.isoformat(),
    }
    logger.info("auffaelligkeiten_stand %s", bericht)
    return bericht


@app.task(
    name="heizung.rechne_auffaelligkeiten",
    bind=True,
    # Zeitgrenzen, und zwar weit ueber der gemessenen Laufzeit (19,3 s am
    # 09.12.2026): sie sind ein Netz gegen eine Abfrage, die nicht
    # zurueckkommt, und keine Vorgabe. Ein Lauf, der in die Grenze
    # laeuft, laesst den alten Schnappschuss stehen — und sein Alter in
    # der Oberflaeche ist der Melder (Paragraph 5.76).
    soft_time_limit=240,
    time_limit=300,
)
def rechne_auffaelligkeiten(self: Any) -> dict[str, Any]:  # noqa: ARG001 - bind=True
    """Halbstunden-Task: die Auffaelligkeiten rechnen und ablegen."""
    return asyncio.run(_run())

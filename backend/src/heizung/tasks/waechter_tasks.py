"""Waechter-Task: schickt die Engine ueberhaupt noch Befehle? (S1, 10.12.2026)

**Warum dieser Task existiert.** Vom 28.11. bis zum 10.12.2026 hat die
Engine im ganzen Haus keinen Sollwert mehr gesendet. Gefunden wurde es
nicht von einem Melder, sondern weil der Betreiber die Zimmertemperaturen
nachgerechnet hat. Alle vorhandenen Melder standen auf gruen — sie pruefen
Mechanik (Takt, Funk, Offline-Alter), und die Mechanik war in Ordnung. Was
fehlte, war ein Melder auf die **Wirkung** (Paragraph 5.76).

**Takt: zehn Minuten.** Die Fristen sind zwei und sechs Stunden; ein
engerer Takt wuerde nichts fruehet finden. Ein weiterer waere auch
vertretbar, aber der Lauf kostet zwei Abfragen, und bei einem Befund will
man nicht noch eine Stunde warten.

**Der Zustand steht im Audit, nicht in Redis.** Dieselbe Begruendung wie
bei ``funk_tasks._letzter_totalausfall_stand``: er muss den Neustart
ueberleben, und ``alert_throttle`` laesst bei Redis-Ausfall alles durch —
bei einem Zehn-Minuten-Takt waeren das sechs Mails je Stunde, solange
Redis weg ist. Der Melder wuerde seinen eigenen Ausfall vertonen
(Paragraph 5.79).

**Die Entwarnung ist Pflicht, nicht Hoeflichkeit.** Wer eine Alarm-Mail
bekommt und danach nie hoert, dass es vorbei ist, muss jedes Mal selbst
nachsehen — und hoert nach dem dritten Mal auf, die Mails zu lesen.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from heizung.celery_app import app
from heizung.config import get_settings
from heizung.models.business_audit import BusinessAudit
from heizung.models.global_config import GlobalConfig
from heizung.rules.constants import DEFAULT_HOTEL_TIMEZONE
from heizung.services import alert_throttle, engine_waechter, mail_status, mailer
from heizung.services.business_audit_service import record_business_action

logger = logging.getLogger(__name__)

#: Die beiden Marken. Sie sind **gleichzeitig der Zustand** — die juengste
#: von beiden sagt, ob gerade ein Alarm laeuft.
AUDIT_ENGINE_STILLE = "ENGINE_STILLE"
AUDIT_ENGINE_STILLE_ENDE = "ENGINE_STILLE_ENDE"


@contextlib.asynccontextmanager
async def _task_session() -> AsyncIterator[AsyncSession]:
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


async def _letzter_stand(session: AsyncSession) -> tuple[str | None, datetime | None]:
    """Die juengste der beiden Marken — Aktion und Zeitpunkt."""
    stmt = (
        select(BusinessAudit.action, BusinessAudit.ts)
        .where(BusinessAudit.action.in_([AUDIT_ENGINE_STILLE, AUDIT_ENGINE_STILLE_ENDE]))
        .order_by(BusinessAudit.ts.desc())
        .limit(1)
    )
    row = (await session.execute(stmt)).first()
    if row is None:
        return None, None
    return row[0], row[1]


def _audit_werte(lage: engine_waechter.Lage) -> dict[str, Any]:
    return {
        "geraete": len(lage.abweichend),
        "zimmer": len({b.zimmer for b in lage.abweichend}),
        "hausweit_stille_min": lage.hausweit_stille_min,
        "hausweit_letzter_befehl_um": (
            lage.hausweit_letzter_befehl_um.isoformat() if lage.hausweit_letzter_befehl_um else None
        ),
        # Die ersten zehn mit Zahlen. Vollstaendig waere die Zeile bei 69
        # Geraeten unlesbar, und die Liste steht ohnehin in der Kachel.
        "beispiele": [
            {
                "zimmer": b.zimmer,
                "zone": b.zone,
                "dev_eui": b.dev_eui,
                "geraet_soll_c": str(b.geraet_soll_c),
                "engine_soll_c": b.engine_soll_c,
                "stille_min": b.stille_min,
            }
            for b in lage.abweichend[:10]
        ],
    }


async def _run() -> dict[str, Any]:
    """Async-Koerper des Tasks. Public fuer Tests."""
    settings = get_settings()
    async with _task_session() as session:
        lage = await engine_waechter.lage(session, grenze_k=settings.engine_waechter_grenze_k)
        alarm = lage.hausweiter_alarm(grenze_min=settings.engine_waechter_hausweit_min)
        je_geraet = lage.geraete_alarm(grenze_min=settings.engine_waechter_geraet_min)

        ergebnis: dict[str, Any] = {
            "abweichend": len(lage.abweichend),
            "hausweiter_alarm": alarm,
            "geraete_alarm": len(je_geraet),
            "hausweit_stille_min": lage.hausweit_stille_min,
            "gemeldet": False,
            "entwarnt": False,
        }

        letzte_aktion, _ = await _letzter_stand(session)
        laeuft = letzte_aktion == AUDIT_ENGINE_STILLE

        gc = await session.get(GlobalConfig, 1)
        empfaenger = gc.alert_email if gc else None
        zeitzone = (gc.timezone if gc and gc.timezone else None) or DEFAULT_HOTEL_TIMEZONE

        if not alarm:
            if laeuft:
                # **Entwarnung.** Bedingungslos als Zeile, Mail nur mit
                # Adresse — und **ohne** Bremse: eine Entwarnung kommt je
                # Episode genau einmal, weil sie den Zustand umschaltet.
                await record_business_action(
                    session,
                    user_id=None,
                    action=AUDIT_ENGINE_STILLE_ENDE,
                    target_type="haus",
                    target_id=None,
                    old_value=None,
                    new_value=_audit_werte(lage),
                )
                if empfaenger:
                    result = mailer.send_mail(
                        recipient=empfaenger,
                        subject="Heizung Sonnblick: Engine sendet wieder",
                        body=(
                            "Die Heizungssteuerung schickt wieder Sollwerte an "
                            "die Thermostate.\n\n"
                            "Es steht kein Gerät mehr ohne Erklärung neben "
                            "seinem Soll. Nachsehen, ob die Zimmertemperaturen "
                            "in den nächsten Stunden nachziehen — ein kalt "
                            "gewordenes Zimmer braucht Zeit.\n"
                        ),
                    )
                    await mail_status.record_attempt(session, result)
                    ergebnis["entwarnt"] = bool(result.sent)
                else:
                    logger.info("engine_waechter_keine_alarmadresse lage=entwarnung")
            await session.commit()
            return ergebnis

        # Das Audit entsteht **bedingungslos** bei einem Alarm, auch wenn
        # die Bremse greift oder keine Adresse hinterlegt ist. Es ist die
        # Spur; die Mail ist der Weckruf. Dieselbe Trennung wie bei den
        # Health-Alarmen.
        if not laeuft:
            await record_business_action(
                session,
                user_id=None,
                action=AUDIT_ENGINE_STILLE,
                target_type="haus",
                target_id=None,
                old_value=None,
                new_value=_audit_werte(lage),
            )

        if not empfaenger:
            logger.info("engine_waechter_keine_alarmadresse lage=alarm")
            await session.commit()
            return ergebnis

        if not alert_throttle.should_send(
            alert_throttle.KIND_ENGINE_STILLE,
            alert_throttle.SUBJECT_ENGINE_HAUS,
            ttl_s=settings.engine_waechter_mail_sperre_stunden * 3600,
        ):
            logger.info("engine_waechter_mail_gebremst geraete=%d", len(lage.abweichend))
            await session.commit()
            return ergebnis

        result = mailer.send_mail(
            recipient=empfaenger,
            subject=engine_waechter.betreff(lage),
            body=engine_waechter.nachricht(
                lage,
                zeitzone=zeitzone,
                grenze_min=settings.engine_waechter_hausweit_min,
            ),
        )
        # Pflicht fuer neue Alarmwege (``services/mail_status``): wer
        # versendet, haelt das Ergebnis fest.
        await mail_status.record_attempt(session, result)
        await session.commit()

        if not result.sent:
            logger.warning(
                "engine_waechter_mail_nicht_zugestellt grund=%s detail=%s",
                result.reason,
                result.detail,
            )
        ergebnis["gemeldet"] = bool(result.sent)
        return ergebnis


@app.task(name="heizung.pruefe_engine_stille", bind=True)
def pruefe_engine_stille(self: Any) -> dict[str, Any]:  # noqa: ARG001 - bind=True
    """Zehn-Minuten-Takt: geht ueberhaupt ein Engine-Befehl hinaus?"""
    return asyncio.run(_run())

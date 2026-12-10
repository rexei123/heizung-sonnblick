"""Der Beat-Task zum Waechter „Engine sendet nicht" (S1, 10.12.2026).

**Was hier geprueft wird, und was nicht.** Die Entscheidungen (ab wann
Alarm) und die Abfrage haben ihre Tests in ``test_engine_waechter.py``.
Hier geht es nur um das Verhalten des Taktgebers drumherum: entsteht
genau **eine** Zeile je Episode, greift die Bremse, kommt die
**Entwarnung** — und was passiert ohne hinterlegte Adresse.

**Die Zeitachse kommt aus dem Nachbarmodul.** ``_zimmer`` dort baut
Zimmer, Zone, Vicki, Messwert, Engine-Soll und Befehlsverlauf in einem
Stueck. Sie hier nachzubauen hiesse, zwei Fixtures fuer dieselbe Lage zu
pflegen — und die zweite wuerde beim naechsten Schema-Zug vergessen
(Paragraph 5.53). Dasselbe Muster wie ``test_abgleich_erschoepfung``,
das sich ``_FakeRedis`` aus ``test_engine_abgleich`` holt.

**Die Bremse ist echt und laeuft ueber Redis.** Ohne erreichbares Redis
laesst ``alert_throttle.should_send`` alles durch — ein Test, der das
nicht beachtet, prueft bei Redis-Ausfall die Bremse und belegt ihr
Fehlen. Die Tests hier setzen deshalb einen eigenen Doppelgaenger auf
``alert_throttle``, statt sich auf die Umgebung zu verlassen
(Paragraph 5.55).
"""

from __future__ import annotations

import os
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from heizung.config import get_settings
from heizung.models.global_config import GlobalConfig
from heizung.services.mailer import MailResult
from heizung.tasks import waechter_tasks
from tests.conftest import purge_test_data_by_prefix
from tests.test_engine_waechter import DEV_EUI_PATTERN, PREFIX, _zimmer

TEST_DB_URL = os.environ.get("TEST_DATABASE_URL")
SKIP_REASON = "TEST_DATABASE_URL nicht gesetzt - DB-Tests brauchen Postgres"

pytestmark_db = pytest.mark.skipif(TEST_DB_URL is None, reason=SKIP_REASON)

#: Die Adresse, an die der Task melden soll. Kein echtes Postfach.
ADRESSE = "chef@hotel.example.invalid"


@pytest_asyncio.fixture
async def maker(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[Any]:
    """Session-Fabrik auf der Test-DB — und ``DATABASE_URL`` darauf gepinnt.

    Der Task oeffnet seine Session selbst (``_task_session``) und liest
    dafuer ``settings.database_url``. Ohne das Pinnen sieht er eine
    andere Datenbank als der Aufbau hier (Paragraph 5.48).
    """
    if TEST_DB_URL is None:
        pytest.skip(SKIP_REASON)
    monkeypatch.setenv("DATABASE_URL", TEST_DB_URL)
    get_settings.cache_clear()
    engine = create_async_engine(TEST_DB_URL, echo=False, pool_pre_ping=False)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as s:
        # **Vorher und nachher.** Nur vorher aufzuraeumen laesst die
        # Zeilen des letzten Tests stehen, und der naechste Nachbar, der
        # ueber die **ganze** Tabelle rechnet, wird davon rot — hier war
        # es ``test_dashboard_aggregates`` mit einem Mittelwert ueber
        # alle Messwerte (Paragraph 5.39).
        await _raeume_auf(s)
        yield factory
        await _raeume_auf(s)
    await engine.dispose()
    get_settings.cache_clear()


async def _raeume_auf(s: AsyncSession) -> None:
    await purge_test_data_by_prefix(s, PREFIX, dev_eui_pattern=DEV_EUI_PATTERN)
    await s.execute(
        text("DELETE FROM business_audit WHERE action IN ('ENGINE_STILLE', 'ENGINE_STILLE_ENDE')")
    )
    await s.commit()


@pytest.fixture
def briefe(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Mitschreiber statt Versand. Die Texte haben eigene Tests."""
    betreffe: list[str] = []

    def _send(*, recipient: str | None, subject: str, body: str) -> MailResult:
        betreffe.append(subject)
        return MailResult(sent=True, reason=None, detail="test")

    monkeypatch.setattr(waechter_tasks.mailer, "send_mail", _send)
    return betreffe


@pytest.fixture
def bremse_offen(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    """Die Bremse laesst durch — und zaehlt, wie oft sie gefragt wurde.

    Gefragt wird mit der Sperrzeit aus den Settings; der Zaehler belegt,
    dass der Task sie ueberhaupt konsultiert. Ein Task, der die Bremse
    nicht fragt, waere mit einem Doppelgaenger, der immer ``True`` sagt,
    nicht von einem gebremsten zu unterscheiden.
    """
    fragen: list[int] = []

    def _should(kind: str, subject: str, *, ttl_s: int) -> bool:
        fragen.append(ttl_s)
        return True

    monkeypatch.setattr(waechter_tasks.alert_throttle, "should_send", _should)
    return fragen


@pytest.fixture
def bremse_zu(monkeypatch: pytest.MonkeyPatch) -> None:
    def _should(kind: str, subject: str, *, ttl_s: int) -> bool:
        return False

    monkeypatch.setattr(waechter_tasks.alert_throttle, "should_send", _should)


async def _setze_adresse(maker: Any, adresse: str | None) -> None:
    async with maker() as s:
        gc = await s.get(GlobalConfig, 1)
        if gc is None:
            gc = GlobalConfig(id=1, timezone="Europe/Vienna")
            s.add(gc)
            await s.flush()
        gc.alert_email = adresse
        await s.commit()


async def _aktionen(maker: Any) -> list[str]:
    async with maker() as s:
        rows = (
            await s.execute(
                text(
                    "SELECT action FROM business_audit WHERE action IN "
                    "('ENGINE_STILLE', 'ENGINE_STILLE_ENDE') ORDER BY ts, id"
                )
            )
        ).all()
    return [r[0] for r in rows]


async def _stiller_fall(maker: Any) -> int:
    """Ein Geraet, das seit 20 Stunden neben seinem Soll steht."""
    jetzt = datetime.now(tz=UTC)
    async with maker() as s:
        return await _zimmer(
            s,
            nummer="104",
            geraet_soll=Decimal("24.0"),
            engine_soll=19,
            letzter_befehl_vor=timedelta(hours=20),
            jetzt=jetzt,
        )


async def _geheilter_fall(maker: Any) -> int:
    """Dasselbe Geraet, aber auf dem Soll — und gerade eben gesendet."""
    jetzt = datetime.now(tz=UTC)
    async with maker() as s:
        return await _zimmer(
            s,
            nummer="104",
            geraet_soll=Decimal("19.0"),
            engine_soll=19,
            letzter_befehl_vor=timedelta(minutes=2),
            jetzt=jetzt,
        )


# ---------------------------------------------------------------------------
# Alarm, Zeile, Mail
# ---------------------------------------------------------------------------


@pytestmark_db
@pytest.mark.asyncio
async def test_der_alarm_schreibt_eine_zeile_und_schickt_eine_mail(
    maker: Any, briefe: list[str], bremse_offen: list[int]
) -> None:
    await _setze_adresse(maker, ADRESSE)
    await _stiller_fall(maker)

    ergebnis = await waechter_tasks._run()

    assert ergebnis["hausweiter_alarm"] is True
    assert ergebnis["abweichend"] == 1
    assert ergebnis["gemeldet"] is True
    assert await _aktionen(maker) == [waechter_tasks.AUDIT_ENGINE_STILLE]
    assert len(briefe) == 1
    assert "Engine" in briefe[0]
    # Die Sperrzeit kommt aus den Settings, nicht aus dem Task.
    assert bremse_offen == [get_settings().engine_waechter_mail_sperre_stunden * 3600]


@pytestmark_db
@pytest.mark.asyncio
async def test_der_zweite_lauf_schreibt_keine_zweite_zeile(
    maker: Any, briefe: list[str], bremse_offen: list[int]
) -> None:
    """Eine Episode, eine Zeile. Sonst waeren es sechs je Stunde."""
    await _setze_adresse(maker, ADRESSE)
    await _stiller_fall(maker)

    await waechter_tasks._run()
    await waechter_tasks._run()

    assert await _aktionen(maker) == [waechter_tasks.AUDIT_ENGINE_STILLE]


@pytestmark_db
@pytest.mark.asyncio
async def test_die_bremse_haelt_die_mail_aber_nicht_die_zeile(
    maker: Any, briefe: list[str], bremse_zu: None
) -> None:
    """Die Spur entsteht auch dann, wenn der Weckruf unterbleibt.

    Das ist die Trennung, die der Modulkopf nennt: das Audit ist die
    Spur, die Mail ist der Weckruf. Wer sie zusammenlegt, hat bei
    gebremster Mail keinen Nachweis, dass der Melder gelaufen ist.
    """
    await _setze_adresse(maker, ADRESSE)
    await _stiller_fall(maker)

    ergebnis = await waechter_tasks._run()

    assert ergebnis["hausweiter_alarm"] is True
    assert ergebnis["gemeldet"] is False
    assert await _aktionen(maker) == [waechter_tasks.AUDIT_ENGINE_STILLE]
    assert briefe == []


@pytestmark_db
@pytest.mark.asyncio
async def test_ohne_adresse_bleibt_die_zeile_trotzdem(
    maker: Any, briefe: list[str], bremse_offen: list[int]
) -> None:
    """Keine Alarmadresse ist kein Grund, den Befund zu verschweigen."""
    await _setze_adresse(maker, None)
    await _stiller_fall(maker)

    ergebnis = await waechter_tasks._run()

    assert ergebnis["hausweiter_alarm"] is True
    assert ergebnis["gemeldet"] is False
    assert await _aktionen(maker) == [waechter_tasks.AUDIT_ENGINE_STILLE]
    assert briefe == []
    # Und die Bremse wird gar nicht erst gefragt — ohne Empfaenger gibt
    # es nichts zu bremsen, und ein verbrauchter Bremszaehler haette die
    # erste echte Mail nach dem Eintragen der Adresse geschluckt.
    assert bremse_offen == []


# ---------------------------------------------------------------------------
# Entwarnung
# ---------------------------------------------------------------------------


@pytestmark_db
@pytest.mark.asyncio
async def test_die_entwarnung_kommt_und_zwar_einmal(
    maker: Any, briefe: list[str], bremse_offen: list[int]
) -> None:
    await _setze_adresse(maker, ADRESSE)
    dev_id = await _stiller_fall(maker)
    await waechter_tasks._run()
    assert await _aktionen(maker) == [waechter_tasks.AUDIT_ENGINE_STILLE]

    # Der Fix wirkt: dasselbe Geraet steht auf seinem Soll, Befehl vor
    # zwei Minuten. Aufbauen heisst hier neu aufbauen — die Zeitachse
    # haengt an Messwert und Befehl, nicht an einem Schalter.
    async with maker() as s:
        await purge_test_data_by_prefix(s, PREFIX, dev_eui_pattern=DEV_EUI_PATTERN)
        await s.commit()
    assert dev_id  # der alte Stand ist weg, die Kennung war nur fuer die Spur
    await _geheilter_fall(maker)

    ergebnis = await waechter_tasks._run()
    assert ergebnis["hausweiter_alarm"] is False
    assert ergebnis["entwarnt"] is True
    assert await _aktionen(maker) == [
        waechter_tasks.AUDIT_ENGINE_STILLE,
        waechter_tasks.AUDIT_ENGINE_STILLE_ENDE,
    ]
    assert len(briefe) == 2

    # Dritter Lauf, weiter in Ordnung: keine weitere Entwarnung.
    await waechter_tasks._run()
    assert await _aktionen(maker) == [
        waechter_tasks.AUDIT_ENGINE_STILLE,
        waechter_tasks.AUDIT_ENGINE_STILLE_ENDE,
    ]
    assert len(briefe) == 2


@pytestmark_db
@pytest.mark.asyncio
async def test_ohne_vorangegangenen_alarm_gibt_es_keine_entwarnung(
    maker: Any, briefe: list[str], bremse_offen: list[int]
) -> None:
    """Der Normalfall ist still.

    Ohne diese Zusicherung wuerde der Task bei jedem Lauf eine
    Entwarnung schreiben, solange alles in Ordnung ist — sechs Zeilen je
    Stunde, und die echte Entwarnung ginge darin unter.
    """
    await _setze_adresse(maker, ADRESSE)
    await _geheilter_fall(maker)

    ergebnis = await waechter_tasks._run()

    assert ergebnis["hausweiter_alarm"] is False
    assert ergebnis["entwarnt"] is False
    assert await _aktionen(maker) == []
    assert briefe == []


# ---------------------------------------------------------------------------
# Mutationsprobe auf die Frist
# ---------------------------------------------------------------------------


@pytestmark_db
@pytest.mark.asyncio
async def test_eine_stunde_stille_ist_noch_kein_alarm(
    maker: Any, briefe: list[str], bremse_offen: list[int], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Die Mutationsprobe zur Frist: dieselbe Lage, nur juenger.

    Setzt die hausweite Frist auf zwoelf Stunden, waehrend die Stille
    zwanzig Minuten alt ist. Ohne diese Probe waere nicht gezeigt, dass
    die Frist ueberhaupt etwas entscheidet — ein Melder, der immer
    meldet, ist kein Melder (Paragraph 5.79).
    """
    monkeypatch.setenv("ENGINE_WAECHTER_HAUSWEIT_MIN", "720")
    get_settings.cache_clear()
    monkeypatch.setenv("DATABASE_URL", TEST_DB_URL or "")
    await _setze_adresse(maker, ADRESSE)

    jetzt = datetime.now(tz=UTC)
    async with maker() as s:
        await _zimmer(
            s,
            nummer="104",
            geraet_soll=Decimal("24.0"),
            engine_soll=19,
            letzter_befehl_vor=timedelta(minutes=20),
            jetzt=jetzt,
        )

    ergebnis = await waechter_tasks._run()

    assert ergebnis["abweichend"] == 1, "die Abweichung selbst muss gesehen werden"
    assert ergebnis["hausweiter_alarm"] is False
    assert await _aktionen(maker) == []
    assert briefe == []


def test_der_celery_name_steht_fest() -> None:
    """Der Beat-Eintrag nennt diesen Namen — eine Umbenennung faellt hier auf.

    Braucht keine Datenbank: geprueft ist die Verdrahtung zwischen
    ``celery_app.beat_schedule`` und dem Task, und die ist Text. Ohne
    diese Zusicherung wuerde eine Umbenennung still dazu fuehren, dass
    der Taktgeber einen Namen ruft, den niemand annimmt.
    """
    from heizung.celery_app import app as celery_app

    assert waechter_tasks.pruefe_engine_stille.name == "heizung.pruefe_engine_stille"
    eintrag = celery_app.conf.beat_schedule["engine-stille-waechter-every-10min"]
    assert eintrag["task"] == "heizung.pruefe_engine_stille"

"""Celery-Application fuer die Regel-Engine.

Sprint 9.1 (2026-05-03):
Setup ohne tasks. Die Engine-Tasks (evaluate_room, evaluate_due_rooms)
werden in spaeteren Sub-Sprints in ``heizung.tasks.engine_tasks``
implementiert. Hier nur der App-Singleton + Konfiguration.

Worker-Aufruf (Container-Service ``celery_worker``):
    celery -A heizung.celery_app worker --concurrency=2 --loglevel=info -Q heizung_default

Beat-Scheduler (kommt in Sprint 9.7 als eigener Container):
    celery -A heizung.celery_app beat --loglevel=info

Test-Hinweis:
    Mit ``app.conf.task_always_eager = True`` laufen Tasks synchron
    im aufrufenden Thread — keine Worker-Container fuer Pytest noetig.
"""

from __future__ import annotations

import asyncio
import logging

from celery import Celery
from celery.schedules import crontab
from celery.signals import worker_process_init

from heizung.config import get_settings

logger = logging.getLogger(__name__)

_settings = get_settings()

# Celery-App-Singleton. ``include`` zeigt auf alle Module, in denen
# ``@app.task``-Dekoratoren leben — bisher nur engine_tasks (Stub).
app: Celery = Celery(
    "heizung",
    broker=_settings.redis_url,
    backend=_settings.redis_url,
    include=[
        "heizung.tasks.engine_tasks",
        "heizung.tasks.health_tasks",
        "heizung.tasks.override_cleanup_tasks",
        "heizung.tasks.occupancy_import_tasks",
        "heizung.tasks.occupancy_status_tasks",
        "heizung.tasks.pin_reminder_tasks",
        "heizung.tasks.relay_tasks",
        "heizung.tasks.funk_tasks",
        "heizung.tasks.platten_tasks",
        "heizung.tasks.gehaeuse_tasks",
        "heizung.tasks.schutz_tasks",
        "heizung.tasks.wetter_tasks",
        "heizung.tasks.auffaelligkeiten_tasks",
        "heizung.tasks.waechter_tasks",
    ],
)

app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    # task_acks_late=True: Worker confirmt erst NACH Task-Run, damit
    # crashed Worker den Job nochmal bekommen. Wichtig fuer Engine —
    # eine Engine-Eval ist idempotent (Audit-Log gibt 1 Row, nicht doppelt).
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    # Concurrency=2 wie im Brief vereinbart (CPX22-RAM-konservativ).
    worker_concurrency=2,
    task_default_queue="heizung_default",
    # Sprint 9.10 T3.5 / AE-40: Engine-Task-Lock ist im Task selbst
    # implementiert (services.engine_lock, Redis-SETNX, TTL 30 s) — siehe
    # tasks.engine_tasks.evaluate_room. Die Limits hier sind generelle
    # Tasks-Watchdogs; der TTL des Lock muss >= task_time_limit sein, damit
    # ein gekillter Task seinen Lock nicht ueber das Limit hinaus haelt.
    task_soft_time_limit=20,
    task_time_limit=30,
    # Sprint 9.7: Beat-Schedule fuer autonome periodische Evaluation.
    # ``celery_beat``-Container ruft alle 60 s ``evaluate_due_rooms`` auf.
    beat_schedule={
        "evaluate-due-rooms-every-60s": {
            "task": "heizung.evaluate_due_rooms",
            "schedule": 60.0,
            "options": {"queue": "heizung_default"},
        },
        # Sprint 24b (Paket 3): der Relais-Orchestrator. Derselbe Takt wie
        # die Engine-Auswertung, und zwar aus einem Grund: er liest deren
        # Ergebnis (den HARD_CLAMP-Sollwert) und soll ihm nicht um
        # Minuten nachlaufen.
        #
        # 60 s ist NICHT die Zahl der Downlinks. Gesendet wird nur bei
        # einem Wechsel oder einer Wiederholung; die Mindestlauf- und
        # Mindestpausenzeit von je 10 min lassen hoechstens drei
        # Schaltzyklen je Stunde zu, also sechs Downlinks. Die Rechnung
        # zur Sendezeit steht im Modul-Docstring von
        # ``tasks/relay_tasks.py``.
        "steuere-relais-zonen-every-60s": {
            "task": "heizung.steuere_relais_zonen",
            "schedule": 60.0,
            "options": {"queue": "heizung_default"},
        },
        # Sprint 9.9 T7: Daily-Cleanup fuer abgelaufene Manual-Overrides.
        # 03:00 UTC = niedriger Traffic, vor erster Engine-Tick-Welle des Tages.
        "cleanup-expired-overrides-daily": {
            "task": "heizung.cleanup_expired_overrides",
            "schedule": crontab(hour=3, minute=0),
            "options": {"queue": "heizung_default"},
        },
        # Sprint 11 T5 (AE-53): Health-State-Compute alle 5 min.
        # Liest sensor_reading.MAX(time) pro Device + Redis-Implausible-
        # Counter, leitet device.health_state + heating_zone.health_state
        # ab. Returns silent_transitions-Liste (T6-Mail-Stub-Input).
        "compute-health-state-every-5min": {
            "task": "heizung.tasks.health_tasks.compute_health_state",
            "schedule": 300.0,
            "options": {"queue": "heizung_default"},
        },
        # Sprint 15e (AE-66): Belegungs-Import-Staleness-Watchdog.
        # Stuendlich zur Minute 20, NICHT einmal taeglich zu einem festen
        # UTC-Slot. Bis zum 26.09.2026 stand hier crontab(hour=8, minute=15)
        # mit dem Kommentar "08:15 UTC liegt ganzjaehrig NACH 09:00
        # Europe/Vienna" — und dem Zusatz, man muesse den Slot nachziehen,
        # wenn die Schwelle spaeter gestellt wird.
        #
        # Genau das ist die Kopplung, die man nicht haben will: die Schwelle
        # ist seit Migration 0022 in der Oberflaeche editierbar, der Beat-Slot
        # nicht. Wer sie auf 14:00 stellt, haette einen Waechter, der um
        # 10:15 Ortszeit prueft und nie etwas melden kann — lautlos.
        #
        # Stuendlich entkoppelt beides. Der Task no-opt vor der Schwelle, und
        # nach dem ersten STALE-Audit greift der Tages-Guard
        # (_stale_exists_for_list_date) — es gibt also hoechstens eine Mail
        # je Tag, egal wie oft geprueft wird. Preis: 24 statt 1 Lauf pro Tag,
        # jeder ein paar Queries.
        "occupancy-import-freshness-hourly": {
            "task": "heizung.check_occupancy_import_freshness",
            "schedule": crontab(minute=20),
            "options": {"queue": "heizung_default"},
        },
        # Sprint 15g (AE-68): Periodischer room.status-Sync. Trifft die
        # uhrzeitgenauen Check-in-14:00- / Check-out-11:00-Uebergaenge ohne
        # Import-Event (Zeiten stecken als UTC-Timestamp in check_in/
        # check_out, Import-Defaults via GlobalConfig). 60 s = Drift-Fenster
        # <= 60 s, fuer Check-in/out unkritisch (Vorheizen ueber Layer 2 vor
        # check_in). Eigener Task statt Engine-Tick-Anhang — Belegungs-
        # Domain bleibt aus der Engine.
        "sync-room-statuses-every-60s": {
            "task": "heizung.sync_room_statuses",
            "schedule": 60.0,
            "options": {"queue": "heizung_default"},
        },
        # Sprint 20g (H-6 T10): erinnert an einen gesetzten PIN_SHA — Mail
        # nach sieben Tagen, danach woechentlich. Stuendlich aus demselben
        # Grund wie der Import-Waechter darueber: ein fester Tages-Slot ist
        # ein Slot, der verpasst werden kann (§5.79). Die Mail bremst
        # ``alert_throttle``, der Takt hier ist nur die Gelegenheit.
        #
        # Versetzt zu :20, damit nicht beide Waechter dieselbe Minute
        # belegen — kein Lastproblem, nur lesbarere Logs.
        "pin-reminder-hourly": {
            "task": "heizung.check_pin_reminder",
            "schedule": crontab(minute=40),
            "options": {"queue": "heizung_default"},
        },
        # Sprint 25 T6: der Funk-Waechter. Stuendlich, weil er ueber zwei
        # Stunden mittelt — ein schnellerer Takt liest dieselbe Zahl oefter
        # und belastet nur die Bremse. Nichts an der Funkqualitaet bewegt
        # sich in Minuten: der Sprung vom 04.11.2026 war ein Stufenwechsel
        # innerhalb einer Stunde und danach 25 Stunden flach.
        #
        # Versetzt auf :50, damit die drei stuendlichen Waechter
        # (Import :20, Pin :40, Funk :50) nicht dieselbe Minute belegen —
        # kein Lastproblem, nur lesbarere Logs.
        "funk-waechter-hourly": {
            "task": "heizung.pruefe_funkqualitaet",
            "schedule": crontab(minute=50),
            "options": {"queue": "heizung_default"},
        },
        # S1 vom 10.12.2026: geht ueberhaupt ein Engine-Befehl hinaus?
        #
        # **Alle zehn Minuten, und das ist kein Kompromiss.** Die Fristen
        # sind zwei Stunden (hausweit) und sechs (je Geraet) — ein engerer
        # Takt findet nichts frueher. Weiter waere auch vertretbar, aber
        # bei einem Befund soll nicht noch eine Stunde verstreichen.
        #
        # Der Anlass: zwischen dem 28.11. und dem 10.12.2026 hat die
        # Engine hausweit keinen Sollwert gesendet, und **kein** Melder hat
        # angeschlagen. Alle vorhandenen pruefen Mechanik — Takt, Funk,
        # Offline-Alter —, und die war in Ordnung. Dieser hier prueft die
        # Wirkung (Paragraph 5.76).
        "engine-stille-waechter-every-10min": {
            "task": "heizung.pruefe_engine_stille",
            "schedule": 600.0,
            "options": {"queue": "heizung_default"},
        },
        # Sprint 25 T8: der Totalausfall-Alarm. Alle fuenf Minuten, und
        # anders als beim Waechter darueber ist der schnelle Takt hier der
        # Zweck: der Ausfall vom 07.11.2026 dauerte 31 Minuten und hat
        # keinen vorhandenen Melder erreicht. Die Health-Stufe silent
        # greift erst nach drei Stunden, und der Funk-Waechter urteilt bei
        # zu wenigen Daten "unbekannt" — genau das, was ein Totalausfall
        # erzeugt.
        #
        # Fuenf Minuten bei einer Schwelle von 15 heisst: die Mail kommt
        # spaetestens 20 Minuten nach der letzten Meldung.
        "totalausfall-every-5min": {
            "task": "heizung.pruefe_totalausfall",
            "schedule": 300.0,
            "options": {"queue": "heizung_default"},
        },
        # 13.11.2026: der Fuehler einer Relais-Zone schweigt.
        #
        # Derselbe Takt wie der Totalausfall, und derselbe Grund: bei
        # einer Schwelle von 30 Minuten kommt die Mail spaetestens 35
        # Minuten nach der letzten Meldung. Haeufiger waere sinnlos (die
        # Geraete melden im Zehn-Minuten-Takt), seltener wuerde den
        # Vorlauf verschenken, auf dem die ganze Meldung beruht.
        #
        # **Kein Versatz gegen den Totalausfall-Waechter**, und das ist
        # keine Nachlaessigkeit: ein Intervall-Zeitplan laeuft ab dem
        # Start von Beat, ein Versatz liesse sich nur mit einem
        # ``crontab``-Ausdruck erzwingen. Die beiden lesen dieselbe
        # Tabelle lesend und treten sich nicht auf die Fuesse; und dieser
        # Waechter prueft als erstes, ob ein Totalausfall laeuft, und
        # schweigt dann.
        "relais-zone-every-5min": {
            "task": "heizung.pruefe_relais_zone",
            "schedule": 300.0,
            "options": {"queue": "heizung_default"},
        },
        # 14.11.2026: der Platten-Waechter. Stuendlich, weil sich eine
        # Platte in Tagen fuellt und nicht in Minuten; die Messung ist ein
        # Syscall und kostet nichts, ein schnellerer Takt wuerde die Mail
        # nicht frueher schicken, sondern nur das Protokoll fuellen.
        #
        # Versetzt auf :10 — die anderen stuendlichen Waechter liegen auf
        # :20 (Import), :40 (Pin) und :50 (Funk). Kein Lastproblem, nur
        # lesbarere Logs.
        "platte-hourly": {
            "task": "heizung.pruefe_plattenplatz",
            "schedule": crontab(minute=10),
            "options": {"queue": "heizung_default"},
        },
        # 18.11.2026: die Gehaeusetemperatur der Relais. Zehn Minuten, weil
        # ein Relais in diesem Takt von selbst meldet
        # (``relay_meldeintervall_s``, gemessen 588-612 s) — zwischen zwei
        # Uplinks gibt es keinen neuen Wert, und das Urteil braucht drei
        # Meldungen (``gehaeuse_melder.MIN_MELDUNGEN``).
        #
        # **Aus der Einstellung gerechnet und nicht als 600 hingeschrieben**:
        # der Melder soll dem Meldetakt folgen, nicht der Uhr. Zieht jemand
        # das Intervall hoch, laeuft dieser Takt mit — eine zweite 600
        # daneben waere beim ersten Nachjustieren falsch (Paragraph 5.53).
        # Der Wert wird beim Start von ``celery_beat`` gelesen; eine
        # Aenderung wirkt also mit dem naechsten Neustart, wie bei jeder
        # anderen Einstellung aus der ``.env``.
        "gehaeusetemperatur-im-meldetakt": {
            "task": "heizung.pruefe_gehaeusetemperatur",
            "schedule": float(_settings.relay_meldeintervall_s),
            "options": {"queue": "heizung_default"},
        },
        # 21.11.2026: die Schutz-Sperren. Fuenf Minuten, und der Takt
        # haengt hier **nicht** am Meldeintervall: entscheidend ist nicht,
        # wie oft ein Wert kommt, sondern dass ein gesperrtes Relais
        # heisst, dass ein Bereich nicht mehr heizt. Das soll niemand erst
        # am naechsten Morgen erfahren.
        "schutzsperren-every-5min": {
            "task": "heizung.pruefe_schutzsperren",
            "schedule": 300.0,
            "options": {"queue": "heizung_default"},
        },
        # 05.12.2026: Wetter aufzeichnen (Spezifikation A).
        #
        # Zehn Minuten ist der Takt der TAWES-Stationen; schneller zu
        # fragen liefert dieselben Zeilen. Jeder Lauf holt die letzten
        # ``wetter_rueckblick_h`` Stunden erneut, damit eine Luecke von
        # selbst heilt — das ist die ganze Nachlade-Logik.
        #
        # Versetzt auf die Minuten 3, 13, 23, ...: die Station stellt
        # ihren Zehn-Minuten-Wert erst nach dem Intervall bereit, und die
        # stuendlichen Waechter liegen auf :10, :20, :40 und :50.
        "wetter-messwerte-10min": {
            "task": "heizung.hole_wetter_messwerte",
            "schedule": crontab(minute="3,13,23,33,43,53"),
            "options": {"queue": "heizung_default"},
        },
        # Alle drei Stunden, weil die GeoSphere alle drei Stunden einen
        # neuen Modellauf bereitstellt (gemessen: ``reference_time``
        # 00:00, 03:00, 06:00 ... UTC). Eine halbe Stunde nach dem Lauf,
        # damit er fertig ist.
        "wetter-prognose-3h": {
            "task": "heizung.hole_wetter_prognose",
            "schedule": crontab(minute=30, hour="*/3"),
            "options": {"queue": "heizung_default"},
        },
        # Die Auffaelligkeiten vorausrechnen (09.12.2026). Der Lauf
        # braucht gemessene 19,3 s; im Abruf lief er in den Abbruch des
        # Browsers nach 15 s. Begruendung der halben Stunde steht im
        # Modul-Docstring von ``tasks/auffaelligkeiten_tasks``.
        #
        # Auf :07 und :37 und nicht auf :00 und :30: dort liegen die
        # Engine-Auswertung, der Relais-Orchestrator und der
        # Belegungs-Import, und 19 Sekunden Datenbank neben einem
        # Downlink-Lauf sind eine Gleichzeitigkeit, die niemand braucht.
        "auffaelligkeiten-stand-30min": {
            "task": "heizung.rechne_auffaelligkeiten",
            "schedule": crontab(minute="7,37"),
            "options": {"queue": "heizung_default"},
        },
    },
)


@worker_process_init.connect
def _reset_engine_per_worker(**_: object) -> None:
    """Sprint 9.6b: jeder Forked-Worker-Prozess bekommt eine FRISCHE
    SQLAlchemy-Engine. Sonst teilen sich Worker-Forks den DB-Pool des
    Master-Process — Connections funktionieren im neuen Event-Loop nicht
    (``Future attached to a different loop``).

    Strategie: alten Engine im Pool dispose-en + neue Async-Engine + neue
    Session-Factory. Die ``heizung.db``-Modul-Variablen ``engine`` und
    ``SessionLocal`` werden ersetzt, damit alle Imports automatisch die
    neue Engine sehen.
    """
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    from heizung import db as db_module

    settings = get_settings()
    asyncio.run(db_module.engine.dispose())
    db_module.engine = create_async_engine(
        settings.database_url,
        echo=False,
        pool_pre_ping=False,
        pool_recycle=900,
    )
    db_module.SessionLocal = async_sessionmaker(db_module.engine, expire_on_commit=False)
    logger.info("celery worker: SQLAlchemy-Engine reset (forked process)")

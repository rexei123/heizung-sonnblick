"""Anwendungs-Settings.

Lädt Konfiguration aus Umgebungsvariablen bzw. ``.env``. Alle Felder sind
typisiert. Ein Startup-Validator verhindert, dass das System mit
Standard-Secrets in irgendeinem Modus laeuft (QA-Audit K-3).

Lokale Entwickler koennen die Validierung gezielt deaktivieren:
  ALLOW_DEFAULT_SECRETS=1 (nur fuer reine Dev-Maschine)
"""

import os
from datetime import date, time
from decimal import Decimal
from functools import lru_cache
from typing import Final, Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Default-Werte, die NIE in einem produktiven Setup landen duerfen.
# Bei Aenderung hier auch die .env.example aktualisieren.
_DEFAULT_SECRET_KEY: Final[str] = "change-me-in-production"

#: Abstand zwischen Mail-Schwelle und Entwarnung bei der
#: Gehaeusetemperatur, in Kelvin. Mit ``relay_gehaeusetemperatur_mail``
#: = 50 wird also unter **45** entwarnt.
#:
#: **Konstante und keine zweite Einstellung** (21.11.2026): die
#: Entwarnung ist kein eigener Betriebswert, sondern der Abstand, der ein
#: Pendeln um die Schwelle verhindert. Zieht jemand die Mail-Schwelle
#: hoch, wandert die Entwarnung mit — eine fest eingetragene 45 waere
#: beim ersten Nachjustieren falsch (Paragraph 5.53).
#:
#: **Sie steht hier und nicht im Melder**, obwohl sie dort benutzt wird:
#: der Startup-Validator unten braucht sie, und ``config`` darf den
#: Melder nicht importieren (er haengt an den Modellen, die an ``db``
#: haengen, das wieder an ``config`` — ein Ring).
GEHAEUSE_TOTBAND_K: Final[int] = 5

#: Wie viele Keepalive-Fenster lang ein Messwert noch brauchbar ist.
#: Zweieinhalb und nicht zwei: eine einzelne verlorene Meldung soll nichts
#: aendern, zwei verlorene in Folge schon.
#:
#: **Er gilt fuer zwei Meldungen, und das ist Absicht.** Beim **Fuehler**
#: der Zone sind das ``health_healthy_max_age_h`` mal 2,5 — mit der
#: Vorgabe 2 h also **fuenf Stunden**, ab denen der Istwert als veraltet
#: gilt und der Zweipunktregler einen Zwangs-AUS entscheidet. Beim
#: **Relais** selbst (``relay_meldeintervall_s``, Vorgabe 10 min) sind das
#: 25 min, ab denen der Waechter dem gemeldeten Schaltzustand nicht mehr
#: glaubt (14.11.2026). Zwei verschiedene Intervalle, dieselbe
#: Begruendung — und deshalb eine Zahl (Paragraph 5.53).
#:
#: **Am 28.11.2026 aus ``tasks/relay_tasks`` hierher gezogen.** Der Grund
#: ist der Validator zu ``relais_zone_stumm_min`` weiter unten: er muss
#: wissen, wann der Regler abschaltet, und ``config`` darf den Task nicht
#: importieren (er haengt an den Modellen, die an ``db`` haengen, das
#: wieder an ``config`` — derselbe Ring wie bei ``GEHAEUSE_TOTBAND_K``).
#: Die Alternative waere der Faktor an zwei Stellen gewesen, und die
#: zweite waere beim ersten Nachjustieren falsch. ``tasks/relay_tasks``
#: liest ihn seither von hier.
VERALTUNGS_FAKTOR: Final[Decimal] = Decimal("2.5")

#: Untergrenze fuer die Wartezeit einer Ausfall-Meldung, in Minuten.
#:
#: **Vorgabe des Betreibers vom 28.11.2026.** Keine der drei Grenzen darf
#: unter eine halbe Stunde: bei Zehn-Minuten-Takt sind 30 Minuten drei
#: verpasste Meldungen, darunter meldet ein **einzelner** verlorener
#: Uplink einen Ausfall. Die Grenze nach **oben** ist bei jeder der drei
#: Meldungen eine andere und steht bei ihr; nur der Boden ist gemeinsam.
AUSFALL_MELDUNG_MIN_MIN: Final[int] = 30


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- Laufzeit ---
    # ENVIRONMENT ist Pflichtfeld (QA-Audit H-5): kein Default, damit
    # Server- oder Container-Setups nie versehentlich als "development"
    # laufen, wenn die env-Var fehlt. Lokal in `.env` setzen, im Test-
    # Run via conftest-Fixture, im Container via env_file.
    environment: Literal["development", "test", "production"]
    log_level: str = "INFO"
    secret_key: str = Field(default=_DEFAULT_SECRET_KEY, min_length=16)

    # --- Auth (Sprint 9.17, AE-50) ---
    # Feature-Flag fuer kontrollierte Aktivierung. AE-6: Default false,
    # heizung-test wird mit false released, Strategie-Chat kippt nach
    # erfolgreichem Bootstrap-Admin-Login auf true.
    auth_enabled: bool = False
    # JWT signing. Bei None: Fallback auf ``secret_key`` (operativ
    # einfacher; bei separatem Geheimnis explizit setzen).
    jwt_secret_key: str | None = None
    jwt_algorithm: str = "HS256"
    access_token_expire_hours: int = 12
    auth_cookie_name: str = "heizung_session"
    # Cookie secure-Flag: in production HTTPS-only, lokal HTTP zulassen.
    auth_cookie_secure: bool = True
    # Rate-Limit auf /auth/login (slowapi). 5 Versuche pro Minute pro IP.
    auth_login_rate_limit: str = "5/minute"
    # Bootstrap-Admin via ENV (AE-5). Migration 0014 nutzt diese Werte
    # einmalig beim alembic upgrade, wenn user-Tabelle leer ist.
    initial_admin_email: str | None = None
    initial_admin_password_hash: str | None = None

    # --- Infrastruktur ---
    database_url: str = "postgresql+asyncpg://heizung:heizung_dev@localhost:5432/heizung"
    redis_url: str = "redis://localhost:6379/0"

    # --- Wetter (Hotel Sonnblick Kaprun) ---
    openmeteo_latitude: float = 47.272
    openmeteo_longitude: float = 12.753

    # --- LoRaWAN / MQTT (Sprint 5) ---
    mqtt_host: str = "mosquitto"
    mqtt_port: int = 1883
    mqtt_user: str | None = None
    mqtt_password: str | None = None
    mqtt_topic: str = "application/+/device/+/event/up"
    mqtt_client_id: str = "heizung-api-subscriber"
    mqtt_enabled: bool = True

    # --- ChirpStack (Sprint 9.2) ---
    # Application-ID aus dem Tenant „Hotel Sonnblick" / Application „Heizung".
    # Server-spezifisch in .env zu setzen. Default ist die Test-Server-ID.
    chirpstack_app_id: str = "b7d74615-aaaa-bbbb-cccc-000000000000"
    # Topic-Pattern fuer Downlinks an Devices via ChirpStack-Application-Server.
    # ChirpStack v4 erwartet: application/{ApplicationID}/device/{DevEUI}/command/down
    downlink_topic_template: str = "application/{app_id}/device/{dev_eui}/command/down"

    # --- Belegungs-Import-Webhook (Sprint 15e, AE-66) ---
    # Shared Secret fuer den mailparser->Casablanca-Webhook. Konstant-Zeit-
    # Vergleich gegen den Header ``X-Webhook-Token``. Leer = fail-closed
    # (Endpoint lehnt jede Anfrage mit 401 ab). Server-spezifisch in .env
    # setzen, NIE committen.
    occupancy_import_token: str = ""
    # Die Erwartungszeit der Belegungsliste stand hier bis zum 26.09.2026 als
    # OCCUPANCY_IMPORT_EXPECTED_BY_LOCAL="09:00". Sie ist nach
    # ``global_config.occupancy_import_expected_by_local`` umgezogen
    # (Migration 0022, Vorgabe 12:00 Ortszeit) und in der Oberflaeche
    # editierbar: der Wert haengt am Versandzeitpunkt in fremder Software und
    # muss ohne Deployment aenderbar sein. Zwei Quellen fuer denselben Wert
    # waeren ein Drift-Risiko (§5.53).

    # --- SMTP (Sprint 18) -------------------------------------------------
    # Zugangsdaten kommen ausschliesslich aus der Umgebung, nie aus der
    # Datenbank und nie aus einem Argument. Der EMPFAENGER dagegen steht in
    # ``global_config.alert_email`` — er ist eine Hotelier-Einstellung und
    # gehoert in die Oberflaeche, nicht in die .env.
    #
    # ``smtp_enabled=False`` ist die Vorgabe: ohne gesetzte Zugangsdaten
    # soll nichts versucht werden. Der Versand meldet dann "deaktiviert"
    # statt in einen Verbindungsfehler zu laufen.
    smtp_enabled: bool = False
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    # Absender. Leer -> ``smtp_user`` wird verwendet; viele Anbieter
    # verlangen ohnehin, dass Absender und angemeldetes Konto uebereinstimmen.
    smtp_from: str = ""
    # starttls: Klartext-Verbindung auf 587, danach Upgrade (Standard).
    # ssl:      implizites TLS ab dem ersten Byte, ueblich auf 465.
    # none:     ohne Verschluesselung — nur fuer einen lokalen Relay im
    #           selben Netz vertretbar, nie ueber das Internet.
    smtp_security: Literal["starttls", "ssl", "none"] = "starttls"
    # Zeitlimit je Verbindungsversuch. Der Alarm laeuft im Celery-Beat;
    # ein haengender SMTP-Server darf den Tick nicht blockieren.
    smtp_timeout_seconds: int = 20

    # --- Dead-Man-Checks (Sprint 18) --------------------------------------
    # Ping-URLs eines externen Monitors (healthchecks.io). Bleibt eine URL
    # leer, wird nicht gepingt — das Feature ist damit pro Umgebung
    # zuschaltbar, ohne Code-Aenderung.
    #
    # Ueberwacht wird die WIRKUNG, nicht die Mechanik (CLAUDE.md §5.76):
    # bleibt der Ping aus, schlaegt der Monitor Alarm, ganz gleich ob Beat,
    # Worker, Timer, Skript oder Netzwerk der Grund ist.
    #
    # Die Werte sind Geheimnisse im schwachen Sinn — wer die URL kennt, kann
    # den Monitor gruen halten und damit einen Ausfall verdecken. Sie
    # gehoeren deshalb in die .env, nicht ins Repo.
    healthcheck_engine_url: str = ""
    healthcheck_deploy_url: str = ""
    healthcheck_backup_url: str = ""

    # --- Batterie-Schwellen (Sprint 20b, AE-73) ---------------------------
    # Die zwei Grenzen der Batterie-Stufen, in Volt, auf dem 24-h-Median der
    # Geraete-Spannung. ``ok`` ab ``battery_ok_min_v``, ``kritisch`` bis
    # einschliesslich ``battery_critical_max_v``, dazwischen ``warn``.
    #
    # Warum sie hier stehen und nicht als Konstante im Code: die Werte sind
    # eine **Einschaetzung**, nicht eine Eigenschaft der Hardware. Wie weit
    # man eine Zelle ausnutzen will, haengt am Haus — Hotel Sonnblick ist
    # thermisch saniert, ein Ventil, das einen Tag nicht regelt, kostet dort
    # kaum Komfort. Nach der Montage wird nachjustiert, und das soll ohne
    # Code-Aenderung gehen (AE-73).
    #
    # Warum NICHT in ``global_config`` (also in die Oberflaeche): die Stufen
    # sind keine Hotelier-Einstellung wie die Alarm-Mail oder die
    # Offline-Minuten. Wer sie verschiebt, muss wissen, was der 0.1-V-Raster
    # des Codecs hergibt und wo die Spec-Untergrenze liegt — sonst entsteht
    # ein Feld, dessen Wirkung niemand vorhersagen kann. Umgekehrt zum
    # Belegungs-Zeitpunkt (AE-66), der aus genau dem Grund in die DB umgezogen
    # ist: der haengt an fremder Software und aendert sich ohne Vorwarnung.
    #
    # ``Decimal``, nicht ``float``: 2.9 und 2.6 haben in IEEE-754 keine exakte
    # Darstellung, und der Vergleich laeuft genau auf diesen Rasterpunkten.
    # Pydantic parst den env-String direkt nach ``Decimal`` — exakt, solange
    # der Wert als Dezimalzahl notiert ist.
    #
    # **Bewusst ohne Plausibilitaets-Grenze gegen den Spec-Betriebsbereich**
    # (2.7-3.6 VDC). Der Default 2.6 liegt selbst darunter: das ist die
    # Entscheidung von AE-73, die Zelle bis an den Ausfall auszunutzen. Eine
    # Schranke, die das verbietet, haette diesen Sprint blockiert.
    battery_ok_min_v: Decimal = Decimal("2.9")
    battery_critical_max_v: Decimal = Decimal("2.6")

    # --- Funk-Waechter (Sprint 25 T6) -------------------------------------
    # Der Waechter vergleicht den SNR-Mittelwert der letzten
    # ``funk_fenster_stunden`` mit dem Mittel der ``funk_grundlinie_tage``,
    # die **24 Stunden vor jetzt enden**. Faellt er um mehr als
    # ``funk_warn_delta_db``, geht eine Mail raus.
    #
    # Warum hier und nicht in ``global_config``: dieselbe Begruendung wie
    # bei den Batterie-Stufen. Wer diese Werte verschiebt, muss wissen, wie
    # viel dB Streuung ein Haus normal hat — sonst entsteht ein Feld,
    # dessen Wirkung niemand vorhersagen kann. Es ist keine
    # Hotelier-Einstellung wie die Alarm-Adresse.
    #
    # **Woher die 2,0 dB kommen, und was daran schwach ist.** Am 04.11.2026
    # lagen die Stundenwerte nach dem Gateway-Neustart bei −2,0 bis −2,4 dB
    # gegen den Vortag, die Tage davor schwankten um weniger als 0,5 dB.
    # 2,0 trennt diese beiden Zustaende. **Kalibriert ist das an genau einem
    # Ereignis**, nicht an einer Reihe — wer den Wert anwendet und etwas
    # anderes sieht, korrigiert ihn (§5.68: eine Zahl aus einem Fall ist ein
    # Anhalt, kein Gesetz).
    #
    # ``Decimal`` und nicht ``float``: der Vergleich laeuft genau auf der
    # Schwelle, und 2.0 hat in IEEE-754 keine exakte Darstellung.
    funk_warn_delta_db: Decimal = Decimal("2.0")
    funk_grundlinie_tage: int = 7
    funk_fenster_stunden: int = 2
    # Mindestmenge, unter der das Urteil ``unbekannt`` lautet und **nicht**
    # ``warnung``. Nach einem Gateway-Ausfall ist das Fenster duenn, und ein
    # Melder, der beim Ausfall des Messwegs Alarm schlaegt, meldet seinen
    # eigenen Ausfall (§5.79). 100 Meldungen von 40 Geraeten sind bei 107
    # Geraeten im 10-Minuten-Takt in zwei Stunden locker erreicht — im
    # Normalbetrieb sind es rund 1.200 von ueber 100.
    funk_min_meldungen: int = 100
    funk_min_geraete: int = 40
    # Sperrzeit zwischen zwei Funk-Mails. **24 Stunden heisst: einmal am
    # Tag, solange es anhaelt** — nicht genau einmal je Episode.
    #
    # Die Abweichung ist Absicht und sie ist der Vorsicht geschuldet: eine
    # strikte Einmal-Regel braucht einen gespeicherten Episodenzustand, und
    # faellt ein Lauf aus (Worker weg, Redis weg), bleibt der Zustand
    # stehen und die Meldung kommt **nie**. Eine Sperrzeit kann hoechstens
    # zu viel melden, und das ist die bessere Richtung. Vorbild
    # ``TTL_IMPORT_STALE_S``.
    #
    # Wer wirklich nur eine Meldung je Vorgang will, setzt den Wert hoch —
    # dann ist er faktisch einmalig, ohne einen Zustand einzufuehren, der
    # stumm haengen bleiben kann.
    funk_mail_sperre_stunden: int = 24

    # --- Funk-Empfang: Kachel und Totalausfall-Alarm (Sprint 25 T8) -------
    # Die Kachel „Funk-Empfang" im Dashboard und der Totalausfall-Alarm
    # lesen **dieselben** zwei Zahlen: wann kam die letzte Meldung, und wie
    # viele kamen in den letzten zehn Minuten.
    #
    # **Warum nicht der ChirpStack-Gateway-Status** (Vorgabe des Betreibers,
    # 07.11.2026): der prueft das Gateway, nicht die Kette. Am 07.11. war
    # das Gateway in Ordnung, Port 1883 gesperrt und die Zahl der Meldungen
    # **null** — ein Gateway-Status haette gruen gezeigt. Die Kachel liest
    # deshalb das Ende der Kette: ``sensor_reading``.
    #
    # Die Schwellen stehen hier und nicht in ``global_config``: wer sie
    # verschiebt, muss den Melde-Takt der Geraete kennen (10 Minuten je
    # Geraet, ueber 100 Geraete). Dieselbe Begruendung wie bei den
    # Batterie-Grenzen (AE-73).
    #
    # **Woher die Zahlen kommen.** Bei 10-Minuten-Takt und ueber hundert
    # Geraeten kommen normal rund 20 Meldungen in zwei Minuten. Fuenf
    # Minuten ohne jede Meldung sind damit bereits ungewoehnlich, 15 sind
    # ein Befund — die Luecke am 07.11. war **31 Minuten**.
    funkempfang_gruen_max_min: int = 5
    funkempfang_gelb_max_min: int = 15

    # --- Totalausfall-Alarm (Sprint 25 T8) -------------------------------
    # Ab wann eine Mail hinausgeht, und wie oft sie sich wiederholt.
    #
    # **Warum es diesen Alarm braucht, obwohl es zwei andere gibt.** Die
    # Health-Stufe ``silent`` greift erst nach ``health_degraded_max_age_h``
    # (Vorgabe **3 h**), und der Funk-Waechter (T6) urteilt bei zu wenigen
    # Daten ``unbekannt`` — genau das, was ein Totalausfall erzeugt. Der
    # Ausfall vom 07.11. dauerte **31 Minuten** und hat **keinen** der
    # beiden ausgeloest. Diese Luecke schliesst der Alarm hier.
    #
    # **180 statt 15 Minuten, Entscheidung des Betreibers vom
    # 28.11.2026.** Alle drei Ausfall-Meldungen warten seither gleich
    # lang — diese hier, die Zone (``relais_zone_stumm_min``) und das
    # einzelne Geraet (``health_degraded_max_age_h``, 3 h).
    #
    # **Was das kostet, offen gesagt:** der Ausfall vom 07.11. dauerte 31
    # Minuten und erzeugt mit dieser Vorgabe **keine** Mail mehr — genau
    # die Luecke, die dieser Alarm schliessen sollte. Der Alarm meldet
    # jetzt den langen Ausfall, nicht mehr den kurzen. Sichtbar bleibt
    # der kurze in der Kachel „Funk-Empfang": sie wird unveraendert nach
    # ``funkempfang_gelb_max_min`` (15 min) rot, weil sie nichts weckt
    # und nur gilt, solange jemand hinsieht.
    totalausfall_min: int = 180
    totalausfall_wiederholung_h: int = 2

    # --- Fuehler einer Relais-Zone schweigt (13.11.2026) ------------------
    # Ab wann gemeldet wird, dass eine Zone mit einem Relais **in
    # Betrieb** keinen aktuellen Fuehlerwert mehr hat, und wie oft sich
    # die Mail wiederholt.
    #
    # **Warum 180 Minuten** (Entscheidung des Betreibers vom
    # 28.11.2026). Alle drei Ausfall-Meldungen warten gleich lang. Bis
    # dahin standen hier 30 Minuten, also drei verpasste Meldungen bei
    # Zehn-Minuten-Takt. Der Anlass fuer den Melder ueberhaupt ist der
    # 12./13.11.: Fuehler 056 schwieg **vierzehn Stunden**, die Zone
    # Eingang wurde in dieser Zeit nicht geheizt, und kein vorhandener
    # Melder hat angeschlagen (die Health-Stufe ``silent`` verlangte
    # damals mehr als 24 h).
    #
    # **Der Vorlauf bleibt, er wird nur kuerzer.** Der Zwangs-AUS des
    # Zweipunktreglers greift nach ``health_healthy_max_age_h`` mal
    # ``VERALTUNGS_FAKTOR``, mit den Vorgaben nach **300 Minuten**. Die
    # Meldung kommt also 120 Minuten davor statt 270.
    #
    # Diese Grenze entscheidet **nichts** an der Steuerung. Sie
    # entscheidet, wann jemand hinsieht; siehe
    # ``services/relais_zone_melder`` fuer die Begruendung, warum es zwei
    # Grenzen sind und welche vor welcher liegen muss.
    #
    # **Sie faerbt zusaetzlich die Dashboard-Kachel** „Zonen ohne
    # Fuehlerwert" (``api/v1/dashboard``). Eine stumme Zone erscheint dort
    # seither erst nach drei Stunden. Zwei Grenzen fuer Kachel und Mail
    # waeren zwei Wahrheiten ueber dieselbe Frage (Paragraph 5.53) — wer
    # die Kachel frueher faerben will, braucht dafuer einen eigenen
    # Grund und eine eigene Zahl.
    relais_zone_stumm_min: int = 180
    relais_zone_wiederholung_h: int = 6

    # **Wie lange eine Rueckkehr halten muss, bevor die Entwarnung
    # hinausgeht** (27.11.2026).
    #
    # In der Nacht vom 26. auf den 27.11. kam fuer die Zone Barbereich um
    # 22:40 ein Alarm, um 23:00 eine Entwarnung und um 01:10 derselbe
    # Alarm wieder. Eine Entwarnung, die zwei Stunden spaeter widerrufen
    # wird, haette besser gewartet: wer sie liest, haelt den Vorgang fuer
    # abgeschlossen.
    #
    # **Vorgabe 30 Minuten**, also drei Meldungen im Zehn-Minuten-Takt —
    # dieselbe Begruendung wie bei ``relais_zone_stumm_min``, nur in der
    # Gegenrichtung. Verzoegert wird damit ausschliesslich die
    # **Entwarnung**; der Alarm geht unverzueglich, er ist die Nachricht,
    # auf die jemand handeln muss.
    #
    # Die Zustandsmaschine steht in ``services/zonen_episode``. Wer diesen
    # Wert erhoeht, fasst mehr Flackern zu einer Episode zusammen und
    # erfaehrt die Rueckkehr spaeter.
    relais_zone_rueckkehr_stabil_min: int = 30

    # --- Abstands-Waechter Belegungsliste (Sprint 23 T3) ------------------
    # Der heutige Waechter fragt "kam heute **eine** Liste?". Fallen die
    # Listen um 15:30 und 19:30 aus, bleibt die Ampel gruen (RUNBOOK 10ai) —
    # das Zwei-Stunden-Versprechen waere gebrochen, ohne dass es jemand
    # sieht. Dieser Waechter sieht auf den **Abstand** zur letzten
    # angewandten Liste.
    #
    # ``None`` schaltet ihn ganz aus. Warum in den Settings und nicht in
    # ``global_config``: dieselbe Abwaegung wie bei den Batterie-Schwellen
    # (AE-73) — ein Wert, der pro Haus verstellbar ist, aber in der
    # Oberflaeche niemandem hilft, solange ihn niemand sucht.
    #
    # **Die Vorgabe ist 8 und nicht 3, und das ist eine Abweichung vom
    # Sprint-Brief mit Messung dahinter.** Die Listen kommen um 08:30,
    # 15:30 und 19:30 (RUNBOOK 10ai). Die **regulaeren** Abstaende sind
    # damit 7 h (08:30 -> 15:30) und 4 h (15:30 -> 19:30). Eine Schwelle
    # von 3 h haette jeden Tag um 11:31 angeschlagen — und ein Melder, dem
    # niemand mehr glaubt, ueberwacht nichts (CLAUDE.md 5.79, 5.84).
    #
    # 8 h liegt eine Stunde ueber dem groessten regulaeren Abstand. Was das
    # faengt: eine ausgefallene 15:30-Liste, ab 16:31. Was es **nicht**
    # faengt: eine ausgefallene 19:30-Liste — dafuer ist der taegliche
    # Stale-Waechter am naechsten Morgen zustaendig. Die bessere Loesung
    # waere ein Soll-Zeitplan je Liste statt eines rollenden Abstands; das
    # ist mehr als dieser Task und steht im PR-Text.
    import_max_gap_hours: int | None = 8

    @field_validator("import_max_gap_hours", mode="before")
    @classmethod
    def _leer_ist_aus(cls, v: object) -> object:
        """``IMPORT_MAX_GAP_HOURS=`` (leer) heisst **aus**.

        Ohne diesen Umweg weist Pydantic den leeren String als ``int``
        ab, und der Dienst startet nicht. „Leer = aus" ist die Vorgabe des
        Sprint-Briefs; eine Einstellung, die man nur durch Loeschen der
        Zeile abschalten kann, ist keine.
        """
        if isinstance(v, str) and v.strip() == "":
            return None
        return v

    # Das Versandfenster, in Ortszeit. Der Abstand gilt **nur** darin.
    #
    # Zwischen 19:30 und 08:30 liegen 13 Stunden, und die sind normal: nachts
    # verschickt niemand eine Belegungsliste. Ohne diese Einschraenkung
    # schlaegt der Waechter jede Nacht an.
    #
    # Die Werte sind die Versandzeiten des Hauses und keine Eigenschaft der
    # Software — deshalb verstellbar und nicht als Konstante im Code.
    import_window_start_local: time = time(8, 30)
    import_window_end_local: time = time(19, 30)

    # --- Zweipunktregler fuer Relais-Zonen (Sprint 24, Paket D) -----------
    # EIN bei ``ist <= soll - relay_ein_delta_k``, AUS bei
    # ``ist >= soll + relay_aus_delta_k``. Dazwischen liegt das Totband,
    # und in ihm passiert nichts.
    #
    # **Warum die beiden Deltas verschieden sind.** Ein Infrarotpanel
    # heizt die Flaeche, nicht die Luft, und es hat keine Traegheit nach
    # dem Abschalten — anders als ein Heizkoerper, der weiter abgibt.
    # Nach oben braucht es deshalb weniger Abstand (0,3 K) als nach unten
    # (0,5 K). Ein symmetrisches Totband waere nach oben zu gross: die
    # Flaeche kuehlt sofort, die Zone ueberschwingt kaum.
    #
    # ``Decimal``, nicht ``float``: verglichen wird gegen ``Numeric(5,2)``
    # aus der Datenbank, und 0.3 hat in IEEE-754 keine exakte
    # Darstellung. Dieselbe Begruendung wie bei den Batterie-Grenzen.
    #
    # Nach dem Feldtest nachjustieren — dafuer stehen sie hier und nicht
    # als Konstante im Code (AE-73-Muster).
    relay_ein_delta_k: Decimal = Decimal("0.5")
    relay_aus_delta_k: Decimal = Decimal("0.3")

    # Mindestlaufzeit und Mindestpause in Minuten. Sie halten das Takten
    # klein; die Akzeptanzgrenze des Feldtests ist drei Zyklen je Stunde
    # je Geraet, und zehn Minuten je Richtung ergeben hoechstens drei.
    #
    # Sie schlagen die Schwellen — ausser bei einem Zwangs-AUS, wenn der
    # Istwert fehlt (S5). Ohne diese Ausnahme waere die Zusicherung
    # „Fuehler weg, Relais aus" bis zu zehn Minuten lang nicht wahr.
    relay_min_lauf_min: int = 10
    relay_min_pause_min: int = 10

    # Versatz zwischen dem Einschalten zweier Relais derselben Zone, in
    # Minuten. Zieht den Einschaltstrom mehrerer 1600-W-Panels
    # auseinander. Gilt **nur** beim Einschalten: ein gestaffeltes AUS
    # wuerde den Zwangs-AUS verzoegern.
    relay_einschalt_versatz_min: int = 2

    # Laufzeit des Relais-Timers in Sekunden, je Waechter-Strategie.
    # ``expire_and_resend`` ist die Vorgabe und nimmt 30 min:
    # das Relais faellt nach Ablauf von selbst ab, und erst der gemeldete
    # Wechsel loest ein neues Setzen aus. ``refresh`` nimmt 15 min und
    # frischt alle 5 min auf — kuerzere Abschaltzeit, aber abhaengig von
    # einer Doku-Luecke (AE-78 §4), deshalb nicht die Vorgabe.
    relay_timer_expire_s: int = 1800
    relay_timer_refresh_s: int = 900
    relay_refresh_intervall_s: int = 300

    # **Zwei Schwellen auf derselben Zahl, mit zwei verschiedenen
    # Aufgaben** (21.11.2026, Entscheidung des Betreibers).
    #
    # ``relay_gehaeusetemperatur_alarm`` (40) faerbt **nur** das
    # Kennzeichen auf der Relais-Karte (``api/v1/relays.py``). Es meldet
    # nichts, es zeigt — und darf deshalb frueh anschlagen.
    #
    # ``relay_gehaeusetemperatur_mail`` (50) loest die **Mail** aus
    # (``services/gehaeuse_melder``). Entwarnt wird unter
    # ``mail - GEHAEUSE_TOTBAND_K``, mit den Vorgaben also unter 45.
    #
    # **Warum nicht eine Zahl fuer beides.** Gemessen am 18.11.2026 am
    # laufenden Haus: Relais „109 Panel" (``device.id`` 110) steht bei
    # **44-45**, sobald es heizt, waehrend „108" bei gleicher Last 37
    # meldet — 7 K Unterschied, und die Ursache liegt in Einbaulage und
    # Klemme (der Hersteller verlangt senkrechten Einbau zur Kuehlung;
    # der Elektriker folgt). Eine Mail ab 40 waere damit **jeden Tag**
    # eine Mail, und ein Melder, der taeglich meldet, wird abgeschaltet
    # statt gelesen (Paragraph 5.79). Die Anzeige bei 40 bleibt richtig:
    # sie kostet einen Blick, keine Aufmerksamkeit.
    #
    # **Das ist beides nicht der Ueberhitzungsschutz des Geraets.**
    # Belegt, Abschnitt „Protections" der Hersteller-Doku
    # (``docs.mclimate.eu``, 16ASPM, abgerufen 18.11.2026): Vorgabe **ab
    # FW 1.4** ``0x55`` = 85 °C Ausloesung und ``0x46`` = 70 °C
    # Erholung, **bis FW 1.3** dagegen ``0x5F`` = **95** °C bei
    # derselben Erholung. Einstellbar 30…100 °C, Aufloesung 1 °C
    # (Befehl ``0x1E``). Das Geraet schaltet dort **selbst** ab, danach
    # sperrt die Steuerung. Beide Relais des Hauses laufen auf FW 1.5,
    # fuer sie gilt 85 — wer die Zahl bei einem aelteren Geraet
    # weiterverwendet, nennt die falsche. Die Mail-Schwelle liegt weit
    # darunter, weil sie **vor** dem Abschalten warnen soll.
    #
    # **Die Einheit** ist gestuetzt und nicht geraten: die Geraeteseite
    # fuehrt „Internal temperature sensor — Resolution: 1°C, Accuracy:
    # ±1°C", und alle Schutz-Temperaturen stehen ausdruecklich in Grad
    # Celsius. Nicht ausgesprochen ist die Einheit nur fuer dieses eine
    # Keepalive-Feld; gelesen wird sie als °C (AE-78, Pflicht-Pruefung am
    # Geraet).
    #
    # **Eine Obergrenze der Umgebungstemperatur nennt die Online-Doku
    # nirgends.** Die Anleitung nennt 0…40 °C Betriebstemperatur; die
    # 60 °C, die hier bis zum 18.11.2026 als zweites, widersprechendes
    # Datenblatt standen, sind in keiner Quelle wiederzufinden
    # (Paragraph 5.68).
    relay_gehaeusetemperatur_alarm: int = 40
    relay_gehaeusetemperatur_mail: int = 50

    # Wie oft ein Relais von selbst meldet, in Sekunden.
    #
    # **Gemessen, nicht aus dem Geraeteprofil.** In ChirpStack steht fuer
    # das Profil „Relais 16ASPM" ``uplink_interval = 3600``; das ist die
    # Erwartung des Netzservers fuer seine Offline-Erkennung und **keine**
    # Geraeteeinstellung. Gemessen an Relais 108 am 12./13.11.2026 ueber
    # 107 lueckenlose Meldungen: 588 bis 612 Sekunden, Mittel 600.
    #
    # Diese Zahl ist die Eingangsgroesse fuer **zwei** Fristen, und das
    # ist der Grund, warum sie eine eigene Einstellung ist und nicht
    # zweimal als Konstante dasteht (Paragraph 5.53): die
    # Bestaetigungsfrist des Waechters unten, und die Grenze, ab der ein
    # gemeldeter Schaltzustand als veraltet gilt.
    relay_meldeintervall_s: int = 600

    # Zuschlag auf das Meldeintervall fuer die Bestaetigungsfrist.
    #
    # Das Intervall schwankt um Sekunden (gemessen 588 bis 612). Eine
    # Frist von genau 600 s liefe deshalb bei etwa der Haelfte der
    # Vorgaenge wenige Sekunden zu frueh ab und erzeugte eine
    # Wiederholung, die nichts bewirkt. 120 s sind 20 Prozent und liegen
    # weit ausserhalb der gemessenen Streuung.
    relay_bestaetigungs_zuschlag_s: int = 120

    # Nach so vielen erfolglosen Versuchen kommt der Alarm und kein
    # weiterer Downlink. Dieselbe Begruendung wie beim Engine-Abgleich
    # (Sprint 20f T3): ein Geraet an der Funkgrenze wuerde sonst bei
    # jedem Tick angefunkt, und jeder Downlink ist Sendezeit (§0 S4).
    relay_max_versuche: int = 3

    # --- Abreise beendet die Uebersteuerung (09.12.2026) ------------------
    #
    # Die beiden Abreise-Haken am Belegungsabgleich greifen heute nur beim
    # Uebergang ``OCCUPIED -> VACANT``. Den gibt es nur, wenn fuer das
    # Zimmer **keine** weitere Buchung vorliegt; liegt eine vor, lautet der
    # abgeleitete Status ``RESERVED``, und eine Gast-Uebersteuerung
    # ueberlebt die Abreise bis zu 24 Stunden. Im belegten Haus ist das der
    # Normalfall -- die Anreise desselben Tages um 14:00 eingeschlossen.
    #
    # Steht dieser Schalter auf ``true``, greifen beide Haken auch bei
    # ``OCCUPIED -> RESERVED``. Die Frage selbst steht in
    # ``services/abreise.ist_abreise`` und nur dort.
    #
    # **Vorgabe seit dem 10.12.2026 ``true``.** Bis dahin stand hier
    # ``false``, mit der Begruendung, es sei eine Aenderung am Befehlspfad
    # in einem belegten Haus und werde erst nach einem Befund an echten
    # Daten eingeschaltet. Der Befund liegt vor, und er ist deutlicher als
    # erwartet:
    #
    # * Zimmer 310 — Gast dreht am 03.12. auf 25, Abreise am 04.12., der
    #   Widerruf greift ordentlich. Das **Geraet** steht bis zum 10.12. auf
    #   25,0, auch im freien Zimmer.
    # * Ventilstunden in freien Zimmern nach Abreise, sieben Tage:
    #   889 Stunden ohne Uebersteuerung gegen 52 mit einer. Die
    #   Uebersteuerung ist also nicht die Hauptursache — aber sie ist der
    #   Teil, der sich mit einem Schalter beheben laesst.
    #
    # **Gemeinsam mit dem S1-Fix und nicht davor.** Solange die Engine
    # keine Sollwerte sendet, aendert dieser Schalter nichts: er beendet
    # die Uebersteuerung, und danach muesste ein Befehl hinausgehen. Er
    # eingeschaltet und die Engine stumm waere eine Aenderung ohne Wirkung
    # — und bei der naechsten Durchsicht ein Schalter, von dem jemand
    # annimmt, er sei geprueft (Paragraph 5.77).
    #
    # Weg zum Pruefen und zurueck: RUNBOOK Paragraph 10bp.
    abreise_beendet_uebersteuerung: bool = True

    # --- Entprellen der Sollwert-Befehle (Sprint 25 T1, 27.11.2026) ---
    #
    # Je Geraet wird die erste Sollwert-Aenderung **gesammelt** statt
    # gesendet; erst der naechste Tick nach Ablauf dieses Fensters schickt
    # den dann gueltigen Wert. Aus „20, dann 25 in hundert Sekunden" wird
    # **ein** Publish mit 25 — und aus „20, 25, wieder 20" keiner.
    #
    # **60 und nicht 120**, obwohl der Brief die Spanne 60-120 s nennt:
    # die Engine laeuft im Minutentakt, das Fenster wird also ohnehin erst
    # beim naechsten Tick geprueft. Mit 60 liegt die tatsaechliche
    # Wartezeit zwischen 60 und 120 Sekunden; mit 120 waere sie 120 bis
    # 180, und eine Nachtabsenkung drei Minuten spaeter ist nichts, eine
    # Korrektur nach einer Drehrad-Verstellung schon.
    #
    # **0 schaltet es ab.** Dann wird wie vor dem 27.11.2026 sofort
    # gesendet, und es wird kein Zustand in Redis angelegt — ein
    # abgeschalteter Mechanismus soll keine Spur hinterlassen.
    #
    # Der Boost umgeht das Fenster unabhaengig von diesem Wert
    # (``services/entprellen``, Vorgabe des Betreibers vom 05.11.2026).
    sollwert_entprell_s: int = 60
    #
    # **Nachtrag 10.12.2026, und er ist der Grund fuer diesen Absatz.**
    # Zwischen dem 28.11. und dem 10.12.2026 hat dieses Fenster die Anlage
    # stillgelegt: der Merker in Redis wurde geschrieben und nie
    # wiedergefunden (``services/entprellen._lies``), es fing bei jedem
    # Tick von vorn an und lief nie ab. Hausweit kein Sollwert, zwoelf
    # Tage, von keinem Melder bemerkt.
    #
    # **Hier steht keine zweite Bremse dagegen**, und das war eine
    # Entscheidung gegen den ersten Entwurf. Der sah vor: liegt der letzte
    # erfolgreich gesendete Befehl laenger zurueck als eine Grenze, wird
    # nicht mehr gesammelt. Das klingt wie ein Gurt und ist keiner --
    # „lange kein Befehl" ist im gesunden Betrieb der **Normalfall**, denn
    # ein Geraet bekommt nur bei einer Aenderung einen. Die Grenze haette
    # also bei der ersten Aenderung nach jeder Ruhephase gegriffen, das
    # Sammeln uebergangen und aus „20, dann 25 in hundert Sekunden" wieder
    # zwei Downlinks gemacht -- genau den Schaden, gegen den dieses
    # Fenster gebaut wurde (Paragraph 0 S4). Verworfen nach Paragraph 0 S6:
    # wer einen Spezialpfad will, muss zeigen, dass die einfachere
    # Variante nicht reicht, und hier war der Spezialpfad schaedlich.
    #
    # Was stattdessen schuetzt, sind drei Dinge ohne Eingriff in den
    # Befehlspfad: der behobene Schluessel-Fehler, Test-Doppelgaenger, die
    # wie der echte Client in ``bytes`` antworten (``tests/
    # test_s1_entprellen_sperrt_dauerhaft.py``), und ein Waechter auf die
    # **Wirkung** statt auf die Mechanik (``services/engine_waechter``,
    # Paragraph 5.76). Der Waechter meldet; gehandelt wird von Hand.

    # --- Waechter: die Engine schweigt (S1, 10.12.2026) -------------------
    #
    # Der Vorfall, der diesen Waechter noetig gemacht hat, dauerte zwoelf
    # Tage und wurde nicht durch einen Melder gefunden, sondern weil der
    # Betreiber die Zimmertemperaturen nachgerechnet hat. Jeder vorhandene
    # Melder stand dabei auf gruen: der Takt lief, die Geraete funkten, die
    # Offline-Achse war ``healthy``. Keiner von ihnen fragte, ob **Befehle
    # hinausgehen** (``services/engine_waechter``, Paragraph 5.76).
    #
    # Ab welcher Abweichung das ein Befund ist. Ein Grad, weil die
    # Engine in ganzen Grad sendet und ein Vicki in halben meldet: unter
    # einem Grad ist der Unterschied Rundung, darueber ist er eine
    # Entscheidung, die nicht angekommen ist.
    engine_waechter_grenze_k: Decimal = Decimal("1.0")

    # Hausweit: so lange kein Engine-Befehl, obwohl mindestens ein Geraet
    # abweicht. Zwei Stunden, weil eine Nachtabsenkung oder ein Check-out
    # im Haus **spaetestens** stuendlich einen Wechsel erzeugt — zwei
    # Stunden Stille bei gleichzeitiger Abweichung ist kein ruhiger
    # Betrieb, sondern ein verstopfter Pfad.
    engine_waechter_hausweit_min: int = 120

    # Je Geraet: so lange ohne Befehl, dass es kein Sammeln mehr ist.
    # Sechs Stunden ist bewusst weiter als die hausweite Frist — ein
    # einzelnes Geraet kann legitim lange keinen Befehl brauchen, wenn sein
    # Soll sich nicht aendert. Weicht es dabei ab, ist die Frage nicht
    # „warum kein Befehl", sondern „warum nimmt es den letzten nicht an",
    # und auf die antwortet erst die Dauer.
    engine_waechter_geraet_min: int = 360

    # Sperre fuer die hausweite Mail. 6 Stunden: der Befund aendert sich
    # nicht von selbst, und er braucht einen Handgriff, nicht eine
    # Erinnerung je Takt. Die 180-Minuten-Regel der Ausfall-Mails
    # (``device_silent``) ist davon **unberuehrt** — eigener Marke, eigene
    # Sperre, eigene Frage.
    engine_waechter_mail_sperre_stunden: int = 6

    # --- Ab wann die Steuerung wirklich gesteuert hat ---------------------
    #
    # **Dieses Datum ist eine Aussage ueber die Datenqualitaet, nicht ueber
    # ein Programm.** Vom 28.11. bis zum 10.12.2026 hat die Engine hausweit
    # keinen Sollwert gesendet. Die Zimmer haben in dieser Zeit nach dem
    # Wert geheizt, der zuletzt im Geraet stand — nicht nach dem geplanten.
    #
    # Jede Auffaelligkeit, die ueber diesen Zeitraum rechnet, beschreibt
    # damit eine Anlage, die nicht gesteuert wurde. Die Befunde sind
    # **richtig gerechnet** und trotzdem irrefuehrend: „zu frueh
    # vorgeheizt" heisst dann nicht, dass die Vorheizzeit zu lang ist,
    # sondern dass das Zimmer nie abgekuehlt ist. Wer daraufhin die
    # Vorheizzeit kuerzt, stellt etwas nach, was nicht verstellt war.
    #
    # Die Oberflaeche nennt das Datum deshalb im Hinweis, und Regel 7
    # schweigt, bis das Fenster vollstaendig dahinter liegt.
    #
    # **Auf den Tag des Ausrollens stellen**, wenn der nicht der 10.12. ist
    # — es ist der Tag, an dem wieder gesendet wurde, nicht der Tag des
    # Commits.
    steuerung_aktiv_ab: date = date(2026, 12, 10)

    # Wie lange Regel 7 nach diesem Datum noch schweigt.
    #
    # **14 und nicht 7**, weil das Analysefenster selbst sieben Tage ist:
    # mit sieben waere der erste Befund nach dem Fix aus einem Fenster
    # gerechnet, das noch zur Haelfte in der stillen Zeit liegt. 14 Tage
    # heisst, dass das erste Urteil auf zwei vollstaendigen Fenstern
    # gesteuerter Anlage steht.
    #
    # 0 schaltet das Schweigen ab.
    regel7_stumm_tage: int = 14

    # Obergrenze der Verdopplung der Bestaetigungsfrist.
    #
    # **Befund des Betreibers, 01.11.2026, 11:22 bis 11:28 an Relais
    # 109:** jede Minute ein Downlink, sieben Stueck, jeder bei SF12 ueber
    # RX2 mit 1,32 s Sendezeit. Die feste Frist von 60 s lag genau auf dem
    # Tick-Intervall, und der Alarm loeschte den offenen Stand — die
    # Zaehlung begann danach von vorn, ``relay_max_versuche`` hat also
    # nichts begrenzt.
    #
    # 30 Minuten sind die Antwort auf die Frage, wie oft ein
    # unerreichbares Geraet noch angefunkt werden soll: oft genug, dass es
    # nach einer Funkstoerung von selbst zurueckkommt, selten genug, dass
    # die Sendezeit nicht ins Gewicht faellt (1,3 s je halbe Stunde).
    relay_backoff_max_s: int = 1800

    # Pause zwischen den vier Downlinks der Provisionierung.
    #
    # **Befund des Betreibers, 01.11.2026, an Relais 109.** Zwei
    # Lesebefehle fuenf Sekunden hintereinander (09:44:50 und 09:44:55)
    # ergaben **eine** Antwort. Nach der Provisionierung — vier Downlinks
    # ohne Pause — kam die Antwort auf ``0x5F``, die auf ``0x5A`` nicht.
    # Das Geraet scheint je Uplink nur eine Befehlsantwort anzuhaengen.
    #
    # 15 s ist aus den beobachteten Zeiten abgeleitet, nicht gemessen: die
    # Antworten kamen 8 s bzw. gut 70 s nach ihrem Befehl, das Geraet
    # antwortet also zuegig (Class C). Vier Downlinks mit drei Pausen
    # heissen **rund 45 Sekunden** Laufzeit fuer den Handgriff
    # „Provisionieren" — das steht so im Endpunkt und in RUNBOOK §10at.
    #
    # Verstellbar, weil die Zahl eine Annahme ueber fremde Hardware ist
    # und keine Eigenschaft unseres Systems. ``0`` schaltet die Pause ab
    # und stellt das Verhalten von vorher her.
    relay_provision_pause_s: int = 15

    # --- Ventil-Hinweise, Regel 3 und 3b (Sprint 20e, T7/T10) -------------
    # Zwei Hinweise aus demselben Fenster ueber ``sensor_reading``, beide
    # read-time abgeleitet (``services/valve_health.py``):
    #
    #   Regel 3   Sollwert >= Ist + VALVE_STUCK_DELTA_K und Ventil <=
    #             VALVE_STUCK_OPENNESS_MAX  ->  "Ventil klemmt zu"
    #   Regel 3b  Ist >= Sollwert + ROOM_TOO_WARM_DELTA_K  ->  "Zimmer zu warm"
    #
    # **Warum zwei verschiedene Deltas und nicht eines.** ``temperature`` ist
    # der interne Vicki-Sensor, der von der Heizkoerperwaerme mitgezogen wird
    # (§5.27). Fuer Regel 3 wirkt das harmlos — der Wert ist zu hoch, die
    # Bedingung trifft seltener zu. Fuer Regel 3b wirkt es in die
    # unangenehme Richtung, also braucht diese Richtung mehr Abstand. Ein
    # gemeinsames Delta waere entweder fuer 3 zu grob oder fuer 3b zu
    # empfindlich.
    #
    # ``Decimal``, nicht ``float``: verglichen wird gegen ``Numeric(5,2)``
    # aus der Datenbank, und 3.0 hat in IEEE-754 keine exakte Darstellung.
    # Dieselbe Begruendung wie bei den Batterie-Grenzen.
    #
    # Nach zwei Wochen Heizperiode nachjustieren — dafuer stehen sie hier
    # und nicht als Konstante im Code.
    valve_stuck_delta_k: Decimal = Decimal("3.0")
    valve_stuck_openness_max: int = 0
    room_too_warm_delta_k: Decimal = Decimal("5.0")
    # Fenster beider Regeln in Stunden. Gemeinsam, weil beide dieselben
    # Zeilen lesen — zwei Fenster waeren zwei Scans fuer eine Information.
    valve_window_h: int = 2
    # --- Regel 3b relativ (Sprint 20e-b, T3) -----------------------------
    #
    # Das absolute Kriterium allein kann Wetter nicht von einem klemmenden
    # Ventil unterscheiden. Befund vom 07.10.2026, 14:58, Kessel aus: leere
    # Zimmer standen bei 22-24 °C ueber einem Sollwert von 18 °C, also
    # ``>= Soll + 5 K`` — die Kachel meldete **14** Geraete, echt waren
    # zwei. Ein Melder, dem niemand mehr glaubt, ueberwacht nichts (§5.79).
    #
    # 3b verlangt deshalb seit 20e-b **zwei** Bedingungen (UND): ueber dem
    # Sollwert *und* ueber vergleichbaren Zimmern. Die zweite ist relativ
    # und geht mit der Jahreszeit mit.
    #
    # **Die Zahlen sind gemessen, nicht geschaetzt.** T0 am 08.10. 09:48:
    # Median der unbelegten Zimmer 21,7 °C, 44 unbelegte Zimmer, 15 absolut
    # gemeldete Geraete, mit dem relativen Kriterium bleibt **eines** uebrig
    # (102/406, ``ueber_median`` genau 3,0). Deshalb 3,5 und nicht 3,0: die
    # Vorgabe braucht Luft zum knappsten gemessenen Fall, sonst haengt sie
    # an einer Stelle, von der wir wissen, dass sie erreicht wird.
    #
    # Zweite Messung am 08.10. 15:20 (Nachmittag, der Zeitpunkt, an dem
    # Westzimmer auffallen): ebenfalls 0 uebrig. Damit ist die
    # Himmelsrichtung als eigene Gruppe vom Tisch (Variante A, AE-74).
    room_rel_delta_k: Decimal = Decimal("3.5")

    # --- Bad-Vorlage (18.10.2026) ---
    # Name des Raumtyps, der die Zonen mit ``kind=bathroom`` regelt. Der
    # Raumtyp existiert im Haus und traegt die Bad-Werte (belegt 22, frei 18,
    # nachts 22, Grenzen 18/25); ihm sind keine Zimmer zugeordnet.
    #
    # **Warum konfigurierbar und nicht als Konstante:** der Name ist eine
    # Betriebsentscheidung. Wer den Raumtyp umbenennt, soll den Baedern nicht
    # ihre Vorlage nehmen muessen, und die Tests brauchen einen eigenen Namen,
    # der nicht mit dem Bestand kollidiert. Leer heisst "keine Vorlage" — dann
    # folgen Baeder dem Zimmertyp wie vor dem 18.10.2026.
    bad_vorlage_room_type: str = "Bad"
    # Stufe 2 der Rueckfallkette, wenn zu wenige Zimmer unbelegt sind
    # (Hochsaison). Groesser, weil belegte Zimmer eine andere Population
    # sind: Gaeste stellen 22-24 °C ein, der Median liegt also hoeher und
    # 3b wuerde mit demselben Delta stumpf. Ein eigenes Delta ist hier
    # keine zusaetzliche Stellschraube, sondern die Anerkennung, dass die
    # Referenz eine andere ist.
    room_rel_delta_all_k: Decimal = Decimal("4.0")
    # Mindestzahl **Zimmer** in der Referenzmenge. Darunter gibt es kein
    # relatives Urteil und damit keinen 3b-Hinweis — die Bedingungen sind
    # mit UND verknuepft.
    #
    # Fuenf, weil ein Median ueber vier Werten von zwei Zimmern bestimmt
    # wird (dem Mittel der beiden mittleren) und ueber drei von einem
    # einzigen. Das ist kein Median, sondern ein Einzelwert mit
    # Zufallsanteil — dieselbe Ueberlegung wie bei ``VALVE_MIN_SAMPLES``.
    #
    # Heute nicht aktiv (44 unbelegte Zimmer am 08.10.), sondern fuer die
    # Hochsaison.
    ref_min_rooms: int = 5
    # --- Regel 3c "Ventil schliesst nicht" (Sprint 20e-c, T3) ------------
    #
    # Ein funktionierendes Vicki, dessen Zimmer ueber dem **eigenen**
    # Sollwert liegt, schliesst. Meldet es stattdessen ueber zwei Stunden
    # durchgehend ein weit offenes Ventil, arbeitet seine Regelung nicht.
    #
    # **Warum diese Regel absolut sein darf, obwohl §5.84 fuer 3b ein
    # relatives Kriterium verlangt:** 3c vergleicht das Geraet mit **sich
    # selbst** — seiner eigenen Zielvorgabe und seiner eigenen gemeldeten
    # Stellung. Wetter, Jahreszeit und Belegung fallen damit heraus. Es
    # steht nicht gegen die Umwelt, sondern gegen eine Zusicherung des
    # Geraets.
    #
    # **Gemessen am 10.10.2026** (festes Fenster 09:30-11:30 UTC, Kessel an):
    # 027 und 100 melden durchgehend **100 %** bei 7,2 bzw. 6,1 K ueber dem
    # Sollwert — sonst kein Geraet. Die Marken sitzen also nicht knapp, und
    # das ist der Unterschied zu ROOM_REL_DELTA_K, das auf einem gemessenen
    # Wert lag.
    # **VALVE_OPEN_MIN_PCT hat seit dem 15.12.2026 keinen Leser mehr.**
    # Sie gehoerte zu Regel 3c in ``valve_health``, und die ist nach
    # ``services/geraete_fehler.py`` gezogen -- dort entscheidet die
    # **Motorstellung** (0 = ganz offen) und nicht mehr eine
    # Ventiloeffnung in Prozent, die ohne gueltigen Bereich ohnehin keine
    # Bedeutung hat.
    #
    # Die Einstellung bleibt stehen, damit ein gesetztes
    # ``VALVE_OPEN_MIN_PCT`` auf dem Server den Start nicht bricht. Sie
    # ist **wirkungslos**, und dieser Vermerk ist der Punkt: ein Schalter,
    # der nichts tut und nicht sagt, dass er nichts tut, ist die Falle aus
    # Paragraph 5.77. Wer sie wieder verdrahtet, streicht diesen Absatz im
    # selben PR.
    valve_open_min_pct: int = 80
    # Gelesen von ``geraete_fehler.fehler_schwellen()`` (Regel "Ventil
    # schliesst nicht"), nicht mehr von ``valve_health``.
    valve_not_closing_delta_k: Decimal = Decimal("2.0")

    # --- Hardware-Fehler am Thermostat (15.12.2026) -----------------------
    #
    # Seit PR #469 regeln die Motoren wieder, und dabei loesen sich Vickis
    # von der Rueckplatte -- der Motor drueckt sie beim Schliessen ab. Der
    # Hauscheck vom 15.12.2026 zaehlt zehn betroffene Geraete, von denen
    # die Oberflaeche **eines** zeigte. Diese drei Werte sind die Grenzen
    # der Pruefungen in ``services/geraete_fehler.py``.
    #
    # **24 Stunden und nicht zwei** -- der Unterschied zu
    # ``valve_window_h`` ist Absicht und keine Unachtsamkeit: ein zu
    # warmes Zimmer soll nach zwei Stunden auffallen, eine abgefallene
    # Rueckplatte erst nach einem Tag. Eine Vicki kann waehrend einer
    # Montage, eines Batteriewechsels oder eines Reinigungsgangs
    # stundenlang ohne Rueckplatte melden, und ein roter Hinweis nach
    # zwei Stunden waere in diesen Faellen falsch.
    #
    # Ab wann ein Geraet als nicht montiert gilt: so lange ist die letzte
    # Meldung **mit** Rueckplatte dann her. Eine einzige Meldung mit
    # Rueckplatte beendet den Hinweis sofort -- wer aufsteckt, soll das
    # sehen und nicht 24 Stunden warten.
    montage_fehlt_h: int = 24

    # Das Fenster, ueber das Leerlauf, Einmessung und Motorstellung
    # beurteilt werden. Eigener Wert neben ``montage_fehlt_h``, obwohl
    # beide heute 24 sind: es sind zwei Aussagen, und wer die eine
    # nachjustiert, meint nicht zwangslaeufig die andere.
    motor_fenster_h: int = 24

    # Wie weit das Zimmer unter seinem Sollwert liegen muss, damit ein
    # stehender Motor auf dem Anschlag "ganz zu" als "Ventil oeffnet
    # nicht" gilt. Das Gegenstueck zu ``valve_not_closing_delta_k``, und
    # bewusst derselbe Betrag: die Lage ist symmetrisch, und zwei
    # verschiedene Zahlen fuer dieselbe Toleranz waeren eine Erklaerung
    # schuldig, die es nicht gibt.
    ventil_kalt_k: Decimal = Decimal("2.0")
    # --- Health-Altersschwellen (Sprint 20e, T6; Muster AE-73) ------------
    # Ab welchem Alter des juengsten Readings ein Geraet ``degraded`` und ab
    # wann ``silent`` ist (AE-53). In **Stunden**, weil das die Einheit ist,
    # in der darueber gesprochen wird; die ``timedelta``-Umrechnung passiert
    # einmal in ``health_tasks.health_schwellen()``.
    #
    # **Die Aenderung in 20e ist die zweite Zahl: 24 -> 3.** Der
    # Funkstille-Alarm haengt am Uebergang nach ``silent``
    # (``health_alerts.handle_silent_transitions``), er feuerte also erst
    # einen Tag nach dem letzten Lebenszeichen. Bei einem Keep-alive alle
    # zehn Minuten sind 24 h rund 144 verpasste Meldungen, bevor jemand
    # etwas erfaehrt — und in der Heizperiode ist ein Zimmer, dessen Vicki
    # seit dem Vormittag schweigt, ein Zimmer, das niemand regelt.
    #
    # Warum in den Settings und nicht als Konstante: dieselbe Begruendung
    # wie bei den Batterie-Grenzen. Die richtige Zahl haengt davon ab, wie
    # oft im Haus Funkloecher auftreten, und das weiss man erst nach ein
    # paar Wochen Betrieb. Nachjustieren soll ohne Code-Aenderung gehen.
    #
    # Warum NICHT in ``global_config`` (also in die Oberflaeche): wer sie
    # verschiebt, muss wissen, dass die Engine an drei Stellen auf
    # ``healthy`` filtert und dass die Dashboard-Kachel "online"
    # ``healthy`` **und** ``degraded`` zaehlt. Ein Feld, dessen Wirkung
    # zwei Bildschirme weiter auftaucht, gehoert nicht in die Oberflaeche.
    #
    # ``int``, nicht ``Decimal``: hier gibt es keine Rundungsfrage, und
    # halbe Stunden hat bisher niemand gebraucht. Waechst der Bedarf, wird
    # es ein eigener Minuten-Wert — nicht ein Float.
    health_healthy_max_age_h: int = 2
    health_degraded_max_age_h: int = 3

    # --- Platte laeuft voll (14.11.2026) ----------------------------------
    #
    # Am 13.11. war die Platte zu 94 % belegt, und aufgefallen ist es beim
    # Nachsehen nach etwas anderem. Bei 100 % nimmt Postgres keine
    # Schreibvorgaenge mehr an — keine Messwerte, keine Engine-Auswertung,
    # keine Relais-Bestaetigungen.
    #
    # **85 Prozent, und zwar in der Rechenart von ``df``.** Die
    # Begruendung fuer die Rechenart steht im Kopf von
    # ``services/plattenplatz``; sie ist kein Detail, sondern der
    # Unterschied zwischen einer Warnung bei 85 und einer bei 88 Prozent.
    #
    # Warum 85: bei 75 GB sind das rund 11 GB frei, also etwa zwei Monate
    # ``event_log``-Wachstum oder knapp dreissig Merges. Genug Vorlauf, um
    # das Aufraeumen zu einem Termin zu machen und nicht zu einem Notfall —
    # und hoch genug, dass die Warnung nicht zum Dauerzustand wird.
    platte_warn_prozent: int = 85
    #: Abstand zwischen zwei Mails derselben Episode.
    #:
    #: **Vierundzwanzig Stunden und nicht sechs** wie beim Zonen-Melder:
    #: eine volle Platte ist kein Vorgang, der sich von selbst erledigt,
    #: und niemand raeumt nachts um drei auf. Eine Mail am Tag haelt den
    #: Zustand wach, ohne den Posteingang zu fuellen.
    platte_wiederholung_h: int = 24

    # --- Wetter und Analyse (05.12.2026) ---------------------------------
    #
    # **Der Hotelstandort steht hier und nicht in ``global_config``.** Er
    # ist eine Eigenschaft des Hauses, kein Regel-Parameter: niemand
    # verstellt ihn im Betrieb, und ein Feld in der Oberflaeche, das
    # einmal im Leben einer Anlage gesetzt wird, ist eine Einladung zum
    # Vertippen. Dieselbe Abwaegung wie bei den Batterie-Grenzen
    # (AE-73): verstellbar ja, aber in den Settings.
    #
    # Kaprun, Salzburg. Der Wert speist **nur** den Prognosepunkt des
    # NWP-Modells (1-km-Raster); die Messwerte kommen von Stationen, die
    # ihre eigenen Koordinaten haben.
    hotel_lat: Decimal = Decimal("47.2700")
    hotel_lon: Decimal = Decimal("12.7570")

    #: Die TAWES-Station fuer Temperatur, Feuchte, Wind und Sonnenschein.
    #: ``11144`` ist Zell am See — rund 3 km vom Haus, und von den
    #: erreichbaren Stationen die naechste (Befund vom 05.12.2026,
    #: Statuseintrag). Als Zeichenkette, weil die API sie so fuehrt.
    wetter_station_id: str = "11144"

    #: Die Station fuer die **Globalstrahlung**, und sie ist eine andere.
    #: ``11144`` liefert dafuer ausschliesslich ``null`` (gemessen am
    #: 05.12.2026 ueber eine Stunde: sieben von sieben Werten leer);
    #: ``11073`` (Mittersill, rund 20 km) liefert Zahlen. Leer lassen
    #: schaltet die zweite Abfrage ab — dann bleibt die Strahlung leer,
    #: und die Oberflaeche sagt das.
    wetter_strahlung_station_id: str = "11073"

    #: Wie weit jeder Messwert-Lauf zurueckgreift. Sechs Stunden: der Lauf
    #: holt damit bei jedem Durchgang die Luecken der letzten sechs
    #: Stunden mit, ohne eine eigene Nachlade-Logik zu brauchen (``ON
    #: CONFLICT DO NOTHING`` macht den Lauf wiederholbar). Ein Ausfall
    #: der Quelle von bis zu sechs Stunden heilt damit von selbst.
    wetter_rueckblick_h: int = 6

    #: Wie viele **Tage** mit Messwerten vorliegen muessen, bevor die
    #: Regeln mit „braucht Wetter" (Nummer 6 und 20 der Spezifikation)
    #: ueberhaupt urteilen. Darunter zeigt die Oberflaeche „sammelt
    #: Daten" statt einer Zahl — eine Energiesignatur aus drei Tagen ist
    #: keine Signatur, sondern eine Linie durch drei Punkte.
    wetter_min_tage: int = 14

    #: Toleranz der Komfortquote in Kelvin: als „Soll gehalten" zaehlt
    #: eine Messung, deren Ist nicht mehr als dieser Wert **unter** dem
    #: Sollwert liegt. Vorgabe 0,5 — die Spezifikation vom 05.12.2026.
    #:
    #: Steht hier und **nicht** im continuous aggregate: eine Schwelle in
    #: einer materialisierten Sicht laesst sich nicht nachjustieren, ohne
    #: die Sicht neu zu bauen (Migration 0045, Docstring).
    komfort_toleranz_k: Decimal = Decimal("0.5")

    #: Heizgradtage nach oesterreichischer Definition, HGT 20/12: ein Tag
    #: zaehlt als Heiztag, wenn das **Tagesmittel** der Aussentemperatur
    #: unter der Heizgrenze liegt; sein Beitrag ist die Differenz zur
    #: Norm-Raumtemperatur. Quellen im RUNBOOK (Paragraph 10bo) —
    #: OENORM B 8135 und der Energiebericht der Stadt Wien.
    #:
    #: **Nicht 15 Grad.** Die deutsche VDI 2067 nimmt 15; wer die Zahl
    #: „korrigiert", rechnet eine andere Groesse aus und vergleicht sie
    #: dann mit oesterreichischen Reihen.
    heizgrenze_c: Decimal = Decimal("12.0")
    raumtemperatur_norm_c: Decimal = Decimal("20.0")

    #: Das Melde-Intervall der Thermostate in Minuten, als Dauer je
    #: Messung fuer den Heizbedarf-Index. Zehn Minuten ist der Takt der
    #: Vicki; der Index ist damit „Ventilprozent mal zehn Minuten",
    #: summiert. **Ein Vergleichswert, keine Energie** — die Einheit
    #: heisst „Ventilstunden-Prozent" und nie kWh.
    index_melde_intervall_min: int = 10

    #: Ab welcher Abweichung von der Energiesignatur ein Tag als
    #: **Ausreisser** gilt, in Prozent des erwarteten Werts. Vorgabe 20 —
    #: die Spezifikation vom 05.12.2026 (Regel 20: „Tageswert groesser
    #: Energiesignatur + 20 Prozent").
    #:
    #: Dieselbe Zahl beschriftet den Punkt im Diagramm (Unterreiter
    #: „Wetter und Energie") **und** entscheidet die Auffaelligkeit. Zwei
    #: Zahlen waeren ein Diagramm, in dem ein Punkt unauffaellig aussieht,
    #: obwohl die Liste ihn meldet (Paragraph 5.53).
    signatur_ausreisser_pct: Decimal = Decimal("20.0")

    # ---------------------------------------------------------------
    # Ventile (Spezifikation B4; dieselben Zahlen entscheiden spaeter
    # die Auffaelligkeiten 14 und 16)
    # ---------------------------------------------------------------

    #: Ab welcher Oeffnung ein Ventil als **am Limit** gilt, in Prozent.
    #: Vorgabe 90 — die Spezifikation vom 05.12.2026.
    ventil_limit_pct: int = 90

    #: Bis zu welcher Oeffnung ein Ventil als **zu** gilt, in Prozent.
    #: Vorgabe 5 und nicht 0: die Vicki meldet in Ruhe gelegentlich 1 bis
    #: 3 Prozent, und ein Grenzwert von 0 wuerde genau die Zimmer
    #: uebersehen, um die es geht.
    ventil_zu_pct: int = 5

    #: Wie weit **ueber** dem Soll ein Zimmer liegen muss, damit „zu warm
    #: ohne Heizen" zutrifft. Vorgabe 1,0 K.
    #:
    #: Nicht dieselbe Zahl wie ``komfort_toleranz_k``: die toleriert nach
    #: **unten** (Komfort), diese misst nach **oben** (Verschwendung).
    #: Eine gemeinsame Zahl waere bequem und wuerde beim ersten
    #: Nachjustieren die jeweils andere Aussage mitverschieben.
    zu_warm_delta_k: Decimal = Decimal("1.0")

    #: Welcher **Zeitanteil** die Bedingung erfuellen muss, damit ein
    #: Geraet in einer der zwei Listen steht, in Prozent. Vorgabe 50 —
    #: die Spezifikation (Regel 14 und 16).
    ventil_anteil_pct: int = 50

    #: Ab welchem Anteil der Messwerte **am Limit** das Soll als dort
    #: erreicht gilt, in Prozent. Vorgabe 50.
    #:
    #: **Eine eigene Zahl und nicht ``ventil_anteil_pct``**, obwohl beide
    #: bei 50 beginnen. Die eine entscheidet, ob ein Geraet in der Liste
    #: **steht**, die andere, wie es dort **beurteilt** wird. Ein Haus,
    #: das die Liste kuerzer haben will, dreht die erste hoch — und wuerde
    #: mit einer gemeinsamen Zahl stillschweigend auch das Urteil
    #: verschaerfen, ohne es zu merken (Paragraph 5.77: zwei Aussagen an
    #: einem Schalter).
    #:
    #: Die Spezifikation nennt diese Schwelle nicht; sie nennt nur „Soll
    #: erreicht ja/nein". Ein Anteil ist noetig, weil das Urteil ueber
    #: viele Messwerte entsteht und nicht ueber einen.
    ventil_soll_anteil_pct: int = 50

    # ---------------------------------------------------------------
    # Auffaelligkeiten (Spezifikation C, 05.12.2026)
    #
    # **Alle** Schwellen der zwanzig Regeln stehen hier und nicht in den
    # Regeldateien. Der Grund ist nicht Ordnungsliebe: eine Zahl in einer
    # Regel ist eine Aussage ueber dieses Haus, die niemand findet, wenn
    # sie nachzujustieren ist — und eine zweite Zahl dazu, die dasselbe
    # meinte, laeuft von der ersten weg (Paragraph 5.53).
    #
    # ``Decimal`` dort, wo die Zahl eine physikalische Groesse oder einen
    # Anteil an einer Messreihe beschreibt, ``int`` bei Stueckzahlen und
    # Ventilprozenten (die melden die Geraete ganzzahlig).
    # ---------------------------------------------------------------

    #: Das Beobachtungsfenster aller Regeln in Tagen. Vorgabe 7 — die
    #: Spezifikation. Kuerzer macht jede Regel vom Wochentag abhaengig
    #: (Anreise-Samstag), laenger mischt eine Aenderung mit ihrer Vorzeit.
    auffaellig_fenster_tage: int = 7

    #: Wie viele Zimmer betroffen sein muessen, damit eine Gruppen-Regel
    #: ueberhaupt meldet. Vorgabe 5.
    #:
    #: Die Groessen-Schranke ist **oder**-verknuepft mit
    #: ``auffaellig_min_anteil_pct``: fuenf Zimmer sind in einem Haus
    #: dieser Groesse ein Befund, und in einer kleinen Gruppe sind zwei
    #: von sechs Zimmern ebenfalls einer. Regeln ueber ein einzelnes
    #: Zimmer (4, 10, 11, 12, 13, 14, 17) nehmen sie nicht — sonst
    #: verschwindet der Einzelfall, um den es dort geht.
    auffaellig_min_zimmer: int = 5

    #: … oder dieser Anteil **einer Gruppe**, in Prozent. Vorgabe 20.
    auffaellig_min_anteil_pct: Decimal = Decimal("20")

    #: Wie deutlich eine Richtung ueberwiegen muss, damit aus der
    #: Auffaelligkeit ein **Vorschlag** wird, in Prozent. Vorgabe 70 — die
    #: Spezifikation.
    #:
    #: Darunter bleibt die Auffaelligkeit sichtbar, aber ohne Vorschlag:
    #: wenn die Haelfte hoch und die Haelfte runter dreht, ist der
    #: Sollwert nicht falsch, sondern die Gaeste sind verschieden. Eine
    #: Empfehlung waere dann eine Zahl, die aussieht wie ein Befund.
    auffaellig_richtung_dominanz_pct: Decimal = Decimal("70")

    #: In welchen Schritten ein vorgeschlagener Sollwert gerundet wird,
    #: in Kelvin. Vorgabe 0,5 — die Spezifikation („0,5-Grad-Schritte").
    #: Dasselbe Raster, das die Oberflaeche zum Einstellen anbietet; ein
    #: Vorschlag von 21,3 Grad waere nicht einstellbar.
    soll_schritt_k: Decimal = Decimal("0.5")

    #: Regeln 1 bis 3: ab welchem Anteil der **belegten** Zimmer einer
    #: Gruppe gedreht worden sein muss, in Prozent. Vorgabe 30.
    drehung_zimmer_anteil_pct: Decimal = Decimal("30")

    #: Regel 4: wie viele **verschiedene** Gaeste nacheinander ein Zimmer
    #: hochgedreht haben muessen. Vorgabe 3.
    #:
    #: Verschiedene Gaeste und nicht viele Drehungen: ein Gast, der
    #: zehnmal dreht, sagt etwas ueber diesen Gast. Drei nacheinander
    #: sagen etwas ueber das Zimmer.
    zimmer_gaeste_in_folge: int = 3

    #: Regel 5: um welchen **Faktor** Zimmer einer Himmelsrichtung
    #: oefter hochgedreht werden muessen als die der Gegenrichtung.
    #: Vorgabe 2,0 — die Spezifikation („>= 2x so oft").
    richtung_faktor: Decimal = Decimal("2.0")

    #: Regel 6: unterhalb dieser Aussentemperatur gilt ein Tag als
    #: **Frosttag**, in Grad Celsius. Vorgabe -5,0.
    frost_grenze_c: Decimal = Decimal("-5.0")

    #: Regel 6: oberhalb dieser Aussentemperatur gilt ein Tag als
    #: **mild**, in Grad Celsius. Vorgabe 0,0. Zwischen beiden Grenzen
    #: liegt bewusst ein Streifen, der zu keiner Seite zaehlt — ein
    #: einziger Schnitt wuerde zwei Gruppen erzeugen, die sich an der
    #: Grenze beruehren und dort beliebig kippen.
    mild_grenze_c: Decimal = Decimal("0.0")

    #: Regel 6: um welchen Faktor die Drehrate bei Frost ueber der bei
    #: Milde liegen muss. Vorgabe 2,0.
    kaelte_faktor: Decimal = Decimal("2.0")

    #: Regel 7: wie lange **vor** dem Check-in der Sollwert im Median
    #: erreicht sein darf, in Stunden. Vorgabe 2,0 — darueber gilt das
    #: Vorheizen als zu frueh.
    vorheiz_vorlauf_h: Decimal = Decimal("2.0")

    #: Regel 8: bei welchem Anteil der Anreisen der Sollwert zur
    #: Check-in-Zeit nicht erreicht sein darf, in Prozent. Vorgabe 30.
    anreise_kalt_anteil_pct: Decimal = Decimal("30")

    #: Regel 9: ab welcher Ventiloeffnung nach der Abreise noch geheizt
    #: wird, in Prozent. Vorgabe 20.
    nach_abreise_ventil_pct: int = 20

    #: Regel 9: wie lange nach der Check-out-Zeit, in Stunden. Vorgabe
    #: 2,0 — davor ist Nachlauf normal (das Zimmer wird gereinigt).
    nach_abreise_stunden: Decimal = Decimal("2.0")

    #: Regel 10: wie lange ein Zimmer frei sein muss, in Tagen.
    #: Vorgabe 2.
    frei_tage: int = 2

    #: Regel 10: wie weit **ueber** dem Frei-Sollwert des Raumtyps ein
    #: freies Zimmer im Mittel liegen darf, in Kelvin. Vorgabe 1,0.
    #:
    #: Als Abstand zum Raumtyp-Sollwert und **nicht** als feste 19 Grad:
    #: die Spezifikation schreibt „18 + 1", und die 18 ist
    #: ``room_type.default_t_vacant`` — pro Raumtyp verstellbar. Eine
    #: feste Zahl hier waere eine zweite Wahrheit darueber, wie warm ein
    #: freies Zimmer sein soll (Paragraph 5.77).
    frei_zu_warm_delta_k: Decimal = Decimal("1.0")

    #: Regel 11: ab welcher Ventiloeffnung ein freies Zimmer als
    #: „heizt" gilt, in Prozent. Vorgabe 30.
    frei_ventil_pct: int = 30

    #: Regel 11: wie lange, in Stunden. Vorgabe 4,0.
    frei_ventil_stunden: Decimal = Decimal("4.0")

    #: Regel 12: welcher Temperatursturz als Lueften gilt, in Kelvin.
    #: Vorgabe 1,5.
    lueften_sturz_k: Decimal = Decimal("1.5")

    #: Regel 12: das Zeitfenster der Reinigung, als Stunde der Ortszeit.
    #: Vorgabe 10 bis 13.
    lueften_von_uhr: int = 10
    lueften_bis_uhr: int = 13

    #: Regel 12: an wie vielen Tagen des Fensters. Vorgabe 4 von 7.
    lueften_min_tage: int = 4

    #: Regel 13: um welchen Faktor die Abkuehlrate eines Zimmers ueber
    #: dem Median vergleichbarer Zimmer liegen muss. Vorgabe 2,0.
    auskuehl_faktor: Decimal = Decimal("2.0")

    #: Regel 15: welcher Anteil der belegten Zimmer einer Etage den
    #: Sollwert morgens nicht erreichen muss, in Prozent. Vorgabe 50.
    etage_morgens_anteil_pct: Decimal = Decimal("50")

    #: Regel 15: bis zu welcher Stunde der Ortszeit. Vorgabe 8.
    etage_morgens_bis_uhr: int = 8

    #: Regel 15: an wie vielen Morgen des Fensters die Etage betroffen
    #: sein muss. Vorgabe 3 (von sieben).
    #:
    #: Bis zum 09.12.2026 genuegte **einer**. Gemeldet wurden damit zwei
    #: Etagen mit je einem kalten Morgen von acht — das ist ein kalter
    #: Morgen und keine Etage, die morgens kalt ist. Die Zahl ist eine
    #: Abwaegung und steht deshalb hier: hoeher heisst spaeter merken,
    #: niedriger heisst oefter umsonst nachsehen.
    etage_morgens_min_tage: int = 3

    #: Regel 16: welcher Anteil der belegten Zimmer betroffen sein muss,
    #: in Prozent. Vorgabe 40. Der Zeitanteil je Zimmer kommt aus
    #: ``ventil_anteil_pct``, die Ventilgrenze aus ``ventil_zu_pct``, der
    #: Abstand zum Soll aus ``zu_warm_delta_k`` — dieselben Zahlen wie im
    #: Unterreiter „Ventile", damit Liste und Auffaelligkeit nicht
    #: auseinanderlaufen.
    ventile_zu_zimmer_anteil_pct: Decimal = Decimal("40")

    #: Regel 17: ab welcher Oeffnung das eine Thermostat als **offen**
    #: gilt, in Prozent. Vorgabe 80.
    gegenlauf_offen_pct: int = 80

    #: Regel 17: bis zu welcher Oeffnung das andere als **zu** gilt, in
    #: Prozent. Vorgabe 10.
    gegenlauf_zu_pct: int = 10

    #: Regel 17: welcher Zeitanteil, in Prozent. Vorgabe 50.
    gegenlauf_anteil_pct: Decimal = Decimal("50")

    #: Regel 17: wie weit die Sollwerte zweier Thermostate einer Zone in
    #: derselben Stunde auseinanderliegen duerfen, damit die Stunde
    #: mitzaehlt, in Kelvin. Vorgabe 0,5.
    #:
    #: Verglichen werden **Stundenmittel** ueber die Meldungen der
    #: Geraete, und die melden nicht im Gleichschritt. Auf Gleichheit zu
    #: pruefen wuerde jede Stunde verwerfen, in der die Steuerung den
    #: Sollwert verstellt hat — also genau die interessanten. Grosser
    #: gewaehlt waere die Toleranz das Gegenteil ihrer Aufgabe: dann
    #: zaehlen Bad und Zimmer wieder gegeneinander.
    gegenlauf_soll_toleranz_k: Decimal = Decimal("0.5")

    #: Regel 18: wie viele Geraete gleichzeitig schwach sein muessen,
    #: damit ein **Sammeltausch** lohnt. Vorgabe 5. Die Spannungsgrenze
    #: ist ``battery_ok_min_v`` (2,9 V) — dieselbe Zahl, die das
    #: Batterie-Abzeichen beurteilt (Paragraph 5.73).
    batterie_sammeltausch_min: int = 5

    #: Regel 19: ab welchem Einschaltanteil ein Relais als **dauernd
    #: ein** gilt, in Prozent. Vorgabe 90.
    relais_dauer_anteil_pct: Decimal = Decimal("90")

    #: Regel 20: an wie vielen Tagen der Heizbedarf ueber der
    #: Energiesignatur liegen muss. Vorgabe 3. Die Abweichung selbst
    #: steht in ``signatur_ausreisser_pct``.
    signatur_ausreisser_tage: int = 3

    #: Ueber wie viele Tage die **Energiesignatur** gerechnet wird, gegen
    #: die Regel 20 den einzelnen Tag haelt. Vorgabe 90 — dieselbe Spanne,
    #: die das Tages-Aggregat vorhaelt (Migration 0045,
    #: ``start_offset``).
    #:
    #: **Deutlich laenger als das Beobachtungsfenster**, und das ist der
    #: Punkt: eine Gerade aus denselben sieben Tagen, gegen die diese
    #: sieben Tage geprueft werden, ist ein Vergleich mit sich selbst. Drei
    #: Ausreisser in einer Woche heben die Linie so weit, dass keiner mehr
    #: einer ist.
    signatur_fenster_tage: int = 90

    #: Wegklicken: um welchen Anteil die Zahl der betroffenen Zimmer
    #: wachsen muss, damit eine weggeklickte Auffaelligkeit **wieder**
    #: erscheint, in Prozent. Vorgabe 50.
    wieder_zimmer_plus_pct: Decimal = Decimal("50")

    #: … oder um wie viele **Prozentpunkte** der Anteil. Vorgabe 20.
    #:
    #: Prozentpunkte und nicht Prozent: von 20 auf 24 Prozent ist ein
    #: Fuenftel mehr, aber keine neue Lage. Von 20 auf 40 ist eine.
    wieder_anteil_plus_punkte: Decimal = Decimal("20")

    #: Wie lange der Unterreiter „Auffaelligkeiten" hoechstens auf seine
    #: Antwort wartet, in Sekunden. Vorgabe 12.
    #:
    #: **Ein Netz, keine Rechenzeit.** Gerechnet wird seit dem 09.12.2026
    #: im Hintergrund (``tasks.auffaelligkeiten_tasks``); der Endpunkt
    #: liest nur den Schnappschuss und braucht Millisekunden. Die Grenze
    #: fasst den Fall, in dem **dieses Lesen** haengt — eine gesperrte
    #: Tabelle, eine Verbindung, die nicht mehr antwortet.
    #:
    #: Zwoelf und nicht fuenfzehn: der Browser bricht nach 15 s von
    #: selbst ab (``frontend/src/lib/api/client.ts``), und ein Abbruch im
    #: Browser erzeugt keine Meldung, die jemand lesen kann — er erzeugt
    #: eine rote Zeile in der Entwicklerkonsole. Die Grenze muss also
    #: **vor** dem Browser greifen, damit der Betreiber „dauert zu lange"
    #: sieht und nicht ein leeres Feld.
    #:
    #: Genau das war der Befund vom 09.12.2026: die Berechnung lief 19,3 s,
    #: der Browser brach nach 15 s ab, und im Protokoll der Schnittstelle
    #: stand keine Zeile — uvicorn schreibt seine Zugriffszeile erst,
    #: wenn die Antwort rausgeht.
    auffaellig_antwort_grenze_s: int = 12

    #: Tipps-Kachel: wie viele Tipps hoechstens erscheinen. Vorgabe 3 —
    #: die Spezifikation. Mehr waere eine Liste, und eine Liste liest
    #: niemand neben dem Tagesgeschaeft.
    tipps_max: int = 3

    #: Tipps-Kachel: an wie vielen Tagen **in Folge** eine
    #: Auffaelligkeit bestehen muss, bevor sie als Tipp erscheint.
    #: Vorgabe 3 — die Spezifikation.
    tipps_min_tage_folge: int = 3

    @field_validator("platte_warn_prozent", mode="after")
    @classmethod
    def _platte_grenze_ist_ein_prozentsatz(cls, wert: int) -> int:
        """Zwischen 1 und 99.

        ``0`` waere eine Warnung, die immer steht, ``100`` eine, die nie
        kommt — und beide sind schlechter als keine, weil sie aussehen wie
        ein Melder (Paragraph 5.79).
        """
        if not 1 <= wert <= 99:
            raise ValueError(
                f"PLATTE_WARN_PROZENT muss zwischen 1 und 99 liegen (ist: {wert}). "
                "0 warnt immer, 100 nie."
            )
        return wert

    # --- Rueckfallpunkt (Sprint 20g, H-6 T10) ---
    #
    # ``PIN_SHA`` steht in ``infra/deploy/.env`` und wird von
    # ``deploy-pull.sh`` gelesen; die Container bekommen dieselbe Datei als
    # ``env_file`` und sehen den Wert damit in ihrer Umgebung.
    #
    # Das ist nicht derselbe Wert wie der in der Datei, und das ist Absicht:
    # die Umgebung traegt den Pin, mit dem der **laufende** Stand deployt
    # wurde. Wer ihn setzt, waehrend die Deploy-Sperre steht (§10p), hat
    # noch keinen wirksamen Pin — und bekommt richtigerweise noch keine
    # Erinnerung.
    #
    # KEINE Konfiguration der Anwendung: das Backend liest ihn nur, um daran
    # zu erinnern (``services/pin_reminder``). Es handelt nicht danach.
    pin_sha: str | None = None

    @field_validator("pin_sha", mode="after")
    @classmethod
    def _pin_leer_ist_kein_pin(cls, wert: str | None) -> str | None:
        """``PIN_SHA=`` (geleert) ist kein Pin.

        Der Rueckweg aus RUNBOOK §10u Schritt 6 leert die Zeile, statt sie zu
        entfernen — das Skript liest dann einen leeren Wert. Ohne diese
        Normalisierung waere ``""`` ein wahrheitsfaehiger Zustand, und die
        Erinnerung liefe nach dem Loesen weiter.
        """
        geputzt = (wert or "").strip()
        return geputzt or None

    @model_validator(mode="after")
    def _reject_default_secrets(self) -> "Settings":
        """QA-Audit K-3: Default-Secrets in JEDEM Modus blockieren.

        Lokale Dev-Maschine kann via ALLOW_DEFAULT_SECRETS=1 abkuerzen.
        Server-Setup MUSS echte Secrets setzen.
        """
        if os.getenv("ALLOW_DEFAULT_SECRETS") == "1":
            return self

        if self.secret_key == _DEFAULT_SECRET_KEY:
            raise ValueError(
                "SECRET_KEY ist auf Default-Wert. Echtes Secret setzen "
                "(`openssl rand -hex 32`) oder ALLOW_DEFAULT_SECRETS=1 "
                "fuer lokale Dev-Maschine."
            )
        return self

    @model_validator(mode="after")
    def _ventil_schwellen_sind_sinnvoll(self) -> "Settings":
        """T7/T10: beide Deltas positiv, Ventil-Grenze im Prozentbereich.

        **Die Deltas muessen > 0 sein, und daran haengt mehr als
        Plausibilitaet.** Die beiden Regeln schliessen sich nur dann
        gegenseitig aus, wenn beide Deltas positiv sind: ``soll >= ist + a``
        und ``ist >= soll + b`` koennen bei ``a, b > 0`` nicht zugleich
        gelten. Bei ``a = 0`` waere ein Zimmer, in dem Soll und Ist genau
        gleich sind, gleichzeitig "Ventil klemmt" — also ein Hinweis fuer
        jedes Zimmer, das seinen Sollwert exakt haelt. Der Code hat dann
        keine Vorrangregel, weil er keine braucht; mit ``a = 0`` braeuchte
        er eine, und welche es waere, entschiede die Reihenfolge der
        Abfragen.

        Start-Fehler, nicht Warnung — wie bei den anderen Schwellen.
        """
        if self.valve_stuck_delta_k <= 0:
            raise ValueError(
                "VALVE_STUCK_DELTA_K muss groesser als 0 sein "
                f"(ist: {self.valve_stuck_delta_k}). Bei 0 traegt jedes Zimmer, "
                "das seinen Sollwert genau haelt, den Hinweis 'Ventil klemmt'."
            )
        if self.room_too_warm_delta_k <= 0:
            raise ValueError(
                "ROOM_TOO_WARM_DELTA_K muss groesser als 0 sein "
                f"(ist: {self.room_too_warm_delta_k})."
            )
        if not 0 <= self.valve_stuck_openness_max <= 100:
            raise ValueError(
                "VALVE_STUCK_OPENNESS_MAX ist eine Ventiloeffnung in Prozent und "
                f"muss zwischen 0 und 100 liegen (ist: {self.valve_stuck_openness_max})."
            )
        if self.valve_window_h < 1:
            raise ValueError(f"VALVE_WINDOW_H muss mindestens 1 sein (ist: {self.valve_window_h}).")
        # 15.12.2026: die Grenzen der Hardware-Pruefungen.
        #
        # **Warum eine Untergrenze von 2 Stunden und nicht 1.** Eine Vicki
        # meldet etwa alle zehn Minuten; ``geraete_fehler.MIN_MESSUNGEN``
        # verlangt sechs Messwerte, also eine knappe Stunde. Ein Fenster
        # von einer Stunde waere damit im besten Fall gerade eben
        # beurteilbar und bei jedem Funkloch "unbeurteilt" -- ein Melder,
        # der aus Prinzip schweigt (Paragraph 5.79).
        if self.montage_fehlt_h < 2:
            raise ValueError(
                "MONTAGE_FEHLT_H muss mindestens 2 sein "
                f"(ist: {self.montage_fehlt_h}). Darunter reichen die Messwerte "
                "eines Fensters nicht fuer ein Urteil."
            )
        if self.motor_fenster_h < 2:
            raise ValueError(
                "MOTOR_FENSTER_H muss mindestens 2 sein "
                f"(ist: {self.motor_fenster_h}). Darunter reichen die Messwerte "
                "eines Fensters nicht fuer ein Urteil."
            )
        if self.ventil_kalt_k <= 0:
            raise ValueError(
                "VENTIL_KALT_K muss groesser als 0 sein "
                f"(ist: {self.ventil_kalt_k}). Bei 0 traegt jedes Zimmer, das "
                "seinen Sollwert genau haelt, den Hinweis 'Ventil oeffnet nicht'."
            )
        return self

    @model_validator(mode="after")
    def _relative_schwellen_sind_sinnvoll(self) -> "Settings":
        """20e-b T3: beide relativen Deltas > 0, Stufe 2 nicht empfindlicher als Stufe 1.

        **Warum ``ALL >= normal`` erzwungen wird.** Stufe 2 vergleicht gegen
        **alle** Zimmer, also auch gegen belegte, in denen Gaeste 22-24 °C
        einstellen. Der Median liegt dort hoeher. Waere das Delta kleiner
        als bei Stufe 1, wuerde der Rueckfall den Melder **empfindlicher**
        machen statt vorsichtiger — und zwar genau dann, wenn das Haus voll
        ist und niemand Zeit hat, einer Fehlmeldung nachzugehen. Gleich
        gross ist erlaubt (dann ist der Rueckfall neutral), kleiner nicht.

        ``REF_MIN_ROOMS >= 3``, weil ein Median ueber zwei Werten das
        Mittel genau dieser zwei ist. Unter drei ist das Wort "Median"
        irrefuehrend, und die Grenze soll nicht so gesetzt werden koennen,
        dass sie nichts mehr bedeutet.

        Start-Fehler, nicht Warnung — wie bei allen anderen Schwellen.
        """
        if self.room_rel_delta_k <= 0:
            raise ValueError(
                "ROOM_REL_DELTA_K muss groesser als 0 sein "
                f"(ist: {self.room_rel_delta_k}). Bei 0 traegt jedes Zimmer, das genau "
                "auf dem Median liegt, den Hinweis 'Zimmer zu warm'."
            )
        if self.room_rel_delta_all_k <= 0:
            raise ValueError(
                f"ROOM_REL_DELTA_ALL_K muss groesser als 0 sein (ist: {self.room_rel_delta_all_k})."
            )
        if self.room_rel_delta_all_k < self.room_rel_delta_k:
            raise ValueError(
                "ROOM_REL_DELTA_ALL_K darf nicht kleiner als ROOM_REL_DELTA_K sein "
                f"({self.room_rel_delta_all_k} < {self.room_rel_delta_k}). Stufe 2 "
                "vergleicht gegen alle Zimmer, auch belegte mit 22-24 °C — ein "
                "kleineres Delta machte den Rueckfall empfindlicher statt vorsichtiger."
            )
        if self.ref_min_rooms < 3:
            raise ValueError(
                "REF_MIN_ROOMS muss mindestens 3 sein "
                f"(ist: {self.ref_min_rooms}). Ein Median ueber zwei Werten ist "
                "das Mittel dieser zwei."
            )
        return self

    @model_validator(mode="after")
    def _regel3c_schwellen_sind_sinnvoll(self) -> "Settings":
        """20e-c T3: Regel 3c muss die **engere** Aussage bleiben.

        Zwei Bedingungen, und beide haengen an mehr als Plausibilitaet.

        **``VALVE_NOT_CLOSING_DELTA_K < ROOM_TOO_WARM_DELTA_K``.** 3c ist die
        spezifischere Regel: sie verlangt zusaetzlich eine gemeldete
        Ventilstellung und hat deshalb im Code Vorrang vor 3b. Waere ihr
        Delta groesser, kaeme sie erst, wenn 3b schon gemeldet hat — der
        Vorrang wuerde ins Leere greifen, und die zwei Regeln wuerden
        einander verdecken, statt sich zu ergaenzen.

        **``VALVE_OPEN_MIN_PCT > VALVE_STUCK_OPENNESS_MAX``.** Sonst gaebe es
        Ventilstellungen, die gleichzeitig als "zu" (Regel 3) und als "weit
        offen" (3c) gelten. Die beiden Regeln schliessen sich bisher ueber
        die Temperatur-Richtung aus; diese Grenze haelt sie **auch** auf der
        Ventil-Achse auseinander, damit der Ausschluss nicht an einer
        einzigen Bedingung haengt.

        Start-Fehler, nicht Warnung — wie bei allen anderen Schwellen.
        """
        if self.valve_not_closing_delta_k <= 0:
            raise ValueError(
                "VALVE_NOT_CLOSING_DELTA_K muss groesser als 0 sein "
                f"(ist: {self.valve_not_closing_delta_k})."
            )
        if self.valve_not_closing_delta_k >= self.room_too_warm_delta_k:
            raise ValueError(
                "VALVE_NOT_CLOSING_DELTA_K muss kleiner als ROOM_TOO_WARM_DELTA_K sein "
                f"({self.valve_not_closing_delta_k} >= {self.room_too_warm_delta_k}). "
                "Regel 3c hat Vorrang vor 3b, weil sie die engere Aussage ist — mit "
                "dem groesseren Delta kaeme sie erst, wenn 3b schon gemeldet hat."
            )
        if not 0 <= self.valve_open_min_pct <= 100:
            raise ValueError(
                "VALVE_OPEN_MIN_PCT ist eine Ventiloeffnung in Prozent und muss "
                f"zwischen 0 und 100 liegen (ist: {self.valve_open_min_pct})."
            )
        if self.valve_open_min_pct <= self.valve_stuck_openness_max:
            raise ValueError(
                "VALVE_OPEN_MIN_PCT muss groesser als VALVE_STUCK_OPENNESS_MAX sein "
                f"({self.valve_open_min_pct} <= {self.valve_stuck_openness_max}). "
                "Sonst gilt dieselbe Ventilstellung gleichzeitig als 'zu' und als "
                "'weit offen'."
            )
        return self

    @model_validator(mode="after")
    def _health_schwellen_sind_geordnet(self) -> "Settings":
        """T6: ``degraded`` muss spaeter liegen als ``healthy``, und beide > 0.

        Bei ``degraded <= healthy`` verschwindet die Stufe ``degraded``
        vollstaendig: ``_basis_state_from_age`` prueft ``healthy`` zuerst,
        jedes Geraet waere also entweder ``healthy`` oder ``silent``. Der
        Funkstille-Alarm feuerte dann bereits bei ``healthy_max_age`` — bei
        einer Vorgabe von 2 h ein Alarm fuer jedes Geraet, das zwei Stunden
        lang kein Funkloch verlaesst. Nach einer Woche liest die Mails
        niemand mehr (§5.79).

        Start-Fehler und keine Warnung, aus demselben Grund wie bei den
        Batterie-Grenzen: ein Haus, dessen Alarm nach einem Tippfehler in
        der ``.env`` stumm das Falsche tut, ist schlechter bedient als eines,
        dessen API nicht startet.
        """
        if self.health_healthy_max_age_h < 1:
            raise ValueError(
                "HEALTH_HEALTHY_MAX_AGE_H muss mindestens 1 sein "
                f"(ist: {self.health_healthy_max_age_h})."
            )
        if self.health_degraded_max_age_h <= self.health_healthy_max_age_h:
            raise ValueError(
                "HEALTH_DEGRADED_MAX_AGE_H muss groesser als "
                "HEALTH_HEALTHY_MAX_AGE_H sein (ist: "
                f"{self.health_degraded_max_age_h} <= {self.health_healthy_max_age_h}). "
                "Sonst gibt es keine Stufe 'degraded', und der Funkstille-Alarm "
                "feuert bereits an der healthy-Grenze."
            )
        return self

    @model_validator(mode="after")
    def _funkempfang_schwellen_sind_geordnet(self) -> "Settings":
        """Gelb hinter Gruen, und die Mail nicht vor der roten Kachel.

        Start-Fehler und keine Warnung: eine Kachel, die nach einem
        Tippfehler in der ``.env`` stumm eine Stufe ueberspringt, ist
        schlimmer bedient als eine API, die nicht startet — dieselbe
        Haltung wie bei den Health- und Batterie-Grenzen.
        """
        if self.funkempfang_gelb_max_min <= self.funkempfang_gruen_max_min:
            raise ValueError(
                "FUNKEMPFANG_GELB_MAX_MIN muss groesser als "
                "FUNKEMPFANG_GRUEN_MAX_MIN sein (ist: "
                f"{self.funkempfang_gelb_max_min} <= "
                f"{self.funkempfang_gruen_max_min}). "
                "Sonst gibt es keine Stufe 'verzoegert'."
            )
        if self.totalausfall_min < self.funkempfang_gelb_max_min:
            raise ValueError(
                "TOTALAUSFALL_MIN darf nicht kleiner sein als "
                "FUNKEMPFANG_GELB_MAX_MIN (ist: "
                f"{self.totalausfall_min} < {self.funkempfang_gelb_max_min}). "
                "Sonst mailt der Alarm, bevor die Kachel rot ist — und wer "
                "nachsieht, findet eine gelbe Kachel zu einer roten Mail."
            )
        if self.totalausfall_min < AUSFALL_MELDUNG_MIN_MIN:
            raise ValueError(
                "TOTALAUSFALL_MIN muss mindestens "
                f"{AUSFALL_MELDUNG_MIN_MIN} sein (ist: "
                f"{self.totalausfall_min}). Darunter weckt eine einzelne "
                "Luecke im Funk das Haus, und die kommt auch im Betrieb "
                "ohne Stoerung vor."
            )
        return self

    @model_validator(mode="after")
    def _relais_bestaetigungsfrist_passt_in_den_backoff(self) -> "Settings":
        """Die erste Frist darf nicht von ihrer eigenen Obergrenze gekappt werden.

        Die Bestaetigungsfrist ist ``relay_meldeintervall_s +
        relay_bestaetigungs_zuschlag_s`` und verdoppelt sich je Versuch,
        gekappt bei ``relay_backoff_max_s``. Liegt die Kappung **unter**
        der ersten Frist, ist die Verdopplung wirkungslos und die Frist
        selbst zu kurz — der Waechter wiederholte dann wieder, bevor eine
        Bestaetigung ueberhaupt eintreffen kann, und genau das war der
        Befund vom 12.11.2026.

        Start-Fehler und keine Warnung, dieselbe Haltung wie bei den
        uebrigen Grenzen: eine Einstellung, die stumm das Gegenteil
        bewirkt, ist schlimmer bedient als eine API, die nicht startet.
        """
        frist = self.relay_meldeintervall_s + self.relay_bestaetigungs_zuschlag_s
        if self.relay_backoff_max_s < frist:
            raise ValueError(
                "RELAY_BACKOFF_MAX_S darf nicht kleiner sein als die "
                "Bestaetigungsfrist aus RELAY_MELDEINTERVALL_S + "
                f"RELAY_BESTAETIGUNGS_ZUSCHLAG_S (ist: "
                f"{self.relay_backoff_max_s} < {frist}). Sonst kappt die "
                "Obergrenze die erste Frist, und der Waechter wiederholt, "
                "bevor eine Bestaetigung eintreffen kann."
            )
        if self.relay_meldeintervall_s < 1:
            raise ValueError(
                "RELAY_MELDEINTERVALL_S muss mindestens 1 sein (ist: "
                f"{self.relay_meldeintervall_s})."
            )
        return self

    @model_validator(mode="after")
    def _relais_zone_grenze_liegt_vor_dem_abschalten(self) -> "Settings":
        """Die Warnung muss **vor** dem Zwangs-AUS kommen, nicht danach.

        Der Zweipunktregler schaltet ab, sobald das Zonen-Aggregat keinen
        frischen Messwert mehr findet; sein Fenster ist
        ``health_healthy_max_age_h`` mal ``VERALTUNGS_FAKTOR``, mit den
        Vorgaben 300 Minuten. Eine Warn-Grenze oberhalb davon waere eine
        Meldung ueber etwas, das schon passiert ist — der Vorlauf, der
        den ganzen Zweck ausmacht, waere weg.

        **Am 28.11.2026 geaendert: verglichen wird gegen das echte
        Fenster.** Hier stand zuvor das **einfache** Keepalive-Fenster
        (120 min) als bewusst strengere Marke, mit der Begruendung, sie
        lasse „jede sinnvolle Einstellung zu". Das stimmte nicht mehr:
        die Vorgabe des Betreibers (180 min) liegt zwischen den beiden
        Zahlen und waere an der Proxy-Marke gescheitert — mit einer
        Fehlermeldung, die auf eine Grenze zeigt, die der Regler nicht
        hat. Der Faktor liegt seither in diesem Modul, damit die
        Rechnung nicht an zwei Stellen steht (Paragraph 5.53).

        Nach unten gilt der gemeinsame Boden ``AUSFALL_MELDUNG_MIN_MIN``.
        """
        abschalt_min = int(Decimal(self.health_healthy_max_age_h) * VERALTUNGS_FAKTOR * 60)
        if self.relais_zone_stumm_min >= abschalt_min:
            raise ValueError(
                "RELAIS_ZONE_STUMM_MIN muss kleiner sein als das "
                "Frischefenster des Reglers, also HEALTH_HEALTHY_MAX_AGE_H "
                f"mal {VERALTUNGS_FAKTOR} in Minuten (ist: "
                f"{self.relais_zone_stumm_min} >= {abschalt_min}). "
                "Sonst warnt die Meldung erst, wenn der Regler die Zone "
                "schon abgeschaltet hat."
            )
        if self.relais_zone_stumm_min < AUSFALL_MELDUNG_MIN_MIN:
            raise ValueError(
                "RELAIS_ZONE_STUMM_MIN muss mindestens "
                f"{AUSFALL_MELDUNG_MIN_MIN} sein (ist: "
                f"{self.relais_zone_stumm_min}). Darunter meldet ein "
                "einzelner verlorener Uplink eine Zone als stumm."
            )
        return self

    @model_validator(mode="after")
    def _gehaeuse_schwellen_sind_geordnet(self) -> "Settings":
        """Die Mail darf nicht vor der Anzeige kommen, und sie braucht Luft nach unten.

        Zwei Bedingungen, beide aus der Aufgabenteilung der zwei
        Schwellen (siehe Kommentar dort):

        1. ``mail >= alarm`` — die Karte faerbt frueh und kostet einen
           Blick, die Mail kommt spaeter und kostet Aufmerksamkeit.
           Umgekehrt waere die Mail da, bevor die Oberflaeche ueberhaupt
           etwas zeigt, und der Empfaenger faende nichts vor.
        2. ``mail > GEHAEUSE_TOTBAND_K`` — sonst liegt die Entwarnung
           bei null oder darunter und wird nie erreicht. Eine Episode,
           die nicht enden kann, ist schlimmer als keine: der zweite
           Alarm desselben Geraets bliebe aus.
        """
        if self.relay_gehaeusetemperatur_mail < self.relay_gehaeusetemperatur_alarm:
            raise ValueError(
                "RELAY_GEHAEUSETEMPERATUR_MAIL darf nicht unter "
                "RELAY_GEHAEUSETEMPERATUR_ALARM liegen (ist: "
                f"{self.relay_gehaeusetemperatur_mail} < "
                f"{self.relay_gehaeusetemperatur_alarm}). Sonst kaeme die "
                "Mail, bevor die Karte etwas zeigt."
            )
        if self.relay_gehaeusetemperatur_mail <= GEHAEUSE_TOTBAND_K:
            raise ValueError(
                "RELAY_GEHAEUSETEMPERATUR_MAIL muss groesser sein als das "
                f"Totband {GEHAEUSE_TOTBAND_K} (ist: "
                f"{self.relay_gehaeusetemperatur_mail}). Sonst liegt die "
                "Entwarnung bei null oder darunter und wird nie erreicht."
            )
        return self

    @model_validator(mode="after")
    def _battery_schwellen_sind_geordnet(self) -> "Settings":
        """AE-73: ``kritisch``-Grenze muss unter der ``ok``-Grenze liegen.

        Bei ``critical_max >= ok_min`` gibt es keinen ``warn``-Bereich mehr,
        und ``battery_stage_from_volts`` wuerde je nach Reihenfolge der
        Vergleiche ein Ergebnis liefern, das niemand erwartet: bei
        ``critical_max = ok_min`` ist der Grenzwert selbst gleichzeitig
        ``kritisch`` (<=) und ``ok`` (>=) — die Reihenfolge im Code
        entscheidet, nicht die Konfiguration.

        Das ist ein Start-Fehler und keine Warnung: ein Haus, dessen
        Batterie-Anzeige nach einem Tippfehler in der ``.env`` stumm das
        Gegenteil meldet, ist schlimmer bedient als eines, dessen API nicht
        startet. Der Fehler steht beim Hochfahren im Container-Log.
        """
        if self.battery_critical_max_v >= self.battery_ok_min_v:
            raise ValueError(
                "BATTERY_CRITICAL_MAX_V muss kleiner als BATTERY_OK_MIN_V sein "
                f"(ist: {self.battery_critical_max_v} >= {self.battery_ok_min_v}). "
                "Sonst gibt es keine Stufe 'schwach', und der Grenzwert selbst "
                "waere gleichzeitig kritisch und ok."
            )
        return self

    @model_validator(mode="after")
    def _auffaelligkeits_grenzen_sind_geordnet(self) -> "Settings":
        """Drei Paare, bei denen eine Verdrehung die Regel stumm umdreht.

        Jedes dieser Paare teilt eine Messreihe in zwei Lager. Liegt die
        untere Grenze ueber der oberen, bleibt kein Lager uebrig — und die
        Regel meldet dann nicht „Fehler", sondern **nie etwas**. Ein
        Melder, der nach einem Tippfehler in der ``.env`` schweigt, ist
        schlimmer als keiner (Paragraph 5.79), deshalb ist das ein
        Start-Fehler und keine Warnung.
        """
        if self.frost_grenze_c >= self.mild_grenze_c:
            raise ValueError(
                "FROST_GRENZE_C muss unter MILD_GRENZE_C liegen (ist: "
                f"{self.frost_grenze_c} >= {self.mild_grenze_c}). Sonst gibt es "
                "keine Frost- und keine Milde-Gruppe, und Regel 6 schweigt."
            )
        if self.gegenlauf_zu_pct >= self.gegenlauf_offen_pct:
            raise ValueError(
                "GEGENLAUF_ZU_PCT muss unter GEGENLAUF_OFFEN_PCT liegen (ist: "
                f"{self.gegenlauf_zu_pct} >= {self.gegenlauf_offen_pct}). Sonst "
                "waere dasselbe Ventil gleichzeitig offen und zu, und Regel 17 "
                "meldet jedes Zimmer oder keines."
            )
        if self.lueften_von_uhr >= self.lueften_bis_uhr:
            raise ValueError(
                "LUEFTEN_VON_UHR muss vor LUEFTEN_BIS_UHR liegen (ist: "
                f"{self.lueften_von_uhr} >= {self.lueften_bis_uhr}). Ein leeres "
                "Fenster findet keinen Sturz, und Regel 12 schweigt."
            )
        return self


@lru_cache
def get_settings() -> Settings:
    """Singleton-Zugriff auf die Settings.

    `Settings()` wird ohne kwargs aufgerufen — alle Felder kommen aus
    Umgebungsvariablen bzw. .env. Mypy sieht das nicht und meckert
    `environment` als fehlendes Required-Argument; wird per type-ignore
    unterdrueckt.
    """
    return Settings()  # type: ignore[call-arg]

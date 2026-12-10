"""Wiederholungsbremse fuer Alarm-Mails (Sprint 18, B-15b-1).

Ein Dauerfehler darf kein Postfach fluten. Zwei Faelle, die ohne Bremse
genau das taeten:

- **Flatternder Gesundheitszustand.** ``health_tasks`` alarmiert zwar nur
  bei der Flanke ``vorher != silent -> jetzt == silent``. Ein Vicki am Rand
  der 24-Stunden-Grenze pendelt aber zwischen ``degraded`` und ``silent``
  und erzeugt bei jedem Wechsel eine neue Flanke — im 5-Minuten-Takt.
- **Ausbleibende Belegungsliste.** Der AE-66-Watchdog ist pro Kalendertag
  idempotent, aber ueber ein langes Wochenende kaeme trotzdem jeden Tag
  eine Mail zum selben, unveraenderten Zustand.

Mechanik
--------

Ein Redis-Schluessel pro Alarm-Gegenstand mit Ablaufzeit. Wer versenden
will, fragt ``should_send`` — beim ersten Mal ``True``, danach bis zum
Ablauf ``False``. Der Schluessel wird **beim Fragen** gesetzt, nicht nach
erfolgreichem Versand: sonst wuerde ein SMTP-Fehler die Bremse offen
lassen und beim naechsten Tick erneut zustellen wollen.

Muster und Fehlerverhalten sind an ``services/resync_flag.py`` (AE-63)
angelehnt — mit **einem bewussten Unterschied**: faellt Redis aus, gibt
``resync_flag.consume`` defensiv ``False`` zurueck (lieber kein Downlink
als ein unbegruendeter). Hier ist es umgekehrt: bei Redis-Ausfall gibt
``should_send`` ``True`` zurueck. Eine verpasste Alarm-Mail ist teurer als
eine doppelte, und der Ausfall der Bremse darf den Alarm nicht mit
abschalten.

Ablaufzeiten
------------

Nicht konfigurierbar, und das mit Absicht: es sind keine Betriebs-
praeferenzen, sondern die Antwort auf die Frage "wie oft will ich an
dasselbe Problem erinnert werden". Sechs Stunden bei Geraeten — haeufig
genug, dass ein echter Ausfall nicht untergeht, selten genug, dass ein
flatterndes Geraet hoechstens vier Mails am Tag erzeugt. 20 Stunden beim
Import: knapp unter einem Tag, damit die taegliche Erinnerung erhalten
bleibt, aber ein zweiter Watchdog-Lauf am selben Tag nicht nachlegt.
"""

from __future__ import annotations

import logging

import redis

from heizung.services import redis_client

logger = logging.getLogger(__name__)

KEY_TEMPLATE = "alert_sent:{kind}:{subject}"

# Geraet stumm: alle 6 Stunden hoechstens eine Mail je Geraet.
TTL_DEVICE_SILENT_S = 6 * 3600
# Belegungsliste ausgeblieben: knapp unter einem Tag.
TTL_IMPORT_STALE_S = 20 * 3600
# Rueckfallpunkt steht noch: woechentlich. Die erste Mail kommt nicht von
# dieser Bremse, sondern von der Sieben-Tage-Uhr in ``pin_reminder`` — hier
# wird nur der Rhythmus danach gehalten. Sieben Tage und nicht sechs:
# bei knapper TTL kaeme die zweite Mail im Zweifel einen Tag zu frueh, und
# eine Erinnerung, die oefter kommt als vereinbart, wird ignoriert (§5.79).
TTL_PIN_ACTIVE_S = 7 * 24 * 3600

KIND_DEVICE_SILENT = "device_silent"
KIND_IMPORT_STALE = "import_stale"
#: Sprint 23 T3. Eigene Kennung, damit ein Abstands-Alarm einen
#: Stale-Alarm desselben Tages nicht wegdrosselt — es sind zwei
#: verschiedene Aussagen, und beide duerfen einmal am Tag hinausgehen.
KIND_IMPORT_GAP = "import_gap"
KIND_PIN_ACTIVE = "pin_active"
#: Sprint 25 T6. Gegenstand ist das **Haus**, nicht ein Geraet: der
#: Waechter rechnet ueber das Hausmittel, und 107 einzelne Sperren waeren
#: 107 Melder (siehe ``services/funk_waechter``).
KIND_FUNK_SCHWACH = "funk_schwach"
SUBJECT_FUNK_HAUS = "haus"
#: Sprint 25 T3. Gegenstand ist das **Geraet** (``dev_eui``), denn der
#: Befund ist geraete-eigen.
#:
#: Diese Sperre ist hier nur der **Boden**, nicht die eigentliche
#: Drosselung: die ist der Merker ``device.abgleich_erschoepft_seit``, und
#: der haelt bis zur Bestaetigung durch das Geraet. Die Kennung hiess bis
#: zum 08.11.2026 als Literal ``"engine_abgleich_erschoepft"`` im Task und
#: drosselte dort die **Audit-Zeile**; seit der Merker den Zustand traegt,
#: braucht die Audit-Zeile keine Uhr mehr und die Sperre gilt der Mail.
KIND_ABGLEICH_ERSCHOEPFT = "abgleich_erschoepft"
#: S1 vom 10.12.2026. Gegenstand ist das **Haus**: die Aussage lautet „die
#: Engine sendet nicht", und die gilt fuer alle Geraete auf einmal. Eine
#: Sperre je Geraet waere hier falsch — beim Vorfall waren es 69, und 69
#: Mails zur selben Ursache sind keine Warnung, sondern ein Grund, den
#: Absender zu filtern (Paragraph 5.79).
#:
#: **Getrennt von** ``KIND_DEVICE_SILENT``: dort ist die Frage „funkt das
#: Geraet", hier „nimmt es Befehle entgegen". Die 180-Minuten-Regel der
#: Ausfall-Mails bleibt davon unberuehrt.
KIND_ENGINE_STILLE = "engine_stille"
SUBJECT_ENGINE_HAUS = "haus"

# Gegenstand der Pin-Erinnerung ist der Zustand, nicht der SHA. Mit dem SHA
# als Schluessel koennte ein Pin-Wechsel sofort eine zweite Mail ausloesen —
# derselbe Grund, aus dem die Uhr in ``pin_reminder`` nicht neu startet.
SUBJECT_PIN_ACTIVE = "aktiv"


def _key(kind: str, subject: str) -> str:
    return KEY_TEMPLATE.format(kind=kind, subject=subject.lower())


def should_send(kind: str, subject: str, *, ttl_s: int) -> bool:
    """Darf fuer diesen Gegenstand jetzt eine Mail raus?

    Setzt den Schluessel im selben Schritt, in dem er geprueft wird —
    ``SET NX`` ist atomar, zwei parallele Beat-Ticks koennen sich also
    nicht gegenseitig ueberholen.

    :param kind: Alarm-Gattung, z. B. ``KIND_DEVICE_SILENT``.
    :param subject: Gegenstand innerhalb der Gattung — die DevEUI beim
        Geraet, das Listendatum beim Import.
    :param ttl_s: Sperrzeit in Sekunden.
    :return: ``True`` beim ersten Mal und nach Ablauf, sonst ``False``.
        Bei Redis-Ausfall ``True`` — siehe Modul-Kopf.
    """
    try:
        # nx=True: setzt nur, wenn der Schluessel noch nicht existiert.
        # Rueckgabe ist True bei Erfolg, None wenn schon vorhanden.
        acquired = redis_client.get_redis_client().set(_key(kind, subject), "1", ex=ttl_s, nx=True)
        return bool(acquired)
    except redis.RedisError:
        logger.warning(
            "alert_throttle.should_send: Redis nicht erreichbar fuer %s/%s — "
            "Alarm wird zugestellt (lieber doppelt als gar nicht)",
            kind,
            subject,
            exc_info=True,
        )
        return True


def reset(kind: str, subject: str) -> None:
    """Loescht die Sperre. Fuer Tests und den Test-Versand-Befehl.

    Im Betrieb nicht noetig — die Ablaufzeit raeumt selbst auf.
    """
    try:
        redis_client.get_redis_client().delete(_key(kind, subject))
    except redis.RedisError:
        logger.warning("alert_throttle.reset: Redis-Fehler", exc_info=True)

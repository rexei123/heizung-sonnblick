"""Geteilter sync-Redis-Client-Builder (Sprint 11 T5).

Ehemals ``engine_lock._client`` (Sprint 9.10 T3.5, AE-40). Wird ab T5
zusaetzlich von ``mqtt_subscriber`` (Implausible-Counter ueber
``asyncio.to_thread``) und ``health_tasks`` (Compute-Task) verwendet.

Bewusst sync und neu pro Call: ``get_settings()`` ist ``lru_cache``'t,
``redis.from_url`` baut intern einen Pool — somit teilen sich Calls
innerhalb desselben Prozesses die Connections (redis-py fork-safe
seit 4.x).

**Der Vertrag, und warum er hier steht und nicht an jeder Lesestelle
(11.12.2026).** Bis zum 11.12.2026 wurde der Client **ohne**
``decode_responses`` gebaut. Jede Antwort war damit ``bytes``, und jede
Lesestelle musste das selbst wissen. Fuenf Stellen wussten es, eine
nicht: ``entprellen.pruefe`` las einen Wortschatz aus ``bytes`` mit einem
``str``-Schluessel, bekam **immer** ``None`` und hat die Anlage vom
28.11. bis zum 10.12.2026 stillgelegt — hausweit kein Sollwert, zwoelf
Tage.

Der Fehler war nicht die eine Zeile, sondern dass es **sechs Stellen mit
sechs eigenen Annahmen** gab. Die naechste Lesestelle, die jemand
schreibt, trifft dieselbe Annahme neu und kann sie wieder falsch treffen.
Deshalb entscheidet es **eine** Stelle:

* ``decode_responses=True`` — Antworten sind ``str``, nie ``bytes``.
* ``zu_int`` ist der gemeinsame Umwandler fuer Zaehler.
* ``tests/test_redis_vertrag.py`` haelt beides fest. Wer
  ``DECODE_RESPONSES`` auf ``False`` dreht, bekommt dort einen roten
  Test und nicht in zwoelf Tagen einen Anruf.

**Warum nicht ein Normalisierer je Stelle.** Genau das war der Zustand
vorher, nur unausgesprochen. Ein Normalisierer, der nach diesem Vertrag
nie etwas zu tun hat, liest sich bei der naechsten Durchsicht wie ein
noetiger Schutz (Paragraph 5.77) — und wer ihn an einer Stelle vergisst,
merkt es nicht.

**Was ``decode_responses`` NICHT vertraegt: binaere Werte.** Im Repo gibt
es keine; gespeichert werden Zaehler, Zeitstempel, Gruende und
Sperr-Marken, alles Text (``grep`` ueber alle Lesestellen am 11.12.2026:
``get``, ``getdel``, ``hgetall``, ``incr``, ``ttl``, ``exists`` und
``set``/``delete``/``expire`` — kein ``mget``, ``smembers``, ``lrange``,
``scan``, ``keys``, kein ``pubsub``). Wer kuenftig etwas Binaeres
ablegen will, nimmt dafuer einen eigenen Client mit
``decode_responses=False`` und sagt im Docstring, warum — er dreht
**nicht** diesen Vertrag um.

**Celery ist davon unberuehrt.** Der Broker baut seine eigene Verbindung
aus ``settings.redis_url`` (``celery_app``), nicht ueber diesen Builder.
"""

from __future__ import annotations

import logging

import redis

from heizung.config import get_settings

logger = logging.getLogger(__name__)

#: Der Vertrag in einer Zahl. Wird vom Client **und** von den
#: Test-Doppelgaengern gelesen (``tests/redis_doppelgaenger.py``), damit
#: eine Attrappe nicht freundlicher antworten kann als die Produktion.
#: Genau das hat den Vorfall vom 10.12.2026 zwoelf Tage verborgen: der
#: Doppelgaenger gab ``dict[str, str]`` zurueck, der echte Client
#: ``dict[bytes, bytes]``, und die Suite war gruen (Paragraph 5.55).
DECODE_RESPONSES = True


def get_redis_client() -> redis.Redis:
    """Sync-Redis-Client mit ``socket_timeout=2``. redis-py poolt intern.

    Antworten sind ``str`` (siehe Modul-Kopf, ``DECODE_RESPONSES``).
    """
    return redis.from_url(
        get_settings().redis_url,
        socket_timeout=2,
        decode_responses=DECODE_RESPONSES,
    )


def zu_wortschatz(wert: object) -> dict[str, str]:
    """Antwort von ``HGETALL`` zu einem Wortschatz, zur Laufzeit geprueft.

    **Das ist kein zweiter Vertrag, sondern derselbe Stub-Aerger wie bei
    ``zu_int``.** Der Typ-Stub von redis-py sagt fuer ``hgetall``
    ``Awaitable[dict[Any, Any]] | dict[Any, Any]`` — derselbe synchrone
    Client, zwei Signaturen. mypy kann daran nicht ``.get`` lesen, und
    eine Zusicherung haette genau die Form, die den Vorfall vom
    10.12.2026 zwoelf Tage verborgen hat: dort stand
    ``cast("dict[str, str]", client.hgetall(...))``, und der Inhalt war
    ``dict[bytes, bytes]``.

    Der Unterschied zu einer Zusicherung ist eine Zeile Arbeit: diese
    Funktion **sieht hin** (``isinstance``) statt zu behaupten. Ist es
    kein Wortschatz, ist es keiner — dann ist der Merker eben leer, und
    der naechste Aufruf legt ihn neu an.

    Die Schluessel werden zusaetzlich auf ``str`` gebracht. Nach
    ``DECODE_RESPONSES`` sind sie das schon; die Zeile kostet nichts und
    macht die Funktion fuer einen eigenen Client (siehe Modul-Kopf,
    binaere Werte) mitbenutzbar.
    """
    if not isinstance(wert, dict):
        return {}
    ergebnis: dict[str, str] = {}
    for schluessel, inhalt in wert.items():
        name = (
            schluessel.decode("utf-8", errors="replace")
            if isinstance(schluessel, bytes)
            else str(schluessel)
        )
        text = (
            inhalt.decode("utf-8", errors="replace") if isinstance(inhalt, bytes) else str(inhalt)
        )
        ergebnis[name] = text
    return ergebnis


def zu_int(wert: object, *, standard: int = 0) -> int:
    """Redis-Rueckgabe zu ``int``, ohne Zusicherung an den Typ-Stub.

    **Warum das eine eigene Funktion ist und nicht ``int(...)``.** Der
    Typ-Stub von redis-py sagt je nach Fassung ``int`` oder
    ``Awaitable[Any] | Any`` — derselbe synchrone Client, zwei
    Signaturen. Eine Typ-Zusicherung ist damit in einer Umgebung
    notwendig und in der anderen **redundant**, und mypy meldet beides
    als Fehler. Genau dieser Fall ist CLAUDE.md Paragraph 5.80: lokal
    gruen, CI rot, ohne dass sich eine Zeile Code geaendert hat.

    Der Parameter ist deshalb ``object``. Beide Stub-Varianten sind
    dagegen zuweisbar, und die Funktion entscheidet zur Laufzeit — dort,
    wo die Information tatsaechlich vorliegt.

    ``bytes`` wird **weiterhin** angenommen, obwohl der Vertrag es
    ausschliesst: diese Funktion ist der Umwandler, nicht der Vertrag,
    und ein Aufrufer mit eigenem Client (siehe Modul-Kopf, binaere
    Werte) soll sie benutzen koennen.

    Unlesbares ergibt ``standard`` und eine Logzeile — ein kaputter
    Zaehler soll keinen Engine-Tick abbrechen.

    :param standard: Rueckgabe bei ``None`` und bei unlesbarem Inhalt.
    """
    # ``bool`` **vor** ``int``: ``True`` ist in Python ein ``int``, und
    # ``int(str(True))`` ist ein ``ValueError``. ``INCR`` liefert zwar nie
    # einen Wahrheitswert, aber ein Aufrufer kann einen durchreichen, und
    # dann ist ``1`` die Antwort und nicht der Standardwert.
    if isinstance(wert, bool):
        return int(wert)
    if isinstance(wert, int):
        return wert
    if isinstance(wert, bytes | str):
        try:
            return int(wert)
        except ValueError:
            logger.warning("redis: unlesbarer Zahlenwert %r", wert)
            return standard
    if wert is not None:
        logger.warning("redis: unerwarteter Zahlentyp %r", wert)
    return standard

"""Der Redis-Vertrag, und dass der Doppelgaenger ihn nicht unterlaufen kann.

**Warum es diese Datei gibt.** Vom 28.11. bis zum 10.12.2026 hat die
Engine hausweit keinen Sollwert gesendet. Die Ursache war eine Zeile in
``entprellen``, die einen ``str``-Schluessel in einem Wortschatz aus
``bytes`` suchte. Zwoelf Tage unentdeckt — nicht, weil kein Test da war,
sondern weil der Test seine eigene Attrappe mitbrachte und die
**freundlicher** antwortete als die Produktion (CLAUDE.md Paragraph
5.55).

Seit dem 11.12.2026 steht der Vertrag an **einer** Stelle
(``redis_client.DECODE_RESPONSES``), und diese Datei haelt drei Dinge
fest:

1. Der echte Client baut sich mit diesem Vertrag.
2. Der Doppelgaenger liest denselben Wert — es gibt keinen zweiten
   Schalter, an dem er abweichen koennte.
3. Der Doppelgaenger antwortet **tatsaechlich** wie ein echter Redis.
   Das prueft nicht Zusicherung gegen Zusicherung, sondern stellt
   dieselben Fragen an beide und vergleicht die Antworten — gegen ein
   echtes Redis, wenn eines erreichbar ist (in CI immer, Dienst
   ``redis:7-alpine``).

Punkt 3 ist der eigentliche Schutz. 1 und 2 sind Buchhaltung; erst der
Vergleich mit dem Original kann einen Doppelgaenger ueberfuehren.
"""

from __future__ import annotations

import os

import pytest
import redis

from heizung.services import redis_client
from tests.redis_doppelgaenger import redis_doppelgaenger, redis_server

#: Dieselben Befehle, die der Produktionscode am 11.12.2026 benutzt:
#: ``get``, ``getdel``, ``hgetall``, ``incr``, ``ttl``, ``exists``.
#: Wer einen weiteren Lesebefehl einfuehrt, ergaenzt ihn hier — sonst
#: ist er der erste, dessen Rueckgabetyp niemand gegen die Produktion
#: geprueft hat.
PREFIX = "vertrag-test"


def _redis_url() -> str | None:
    """Die URL eines erreichbaren echten Redis, oder ``None``.

    Kein ``pytest.skip`` im Helfer: ob ein Test ohne echtes Redis
    uebersprungen wird oder nicht, entscheidet der Test.
    """
    url = os.environ.get("REDIS_URL") or "redis://127.0.0.1:6379/0"
    try:
        echt = redis.from_url(url, socket_timeout=1, decode_responses=True)
        echt.ping()
    except redis.RedisError:
        return None
    return url


def _antworten(client: redis.Redis, raum: str) -> dict[str, object]:
    """Stellt einem Client dieselben Fragen und sammelt Typ und Inhalt.

    Verglichen wird **Typ und Wert**, nicht nur der Wert: der Vorfall
    bestand ja gerade darin, dass der Wert stimmte und der Typ nicht.
    """
    client.delete(f"{raum}:zahl", f"{raum}:wort", f"{raum}:hash", f"{raum}:weg")
    client.set(f"{raum}:wort", "reboot")
    client.set(f"{raum}:weg", "einmal")
    client.hset(f"{raum}:hash", mapping={"wert": "21", "seit": "1765000000"})
    client.expire(f"{raum}:hash", 900)
    client.incr(f"{raum}:zahl")

    hash_antwort = client.hgetall(f"{raum}:hash")
    getdel = client.getdel(f"{raum}:weg")
    return {
        "get": (type(client.get(f"{raum}:wort")).__name__, client.get(f"{raum}:wort")),
        "get_fehlt": client.get(f"{raum}:gibt-es-nicht"),
        "hgetall_typen": sorted(
            {type(k).__name__ for k in hash_antwort}
            | {type(v).__name__ for v in hash_antwort.values()}
        ),
        "hgetall": dict(hash_antwort),
        # Der eigentliche Vorfall in einer Zeile: ein ``str``-Schluessel
        # in der Antwort von HGETALL.
        "hgetall_str_schluessel": hash_antwort.get("seit"),
        "getdel": (type(getdel).__name__, getdel),
        "getdel_zweimal": client.getdel(f"{raum}:weg"),
        "incr": (type(client.incr(f"{raum}:zahl")).__name__, client.incr(f"{raum}:zahl")),
        "ttl_gesetzt": client.ttl(f"{raum}:hash") > 0,
        "ttl_ohne_frist": client.ttl(f"{raum}:wort"),
        "ttl_fehlt": client.ttl(f"{raum}:gibt-es-nicht"),
        "exists": client.exists(f"{raum}:wort"),
        "exists_fehlt": client.exists(f"{raum}:gibt-es-nicht"),
    }


def test_der_echte_client_entschluesselt() -> None:
    """Der Vertrag selbst: Antworten sind ``str``, nicht ``bytes``.

    ``redis.from_url`` **verbindet nicht** — der Aufruf baut nur den Pool
    und ist damit in jeder Umgebung gefahrlos. Gelesen wird, womit der
    Pool gebaut wurde.

    Bis zum 11.12.2026 stand hier die umgekehrte Zusicherung
    (``is not True``), und sie war richtig: der Client entschluesselte
    nicht, und jede Lesestelle musste das selbst wissen. Eine wusste es
    nicht. Faellt diese Zeile, ist sie die Stelle, an der das auffaellt —
    und dann gehoert der Client zurueckgedreht, nicht diese Zeile
    geloescht.
    """
    client = redis_client.get_redis_client()
    assert client.connection_pool.connection_kwargs.get("decode_responses") is True


def test_der_doppelgaenger_liest_denselben_vertrag(monkeypatch: pytest.MonkeyPatch) -> None:
    """Es gibt keinen zweiten Schalter.

    Die Mutationsprobe aus dem Auftrag vom 11.12.2026 in einer
    Zusicherung: wer den Doppelgaenger freundlicher stellen will, muss
    ``DECODE_RESPONSES`` drehen — und dreht damit die Produktion mit. Ein
    ``decode_responses``-Argument an ``redis_doppelgaenger`` wird
    **verworfen**, nicht durchgereicht.
    """
    normal = redis_doppelgaenger(server=redis_server())
    assert normal.connection_pool.connection_kwargs.get("decode_responses") is True

    # Jemand versucht, die Attrappe anders einzustellen als die Produktion.
    trotzdem = redis_doppelgaenger(server=redis_server(), decode_responses=False)
    assert trotzdem.connection_pool.connection_kwargs.get("decode_responses") is True

    # Und wer den Vertrag dreht, dreht beide.
    monkeypatch.setattr(redis_client, "DECODE_RESPONSES", False)
    mitgedreht = redis_doppelgaenger(server=redis_server())
    assert mitgedreht.connection_pool.connection_kwargs.get("decode_responses") is False


def test_der_doppelgaenger_antwortet_wie_ein_echtes_redis() -> None:
    """Derselbe Fragebogen an beide, und die Antworten muessen gleich sein.

    Das ist die Zusicherung, die der Eigenbau nie hatte: niemand hat ihn
    je gegen das Original gehalten. Ohne erreichbares Redis wird
    uebersprungen — in CI ist der Dienst ``redis:7-alpine`` immer da,
    lokal braucht es einen laufenden Server (RUNBOOK). Ein Sprung hier
    ist deshalb ein Hinweis fuer die Entwicklung, kein Loch in CI.
    """
    url = _redis_url()
    if url is None:
        pytest.skip("kein erreichbares Redis (lokal) — in CI laeuft der Dienst immer")

    echt = redis.from_url(url, socket_timeout=2, decode_responses=redis_client.DECODE_RESPONSES)
    attrappe = redis_doppelgaenger(server=redis_server())
    try:
        vom_echten = _antworten(echt, f"{PREFIX}:echt")
        vom_doppel = _antworten(attrappe, f"{PREFIX}:attrappe")
    finally:
        echt.delete(
            f"{PREFIX}:echt:zahl",
            f"{PREFIX}:echt:wort",
            f"{PREFIX}:echt:hash",
            f"{PREFIX}:echt:weg",
        )

    # Die Schluessel-Namen unterscheiden sich bewusst (eigener Raum je
    # Client), die **Antworten** duerfen es nicht.
    assert vom_doppel == vom_echten, (
        "Der Doppelgaenger antwortet anders als ein echtes Redis. Genau "
        "diese Abweichung hat die Anlage vom 28.11. bis zum 10.12.2026 "
        f"stillgelegt.\nEcht:     {vom_echten}\nAttrappe: {vom_doppel}"
    )
    # Und die eine Antwort, an der es damals haengte, ausdruecklich:
    assert vom_echten["hgetall_str_schluessel"] == "1765000000"


def test_ohne_redis_kommt_eine_echte_redis_ausnahme() -> None:
    """``server.connected = False`` muss ``redis.RedisError`` ergeben.

    Der Produktionscode faengt ueberall ``redis.RedisError``. Ein
    Doppelgaenger, der etwas anderes wirft, prueft den Fangzweig nicht —
    er prueft, dass der Test eine Ausnahme ausloesen kann.
    """
    server = redis_server()
    client = redis_doppelgaenger(server=server)
    client.set("da", "1")
    server.connected = False
    with pytest.raises(redis.RedisError):
        client.get("da")


# ---------------------------------------------------------------------------
# Der gemeinsame Umwandler
# ---------------------------------------------------------------------------
# Diese Zusicherungen standen bis zum 11.12.2026 in
# ``test_engine_abgleich.py`` und galten fuer ``engine_abgleich._zu_int``.
# ``entprellen`` hatte eine zweite Fassung mit eigenem Verhalten bei
# unlesbarem Inhalt. Beide sind durch ``redis_client.zu_int`` ersetzt,
# und die Zusicherungen stehen jetzt dort, wo der Umwandler wohnt
# (Paragraph 5.53).

#
# Der Typ-Stub von redis-py sagt je nach Fassung ``int`` oder
# ``Awaitable[Any] | Any`` — derselbe synchrone Client, zwei Signaturen. Die
# erste Fassung dieses Moduls hatte deshalb eine Typ-Zusicherung, die lokal
# **notwendig** und in CI **redundant** war; mypy meldet beides als Fehler.
# Lokal gruen, CI rot, ohne eine Zeile Unterschied — genau §5.80.
#
# ``zu_int`` nimmt ``object`` und entscheidet zur Laufzeit. Diese Tests
# halten die Laufzeit-Faelle fest, damit die Funktion nicht spaeter
# "vereinfacht" wird und dabei einen davon verliert.


@pytest.mark.parametrize(
    ("roh", "erwartet"),
    [
        (3, 3),
        ("3", 3),
        (b"3", 3),
        (0, 0),
        (True, 1),
    ],
)
def test_zu_int_deutet_alle_laufzeit_formen(roh: object, erwartet: int) -> None:
    """``int``, ``str`` und ``bytes`` — je nach ``decode_responses``."""
    assert redis_client.zu_int(roh) == erwartet


@pytest.mark.parametrize("roh", ["", "x", b"", b"x", None, object()])
def test_zu_int_faellt_auf_den_standard_zurueck(roh: object) -> None:
    """Unlesbares darf die Engine nicht anhalten.

    Ein Zaehlerstand, der sich nicht deuten laesst, wirkt wie "noch kein
    Versuch". Das ist die vorsichtige Richtung: ob gesendet wird, entscheidet
    ``darf_senden``, und die prueft zusaetzlich die Sperre.
    """
    assert redis_client.zu_int(roh) == 0


def test_zu_int_nimmt_einen_eigenen_standard() -> None:
    assert redis_client.zu_int("keine zahl", standard=7) == 7

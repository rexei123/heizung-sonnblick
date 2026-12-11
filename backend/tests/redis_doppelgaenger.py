"""Ein Redis-Doppelgaenger fuer die Tests, mit dem Vertrag der Produktion.

**Warum diese Datei existiert.** Bis zum 11.12.2026 baute sich jede
Testdatei ihre eigene Redis-Attrappe. Siebzehn Dateien, mindestens sechs
eigene Klassen — und jede traf die Frage „was gibt Redis eigentlich
zurueck" neu. Eine traf sie falsch: ``_FakeRedis.hgetall`` in
``test_sprint25_entprellen.py`` gab ``dict[str, str]`` zurueck, der echte
Client gab ``dict[bytes, bytes]``. Die Suite war gruen, waehrend die
Anlage vom 28.11. bis zum 10.12.2026 hausweit keinen Sollwert mehr
bekam. Zwoelf Tage, und der Test, der es haette finden muessen, hat
gemeldet, dass alles stimmt (CLAUDE.md Paragraph 5.55).

**Der Schutz ist nicht Sorgfalt, sondern die fehlende zweite Stelle.**
``decode_responses`` wird hier **nicht** gesetzt, sondern aus
``redis_client.DECODE_RESPONSES`` gelesen. Es gibt keinen Schalter, an
dem der Doppelgaenger freundlicher eingestellt werden koennte als die
Produktion — wer den Vertrag dreht, dreht beide zugleich.

**Und wer prueft, ob fakeredis selbst stimmt?** ``test_redis_vertrag.py``
stellt dieselben Fragen an den Doppelgaenger und an ein **echtes**
Redis (in CI immer vorhanden, lokal wenn ``REDIS_URL`` erreichbar ist)
und vergleicht die Antworten. Ein Doppelgaenger, der von der Produktion
abweicht, faellt dort auf.
"""

from __future__ import annotations

from typing import Any

import fakeredis

from heizung.services import redis_client


def redis_server() -> fakeredis.FakeServer:
    """Ein eigener Speicher, damit zwei Doppelgaenger sich nicht sehen.

    Zusaetzlich die Stelle, an der sich ein Redis-Ausfall nachstellen
    laesst: ``server.connected = False`` laesst jeden Aufruf mit
    ``redis.ConnectionError`` scheitern — einer echten
    ``redis.RedisError``, also genau der Ausnahme, die der Produktionscode
    faengt. Die Eigenbauten haben dafuer ein eigenes Flag gehalten und
    eine ``redis.RedisError`` von Hand geworfen; das ist eine Annahme
    darueber, **welche** Ausnahme kommt, und sie war nie geprueft.
    """
    return fakeredis.FakeServer()


def redis_doppelgaenger(**kwargs: Any) -> fakeredis.FakeRedis:
    """Ein leeres fakeredis mit dem Vertrag aus ``redis_client``.

    TTL, ``SETNX``, ``GETDEL``, ``HGETALL``, ``INCR`` und ``EXPIRE``
    verhalten sich wie beim echten Server; die Uhr laesst sich ueber
    ``server.connected`` bzw. die Zeitreise von fakeredis nicht stellen,
    weshalb Tests, die den Ablauf einer Frist brauchen, den Schluessel
    loeschen (so haben es die Eigenbauten auch gemacht).

    ``decode_responses`` wird bewusst **nicht** als Parameter angeboten.
    Wer es braucht, aendert den Vertrag — und damit die Produktion.
    """
    kwargs.pop("decode_responses", None)
    return fakeredis.FakeRedis(decode_responses=redis_client.DECODE_RESPONSES, **kwargs)


class ZaehlenderDoppelgaenger:
    """Ein Doppelgaenger, der mitzaehlt, welche Befehle ihn erreichen.

    **Was hier Instrumentierung ist und was nicht.** Das Verhalten kommt
    vollstaendig von fakeredis — diese Klasse beantwortet keinen Befehl
    selbst, sie reicht jeden durch. Gezaehlt wird nur, **dass** er kam.
    Das ist der Unterschied zu einem Eigenbau: ein Zaehler kann nicht
    freundlicher antworten als die Produktion, eine nachgebaute
    ``hgetall`` schon.

    Gebraucht wird der Zaehler fuer Zusicherungen der Form „bei Fenster 0
    wird Redis **gar nicht** angefasst". Die laesst sich nicht am
    Schluesselraum ablesen: ein Lesebefehl hinterlaesst dort nichts.

    :param befehle: welche Befehle gezaehlt werden. Vorgabe sind die
        Hash-Befehle, also die des Entprellens — die Nachbarn im selben
        Dispatch (``get``, ``set``, ``incr``, ``getdel``) sollen den
        Zaehler nicht bewegen, sonst sagt er nicht mehr, **wer** dort war.
    """

    HASH_BEFEHLE = ("hgetall", "hset", "hdel", "delete", "expire")

    def __init__(
        self,
        *,
        server: fakeredis.FakeServer | None = None,
        befehle: tuple[str, ...] = HASH_BEFEHLE,
    ) -> None:
        self._echt = redis_doppelgaenger(server=server or redis_server())
        self._befehle = befehle
        self.aufrufe = 0

    def __getattr__(self, name: str) -> Any:
        ziel = getattr(self._echt, name)
        if name not in self._befehle or not callable(ziel):
            return ziel

        def gezaehlt(*args: Any, **kwargs: Any) -> Any:
            self.aufrufe += 1
            return ziel(*args, **kwargs)

        return gezaehlt

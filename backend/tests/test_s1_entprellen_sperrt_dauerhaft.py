"""S1 vom 10.12.2026: das Entprellen sperrt dauerhaft.

**Der Befund.** Seit dem Ausrollen von Sprint 25 T1 (#441) hat die Engine
hausweit keinen Sollwert mehr gesendet. In ``downlink_per_device`` steht
bei **jedem** Tick derselbe Eintrag:

    status            "entprellt"
    gesendet_c        null
    hysteresis_reason "delta=4 | entprellt_gesammelt fenster=60s"

69 Geraete in 39 Zimmern weichen dadurch um mehr als 1 K vom Engine-Soll
ab; der juengste Engine-Befehl im Haus stammt vom 28.11.2026.

**Die Signatur steht im Text selbst.** ``entprellen.pruefe`` hat zwei
Zweige, die „gesammelt" sagen, und sie sind unterscheidbar:

* ``entprellt_gesammelt fenster=60s``             -- es gab **keinen** Merker
* ``entprellt_gesammelt alter=12s fenster=60s``   -- es gab einen

Auf Produktion steht in **jeder** Zeile die erste Form. Der Merker wird
also geschrieben und beim naechsten Tick **nicht wiedergefunden** — und
damit faengt das Fenster bei jedem Tick von vorn an und laeuft nie ab.

**Warum die Suite das nicht gesehen hat.** Der Doppelgaenger in
``test_sprint25_entprellen.py`` gibt ``dict[str, str]`` zurueck. Der echte
Client tut das nicht: ``redis_client.get_redis_client`` baut ihn **ohne**
``decode_responses``, und dann liefert ``hgetall`` ``dict[bytes, bytes]``.
``roh.get("seit")`` sucht einen ``str``-Schluessel in einem Wortschatz aus
``bytes`` und findet nie etwas. Das ist Paragraph 5.55 in Reinform: ein
gruener Lauf, der eine Lage geprueft hat, die es nicht gibt.

**Diese Datei nimmt dem Doppelgaenger die Hoeflichkeit.** ``FakeRedis``
hier antwortet in ``bytes``, wie der echte Client, und sie haelt eine
Lebensdauer. Die Abfolge ist die echte vom 05.12.2026, 20:00 Uhr,
Geraet 22 in Zimmer 104 -- vier Auswertungen in knapp drei Minuten,
zwei davon in derselben Minute (eine getaktet, eine durch ein Ereignis).

**Die Uhr wird gestellt, und zwar genau eine.** Das Modul rechnet mit
``time.time``; eine Abfolge ueber drei Minuten laesst sich nicht
abwarten. Gestellt wird deshalb dieselbe Uhr, aus der auch der
Doppelgaenger seine Lebensdauer rechnet -- nicht zwei (Paragraph 5.59).
"""

from __future__ import annotations

import pytest
import redis

from heizung.services import entprellen, redis_client

#: Geraet 22 aus Zimmer 104, Zone 211. Gross geschrieben wie in der
#: Datenbank -- ``entprellen`` kleinschreibt den Schluessel nicht, und der
#: Test soll den Schluessel bilden, den der Betrieb bildet.
DEV_EUI = "70B3D52DD3034DE4"

#: Das Fenster aus der Konfiguration (``SOLLWERT_ENTPRELL_S``, Vorgabe 60).
FENSTER_S = 60

#: Die Zeitpunkte aus dem Trace vom 05.12.2026, als Sekunden seit 20:00:00.
#: 20:00:59 (Takt), 20:01:01 (Ereignis), 20:02:59 (Takt), 20:03:53 (Takt).
#: Zwischen dem ersten und dem dritten liegen 120 Sekunden -- das Fenster
#: ist dort doppelt abgelaufen.
ABFOLGE_S = (59, 61, 179, 233)


class Uhr:
    """Eine gestellte Uhr. Der Dienst und der Doppelgaenger lesen dieselbe."""

    def __init__(self, start: int = 1_765_000_000) -> None:
        self.jetzt = float(start)

    def __call__(self) -> float:
        return self.jetzt

    def auf(self, sekunden: int, *, bezug: float | None = None) -> None:
        self.jetzt = (bezug if bezug is not None else self.jetzt) + sekunden


class FakeRedis:
    """Redis, wie ``redis.from_url`` ihn ohne ``decode_responses`` liefert.

    **Alles kommt als ``bytes`` zurueck, Schluessel wie Werte.** Genau das
    ist der Unterschied zum Doppelgaenger in
    ``test_sprint25_entprellen.py``, und genau daran ist der Fehler
    vorbeigelaufen.

    Die Lebensdauer wird gefuehrt, weil die Abfolge ueber drei Minuten
    geht und der Merker 900 Sekunden haelt: ohne sie liesse sich nicht
    unterscheiden, ob der Merker abgelaufen oder nicht gefunden wurde --
    und das sind zwei verschiedene Fehler.
    """

    def __init__(self, uhr: Uhr, *, kaputt: bool = False) -> None:
        self.uhr = uhr
        self.kaputt = kaputt
        self.hashes: dict[bytes, dict[bytes, bytes]] = {}
        self.ablauf: dict[bytes, float] = {}

    # --- Hilfen ---------------------------------------------------------
    @staticmethod
    def _b(wert: object) -> bytes:
        return wert if isinstance(wert, bytes) else str(wert).encode()

    def _pruefe(self) -> None:
        if self.kaputt:
            raise redis.RedisError("Doppelgaenger: Redis nicht erreichbar")

    def _aufraeumen(self) -> None:
        faellig = [k for k, bis in self.ablauf.items() if bis <= self.uhr.jetzt]
        for k in faellig:
            self.hashes.pop(k, None)
            self.ablauf.pop(k, None)

    # --- Was ``entprellen`` benutzt --------------------------------------
    def hgetall(self, key: str) -> dict[bytes, bytes]:
        self._pruefe()
        self._aufraeumen()
        return dict(self.hashes.get(self._b(key), {}))

    def hset(self, key: str, *, mapping: dict[str, str]) -> int:
        self._pruefe()
        self._aufraeumen()
        ziel = self.hashes.setdefault(self._b(key), {})
        for feld, wert in mapping.items():
            ziel[self._b(feld)] = self._b(wert)
        return len(mapping)

    def expire(self, key: str, sekunden: int) -> bool:
        self._pruefe()
        self.ablauf[self._b(key)] = self.uhr.jetzt + sekunden
        return True

    def delete(self, key: str) -> int:
        self._pruefe()
        da = self._b(key) in self.hashes
        self.hashes.pop(self._b(key), None)
        self.ablauf.pop(self._b(key), None)
        return int(da)


@pytest.fixture
def uhr(monkeypatch: pytest.MonkeyPatch) -> Uhr:
    u = Uhr()
    monkeypatch.setattr(entprellen.time, "time", u)
    return u


@pytest.fixture
def fake(uhr: Uhr, monkeypatch: pytest.MonkeyPatch) -> FakeRedis:
    f = FakeRedis(uhr)
    monkeypatch.setattr(redis_client, "get_redis_client", lambda: f)
    monkeypatch.setattr(entprellen.redis_client, "get_redis_client", lambda: f)
    return f


def test_der_echte_client_entschluesselt_nicht() -> None:
    """Die Zusicherung, auf der dieser ganze Test steht.

    ``redis.from_url`` **verbindet nicht** -- der Aufruf baut nur den Pool
    und ist damit in jeder Umgebung gefahrlos. Gelesen wird, womit der Pool
    gebaut wurde: ohne ``decode_responses`` antwortet der Client in
    ``bytes``, und nur deshalb ist der Doppelgaenger oben der richtige.

    Faellt diese Zusicherung (weil jemand ``decode_responses=True``
    ergaenzt), ist dieser Test die Stelle, an der das auffaellt -- und dann
    gehoert der Doppelgaenger umgestellt, nicht diese Zeile geloescht.
    """
    client = redis.from_url("redis://127.0.0.1:6379/0", socket_timeout=2)
    assert client.connection_pool.connection_kwargs.get("decode_responses") is not True


def test_die_echte_abfolge_sendet_irgendwann(uhr: Uhr, fake: FakeRedis) -> None:
    """**Die Reproduktion.** Vier Auswertungen, drei Minuten, kein Senden.

    Auf dem Stand vom 10.12.2026 ist dieser Test rot: jede der vier
    Antworten sagt „gesammelt". Das Fenster ist 60 Sekunden, zwischen der
    ersten und der dritten Auswertung liegen 120 -- es **muss** sich
    oeffnen.
    """
    start = uhr.jetzt
    urteile = []
    for versatz in ABFOLGE_S:
        uhr.auf(versatz, bezug=start)
        urteile.append(entprellen.pruefe(DEV_EUI, 19, fenster_s=FENSTER_S))

    gesendet = [u for u in urteile if u.senden]
    assert gesendet, (
        "Vier Auswertungen ueber 174 Sekunden bei einem Fenster von 60 "
        "Sekunden, und kein einziges Senden. Genau das steht seit dem "
        f"28.11.2026 auf Produktion. Gruende: {[u.grund for u in urteile]}"
    )


def test_der_merker_wird_wiedergefunden(uhr: Uhr, fake: FakeRedis) -> None:
    """Die Signatur aus dem Trace, als eigene Zusicherung.

    Der zweite Aufruf innerhalb des Fensters **muss** den Merker des
    ersten finden und sein Alter nennen. Tut er das nicht, steht in der
    Begruendung die Form ohne ``alter=`` -- und die ist auf Produktion in
    jeder Zeile zu lesen.
    """
    start = uhr.jetzt
    erst = entprellen.pruefe(DEV_EUI, 19, fenster_s=FENSTER_S)
    assert erst.senden is False
    assert erst.alter_s == 0

    uhr.auf(12, bezug=start)
    zweit = entprellen.pruefe(DEV_EUI, 19, fenster_s=FENSTER_S)
    assert zweit.senden is False
    assert zweit.alter_s == 12, (
        f"Der Merker des ersten Aufrufs wurde nicht wiedergefunden. Begruendung: {zweit.grund!r}"
    )
    assert "alter=" in zweit.grund


def test_viele_auswertungen_im_fenster_ergeben_genau_ein_senden(uhr: Uhr, fake: FakeRedis) -> None:
    """Mutationsprobe zur Wirkung: **ein** Senden, nicht keines und nicht vier.

    Zwanzig Auswertungen in neunzig Sekunden -- so dicht, wie Takt und
    Ereignisse zusammen es im Betrieb erzeugen. Genau eine davon darf
    senden: die erste nach Ablauf des Fensters.
    """
    start = uhr.jetzt
    urteile = []
    for versatz in range(0, 95, 5):
        uhr.auf(versatz, bezug=start)
        urteile.append(entprellen.pruefe(DEV_EUI, 19, fenster_s=FENSTER_S))

    assert sum(1 for u in urteile if u.senden) == 1, [u.grund for u in urteile]
    # Und zwar beim ersten Aufruf **nach** 60 Sekunden, nicht spaeter.
    erster = next(i for i, u in enumerate(urteile) if u.senden)
    assert ABFOLGE_GRENZE <= erster * 5 < ABFOLGE_GRENZE + 10


ABFOLGE_GRENZE = 60


def test_der_letzte_wert_im_fenster_geht_hinaus(uhr: Uhr, fake: FakeRedis) -> None:
    """Aendert sich der Wunsch im Fenster, zaehlt der Wert beim Senden.

    ``pruefe`` gibt den Wert nicht zurueck -- gesendet wird, was der Tick
    **jetzt** will (Modulkopf). Geprueft wird deshalb die Wirkung: nach
    Ablauf sagt die Antwort „senden", und der Merker ist weg, damit der
    naechste Wechsel wieder sammelt.
    """
    start = uhr.jetzt
    entprellen.pruefe(DEV_EUI, 20, fenster_s=FENSTER_S)
    uhr.auf(30, bezug=start)
    entprellen.pruefe(DEV_EUI, 25, fenster_s=FENSTER_S)
    uhr.auf(61, bezug=start)
    letzt = entprellen.pruefe(DEV_EUI, 19, fenster_s=FENSTER_S)

    assert letzt.senden is True
    assert fake.hashes == {}, "Nach dem Senden darf kein Merker stehen bleiben."


def test_ohne_redis_wird_gesendet(uhr: Uhr, monkeypatch: pytest.MonkeyPatch) -> None:
    """Paragraph 0 S5 bleibt unberuehrt: Stoerung heisst senden."""
    kaputt = FakeRedis(uhr, kaputt=True)
    monkeypatch.setattr(entprellen.redis_client, "get_redis_client", lambda: kaputt)
    urteil = entprellen.pruefe(DEV_EUI, 19, fenster_s=FENSTER_S)
    assert urteil.senden is True
    assert urteil.grund == "entprellen_ohne_redis"

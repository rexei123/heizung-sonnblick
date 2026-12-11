"""Das Werkzeug fuer den Betriebsmodus (11.12.2026).

Geprueft wird das, was an produktiver Hardware weh tut:

* Der **Probelauf ist die Vorgabe** -- ohne ``--ausfuehren`` geht nichts
  hinaus. Das ist die wichtigste Zusicherung dieser Datei: ein Werkzeug,
  das beim ersten Tippfehler funkt, ist das falsche Werkzeug (S4).
* ``abfragen`` schickt ``0x18``, ``stellen`` schickt ``0x0D01`` -- und
  zwar genau diese Bytes, als Literal, nicht als Aufruf derselben
  Funktion, die sie baut.
* Ein Fehler an **einem** Geraet beendet den Lauf nicht; alle Geraete
  werden berichtet, der Rueckgabewert sagt es.

Kein Event-Loop im Test: gerufen wird ``_verteile`` und nicht ``main``
(Paragraph 5.14 -- ``asyncio.run`` in einer pytest-Sitzung laesst eine
Verbindung an einem toten Loop zurueck, und der Schaden erscheint in
einer anderen Datei).

Keine Datenbank: ``geraete_ziele.lade_ziele`` wird ersetzt. Die
Zielauswahl hat ihre eigenen Tests, und dieses Modul trifft keine
Auswahl -- es reiht, staffelt und berichtet.
"""

from __future__ import annotations

import argparse
from typing import Any

import pytest

from heizung.scripts import betriebsmodus
from heizung.services.geraete_ziele import Ausnahme, Zielgeraet


def _ziel(nummer: str, eui: str, fw: str | None = "3.4") -> Zielgeraet:
    return Zielgeraet(
        device_id=int(nummer),
        dev_eui=eui,
        label=nummer,
        firmware_version=fw,
        heating_zone_id=1,
        zone_name="Kinderzimmer",
        room_number=nummer,
    )


ZIELE = [_ziel("215", "70b3d52dd30333d1"), _ziel("306", "70b3d52dd3033154")]


@pytest.fixture
def gesendet(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, str]]:
    """Faengt jeden Funkbefehl ab. Leer zu bleiben ist ein gueltiges Ergebnis."""
    aufrufe: list[tuple[str, str]] = []

    async def _lade(_session: Any, *, nur: Any = None) -> tuple[list[Zielgeraet], list[Ausnahme]]:
        return list(ZIELE), [Ausnahme(dev_eui="aa", label="027", grund="nur messen")]

    async def _get(dev_eui: str) -> str:
        aufrufe.append(("0x18", dev_eui))
        return "topic"

    async def _set(dev_eui: str, modus: int) -> str:
        aufrufe.append((f"0x0D{modus:02X}", dev_eui))
        return "topic"

    async def _keine_pause(_s: float) -> None:
        return None

    monkeypatch.setattr(betriebsmodus.geraete_ziele, "lade_ziele", _lade)
    monkeypatch.setattr(betriebsmodus.downlink_adapter, "get_operational_mode", _get)
    monkeypatch.setattr(betriebsmodus.downlink_adapter, "set_operational_mode", _set)
    monkeypatch.setattr(betriebsmodus.asyncio, "sleep", _keine_pause)
    return aufrufe


def _args(befehl: str, *, ausfuehren: bool = False) -> argparse.Namespace:
    return argparse.Namespace(befehl=befehl, nur=[], ausfuehren=ausfuehren, pause=0.0)


def test_ohne_ausfuehren_geht_nichts_hinaus(
    gesendet: list[tuple[str, str]], capsys: pytest.CaptureFixture[str]
) -> None:
    """**Die wichtigste Zusicherung dieser Datei.**

    Der Probelauf nennt die Nutzlast und die Geraete, und er nennt die
    Ausnahmen mit Grund -- wer einen Hardware-Lauf startet, zaehlt die
    Geraete, und eine zu kurze Liste muss ihren Grund mitbringen.
    """
    assert betriebsmodus._verteile(_args("abfragen")) == 0
    assert gesendet == []

    ausgabe = capsys.readouterr().out
    assert "PROBELAUF" in ausgabe
    assert "18" in ausgabe
    assert "70b3d52dd30333d1" in ausgabe
    assert "nur messen" in ausgabe


def test_abfragen_schickt_0x18_an_jedes_ziel(gesendet: list[tuple[str, str]]) -> None:
    assert betriebsmodus._verteile(_args("abfragen", ausfuehren=True)) == 0
    assert gesendet == [
        ("0x18", "70b3d52dd30333d1"),
        ("0x18", "70b3d52dd3033154"),
    ]


def test_stellen_schickt_0x0d01_und_nichts_anderes(gesendet: list[tuple[str, str]]) -> None:
    """``0x0D01``, nicht ``0x0D00``.

    Das Werkzeug nimmt den Modus bewusst nicht von der Kommandozeile: ein
    ``--modus 0`` waere die Moeglichkeit, mit einem Tippfehler genau den
    Handbetrieb herzustellen, den dieser Eingriff beheben soll.
    """
    assert betriebsmodus._verteile(_args("stellen", ausfuehren=True)) == 0
    assert {befehl for befehl, _ in gesendet} == {"0x0D01"}
    assert len(gesendet) == 2


def test_ein_fehlschlag_beendet_den_lauf_nicht(
    gesendet: list[tuple[str, str]],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Das erste Geraet scheitert, das zweite wird trotzdem beschickt.

    Ein Abbruch waere die schlechtere Haelfte: ein halb gelaufener Lauf,
    dessen Grenze niemand kennt. Der Rueckgabewert 1 sagt, dass etwas
    schieflief, und der Bericht sagt, was.
    """

    async def _get(dev_eui: str) -> str:
        if dev_eui.endswith("33d1"):
            raise OSError("MQTT weg")
        gesendet.append(("0x18", dev_eui))
        return "topic"

    monkeypatch.setattr(betriebsmodus.downlink_adapter, "get_operational_mode", _get)

    assert betriebsmodus._verteile(_args("abfragen", ausfuehren=True)) == 1
    assert gesendet == [("0x18", "70b3d52dd3033154")]
    assert "MQTT weg" in capsys.readouterr().err


def test_ohne_ziele_wird_nicht_gesendet(
    monkeypatch: pytest.MonkeyPatch, gesendet: list[tuple[str, str]]
) -> None:
    """Leere Auswahl ist ein Fehler, nicht ein erfolgreicher Lauf ohne Wirkung.

    Sonst meldet ein ``--nur`` mit Tippfehler „fertig", und niemand merkt,
    dass kein Geraet gemeint war (Paragraph 5.55).
    """

    async def _leer(_session: Any, *, nur: Any = None) -> tuple[list[Zielgeraet], list[Ausnahme]]:
        return [], []

    monkeypatch.setattr(betriebsmodus.geraete_ziele, "lade_ziele", _leer)

    assert betriebsmodus._verteile(_args("abfragen", ausfuehren=True)) == 1
    assert gesendet == []

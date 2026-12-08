"""Regel 2: Gaeste drehen tagsueber runter.

Dieselbe Rechnung wie Regel 1, die andere Richtung — und eine andere
Bedeutung. Wer runterdreht, friert nicht; er hat es zu warm. Das ist
kein Komfortproblem, sondern Energie, die ohne Nutzen ins Zimmer geht:
deshalb ``SPAREN`` und nicht ``KOMFORT``.

**Warum das eine eigene Regel ist und nicht das Vorzeichen von Regel 1.**
Die Oberflaeche gruppiert nach Wirkung, und die Tipps-Kachel nimmt nach
Spezifikation „Gast-Komfort **oder** grosser Spareffekt" auf. Als
Vorzeichen derselben Regel waere die Einordnung nicht moeglich — eine
Regel hat eine Kategorie.
"""

from __future__ import annotations

from heizung.auffaelligkeiten.basis import Befund, Kategorie, Regel, Umfang
from heizung.auffaelligkeiten.datenlage import Datenlage
from heizung.auffaelligkeiten.regeln import _drehungen

SCHLUESSEL = "tags_runter"

LESART = _drehungen.Lesart(
    schluessel=SCHLUESSEL,
    titel="Gaeste drehen tagsueber runter",
    kategorie=Kategorie.SPAREN,
    richtung=_drehungen.runter,
    gegen=_drehungen.hoch,
    tageszeit=_drehungen.am_tag,
    wann="tagsueber",
    wie="heruntergedreht",
    ziel="Komfort-Sollwert",
    vorzeichen=-1,
)


def pruefe(lage: Datenlage) -> list[Befund]:
    return _drehungen.befunde(lage, LESART)


REGEL = Regel(
    schluessel=SCHLUESSEL,
    nummer=2,
    titel=LESART.titel,
    kategorie=Kategorie.SPAREN,
    umfang=Umfang.GRUPPE,
    pruefe=pruefe,
)

"""Regel 3: Gaeste drehen nachts runter.

Dieselbe Rechnung, aber im **Nachtabsenkungsfenster** des Zimmers — und
damit eine Aussage ueber die Absenkung und nicht ueber den
Komfort-Sollwert: wer nachts noch von Hand herunterdreht, dem ist die
Absenkung zu zaghaft.

**Das Nachtfenster kommt je Zimmer aus der Kette** Zimmer > Raumtyp >
hausweit (``rule_config.night_start`` / ``night_end``), dieselbe Kette,
die die Steuerung zieht (``heizung.uhrzeit.ist_in_nachtfenster``). Eine
feste Uhrzeit hier waere ein zweites Nachtfenster, und sobald jemand das
erste verstellt, meldete diese Regel Drehungen als „nachts", die die
Steuerung als Tag behandelt hat.

**Zimmer mit Tagesplan zaehlen hier nicht.** Dort liest die Steuerung das
Nachtfenster nicht mehr (``rules/engine``), eine Einteilung in Tag und
Nacht waere also geraten. Diese Drehungen fallen weder in Regel 1 noch in
Regel 3 — sichtbar bleiben sie im Unterreiter „Vergleich".

**Kein Wertepaar.** Der Absenkwert steht in ``rule_config.t_night`` und
damit in einer Kette, die diese Regel nicht laedt; sie nennt das Ziel und
laesst ``alt -> neu`` leer, statt eine Zahl zu erfinden
(``_drehungen.soll_der_gruppe``).
"""

from __future__ import annotations

from heizung.auffaelligkeiten.basis import Befund, Kategorie, Regel, Umfang
from heizung.auffaelligkeiten.datenlage import Datenlage
from heizung.auffaelligkeiten.regeln import _drehungen

SCHLUESSEL = "nachts_runter"

LESART = _drehungen.Lesart(
    schluessel=SCHLUESSEL,
    titel="Gaeste drehen nachts runter",
    kategorie=Kategorie.SPAREN,
    richtung=_drehungen.runter,
    gegen=_drehungen.hoch,
    tageszeit=_drehungen.in_der_nacht,
    wann="im Nachtfenster",
    wie="heruntergedreht",
    ziel="Nachtabsenkung",
    vorzeichen=-1,
    nachts=True,
)


def pruefe(lage: Datenlage) -> list[Befund]:
    return _drehungen.befunde(lage, LESART)


REGEL = Regel(
    schluessel=SCHLUESSEL,
    nummer=3,
    titel=LESART.titel,
    kategorie=Kategorie.SPAREN,
    umfang=Umfang.GRUPPE,
    pruefe=pruefe,
)

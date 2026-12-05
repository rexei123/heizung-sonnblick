"""Regel 1: Gaeste drehen tagsueber hoch.

Die haeufigste Auskunft, die eine Heizung ueber sich selbst gibt: wenn in
einem Raumtyp viele Gaeste am Rad drehen, und zwar **nach oben**, ist der
Sollwert dieses Raumtyps zu niedrig. Der Vorschlag ist deshalb kein
„pruefen", sondern eine Zahl — das alte Soll plus das Mass, um das die
Gaeste im Median hochgedreht haben.

**Warum der Median und nicht der Mittelwert.** Ein Gast, der von 21 auf
30 dreht, weil er friert und das Rad bis zum Anschlag aufzieht, zieht
einen Mittelwert um Grade. Der Median sagt, was die Mitte der Gaeste
gewollt hat — und das ist die Zahl, die man einstellen will.

**Warum gegen das damalige Soll und nicht gegen den Raumtyp-Wert.** Eine
Drehung von 18 auf 20 waere gegen den Raumtyp-Wert (22) ein „runter",
obwohl der Gast geheizt hat (``services/uebersteuerungen``).

Die Rechnung steht in ``_drehungen``, weil die Regeln 2 und 3 dieselbe
sind — mit anderer Richtung und anderer Tageszeit.
"""

from __future__ import annotations

from heizung.auffaelligkeiten.basis import Befund, Kategorie, Regel, Umfang
from heizung.auffaelligkeiten.datenlage import Datenlage
from heizung.auffaelligkeiten.regeln import _drehungen

SCHLUESSEL = "tags_hoch"

LESART = _drehungen.Lesart(
    schluessel=SCHLUESSEL,
    titel="Gaeste drehen tagsueber hoch",
    kategorie=Kategorie.KOMFORT,
    richtung=_drehungen.hoch,
    gegen=_drehungen.runter,
    tageszeit=_drehungen.am_tag,
    wann="tagsueber",
    wie="hochgedreht",
    ziel="Komfort-Sollwert",
    vorzeichen=1,
)


def pruefe(lage: Datenlage) -> list[Befund]:
    return _drehungen.befunde(lage, LESART)


REGEL = Regel(
    schluessel=SCHLUESSEL,
    nummer=1,
    titel=LESART.titel,
    kategorie=Kategorie.KOMFORT,
    umfang=Umfang.GRUPPE,
    pruefe=pruefe,
)

"""Bausteine der Regel-Registry (Spezifikation C, 05.12.2026).

Eine Datei je Regel, und jede Regel ist eine **reine Funktion** auf der
``Datenlage``: sie bekommt die ausgewerteten Daten des Fensters und gibt
Befunde zurueck. Keine Abfrage, keine Zeit, kein Zufall.

Das ist die wichtigste Entscheidung dieses Teils, und sie hat drei
Gruende:

* **Pruefbar ohne Datenbank.** Zwanzig Regeln mit je einer Datenbank-
  Vorbereitung waeren zwanzig langsame Tests, die alle dasselbe Laden
  pruefen. So prueft **ein** Test das Laden und zwanzig pruefen die
  Aussagen — mit einer Mutationsprobe je Regel, wie der Auftrag verlangt.
* **Eine Abfragelast.** Die Datenlage wird einmal geladen, nicht je
  Regel. Zwanzig Regeln mit eigenen Abfragen waeren zwanzig Durchlaeufe
  durch ``sensor_reading``.
* **Spaetere Wetter-Regeln sind eine Datei.** Die Spezifikation verlangt
  das ausdruecklich („Regel-Registry, spaeter Wetter-Regeln leicht
  ergaenzbar").

Was eine Regel **nicht** tut
----------------------------

Sie entscheidet nicht, ob ihr Befund gross genug ist (der Mengen-Filter
steht in ``dienst``), nicht, ob er weggeklickt wurde, und nicht, ob er in
die Tipps-Kachel gehoert. Eine Regel sagt **einen** Satz: hier ist etwas,
so gross ist es, das ist der Vorschlag.
"""

from __future__ import annotations

import enum
from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import Decimal
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from heizung.auffaelligkeiten.datenlage import Datenlage


class Kategorie(enum.StrEnum):
    """Worauf eine Regel zielt — die Oberflaeche gruppiert danach.

    Die Spezifikation braucht die Unterscheidung fuer die Tipps-Kachel:
    „wichtig" ist, was auf **Gast-Komfort** oder einen **grossen
    Spareffekt** wirkt. ``TECHNIK`` ist beides nicht — ein verstopfter
    Heizkoerper gehoert in die Liste, aber nicht in eine Kachel, die drei
    Tipps zeigt.
    """

    KOMFORT = "komfort"
    SPAREN = "sparen"
    TECHNIK = "technik"


class Umfang(enum.StrEnum):
    """Worauf sich ein Befund bezieht.

    Der Mengen-Filter („mindestens fuenf Zimmer oder 20 Prozent einer
    Gruppe") gilt **nicht** fuer Einzelzimmer-Regeln; der Umfang sagt
    ``dienst``, welcher Filter zutrifft.
    """

    #: Eine Gruppe (Etage, Himmelsrichtung, Raumtyp).
    GRUPPE = "gruppe"
    #: Ein einzelnes Zimmer — kein Mengen-Filter.
    ZIMMER = "zimmer"
    #: Ein einzelnes Geraet — kein Mengen-Filter.
    GERAET = "geraet"
    #: Das **ganze Haus** — kein Mengen-Filter, weil es keinen Nenner
    #: gibt. Die Schranke der Spezifikation fragt „wie viele Zimmer" oder
    #: „welcher Anteil einer Gruppe"; eine Aussage ueber den Heizbedarf
    #: des Hauses an einzelnen Tagen (Regel 20) hat weder das eine noch
    #: das andere. Ohne diesen Umfang waere sie dauerhaft stumm: ihr
    #: ``zimmer`` ist 0, ihr ``anteil_pct`` ``None``, und damit faellt sie
    #: durch beide Zweige der Schranke (Paragraph 5.79 — ein Melder, der
    #: nie meldet, ist schlimmer als keiner).
    HAUS = "haus"


@dataclass(frozen=True, slots=True)
class Vorschlag:
    """Was zu tun waere, als Ziel und als Wertepaar.

    Die Spezifikation verlangt „Ziel + alt -> neu" und einen Knopf
    „Einstellung oeffnen". Die Werte sind ``Decimal`` oder ``None``: eine
    Regel, die nur „pruefen" sagt (etwa ein verstopfter Heizkoerper), hat
    kein neues Soll — und erfindet auch keines.
    """

    #: Was der Mensch tun soll, in einem Satz.
    text: str
    #: Wohin der Knopf fuehrt. ``None`` heisst: es gibt keine
    #: Einstellung dafuer, der Vorschlag ist ein Handgriff im Haus.
    ziel: str | None = None
    alt: Decimal | None = None
    neu: Decimal | None = None


@dataclass(frozen=True, slots=True)
class Befund:
    """Eine Auffaelligkeit, wie eine Regel sie meldet.

    ``schluessel`` ist die Kennung des **Falls**, nicht der Regel: er
    enthaelt die Gruppe oder das Zimmer. Das Wegklicken haengt daran —
    „Etage 2 dreht hoch" weggeklickt, „Etage 3 dreht hoch" nicht.
    """

    regel: str
    schluessel: str
    titel: str
    #: Was gemessen wurde, in einem Satz mit Zahlen.
    befund: str
    vorschlag: Vorschlag
    kategorie: Kategorie
    umfang: Umfang
    #: Wie viele Zimmer betroffen sind — der Zaehler des Mengen-Filters
    #: und der Vergleichswert beim Wiederkommen.
    zimmer: int
    #: Die Grundmenge, auf die sich ``zimmer`` bezieht. ``None`` bei
    #: Einzelzimmer- und Geraete-Befunden.
    zimmer_gesamt: int | None = None
    #: Der Anteil in Prozentpunkten — zweiter Vergleichswert beim
    #: Wiederkommen. ``None``, wenn die Regel keinen Anteil kennt.
    anteil_pct: int | None = None
    #: Seit wie vielen Tagen in Folge der Fall besteht. Das Gate der
    #: Tipps-Kachel (mindestens drei). ``None`` heisst „nicht ermittelt".
    tage_in_folge: int | None = None
    #: Zimmer, Zonen oder Geraete zum Nachsehen — die Oberflaeche macht
    #: daraus Links.
    betroffene: tuple[str, ...] = ()
    #: Zahlen, auf die sich der Befund stuetzt. Gehen beim Wegklicken in
    #: den Audit-Eintrag, damit spaeter nachvollziehbar ist, **was**
    #: jemand weggeklickt hat.
    zahlen: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class Regel:
    """Eine Regel der Registry.

    ``pruefe`` ist absichtlich eine gewoehnliche Funktion und keine
    Methode einer Klasse: es gibt keinen Zustand, den eine Regel zwischen
    zwei Laeufen behalten darf.
    """

    schluessel: str
    nummer: int
    titel: str
    kategorie: Kategorie
    umfang: Umfang
    pruefe: Callable[[Datenlage], list[Befund]]
    #: ``True`` heisst: die Regel urteilt erst, wenn genug Wetterdaten
    #: vorliegen (``wetter_min_tage``). Bis dahin steht in der
    #: Oberflaeche „sammelt Daten" — und **nicht** „alles in Ordnung"
    #: (Paragraph 5.79: ein Melder, der nichts gesehen hat, darf nicht
    #: gruen melden).
    braucht_wetter: bool = False


__all__ = [
    "Befund",
    "Kategorie",
    "Regel",
    "Umfang",
    "Vorschlag",
]

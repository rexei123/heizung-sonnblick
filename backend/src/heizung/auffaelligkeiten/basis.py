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


class ZielArt(enum.StrEnum):
    """Wohin der Knopf „Einstellung oeffnen" fuehrt — **maschinenlesbar**.

    ``Vorschlag.ziel`` ist ein Satzteil fuer Menschen („Komfort-Sollwert
    (Doppelzimmer)"). Daraus einen Pfad zu raten hiesse, diesen Text zu
    zergliedern — und beim ersten Umformulieren fuehrt der Knopf ins
    Leere, ohne dass ein Test es merkt. Dieselbe Klasse Fehler wie
    Paragraph 5.64: ein Unterscheidungsmerkmal gehoert als eigenes Feld
    in die Antwort, nicht in einen Text, den die Oberflaeche zerlegt.

    Welcher Wert auf welche Seite zeigt, entscheidet die Oberflaeche an
    **einer** Stelle (``lib/analyse/ziel.ts``). Das Backend kennt keine
    Pfade: ein Pfad ist eine Eigenschaft der Oberflaeche, und zwei
    Wahrheiten darueber waeren der Fehler aus Paragraph 5.53.
    """

    #: Ein einzelnes Zimmer, ``ziel_id`` ist seine ``room_id``.
    ZIMMER = "zimmer"
    #: Ein einzelnes Geraet, ``ziel_id`` ist seine ``device_id``.
    GERAET = "geraet"
    #: Die Geraeteliste — mehrere Geraete, keines davon das eine.
    GERAETE = "geraete"
    #: Die Raumtypen mit ihren Komfort-, Betriebs- und Absenkwerten.
    RAUMTYPEN = "raumtypen"
    #: Die hausweiten **Zeiten**: Nachtfenster und Vorheizdauer.
    ZEITEN = "zeiten"
    #: Die hausweiten **Temperaturen**.
    TEMPERATUREN = "temperaturen"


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
    #: Wohin der Knopf fuehrt, **in der Sprache der Oberflaeche**.
    #: ``None`` heisst: es gibt keine Einstellung dafuer, der Vorschlag
    #: ist ein Handgriff im Haus.
    ziel: str | None = None
    alt: Decimal | None = None
    neu: Decimal | None = None
    #: Welche Seite der Knopf oeffnet. ``None`` heisst: **kein Knopf**.
    #: Das ist kein Versehen, sondern die ehrliche Antwort fuer die
    #: Vorschlaege, die keine Einstellung meinen — Heizkurve am Kessel,
    #: Vorlauf eines Strangs, ein Blick ins Diagramm. Ein Knopf, der auf
    #: eine Seite fuehrt, auf der nichts von der Sache steht, ist
    #: schlimmer als keiner (Paragraph 5.79).
    ziel_art: ZielArt | None = None
    #: Die Kennung zu ``ziel_art``, wo sie eine braucht.
    ziel_id: int | None = None

    def __post_init__(self) -> None:
        """Die Marke und die Kennung muessen zueinander passen.

        ``ZIMMER`` und ``GERAET`` zeigen auf **eines** und brauchen seine
        Kennung; die uebrigen Marken zeigen auf eine Seite, die alles
        zeigt, und duerfen keine haben. Beides falsch zu haben ist
        moeglich und sieht harmlos aus: eine Kennung zu vergessen ergibt
        in der Oberflaeche ``/zimmer/undefined``, eine zu viel eine
        Zusicherung, die keine Seite liest (Paragraph 5.77).

        Geprueft wird hier und nicht in einem Test je Regel, weil die
        Bedingung fuer **alle** gilt und eine neue Regel sie sonst
        stillschweigend verletzt. Der Preis ist gering: eine Regel, die
        wirft, faellt in ``dienst._befunde_der_regel`` auf und meldet die
        Zeile im Protokoll — eine stumme Regel ist besser als ein Knopf,
        der ins Leere fuehrt (Paragraph 5.79).
        """
        braucht_kennung = self.ziel_art in {ZielArt.ZIMMER, ZielArt.GERAET}
        if braucht_kennung and self.ziel_id is None:
            raise ValueError(f"ziel_art={self.ziel_art} ohne ziel_id")
        if not braucht_kennung and self.ziel_id is not None:
            raise ValueError(f"ziel_id={self.ziel_id} ohne passende ziel_art")


@dataclass(frozen=True, slots=True)
class Posten:
    """Ein Zimmer (oder Geraet) **innerhalb** einer gebuendelten Karte.

    Sieben Regeln melden einen Fall je Zimmer. Am 09.12.2026 waren das
    auf dem Produktivstand 84 von 93 Karten — und 84 Karten, die
    denselben Satz mit anderer Nummer tragen, sind keine Liste mehr,
    sondern eine Wand. Der Dienst fasst sie deshalb zu **einer** Karte
    je Regel zusammen; was vom einzelnen Zimmer bleibt, steht hier.

    **Die Zahlen bleiben je Zimmer.** Ein Posten ist keine Zeile ohne
    Inhalt: ``zahlen`` sind genau die Zahlen, die der Befund dieses
    Zimmers getragen hat. Eine Karte, die nur „23 Zimmer" sagt, waere
    kuerzer und wertlos — der Betreiber will wissen, welches Zimmer wie
    weit offen stand.

    ``schwere`` ist die Zahl, nach der die Liste sortiert wird — je
    Regel eine andere Groesse (Stunden, Kelvin, Prozent), und deshalb
    **nicht** vergleichbar zwischen Regeln. Sie steht nicht in der
    Oberflaeche; sie ordnet nur.
    """

    #: Die Anzeige — die Zimmernummer, wie sie an der Tuer steht.
    text: str
    #: Die Kennung fuer den Link, wenn es ein Zimmer dahinter gibt.
    room_id: int | None = None
    schwere: Decimal | None = None
    zahlen: dict[str, str] = field(default_factory=dict)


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
    #: Wie schwer **dieser** Fall ist, in der Groesse der Regel: Stunden
    #: bei einem offenen Ventil, Kelvin bei einem zu warmen Zimmer,
    #: Prozent bei einem Gegenlauf.
    #:
    #: Nur fuer die **Reihenfolge** innerhalb einer gebuendelten Karte
    #: (``Posten.schwere``). Zwischen zwei Regeln ist sie nicht
    #: vergleichbar, und sie steht nirgends in der Oberflaeche — eine
    #: Zahl ohne Einheit waere dort eine Behauptung.
    #:
    #: ``None`` heisst „diese Regel nennt keine Groesse". Dann sortiert
    #: die Liste nach der Zimmernummer; das ist eine Reihenfolge und
    #: keine Rangfolge, und sie behauptet auch keine.
    schwere: Decimal | None = None
    #: Die Einzelfaelle **einer gebuendelten Karte**. Leer bei jedem
    #: Befund, den eine Regel selbst gemeldet hat — die Buendelung macht
    #: der Dienst (``dienst._buendel``).
    posten: tuple[Posten, ...] = ()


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
    #: ``True`` heisst: die Eintraege in ``Befund.betroffene`` sind
    #: **Zimmernummern**. Der Dienst loest sie dann gegen die Datenlage
    #: auf ``room_id`` auf, damit die Oberflaeche Links daraus machen
    #: kann (die Anzeige bleibt die Nummer — „12a" ist keine Kennung).
    #:
    #: ``False`` sagt Regel 20: ihre Eintraege sind **Tage** („05.12.").
    #: Ohne dieses Feld muesste der Dienst jeden Eintrag gegen die
    #: Zimmerliste halten und bei Nichttreffer schweigen — und ein Zimmer
    #: mit einer Nummer, die wie ein Datum aussieht, bekaeme stillschweigend
    #: einen falschen Link. Was eine Liste enthaelt, weiss die Regel; der
    #: Dienst soll es nicht erraten.
    betroffene_sind_zimmer: bool = True
    #: ``True`` heisst: die Regel urteilt erst, wenn genug Wetterdaten
    #: vorliegen (``wetter_min_tage``). Bis dahin steht in der
    #: Oberflaeche „sammelt Daten" — und **nicht** „alles in Ordnung"
    #: (Paragraph 5.79: ein Melder, der nichts gesehen hat, darf nicht
    #: gruen melden).
    braucht_wetter: bool = False
    #: ``True`` heisst: die Regel **fasst selbst schon zusammen**, obwohl
    #: ihr Umfang GERAET oder ZIMMER ist. Dann wird sie nicht gebuendelt.
    #:
    #: Es gibt genau einen Fall, Regel 18: „mehrere Batterien gleichzeitig
    #: schwach" ist **ein** Befund ueber viele Geraete und nicht einer je
    #: Geraet. Eine Buendelung darueber waere eine Karte mit einem Posten
    #: und einem schlechteren Titel.
    sammelt_selbst: bool = False
    #: ``True`` heisst: die Regel schweigt, solange das Analysefenster noch
    #: in die Zeit vor ``steuerung_aktiv_ab`` hineinreicht (plus
    #: ``regel7_stumm_tage``). Bis dahin steht sie unter „Sammelt Daten"
    #: **mit Grund** — und nicht als Regel, die nichts gefunden hat
    #: (Paragraph 5.79).
    #:
    #: Es gibt genau einen Fall, Regel 7. Sie urteilt darueber, wie lange
    #: vor der Anreise der Sollwert erreicht war — und waehrend die Engine
    #: nicht gesendet hat, war er **immer** erreicht, weil das Zimmer nie
    #: abgekuehlt ist. Ihr Befund in dieser Zeit ist kein Messfehler,
    #: sondern die Folge des Stillstands, und er fordert zu einer
    #: Verstellung auf, die nichts verbessert.
    #:
    #: Warum ein Feld und keine Abfrage des Schluessels im Dienst: ein
    #: ``if schluessel == "zu_frueh_vorgeheizt"`` dort waere eine zweite
    #: Stelle, an der ueber eine Regel entschieden wird (Paragraph 5.53).
    braucht_gesteuerte_daten: bool = False

    @property
    def buendelt(self) -> bool:
        """Ob die Faelle dieser Regel zu **einer** Karte zusammenkommen.

        Umfang GRUPPE und HAUS nicht: dort ist ein Befund ohnehin eine
        Aussage ueber viele Zimmer („Doppelzimmer dreht hoch"), und zwei
        Gruppen sind zwei Aussagen.
        """
        return self.umfang in (Umfang.ZIMMER, Umfang.GERAET) and not self.sammelt_selbst


__all__ = [
    "Befund",
    "Posten",
    "Kategorie",
    "Regel",
    "Umfang",
    "Vorschlag",
    "ZielArt",
]

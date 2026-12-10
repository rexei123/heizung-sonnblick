"""Was die sechs Drehring-Regeln gemeinsam haben (Regeln 1 bis 6).

Die Regeln 1, 2 und 3 unterscheiden sich in genau zwei Dingen: Richtung
(hoch oder runter) und Tageszeit (Tag oder Nachtfenster). Alles andere —
welche Zimmer zaehlen, wie der Anteil gebildet wird, wie aus den
Drehungen ein Vorschlag wird — ist bei allen dreien dasselbe. Drei Mal
dieselbe Rechnung waere drei Mal die Gelegenheit, sie verschieden zu
machen (Paragraph 5.53).

Warum die Gruppe der **Raumtyp** ist
------------------------------------

Die Spezifikation sagt „einer Gruppe" und laesst offen, welche. Gewaehlt
ist der Raumtyp, und zwar aus einem Grund, der nicht Geschmack ist: der
Vorschlag lautet „Soll der Gruppe anheben", und **einstellbar** ist ein
Sollwert je Raumtyp (``room_type.default_t_occupied``, Kette ueber
``rule_config``). Eine Auffaelligkeit je Etage haette keinen Knopf, den
der Hotelier druecken kann — und ein Vorschlag ohne Einstellung ist ein
Vorschlag, den man nicht annehmen kann.

Die Etage hat ihre eigene Regel (15, „Etage morgens kalt", dort ist der
Vorlauf gemeint und kein Sollwert), die Himmelsrichtung ebenfalls
(Regel 5). Keine Gruppierung bleibt also ungefragt; sie wird nur dort
gefragt, wo aus ihr etwas folgt.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal

from heizung.auffaelligkeiten.basis import Befund, Kategorie, Umfang, Vorschlag, ZielArt
from heizung.auffaelligkeiten.datenlage import Datenlage, Gastdrehung, Zimmer
from heizung.auffaelligkeiten.helfer import (
    anteil_pct,
    auf_schritt,
    dominanz_pct,
    grad,
    gruppenname,
    kelvin,
    median,
    tage_in_folge,
)
from heizung.config import get_settings

#: Die Gruppierung der Regeln 1 bis 3 (Modulkopf).
GRUPPIERUNG = "raumtyp"


def hoch(d: Gastdrehung) -> bool:
    return d.drehung.hoch


def runter(d: Gastdrehung) -> bool:
    return d.drehung.runter


def am_tag(d: Gastdrehung) -> bool:
    """Tag oder Abend — und nicht „nicht Nacht".

    ``nacht is None`` heisst „nicht einzuordnen" (Zimmer mit Tagesplan,
    siehe ``Gastdrehung``). Diese Drehungen zaehlen **in keiner** der
    beiden Tageszeiten, statt stillschweigend dem Tag zuzufallen.
    """
    return d.nacht is False


def in_der_nacht(d: Gastdrehung) -> bool:
    return d.nacht is True


@dataclass(frozen=True, slots=True)
class Drehbefund:
    """Die Zahlen einer Gruppe, bevor daraus ein Satz wird."""

    gruppe: str
    zimmer: list[Zimmer]
    belegte: int
    #: Zimmer der Gruppe, in denen in dieser Richtung und Tageszeit
    #: gedreht wurde.
    gedreht: list[Zimmer]
    drehungen: int
    gegenrichtung: int
    #: Median der Differenz „gewaehlt minus damals" in Kelvin.
    median_delta_k: Decimal | None
    tage_in_folge: int

    @property
    def anteil_pct(self) -> int | None:
        return anteil_pct(len(self.gedreht), self.belegte)

    @property
    def dominanz_pct(self) -> int | None:
        return dominanz_pct(self.drehungen, self.gegenrichtung)


def sammle(
    lage: Datenlage,
    *,
    richtung: Callable[[Gastdrehung], bool],
    gegen: Callable[[Gastdrehung], bool],
    tageszeit: Callable[[Gastdrehung], bool],
) -> list[Drehbefund]:
    """Je Raumtyp zaehlen, wer in dieser Richtung und Tageszeit gedreht hat.

    Der Nenner sind die **belegten** Zimmer der Gruppe — nicht alle. Ein
    Raumtyp, von dem im Fenster zwei Zimmer belegt waren und in beiden
    hochgedreht wurde, ist ein Befund; derselbe Raumtyp mit dreissig
    leeren Zimmern daneben waere es bei einem Nenner „alle" nicht.
    """
    belegte = lage.belegte_zimmer()
    passende = [d for d in lage.drehungen if tageszeit(d)]
    befunde: list[Drehbefund] = []

    for gruppe, zimmer in sorted(lage.gruppen(GRUPPIERUNG).items()):
        ids = {z.room_id for z in zimmer}
        belegt_hier = ids & belegte
        if not belegt_hier:
            continue
        hier = [d for d in passende if d.room_id in ids]
        in_richtung = [d for d in hier if richtung(d)]
        if not in_richtung:
            continue
        gedreht = [z for z in zimmer if z.room_id in {d.room_id for d in in_richtung}]
        deltas = [
            d.drehung.soll_neu - d.drehung.soll_damals
            for d in in_richtung
            if d.drehung.soll_damals is not None
        ]
        befunde.append(
            Drehbefund(
                gruppe=gruppe,
                zimmer=zimmer,
                belegte=len(belegt_hier),
                gedreht=gedreht,
                drehungen=len(in_richtung),
                gegenrichtung=len([d for d in hier if gegen(d)]),
                median_delta_k=median([abs(w) for w in deltas]),
                tage_in_folge=tage_in_folge(d.tag for d in in_richtung),
            )
        )
    return befunde


def soll_der_gruppe(zimmer: list[Zimmer], *, nachts: bool = False) -> Decimal | None:
    """Der Sollwert, auf den sich ein Vorschlag bezieht.

    Der Raumtyp-Wert, und nur wenn alle Zimmer der Gruppe denselben
    haben. Verschiedene Werte innerhalb einer Gruppe heissen: es gibt
    kein „altes Soll" der Gruppe, und ``alt -> neu`` waere erfunden. Der
    Befund bleibt dann, der Vorschlag nennt kein Wertepaar.

    ``nachts`` ist vorgesehen und liefert ``None``: der Absenkwert steht
    in ``rule_config.t_night`` und damit in einer Kette, die dieses Modul
    nicht laedt (die Regel 3 nennt deshalb das Ziel, aber kein Paar).
    """
    if nachts:
        return None
    werte = {z.soll_belegt_c for z in zimmer if z.soll_belegt_c is not None}
    if len(werte) != 1:
        return None
    return werte.pop()


@dataclass(frozen=True, slots=True)
class Lesart:
    """Die drei Regeln 1 bis 3 als Daten statt als dreimal derselbe Code.

    Was sie unterscheidet, steht hier; was sie gemeinsam haben, steht in
    ``befunde``. Eine vierte Lesart (etwa „abends hoch") waere damit eine
    Datei mit zehn Zeilen und keine vierte Rechnung.
    """

    schluessel: str
    titel: str
    kategorie: Kategorie
    richtung: Callable[[Gastdrehung], bool]
    gegen: Callable[[Gastdrehung], bool]
    tageszeit: Callable[[Gastdrehung], bool]
    #: „tagsueber" oder „im Nachtfenster" — fuer den Befundsatz.
    wann: str
    #: „hochgedreht" oder „heruntergedreht".
    wie: str
    #: Was zu verstellen waere, in der Sprache der Oberflaeche.
    ziel: str
    #: ``+1`` hebt den Sollwert an, ``-1`` senkt ihn.
    vorzeichen: int
    #: Ob der Vorschlag den **Absenkwert** meint (dann ohne Wertepaar,
    #: siehe ``soll_der_gruppe``).
    nachts: bool = False


def befunde(lage: Datenlage, lesart: Lesart) -> list[Befund]:
    """Die Befunde einer Lesart — die gemeinsame Rechnung der Regeln 1 bis 3."""
    settings = get_settings()
    ergebnis: list[Befund] = []
    for d in sammle(lage, richtung=lesart.richtung, gegen=lesart.gegen, tageszeit=lesart.tageszeit):
        if d.anteil_pct is None or d.anteil_pct < settings.drehung_zimmer_anteil_pct:
            continue
        # Kein Befund ohne deutliche Richtung — seit dem 09.12.2026.
        #
        # Bis dahin blieb der Befund sichtbar und nur der Vorschlag
        # entfiel („Kein Vorschlag: es wird in beide Richtungen
        # gedreht"). Gemessen auf dem Produktivstand waren das zwei von
        # vier Drehungs-Karten, und beide sagten dem Betreiber: hier ist
        # etwas, aber es ist nichts zu tun. Eine Karte, die man nur
        # wegklicken kann, ist keine Auffaelligkeit — sie ist die
        # Beschreibung verschiedener Gaeste.
        #
        # Die Schwelle ist dieselbe wie vorher fuer den Vorschlag
        # (``auffaellig_richtung_dominanz_pct``, Vorgabe 70): dass eine
        # Mehrheit in eine Richtung dreht, ist genau die Bedingung, unter
        # der der Sollwert falsch sein **kann**.
        if d.dominanz_pct is None or d.dominanz_pct < settings.auffaellig_richtung_dominanz_pct:
            continue
        name = gruppenname(GRUPPIERUNG, d.gruppe)
        alt = soll_der_gruppe(d.zimmer, nachts=lesart.nachts)
        neu = (
            auf_schritt(alt + lesart.vorzeichen * d.median_delta_k)
            if alt is not None and d.median_delta_k is not None
            else None
        )
        ergebnis.append(
            Befund(
                regel=lesart.schluessel,
                schluessel=f"{lesart.schluessel}:{d.gruppe}",
                titel=f"{lesart.titel}: {name}",
                befund=(
                    f"In {len(d.gedreht)} von {d.belegte} belegten Zimmern des Typs "
                    f"{name} haben Gaeste {lesart.wann} {lesart.wie} "
                    f"({d.anteil_pct} Prozent), zusammen {d.drehungen} Mal. "
                    + (
                        f"Im Median um {kelvin(d.median_delta_k)} gegen den Wert, "
                        "den die Steuerung in diesem Augenblick gesetzt hatte."
                        if d.median_delta_k is not None
                        else "Zu keiner Drehung war der damalige Sollwert auffindbar."
                    )
                ),
                vorschlag=_vorschlag(lesart, name, alt, neu, d.dominanz_pct),
                kategorie=lesart.kategorie,
                umfang=Umfang.GRUPPE,
                zimmer=len(d.gedreht),
                zimmer_gesamt=d.belegte,
                anteil_pct=d.anteil_pct,
                tage_in_folge=d.tage_in_folge,
                betroffene=tuple(z.nummer for z in d.gedreht),
                zahlen={
                    "drehungen": str(d.drehungen),
                    "gegenrichtung": str(d.gegenrichtung),
                    "dominanz_pct": "" if d.dominanz_pct is None else str(d.dominanz_pct),
                    "median_delta_k": "" if d.median_delta_k is None else str(d.median_delta_k),
                },
            )
        )
    return ergebnis


def _vorschlag(
    lesart: Lesart,
    name: str,
    alt: Decimal | None,
    neu: Decimal | None,
    dominanz: int | None,
) -> Vorschlag:
    """Was zu verstellen waere, mit Wertepaar wo es eines gibt.

    **Die Dominanz wird hier nicht mehr geprueft.** Bis zum 09.12.2026
    stand an dieser Stelle der Zweig „kein Vorschlag: es wird in beide
    Richtungen gedreht". Seither entsteht in diesem Fall ueberhaupt kein
    Befund (``befunde``), und der Zweig waere Code, der nie laeuft — und
    damit eine Zusicherung, die niemand prueft (Paragraph 5.20).

    ``dominanz`` bleibt als Argument, weil es in die Zahlen des Befunds
    geht; hier entscheidet es nichts mehr.
    """
    ziel = f"{lesart.ziel} ({name})"
    # Gruppiert wird nach **Raumtyp** (``GRUPPIERUNG``), und dort stehen
    # Komfort-, Betriebs- und Absenkwert. Der Knopf fuehrt deshalb auf die
    # Raumtypen-Seite — auch im Fall ohne Wertepaar: der Befund ist dort
    # genauso nachzusehen, nur ohne Empfehlung.
    #
    # Ohne Kennung: die Seite zeigt alle Raumtypen, und der Titel der
    # Auffaelligkeit nennt den gemeinten. Eine Kennung mitzugeben hiesse,
    # die Seite muesste eine Auswahl aus der Adresse lesen koennen — das
    # kann sie nicht, und eine Kennung, die niemand liest, ist eine
    # Zusicherung, die niemand haelt (Paragraph 5.77).
    richtungswort = "anheben" if lesart.vorzeichen > 0 else "senken"
    if alt is None or neu is None or neu == alt:
        return Vorschlag(
            text=f"{lesart.ziel} fuer {name} {richtungswort}.",
            ziel=ziel,
            ziel_art=ZielArt.RAUMTYPEN,
        )
    return Vorschlag(
        text=f"{lesart.ziel} fuer {name} von {grad(alt)} auf {grad(neu)} {richtungswort}.",
        ziel=ziel,
        ziel_art=ZielArt.RAUMTYPEN,
        alt=alt,
        neu=neu,
    )


__all__ = [
    "GRUPPIERUNG",
    "Drehbefund",
    "Lesart",
    "am_tag",
    "befunde",
    "hoch",
    "in_der_nacht",
    "runter",
    "sammle",
    "soll_der_gruppe",
]

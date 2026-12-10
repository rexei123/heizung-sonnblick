"""Regel 20: der Heizbedarf ist ungewoehnlich hoch (braucht Wetter).

Die Energiesignatur ist die Linie, die sagt, wie viel dieses Haus bei
einer bestimmten Kaelte braucht. Liegt ein Tag deutlich darueber, war
etwas anders — ein Fenster, eine Sperre, eine Belegung ohne Eintrag.
Drei solche Tage sind kein Zufall mehr.

**Gegen eine Linie aus neunzig Tagen**, nicht aus den sieben des
Fensters. Eine Gerade aus denselben Tagen, gegen die man diese Tage
prueft, ist ein Vergleich mit sich selbst: drei Ausreisser in einer Woche
heben die Linie so weit, dass keiner mehr einer ist
(``signatur_fenster_tage``, dort die Begruendung).

**Dieselbe Abweichung, die das Diagramm beschriftet**
(``signatur_ausreisser_pct``). Zwei Zahlen waeren ein Punkt, der im
Diagramm unauffaellig aussieht, obwohl die Liste ihn meldet.

**Nur nach oben.** Ein Tag unter der Linie ist ein guter Tag. Dass die
Signatur ihn als Ausreisser fuehrt (sie kennt beide Richtungen), heisst
nicht, dass er hierher gehoert.

**Braucht Wetter.** Ohne Heizgradtage gibt es keine Signatur; das Gate
steht in ``dienst``, nicht hier.

**Umfang ist das Haus** (``Umfang.HAUS``) und nicht eine Gruppe. Diese
Regel nennt kein betroffenes Zimmer — ihr Gegenstand sind **Tage**. Mit
dem Umfang „Gruppe" waere sie durch die Groessen-Schranke gefallen
(``zimmer`` 0, kein Anteil) und haette nie etwas gemeldet; die
Begruendung steht bei ``dienst.OHNE_SCHRANKE``.
"""

from __future__ import annotations

from decimal import Decimal

from heizung.auffaelligkeiten.basis import Befund, Kategorie, Regel, Umfang, Vorschlag
from heizung.auffaelligkeiten.datenlage import Datenlage
from heizung.auffaelligkeiten.helfer import tage_in_folge, zahl
from heizung.config import get_settings

SCHLUESSEL = "heizbedarf_hoch"


def pruefe(lage: Datenlage) -> list[Befund]:
    settings = get_settings()
    if lage.signatur is None:
        return []
    im_fenster = {t.tag for t in lage.haustage}
    ueber = [
        p
        for p in lage.signatur.punkte
        if p.tag in im_fenster
        and p.abweichung_pct is not None
        and p.abweichung_pct > settings.signatur_ausreisser_pct
    ]
    if len(ueber) < settings.signatur_ausreisser_tage:
        return []

    schlimmster = max(ueber, key=lambda p: p.abweichung_pct or Decimal(0))
    # `abweichung_pct` ist in `ueber` nie None — der Filter oben schliesst
    # es aus. Mypy traegt die Einengung aus einer Comprehension aber nicht
    # nach draussen, also steht sie hier noch einmal.
    abweichung = schlimmster.abweichung_pct or Decimal(0)
    return [
        Befund(
            regel=SCHLUESSEL,
            schluessel=SCHLUESSEL,
            titel="Heizbedarf ungewöhnlich hoch",
            befund=(
                f"An {len(ueber)} Tagen lag der Heizbedarf mehr als "
                f"{settings.signatur_ausreisser_pct} Prozent über dem, was die "
                f"Energiesignatur aus {lage.signatur.tage} Tagen für diese "
                f"Außentemperatur erwartet — am "
                f"{schlimmster.tag.strftime('%d.%m.')} um "
                f"{zahl(abweichung, stellen=0)} Prozent."
            ),
            vorschlag=Vorschlag(
                text=(
                    "Diese Tage einzeln ansehen (Unterreiter Wetter und Energie, "
                    "die markierten Punkte): ein offenes Fenster, eine Sperre, eine "
                    "Belegung ohne Eintrag in der Liste. Die Signatur sagt, dass "
                    "etwas anders war — nicht was."
                ),
                ziel="Tage im Diagramm",
                # Kein Knopf: der Vorschlag ist ein Blick, keine
                # Einstellung. Gemeint ist der Unterreiter „Wetter und
                # Energie" derselben Seite — und auf die Seite, auf der
                # man schon steht, fuehrt kein Knopf.
            ),
            kategorie=Kategorie.SPAREN,
            umfang=Umfang.HAUS,
            zimmer=0,
            zimmer_gesamt=lage.zimmer_gesamt,
            anteil_pct=None,
            tage_in_folge=tage_in_folge(p.tag for p in ueber),
            betroffene=tuple(p.tag.strftime("%d.%m.") for p in sorted(ueber, key=lambda p: p.tag)),
            zahlen={
                "tage_ueber": str(len(ueber)),
                "groesste_abweichung_pct": str(schlimmster.abweichung_pct),
                "signatur_tage": str(lage.signatur.tage),
            },
        )
    ]


REGEL = Regel(
    schluessel=SCHLUESSEL,
    nummer=20,
    titel="Heizbedarf ungewöhnlich hoch",
    kategorie=Kategorie.SPAREN,
    umfang=Umfang.HAUS,
    pruefe=pruefe,
    # Die Liste ``betroffene`` enthaelt **Tage** („05.12."), keine
    # Zimmernummern. Ohne diese Zeile wuerde der Dienst sie gegen die
    # Zimmerliste halten und im Normalfall nichts finden — aber eben nur
    # im Normalfall: ein Zimmer mit einer Nummer, die wie ein Datum
    # aussieht, bekaeme einen Link auf ein Zimmer, von dem hier nie die
    # Rede war.
    betroffene_sind_zimmer=False,
    braucht_wetter=True,
)

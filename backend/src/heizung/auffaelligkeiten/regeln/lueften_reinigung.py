"""Regel 12: zur Reinigungszeit wird gelueftet.

Housekeeping oeffnet das Fenster, die Heizung heizt dagegen. Ein Sturz
von anderthalb Grad zwischen 10 und 13 Uhr, an vier von sieben Tagen, ist
kein Wetter — das ist ein Fenster.

**Der Sturz zwischen zwei Stunden** und nicht die Spanne des Fensters:
„von 22 auf 20,5 innerhalb einer Stunde" ist ein Fenster, „ueber drei
Stunden langsam auf 20,5" ist Auskuehlung. Gemessen wird deshalb der
groesste Abfall zwischen zwei aufeinanderfolgenden Stunden.

**Vier von sieben Tagen** und nicht in Folge: Housekeeping arbeitet nicht
an jedem Tag in jedem Zimmer, und ein Zimmer, das an vier verteilten
Tagen gelueftet wurde, ist derselbe Befund.

**Dass die Fenster-Erkennung der Steuerung das auch sieht, ist eine
andere Frage.** Sie reagiert (Schicht 4) und schreibt es in den Verlauf;
diese Regel sagt, dass es **regelmaessig** passiert — und das ist eine
Aussage ueber den Arbeitsablauf, nicht ueber die Steuerung.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from heizung.auffaelligkeiten.basis import Befund, Kategorie, Regel, Umfang, Vorschlag, ZielArt
from heizung.auffaelligkeiten.datenlage import Datenlage, Zimmerstunde
from heizung.auffaelligkeiten.helfer import STUNDE, kelvin, stunden_im_fenster, tage_in_folge
from heizung.config import get_settings

SCHLUESSEL = "lueften_reinigung"


def pruefe(lage: Datenlage) -> list[Befund]:
    settings = get_settings()
    befunde: list[Befund] = []
    for zimmer in lage.zimmer:
        im_fenster = stunden_im_fenster(
            lage.stunden_von(zimmer.room_id),
            von_uhr=settings.lueften_von_uhr,
            bis_uhr=settings.lueften_bis_uhr,
        )
        stuerze = _stuerze_je_tag(im_fenster)
        tage = {tag: sturz for tag, sturz in stuerze.items() if sturz >= settings.lueften_sturz_k}
        if len(tage) < settings.lueften_min_tage:
            continue
        groesster = max(tage.values())
        befunde.append(
            Befund(
                regel=SCHLUESSEL,
                schluessel=f"{SCHLUESSEL}:{zimmer.room_id}",
                titel=f"Zimmer {zimmer.nummer}: Lueften zur Reinigungszeit",
                befund=(
                    f"In Zimmer {zimmer.nummer} fiel die Temperatur an "
                    f"{len(tage)} von {len(stuerze)} beobachteten Tagen zwischen "
                    f"{settings.lueften_von_uhr} und {settings.lueften_bis_uhr} Uhr "
                    f"um mindestens {kelvin(settings.lueften_sturz_k)}, "
                    f"im groessten Fall um {kelvin(groesster)}."
                ),
                vorschlag=Vorschlag(
                    text=(
                        "Mit dem Housekeeping abstimmen: waehrend der Reinigung "
                        "nicht heizen. Entweder das Fenster kurz halten oder das "
                        "Zimmer fuer diese Zeit absenken — beides spart mehr als "
                        "eine hoehere Vorlauftemperatur."
                    ),
                    ziel=f"Zimmer {zimmer.nummer}",
                    ziel_art=ZielArt.ZIMMER,
                    ziel_id=zimmer.room_id,
                ),
                kategorie=Kategorie.SPAREN,
                umfang=Umfang.ZIMMER,
                zimmer=1,
                zimmer_gesamt=None,
                anteil_pct=None,
                tage_in_folge=tage_in_folge(tage),
                betroffene=(zimmer.nummer,),
                schwere=groesster,
                zahlen={
                    "tage_mit_sturz": str(len(tage)),
                    "beobachtete_tage": str(len(stuerze)),
                    "groesster_sturz_k": str(groesster),
                },
            )
        )
    return befunde


def _stuerze_je_tag(stunden: list[Zimmerstunde]) -> dict[date, Decimal]:
    """Der groesste Abfall zwischen zwei **benachbarten** Stunden, je Tag.

    Zwei Stunden sind benachbart, wenn zwischen ihnen genau eine Stunde
    liegt. Eine Luecke in der Reihe bildet kein Paar: ein Abfall ueber
    eine fehlende Stunde hinweg koennte auch zwei Stunden gedauert haben,
    und dann ist er kein Fenster.
    """
    je_tag: dict[date, Decimal] = {}
    for vorher, jetzt in zip(stunden, stunden[1:], strict=False):
        if vorher.stunde + STUNDE != jetzt.stunde:
            continue
        if vorher.ist_c is None or jetzt.ist_c is None:
            continue
        sturz = vorher.ist_c - jetzt.ist_c
        tag = jetzt.ort.date()
        je_tag[tag] = max(je_tag.get(tag, Decimal(0)), sturz)
    return je_tag


REGEL = Regel(
    schluessel=SCHLUESSEL,
    nummer=12,
    titel="Lueften zur Reinigungszeit",
    kategorie=Kategorie.SPAREN,
    umfang=Umfang.ZIMMER,
    pruefe=pruefe,
)

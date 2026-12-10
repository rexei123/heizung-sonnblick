"""Regel 13: ein Zimmer kuehlt schnell aus.

Zwei Zimmer desselben Raumtyps, dieselbe Woche, dasselbe Wetter: kuehlt
eines doppelt so schnell aus wie die anderen, liegt es an diesem Zimmer.
Ein undichtes Fenster, eine kalte Aussenwand, eine Tuer zum
Treppenhaus.

**Verglichen wird innerhalb des Raumtyps**, nicht hausweit. Eine Suite
mit drei Aussenwaenden kuehlt schneller aus als eine Kammer im Kern,
ohne dass daran etwas zu reparieren waere. Der Vergleich innerhalb des
Typs haelt Groesse und Lage halbwegs konstant — und dasselbe Fenster
haelt das **Wetter** konstant, ohne dass die Regel Wetterdaten braucht.

**Gemessen wird nur bei geschlossenem Ventil.** Eine fallende Temperatur
bei offenem Ventil sagt nichts ueber die Huelle, sondern ueber die
Leistung (das ist Regel 14). Gezaehlt werden deshalb nur
Stundenpaare, in denen das Ventil in **beiden** Stunden zu war.

**Mindestens drei Paare.** Das ist eine Eigenschaft der Messung und
keine Abwaegung, deshalb steht die Zahl hier und nicht in den Settings:
aus einem einzigen Stundenpaar laesst sich keine Rate bilden, die etwas
ueber ein Zimmer aussagt (dieselbe Begruendung wie
``BATTERY_MIN_SAMPLES``).
"""

from __future__ import annotations

from decimal import Decimal
from typing import Final

from heizung.auffaelligkeiten.basis import Befund, Kategorie, Regel, Umfang, Vorschlag, ZielArt
from heizung.auffaelligkeiten.datenlage import Datenlage, Zimmer
from heizung.auffaelligkeiten.helfer import STUNDE, median, zahl
from heizung.config import get_settings

SCHLUESSEL = "kuehlt_schnell_aus"

#: Wie viele Stundenpaare mindestens vorliegen muessen (Modulkopf).
MIN_PAARE: Final[int] = 3


def pruefe(lage: Datenlage) -> list[Befund]:
    settings = get_settings()
    befunde: list[Befund] = []

    for raumtyp, zimmer in sorted(lage.gruppen("raumtyp").items()):
        raten = {z.room_id: _rate_k_je_h(lage, z) for z in zimmer}
        messbar = {rid: r for rid, r in raten.items() if r is not None}
        if len(messbar) < 2:
            # Ein einziges messbares Zimmer hat keine Vergleichsgruppe.
            # „Doppelt so schnell wie es selbst" gibt es nicht.
            continue
        for z in zimmer:
            eigene = messbar.get(z.room_id)
            if eigene is None:
                continue
            andere = [r for rid, r in messbar.items() if rid != z.room_id]
            mitte = median(andere)
            if mitte is None or mitte <= 0:
                continue
            if eigene < settings.auskuehl_faktor * mitte:
                continue
            faktor = (eigene / mitte).quantize(Decimal("0.1"))
            befunde.append(
                Befund(
                    regel=SCHLUESSEL,
                    schluessel=f"{SCHLUESSEL}:{z.room_id}",
                    titel=f"Zimmer {z.nummer} kühlt schnell aus",
                    befund=(
                        f"Zimmer {z.nummer} verliert bei geschlossenem Ventil "
                        f"{zahl(eigene, stellen=2)} Grad je Stunde, die übrigen "
                        f"Zimmer des Typs {raumtyp} im Median "
                        f"{zahl(mitte, stellen=2)} — das {zahl(faktor)}-fache."
                    ),
                    vorschlag=Vorschlag(
                        text=(
                            "Fenster und Tür prüfen (Dichtung, Schließstellung), "
                            "danach die Außenwand. Den Sollwert anzuheben hilft "
                            "nicht: die Wärme geht denselben Weg wieder hinaus."
                        ),
                        ziel=f"Zimmer {z.nummer}",
                        ziel_art=ZielArt.ZIMMER,
                        ziel_id=z.room_id,
                    ),
                    kategorie=Kategorie.TECHNIK,
                    umfang=Umfang.ZIMMER,
                    zimmer=1,
                    zimmer_gesamt=len(messbar),
                    anteil_pct=None,
                    tage_in_folge=None,
                    betroffene=(z.nummer,),
                    schwere=faktor,
                    zahlen={
                        "rate_k_je_h": str(eigene),
                        "median_k_je_h": str(mitte),
                        "faktor": str(faktor),
                        "raumtyp": raumtyp,
                    },
                )
            )
    return befunde


def _rate_k_je_h(lage: Datenlage, zimmer: Zimmer) -> Decimal | None:
    """Median-Abkuehlung in Grad je Stunde, bei geschlossenem Ventil.

    Nur fallende Paare: eine steigende Stunde ist keine Auskuehlung, und
    sie in den Median zu nehmen wuerde die Rate kuenstlich druecken —
    ein Zimmer, das nachts abwechselnd heizt und faellt, saehe damit
    dicht aus.
    """
    settings = get_settings()
    stunden = lage.stunden_von(zimmer.room_id)
    raten: list[Decimal] = []
    for vorher, jetzt in zip(stunden, stunden[1:], strict=False):
        if vorher.stunde + STUNDE != jetzt.stunde:
            continue
        if vorher.ist_c is None or jetzt.ist_c is None:
            continue
        if vorher.ventil_pct is None or jetzt.ventil_pct is None:
            continue
        if max(vorher.ventil_pct, jetzt.ventil_pct) > settings.ventil_zu_pct:
            continue
        verlust = vorher.ist_c - jetzt.ist_c
        if verlust > 0:
            raten.append(verlust)
    if len(raten) < MIN_PAARE:
        return None
    return median(raten)


REGEL = Regel(
    schluessel=SCHLUESSEL,
    nummer=13,
    titel="Kühlt schnell aus",
    kategorie=Kategorie.TECHNIK,
    umfang=Umfang.ZIMMER,
    pruefe=pruefe,
)

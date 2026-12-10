"""Regel 4: ein Zimmer wird immer hochgedreht.

Drei **verschiedene** Gaeste nacheinander, und jeder dreht hoch: dann ist
es nicht der Gast, sondern das Zimmer. Zugluft, ein kalter Heizkoerper,
eine Aussenwand — die Regel sagt nicht, was; sie sagt, dass es am Zimmer
liegt und nicht an den Menschen.

**Verschiedene Gaeste und nacheinander.** Ein Gast, der zehnmal dreht,
sagt etwas ueber diesen Gast. Drei nacheinander sagen etwas ueber das
Zimmer. Deshalb wird nicht nach Drehungen gezaehlt, sondern nach
**Aufenthalten** — und sie muessen aufeinanderfolgen: ein Aufenthalt
ohne Drehung dazwischen bricht die Kette.

Dass ein Aufenthalt ein Gast ist, ist die Annahme der Belegungsliste; die
``occupancy``-Zeile ist der einzige Begriff von „Gast", den dieses System
hat.

**Einzelzimmer-Regel**: die Groessen-Schranke („mindestens fuenf
Zimmer") gilt hier nicht, sonst verschwindet genau der Einzelfall, um den
es geht (``dienst``).
"""

from __future__ import annotations

from decimal import Decimal

from heizung.auffaelligkeiten.basis import Befund, Kategorie, Regel, Umfang, Vorschlag, ZielArt
from heizung.auffaelligkeiten.datenlage import Aufenthalt, Datenlage, Gastdrehung
from heizung.auffaelligkeiten.helfer import kelvin, median, tage_in_folge
from heizung.config import get_settings

SCHLUESSEL = "zimmer_immer_hoch"


def pruefe(lage: Datenlage) -> list[Befund]:
    settings = get_settings()
    befunde: list[Befund] = []
    for zimmer in lage.zimmer:
        aufenthalte = sorted(lage.aufenthalte_von(zimmer.room_id), key=lambda a: a.ankunft)
        if len(aufenthalte) < settings.zimmer_gaeste_in_folge:
            continue
        drehungen = [d for d in lage.drehungen if d.room_id == zimmer.room_id and d.drehung.hoch]
        if not drehungen:
            continue
        kette, ketten_aufenthalte = _laengste_kette(aufenthalte, drehungen)
        if kette < settings.zimmer_gaeste_in_folge:
            continue
        betroffen = [
            d
            for d in drehungen
            if any(a.ankunft <= d.drehung.zeitpunkt < a.abreise for a in ketten_aufenthalte)
        ]
        deltas = [
            abs(d.drehung.soll_neu - d.drehung.soll_damals)
            for d in betroffen
            if d.drehung.soll_damals is not None
        ]
        mitte = median(deltas)
        befunde.append(
            Befund(
                regel=SCHLUESSEL,
                schluessel=f"{SCHLUESSEL}:{zimmer.room_id}",
                titel=f"Zimmer {zimmer.nummer} wird immer hochgedreht",
                befund=(
                    f"{kette} Gaeste nacheinander haben in Zimmer {zimmer.nummer} "
                    f"hochgedreht, zusammen {len(betroffen)} Mal"
                    + (f", im Median um {kelvin(mitte)}" if mitte is not None else "")
                    + ". Nicht einzelne Gaeste, sondern das Zimmer."
                ),
                vorschlag=Vorschlag(
                    text=(
                        f"Zimmer {zimmer.nummer} vor Ort ansehen: Heizkoerper, Fenster, "
                        "Zugluft. Erst danach den Sollwert dieses Zimmers anheben — "
                        "eine hoehere Zahl heizt auch gegen ein offenes Fenster."
                    ),
                    ziel=f"Zimmer {zimmer.nummer}",
                    ziel_art=ZielArt.ZIMMER,
                    ziel_id=zimmer.room_id,
                ),
                kategorie=Kategorie.KOMFORT,
                umfang=Umfang.ZIMMER,
                zimmer=1,
                zimmer_gesamt=None,
                anteil_pct=None,
                tage_in_folge=tage_in_folge(d.tag for d in betroffen),
                betroffene=(zimmer.nummer,),
                schwere=Decimal(kette),
                zahlen={
                    "gaeste_in_folge": str(kette),
                    "drehungen": str(len(betroffen)),
                    "median_delta_k": "" if mitte is None else str(mitte),
                },
            )
        )
    return befunde


def _laengste_kette(
    aufenthalte: list[Aufenthalt], drehungen: list[Gastdrehung]
) -> tuple[int, list[Aufenthalt]]:
    """Die laengste Folge von Aufenthalten, in denen je hochgedreht wurde.

    Ein Aufenthalt **ohne** Drehung bricht die Kette. Das ist der Kern
    der Regel: „drei nacheinander" ist eine Aussage ueber Verlaesslichkeit
    und nicht ueber eine Summe. Drei von zehn Gaesten koennten Zufall
    sein, drei hintereinander sind es nicht.
    """
    beste: list[Aufenthalt] = []
    laufend: list[Aufenthalt] = []
    for a in aufenthalte:
        if any(a.ankunft <= d.drehung.zeitpunkt < a.abreise for d in drehungen):
            laufend.append(a)
            if len(laufend) > len(beste):
                beste = list(laufend)
        else:
            laufend = []
    return len(beste), beste


REGEL = Regel(
    schluessel=SCHLUESSEL,
    nummer=4,
    titel="Ein Zimmer wird immer hochgedreht",
    kategorie=Kategorie.KOMFORT,
    umfang=Umfang.ZIMMER,
    pruefe=pruefe,
)

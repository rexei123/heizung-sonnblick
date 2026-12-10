"""Regel 11: frei, aber das Ventil ist offen.

Die Schwester von Regel 10, und die haertere Aussage: dort war das
Zimmer **zu warm** (das kann auch vom Nachbarn kommen), hier **heizt es
aktiv**. Ein offenes Ventil in einem leeren Zimmer ist immer ein Befund,
auch wenn die Temperatur noch unauffaellig ist.

**Beide Regeln bleiben getrennt**, obwohl sie oft zusammen auftreten.
Die Ursachen sind verschieden: zu warm ohne Ventil ist Fremdwaerme, zu
warm mit Ventil ist ein falscher Sollwert, und Ventil offen bei
niedriger Temperatur heisst, dass der Heizkoerper nichts bringt — das
waere Regel 14. Wer die beiden zusammenlegt, verliert genau diese
Unterscheidung.

**Summiert ueber das Fenster**, nicht in Folge: vier Stunden offenes
Ventil in einem leeren Zimmer sind vier Stunden, ob sie
aufeinanderfolgen oder nicht.
"""

from __future__ import annotations

from decimal import Decimal

from heizung.auffaelligkeiten.basis import Befund, Kategorie, Regel, Umfang, Vorschlag, ZielArt
from heizung.auffaelligkeiten.datenlage import Datenlage
from heizung.auffaelligkeiten.helfer import freie_stunden, gaestezimmer, tage_in_folge
from heizung.config import get_settings

SCHLUESSEL = "frei_ventil_offen"


def pruefe(lage: Datenlage) -> list[Befund]:
    settings = get_settings()
    befunde: list[Befund] = []
    for zimmer in gaestezimmer(lage):
        offen = [
            s
            for s in freie_stunden(lage, zimmer.room_id)
            if s.ventil_pct is not None and s.ventil_pct > settings.frei_ventil_pct
        ]
        if len(offen) <= settings.frei_ventil_stunden:
            continue
        hoechstes = max(s.ventil_pct or 0 for s in offen)
        befunde.append(
            Befund(
                regel=SCHLUESSEL,
                schluessel=f"{SCHLUESSEL}:{zimmer.room_id}",
                titel=f"Zimmer {zimmer.nummer}: frei, aber das Ventil ist offen",
                befund=(
                    f"Zimmer {zimmer.nummer} war unbelegt und das Ventil stand in "
                    f"{len(offen)} Stunden ueber {settings.frei_ventil_pct} Prozent "
                    f"offen, im Hoechstwert {hoechstes} Prozent. Das Zimmer hat "
                    "aktiv geheizt, nicht nur Waerme behalten."
                ),
                vorschlag=Vorschlag(
                    text=(
                        "Ursache klaeren: laeuft eine Uebersteuerung, steht das "
                        "Zimmer als belegt in der Liste, oder schliesst das Ventil "
                        "mechanisch nicht. Die dritte Ursache sieht man am "
                        "Unterreiter Ventile."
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
                tage_in_folge=tage_in_folge(s.ort.date() for s in offen),
                betroffene=(zimmer.nummer,),
                schwere=Decimal(len(offen)),
                zahlen={
                    "stunden": str(len(offen)),
                    "hoechste_oeffnung_pct": str(hoechstes),
                },
            )
        )
    return befunde


REGEL = Regel(
    schluessel=SCHLUESSEL,
    nummer=11,
    titel="Frei, aber Ventil offen",
    kategorie=Kategorie.SPAREN,
    umfang=Umfang.ZIMMER,
    pruefe=pruefe,
)

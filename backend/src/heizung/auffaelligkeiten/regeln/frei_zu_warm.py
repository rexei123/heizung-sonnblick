"""Regel 10: ein freies Zimmer ist zu warm.

Ein Zimmer, das seit zwei Tagen niemand belegt, soll auf dem Frei-Wert
seines Raumtyps stehen. Liegt es im Mittel ein Grad darueber, heizt es
fuer niemanden — und zwar nicht ein paar Stunden, sondern tagelang.

**Gegen den Raumtyp-Wert und nicht gegen feste 19 Grad.** Die
Spezifikation schreibt „18 + 1", und die 18 ist
``room_type.default_t_vacant``, also pro Raumtyp einstellbar. Eine feste
Zahl hier waere eine zweite Wahrheit darueber, wie warm ein freies
Zimmer sein soll — und sie wuerde beim ersten Nachjustieren falsch
(Paragraph 5.77).

**Ganze freie Tage** und nicht freie Stunden: „frei seit zwei Tagen" ist
die Aussage, und ein Zimmer mit zwei einzelnen freien Stunden an zwei
Tagen war nicht zwei Tage frei (``helfer.freie_tage``).

**Das Mittel ueber die freien Stunden**, nicht ueber alle: die Stunden
mit Gast gehoeren nicht in eine Aussage ueber den leeren Zustand.
"""

from __future__ import annotations

from heizung.auffaelligkeiten.basis import Befund, Kategorie, Regel, Umfang, Vorschlag, ZielArt
from heizung.auffaelligkeiten.datenlage import Datenlage
from heizung.auffaelligkeiten.helfer import (
    freie_stunden,
    freie_tage,
    gaestezimmer,
    gewogenes_mittel,
    grad,
)
from heizung.config import get_settings

SCHLUESSEL = "frei_zu_warm"


def pruefe(lage: Datenlage) -> list[Befund]:
    settings = get_settings()
    befunde: list[Befund] = []
    for zimmer in gaestezimmer(lage):
        if zimmer.soll_frei_c is None:
            continue
        tage = freie_tage(lage, zimmer)
        if tage < settings.frei_tage:
            continue
        stunden = freie_stunden(lage, zimmer.room_id)
        mittel = gewogenes_mittel(stunden)
        if mittel is None:
            continue
        grenze = zimmer.soll_frei_c + settings.frei_zu_warm_delta_k
        if mittel <= grenze:
            continue
        befunde.append(
            Befund(
                regel=SCHLUESSEL,
                schluessel=f"{SCHLUESSEL}:{zimmer.room_id}",
                titel=f"Freies Zimmer {zimmer.nummer} ist zu warm",
                befund=(
                    f"Zimmer {zimmer.nummer} war {tage} Tage frei und lag dabei im "
                    f"Mittel bei {grad(mittel)} — der Frei-Wert des Raumtyps "
                    f"{zimmer.raumtyp} ist {grad(zimmer.soll_frei_c)}."
                ),
                vorschlag=Vorschlag(
                    text=(
                        "Ursache klaeren, nicht den Frei-Wert senken: eine laufende "
                        "Uebersteuerung, eine Sperre, ein Geraet das nicht "
                        "schliesst — oder Waerme vom Nachbarzimmer, dann ist nichts "
                        "zu tun."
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
                tage_in_folge=tage,
                betroffene=(zimmer.nummer,),
                schwere=mittel - grenze,
                zahlen={
                    "freie_tage": str(tage),
                    "mittel_c": str(mittel),
                    "grenze_c": str(grenze),
                },
            )
        )
    return befunde


REGEL = Regel(
    schluessel=SCHLUESSEL,
    nummer=10,
    titel="Freies Zimmer zu warm",
    kategorie=Kategorie.SPAREN,
    umfang=Umfang.ZIMMER,
    pruefe=pruefe,
)

"""Regel 17: zwei Thermostate im Zimmer arbeiten gegeneinander.

Ein Zimmer mit zwei Heizkoerpern hat zwei Thermostate, und beide regeln
auf ihren **eigenen** Fuehler. Steht das eine dauernd weit offen und das
andere dauernd zu, misst eines von beiden etwas anderes als den Raum:
Sonne auf dem Fuehler, ein Vorhang davor, ein Schrank, oder ein
Heizkoerper hinter einer Verkleidung.

**Die Stunde mit beiden Geraeten.** Gezaehlt werden nur Stunden, in denen
**beide** gemeldet haben — eine Stunde mit einem Geraet sagt nichts ueber
ein Gegeneinander. Der Nenner sind diese gemeinsamen Stunden und nicht
alle.

**Offen und zu in derselben Stunde**, nicht im Mittel ueber das Fenster:
zwei Geraete, von denen eines morgens offen und das andere abends offen
ist, arbeiten nicht gegeneinander, sondern nacheinander.

**Zwei Geraete, nicht „mindestens zwei".** Bei dreien wird das hoechste
gegen das niedrigste gestellt; das ist dieselbe Frage, und der Befund
nennt die beiden Etiketten.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime

from heizung.auffaelligkeiten.basis import Befund, Kategorie, Regel, Umfang, Vorschlag, ZielArt
from heizung.auffaelligkeiten.datenlage import Datenlage, Geraetestunde
from heizung.auffaelligkeiten.helfer import anteil_pct
from heizung.config import get_settings

SCHLUESSEL = "thermostate_gegeneinander"


def pruefe(lage: Datenlage) -> list[Befund]:
    settings = get_settings()
    befunde: list[Befund] = []

    je_zimmer: dict[int, dict[datetime, list[Geraetestunde]]] = defaultdict(
        lambda: defaultdict(list)
    )
    for g in lage.geraetestunden:
        je_zimmer[g.room_id][g.stunde].append(g)

    for zimmer in lage.zimmer:
        if zimmer.thermostate < 2:
            continue
        stunden = je_zimmer.get(zimmer.room_id, {})
        gemeinsam = [
            werte
            for werte in stunden.values()
            if len([w for w in werte if w.ventil_pct is not None]) >= 2
        ]
        if not gemeinsam:
            continue
        gegen = [
            werte
            for werte in gemeinsam
            if max(w.ventil_pct or 0 for w in werte) >= settings.gegenlauf_offen_pct
            and min(w.ventil_pct for w in werte if w.ventil_pct is not None)
            <= settings.gegenlauf_zu_pct
        ]
        anteil = anteil_pct(len(gegen), len(gemeinsam))
        if anteil is None or anteil <= settings.gegenlauf_anteil_pct:
            continue
        befunde.append(
            Befund(
                regel=SCHLUESSEL,
                schluessel=f"{SCHLUESSEL}:{zimmer.room_id}",
                titel=f"Zimmer {zimmer.nummer}: zwei Thermostate gegeneinander",
                befund=(
                    f"In {len(gegen)} von {len(gemeinsam)} gemeinsamen Stunden "
                    f"({anteil} Prozent) stand in Zimmer {zimmer.nummer} ein "
                    f"Thermostat mindestens {settings.gegenlauf_offen_pct} Prozent "
                    f"offen, waehrend ein anderes hoechstens "
                    f"{settings.gegenlauf_zu_pct} Prozent offen war."
                ),
                vorschlag=Vorschlag(
                    text=(
                        "Platzierung pruefen: steht ein Fuehler in der Sonne, hinter "
                        "einem Vorhang oder in einer Nische. Solange die beiden "
                        "verschiedene Raeume messen, hilft keine Einstellung."
                    ),
                    ziel=f"Zimmer {zimmer.nummer}",
                    ziel_art=ZielArt.ZIMMER,
                    ziel_id=zimmer.room_id,
                ),
                kategorie=Kategorie.TECHNIK,
                umfang=Umfang.ZIMMER,
                zimmer=1,
                zimmer_gesamt=None,
                anteil_pct=anteil,
                tage_in_folge=None,
                betroffene=(zimmer.nummer,),
                zahlen={
                    "stunden_gegen": str(len(gegen)),
                    "stunden_gemeinsam": str(len(gemeinsam)),
                    "thermostate": str(zimmer.thermostate),
                },
            )
        )
    return befunde


REGEL = Regel(
    schluessel=SCHLUESSEL,
    nummer=17,
    titel="Zwei Thermostate gegeneinander",
    kategorie=Kategorie.TECHNIK,
    umfang=Umfang.ZIMMER,
    pruefe=pruefe,
)

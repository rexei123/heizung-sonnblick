"""Regel 15: eine Etage ist morgens kalt.

Einzelne kalte Zimmer sind Zimmer. Eine **halbe Etage**, die morgens
ihren Sollwert nicht erreicht, ist der Vorlauf: der Kessel kommt nach der
Nachtabsenkung nicht schnell genug hoch, oder der Strang dieser Etage
bekommt zu wenig. Beides ist Installateurssache, keine Einstellung.

**Je Tag und je Etage.** Ein einziger kalter Morgen kann ein kalter Tag
gewesen sein; gezaehlt wird, an wie vielen Morgen die halbe Etage betroffen
war, und wie viele davon aufeinanderfolgten.

**Und erst ab ``etage_morgens_min_tage`` Morgen ein Befund — seit dem
09.12.2026.** Bis dahin genuegte **ein** betroffener Morgen im Fenster.
Gemeldet wurden damit das Erdgeschoss und die zweite Etage mit je einem
Morgen von acht; das ist ein kalter Morgen und keine Etage, die morgens
kalt ist. Der Satz der Regel lautet „eine Etage ist morgens kalt", und
eine Etage, die an sieben von acht Morgen warm wird, ist das nicht. Die
Zahl steht in der Konfiguration, weil sie eine Abwaegung ist: hoeher
heisst spaeter merken, niedriger heisst oefter umsonst nachsehen.

**Die letzte Stunde vor der Grenze.** „Soll bis 8 Uhr nicht erreicht"
heisst: in der Stunde, die um 8 endet. Die Stunden davor duerfen kalt
sein — das ist die Absenkung, und sie ist gewollt.

**Nur belegte Zimmer.** Ein leeres Zimmer soll morgens kalt sein.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date

from heizung.auffaelligkeiten.basis import Befund, Kategorie, Regel, Umfang, Vorschlag
from heizung.auffaelligkeiten.datenlage import Datenlage, Zimmerstunde
from heizung.auffaelligkeiten.helfer import (
    anteil_pct,
    gruppenname,
    soll_verfehlt,
    tage_in_folge,
)
from heizung.config import get_settings

SCHLUESSEL = "etage_morgens_kalt"


def pruefe(lage: Datenlage) -> list[Befund]:
    settings = get_settings()
    befunde: list[Befund] = []

    for etage, zimmer in sorted(lage.gruppen("etage").items()):
        # Je Tag: wie viele belegte Zimmer der Etage waren morgens kalt.
        kalt_je_tag: dict[date, set[str]] = defaultdict(set)
        belegt_je_tag: dict[date, set[int]] = defaultdict(set)
        for z in zimmer:
            for tag, stunde in _morgenstunden(lage, z.room_id, settings.etage_morgens_bis_uhr):
                if not stunde.belegt:
                    continue
                verfehlt = soll_verfehlt(stunde)
                if verfehlt is None:
                    continue
                belegt_je_tag[tag].add(z.room_id)
                if verfehlt:
                    kalt_je_tag[tag].add(z.nummer)

        treffer = {
            tag: kalt_je_tag[tag]
            for tag, belegte in belegt_je_tag.items()
            if (a := anteil_pct(len(kalt_je_tag[tag]), len(belegte))) is not None
            and a >= settings.etage_morgens_anteil_pct
        }
        if len(treffer) < settings.etage_morgens_min_tage:
            continue
        schlimmster = max(treffer, key=lambda t: len(treffer[t]))
        name = gruppenname("etage", etage)
        befunde.append(
            Befund(
                regel=SCHLUESSEL,
                schluessel=f"{SCHLUESSEL}:{etage}",
                titel=f"{name} morgens kalt",
                befund=(
                    f"An {len(treffer)} von {len(belegt_je_tag)} Morgen hat mindestens "
                    f"die Haelfte der belegten Zimmer der {name} den Sollwert bis "
                    f"{settings.etage_morgens_bis_uhr} Uhr nicht erreicht — am "
                    f"{schlimmster.strftime('%d.%m.')} waren es "
                    f"{len(treffer[schlimmster])} von "
                    f"{len(belegt_je_tag[schlimmster])} Zimmern."
                ),
                vorschlag=Vorschlag(
                    text=(
                        f"Vorlauf und Strang der {name} pruefen lassen "
                        "(Installateur). Eine ganze Etage ist kein Zimmerproblem. "
                        "Bis dahin hilft, die Nachtabsenkung dieser Etage frueher "
                        "zu beenden — das verschiebt die Last, loest sie aber nicht."
                    ),
                    ziel=f"Vorlauf {name}",
                    # Kein Knopf: Vorlauf und Strang sind Hydraulik und
                    # stehen in keiner Einstellung. Die Nachtabsenkung
                    # einer **Etage** gibt es ebenfalls nicht — sie haengt
                    # am Raumtyp. Ein Knopf dorthin waere ein Umweg, der
                    # wie die Loesung aussieht.
                ),
                kategorie=Kategorie.KOMFORT,
                umfang=Umfang.GRUPPE,
                zimmer=len(treffer[schlimmster]),
                zimmer_gesamt=len(belegt_je_tag[schlimmster]),
                anteil_pct=anteil_pct(len(treffer[schlimmster]), len(belegt_je_tag[schlimmster])),
                tage_in_folge=tage_in_folge(treffer),
                betroffene=tuple(sorted({n for tag in treffer for n in treffer[tag]})),
                zahlen={
                    "morgen_mit_befund": str(len(treffer)),
                    "beobachtete_morgen": str(len(belegt_je_tag)),
                    "morgen_noetig": str(settings.etage_morgens_min_tage),
                    "bis_uhr": str(settings.etage_morgens_bis_uhr),
                },
            )
        )
    return befunde


def _morgenstunden(lage: Datenlage, room_id: int, bis_uhr: int) -> list[tuple[date, Zimmerstunde]]:
    """Je Ortszeit-Tag die **letzte** Stunde vor der Morgengrenze.

    Die letzte und nicht alle: gefragt ist, ob das Zimmer **bis** dahin
    warm geworden ist. Eine kalte Stunde um 04:00 ist die Absenkung.
    """
    je_tag: dict[date, Zimmerstunde] = {}
    for s in lage.stunden_von(room_id):
        if s.ort.hour >= bis_uhr:
            continue
        tag = s.ort.date()
        vorher = je_tag.get(tag)
        if vorher is None or s.ort.hour > vorher.ort.hour:
            je_tag[tag] = s
    return sorted(je_tag.items())


REGEL = Regel(
    schluessel=SCHLUESSEL,
    nummer=15,
    titel="Etage morgens kalt",
    kategorie=Kategorie.KOMFORT,
    umfang=Umfang.GRUPPE,
    pruefe=pruefe,
)

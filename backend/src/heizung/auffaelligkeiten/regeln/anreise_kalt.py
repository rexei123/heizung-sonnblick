"""Regel 8: bei Anreise ist es zu kalt.

Der erste Eindruck eines Gastes, und der einzige Moment, in dem eine
Heizungssteuerung sichtbar versagt: der Gast betritt um 14:00 ein
Zimmer, das noch nicht warm ist. Die Regel zaehlt, bei welchem Anteil
der Anreisen das passiert ist.

**Die Stunde der Ankunft** und nicht „irgendwann am Anreisetag": gefragt
ist der Zustand, als der Gast kam. Dass es um 18:00 warm wurde, hilft
dem ersten Eindruck nicht.

**Eine Stunde ohne Messwerte zaehlt nicht als kalt** und nicht als warm.
Sie faellt aus dem Nenner — ein unbekannter Zustand als Fehler zu
zaehlen waere derselbe Fehler wie ihn als Erfolg zu zaehlen, nur in die
andere Richtung.

**Die Gegenprobe zu Regel 7.** Beide Regeln betreffen dasselbe
Vorheizen, in entgegengesetzter Richtung. Erscheinen sie gleichzeitig,
ist nicht die Dauer falsch, sondern die Leistung reicht nicht — dann
ist Regel 14 (Ventil am Limit) die naechste Zeile, die man liest.
"""

from __future__ import annotations

from heizung.auffaelligkeiten.basis import Befund, Kategorie, Regel, Umfang, Vorschlag, ZielArt
from heizung.auffaelligkeiten.datenlage import Datenlage
from heizung.auffaelligkeiten.helfer import (
    anteil_pct,
    soll_verfehlt,
    stunde_bei,
    tage_in_folge,
    zahl,
)
from heizung.config import get_settings

SCHLUESSEL = "anreise_kalt"


def pruefe(lage: Datenlage) -> list[Befund]:
    settings = get_settings()
    beurteilt = 0
    kalt = []
    for a in lage.aufenthalte:
        if a.ankunft < lage.ab:
            continue
        stunde = stunde_bei(lage, a.room_id, a.ankunft)
        if stunde is None:
            continue
        verfehlt = soll_verfehlt(stunde)
        if verfehlt is None:
            continue
        beurteilt += 1
        if verfehlt:
            kalt.append((a, stunde))

    anteil = anteil_pct(len(kalt), beurteilt)
    if anteil is None or anteil < settings.anreise_kalt_anteil_pct:
        return []

    nummern = {z.room_id: z.nummer for z in lage.zimmer}
    fehlbetraege = [abstand for _, s in kalt if (abstand := s.abstand_k) is not None]
    schlimmster = min(fehlbetraege) if fehlbetraege else None
    return [
        Befund(
            regel=SCHLUESSEL,
            schluessel=SCHLUESSEL,
            titel="Bei Anreise zu kalt",
            befund=(
                f"Bei {len(kalt)} von {beurteilt} Anreisen war der Sollwert zur "
                f"Check-in-Zeit nicht erreicht ({anteil} Prozent)"
                + (
                    f", im schlechtesten Fall um {zahl(abs(schlimmster))} Grad."
                    if schlimmster is not None
                    else "."
                )
            ),
            vorschlag=Vorschlag(
                text=(
                    "Vorheizzeit verlängern. Steht gleichzeitig Regel 14 in der "
                    "Liste (Ventil am Limit, Soll verfehlt), reicht nicht die Zeit, "
                    "sondern die Leistung — dann ist mehr Vorlauf die falsche "
                    "Antwort."
                ),
                ziel="Vorheizen vor Check-in",
                ziel_art=ZielArt.ZEITEN,
            ),
            kategorie=Kategorie.KOMFORT,
            umfang=Umfang.GRUPPE,
            zimmer=len({a.room_id for a, _ in kalt}),
            zimmer_gesamt=beurteilt,
            anteil_pct=anteil,
            tage_in_folge=tage_in_folge(lage.ortszeit(a.ankunft).date() for a, _ in kalt),
            betroffene=tuple(sorted({nummern.get(a.room_id, "?") for a, _ in kalt})),
            zahlen={
                "anreisen": str(beurteilt),
                "zu_kalt": str(len(kalt)),
                "schlimmster_fehlbetrag_k": "" if schlimmster is None else str(schlimmster),
            },
        )
    ]


REGEL = Regel(
    schluessel=SCHLUESSEL,
    nummer=8,
    titel="Bei Anreise zu kalt",
    kategorie=Kategorie.KOMFORT,
    umfang=Umfang.GRUPPE,
    pruefe=pruefe,
)

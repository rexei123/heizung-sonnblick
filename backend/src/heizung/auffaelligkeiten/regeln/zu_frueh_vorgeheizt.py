"""Regel 7: zu frueh vorgeheizt.

Ein Zimmer, das um 14:00 warm sein soll und seit 09:00 warm **ist**, hat
fuenf Stunden lang fuer niemanden geheizt. Das ist die teuerste Art von
Verschwendung in einem Hotel, weil sie bei jeder Anreise wieder
auftritt.

**Wie der „erreicht"-Zeitpunkt bestimmt wird.** Gesucht ist nicht die
erste Stunde, in der der Sollwert einmal erreicht war, sondern die
frueheste Stunde, von der an er **durchgehend** bis zur Ankunft erreicht
blieb. Sonst wuerde ein einzelner warmer Ausschlag am Morgen — Sonne auf
dem Fuehler — als „seit 09:00 warm" gelesen.

**Der Median ueber die Anreisen** und nicht der groesste Vorlauf: eine
einzelne frueh angereiste Buchung, fuer die absichtlich frueher geheizt
wurde, ist kein Muster.

**Was die Regel nicht kann.** Sie sieht die Stunde, nicht die Minute
(``datenlage``, Rueckgrat). „Mehr als zwei Stunden zu frueh" ist damit
auf eine Stunde genau — und das ist die Groessenordnung, in der jemand
das Vorheizen auch einstellt.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal

from heizung.auffaelligkeiten.basis import Befund, Kategorie, Regel, Umfang, Vorschlag, ZielArt
from heizung.auffaelligkeiten.datenlage import Datenlage
from heizung.auffaelligkeiten.helfer import (
    STUNDE,
    dauer,
    gaestezimmer,
    median,
    soll_verfehlt,
    stunden_zwischen,
)
from heizung.config import get_settings

SCHLUESSEL = "zu_frueh_vorgeheizt"

#: Wie weit vor der Ankunft ueberhaupt gesucht wird. Zwoelf Stunden: ein
#: Vorheizen, das laenger vorher beginnt, ist kein Vorheizen mehr,
#: sondern ein Zimmer, das nie abgesenkt wurde — und das ist Regel 10.
SUCHFENSTER = timedelta(hours=12)


def pruefe(lage: Datenlage) -> list[Befund]:
    settings = get_settings()
    vorlaeufe: list[tuple[int, Decimal]] = []
    # Nur buchbare Zimmer. Ein Allgemeinbereich hat keine Anreise — heute
    # steht dort also ohnehin keine, und wenn doch einmal eine eingetragen
    # wird (Rezeption als „belegt" waehrend einer Veranstaltung), ist das
    # keine Ankunft, auf die vorgeheizt wird.
    buchbar = {z.room_id for z in gaestezimmer(lage)}
    for a in lage.aufenthalte:
        if a.room_id not in buchbar:
            continue
        if a.ankunft < lage.ab:
            # Eine Anreise vor dem Fenster: die Stunden davor kennt die
            # Datenlage nicht, der Vorlauf waere kuenstlich kurz.
            continue
        stunden = lage.stunden_von(a.room_id)
        if not stunden:
            continue
        vorlauf = _vorlauf_h(lage, a.room_id, a.ankunft)
        if vorlauf is not None:
            vorlaeufe.append((a.room_id, vorlauf))

    if not vorlaeufe:
        return []
    mitte = median([w for _, w in vorlaeufe])
    if mitte is None or mitte <= settings.vorheiz_vorlauf_h:
        return []

    betroffen = sorted(
        {
            z.nummer
            for z in gaestezimmer(lage)
            if z.room_id in {r for r, w in vorlaeufe if w > settings.vorheiz_vorlauf_h}
        }
    )
    ueber = (mitte - settings.vorheiz_vorlauf_h).quantize(Decimal("0.1"))
    return [
        Befund(
            regel=SCHLUESSEL,
            schluessel=SCHLUESSEL,
            titel="Zu früh vorgeheizt",
            befund=(
                f"Bei {len(vorlaeufe)} Anreisen war der Sollwert im Median "
                f"{dauer(mitte)} vor der Ankunft erreicht — "
                f"{dauer(ueber)} mehr als vorgesehen. "
                f"In {len(betroffen)} Zimmern lag der Vorlauf über der Grenze."
            ),
            vorschlag=Vorschlag(
                text=(
                    f"Vorheizzeit um etwa {dauer(ueber)} kürzen. Danach noch einmal "
                    "nachsehen: wird es bei Anreise zu kalt, meldet das Regel 8, "
                    "und beide Regeln zusammen zeigen das richtige Maß."
                ),
                ziel="Vorheizen vor Check-in",
                ziel_art=ZielArt.ZEITEN,
            ),
            kategorie=Kategorie.SPAREN,
            umfang=Umfang.GRUPPE,
            zimmer=len(betroffen),
            zimmer_gesamt=len({r for r, _ in vorlaeufe}),
            anteil_pct=None,
            tage_in_folge=None,
            betroffene=tuple(betroffen),
            zahlen={
                "anreisen": str(len(vorlaeufe)),
                "median_vorlauf_h": str(mitte),
                "grenze_h": str(settings.vorheiz_vorlauf_h),
            },
        )
    ]


def _vorlauf_h(lage: Datenlage, room_id: int, ankunft: datetime) -> Decimal | None:
    """Wie lange der Sollwert vor der Ankunft **durchgehend** erreicht war.

    Rueckwaerts von der Ankunft: die Kette bricht bei der ersten Stunde,
    in der das Soll verfehlt war. Eine Stunde ohne Messwerte bricht sie
    ebenfalls — „unbekannt" ist nicht „war warm" (Paragraph 5.79: eine
    Luecke als Erfolg zu lesen ist die teurere Richtung).
    """
    stunden = stunden_zwischen(lage, room_id, ankunft - SUCHFENSTER, ankunft)
    if not stunden:
        return None
    kette = 0
    erwartet = None
    for s in reversed(stunden):
        if erwartet is not None and s.stunde + STUNDE != erwartet:
            break  # Luecke in der Reihe
        if soll_verfehlt(s) is not False:
            break
        kette += 1
        erwartet = s.stunde
    return None if kette == 0 else Decimal(kette)


REGEL = Regel(
    # S1 vom 10.12.2026: schweigt, bis das Fenster hinter
    # ``steuerung_aktiv_ab`` liegt. Begruendung im Feld-Docstring.
    braucht_gesteuerte_daten=True,
    schluessel=SCHLUESSEL,
    nummer=7,
    titel="Zu früh vorgeheizt",
    kategorie=Kategorie.SPAREN,
    umfang=Umfang.GRUPPE,
    pruefe=pruefe,
)

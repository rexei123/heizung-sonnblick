"""Regel 5: eine Himmelsrichtung friert.

Nordzimmer bekommen keine Sonne. Wenn in ihnen doppelt so oft hochgedreht
wird wie in den Suedzimmern, ist nicht der hausweite Sollwert falsch —
dann braucht die Nordseite einen eigenen.

**Verglichen werden Gegenueberliegende**, Nord gegen Sued und Ost gegen
West, nicht jede Gruppe gegen die niedrigste. Der Grund ist die Aussage,
die der Vergleich tragen soll: Sonneneinstrahlung ist der Unterschied
zwischen gegenueberliegenden Seiten. „Nord gegen die schwaechste von
drei anderen" waere derselbe Quotient mit einer beliebigen Bezugsgroesse.

**Die Rate und nicht die Zahl.** Verglichen wird „Drehungen je belegtes
Zimmer", nicht die Summe der Drehungen. Hat ein Haus zwanzig Nord- und
fuenf Suedzimmer, gewinnt Nord jede Summe — und zwar ohne dass ein
einziger Gast gefroren haette.

**Null im Nenner ist kein Faktor.** Hat die Gegenseite gar nicht
gedreht, ist der Quotient nicht „unendlich", sondern nicht gebildet. Die
Regel meldet dann, wenn die eine Seite ueberhaupt genug Drehungen hat —
und der Befundsatz sagt „gegenueber keine".
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from heizung.auffaelligkeiten.basis import Befund, Kategorie, Regel, Umfang, Vorschlag
from heizung.auffaelligkeiten.datenlage import Datenlage, Gastdrehung, Zimmer
from heizung.auffaelligkeiten.helfer import gruppenname, tage_in_folge, zahl
from heizung.config import get_settings

SCHLUESSEL = "richtung_friert"

#: Die Paare, die sich gegenueberliegen. Nord gegen Sued, Ost gegen West
#: — und jedes Paar nur in **einer** Richtung geprueft, weil „Sued friert
#: doppelt so oft wie Nord" dieselbe Zeile zweimal waere.
PAARE = (("N", "S"), ("S", "N"), ("O", "W"), ("W", "O"))


@dataclass(frozen=True, slots=True)
class _Seite:
    """Was eine Himmelsrichtung im Fenster gezeigt hat."""

    zimmer: int
    drehungen: int
    zimmer_mit_drehung: int
    nummern: set[str]
    treffer: list[Gastdrehung]

    @property
    def rate(self) -> Decimal:
        """Drehungen je belegtes Zimmer (Modulkopf)."""
        if self.zimmer == 0:
            return Decimal(0)
        return (Decimal(self.drehungen) / Decimal(self.zimmer)).quantize(Decimal("0.01"))


def _rate(lage: Datenlage, zimmer: list[Zimmer], belegte: set[int]) -> _Seite | None:
    """Die Zahlen einer Seite — ``None``, wenn dort kein Zimmer belegt war."""
    ids = {z.room_id for z in zimmer} & belegte
    if not ids:
        return None
    treffer = [d for d in lage.drehungen if d.room_id in ids and d.drehung.hoch]
    mit = {d.room_id for d in treffer}
    return _Seite(
        zimmer=len(ids),
        drehungen=len(treffer),
        zimmer_mit_drehung=len(mit),
        nummern={z.nummer for z in zimmer if z.room_id in mit},
        treffer=treffer,
    )


def pruefe(lage: Datenlage) -> list[Befund]:
    settings = get_settings()
    gruppen = lage.gruppen("himmelsrichtung")
    belegte = lage.belegte_zimmer()
    befunde: list[Befund] = []

    for seite, gegen in PAARE:
        if seite not in gruppen or gegen not in gruppen:
            continue
        hier = _rate(lage, gruppen[seite], belegte)
        dort = _rate(lage, gruppen[gegen], belegte)
        if hier is None or dort is None or hier.rate == 0:
            continue
        if dort.rate > 0 and hier.rate < settings.richtung_faktor * dort.rate:
            continue
        name, gegenname = (
            gruppenname("himmelsrichtung", seite),
            gruppenname("himmelsrichtung", gegen),
        )
        faktor = None if dort.rate == 0 else (hier.rate / dort.rate).quantize(Decimal("0.1"))
        befunde.append(
            Befund(
                regel=SCHLUESSEL,
                schluessel=f"{SCHLUESSEL}:{seite}",
                titel=f"{name} friert",
                befund=(
                    f"Auf der {name} haben Gäste in "
                    f"{hier.zimmer_mit_drehung} von {hier.zimmer} belegten "
                    f"Zimmern hochgedreht, zusammen {hier.drehungen} Mal; "
                    f"auf der {gegenname} in {dort.zimmer_mit_drehung} von "
                    f"{dort.zimmer} Zimmern {dort.drehungen} Mal — "
                    + (
                        f"das {zahl(faktor)}-fache je Zimmer."
                        if faktor is not None
                        else "auf der Gegenseite keine einzige."
                    )
                ),
                vorschlag=Vorschlag(
                    text=(
                        "Soll der betroffenen Zimmer anheben — sie stehen "
                        "unten als Links. Nicht den hausweiten Wert: sonst "
                        f"wird die {gegenname} mitgeheizt, die ihn nicht "
                        "braucht."
                    ),
                    ziel="Soll je Zimmer",
                    # Kein Knopf, und das ist der Befund des Betreibers vom
                    # 10.12.2026: hier stand „Eigenen Sollwert für die Zimmer
                    # der Nordseite setzen" samt dem Ziel „Sollwert
                    # Nordseite" — **eine Einstellung, die es nicht gibt.**
                    # Ein Sollwert je Himmelsrichtung existiert im System
                    # nicht; verstellt wird er je Zimmer (Zimmer-Detailseite)
                    # oder je Raumtyp. Der Vorschlag nennt deshalb den Weg,
                    # den es gibt, und die betroffenen Zimmer stehen als
                    # Links darunter. Ein Knopf auf **ein** Zimmer wäre eine
                    # Auswahl, die niemand getroffen hat (Paragraph 5.79).
                ),
                kategorie=Kategorie.KOMFORT,
                umfang=Umfang.GRUPPE,
                zimmer=hier.zimmer_mit_drehung,
                zimmer_gesamt=hier.zimmer,
                anteil_pct=None,
                tage_in_folge=tage_in_folge(d.tag for d in hier.treffer),
                betroffene=tuple(sorted(hier.nummern)),
                zahlen={
                    "rate_hier": str(hier.rate),
                    "rate_gegen": str(dort.rate),
                    "faktor": "" if faktor is None else str(faktor),
                },
            )
        )
    return befunde


REGEL = Regel(
    schluessel=SCHLUESSEL,
    nummer=5,
    titel="Eine Himmelsrichtung friert",
    kategorie=Kategorie.KOMFORT,
    umfang=Umfang.GRUPPE,
    pruefe=pruefe,
)

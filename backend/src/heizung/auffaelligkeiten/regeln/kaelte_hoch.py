"""Regel 6: bei Kaelte wird mehr hochgedreht (braucht Wetter).

Wird an Frosttagen doppelt so oft hochgedreht wie an milden, haelt die
Anlage den Sollwert bei Kaelte nicht — oder der Sollwert ist bei Kaelte
zu niedrig, weil der Raum sich kaelter anfuehlt, als das Thermometer
sagt (kalte Waende strahlen Waerme ab, die Luft ist warm).

**Zwei Gruppen mit Abstand dazwischen.** Frost ist unter
``frost_grenze_c`` (-5 Grad), mild ueber ``mild_grenze_c`` (0 Grad). Der
Streifen zwischen beiden zaehlt zu **keiner** Gruppe. Ein einziger
Schnitt bei -2,5 Grad haette zwei Gruppen, die sich an der Grenze
beruehren — und ein Tag mit -2,6 Grad waere „Frost", einer mit -2,4
„mild". Das ist keine Unterscheidung, das ist eine Rundung.

**Die Rate je belegtem Zimmer und Tag**, nicht die Summe der Drehungen.
Frosttage sind selten; eine Summe wuerde sie immer verlieren.

**Braucht Wetter.** Ohne genug Messtage urteilt die Regel nicht, und die
Oberflaeche sagt „sammelt Daten" (``dienst``, Wetter-Gate). Die
Entscheidung darueber steht **nicht** hier: eine Regel, die ihr eigenes
Gate prueft, prueft es beim naechsten Mal anders.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from heizung.auffaelligkeiten.basis import Befund, Kategorie, Regel, Umfang, Vorschlag, ZielArt
from heizung.auffaelligkeiten.datenlage import Datenlage
from heizung.auffaelligkeiten.helfer import tage_in_folge, zahl
from heizung.config import get_settings

SCHLUESSEL = "kaelte_hoch"


@dataclass(frozen=True, slots=True)
class _Lager:
    """Ein Wetter-Lager: wie viele Tage, wie viele Drehungen."""

    tage: set[date]
    drehungen: int
    zimmer: set[int]

    @property
    def rate(self) -> Decimal:
        """Drehungen je Tag. ``0`` Tage heisst „kein Lager", nicht „keine Rate"."""
        if not self.tage:
            return Decimal(0)
        return (Decimal(self.drehungen) / Decimal(len(self.tage))).quantize(Decimal("0.01"))


def pruefe(lage: Datenlage) -> list[Befund]:
    settings = get_settings()
    frost = _lager(lage, kalt=True)
    mild = _lager(lage, kalt=False)
    if not frost.tage or not mild.tage or frost.drehungen == 0:
        return []
    if mild.rate > 0 and frost.rate < settings.kaelte_faktor * mild.rate:
        return []

    faktor = None if mild.rate == 0 else (frost.rate / mild.rate).quantize(Decimal("0.1"))
    nummern = tuple(sorted(z.nummer for z in lage.zimmer if z.room_id in frost.zimmer))
    return [
        Befund(
            regel=SCHLUESSEL,
            schluessel=SCHLUESSEL,
            titel="Bei Kälte wird mehr hochgedreht",
            befund=(
                f"An {len(frost.tage)} Frosttagen (unter {zahl(settings.frost_grenze_c)} Grad) "
                f"wurde {frost.drehungen} Mal hochgedreht, an {len(mild.tage)} milden Tagen "
                f"(über {zahl(settings.mild_grenze_c)} Grad) {mild.drehungen} Mal — "
                + (
                    f"das {zahl(faktor)}-fache je Tag."
                    if faktor is not None
                    else "an milden Tagen keine einzige."
                )
            ),
            vorschlag=Vorschlag(
                text=(
                    "Sollwert bei Frost anheben — entweder von Hand an kalten Tagen "
                    "oder, wenn das Muster bleibt, hausweit um einen halben Grad. "
                    "Vorher prüfen, ob die Anlage den Sollwert an diesen Tagen "
                    "überhaupt erreicht (Unterreiter Ventile)."
                ),
                ziel="Sollwert bei Frost",
                ziel_art=ZielArt.TEMPERATUREN,
            ),
            kategorie=Kategorie.KOMFORT,
            umfang=Umfang.GRUPPE,
            zimmer=len(frost.zimmer),
            zimmer_gesamt=len(lage.belegte_zimmer()),
            anteil_pct=None,
            tage_in_folge=tage_in_folge(frost.tage),
            betroffene=nummern,
            zahlen={
                "rate_frost": str(frost.rate),
                "rate_mild": str(mild.rate),
                "faktor": "" if faktor is None else str(faktor),
                "frosttage": str(len(frost.tage)),
                "milde_tage": str(len(mild.tage)),
            },
        )
    ]


def _lager(lage: Datenlage, *, kalt: bool) -> _Lager:
    """Die Tage eines Lagers und die Drehungen an ihnen.

    Die Tage kommen aus dem **Wetter** und nicht aus den Drehungen: ein
    Frosttag ohne Drehung ist ein Frosttag und gehoert in den Nenner.
    Sonst waere die Rate immer gleich hoch, egal wie viele kalte Tage es
    gab.
    """
    settings = get_settings()
    tage = {
        tag
        for tag, wetter in lage.aussentage.items()
        if wetter.mittel_c is not None
        and (
            wetter.mittel_c < settings.frost_grenze_c
            if kalt
            else wetter.mittel_c > settings.mild_grenze_c
        )
    }
    treffer = [d for d in lage.drehungen if d.drehung.hoch and d.tag in tage]
    return _Lager(tage=tage, drehungen=len(treffer), zimmer={d.room_id for d in treffer})


REGEL = Regel(
    schluessel=SCHLUESSEL,
    nummer=6,
    titel="Bei Kälte wird mehr hochgedreht",
    kategorie=Kategorie.KOMFORT,
    umfang=Umfang.GRUPPE,
    pruefe=pruefe,
    braucht_wetter=True,
)

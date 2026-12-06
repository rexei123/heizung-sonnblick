"""Regel 16: viele Ventile sind zu, die Raeume bleiben warm.

Wenn in vier von zehn belegten Zimmern das Ventil die halbe Zeit
geschlossen ist und die Raeume trotzdem ueber dem Soll liegen, kommt
mehr Waerme ins Haus als bestellt. Die Zimmer koennen sich nicht
wehren — ihre Ventile sind schon zu. Dann ist die **Heizkurve** zu hoch,
und das ist eine Einstellung am Kessel, nicht an der Steuerung.

**Die Zahl der Zimmer und nicht der Geraete.** Ein Zimmer mit zwei
Thermostaten wuerde doppelt zaehlen, und ein Haus mit vielen
Doppel-Zimmern saehe schlimmer aus als eines mit denselben Zuständen und
einem Geraet je Zimmer.

**Der Nenner sind die belegten Zimmer.** Ein leeres Zimmer, das ueber
seinem Frei-Wert liegt, ist Regel 10 — dort ist es ein eigener Befund und
hier kein Beitrag zur Heizkurve.

**Dieselben Zahlen wie der Unterreiter „Ventile"**
(``services/ventile``), damit Liste und Auffaelligkeit nicht
auseinanderlaufen.
"""

from __future__ import annotations

from heizung.auffaelligkeiten.basis import Befund, Kategorie, Regel, Umfang, Vorschlag
from heizung.auffaelligkeiten.datenlage import Datenlage
from heizung.auffaelligkeiten.helfer import anteil_pct, kelvin, median
from heizung.config import get_settings
from heizung.services import ventile as ventile_dienst

SCHLUESSEL = "ventile_zu_warm"


def pruefe(lage: Datenlage) -> list[Befund]:
    settings = get_settings()
    belegte = lage.belegte_zimmer()
    if not belegte:
        return []
    zeilen = [
        z
        for z in ventile_dienst.zu_warm(lage.ventile, schwelle_pct=settings.ventil_anteil_pct)
        if z.room_id in belegte
    ]
    zimmer = {z.room_id: z.zimmer for z in zeilen}
    anteil = anteil_pct(len(zimmer), len(belegte))
    if anteil is None or anteil < settings.ventile_zu_zimmer_anteil_pct:
        return []

    ueberschuss = median([z.zu_warm_delta_k for z in zeilen if z.zu_warm_delta_k is not None])
    return [
        Befund(
            regel=SCHLUESSEL,
            schluessel=SCHLUESSEL,
            titel="Viele Ventile zu, Raeume bleiben warm",
            befund=(
                f"In {len(zimmer)} von {len(belegte)} belegten Zimmern "
                f"({anteil} Prozent) war das Ventil mindestens "
                f"{settings.ventil_anteil_pct} Prozent der Messwerte hoechstens "
                f"{settings.ventil_zu_pct} Prozent offen, und der Raum lag dabei "
                f"ueber seinem Soll"
                + (f" — im Median um {kelvin(ueberschuss)}." if ueberschuss else ".")
            ),
            vorschlag=Vorschlag(
                text=(
                    "Heizkurve senken (Installateur). Die Zimmer koennen nicht "
                    "weniger nehmen — ihre Ventile sind bereits zu. Danach Regel 14 "
                    "im Auge behalten: wird die Kurve zu weit gesenkt, erscheinen "
                    "dort Zimmer, die ihr Soll nicht mehr erreichen."
                ),
                ziel="Heizkurve",
                # Kein Knopf: die Heizkurve steht am Kessel und ist
                # Sache des Installateurs. Diese Anlage hat keine
                # Einstellung dafuer, und ein Knopf, der irgendwohin
                # fuehrt, waere schlimmer als keiner.
            ),
            kategorie=Kategorie.SPAREN,
            umfang=Umfang.GRUPPE,
            zimmer=len(zimmer),
            zimmer_gesamt=len(belegte),
            anteil_pct=anteil,
            tage_in_folge=None,
            betroffene=tuple(sorted(zimmer.values())),
            zahlen={
                "geraete": str(len(zeilen)),
                "median_ueberschuss_k": "" if ueberschuss is None else str(ueberschuss),
            },
        )
    ]


REGEL = Regel(
    schluessel=SCHLUESSEL,
    nummer=16,
    titel="Viele Ventile zu, Raeume warm",
    kategorie=Kategorie.SPAREN,
    umfang=Umfang.GRUPPE,
    pruefe=pruefe,
)

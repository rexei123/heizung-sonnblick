"""Regel 18: viele Batterien sind gleichzeitig schwach.

Ein schwaches Geraet ist ein Handgriff, fuenf schwache Geraete sind ein
Gang durchs Haus. Die Regel sagt nicht, dass eine Batterie leer ist —
das sagt das Abzeichen am Geraet. Sie sagt, dass sich ein **Sammeltausch**
lohnt, und das ist eine Aussage ueber die Anzahl.

**Dieselbe Grenze wie das Abzeichen** (``battery_ok_min_v``, 2,9 V) und
derselbe 24-Stunden-Median (``services/battery_health``). Eine eigene
Grenze hier waere ein Geraet, das in der Liste als schwach steht und am
Abzeichen als in Ordnung (Paragraph 5.73).

**Der Median und nicht der letzte Messwert.** Ein einzelner Einbruch
unter Motorlast ist keine leere Batterie — genau daran lag der
Fehlbefund zu Geraet 001 am 29.09.2026.

**„unbekannt" zaehlt nicht mit.** Ein Geraet ohne genug Messwerte ist
keine schwache Batterie, und es in die Zahl zu nehmen hiesse, einen
Sammeltausch mit Geraeten zu begruenden, von denen man nichts weiss.
"""

from __future__ import annotations

from heizung.auffaelligkeiten.basis import Befund, Kategorie, Regel, Umfang, Vorschlag, ZielArt
from heizung.auffaelligkeiten.datenlage import Datenlage
from heizung.auffaelligkeiten.helfer import zahl
from heizung.config import get_settings

SCHLUESSEL = "batterien_schwach"


def pruefe(lage: Datenlage) -> list[Befund]:
    settings = get_settings()
    schwach = {
        device_id: urteil
        for device_id, urteil in lage.batterien.items()
        if urteil.median_v is not None and urteil.median_v <= settings.battery_ok_min_v
    }
    if len(schwach) < settings.batterie_sammeltausch_min:
        return []

    nummern = _zimmer_je_geraet(lage, set(schwach))
    niedrigster = min(u.median_v for u in schwach.values() if u.median_v is not None)
    return [
        Befund(
            regel=SCHLUESSEL,
            schluessel=SCHLUESSEL,
            titel="Mehrere Batterien gleichzeitig schwach",
            befund=(
                f"{len(schwach)} Thermostate liegen im 24-Stunden-Median bei "
                f"höchstens {zahl(settings.battery_ok_min_v)} Volt, das niedrigste "
                f"bei {zahl(niedrigster)} Volt."
            ),
            vorschlag=Vorschlag(
                text=(
                    "Sammeltausch einplanen: ein Gang durchs Haus statt fünf "
                    "einzelner. Getauscht wird nach der Betriebsregel — bei drei "
                    "Stunden Funkstille sofort, sonst beim nächsten Rundgang."
                ),
                ziel="Batterietausch",
                # Die Liste und nicht ein Geraet: der Vorschlag ist
                # der Sammelgang, nicht der einzelne Tausch.
                ziel_art=ZielArt.GERAETE,
            ),
            kategorie=Kategorie.TECHNIK,
            umfang=Umfang.GERAET,
            zimmer=len(nummern),
            zimmer_gesamt=None,
            anteil_pct=None,
            tage_in_folge=None,
            betroffene=tuple(sorted(nummern)),
            zahlen={
                "geraete": str(len(schwach)),
                "niedrigster_median_v": str(niedrigster),
                "grenze_v": str(settings.battery_ok_min_v),
            },
        )
    ]


def _zimmer_je_geraet(lage: Datenlage, device_ids: set[int]) -> set[str]:
    """Die Zimmernummern der Geraete — aus den Ventilzeilen.

    Dieselbe Quelle, die auch die Oberflaeche nennt; eine eigene Abfrage
    nur fuer Nummern waere eine zweite Zuordnung Geraet zu Zimmer. Ein
    Geraet, das im Fenster nichts gemeldet hat, fehlt hier — und das ist
    richtig: dann ist seine Stufe ohnehin „unbekannt".
    """
    return {z.zimmer for z in lage.ventile if z.device_id in device_ids}


REGEL = Regel(
    schluessel=SCHLUESSEL,
    nummer=18,
    titel="Batterien gleichzeitig schwach",
    kategorie=Kategorie.TECHNIK,
    umfang=Umfang.GERAET,
    # Diese Regel fasst **selbst** zusammen: „mehrere Batterien
    # gleichzeitig schwach" ist ein Befund ueber viele Geraete und nicht
    # einer je Geraet. Eine Buendelung daraus waere eine Karte mit einem
    # einzigen Posten und einem schlechteren Titel (``Regel.buendelt``).
    sammelt_selbst=True,
    pruefe=pruefe,
)

"""Die Registry: alle zwanzig Regeln, in der Reihenfolge der Spezifikation.

Eine Liste und kein Selbst-Finden ueber das Dateisystem. Der Unterschied
ist nicht Geschmack: eine Regel, die durch ein Verzeichnis-Durchsuchen
dazukommt, kommt auch durch eine halbfertige Datei dazu — und eine, die
beim Umbenennen verschwindet, verschwindet still. Hier steht sie als
Zeile, und wer eine Wetter-Regel ergaenzt, aendert zwei Dateien: seine
eigene und diese.

Die Nummern sind die der Spezifikation vom 05.12.2026 und bleiben, auch
wenn eine Regel spaeter entfaellt — sie sind die Sprache, in der das
Handbuch und der Betreiber ueber die Regeln sprechen.
"""

from __future__ import annotations

from heizung.auffaelligkeiten.basis import Regel
from heizung.auffaelligkeiten.regeln import (
    anreise_kalt,
    batterien_schwach,
    etage_morgens_kalt,
    frei_ventil_offen,
    frei_zu_warm,
    heizbedarf_hoch,
    kaelte_hoch,
    kuehlt_schnell_aus,
    lueften_reinigung,
    nach_abreise_warm,
    nachts_runter,
    panel_dauernd_ein,
    richtung_friert,
    tags_hoch,
    tags_runter,
    thermostate_gegeneinander,
    ventil_am_limit,
    ventile_zu_warm,
    zimmer_immer_hoch,
    zu_frueh_vorgeheizt,
)

#: Alle Regeln, nach Nummer.
REGELN: tuple[Regel, ...] = (
    tags_hoch.REGEL,
    tags_runter.REGEL,
    nachts_runter.REGEL,
    zimmer_immer_hoch.REGEL,
    richtung_friert.REGEL,
    kaelte_hoch.REGEL,
    zu_frueh_vorgeheizt.REGEL,
    anreise_kalt.REGEL,
    nach_abreise_warm.REGEL,
    frei_zu_warm.REGEL,
    frei_ventil_offen.REGEL,
    lueften_reinigung.REGEL,
    kuehlt_schnell_aus.REGEL,
    ventil_am_limit.REGEL,
    etage_morgens_kalt.REGEL,
    ventile_zu_warm.REGEL,
    thermostate_gegeneinander.REGEL,
    batterien_schwach.REGEL,
    panel_dauernd_ein.REGEL,
    heizbedarf_hoch.REGEL,
)

#: Die Regeln, aus denen ein **Tipp** werden kann (Spezifikation D).
#:
#: Die Spezifikation nennt sie einzeln: Gast-Komfort bei 1, 4, 5 und 8,
#: grosser Spareffekt bei 3, 7 und 16. Das ist **nicht** dasselbe wie
#: „alle mit Kategorie KOMFORT oder SPAREN" — Regel 2 (tagsueber runter)
#: spart auch, aber wenig, und Regel 10 (freies Zimmer zu warm) ist ein
#: Einzelfall und keine Hausentscheidung. Die Kachel zeigt drei Zeilen;
#: was dort steht, soll etwas aendern.
#:
#: Als Nummern und nicht als Kategorie, damit die Auswahl sichtbar ist
#: und nicht aus einer Einordnung folgt, die jemand spaeter aus einem
#: anderen Grund verschiebt.
TIPP_NUMMERN: frozenset[int] = frozenset({1, 3, 4, 5, 7, 8, 16})


def nach_schluessel(schluessel: str) -> Regel | None:
    """Die Regel zu einem Schluessel — oder ``None``.

    ``None`` statt einer Ausnahme: ein weggeklickter Eintrag kann auf eine
    Regel zeigen, die es nicht mehr gibt (Umbau, Umbenennung). Das ist
    kein Fehler, sondern ein alter Eintrag, und er wird uebergangen.
    """
    return next((r for r in REGELN if r.schluessel == schluessel), None)


def tipp_faehig(regel: Regel) -> bool:
    return regel.nummer in TIPP_NUMMERN


__all__ = ["REGELN", "TIPP_NUMMERN", "nach_schluessel", "tipp_faehig"]

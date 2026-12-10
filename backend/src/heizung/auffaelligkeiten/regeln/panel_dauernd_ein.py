"""Regel 19: ein Infrarot-Panel laeuft dauernd auf voller Leistung.

Ein Relais, das in den Stunden mit Heizwunsch neunzig Prozent der Zeit
eingeschaltet ist und den Sollwert trotzdem nicht haelt, ist am Ende
seiner Leistung. Zwei Antworten sind moeglich, und beide sind
Entscheidungen des Betreibers: den Sollwert dieses Raums senken, oder
mehr Leistung einbauen.

**Nur die Stunden mit Heizwunsch.** In einer Stunde, in der der Raum warm
genug war, ist ein niedriger Einschaltanteil richtig und sagt nichts —
diese Stunden in den Nenner zu nehmen wuerde jedes Panel unauffaellig
machen (``relais_verlauf.Zonenbericht.stunden_mit_heizwunsch``).

**Der Anteil nach erfasster Zeit gewichtet**, nicht als Mittel der
Stundenwerte: eine Stunde mit zehn erfassten Minuten zaehlte darin so
schwer wie eine volle, und am Fensterrand sind die Stunden immer kurz
(dieselbe Rechnung wie im Relais-Verlauf, dort die Begruendung).

**Soll verfehlt gehoert dazu.** Ein Panel, das dauernd laeuft und den
Raum **haelt**, ist richtig ausgelegt — nur knapp. Ohne diese Bedingung
waere die Regel eine Liste aller Panels im Winter.
"""

from __future__ import annotations

from decimal import Decimal

from heizung.auffaelligkeiten.basis import Befund, Kategorie, Regel, Umfang, Vorschlag, ZielArt
from heizung.auffaelligkeiten.datenlage import Datenlage
from heizung.auffaelligkeiten.helfer import anteil_pct
from heizung.config import get_settings
from heizung.services.relais_verlauf import Zonenbericht

SCHLUESSEL = "panel_dauernd_ein"


def pruefe(lage: Datenlage) -> list[Befund]:
    settings = get_settings()
    befunde: list[Befund] = []
    for zone in lage.relaiszonen:
        mit_wunsch = zone.stunden_mit_heizwunsch
        if not mit_wunsch:
            continue
        anteil = _anteil_mit_heizwunsch(zone)
        if anteil is None or anteil < settings.relais_dauer_anteil_pct:
            continue
        befunde.append(
            Befund(
                regel=SCHLUESSEL,
                schluessel=f"{SCHLUESSEL}:{zone.zone_id}",
                titel=f"Panel {zone.zone_name} laeuft dauernd",
                befund=(
                    f"In {zone.zimmer} ({zone.zone_name}) war das Panel in den "
                    f"{len(mit_wunsch)} Stunden mit Heizwunsch {anteil} Prozent der "
                    "erfassten Zeit eingeschaltet und hat den Sollwert dabei nicht "
                    "erreicht."
                ),
                vorschlag=Vorschlag(
                    text=(
                        "Zwei Wege, und es ist eine Entscheidung: Sollwert dieses "
                        "Raums senken, oder mehr Leistung einbauen. Ein Panel, das "
                        "dauernd laeuft, wird durch keine Einstellung schneller."
                    ),
                    ziel=f"Zone {zone.zone_name}",
                    # Die Zone ist keine eigene Seite — die
                    # Sollwerte eines Raums stehen auf seiner.
                    ziel_art=ZielArt.ZIMMER,
                    ziel_id=zone.room_id,
                ),
                kategorie=Kategorie.TECHNIK,
                umfang=Umfang.GERAET,
                zimmer=1,
                zimmer_gesamt=None,
                anteil_pct=anteil,
                tage_in_folge=None,
                betroffene=(zone.zimmer,),
                schwere=Decimal(anteil),
                zahlen={
                    "stunden_mit_heizwunsch": str(len(mit_wunsch)),
                    "anteil_ein_pct": str(anteil),
                    "relais": ", ".join(zone.relais),
                },
            )
        )
    return befunde


def _anteil_mit_heizwunsch(zone: Zonenbericht) -> int | None:
    """Einschaltanteil **nur** ueber die Stunden mit Heizwunsch.

    ``Zonenbericht.anteil_gesamt`` rechnet ueber alle Stunden; gefragt ist
    hier der Anteil in den Stunden, in denen geheizt werden sollte. Die
    Gewichtung ist dieselbe — nach erfasster Zeit, nicht je Stunde.
    """
    stunden = [s for s in zone.stunden_mit_heizwunsch if s.ein_prozent is not None]
    minuten = sum(s.erfasste_minuten for s in stunden)
    if not minuten:
        return None
    gewichtet = sum(s.ein_prozent * s.erfasste_minuten for s in stunden if s.ein_prozent)
    return anteil_pct(round(gewichtet), 100 * minuten)


REGEL = Regel(
    schluessel=SCHLUESSEL,
    nummer=19,
    titel="Panel laeuft dauernd",
    kategorie=Kategorie.TECHNIK,
    umfang=Umfang.GERAET,
    pruefe=pruefe,
)

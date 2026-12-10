"""Regel 9: das Zimmer heizt nach der Abreise weiter.

Nach dem Check-out soll ein Zimmer absenken. Steht das Ventil zwei
Stunden spaeter noch offen, hat entweder die Belegungsliste die Abreise
nicht gemeldet, oder eine Uebersteuerung laeuft weiter, oder das Geraet
hat den Befehl nicht bekommen.

**Zwei Stunden Nachlauf sind absichtlich erlaubt** und nicht null: das
Zimmer wird gereinigt, und niemand soll bei offenem Fenster in einem
kalten Zimmer Betten machen. Erst danach ist offene Heizung ohne Zweck.

**Nur wenn nicht gleich wieder belegt.** Faellt in dieselbe Stunde eine
neue Anreise, heizt das Zimmer fuer den naechsten Gast — das ist kein
Befund, sondern Vorheizen (und wenn es zu frueh ist, sagt es Regel 7).

**Einzelzimmer-Regel.** Ein einziges Zimmer, das nach jeder Abreise
weiterheizt, ist der Fall, um den es geht; eine Groessen-Schranke wuerde
ihn verschlucken.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from heizung.auffaelligkeiten.basis import Befund, Kategorie, Regel, Umfang, Vorschlag, ZielArt
from heizung.auffaelligkeiten.datenlage import Datenlage
from heizung.auffaelligkeiten.helfer import (
    STUNDE,
    dauer,
    gaestezimmer,
    ist_belegt,
    stunden_zwischen,
    tage_in_folge,
)
from heizung.config import get_settings

SCHLUESSEL = "nach_abreise_warm"


def pruefe(lage: Datenlage) -> list[Befund]:
    settings = get_settings()
    nachlauf = timedelta(hours=float(settings.nach_abreise_stunden))
    befunde: list[Befund] = []

    for zimmer in gaestezimmer(lage):
        treffer = []
        for a in lage.aufenthalte_von(zimmer.room_id):
            if not (lage.ab <= a.abreise < lage.bis):
                continue
            # Bis Mitternacht Ortszeit des Abreisetags: danach ist ein
            # offenes Ventil kein „Nachlauf" mehr, sondern Regel 11.
            ende = min(_mitternacht_nach(lage, a.abreise), lage.bis)
            for s in stunden_zwischen(lage, zimmer.room_id, a.abreise + nachlauf, ende):
                if s.ventil_pct is None or s.ventil_pct <= settings.nach_abreise_ventil_pct:
                    continue
                if ist_belegt(lage, zimmer.room_id, s.stunde) or ist_belegt(
                    lage, zimmer.room_id, s.stunde + STUNDE - timedelta(seconds=1)
                ):
                    continue
                treffer.append(s)
        if not treffer:
            continue
        hoechstes = max(s.ventil_pct or 0 for s in treffer)
        befunde.append(
            Befund(
                regel=SCHLUESSEL,
                schluessel=f"{SCHLUESSEL}:{zimmer.room_id}",
                titel=f"Zimmer {zimmer.nummer} heizt nach der Abreise weiter",
                befund=(
                    f"In Zimmer {zimmer.nummer} stand das Ventil nach dem Check-out "
                    f"in {len(treffer)} Stunden noch über "
                    f"{settings.nach_abreise_ventil_pct} Prozent offen, "
                    f"im Höchstwert {hoechstes} Prozent — "
                    f"und zwar mehr als {dauer(settings.nach_abreise_stunden)} nach "
                    "der Abreise, also nach der Reinigungszeit."
                ),
                vorschlag=Vorschlag(
                    text=(
                        "Drei Dinge nachsehen, in dieser Reihenfolge: steht die "
                        "Abreise in der Belegungsliste, läuft noch eine "
                        "Übersteuerung, hat das Gerät den Befehl bestätigt."
                    ),
                    ziel=f"Zimmer {zimmer.nummer}",
                    ziel_art=ZielArt.ZIMMER,
                    ziel_id=zimmer.room_id,
                ),
                kategorie=Kategorie.SPAREN,
                umfang=Umfang.ZIMMER,
                zimmer=1,
                zimmer_gesamt=None,
                anteil_pct=None,
                tage_in_folge=tage_in_folge(s.ort.date() for s in treffer),
                betroffene=(zimmer.nummer,),
                schwere=Decimal(len(treffer)),
                zahlen={
                    "stunden": str(len(treffer)),
                    "hoechste_oeffnung_pct": str(hoechstes),
                },
            )
        )
    return befunde


def _mitternacht_nach(lage: Datenlage, zeitpunkt: datetime) -> datetime:
    """Ortszeit-Mitternacht des Folgetags, als Zeitpunkt in UTC.

    In Ortszeit gerechnet und dann zurueckgewandelt: „bis Mitternacht"
    heisst die Mitternacht, die der Mensch meint (Paragraph 5.65).
    """
    ort = lage.ortszeit(zeitpunkt)
    naechster = (ort + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return naechster.astimezone(UTC)


REGEL = Regel(
    schluessel=SCHLUESSEL,
    nummer=9,
    titel="Heizt nach der Abreise weiter",
    kategorie=Kategorie.SPAREN,
    umfang=Umfang.ZIMMER,
    pruefe=pruefe,
)

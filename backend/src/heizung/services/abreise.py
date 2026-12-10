"""Wann eine Abreise die Uebersteuerung beendet (09.12.2026).

**Eine Frage, eine Stelle.** Zwei Haken haengen am Belegungsabgleich und
stellen dieselbe Frage: ``override_pms_hook.auto_revoke_on_checkout``
widerruft die Uebersteuerungen, ``gast_sperre.loese_bei_checkout`` loest
die Sperre „bis Check-out". Beide hatten die Bedingung wortgleich im
eigenen Rumpf stehen. Eine Bedingung an zwei Stellen ist eine Wahrheit,
die beim ersten Nachjustieren auseinanderlaeuft (Paragraph 5.53) -- und
genau das ist hier schon einmal passiert, siehe unten.

**Der Befund, der dieses Modul noetig macht.** Im Kopf von
``override_pms_hook`` steht seit Sprint 20f: „ein Override endet mit
jeder Abreise, ohne Ausnahme." Dafuer wurde damals das Gnaden-Fenster
von vier Stunden entfernt. Die Bedingung selbst verlangt aber den
Uebergang nach ``VACANT`` -- und den gibt es nur, wenn fuer das Zimmer
**keine** weitere Buchung vorliegt. Liegt eine vor, liefert
``occupancy_service.derive_room_status`` ``RESERVED``, und der Haken
greift nicht. Im belegten Haus ist das der Normalfall, die Anreise
desselben Tages um 14:00 eingeschlossen.

Die Folge: eine Gast-Uebersteuerung (``device_manual``, 24 Stunden ab
der Drehung) ueberlebt die Abreise, und Schicht 3 der Engine wendet sie
auf ein freies Zimmer an, ohne nach dem Status zu fragen
(``rules/engine.layer_manual_override``). Freies Zimmer auf dem
Wunschwert des abgereisten Gastes, bis zu 24 Stunden. Die Untersuchung
dazu steht in ``docs/status/2026-12-09-anreise-abreise-untersuchung.md``
mit allen Fundstellen.

**Warum ein Schalter und nicht einfach die Bedingung.** Das ist eine
Aenderung an der Steuerlogik mit Wirkung auf den Befehlspfad zum Gerät.
Sie wird in einem belegten Haus eingeschaltet, nicht ausgeliefert: mit
``ABREISE_BEENDET_UEBERSTEUERUNG=false`` -- der Vorgabe -- verhaelt sich
das System **buchstaeblich** wie vorher, und das ist die erste
Mutationsprobe. Der Weg zum Einschalten und zurueck steht in RUNBOOK
Paragraph 10bp.

**Was dieses Modul nicht tut.** Es sendet nichts und entscheidet keinen
Sollwert. Es beantwortet eine Frage ueber zwei Statuswerte. Was aus dem
Widerruf folgt, entscheidet die naechste Engine-Bewertung -- mit
Hysterese, Entprellen und Bestaetigung wie jeder andere Sollwert
(Paragraph 0 S4).
"""

from __future__ import annotations

from heizung.config import Settings, get_settings
from heizung.models.enums import RoomStatus


def ist_abreise(
    previous_status: RoomStatus,
    new_status: RoomStatus,
    *,
    settings: Settings | None = None,
) -> bool:
    """Beendet dieser Statuswechsel den Aufenthalt eines Gastes?

    ``True`` heisst: der Gast ist gegangen, und was ihm gehoerte, endet
    jetzt. Drei Faelle, und jeder hat seinen Grund:

    * **``OCCUPIED -> VACANT``** -- immer ``True``. Das ist der Weg, den
      es seit Sprint 9.9 gibt, und er bleibt unberuehrt.
    * **``OCCUPIED -> RESERVED``** -- ``True`` nur bei eingeschaltetem
      Schalter. Fachlich ist es dieselbe Abreise; unterschieden hat sie
      bisher allein, ob schon jemand Neues gebucht hat.
    * **alles andere** -- ``False``. Das schliesst ``OCCUPIED ->
      CLEANING`` ein: der Reinigungsstatus wird von Hand gesetzt, und
      eine Uebersteuerung daran zu beenden waere eine neue Entscheidung
      und keine Luecke (der Belegungsabgleich erzeugt diesen Uebergang
      ohnehin nicht, ``sync_room_status`` haelt bei ``CLEANING`` an).

    Ein **ueberlappender** Aufenthalt loest nichts aus, und das ist
    richtig: dort bleibt das Zimmer ``OCCUPIED``, der Statuswechsel
    tritt gar nicht ein. Diese Funktion sieht ihn deshalb nie.

    ``settings`` ist fuer die Tests da. Im Betrieb wird die Vorgabe
    gelesen, und zwar ueber ``get_settings`` -- ein zweiter Weg zum
    Schalter waere ein zweiter Schalter.
    """
    if previous_status != RoomStatus.OCCUPIED:
        return False
    if new_status == RoomStatus.VACANT:
        return True
    if new_status != RoomStatus.RESERVED:
        return False
    s = settings if settings is not None else get_settings()
    return s.abreise_beendet_uebersteuerung


__all__ = ["ist_abreise"]

# 09.12.2026 — Die Abreise beendet die Übersteuerung (Schalter, Vorgabe aus)

**Migration additiv:** keine Migration.
**Handbuch: angepasst** — Glossar und Zimmer-Detailseite behaupteten,
eine Sperre „bis Check-out" ende mit der Abreise. Das stimmt heute nur,
wenn danach nichts gebucht ist; beide Stellen sagen das jetzt, samt dem
Handgriff bis zur Behebung.

Punkt 3 der Rückmeldung vom 09.12.2026, freigegeben nach der
Untersuchung in `docs/status/2026-12-09-anreise-abreise-untersuchung.md`.
**Nicht gemergt, nicht eingeschaltet.**

## Der Befund in einem Satz

Die beiden Abreise-Haken am Belegungsabgleich verlangten den Übergang
`OCCUPIED -> VACANT`; den gibt es nur ohne weitere Buchung. Liegt eine
vor — am Abreisetag der Normalfall —, lautet der abgeleitete Status
`RESERVED`, und eine Gast-Übersteuerung überlebt die Abreise bis zum
Ende ihrer eigenen 24 Stunden. Schicht 3 der Engine wendet sie an, ohne
nach dem Status zu fragen.

## Was geändert ist

| Datei | Änderung |
| --- | --- |
| `services/abreise.py` | **neu.** `ist_abreise(vorher, nachher)` — die Frage, einmal |
| `services/override_pms_hook.py` | Bedingung → `ist_abreise`; der Doku-Drift im Modul-Kopf ist aufgelöst |
| `services/gast_sperre.py` | dieselbe Bedingung → dieselbe Funktion |
| `config.py` | `abreise_beendet_uebersteuerung: bool = False` |
| `.env.example` | der Schalter mit Begründung |
| `docs/RUNBOOK.md` | **§10bp** — belegen, einschalten, prüfen, zurück |
| `tests/test_abreise_schalter.py` | **neu**, 25 Proben |
| Handbuch | Glossar, Zimmer-Detailseite (`stand: 2026-12-09`) |

**Eine Frage, eine Stelle.** Die Bedingung stand wortgleich in beiden
Haken, und genau deshalb blieb der Widerspruch zum Modul-Kopf vierzehn
Monate unentdeckt: wer eine der beiden Stellen liest, sieht keinen
Widerspruch, und wer den Kopf liest, sieht keine Bedingung (§5.53,
§5.20). `test_beide_haken_lesen_dieselbe_stelle` hält das fest.

**Der aufgelöste Drift.** Im Kopf von `override_pms_hook` stand seit
Sprint 20f: „ein Override endet mit jeder Abreise, ohne Ausnahme." Dafür
wurde damals das Gnaden-Fenster von vier Stunden entfernt — für einen
Fall, in dem die Regel ohnehin nicht wirkte. Der Satz steht weiter da,
mit der Korrektur darunter: gestrichen wäre die Geschichte weg, und die
ist der Grund, warum die Lücke so lange gehalten hat (§5.77).

## Die Proben

25, davon 18 ohne Datenbank. Die Hälfte prüft, dass **nichts** passiert:

* **Vorgabe aus.** Geprüft wird das Feld in `Settings`, nicht
  `get_settings()` — sonst prüfte der Test die Umgebung statt die
  Auslieferung.
* **Schalter aus = das Verhalten von vorher.** Übersteuerung überlebt,
  kein Protokolleintrag; Sperre bleibt stehen, kein Funkbefehl.
* **Der Schalter öffnet einen Übergang, nicht alle.** Sieben
  Statuspaare, mit eingeschaltetem Schalter alle `False` —
  `OCCUPIED -> CLEANING` ausdrücklich darunter.
* **`OCCUPIED -> VACANT` bleibt unberührt**, mit und ohne Schalter.
* **Die Grenzen an der Uhr**, durch `sync_room_status`: um 10:00 noch
  belegt, um 11:00 reserviert und widerrufen, um 13:00 reserviert, um
  14:00 wieder belegt.
* **Zeitumstellung**, beide Richtungen (29.03. und 25.10.2026): die
  Abreise liegt um 11:00 **Ortszeit**, auch an diesen zwei Tagen.
* Die 73 Tests der vier betroffenen Dateien laufen **unverändert** grün
  (§5.47).

**Keine Vorrichtung aus den echten Verläufen von 104/103/310**, und das
ist bewusst: die Abfrage ist nicht gelaufen. Nachgebaut ist die **Form**
des Falls — Abreise 11:00, Anreise 14:00, dasselbe Zimmer, Übersteuerung
von 09:00 über 24 Stunden. Eine Vorrichtung mit erfundenen Zeiten, die
„aus den echten Daten" heißt, wäre schlimmer als eine ehrliche (§5.68).

## Was der Schalter nicht tut

Er sendet nichts. Der Widerruf ändert den Sollwert der nächsten
Engine-Bewertung, und die entscheidet über einen Downlink wie immer — mit
Hysterese, Entprellen und Bestätigung (§0 S4). Wer nach dem Einschalten
eine Welle erwartet, erwartet das Falsche.

Und er nimmt den Rückweg nicht zurück: bereits widerrufene
Übersteuerungen bleiben widerrufen. Das steht im RUNBOOK, weil es die
einzige Stelle ist, an der der Rückweg nicht vollständig ist.

## Was offen bleibt

* **Die Abfrage** (`docs/sql/2026-12-09-anreise-abreise-befund.sql`) —
  sie gehört vor das Einschalten, nicht danach.
* **Die Wirkung in Heizstunden** — Block 5 der Abfrage.
* **Regel 7** (`zu_frueh_vorgeheizt`) misst nicht, was ihr Name sagt.
  Befund im Untersuchungsbericht, eigener PR.

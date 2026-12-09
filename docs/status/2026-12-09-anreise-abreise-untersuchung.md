# 09.12.2026 — Steuerung Anreise/Abreise: die Untersuchung

**Migration additiv:** keine Migration. Dieser Eintrag ändert **kein
Verhalten** — er beantwortet Punkt 10 des Sammelauftrags und sagt, was
Punkt 11 davon noch braucht.

**Handbuch: nicht nötig**, weil nichts am Verhalten und nichts an der
Oberfläche geändert ist.

**Das Ergebnis in zwei Sätzen.** Drei der vier Regeln aus Punkt 11 sind
**schon gebaut** — Anreise 14:00, Abreise 11:00, beide Zeiten auf der
Seite Hotel einstellbar. Die vierte ist eine echte Lücke, und sie
erklärt die Befunde: **eine Gast-Übersteuerung endet nicht mit der
Abreise, wenn für das Zimmer eine weitere Buchung vorliegt.**

## 10b — wie die Engine eine Belegung ohne Uhrzeit behandelt

Die Belegungsliste von Casablanca nennt **Tage**, keine Uhrzeiten. Der
Import setzt sie auf Ortszeit-Zeitpunkte, und die Zeiten stehen in der
Datenbank, nicht im Code:

| Was | Wo | Vorgabe |
| --- | --- | --- |
| Anreise | `global_config.default_checkin_time` (Migration 0022) | 14:00 Ortszeit |
| Abreise | `global_config.default_checkout_time` | 11:00 Ortszeit |
| gelesen von | `occupancy_import_service._load_tz_and_times` (Zeile 224) | |
| Rückfall ohne Singleton-Zeile | `DEFAULT_CHECKIN_LOCAL` / `DEFAULT_CHECKOUT_LOCAL` (Zeilen 71/72) | 14:00 / 11:00 |
| einstellbar | `frontend/src/app/einstellungen/hotel/page.tsx` (Zeilen 38–57) | Seite **Hotel** |

Daraus folgt für den Belegungsstatus
(`occupancy_service.derive_room_status`, Zeilen 156–201):

* **belegt** (`OCCUPIED`), sobald `check_in <= jetzt < check_out` — am
  Anreisetag also **ab 14:00**;
* am Abreisetag **ab 11:00 nicht mehr belegt**;
* `RESERVED`, wenn es **irgendeine** aktive Belegung mit `check_in >
  jetzt` gibt — das ist der Punkt, an dem 10a hängt;
* `VACANT` nur, wenn es **keine** künftige Belegung gibt.

Nachgezogen wird die Spalte alle 60 Sekunden
(`celery_app.py`, `sync-room-statuses-every-60s`, Zeile 147). Die
Verzögerung zwischen 11:00 und dem Statuswechsel ist also höchstens eine
Minute — sie ist **nicht** die Ursache der Befunde.

### Das Vorheizen gibt es schon

`engine.layer_temporal_override`, Zeile 541 ff.: liegt der Status auf
`RESERVED` und steht eine nächste Belegung an, gilt

```
check_in − preheat_minutes_before_checkin <= jetzt < check_in
    -> Sollwert = t_occupied, Grund PREHEAT_CHECKIN
```

Die Vorheizzeit kommt aus der Regel-Hierarchie
(`preheat_minutes_before_checkin`, Zimmer → Raumtyp → Haus), nicht aus
einer Konstante. Gerechnet wird mit `timedelta` auf zeitzonenbewussten
Zeitpunkten und damit unempfindlich gegen die Zeitumstellung.

**Punkt 11, erste und zweite Regel, sind damit erfüllt**, und zwar
genau so, wie der Auftrag sie beschreibt. Ein zweiter Weg daneben wäre
eine zweite Wahrheit über denselben Zeitpunkt (§5.53).

## 10a — warum das Ventil im freien Zimmer offen stand

Die Kette, Glied für Glied, jedes mit Fundstelle:

1. **Der Gast dreht am Vicki.** Meldet das Gerät die Handverstellung
   (`0x28`), legt `device_adapter` eine Übersteuerung an — Quelle
   `DEVICE_MANUAL`, Ablauf **24 Stunden ab der Drehung**
   (`device_adapter.py`, Zeile 718 →
   `override_service.compute_expires_at`, Zeile 285 ff.).
   Dasselbe gilt für eine Eingabe des Personals mit „24 Stunden"
   (`FRONTEND_24H`).

2. **Der Gast reist ab**, 11:00 Ortszeit.

3. **Der Statuswechsel findet statt, aber nicht nach `VACANT`.** Liegt
   für das Zimmer eine weitere Buchung vor — im belegten Haus der
   Normalfall, auch die Anreise desselben Tages um 14:00 —, liefert
   `derive_room_status` **`RESERVED`** (Zeile 199).

4. **Die beiden Abreise-Haken greifen nicht.** Beide verlangen
   ausdrücklich den Übergang nach `VACANT`:

   * `override_pms_hook.auto_revoke_on_checkout`, **Zeile 96**:
     `if previous_status != OCCUPIED or new_status != VACANT: return 0`
   * `gast_sperre.loese_bei_checkout`, **Zeile 89**: dieselbe Bedingung

   Die Übersteuerung bleibt also stehen, bis ihre eigenen 24 Stunden
   ablaufen. Eine „bis Check-out" gesetzte Gast-Sperre bleibt ebenfalls
   stehen.

5. **Die Engine wendet sie an, ohne nach dem Status zu fragen.**
   `engine.layer_manual_override` holt die aktive Übersteuerung
   (Zeile 677) und setzt ihren Wert; gefiltert wird nur nach
   `revoked_at IS NULL` und `expires_at > jetzt`
   (`override_service.get_active`, Zeilen 789–791). Layer 1 hätte für
   `RESERVED` den Frei-Sollwert geliefert (Zeile 275 ff.) — Layer 3
   liegt darüber.

6. **Ergebnis:** ein freies Zimmer auf dem Wunschwert des abgereisten
   Gastes, Ventil offen, bis zu 24 Stunden nach dessen letzter Drehung.

### Warum das ein Widerspruch im eigenen Haus ist

Im Kopf von `override_pms_hook.py` steht seit Sprint 20f:

> „Die fachliche Regel des Hotels ist eindeutig: **ein Override endet mit
> jeder Abreise, ohne Ausnahme.**"

Das Gnaden-Fenster von vier Stunden wurde damals genau deshalb entfernt.
Die Bedingung in Zeile 96 ist aber nie mitgewandert — und sie macht die
Regel gerade in dem Fall unwirksam, für den das Fenster gedacht war:
Abreise 11:00, Anreise 14:00, dasselbe Zimmer. Im Kopf von
`device_adapter` steht der Satz, der sich darauf verlässt: „Dass der
Override den Check-out jetzt überleben kann, ist kein Versehen: beendet
wird er dann von `auto_revoke_on_checkout`."

Das ist ein Doku-Drift in der Steuerlogik und damit ein Fall für §0 S1
und §0.1 Pflicht-Stop 3 — gemeldet, nicht nebenbei geändert.

### Was diese Kette erklärt — und was nicht

Sie erklärt `nach_abreise_warm` (31 Fälle) und `frei_ventil_offen` (23)
in genau der Form, in der sie gemeldet wurden: viele Zimmer,
stundenlang, nach einer Abreise.

**Sie ist damit nicht bewiesen.** Bewiesen ist, dass der Code es
zulässt; ob es in 104, 103 und 310 **so** war, sagt nur die Datenbank
(§5.68). Die Abfrage dafür steht unten — read-only, drei `SELECT`, keine
Änderung.

Zwei weitere Ursachen aus dem Auftrag sind damit **nicht**
ausgeschlossen und je nach Ergebnis der Abfrage noch zu prüfen:

* **das Gerät bestätigt den Sollwert nicht** (Class A, Bestätigungskette
  in `downlink_adapter` / `control_command`) — dann stünde in
  `control_command` ein gesendeter, aber unbestätigter Wert;
* **die Hysterese** hält einen Downlink zurück — dann stünde im
  Engine-Trace ein `hysteresis`-Eintrag ohne gesendeten Befehl.

Beide hinterlassen eine andere Spur als die Übersteuerung, und die
Abfrage holt alle drei in einem Durchgang.

## Die Abfrage für 10a (read-only, auf dem Server)

Drei Blöcke, nur `SELECT`. Nichts wird geschrieben, nichts gesendet.
Zeiten in Ortszeit, damit 11:00 und 14:00 als solche zu lesen sind.

```sql
-- 1. Belegungen der drei Zimmer, letzte 7 Tage
SELECT r.number,
       o.id,
       o.check_in  AT TIME ZONE 'Europe/Vienna' AS anreise_ort,
       o.check_out AT TIME ZONE 'Europe/Vienna' AS abreise_ort,
       o.is_active, o.source
  FROM occupancy o JOIN room r ON r.id = o.room_id
 WHERE r.number IN ('104','103','310')
   AND o.check_out > now() - interval '7 days'
 ORDER BY r.number, o.check_in;

-- 2. Uebersteuerungen derselben Zimmer, letzte 7 Tage
SELECT r.number, m.id, m.source, m.setpoint,
       m.created_at AT TIME ZONE 'Europe/Vienna' AS angelegt_ort,
       m.expires_at AT TIME ZONE 'Europe/Vienna' AS laeuft_ab_ort,
       m.revoked_at AT TIME ZONE 'Europe/Vienna' AS widerrufen_ort,
       m.revoked_reason
  FROM manual_override m JOIN room r ON r.id = m.room_id
 WHERE r.number IN ('104','103','310')
   AND m.created_at > now() - interval '7 days'
 ORDER BY r.number, m.created_at;

-- 3. Stundenbild: Soll, Ist, Ventil, und was gesendet wurde
SELECT r.number,
       time_bucket('1 hour', s.time) AT TIME ZONE 'Europe/Vienna' AS stunde_ort,
       round(avg(s.temperature)::numeric, 1) AS ist,
       round(avg(s.setpoint)::numeric, 1)    AS soll_geraet,
       round(avg(s.valve_position)::numeric) AS ventil_pct,
       count(*)                              AS messwerte
  FROM sensor_reading s
  JOIN device d ON d.id = s.device_id
  JOIN heating_zone hz ON hz.id = d.heating_zone_id
  JOIN room r ON r.id = hz.room_id
 WHERE r.number IN ('104','103','310')
   AND s.time > now() - interval '7 days'
 GROUP BY 1, 2
 ORDER BY 1, 2;
```

**Was die Antwort entscheidet.** Steht in Block 2 eine Zeile mit
`source = device_manual`, `revoked_at IS NULL` und einem `expires_at`
**nach** der Abreise aus Block 1, ist die Kette aus 10a belegt. Steht
dort nichts, ist sie ausgeschlossen, und die Ursache liegt bei der
Bestätigung oder der Hysterese — dann sagt Block 3, ob das Gerät den
Sollwert je übernommen hat.

## 11 — was noch zu bauen ist, und was nicht

| Regel aus dem Auftrag | Stand |
| --- | --- |
| Anreisetag belegt ab Check-in 14:00 minus Vorheizzeit | **gebaut** (Import + `layer_temporal_override`) |
| Abreisetag ab Check-out 11:00 gilt als frei | **gebaut** (`derive_room_status`) |
| Check-in/Check-out zentral einstellbar (Seite Hotel) | **gebaut** (Migration 0022, Seite Hotel) |
| Gast-Übersteuerung endet spätestens mit Check-out | **Lücke** — siehe 10a |

Der Vorschlag für die Lücke, hinter einem Schalter mit Vorgabe **aus**:

* **Neue Einstellung** `abreise_beendet_uebersteuerung: bool = False`
  (`config.Settings`, also `.env` — keine Migration, kein Feld in der
  Oberfläche, solange sie aus ist).
* **Wirkung, wenn an:** die beiden Haken greifen auch beim Übergang
  `OCCUPIED -> RESERVED`, nicht nur nach `VACANT`. Eine Zeile je Haken,
  beide an derselben Stelle wie heute — kein neuer Taktgeber, kein
  zweiter Weg, der dasselbe Ereignis erkennen müsste (§5.53).
* **Wirkung, wenn aus:** buchstäblich das heutige Verhalten. Das ist die
  erste Mutationsprobe.
* **Weitere Proben:** Abreise 11:00 mit Folgebuchung 14:00 → die
  Übersteuerung ist um 11:00 widerrufen, `revoked_reason =
  auto_revoke_on_checkout`, und die Protokollzeile steht; Abreise ohne
  Folgebuchung → unverändert (der Weg nach `VACANT` greift schon heute);
  überlappende Buchung → das Zimmer bleibt `OCCUPIED`, nichts wird
  widerrufen; Zeitumstellung an einem Abreisetag.
* **Was der Schalter nicht tut:** er sendet nichts von sich aus. Der
  Widerruf ändert den Sollwert der nächsten Engine-Bewertung, und die
  entscheidet über einen Downlink wie immer — mit Hysterese und
  Bestätigung (S4).

**Warum das nicht in diesem PR steht.** Es ist eine Änderung an der
Steuerlogik mit Wirkung auf den Befehlspfad zum Gerät, und drei
Pflicht-Stops aus §0.1 greifen: Nummer 1 (der Auftrag beschreibt etwas
anderes, nämlich drei Regeln, die es schon gibt), Nummer 3 (Doku-Drift
in der Steuerlogik) und Nummer 9 (S1-Verdacht). Die Untersuchung steht
deshalb hier, und der Handgriff wartet auf die Freigabe.

## Die Wirkung, abschätzbar aber nicht geschätzt

Der Auftrag verlangt eine Abschätzung der Wirkung in gesparten
Heizstunden je Tag. Sie steht hier **nicht**, und zwar nicht aus
Nachlässigkeit: die Zahl ist genau die Summe aus Block 3 der Abfrage
oben — Ventilstunden in freien Zimmern nach einer Abreise, über sieben
Tage, geteilt durch sieben. Ohne diese Abfrage wäre jede Zahl hier eine
Erfindung mit zwei Nachkommastellen (§5.68).

Die Größenordnung lässt sich dagegen eingrenzen: die 31 Befunde
„heizt nach der Abreise weiter" sind Zimmer-Tage, jeder mit mindestens
der Schwelle `nach_abreise_stunden` an Stunden. Was davon auf diese
Ursache entfällt, sagt Block 2.

## Was offen bleibt

* Die Abfrage selbst — sie braucht einen Zugang zum Server und damit
  die Freigabe des Betreibers.
* Der Handgriff aus Punkt 11, hinter dem Schalter.
* **Das RUNBOOK bekommt seinen Abschnitt erst mit dem Handgriff.** Ein
  Einschalt-Rezept für einen Schalter, den es noch nicht gibt, wäre eine
  Anleitung ins Leere.

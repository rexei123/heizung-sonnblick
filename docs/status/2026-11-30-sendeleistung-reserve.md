# 30.11.2026 — Sendeleistung freigeben (`installation_margin` 20 → 30)

**Stand:** PR offen, nichts gemergt, nichts ausgerollt. Rollout und
Kontrolle: RUNBOOK §10bl. `max_dr` bleibt bei **2**.

**Der Anlass** ist die Messung vom 30.11.2026, zwei Tage nach dem
Rollout der Datenraten-Grenze (§10bj, Statuseintrag vom 27.11.). Die
Grenze hat getan, was sie sollte — und einen zweiten Mechanismus
scharfgeschaltet, der an der entgegengesetzten Hälfte des Hauses
schadet.

## 1. Der Befund — zwei Hälften, gegenläufig

Fairer Vergleich über je 48 Stunden, vor und nach dem 28.11. 07:50
(Ortszeit), Verlust als Anteil der **erwarteten** Frames:

| Gerät | vorher | nachher |
|---|---|---|
| 004 | 44 % | **12 %** |
| 001 | 37 % | **16 %** |
| 109 Panel | 33 % | **7 %** |
| 027 | 22 % | **3 %** |
| 091 | 0,7 % | **15 %** |
| 095 | 0 % | **12 %** |
| 044 | 0 % | **11 %** |
| 108 Relais | 3,5 % | **12,3 %** |

**Der erste Teil der Tabelle ist der Erfolg der Grenze**, und er ist
größer als erwartet: das Fenster vom 27.11. umfasste 720 Stunden und
nannte für 004 25 %, für 001 22 %. Über die letzten 48 Stunden davor
waren es 44 und 37 %. Die Problemgeräte waren schlechter, als der
Langzeit-Durchschnitt zeigte.

**Der zweite Teil ist der Preis**, und er war nicht eingeplant.

## 2. Die Ursache — am Code belegt, an den Daten gemessen

### a) Was der Algorithmus bei gedeckelter Datenrate tut

`chirpstack/chirpstack` am Tag **v4.17.0**, `src/adr/default.rs`,
Zeile 29–45:

```rust
if nb_step > 0 {
    if dr < max_dr {
        dr += 1;
    } else if tx_power_index < max_tx_power_index {
        // Decrease the tx-power.
        // (note that an increase in index decreases the tx-power)
        tx_power_index += 1;
    }
    nb_step -= 1;
} else {
    tx_power_index = tx_power_index.saturating_sub(1);
    nb_step += 1;
}
```

Die Funktion ruft sich danach selbst auf (Zeile 47–53) — **ein
Durchlauf verbraucht alle Schritte.** Steht ein Gerät auf
`dr == max_dr`, wird jeder positive Schritt zur Leistungsabsenkung. Für
EU868 sind acht Stufen definiert (`lrwn/src/region/eu868.rs:679`:
`tx_power_offsets: vec![0, -2, -4, -6, -8, -10, -12, -14]`), also bis
zu **14 dB**.

Der Weg zurück steht unter einer Bedingung, die der Weg nach unten nicht
hat (Zeile 179–183):

```rust
// In case of negative steps the ADR algorithm will increase the TxPower
// if possible. To avoid up / down / up / down TxPower changes, wait until
// we have at least the required number of uplink history elements.
if n_step < 0 && self.get_history_count(req) != self.required_history_count() {
    return Ok(resp);
}
```

`get_history_count` zählt nur Einträge **mit der aktuellen**
`tx_power_index` (Zeile 61–66), `required_history_count` ist **20**
(Zeile 56–58), und die Vorgeschichte hält höchstens 20 Einträge, einen
je empfangenem, nicht wiederholtem Uplink (`uplink/data.rs:838–879`).
**Gesenkt wird sofort und mehrstufig, gehoben erst nach 20 Meldungen**
— bei sechs Meldungen je Stunde nach 3 h 20 min, bei 15 % Verlust nach
knapp vier Stunden.

### b) Warum es bis zur letzten Stufe ging — und das ist Code, nicht Messung

Die Schrittzahl rechnet auf `get_max_snr` (Zeile 68–78), dem
**höchsten** SNR der letzten 20 Meldungen. Nach der ersten Absenkung
stehen dort noch 19 Einträge aus der Zeit **vor** ihr. Die Rechnung
sieht die Dämpfung also mit mehreren Uplinks Verzögerung, und bis die
Vorgeschichte durchgelaufen ist, kommt bei jedem Uplink ein weiterer
Schritt dazu. Das Ergebnis ist ein Überschwingen bis an die Untergrenze
— gemessen ist dieses Ergebnis, der Weg dorthin ist aus dem Code
abgeleitet.

Dieselbe Funktion erklärt, warum nichts von selbst zurückkommt: in der
Vorgeschichte stehen nur **angekommene** Meldungen. Je stärker ADR
dämpft, desto stärker ist die Auswahl auf die guten Augenblicke
verzerrt. `snr_max` bleibt hoch, `n_step` bleibt bei null, und der
Verlust, den die Dämpfung erzeugt, erreicht den Algorithmus nur über
`get_nb_trans` — also über Wiederholungen, die zusätzliche Sendezeit
kosten.

### c) Was die Daten sagen

Gemessen am 30.11.2026, aus dem ChirpStack-Protokoll
(`LinkADRReq acknowledged`) und aus unserer Datenbank:

| Gerät | `tx_power_index` | RSSI-Median |
|---|---|---|
| 010, 044, 095 | **7** (14 dB unter voll) | −10 bis −15 dB |
| 091 | **6** (12 dB) | −10 bis −15 dB |
| 001, 004, 108 | **0** (volle Leistung) | unverändert |

Dieselbe Richtung zeigen 060, 009, 040, 092 und 031. **Die Trennung ist
scharf:** jedes Gerät, das vorher gut war, hat Leistung verloren; jedes
Problemgerät steht unverändert auf Stufe 0 — es hatte nie Reserve
abzugeben.

**Die Bilanz der Grenze, je Gerät.** Der Schritt von SF7 auf SF10
bringt 7,5 dB Empfindlichkeit (Schwelle −7,5 → −15,0 dB,
`config.rs:917–930`). Wer dafür 14 dB Sendeleistung abgibt, steht
**6,5 dB schlechter** als vorher — und das ist die Erklärung für den
Sprung von 0 auf 15 %. Eine frühere Schätzung ging von 4 bis 6 dB
Dämpfung aus und kam damit auf eine Verbesserung; die Messung hat das
widerlegt, weil die Dämpfung an die Untergrenze gelaufen ist (Abschnitt
b).

## 3. Die Zahl — eine Ungleichung, nicht eine Wahl

Kein positiver Schritt bei DR2 heißt

```
snr_max - (-15) - installation_margin < 3
```

also **`installation_margin > snr_max + 12`**. Je Gerät verlangt das
`floor(snr_max + 12) + 1`; der größte Wert im Haus war am 30.11. **27**
(088, 090, 064, 065). Daraus folgt für das stärkste Gerät ein `snr_max`
zwischen +14 und +15 dB.

| Reserve | deckt `snr_max` bis | Folge |
|---|---|---|
| 20 (bis 29.11.) | unter +8 dB | alles darüber dämpft, bis an die Untergrenze |
| 25 | unter +13 dB | die vier stärksten Geräte dämpfen weiter |
| **30** | **unter +18 dB** | kein Gerät dämpft, drei dB Luft |

**Gerechnet wird am Maximum, nicht am Median.** Der Auftrag nannte „die
SNR-Mediane"; der Algorithmus liest `get_max_snr`. Eine Rechnung am
Median setzte die Reserve systematisch zu klein an — das wäre ein
Befund-Anschein ohne Befund (§5.68).

**Warum 30 und nicht 27.** 27 ist der kleinste Wert, der heute reicht,
und reicht genau bis zum heute gemessenen Maximum. Drei dB Luft sind ein
Schritt des Algorithmus; ohne sie fängt das erste Gerät wieder an,
Leistung abzugeben, sobald sein bestes SNR um einen Schritt steigt — und
das passiert, sobald die Leistung zurück ist.

**Und warum 30 am 27.11. verworfen wurde.** Damals bremste die Reserve
**beides**: Datenrate und Leistung, denn eine hohe Reserve hält auch die
Datenrate unten. Seit `max_dr = 2` ist die Datenrate gesetzt, und das
Festnageln der Leistung ist nicht mehr Nebeneffekt, sondern Absicht.
Damit passt sich von drei Größen nur noch `nbTrans` an — eine Regel in
einem Satz statt zweier Regler, die gegeneinander arbeiten (§0 S6).

**Die Batterie** kostet das rund 0,2 mAh am Tag gegen über 2000 mAh im
Paar. Der Ventilmotor kostet mehr.

## 4. Was offen bleibt — die Sendezeit

Die Geräte senden seit dem 28.11. mit 371 ms statt 57 ms, die
Kanalbelegung ist von 0,34 auf 2,24 % gestiegen (4,49 % bei `nbTrans`
2, Rechnung im Statuseintrag vom 27.11.). **Die Reserve gibt die
Leistung zurück, sie macht die Meldungen nicht kürzer.**

Bleibt nach dem Rollout bei allen Geräten gleichmäßig ein Rest Verlust
stehen, ist das die Sendezeit und nicht die Leistung. Dagegen hilft nur
DR3 statt DR2 — dann fallen 046 (SNR-Minimum −13,2 dB) und 056 heraus —
oder weniger Meldungen je Stunde. Das ist der Grund, warum Schritt 4.4
in §10bl zwei Fenster vergleicht und nicht nur eines.

## 5. Was geprüft ist

`infra/chirpstack/tests/test_sendeleistung_reserve.py`:

* Die Zahl steht in genau einer Zeile und lautet 30.0 (Wachposten; stand
  bis heute in `test_adr_plugins.py`, dort als Alternative zu einem
  zweiten ADR-Plugin — eine Zeile, eine Datei, §5.53).
* Die Rechnung: bei `snr_max = 14,9 dB` ergibt der Algorithmus **keinen**
  positiven Schritt, bei Reserve 25 und 20 **einen**. Die Gegenprobe
  gehört dazu, sonst wäre auch 60 „richtig".
* Die Luft nach oben: 30 trägt bis +17,9 dB und nicht weiter — fällt
  dieser Test, ist die Angabe „+18 dB" im Kommentar der Regionsdatei
  nachzuziehen.
* Der Kommentar in der Regionsdatei nennt Formel, `reserve_noetig` und
  Grenze; eine Rechnung, die niemand nachrechnet, ist eine Behauptung
  an der Stelle, an der später eine Entscheidung darauf gestützt wird
  (§5.68).
* **Im echten Abbild** (`chirpstack/chirpstack:4` aus der
  Produktions-Compose, unsere beiden TOML-Dateien): die Regionen werden
  gelesen (`Setting up regions`), und der Dienst **läuft danach
  weiter** — am 15.11.2026 hat ein Konfigurationsfehler sieben Minuten
  Stillstand gekostet.
* **Die Probe, die „der Wert wird geladen" beweisbar macht:** mit
  `installation_margin = "dreissig"` bricht ChirpStack mit Exit 1 ab und
  nennt den Schlüssel. Ohne diese Probe wäre ein Tippfehler im
  Schlüsselnamen stillschweigend wirkungslos — `RegionNetwork` trägt
  `#[serde(default)]`, und die Vorgabe wäre **0**.

**Mutationsproben, alle rot:** Reserve auf 20.0 (drei Tests), auf 25.0
(drei), auf 33.0 (zwei — darunter die Luft-nach-oben-Angabe), und die
Formel aus dem Kommentar entfernt (einer). Die lehrreichste ist 33.0:
die Rechnung bleibt grün, weil mehr Reserve nicht dämpft, und rot wird
die Zahl im Kommentar — genau die Stelle, die sonst stillschweigend
veraltet.

## 6. Der Weg zurück, und seine Asymmetrie

Revert-PR, nicht Handgriff am Server (`deploy-pull.sh` macht
`git reset --hard`). **Die Reserve zu erhöhen wirkt binnen eines
Uplinks** — die Vorgeschichte der Geräte ist voll, seit dem 28.11. hat
sich an ihrer Stufe nichts geändert, der negative Zweig greift sofort
und mehrstufig (Reserve 20 → 30 ergibt `n_step = -3`, also drei Stufen
= 6 dB in einem Zug). **Sie zu senken nimmt die Leistung über Stunden
wieder weg**, eine Entscheidung je Uplink. Ein Revert stellt den alten
Zustand also nicht wieder her, er erlaubt ihn nur wieder.

## 7. Was der Betreiber gemessen hat, und was ich nicht konnte

Die drei Abfragen aus der Analyse (`tx_power_index` aus dem
ChirpStack-Protokoll, Verlust je Gerät in zwei Fenstern, RSSI- und
SNR-Median in zwei Fenstern) hat der **Betreiber** ausgeführt; mein
eigener lesender SSH-Aufruf war im Auto-Modus nicht zugelassen. Die
Zahlen in diesem Eintrag sind damit sein Messergebnis, nicht meines —
die Abfragen selbst stehen in §10bl Schritt 4.3 und 4.4, damit die
Kontrolle nach dem Rollout dieselbe Rechnung benutzt wie der Befund
davor.

**Migration additiv:** keine Migration
**Handbuch:** nicht nötig, weil keine Oberfläche und kein
Bedienverhalten betroffen ist — `installation_margin` ist eine
ChirpStack-Einstellung am Server, und kein Handbuch-Artikel beschreibt
Datenrate oder Sendeleistung. Was der Betreiber sieht, ist die
Verlustspalte in `funkqualitaet` und die Kachel „Funk-Empfang" — beide
unverändert in Bedeutung und Schwelle.

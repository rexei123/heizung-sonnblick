---
titel: "Plan: Betriebsmodus hausweit lesen, dann richten"
stand: 2026-12-11
---

# Plan: Betriebsmodus hausweit lesen, dann richten

**Nichts davon ist gesendet.** Dieses Dokument ist der Plan, den der
Betreiber am 11.12.2026 mit Punkt 3 angefordert hat. Freigegeben ist
bisher ausschliesslich `0x18` an vier Geräte.

## Warum überhaupt

Vier Thermostate melden seit ≥ 7 Tagen ein Ventil von durchgehend 100 %
(min = max), während ihr Istwert 4 bis 15 K **über** ihrem Sollwert
liegt. Bei 103/015 ist belegt: `motor_position` konstant 0,
`motor_range` konstant 492, Kalibrierung in Ordnung. Im Zielwert-Modus
ist das unmöglich — dort regelt das Gerät selbst.

Dieses Repo hat den Betriebsmodus **nie gesetzt**: die Befehlsliste von
`services/downlink_adapter.py` kannte `0x0D` bis zum 11.12.2026 nicht,
und genau zwei Dateien im Repo publizieren überhaupt auf
`command/down`. Also steht der Modus auf der Werkseinstellung, und die
ist unter Firmware 3.5 der **Handbetrieb** — dort gibt der Server die
Motorstellung vor, und weil nie eine kam, steht das Ventil, wo es beim
Einschalten stand.

Details und die Beweisführung: `docs/status/2026-12-11-ventil-dauerhaft-offen.md`.

## Schritt 1 — `0x18` an alle steuerbaren Thermostate

**Was es tut:** fragt den Modus. Keine Wirkung am Ventil, kein
Sollwert, keine Motorbewegung.

**Werkzeug** (dieser PR): `scripts/betriebsmodus abfragen`. Probelauf
ist die Vorgabe; ohne `--ausfuehren` wird aufgezählt, was hinausginge.

```
docker exec deploy-api-1 python -m heizung.scripts.betriebsmodus abfragen
docker exec deploy-api-1 python -m heizung.scripts.betriebsmodus abfragen --ausfuehren
```

**Die Liste** kommt aus `services/geraete_ziele` — demselben Modul, das
schon die Fenstererkennung und die Gerätegrenzen benutzen. Es gibt also
keine zweite Liste darüber, welche Geräte Befehle bekommen (§5.53).
Ausgenommen sind: nur-messende Geräte (027, 056), der Reserve-Pool ohne
Zone, Ausgemusterte, Nicht-Thermostate. Der Probelauf nennt jede
Ausnahme mit Grund — die Zahl steht nach dem Lauf fest, nicht vorher
in diesem Dokument (§5.68).

### Verteilung über die Zeit

**Abstand 2 s je Gerät**, derselbe Wert wie bei den Gerätegrenzen. Bei
rund 69 Geräten sind das gut zwei Minuten.

**Der Grund ist nicht der Duty-Cycle.** Ein Downlink an eine Class-A-Vicki
wird in ChirpStack **eingereiht** und erst beim nächsten Uplink des
Geräts abgeholt; das Absetzen belastet kein Sendezeitfenster am Gerät.
Was die Staffelung schützt, ist die **Warteschlange**: die Engine reiht
ihre Sollwerte in dieselbe ein, und das Repo leert sie vor dem
Einreihen nicht (Backlog B-25-S1-1). In einem Zwei-Minuten-Fenster
läuft höchstens ein Engine-Durchgang.

**Kollision mit Engine-Downlinks:** `0x18` und `0x51` sind verschiedene
Befehle, sie überschreiben sich nicht. Beide stehen nebeneinander in
der Warteschlange und werden nacheinander abgeholt. Der schlimmste Fall
ist ein Gerät, das zwei Queue-Einträge statt einem abholt. Trotzdem
gehört der Lauf **nicht** in die Minuten nach einem Engine-Tick-Sturm
— also nicht unmittelbar nach einem Deploy, wenn der Abgleich für alle
Zonen gleichzeitig nachzieht.

**Empfohlenes Fenster:** vormittags, außerhalb von 10–12 Uhr (dort
liegt das Merge-Fenster, und ein Deploy rekreiert `api`).

### Auswertung

`docs/sql/2026-12-11-betriebsmodus-antworten.sql`, read-only:

* **Block A** — die jüngste `0x18`-Antwort je Gerät, mit Modus im
  Klartext und Uhrzeit.
* **Block B** — wer noch **nicht** geantwortet hat, mit dem Zeitpunkt
  des letzten Uplinks. Das ist der wichtigere Block: ein Gerät ohne
  Antwort ist nicht „in Ordnung", sondern unbeantwortet.
* **Block C** — die Motorstellung je Stunde, als Wirkungsprüfung für
  Schritt 2.

Die Antwort kommt asynchron. Class A heißt: erst beim nächsten Uplink
des Geräts, also Minuten bis zu einer Stunde. **Nach dem Lauf einmal
abwarten, dann Block A und B lesen** — und Block B ein zweites Mal am
Folgetag, weil ein stilles Gerät ein eigener Befund ist.

## Schritt 2 — `0x0D01` nur für Geräte mit Antwort 00 oder 02

**Erst nach Schritt 1 und nur mit Freigabe.** Die Liste entsteht aus
Block A; sie kann hier nicht vorweggenommen werden, ohne eine
Behauptung über den Gerätezustand aufzustellen (§5.68).

**Nutzlast je Gerät: `0D01`.** Identisch für jedes Gerät — es gibt
keine geräteabhängige Variante, und das Werkzeug nimmt den Modus
bewusst **nicht** von der Kommandozeile: ein `--modus 0` wäre die
Möglichkeit, mit einem Tippfehler genau den Handbetrieb herzustellen,
den der Eingriff beheben soll.

```
docker exec deploy-api-1 python -m heizung.scripts.betriebsmodus stellen \
    --nur "215 Kinderzimmer" --nur "306 Kinderzimmer" --ausfuehren
```

`confirmed=True` — ein verlorener Frame würde einen Moduswechsel
vortäuschen, der nicht sitzt, und das Gerät regelte weiter nicht (S4).

### Bestätigung, zweistufig

1. **Erneutes `0x18`** je gestelltem Gerät, Block A muss `01` zeigen.
   Die Bestätigung des Stacks sagt nur, dass der Frame ankam — nicht,
   dass der Modus sitzt.
2. **Block C**: die Motorstellung muss sich bewegen (`max - min > 0`).
   Das ist die Wirkung; der Modus ist nur die Mechanik (§5.76). Ein
   Gerät, das `01` meldet und dessen Motor weiter steht, hat ein
   zweites, mechanisches Problem.

Danach kommt der Sollwert von der Engine im normalen Takt. Kein
zusätzlicher `0x51` von Hand: der Abgleich zieht ohnehin nach, und ein
Sollwert von Hand wäre ein Befehl mehr an ein Gerät, dessen Zustand
gerade wechselt.

## Was nicht in diesem Plan steht, und warum

* **`0x4F` (Ventilöffnung von Hand).** Es würde den Handbetrieb
  **benutzen** statt ihn zu verlassen: der Server müsste die
  Motorstellung dauerhaft führen, für jedes betroffene Gerät, und die
  Anlage hätte eine zweite Betriebsart, die kein Melder überwacht
  (§0 S6). `0x0D01` stellt stattdessen den Zustand her, den die
  übrigen Thermostate ohnehin haben.
* **`0x03` (Rekalibrierung).** Bei 103/015 ist die Kalibrierung in
  Ordnung (`motor_range` 492, kein `calibrationFailed`). Ein
  Rekalibrieren wäre ein Motorlauf ohne Befund.
* **Ein Automatismus.** Kein Task, kein Endpunkt und keine
  Provisionierungs-Stufe ruft `set_operational_mode`. Solange nicht
  belegt ist, dass der Modus von selbst zurückfällt, ist ein
  Wächter darauf eine Lösung für ein unbewiesenes Problem.

## Der offene Punkt, der größer ist als dieser Plan

Unter Firmware < 3.5 ist der Handbetrieb die Werkseinstellung, und
**jeder Batteriewechsel kann sie wiederherstellen**. Dann gehört
`0x18` + `0x0D01` in die Provisionierung und in den Handgriff nach
einem Batteriewechsel (RUNBOOK) — nicht in einen Einmal-Lauf.

Das ist **nicht belegt**, sondern aus der Hersteller-Doku abgeleitet.
Was es belegen würde: Block E der Downlink-Historie
(`docs/sql/2026-12-11-downlink-historie-vier-geraete.sql`) — zeigt die
Firmware aller Thermostate und wie viele der Auffälligen darunter
liegen. Steht dort ein klarer Zusammenhang mit Firmware < 3.5, ist die
Werkseinstellung die Ursache und der Handgriff gehört ins RUNBOOK.
Verteilt sich die Firmware gleichmäßig, ist die Ursache eine andere und
dieser Plan behandelt ein Symptom.

**Die Reihenfolge ist also: Block E lesen, dann Schritt 1.**

---

## Nachtrag 15.12.2026 — der Wächter hat den Namen beanstandet, nicht den Inhalt

Die CI zu PR #470 war an einem Punkt rot: `chirpstack-lint-and-test`,
genauer `test_jeder_befehl_den_wir_senden_hat_ein_zuhause`. Der Test
zählt die **gesendeten Befehle** aus `downlink_adapter.py` über das
Muster `^VICKI_[A-Z_]+ = 0x…` und verlangt für jeden eine bekannte
Antwort-Zuordnung. Gemeldet waren drei neue Namen.

Zwei davon sind wirklich Befehle und gehörten in die Zuordnung:

- `VICKI_MODE_GET_COMMAND` (`0x18`) → Antwort mit **demselben** Code
  `0x18{XX}`, einer der wenigen Befehle, bei denen das so ist.
- `VICKI_MODE_SET_COMMAND` (`0x0D`) → **keine** eigene Antwort; die
  Wirkung steht in der nächsten `0x18`-Abfrage.

Der dritte war ein Fehler von mir. `VICKI_MODUS_ZIELWERT` ist **kein
Befehlsbyte**, sondern die **Nutzlast** von `0x0D` — der Modus `01`,
in dem ein Thermostat dieser Anlage laufen soll. Er trug den Präfix,
der in diesem Modul den Befehlen vorbehalten ist, und war damit für den
Wächter wie für jeden Leser nicht von einem Befehl zu unterscheiden.

**Die Antwort war, den Wert umzubenennen** (`MODUS_ZIELWERT`, ohne
Präfix), **nicht, das Muster aufzuweichen.** Ein Wächter, dessen
Suchmuster man bei jedem Fehlalarm weiter aufmacht, findet irgendwann
nichts mehr — und dieser hier ist genau der, dessen Fehlen den
Live-Befund vom 26.10.2026 erst möglich gemacht hat. Die Begründung
steht jetzt an beiden Stellen im Quelltext, damit der Präfix nicht
beim nächsten Mal wieder als Namenskonvention gelesen wird.

Am Verhalten ändert der Nachtrag nichts: gesendet werden dieselben
Bytes, `mode_set_bytes(MODUS_ZIELWERT) == b"\x0d\x01"` steht unverändert
als Zusicherung in `test_codec_mirror.py`.

**Ein Rebase war nicht nötig** (Punkt C.2 des Auftrags vom 15.12.):
`git merge-base origin/develop HEAD` ist `48f9025` und damit der
`develop`-HEAD selbst — der Branch sitzt bereits oben auf, es gab nichts
zu lösen. Der Blocker war allein der Wächter oben.

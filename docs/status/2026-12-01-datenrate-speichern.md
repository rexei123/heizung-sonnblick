# 01.12.2026 — Die Datenrate je Uplink speichern

**Migration dabei:** ja, `0044_datenrate` — additiv (zwei nullbare
Spalten, kein Backfill).

**Stand:** PR offen, nichts gemergt. Sammelauftrag 3, Punkt 3.

## Der Anlass

Am 28.11.2026 wurde die Datenrate hausweit auf `max_dr = 2` begrenzt
(RUNBOOK §10bj), am 30.11. die Sendeleistung freigegeben
(`installation_margin = 30`, §10bl). **Beide Eingriffe wirken auf die
Datenrate** — und ob sie gewirkt haben, war bis heute nur in ChirpStacks
Metrik-Reiter zu sehen: Gerät für Gerät, ohne Fenster, ohne Vergleich,
ohne Verbindung zum Paketverlust in derselben Zeile.

## Der Vermerk, der im Weg stand

In `scripts/funkqualitaet` stand seit dem 02.11.2026:

> **Die Datenrate speichern wir nicht.** Sie steht nur in ChirpStacks
> Geraete-Sitzung, und der Weg dorthin liest ein internes,
> undokumentiertes Feld — das war als #423 entworfen und ist bewusst
> geparkt.

**Das war falsch.** `integration.proto` von ChirpStack v4 führt die
Datenrate als `uint32 dr = 6;` im **Uplink-Ereignis**, mit dem Kommentar
„Data-rate" — nachgelesen am 01.12.2026 in der Quelle. Sie liegt damit in
genau dem JSON, das der Subscriber seit Sprint 9 ohnehin liest und aus dem
er `fCnt`, `rxInfo.rssi` und `rxInfo.snr` holt. Es brauchte kein internes
Feld, keine gRPC-Abfrage und keine Geräte-Sitzung.

Das ist §5.77 in seiner teuren Form: ein Vermerk, der eine vorhandene
Möglichkeit bestreitet, hält jeden davon ab, sie zu benutzen — und er
liest sich wie ein Befund. #423 hatte sich den schwersten der drei Wege
ausgesucht und war daran geparkt. Der Vermerk ist in diesem PR an beiden
Stellen nachgezogen (Modul-Kopf und Fußnote der Tabelle); die zweite
bestritt zusätzlich, dass RSSI und SNR für Relais gespeichert werden —
auch das war seit Migration 0041 (16.11.2026) nicht mehr wahr.

## Was eingebaut ist

| Ort | Was |
|---|---|
| `0044_datenrate` | `dr SMALLINT NULL` in `sensor_reading` **und** `relay_reading` |
| `mqtt_subscriber._datenrate` | liest `dr` aus dem Ereignis und entscheidet die 0-Lücke |
| `_map_to_reading` | schreibt die Spalte im Thermostat-Pfad |
| `relay_uplink.werte_aus_codec` | dasselbe im Relais-Pfad, Wert vom Aufrufer |
| `funkqualitaet` | Spalte `DR letzt/min/max` je Gerät, Legende, Vermerk korrigiert |
| RUNBOOK §10bl | Schritt 4.6 — die Kontrolle nach dem Rollout kann die Datenrate jetzt ansehen |

**Relais sind dabei, und zwar aus demselben Grund wie Vickis:** `dr` ist
ein Feld des **Ereignisses**, nicht der Nutzlast. Der Relais-Zweig ruft
denselben Helfer; eine zweite Entscheidung für dieselbe Frage wären zwei
Wahrheiten (§5.53).

## Die 0 ist der ganze Punkt

protojson lässt Felder mit Default-Wert weg — `"dr": 0` steht also **nicht
im JSON**. Das ist dieselbe Lücke, die bei `snr` seit dem 07.10.2026
belegt ist (`backend/tests/test_snr_null_luecke.py`), nur ist sie hier
**wahrscheinlicher**: DR0 ist die Datenrate, die ein weit entferntes Gerät
nach der Freigabe der Sendeleistung bekommt. Sie ist nicht der Randfall,
sondern der Zweck der Messung.

Deshalb dieselbe Entscheidung wie dort: **`rxInfo` da und `dr` weg heißt
0.** Fehlt `rxInfo`, ist es kein Funk-Ereignis, und dann steht `NULL` —
eine 0 wäre an dieser Stelle die Behauptung „langsam und weitreichend"
über etwas, das niemand gemessen hat (§5.68).

**Kein Backfill.** Die Datenrate eines Uplinks vom vorigen Monat steht
nirgends. `funkqualitaet` zeigt für solche Zeilen einen Strich, und die
Legende sagt, dass das „älter als der Einbau" heißt und nicht DR0.

## Warum kein Median

Die Spalte nennt die **jüngste** Datenrate und die Spanne, nicht den
Median. Zwischen DR0 und DR2 wäre der Median DR1 — eine Datenrate, mit der
das Gerät nie gesendet hat. Was die Entscheidung braucht, ist „womit sendet
es jetzt" und „wie weit ist es gewandert".

## Geprüft

* 2 reine Zusicherungen auf die Lücke, 2 auf ihre Grenze, 5 auf die
  unveränderten Werte, 2 auf das Mapping — und **4 gegen echtes Postgres**:
  Thermostat-Pfad und Relais-Pfad je durch `_persist_uplink` in die
  Tabelle, die Spanne über vier Meldungen, und der Strich für Zeilen ohne
  Wert.
* **Fünf Mutationsproben, alle rot:**

| Mutation | rot |
|---|---|
| fehlendes `dr` wird `None` statt 0 | die Lücken-Zusicherung |
| die `rxInfo`-Grenze fällt weg | die Grenz-Zusicherung |
| das Mapping schreibt die Spalte nicht | Mapping- und Thermostat-Test |
| der Relais-Zweig reicht nichts durch | der Relais-Test an der Tabelle |
| `dr_letzte` nimmt die älteste Meldung | die Spannen-Zusicherung |

* `ruff`, `ruff format`, `mypy`, Gesamtlauf des Backends.
* Smoke-Lauf des Werkzeugs gegen die Test-Datenbank: die neue Spalte steht
  in der Tabelle, Striche für die Altzeilen, Legende darunter.

**Was die Mutationsproben nicht abdecken:** das fehlende `ORDER BY time`
in der Abfrage. Postgres liefert frisch eingefügte Zeilen in
Einfügereihenfolge, die Zusicherung bliebe also grün — gegen diese Lücke
steht die Mutation auf `drs[0]`, die die Bedeutung von „jüngste" prüft,
und der Hinweis im Docstring.

## Zur Migrationskette

`down_revision` zeigt auf **`0043_event_log_policy`**. Beim Schreiben
stand dort `0042`, weil `0043` (PR #450) noch offen war; nach dessen
Merge am 01.12.2026 ist die Kette nachgezogen — ein Commit, kein Rebase.
Die Reihenfolge der Migrationen ist damit `0042 → 0043 → 0044`, und
`alembic upgrade head` löst sie eindeutig auf. Hätten beide auf `0042`
gezeigt, stünden zwei Köpfe daneben und der nächste Deploy wäre mit
„Multiple head revisions are present" abgebrochen.

## Offen

* **Die erste echte Zahl.** Dass das Feld im Betrieb gefüllt wird, zeigt
  der erste Uplink nach dem Deploy — bis dahin ist der Weg belegt (die
  Quelle von ChirpStack, der Test gegen echtes Postgres), aber nicht
  gemessen (§5.68). Der Blick dafür steht in §10bl Schritt 4.6.
* **#423 bleibt offen und ist davon unberührt.** Der Vermerk hatte zwei
  Werte verwechselt: „nur in der Geräte-Sitzung, über ein internes Feld"
  gilt für die **Sendeleistungsstufe** (`tx_power_index`), und das ist
  weiter richtig — im Uplink-Ereignis steht sie nicht (`tx_info` trägt
  Frequenz und Modulation, nicht die Stufe). Die Datenrate stand im selben
  Satz und ist mitgeparkt worden, obwohl für sie nie etwas im Weg stand.

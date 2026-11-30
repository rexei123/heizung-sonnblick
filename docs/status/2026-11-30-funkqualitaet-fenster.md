# 30.11.2026 — `funkqualitaet --bis`: ein Fenster mit Ende

**Stand:** PR offen, nichts gemergt. Keine Migration, keine Oberfläche.

**Der Anlass** ist die Umstellung der Sendeleistung am 30.11.2026 (RUNBOOK
§10bl, Statuseintrag `2026-11-30-sendeleistung-reserve.md`). Ob sie
gewirkt hat, entscheidet ein Vergleich: Verlust je Gerät **vor** und
**nach** dem Eingriff. Das Werkzeug konnte bis heute nur „seit X" — und
ein Lauf über 96 Stunden mischt beide Zustände in eine Zahl, die dann
nichts mehr belegt. Der Befund vom 30.11. ist deshalb mit einer
SQL-Abfrage von Hand entstanden.

## Was drin ist

```
funkqualitaet --seit "2026-11-28 07:50" --bis "2026-11-30 07:50"
funkqualitaet --bis "2026-11-30 07:50" --stunden 48
```

**Die Regel ist eine Zeile:** das Ende ist `--bis` oder jetzt, der Anfang
ist `--seit` oder das Ende minus `--stunden`. Damit heißt `--bis` ohne
`--seit` „die letzten N Stunden **vor** diesem Zeitpunkt" — genau der
Griff, für den der Schalter gebaut ist.

Beide Grenzen sind **Ortszeit** (Europe/Vienna), wie `--seit` es schon
war: der Mensch tippt die Uhrzeit, die an seiner Wand steht (§5.65).

**Das Ende gehört nicht mehr zum Fenster** (`time < bis`). Zwei Fenster,
die an derselben Uhrzeit aneinanderstoßen, zählen damit keine Meldung
doppelt — dieselbe Grenze wie in der SQL-Abfrage in §10bl, damit die
Kontrolle nach dem Rollout dieselbe Rechnung benutzt wie der Befund
davor.

**Ein verdrehtes Fenster wird abgewiesen** (Rückgabewert 2) statt leer
ausgegeben. Null Zeilen sehen aus wie „kein Funk im ganzen Haus"; der
Fehler sitzt aber in der Eingabe, und das muss die Meldung sagen.

**Die Kopfzeile nennt jetzt beide Grenzen** — vorher stand dort „seit X",
und das Ende war stillschweigend „jetzt". Wer zwei Ausgaben
nebeneinanderlegt, muss an der Zahl sehen, welches Fenster sie meint.

## Drei Entscheidungen, die anders hätten ausfallen können

**Kein Zweitname `--von`.** Der Auftrag nannte „`--von`/`--bis`". Es gibt
schon `--seit`, und zwei Schalter für einen Anfang wären zwei Namen für
eine Sache; der Hilfetext müsste erklären, dass sie dasselbe tun (§0 S6).

**Das Fenster wird vor dem Lauf gerechnet, nicht im Lauf.** `_fenster`
ist eine reine Funktion und bekommt `jetzt` als Argument. Zwei Gründe:
eine unbrauchbare Eingabe fällt auf, bevor eine Verbindung aufgebaut und
eine leere Tabelle gedruckt wird — und die Uhr wird **einmal** gelesen.
Vorher rechnete der Anfang gegen ein `now()` und die Fensterlänge gegen
ein zweites; zwei Zeitquellen in einer Rechnung sind dieselbe Falle wie
§5.59, nur um Millisekunden statt um Stunden.

**`bis` im Dienst ist additiv.** `paketverlust.fuer_geraet` bekommt
`bis: datetime | None = None`; ohne Angabe ändert sich nichts. Der zweite
Aufrufer (`api/v1/devices`, die Gerätekachel) ruft unverändert mit
`stunden` — und ein Test hält fest, dass er dabei nicht die Hälfte
verliert.

> **Nicht zu verwechseln:** `Paketverlust.bis` trägt den Zeitpunkt der
> **letzten gesehenen Meldung**, das neue Argument die Grenze, bis zu der
> gesucht wurde. Bei einem Gerät, das seit zwei Tagen schweigt, liegen
> beide weit auseinander — und genau das soll man sehen.

## Was geprüft ist

`backend/tests/test_funkqualitaet_fenster.py`, neun Zusicherungen:

* **Ohne Datenbank:** die Vorgabe (letzte 24 Stunden) bleibt; `--seit`
  und `--bis` ergeben genau 48 Stunden und werden von Ortszeit nach UTC
  umgerechnet; `--bis` ohne `--seit` nimmt die Stunden davor; ein
  Fenster ohne Dauer wird abgewiesen (gleich **und** verdreht).
* **Mit Datenbank** (sechs Meldungen um den Umstellzeitpunkt, eine davon
  genau auf der Grenze): das Ende gehört nicht mehr dazu; zwei
  anschließende Fenster zählen jede Meldung **einmal**; ohne Ende reicht
  das Fenster wie bisher bis zur jüngsten Meldung; und dieselbe Grenze
  gilt für RSSI und SNR — die stehen in einer **zweiten** Abfrage, und
  ein fehlendes Ende dort fällt in der Verlustspalte nicht auf.

Lokal gegen echtes Postgres gelaufen, nicht übersprungen (§5.50).

**Vier Mutationsproben, alle rot:**

| Mutation | rot |
|---|---|
| `<` wird `<=` im Dienst | Grenz-Test und die Summe zweier Fenster |
| Obergrenze bei RSSI/SNR entfernt | der Empfangsdaten-Test |
| Prüfung auf Dauer entfernt | beide Fälle des verdrehten Fensters |
| Anfang rechnet gegen `jetzt` statt gegen das Ende | `--bis` ohne `--seit` |

Die erste ist die wichtigste: ein `<=` statt `<` fällt in **keiner**
reinen Rechnung auf, sondern erst an der Summe zweier Läufe.

**Warum die absoluten Daten hier kein Ablaufdatum sind** (§5.59): in
diesem Pfad kommt keine Uhr vor. `_fenster` bekommt `jetzt` als Argument,
und die Datenbank-Tests geben beide Grenzen selbst mit — `fuer_geraet`
liest die Uhr nur, wenn `ab` fehlt. Die Probe dazu steht im
Modul-Docstring: alle Daten um ein Jahr verschieben, der Lauf bleibt
grün.

**Migration additiv:** keine Migration
**Handbuch:** nicht nötig, weil keine Oberfläche betroffen ist —
`funkqualitaet` ist ein Werkzeug im Container, kein Bildschirm. Die
Gerätekachel ruft denselben Dienst unverändert auf.

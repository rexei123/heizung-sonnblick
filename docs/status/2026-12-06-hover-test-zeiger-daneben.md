# 06.12.2026 — Der flatternde Hover-Test: der Zeiger lag daneben

**Migration additiv:** keine Migration.

**Handbuch: nicht nötig**, weil nur Testdateien geändert sind. Am
Verhalten der Oberfläche ändert sich nichts.

**Stand:** PR offen, nichts gemergt.

## Was rot war

Im vollständigen e2e-Lauf vom 06.12.2026 (458 Tests, 4 Arbeiter) fiel ein
Test, während die Datei allein 4 von 4 grün war und im unmittelbar davor
liegenden vollen Lauf ebenfalls:

```
1) [chromium] › zimmerliste-knopffarbe.spec.ts:154:7 › Zeilen-Knöpfe:
   Schrift schwarz › beim Überfahren wird der Hintergrund hell rosé,
   die Schrift bleibt schwarz

   Error: Timed out 5000ms waiting for expect(locator).toHaveCSS(expected)
   Expected string: "rgb(253, 228, 236)"
   Received string: "rgba(0, 0, 0, 0)"
```

## Die Vermutung war falsch, und das Protokoll sagt es

Die Aufgabe nannte als Ursache den Farbübergang: `transition-colors`
läuft 150 ms, unter Last länger, `toHaveCSS` sehe einen Zwischenwert.
Dazu stand genau dieser Satz auch als Kommentar im Test.

**Der Protokollauszug widerlegt das.** `toHaveCSS` hat achtmal
nachgefragt, und jedes Mal stand dort `rgba(0, 0, 0, 0)` — der
**Grundzustand** (`bg-transparent`), nicht ein Punkt auf dem Weg nach
`rgb(253, 228, 236)`. Ein Übergang hätte Zwischenwerte mit steigender
Deckkraft gezeigt. Der Knopf war also nie überfahren, fünf Sekunden
lang.

Damit sind auch die drei vorgeschlagenen Wege erledigt: eine längere
Frist, `reducedMotion` und `transition: none` behandeln alle einen
Farbübergang, der hier nicht das Problem war (§5.68 — gemessen statt
geschlossen).

## Die Ursache, gemessen

In jedem dieser Knöpfe steckt ein Material-Symbol, und das ist eine
Schriftart mit `font-display: block` (`globals.css`). Bis sie geladen
ist, nimmt der Ligatur-Text — `thermostat`, zehn Zeichen — die Breite der
Ersatzschrift ein; danach schrumpft er auf ein Zeichen. Die Knopfzeile
ist rechts ausgerichtet (`justify-end`), der Knopf wandert also **nach
rechts** und wird schmaler.

Gemessen auf `/zimmer`, mit um 2,5 s gebremster Schrift:

| | x | Breite | Mitte |
| --- | --- | --- | --- |
| vor dem Schriftwechsel | 866,25 | 188,58 | **960,54** |
| nach dem Schriftwechsel | **1007,20** | 130,59 | 1072,50 |

Playwrights `hover()` liest den Kasten und schiebt die Maus dann auf
dessen Mitte. Fällt der Schriftwechsel genau dazwischen, landet der
Zeiger auf 960,54 — und der Knopf beginnt erst bei 1007,20. Die alte
Mitte liegt **47 px links vom neuen Rand**.

Nachgestellt, beide Richtungen:

```
Zeiger auf der alten Mitte  -> rgba(0, 0, 0, 0)
Zeiger auf der neuen Mitte  -> rgb(253, 228, 236)
```

Der erste Wert ist derselbe, der im roten Lauf stand.

**Und es heilt nicht von selbst.** Chromium rechnet `:hover` an
Mausbewegungen neu, nicht an jeder Layout-Änderung. Ein Zeiger, der
einmal neben dem Knopf gelandet ist, bleibt daneben — deshalb half das
Nachfragen von `toHaveCSS` nichts: es fragt den Zustand ab und bewegt
nichts.

Das Fenster ist schmal (zwischen Kasten-Ablesen und Mausbewegung liegen
Millisekunden), und genau deshalb ist der Test einmal in vielen Läufen
umgefallen und nicht jedes Mal.

## Ein Weg, der verworfen ist — samt Beleg

Erster Versuch war, die Ursache zu beseitigen: **vor** dem Überfahren auf
die Schrift warten (`document.fonts.check('24px "Material Symbols
Outlined"')`), dazu die Schrift im Test um 800 ms bremsen, damit der
Fall herstellbar ist und ein Entfernen des Wartens auffällt.

**Die Bremse stellt den Fall nicht her.** Probe: das Warten wieder
entfernt, Bremse drin — der Test blieb **grün**. Der Grund ist derselbe
wie oben: solange Ablesen **und** Mausbewegung vor dem Schriftwechsel
liegen, trifft der Zeiger den Knopf, und `:hover` bleibt danach stehen,
auch wenn der Kasten wegwandert. Die Bremse hätte also 800 ms je Lauf
gekostet und eine Zusicherung behauptet, die sie nicht leistet
(§5.55-Familie).

Verworfen. Was bleibt, ist der Mechanismus-Teil der Erklärung — der steht
jetzt im Modulkopf.

## Was geändert ist

Überfahren und Prüfen stehen zusammen in einem Wiederholungslauf. Ein
Zeiger, der daneben liegt, wird damit **erneut bewegt** — das ist die
einzige Handlung, die den Zustand herstellt:

```ts
await expect(async () => {
  await knopf.hover();
  await expect(knopf).toHaveCSS("background-color", soft, { timeout: 1_000 });
}).toPass({ timeout: 10_000, intervals: [250, 500, 1_000] });

await expect(knopf).toHaveCSS("color", schwarz);
```

Die innere Frist von einer Sekunde deckt den 150-ms-Übergang mit Luft
ab. Die Farbe der Schrift braucht keinen eigenen Lauf: der Zeiger liegt
dann nachweislich auf dem Knopf.

**Dieselbe Form in `zimmerseite-knopffarbe.spec.ts`** („die
Unterstreichung kommt erst beim Überfahren"). Dieselben Knöpfe mit
Material-Symbolen, dieselbe Lage — der Fall ist dort nicht aufgetreten,
aber es gibt keinen Grund, auf ihn zu warten.

**Die Zusicherung ist nicht aufgeweicht.** Geprüft werden weiter die
gerechneten Farben gegen die Token aus `globals.css`; eine Regression der
Farbe fällt unverändert, nur eben nach den Wiederholungen statt nach
fünf Sekunden.

## Ein Befund daneben — gemeldet, nicht geändert

`zimmerseite-knopffarbe.spec.ts:184` („beim Überfahren bleibt die Farbe
stehen — bei jeder der drei") überfährt und prüft dann `color`. Diese
Farbe ist im Ruhezustand **dieselbe** — der Test besteht also auch, wenn
das Überfahren gar nicht gewirkt hat. Er kann deshalb nicht flattern,
prüft aber auch nicht, was sein Name sagt (§5.55).

Ihn ehrlich zu machen heißt, im selben Durchgang zu belegen, dass der
Hover wirkt (etwa über die Unterstreichung) — das ist eine andere
Zusicherung als diese hier und gehört nach §5.1 in einen eigenen PR.

## Geprüft

| Was | Ergebnis |
| --- | --- |
| `tsc --noEmit` | grün |
| `eslint` auf beiden Dateien | grün |
| beide Dateien allein | 8 von 8 grün |
| alte Form im hergestellten Fehlzustand | **rot** (`rgba(0, 0, 0, 0)`) |
| neue Form im hergestellten Fehlzustand | **grün** (`rgb(253, 228, 236)`) |
| volle Suite, dreimal hintereinander | **440, 440, 440 von 440** (2,3 / 2,2 / 2,2 min) |

Der Beleg ist der **volle** Lauf, nicht die Datei allein — allein war sie
auch vorher grün. Dreimal hintereinander im Arbeitsbaum, eigener Build auf
Port 3123 (nicht der geerbte Server auf 3000, Goldene Regel 12):

```
=== Lauf 1 ===  Running 440 tests using 6 workers  ->  440 passed (2.3m)
=== Lauf 2 ===  Running 440 tests using 6 workers  ->  440 passed (2.2m)
=== Lauf 3 ===  Running 440 tests using 6 workers  ->  440 passed (2.2m)
```

440 ist der Stand von `develop`; die 458 aus den Läufen zu #455–#457
enthalten die Tests, die jene PRs mitbringen.

Drei grüne Läufe **beweisen nichts** über ein Fenster von Millisekunden —
der Test ist einmal in vielen Läufen gefallen. Der Beweis ist der
hergestellte Fehlzustand in der Tabelle oben; die drei Läufe zeigen nur,
dass die neue Form nichts anderes kaputt gemacht hat.

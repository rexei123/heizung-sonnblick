# 08.12.2026 — Eine vierstufige Überschrift hängte den Build auf

**Migration additiv:** keine Migration.

**Handbuch: nicht nötig**, weil kein Artikel geändert ist und sich an
keinem Text etwas ändert. Das **RUNBOOK** ist nachgezogen (§10am, neuer
Abschnitt „Welches Markdown ein Artikel versteht") — dort steht, was ein
Artikel schreiben darf, und das war bisher nirgends beschrieben.

**Stand:** PR offen, nichts gemergt.

## Was passiert ist

Beim Nachziehen von `frontend/content/handbuch/seite-analyse.md` (PR
#463) ist der Next-Build gestorben:

```
   Creating an optimized production build ...
 ✓ Compiled successfully
   Linting and checking validity of types ...
   Collecting page data ...

<--- Last few GCs --->
[22680] 7930 ms: Mark-Compact 1687.0 (2049.9) -> 1686.4 (2049.9) MB …
FATAL ERROR: Ineffective mark-compacts near heap limit
Allocation failed - JavaScript heap out of memory
```

Auslöser war **eine Zeile**: `#### Die alte Zahl „Ventilstunden-%"`.

## Die Ursache, Zeile für Zeile

`frontend/src/lib/handbuch/markdown.ts`, Funktion `parseMarkdown` — ein
Durchlauf über die Zeilen mit `while (i < zeilen.length)`:

1. **Die Erkennung war eng** (vorher `:148`):
   `/^(##|###)\s+(.*)$/`. Bei `#### …` steht nach `##` bzw. `###` noch
   eine Raute und kein Leerzeichen — die Regel trifft nicht.
2. **Der Abbruch war weit** (vorher `:214`): Der Absatz-Zweig sammelt
   Folgezeilen und bricht unter anderem bei `z.startsWith("#")` ab. Er
   bricht damit **sofort**, also schon bei der ersten Zeile.
3. **Keiner der beiden verbrauchte die Zeile.** `i` blieb stehen, ein
   leerer Absatz wanderte in die Liste, und die äußere Schleife begann
   dieselbe Zeile von vorn — bis der Speicher voll war.

Die beiden Stellen waren also nicht falsch, sondern **verschieden**:
erkannt wurde ein Muster, abgebrochen auf ein anderes. Solange kein
Artikel eine vierstufige Überschrift hatte, fiel der Spalt dazwischen
nicht auf. Ein Artikel ist eine Textdatei, die jederzeit jemand
schreibt — damit ist das ein Fehler, der auf einen Schreibvorgang
wartet.

## Was geändert ist

**Eine Regel für beide Stellen.** `UEBERSCHRIFT = /^(#{1,6})\s+(.*)$/`
steht als Konstante über der Funktion; die Erkennung benutzt sie, und
der Absatz-Zweig bricht genau auf sie ab. Sie können nicht mehr
auseinanderlaufen, ohne dass es auffällt.

**Ein bis sechs Rauten sind Überschriften.** Dargestellt werden weiter
nur zwei Stufen (`Block.stufe` ist 2 oder 3, und mehr kennt die Anzeige
nicht): `#` und `##` werden Stufe 2 — das ist die Gliederung, die im
Verzeichnis und im Suchindex landet (`artikel.ts`) —, `###` und tiefer
werden Stufe 3.

Die Alternative wäre gewesen, `####` als Absatz mit Rohtext zu zeigen
(so steht es im Modulkopf für alles Unbekannte). Dagegen spricht, dass
eine vierstufige Überschrift keine unbekannte Schreibweise ist, sondern
eine, die jeder Markdown-Leser kennt: Im Artikel stünde dann sichtbar
`#### Die alte Zahl`, und der Betreiber hätte einen Darstellungsfehler
statt einer Zwischenüberschrift. Eine Raute **ohne** Leerzeichen
(`#stichwort`) bleibt dagegen Text, wie bisher — das ist keine
Überschrift, und verschluckt wird sie nicht.

**Ein Fortschrittswächter am Schleifenende.** Verbraucht ein Durchlauf
keine Zeile, wirft die Funktion mit Zeilennummer und Inhalt:

```
parseMarkdown: Zeile 1 wurde nicht verbraucht ("#### Die alte Zahl").
Das ist ein Fehler im Parser, kein Fehler im Artikel.
```

Das ist die unangenehme von zwei Möglichkeiten und die richtige: die
andere ist ein Build, der ohne Meldung Speicher frisst und mit einem
V8-Stacktrace stirbt, der die Ursache nicht nennt. Nach dem Fix ist der
Wächter unerreichbar — er ist für den **nächsten** Zweig da, der eine
Zeile liegen lässt.

## Die Tests, und warum sie bei den e2e-Tests liegen

`frontend/tests/e2e/handbuch-markdown.spec.ts`, fünf Prüfungen. Sie
brauchen keinen Browser — sie rufen eine reine Funktion auf —, stehen
aber dort, weil das Frontend **kein Unit-Werkzeug hat**: es gibt `tsc`,
`eslint` und Playwright, sonst nichts. Ein sechstes Prüfwerkzeug für
eine Datei einzuführen wäre mehr Aufwand als Nutzen; die Datei steht im
selben Lauf und kostet eine halbe Sekunde.

Geprüft wird: `####` ergibt eine Überschrift der Stufe 3 (und der Aufruf
**kehrt zurück**); die sechs Stufen bilden auf 2/2/3/3/3/3 ab; eine
Raute ohne Leerzeichen bleibt Text; eine Überschrift beendet den Absatz
davor — auf jeder Stufe, was Erkennung und Abbruch zusammenhält; und ein
Gemisch aus allem, was der Parser kennt und nicht kennt, kommt
vollständig durch.

## Gegenproben

**1. Der Zustand vor dem Fix, Wächter vorhanden** (enge Erkennung, weiter
Abbruch):

```
5 failed
Error: parseMarkdown: Zeile 1 wurde nicht verbraucht ("#### Die alte Zahl").
Error: parseMarkdown: Zeile 1 wurde nicht verbraucht ("# Eins").
Error: parseMarkdown: Zeile 1 wurde nicht verbraucht ("#kein-leerzeichen …").
```

Alle fünf rot, in Millisekunden, mit der Ursache im Text.

**2. Derselbe Zustand ohne Wächter** — der ursprüngliche Fehler, im Test
reproduziert:

```
FATAL ERROR: Ineffective mark-compacts near heap limit
Allocation failed - JavaScript heap out of memory
Error: worker process exited unexpectedly (code=134, signal=null)
```

Das ist der Unterschied, den der Wächter macht: eine Meldung mit
Zeilennummer statt eines toten Prozesses.

## Tore

| Tor | Ergebnis |
| --- | --- |
| `tsc --noEmit` | 0 Fehler |
| `eslint src tests` | 0 Fehler |
| Playwright, vollständig | **463 passed** (458 + 5 neu) |
| Gegenprobe 1 (vor dem Fix) | 5 rot, mit Zeilennummer |
| Gegenprobe 2 (ohne Wächter) | Prozess stirbt mit `heap out of memory` |
| `pytest` | nicht nötig — keine Datei im Backend geändert |

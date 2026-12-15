# Temperaturen überall in derselben Schreibweise — 15.12.2026

**Branch:** `chore/temperatur-format` · **Basis:** `develop` (`48f9025`)
**Migration additiv:** keine Migration
**Handbuch:** nicht nötig, weil kein Artikel die Schreibweise einer
Temperatur beschreibt und sich an Verhalten und Bedienung nichts ändert.

## Anlass

Punkt 1 des Kleinkram-Auftrags vom 15.12.2026: „alle verbleibenden
Temperaturanzeigen auf `formatTemperature`. Keine Logikänderung."

Der Befund dahinter ist nicht Kosmetik. `formatTemperature` liefert
**Dezimalkomma** (`21,0 °C`); eine Stelle, die `toFixed(1)` selbst an ein
Grad-Zeichen hängt, liefert den **englischen Punkt** (`21.0 °C`). Beides
stand nebeneinander auf demselben Bildschirm — in der Zonenkarte sogar im
selben Feld: der gekappte Sollwert kam über `sollwertText` als `21 °C`,
der ungekappte als `21.0 °C`. Und in der Zimmer-Ansicht zeigte die
Thermostat-Blase `21,0 °C`, während die Zonenkarte daneben `21.0 °C`
schrieb.

## Umgestellt (zehn Stellen in sieben Dateien)

| Datei | Stelle | Vorher |
|---|---|---|
| `zone-card.tsx` | Ist-Temp | `${meanTemp.toFixed(1)} °C`, null → `—` |
| `zone-card.tsx` | Soll (ungekappt) | `${effectiveSetpoint.toFixed(1)} °C`, null → `—` |
| `relay-history.tsx` | `formatGrad` | `${wert.toFixed(1)} °C` |
| `relay-history.tsx` | Ist-Bereich | `(${min.toFixed(1)}–${max.toFixed(1)})` |
| `room-history-chart.tsx` | Tooltip | `${Number(wert).toFixed(1)} °C` |
| `sensor-readings-chart.tsx` | Tooltip | `${num.toFixed(1)} °C` |
| `valve-hint-badge.tsx` | Referenz-Median | `toFixed(1).replace(".", ",")` — schon Komma, nur von Hand |
| `handbuch-werte.tsx` | Werte-Marke | `toLocaleString("de-AT", …)` — schon Komma, nur anders |
| `handbuch-werte.tsx` | Tabelle „angezeigt" | `${f.angezeigt.toFixed(1)} °C` |
| `handbuch-werte.tsx` | Tabelle „wirksam" | null → `—` |
| `devices/[device_id]/page.tsx` | Override-Kachel | `${override.setpoint_celsius.toFixed(1)} °C` |

**Der Ist-Bereich in `relay-history` bekommt `formatDezimal`, nicht
`formatTemperature`** — die Einheit steht schon am Mittelwert davor, und
„(20,0 °C–21,5 °C)" wäre das Grad-Zeichen dreimal in einer Zelle. Das
Komma braucht die Zeile trotzdem, sonst stünden Punkt und Komma
nebeneinander.

## Nicht umgestellt, mit Grund

Vier Stellen bleiben, und das ist eine Entscheidung, keine Lücke. Wer sie
anders will, sagt es — die Umstellung ist dort jeweils eine Zeile, aber
sie **ändert die Darstellung** und fiele damit nicht mehr unter „keine
Logikänderung":

| Stelle | Form | Warum sie bleibt |
|---|---|---|
| `geraetegrenzen-karte.tsx:30` | `${min}–${max} °C` | Ein **Bereich** aus zwei ganzen Zahlen. Je Seite formatiert ergäbe „15,0 °C–25,0 °C" — die Einheit doppelt und zwei Nachkommastellen, die das Gerät gar nicht meldet |
| `einstellungen/temperaturen-zeiten/page.tsx:38,52` | `Bereich ${min}–${max} °C`, `${v} °C` | Dasselbe für die Gültigkeitsmeldung, plus ein Formularfeld, das den **eingegebenen** Text zeigt. Ein eingetipptes „21" zu „21,0 °C" zu machen, während jemand tippt, ist ein Eingriff in die Eingabe |
| `engine-decision-panel.tsx:311,386,478,667` | `${setpoint}°C` | Die **rohen** Engine-Werte aus dem Trace, ganzzahlig und ohne Leerzeichen. Eine Nachkommastelle anzuhängen, die die Engine nicht geschrieben hat, wäre an einer Diagnose-Ansicht die falsche Richtung |
| `tagesplan-form.tsx:86` | `${z.temperatur \|\| "?"} °C` | Zeigt die **Eingabe** eines Formulars, die auch leer sein kann |

Dazu die Recharts-`unit=" °C"`-Angaben an den Achsen (sechs Stellen):
die formatiert die Bibliothek, nicht wir.

## Prüfungen

| Prüfung | Ergebnis |
|---|---|
| `tsc --noEmit` | 0 Fehler |
| `eslint .` | 0 Fehler |
| `next build` | erfolgreich |
| `playwright test` (eigener Build, Port 3127) | **496 passed** (2,2 min) |

**Sechs Tests sind beim ersten Lauf rot geworden, und zwar zu Recht** —
sie hielten die englische Schreibweise fest:

- `devices.spec.ts:312` „21.5 °C", `sprint-14e-zone-header.spec.ts`
  (vier Zusicherungen), `relais-verlauf.spec.ts:250/252`,
  `sprint24d-allgemeinbereiche.spec.ts:500` „17.0 °C".

Mit angepasst, und das ist die eine Stelle, die über die Schreibweise
hinausgeht: **der Platzhalter für „kein Wert" in der Zonenkarte war ein
Geviertstrich (`—`), `formatTemperature` liefert einen
Halbgeviertstrich (`–`)** — denselben, den jede andere Temperaturanzeige
im Haus schon benutzt hat. Der Test hieß deshalb „Null-Werte rendern als
Em-Dash" und heißt jetzt „… als Strich, nicht als 0,0": seine Aussage
war nie der Strichtyp, sondern dass ein fehlender Wert **kein** `0,0`
wird.

**Und eine Negativ-Zusicherung musste mitwandern**, sonst hätte sie
nichts mehr geprüft: `not.toContainText("0.0 °C")` kann nach dieser
Umstellung gar nicht mehr fehlschlagen, weil der Fehlerfall `0,0 °C`
hieße. Sie steht jetzt auf dem Komma (§5.55).

## Was dabei auffiel, aber nicht hierher gehört

`npx prettier --write "src/components/patterns/*.tsx"` formatiert **46
Dateien** um — der Bestand ist nicht prettier-rein, und das Gate dieses
Repos ist `eslint`, nicht `prettier`. Der erste Anlauf dieses PRs hatte
den Glob laufen lassen und damit einen Diff über 46 Dateien erzeugt; das
ist vollständig zurückgenommen worden, der Diff hier umfasst **sieben**
Dateien und 16 Zeilen. Ob der Bestand einmal durch `prettier` soll, ist
eine eigene Frage und keine für einen Kleinkram-PR (§5.1).

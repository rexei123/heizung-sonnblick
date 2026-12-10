# 10.12.2026 — Analyse: Darstellung der Auffälligkeiten

**Migration additiv: keine Migration.** Weder Schema noch Daten werden
angefasst. Geändert sind Texte, Zahlformate und die Oberfläche.

**Handbuch: angepasst** — `seite-analyse.md` (`stand: 2026-12-10`),
`seite-dashboard.md` (`stand: 2026-12-10`), `seite-raumtypen.md`
(`stand: 2026-12-10`, ein Tippfehler „Baeder").

**Stand:** PR offen, nichts gemergt.

## Der Befund

Der Betreiber hat am 10.12.2026 die Produktion durchgesehen und acht
Punkte gemeldet. Sie haben eine gemeinsame Form: **die Regeln rechnen
richtig und schreiben wie ein Protokoll.** „Gaeste", „8.00 Stunden",
„faktor: 4.2", ein Vorschlag auf eine Einstellung, die es nicht gibt.

## Was geändert ist

### 1. Echte Umlaute

**55 sichtbare Texte in 21 Regeldateien.** Betroffen waren Befund-,
Vorschlag- und Titeltexte — nie Bezeichner (`zu_frueh_vorgeheizt`,
`gaestezimmer` bleiben ASCII, sie sind Schlüssel).

Der Wächter dazu steht in `backend/tests/test_analyse_darstellung.py`
und arbeitet **über den Syntaxbaum**, nicht über die Datei. Das ist der
Unterschied zwischen einem Test, der läuft, und einem, der abgeschaltet
wird: ein `grep` über `*.py` findet 160 Treffer, fast alle Bezeichner.
Geprüft werden deshalb nur die Werte der Schlüsselwörter `titel=`,
`befund=`, `text=`, `ziel=`.

Zwei Feinheiten, die beim ersten Versuch fehlten:

- `ae|oe|ue` **nicht hinter einem Vokal oder `q`** — sonst schlägt das
  Muster bei „Quelle", „neuer", „teuer", „Steuerung" an.
- Ein eigener Zweig für den **Wortanfang** (`Uebersteuerung`,
  `Aenderung`, `Oeffnung`): dort steht ein Großbuchstabe vor dem `e`,
  und die erste Fassung hat ihn als Vokal gelesen und geschwiegen.
- `ss` → `ß` braucht eine **Wortliste**, kein Muster. Die Vokallänge
  entscheidet: „muss", „lassen", „Kessel", „Adresse" sind richtig,
  „Mass", „schliesst", „gross" nicht.

Derselbe Wächter liest das Handbuch. Er hat dort **einen echten Fehler
gefunden** („die Baeder der Vorlage") und sieben Fehlalarme, die die
Ausnahmeliste abfängt.

Die Gegenprobe steht im Test: 21 Ersatzschreibungen müssen gefunden,
17 echte Wörter dürfen **nicht** gefunden werden.

### 2. Zahlen deutsch

Eine Stelle im Backend (`auffaelligkeiten/helfer.py`):

```python
zahl(Decimal("8.00"))                 -> "8"
zahl(Decimal("0.846"), stellen=2)     -> "0,85"
zahl(Decimal("4.20"))                 -> "4,2"
dauer(Decimal("1"))                   -> "1 Stunde"
dauer(Decimal("12.5"))                -> "12,5 Stunden"
```

`kelvin()` und `grad()` gehen seither durch dieselbe Stelle, sonst gäbe
es zwei Schreibweisen im selben Satz.

Im Frontend liegt die Entsprechung in `lib/format.ts`
(`formatZahl`, `formatDezimal`, `formatKelvin`).

**Eine Nebenwirkung, die genannt gehört:** `formatTemperature` schrieb
bisher „21.0 °C" und schreibt jetzt „21,0 °C". Das wirkt **auf allen
Seiten**, die Temperaturen zeigen — Dashboard, Zimmerliste,
Geräteseite, Thermostat-Blase —, nicht nur im Reiter Analyse. Die
Änderung an einer zentralen Stelle war die richtige; dass sie weiter
reicht als der Auftrag, ist trotzdem ein Befund und keine Fußnote.
**Vier Playwright-Zusicherungen** in `zimmerliste-ist-soll.spec.ts` und
`sprint-14b-zone-cards.spec.ts` sind deshalb nachgezogen — sie haben die
Nebenwirkung gefunden, und das ist der Beleg, dass sie die richtige
Stelle prüfen.

**Was dieser Zweig *nicht* aufräumt, und das ist ein offener Befund:**
rund fünfzehn weitere Stellen im Frontend formatieren Temperaturen und
Kelvin **an der zentralen Funktion vorbei** (`zone-card.tsx`,
`relay-history.tsx`, `room-history-chart.tsx`, `handbuch-werte.tsx`,
`sensor-readings-chart.tsx` und weitere, je mit eigenem `toFixed(1)`).
Ein Teil davon schreibt bereits deutsch (`valve-hint-badge.tsx`,
`analyse-ventile.tsx` hängen `.replace(".", ",")` an), der andere nicht
— die Oberfläche ist an dieser Stelle **schon heute uneinheitlich**, und
dieser Zweig ändert daran nichts außer bei den sechs Verbrauchern von
`formatTemperature`. Das gehört in einen eigenen PR: es ist ein anderes
Thema, es fasst ein Dutzend Dateien an, und es zieht eigene Tests nach
(§5.1).

**Der Helfer heißt `dauer`, nicht `stunden`.** Die erste Fassung hieß so
und hat in `zu_frueh_vorgeheizt.py` die dortige **Liste** `stunden`
überdeckt: `TypeError: 'list' object is not callable`, ein roter Test in
einer Datei, die nichts mit Formatierung zu tun hat.

### 3. Technische Feldzeilen

Aus der **Karte** entfernt: `faktor`, `rate hier`, `rate gegen`,
`median vorlauf h`, `grenze h`, `geraete`, `median ueberschuss k`,
`anreisen`. In CSV und Schnittstelle stehen sie unverändert.

**Die Zahl je Zimmer in der aufklappbaren Liste bleibt** — und das ist
eine Entscheidung gegen den ersten Leseeindruck des Auftrags. Entfernt
sind die Felder der Karte, also genau die, die der Betreiber aufgezählt
hat. In der Zimmerliste steht etwas anderes: der Wert **dieses
Zimmers**, und er ist der Grund, warum die Liste am 09.12.2026
ausdrücklich mit Zahlen je Zimmer bestellt wurde. „23 Zimmer" allein
sagt nicht, welches wie weit offen stand. Beides zu entfernen hieße, die
Bestellung von gestern mit der von heute zu überschreiben, ohne dass
eine von beiden das verlangt. **Wenn das falsch gelesen ist, ist es eine
Zeile Arbeit.**

### 4. Das × oben rechts

`wegklicken-knopf.tsx`, Material Symbol `close`, `title="Wegklicken"`,
`aria-label="„<Titel>" wegklicken"`. Der breite Knopf zwischen Befund
und Vorschlag ist weg.

**Der erste Versuch stand an der falschen Stelle.** Die Kopfzeile hatte
`flex-wrap`, und bei einem langen Befundtext rutschte das × unter den
Text statt in die Ecke — sichtbar erst im Playwright-Bild, nicht im
Test. `flex-wrap` ist raus, der Textblock schrumpft (`min-w-0 flex-1`),
der Knopf bleibt ganz (`shrink-0`).

### 5. Erklärtexte hinter dem ⓘ

`info-hinweis.tsx`. **Ein Knopf, kein Tooltip** — `aria-expanded`,
`aria-controls`, und der Text erscheint als Text. Ein Hinweis, den nur
die Maus erreicht, war der Befund aus §5.57; ihn hier zu wiederholen,
nur weil er kleiner aussieht, wäre derselbe Fehler.

Zwei Stellen: die Schranke über der Liste und der Kopf der
Tipps-Kachel.

### 6. „Sammelt Daten"

Je Regel eine Zeile: „Bei Kälte wird mehr hochgedreht — wartet auf
Wetterdaten: 5 von 14 Tagen." Der Satz „Sie sagen nicht, dass alles in
Ordnung ist — sie sagen nichts" ist aus der Oberfläche entfernt. Im
Handbuch steht er weiter, dort erklärt er etwas.

### 7. Zahl und Liste

Aus der Klammer `(8 von 11, x %)` neben acht Namen wird **„Betrifft (2 Zimmer):"**
— die Zahl ist die Länge **dieser Liste**. Wie groß die Gruppe ist,
sagt der Befundsatz („in 2 von 11 belegten Zimmern").

Gemischte Listen (ein Zimmer mit Kennung, eines ohne) bekommen **keine**
Zahl: eine Klammer, die nur die Hälfte zählt, ist schlimmer als keine.

### 8. Nur erreichbare Vorschläge

Regel 5 („Nordseite friert") schlug einen **eigenen Sollwert für die
Nordseite** vor. Diese Einstellung gibt es nicht. Der Vorschlag lautet
jetzt „Soll der betroffenen Zimmer anheben — sie stehen unten als
Links", mit dem Hinweis, **nicht** den hausweiten Wert zu nehmen.

Dazu vier Tests, die jede Marke der Regeln gegen die Oberfläche halten:
jede `ZielArt` hat einen Fall in `lib/analyse/ziel.ts`, jeder Fall zeigt
auf eine Seite, die es unter `frontend/src/app` gibt, und jeder Reiter
im Ziel kommt auf dieser Seite vor. Gegenprobe mit erfundenen Pfaden
(`/gibtsnicht`) schlägt an.

## Prüfungen

| Prüfung | Ergebnis |
|---|---|
| `pytest` (Backend, gesamt) | 1322 grün, 1470 übersprungen (ohne Datenbank) |
| `pytest tests/test_analyse_darstellung.py` | 25 grün |
| `mypy src` | sauber, 218 Dateien |
| `ruff check` / `ruff format --check` | sauber |
| `tsc --noEmit` | sauber |
| `eslint` | sauber |
| Playwright (gesamt) | **490 grün** |

**Die übersprungenen Tests sind die mit Datenbank** — Docker lief auf
diesem Rechner nicht. Sie laufen in CI. Neue Datenbank-Tests gibt es in
diesem Zweig nicht, §5.50 ist damit nicht berührt.

## Bilder

Der Lauf schreibt Karte, Liste und Kachel nach
`frontend/test-results/screens/` und hängt sie an den Playwright-Bericht
(`testInfo.attach`). **Kein Pixelvergleich:** ein eingechecktes Vorbild
ist auf einem anderen Rechner mit anderen Schriften rot, ohne dass sich
etwas geändert hat.

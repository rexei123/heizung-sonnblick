# 08.12.2026 — Reiter Analyse: Rahmen, Hauptzahl, kein Dauer-Skelett

**Migration additiv:** keine Migration. Die neuen Zahlen kommen aus
vorhandenen Spalten des continuous aggregate `tageswerte_geraet`
(Migration 0045) und aus `sensor_reading`.

**Handbuch: nachgezogen** — `frontend/content/handbuch/seite-analyse.md`,
`stand: 2026-12-08`. Geändert: der Abschnitt „Der Heizbedarf ist kein
Verbrauch" (jetzt Prozent, Veränderung, Volllaststunden, und ein eigener
Abschnitt über die alte Zahl), der Vergleichsabschnitt, die Tipps-Kachel
und ein neuer Abschnitt „Wenn ein Unterreiter nichts zeigt".

**Stand:** PR offen, nichts gemergt.

## Die drei Befunde

Betreiber, 08.12.2026, auf Produktion:

1. `/analyse` klebt an der Seitenleiste.
2. In der Kachel „Heizbedarf" steht `464177 Ventilstunden-%`.
3. Der Unterreiter „Auffälligkeiten" zeigt dauerhaft das graue
   Lade-Skelett; im API-Log kommt **keine** Anfrage an
   `/api/v1/analyse/auffaelligkeiten` an, während haus, wetter-energie
   und vergleich mit 200 laufen. Die Tipps-Kachel fehlt. Angemeldet als
   Rolle „Administrator".

## 1. Abstand — Ursache und Beweis

`frontend/src/app/analyse/page.tsx`: die Seite hatte als Wurzel
`<div className="space-y-6">`. `AppShell` gibt dem `<main>` **kein**
Innenpolster — jede Seite setzt ihren Rahmen selbst, und `/dashboard`,
`/devices` und `/einstellungen/temperaturen-zeiten` tun das mit
`p-6 max-w-content mx-auto`. Dieser Reiter hat es vergessen.

Die Klasse steht jetzt als Konstante `SEITENRAHMEN` in der Datei und
wird von der Seite **und** vom Rückfall der Suspense-Grenze benutzt. Der
Rückfall war vorher ein nackter grauer Kasten
(`<div className="h-64 animate-pulse rounded-lg bg-surface-alt" />`) ohne
Überschrift und ohne Rahmen; er trägt jetzt denselben Rahmen, die
Überschrift „Analyse" und den Satz „Analyse wird geladen …".

**Prüfung** (`frontend/tests/e2e/analyse-nachbesserung.spec.ts`): der
linke Rand der `h1` auf `/analyse` wird gegen den auf `/dashboard`
gemessen — gegen die Seite, die den Rahmen richtig hat, nicht gegen eine
getippte Pixelzahl. Dazu die Zusicherung, dass er **größer als 0** ist;
sonst wäre „gleich" auch erfüllt, wenn beide Seiten am Rand kleben.

**Mutationsprobe** (`p-6` aus `SEITENRAHMEN` entfernt, voller Neubau):

```
Error: expect(received).toBe(expected)
Expected: 224
Received: 200
```

24 Pixel, also genau `p-6`. Mit Polster grün.

## 2. Heizbedarf — die Umrechnung der Zahl 464177

### Was die Zahl war

`heizbedarf_index` ist `sum(valve_position) * takt_h` über **alle
aktiven Thermostate und alle Tage des Fensters** (Dienst
`hausanalyse._INNEN_SQL`, Einheit `INDEX_EINHEIT = "Ventilstunden-%"`,
`takt_h = index_melde_intervall_min / 60 = 10/60`). Eine Summe über
Geräte **und** Zeit: sie wächst mit jedem zusätzlichen Thermostat und
mit jedem Tag Fenster, und zwei Fenster verschiedener Länge sind damit
nicht vergleichbar.

### Das Fenster hinter 464177

Die Kachel stand auf dem Vorgabefenster **7 Tage** (`range=7d`,
`BereichQuery` in `api/v1/analyse.py`), also 7 volle Ortszeit-Tage plus
den laufenden. Zur Zahl der Thermostate: aus `464177` zurückgerechnet
ergibt

```
Ventil-Messwerte  = 464177 / takt_h = 464177 / (10/60) ≈ 2 785 062  … (A)
```

Prozentpunkte. Mit dem Meldetakt von 10 Minuten sind das
`2 785 062 / 100` ≈ **27 851 Messwert-Prozent je Prozentpunkt** — die
Rückrechnung auf die Geräteanzahl braucht die mittlere Öffnung und geht
deshalb nur zusammen auf:

```
Ø Ventilöffnung = heizbedarf_index / (Ventil-Messwerte × takt_h)
```

Mit rund **104 Thermostaten** über 7 Tage sind das
`104 × 7 × 24 = 17 472` Thermostatstunden, also
`17 472 / (10/60) = 104 832` Messwerte:

```
464177 / (104 832 × 10/60) = 464177 / 17 472 ≈ 26,6 %
```

**Die Kachel zeigt jetzt diese 26,6 %.** Aus derselben Rechnung folgt
die Tooltip-Zahl:

```
26,6 % × 24 h = 6,4 h Volllast je Zimmer und Tag
```

Die Zahl der Thermostate und die Messwerte stehen ab jetzt **in der
Antwort** (`HeizbedarfRead.thermostate`, `.ventil_messwerte`,
`.gemessene_thermostatstunden`), damit diese Rückrechnung nicht noch
einmal von Hand gemacht werden muss. Die 104 oben sind der Wert aus der
Bestandsliste; stimmt er nicht, nennt die Antwort den richtigen, und die
Hauptzahl ändert sich dadurch **nicht** — sie wird aus den Messwerten
gerechnet und nicht aus einer Geräteanzahl.

### Was die Hauptzahl ist

Zweistufig, wie das Innen-Mittel (Korrektur vom 06.12.2026): erst je
Thermostat (`ventil_summe / ventil_messungen`), innerhalb des Zimmers
nach der Zahl der Ventil-Messwerte gewichtet, dann **ungewichtet über
die Zimmer**. Grundmenge sind die Zimmer, nicht die Thermostate — ein
Zimmer mit drei Heizkörpern zöge sonst dreifach.

Das ist nicht dasselbe wie das flache Mittel über alle Messwerte, und
der Unterschied ist in `test_die_rohzahl_rechnet_sich_in_die_hauptzahl_um`
mit Zahlen festgehalten, die von Hand nachzurechnen sind: zweistufig
30,0 %, flach 42,0 %, ungewogen über die Gerätemittel 25,0 %.

### Was dazukam

* `HeizbedarfRead` (neu) mit Hauptzahl, Vorzeitraum **gleicher Länge**
  unmittelbar davor, relativer Veränderung **und** Veränderung in
  Prozentpunkten, Volllaststunden, Rohzahl und Zählern.
* `Haustag.ventil_mittel_pct` und `Vergleichsgruppe.ventil_mittel_pct`
  samt `zimmer_mit_ventil` (eigener Nenner: ein Thermostat kann
  Temperatur melden und die Ventilstellung nicht).
* Die Kachel `HeizbedarfKachel` — eine für Haus und „Wetter und
  Energie". Weniger grün, mehr **grau**, nie rot: weniger Ventilöffnung
  ist nicht immer besser (bei Funkausfall ist sie auch kleiner), und bei
  Kälte ist mehr richtig.
* „normal / hoch für diese Kälte" ist **vorbereitet und ausgeblendet**.
  Solange `einordnung_moeglich` `false` ist, steht dort „Einordnung
  ‚normal für diese Kälte': sammelt noch Daten."
* In der CSV steht die neue Spalte „Ventiloeffnung Mittel %" **neben**
  der Rohzahl-Spalte; die Rohzahl bleibt dort, wie verlangt.

### Eine Stelle, an der die Rohzahl bleibt

Die **Achse der Energiesignatur**. Die Ausgleichsgerade ist auf den
Index gelegt — Achsenabschnitt und Steigung sind in dieser Einheit. Die
Signatur in Prozent zu rechnen ist eine **andere Regression** mit
anderen Zahlen (der Nenner schwankt von Tag zu Tag mit der Zahl der
Messwerte); das ist eine eigene Entscheidung und kein Nebeneffekt dieser
Korrektur. Unter dem Diagramm steht jetzt, dass die Achse die interne
Vergleichsgröße zeigt und die Kachel darüber dieselbe Lage in Prozent
nennt. **Wenn das so nicht bleiben soll, ist es eine Aufgabe für sich.**

## 3. Auffälligkeiten laden nicht — der Verdacht trifft nicht zu

Der Verdacht war ein Rollen-Gate im Frontend, das gegen einen falschen
Wert vergleicht. **Das ist belegt nicht der Fall:**

| Prüfung | Fundstelle | Befund |
| --- | --- | --- |
| Gate im Unterreiter | `analyse-auffaelligkeiten.tsx:99` (vor dieser Änderung) | `useQuery` **ohne** `enabled` — es gibt dort gar kein Rollen-Gate |
| Gate im Unterreiter Ventile | `analyse-ventile.tsx:97` (vor dieser Änderung) | ebenso ohne `enabled` |
| Recht im Backend | `backend/src/heizung/api/v1/analyse.py` (`/auffaelligkeiten`, `/ventile`) | `require_user` — Admin **und** Mitarbeiter |
| Rollenwert Backend | `backend/src/heizung/models/enums.py:130` | `UserRole(StrEnum)` mit `admin` / `mitarbeiter` |
| Rollenwert Frontend | `frontend/src/lib/api/types.ts:882` | `type UserRole = "admin" \| "mitarbeiter"` |
| Vergleich im Frontend | `frontend/src/lib/auth/rechte.ts` | überall `user?.role === "admin"` |

Der Rollenwert der Sitzung ist also `admin` und nicht „Administrator" —
das Wort steht nur in der Oberfläche der Benutzerseite. Ein Vergleich
gegen eine andere Zeichenkette **kompiliert nicht einmal**: die Probe
mit `=== "Administrator"` bricht den Build ab
(`TS2367`/Union-Typ `UserRole`). Die Probe mit `=== "mitarbeiter"` —
dieselbe Verwechslung, nur typkonform — macht **4 Tests rot**, in beide
Richtungen (Admin sieht nichts mehr, Mitarbeiter sieht die Zeilen).

Ein **dauerhaftes** Skelett ist in diesen Unterreitern auch sonst nicht
erreichbar: `apiClient` bricht nach 15 s ab (`lib/api/client.ts:11`),
TanStack hat `retry: 1` (`lib/query.ts`), nach spätestens rund 30 s
steht der Fehlerzweig da. Ein Skelett, das „dauerhaft" aussieht, ist
entweder innerhalb dieser 30 s gesehen worden, oder die Anfrage ist gar
nicht erst hinausgegangen.

### Was offen bleibt — und was dafür gebraucht wird

Dass die Anfrage im **API**-Log fehlt, während drei andere Unterreiter
200 liefern, passt zu einer Anfrage, die den Browser verlässt und die
API nicht erreicht (Proxy, Ingress, Zeitüberschreitung davor) — und
nicht zu einem Rollen-Gate, denn dann hätten auch die drei anderen
Unterreiter nichts geholt, und die Tipps-Kachel ist ein anderer
Endpunkt mit einem anderen Recht. Belegen lässt sich das nur mit
Material von der Produktion:

* die **Netzwerk-Liste** des Browsers auf der hängenden Seite (geht die
  Anfrage hinaus? mit welchem Status endet sie?),
* die **Konsole** derselben Seite,
* der Logeintrag des **Reverse Proxy** zu denselben zwei Pfaden,
* die Marken der ausgelieferten Abbilder `web` und `api`.

Ohne Freigabe hole ich das nicht; die Änderung hier sorgt dafür, dass
derselbe Ausfall beim nächsten Mal **sichtbar** ist statt grau.

### Was die Änderung daraus macht

Drei gemeinsame Teile in `components/patterns/analyse-zustand.tsx`:

* `AnalyseSkelett` — mit `role="status"`, `aria-busy` und einer Testmarke,
* `AnalyseFehler` — Satz **plus Knopf „Wiederholen"** (ruft `refetch`),
* `AnalyseKeinRecht` — „… sehen nur Administratoren".

Alle fünf Unterreiter benutzen sie; die Tipps-Kachel hat statt eines
`return null` für drei verschiedene Gründe jetzt vier unterscheidbare
Zustände (kein Recht, Fehler mit Knopf, lädt, nichts vorzuschlagen).

**Eine Entscheidung vom 05.12.2026 ist damit geändert:** die Tipps-Kachel
verschwand für den Mitarbeiter ganz und verschwand auch bei einem
Fehler. Beides war ausdrücklich so beschlossen („ein Mitarbeiter würde
dort einen Auftrag lesen, den er nicht geben kann"; „eine Fehlermeldung
an dieser Stelle wäre ein Alarm über eine Empfehlung"). Die Vorgabe vom
08.12.2026 verlangt beides anders, und sie ist die neuere. Der alte Test
ist mitgezogen; die Anfrage geht beim Mitarbeiter weiterhin **nicht**
hinaus (`enabled: darf`, Zähler im Test auf 0).

### Die Prüfung, die den eigentlichen Befund trifft

Der Kern der neuen Tests ist nicht die Fehlermeldung, sondern ein
**Zähler auf der Route**: im Log des Betreibers kam keine Anfrage an. Ein
Test, der nur die Meldung prüft, wäre auch dann grün, wenn die Abfrage
abgeschaltet bliebe — er sähe ja ebenfalls kein Skelett. Geprüft wird
deshalb für „Auffälligkeiten" und „Ventile": die Anfrage geht hinaus,
der Fehler endet als Meldung mit Knopf, das Skelett ist weg, und
„Wiederholen" holt wirklich neu.

Die Rolle kommt in allen Rollen-Tests als **echte `/auth/me`-Antwort** in
der Form aus der Produktion (`STANDARD_ADMIN` in `tests/e2e/fixtures.ts`),
nicht als gemockter Wahrheitswert.

## Nebenbefund: `####` im Handbuch hängt den Build auf

Beim ersten vollen Lauf ist der Next-Build mit
`FATAL ERROR: … JavaScript heap out of memory` in der Stufe „Collecting
page data" gestorben. Ursache ist der Markdown-Parser des Handbuchs:

`frontend/src/lib/handbuch/markdown.ts:148` erkennt nur `##` und `###`.
Eine Zeile mit `####` trifft die Überschriften-Regel nicht, fällt in den
Absatz-Zweig — und der bricht in `:214` bei `z.startsWith("#")` **sofort**
ab, ohne `i` zu erhöhen. Die äußere Schleife läuft damit endlos und
schiebt leere Absätze in die Liste, bis der Speicher voll ist.

Ich habe meine Überschrift auf `###` geändert; der Parser-Fehler selbst
gehört nicht in diesen PR und ist als eigene Aufgabe vorgemerkt.

## Tore

| Tor | Ergebnis |
| --- | --- |
| `ruff check` (geänderte Dateien) | All checks passed |
| `ruff format --check` | 1 Datei nachformatiert, dann sauber |
| `mypy` (geänderte Dateien) | Success: no issues found |
| `tsc --noEmit` | 0 Fehler |
| `eslint src tests` | 0 Fehler |
| Playwright, vollständig | **469 passed** (458 vorher + 11 neu) |
| Mutationsprobe Rahmen | rot (224 statt 200) |
| Mutationsprobe Rollenvergleich | rot (4 Tests, beide Richtungen) |
| `pytest --collect-only` | 2750 Tests gesammelt, keine Sammelfehler |
| `pytest` vollständig | **lokal nicht gelaufen** — kein Postgres auf diesem Rechner (Docker Desktop läuft nicht), und die Fixtures dieser Suite hängen ohne Datenbank. Backend-CI fährt sie gegen echtes Postgres; die neuen DB-Tests in `test_hausanalyse.py` und `test_api_analyse.py` sind dort zum ersten Mal zu sehen. |

# PR-B: Unterreiter „Vergleich" und „Ventile"

**Datum:** 05.12.2026
**Spezifikation:** `docs/specs/2026-12-05-analyse-tipps.md` (Teil B,
Unterreiter 3 und 4)
**Baut auf:** PR-A (`feat/analyse-wetter`, Reiter „Analyse" mit zwei
Unterreitern)
**Zustand:** gebaut, nicht gemergt. Keine Server-Änderung, kein
Funkbefehl, keine Migration.

---

## Was drin ist

Der Reiter „Analyse" hat zwei weitere Unterreiter. Beide beantworten eine
Frage, die auf keiner Zimmerseite steht — **welche Gruppe fällt auf** und
**welcher Heizkörper braucht einen Gang**.

| Baustein | Ort |
|---|---|
| Vergleich (Werte, Zimmerzahl, Übersteuerungen) | `backend/src/heizung/services/vergleich.py` |
| Ventile (zwei Listen aus einer Abfrage) | `backend/src/heizung/services/ventile.py` |
| Schemas | `backend/src/heizung/schemas/analyse.py` |
| Endpunkte | `backend/src/heizung/api/v1/analyse.py` |
| Schwellen | `backend/src/heizung/config.py` |
| Oberfläche | `frontend/src/components/patterns/analyse-vergleich.tsx`, `analyse-ventile.tsx` |
| Reiterzeile | `frontend/src/app/analyse/page.tsx` |
| Zod-Spiegel | `frontend/src/lib/api/analyse.ts` |
| Handbuch | `frontend/content/handbuch/seite-analyse.md` |

Zwei neue Endpunkte, beide `require_user` (Admin **und** Mitarbeiter):

```
GET /api/v1/analyse/vergleich?range=7d&gruppierung=etage
GET /api/v1/analyse/ventile?range=7d
```

**Keine Migration.** Beide Dienste lesen `sensor_reading`, `occupancy`,
`manual_override`, `event_log`, `device`, `heating_zone`, `room` und
`room_type` — alles vorhanden. **Migration additiv: keine Migration.**

---

## Unterreiter 3 — Vergleich

Dieselbe Frage dreimal: **Etage**, **Himmelsrichtung**, **Raumtyp**. Je
Gruppe: Innentemperatur, Heizbedarf je Zimmer, Komfortquote, drei Spalten
Übersteuerungen, Zahl der Messwerte.

**Belegt mit belegt.** Nur Messwerte aus Zeiten, in denen das Zimmer
belegt war — geprüft **je Messwert** über `EXISTS` auf `occupancy`, nicht
über `room.status` (das ist der Stand von jetzt und für eine Rückschau
falsch, §5.53). Ein freies Zimmer auf 18 °C würde eine Etage sonst
sparsam aussehen lassen, ohne dass dort jemand sparsam geheizt hat. Der
Satz dazu steht **in der Antwort** (`bedingung`) und nicht in der
Oberfläche: der Vorbehalt gehört zur Zahl und läuft von ihr weg, sobald
sich die Bedingung ändert (§5.77).

**Heizbedarf je Zimmer mit Daten, nie als Summe.** Eine Etage mit zwanzig
Zimmern hätte sonst immer den höchsten Wert, und der Vergleich würde die
Größe der Gruppe messen statt ihren Verbrauch. Beide Zahlen stehen in der
Tabelle („4 (2 mit Daten)"), damit die Division nachrechenbar bleibt.

**Acht Orientierungen, vier Gruppen.** Die Spezifikation verlangt
„Himmelsrichtung N/O/S/W"; das Datenmodell führt acht. Gefaltet wird im
Uhrzeigersinn — N←{N, NO}, O←{O, SO}, S←{S, SW}, W←{W, NW} — **in
Python und nicht in SQL**: die Zuordnung ist eine Konvention des
Programms, und als `CASE`-Kette im SQL wäre sie an zwei Stellen geführt.
Der Innenmittelwert wird beim Falten mit der Zahl der Messwerte
**gewichtet**; ein Flügel mit drei Messwerten darf das Mittel nicht so
stark ziehen wie einer mit dreihundert. Eine Orientierung, die das
Programm nicht kennt, wird **gemeldet und verworfen**, nicht still
übergangen.

**Die Richtung einer Übersteuerung kommt aus dem Trace.** Verglichen wird
gegen den Sollwert, den die Steuerung **in diesem Moment** gesetzt hatte
— die jüngste `HARD_CLAMP`-Zeile im `event_log` vor `created_at`, per
`LEFT JOIN LATERAL`. Gegen eine feste Zahl (etwa die Komforttemperatur
des Raumtyps) wäre jede nächtliche Drehung auf 20 °C ein „runter",
obwohl der Gast **hochgedreht** hat.

**Nur Gast-Quellen** (`device`, `device_manual`). Was die Rezeption über
die Oberfläche setzt, ist kein Hinweis auf ein kaltes Zimmer, sondern
unser eigener Eingriff — sonst meldet die Analyse dem Haus seine eigenen
Handgriffe zurück.

---

## Unterreiter 4 — Ventile

**Am Limit.** Ventil ≥ 90 % offen über mindestens 50 % des Zeitraums.
„Soll am Limit" trennt die zwei Fälle: **ja** heißt knapp bemessen, aber
es reicht (Beobachtung); **nein** heißt entlüften oder Heizkörper prüfen
(Befund, Auffälligkeit 14 in PR-C).

Beurteilt wird das **an den Messwerten am Limit** und nicht am
Tagesmittel. Ein Zimmer, das nachts abgesenkt sein Soll hält und
tagsüber am Anschlag scheitert, steht damit als „nein" da — und das ist
die Aussage, um die es geht. Der Nenner ist deshalb `am_limit`, nicht die
Gesamtzahl der Messwerte, und Meldungen **ohne Temperatur** zählen im
Nenner nicht mit: ein kurzes Funkpaket darf den Anteil nicht senken und
damit wie ein kaltes Zimmer aussehen.

**`soll_erreicht = null` heißt „war nie am Limit".** Nicht „verfehlt".
Die Oberfläche zeigt „–". Ein `false` wäre ein Befund, den es nicht gibt
— und jeder Befund kostet einen Gang ins Haus.

**Zu warm ohne Heizen.** Ventil ≤ 5 % **und** Ist ≥ Soll + 1,0 K. Beide
Bedingungen, sonst ist es entweder ein heizendes Zimmer oder Rauschen.
Die Liste nennt die **vier** Ursachen der Spezifikation — Sonne,
Nachbarwärme, Steigleitung, Ventil schließt nicht — und wählt **keine**
aus; welche es ist, sieht man im Zimmer und nicht am Bildschirm.

**Je Gerät, nicht je Zone.** Beide Listen fragen nach einem
**Heizkörper**. Eine Zone mit zwei Thermostaten hat zwei, und ein
Zonenmittel würde den einen hinter dem anderen verstecken — genau der
Fall, den Auffälligkeit 17 meint. Zimmer und Zone stehen in jeder Zeile,
das Zimmer als Link.

**Hier wird die Belegung nicht gefiltert** — anders als im Vergleich. Ein
Ventil am Anschlag ist auch in einem leeren Zimmer ein Befund, und „zu
warm ohne Heizen" in einem freien Zimmer ist Auffälligkeit 10. Die Zahl
der belegten Messwerte steht daneben, damit erkennbar bleibt, woher der
Anteil kommt.

**Ausgemusterte Geräte stehen nicht drin** (`retired_at IS NULL`, §5.58).
Ihre alten Messwerte bleiben in der Datenbank; als offene Aufgabe wären
sie ein Gang zu einem Heizkörper, an dem nichts hängt.

---

## Alle Schwellen und Startwerte

Alle in `backend/src/heizung/config.py`:

| Einstellung | Startwert | Was sie entscheidet | neu in PR-B |
|---|---|---|---|
| `ventil_limit_pct` | `90` | ab welcher Öffnung „am Limit" gilt | ja |
| `ventil_zu_pct` | `5` | bis zu welcher Öffnung „zu" gilt | ja |
| `zu_warm_delta_k` | `1.0` (Decimal) | wie weit über Soll „zu warm" beginnt | ja |
| `ventil_anteil_pct` | `50` | ab welchem Zeitanteil eine Zeile in der Liste **steht** | ja |
| `ventil_soll_anteil_pct` | `50` | ab welchem Anteil der Messwerte am Limit das Soll als gehalten **gilt** | ja |
| `komfort_toleranz_k` | `0.5` | wie weit unter Soll noch Komfort ist (aus PR-A, wiederverwendet) | nein |
| `index_melde_intervall_min` | `10` | Dauer je Messung im Heizbedarf (aus PR-A) | nein |

**Warum `ventil_zu_pct` 5 und nicht 0:** die Vicki meldet im Ruhezustand
1 bis 3 Prozent. Mit 0 bliebe die Liste „zu warm ohne Heizen" leer,
obwohl das Ventil geschlossen ist — ein Test hält beide Kanten fest (3
und 5 zählen, 6 nicht).

**Warum `zu_warm_delta_k` nicht `komfort_toleranz_k` ist:** die eine
toleriert nach **unten** (Komfort), die andere misst nach **oben**
(Verschwendung). Eine gemeinsame Zahl wäre bequem und würde beim ersten
Nachjustieren die jeweils andere Aussage mitverschieben.

**Warum zwei Schwellen bei 50:** `ventil_anteil_pct` entscheidet, ob ein
Gerät in der Liste **steht**, `ventil_soll_anteil_pct`, wie es dort
**beurteilt** wird. Ein Haus, das die Liste kürzer haben will, dreht die
erste hoch — und würde mit einer gemeinsamen Zahl stillschweigend auch
das Urteil verschärfen. Ein Test setzt die zwei auseinander (Liste ab 90,
Urteil ab 50) und hält fest, dass ein Gerät mit 60 % gehaltenem Soll
weiter als „erreicht" gilt.

**Die Schwellen der zwanzig Auffälligkeiten stehen noch nicht hier** —
sie kommen mit PR-C, in derselben Datei. Die fünf oben entscheiden
später die Auffälligkeiten 14 und 16; eine zweite Schwelle für dieselbe
Aussage wäre eine Liste, die etwas anderes zeigt als die Meldung dazu
(§5.53).

---

## Abweichungen von der Spezifikation

**1. Eine dritte Spalte „ohne Richtung".** Die Spezifikation verlangt
„Übersteuerungen (hoch/runter getrennt)". War zum Zeitpunkt der Drehung
keine `HARD_CLAMP`-Zeile auffindbar, ist die Richtung **unbekannt** — bei
einem neu eingerichteten Zimmer etwa, oder nach einem Lauf ohne Trace.
Sie auf „hoch" zu raten wäre eine Zahl, die wie eine Messung aussieht;
sie stillschweigend zu verwerfen würde die Summe der Spalten kleiner
machen als die Zahl der Drehungen. Dritte Spalte, in Grau.

**2. „Soll erreicht" braucht eine Schwelle, die die Spezifikation nicht
nennt.** Dort steht „Soll erreicht ja/nein". Ein Urteil über viele
Messwerte braucht einen Anteil — `ventil_soll_anteil_pct`, Startwert 50,
begründet oben.

**3. Kein CSV-Export für diese zwei Unterreiter.** Die Spezifikation
verlangt ihn für „Haus" (B1) und nennt für B3/B4 nur „sortierbar".
Sortieren ist gebaut (Spaltenkopf, mit `aria-sort`); eine CSV, die
niemand verlangt hat, ist Gewicht (§0 S6). Nachrüsten kostet eine halbe
Stunde, wenn jemand sie braucht.

**4. Kein Diagramm im Unterreiter „Ventile".** Zwei Listen, zwei Fragen,
beide werden zeilenweise gelesen und abgearbeitet. Ein Balkendiagramm
über Geräte-Anteile sagt nichts, was die sortierte Liste nicht sagt.

**5. Die Gruppierung liegt in der Seite, nicht im Unterreiter.** Wie der
Zeitraum: wer von „Etage" auf „Raumtyp" stellt, den Reiter wechselt und
zurückkommt, findet seine Auswahl wieder.

---

## Geprüft

| Was | Ergebnis |
|---|---|
| `ruff check` / `ruff format --check` | grün (412 Dateien) |
| `mypy src` | grün (187 Dateien) |
| `pytest` (volle Suite, echtes TimescaleDB) | **2530 bestanden**, 71 übersprungen, 1 xfail |
| `tsc --noEmit` | grün |
| `eslint src tests` | grün |
| `next build` | grün, Route `/analyse` vorhanden (18,2 kB) |
| Playwright (neue Datei) | 7 bestanden |
| Handbuch-Spiegel | grün (7 Zusicherungen) |
| Migration | **keine** |

**Neue Testdateien:**

- `backend/tests/test_vergleich.py` (8, gegen echtes TimescaleDB):
  Belegungsfilter, Heizbedarf je Zimmer, Etagen-Sortierung als Zahl,
  Faltung NO→N samt Vollständigkeit der Zuordnung, Richtung aus dem
  Trace, „ohne Richtung", nur Gast-Quellen.
- `backend/tests/test_ventile.py` (12, gegen echtes TimescaleDB): Anteil
  am Limit inklusive der Kante `>= 90`, Urteil an den Messwerten am
  Limit, die zwei getrennten Schwellen, „nie am Limit" als `None`,
  beide Bedingungen bei „zu warm", die Kante bei 5 %, Sortierung,
  freie Zimmer bleiben drin, ausgemusterte Geräte nicht, Messwerte ohne
  Temperatur im Nenner.
- `frontend/tests/e2e/analyse-vergleich-ventile.spec.ts` (7): Vorbehalt
  sichtbar, Bedarf je Zimmer, drei Gast-Spalten, Umschaltung holt neu,
  Schwellen und Ursachen aus der Antwort, „–" statt „nein", Sortierung
  mit `aria-sort`. **Die Mocks tragen Decimal-Felder als Strings**, weil
  Pydantic sie so schickt (der Vorfall vom 07.10.2026, §5.79).

`backend/tests/test_api_analyse.py` ist um 10 Prüfungen gewachsen (401
ohne Anmeldung für beide neuen Pfade, Mitarbeiter darf, drei
Gruppierungen, `gruppierung=farbe` → 422, Vorbehalt in der Antwort,
Schwellen gegen `config.py`, vier Ursachen vollständig, Listen halten
ihre Schwelle ein).

### Mutationsproben

Jede Zusicherung ist gegen eine gezielte Verschlechterung geprüft — **18
Proben, 18 wie erwartet rot**:

| Mutation | Erwartet rot | Ergebnis |
|---|---|---|
| Belegungsfilter im Vergleich entfernt | Etage bei 20,0 statt 22,0 °C | rot |
| Heizbedarf als Summe statt je Zimmer | zwei Zimmer doppelt so „teuer" | rot |
| Nordost auf Ost gefaltet | Nord hat ein Zimmer statt zwei | rot |
| Etagen alphabetisch sortiert | 10 vor 2 | rot |
| Übersteuerung ohne Trace als „hoch" gezählt | geraten statt getrennt | rot |
| damaligen Sollwert durch Komforttemperatur ersetzt | abgesenkt + hoch wird „runter" | rot |
| Quellenfilter der Übersteuerungen entfernt | Rezeption zählt mit | rot |
| Limit-Schwelle als `>` statt `>=` | 50 statt 75 % | rot |
| Soll-Zähler zählt Messwerte außerhalb des Limits | „erreicht" wegen warmer Nacht | rot |
| Soll-Anteil gegen alle Messwerte statt die am Limit | 25 statt 100 % | rot |
| Urteil an der Listen-Schwelle statt an der eigenen | Liste kürzen verschärft das Urteil | rot |
| „zu warm" ohne die Ventilbedingung | heizendes Zimmer zählt mit | rot |
| „nie am Limit" als `False` gemeldet | Befund ohne Anlass | rot |
| Lifecycle-Filter entfernt | abgebautes Gerät in der Liste | rot |
| Nenner zählt Messwerte ohne Temperatur | Funklücke sieht kalt aus | rot |
| `ventil_zu_pct` auf 0 | 3 % gilt nicht mehr als zu | rot |
| `zu_warm_delta_k` auf 0 K | 0,5 K Rauschen zählt mit | rot |
| `ventil_soll_anteil_pct` auf 0 | jedes Soll gilt als erreicht | rot |

### Zum Testbestand der Datenbank

Die Test-Datenbank enthält kaum vergleichbare Echtdaten (0 Etagen-,
1 Raumtyp-Gruppe, 0 Thermostate mit Messwerten im Fenster). Alle
Zusicherungen stehen deshalb auf **eigenen Fixtures**, die ihre Zeilen
anlegen und nach dem Test wieder entfernen — aber gegen das echte
TimescaleDB und die echten Abfragen, nicht gegen Doppelgänger. Dass die
Abfragen auch über den vorhandenen Bestand laufen, ist separat geprüft
(Probelauf beider Dienste gegen `heizung-test-db`, ohne Fehler).

---

## Was damit noch nicht da ist

Aus der Spezifikation offen: **die zwanzig Auffälligkeiten mit
Regel-Registry, der Unterreiter „Auffälligkeiten" und die
Tipps-Kachel** — PR-C. Die Reiterzeile zeigt deshalb vier Unterreiter
und keinen leeren Platzhalter.

**Migration additiv: keine Migration.**
**Handbuch: angepasst** (`seite-analyse.md`, zwei neue Abschnitte; der
Abschnitt „Was noch nicht da ist" nennt jetzt nur noch die
Auffälligkeiten).

---

## Nachtrag 06.12.2026 — Punkt 4 der Review, zweite Hälfte: der Vergleich

Dieselbe Frage im Unterreiter „Vergleich", und sie stellte sich hier
zweimal:

1. **Die Innentemperatur je Gruppe** (`_WERTE_SQL`) mittelte über alle
   Messwerte der Gruppe. Jetzt zuerst je Zimmer, dann über die Zimmer.
2. **Die Faltung** (`_GefalteneWerte.aufnehmen`) wog die Gruppen beim
   Zusammenlegen nach `messwerte`. Jetzt nach `zimmer_mit_daten` —
   eine Himmelsrichtung mit zwei Zimmern und je einer Meldung wiegt
   gegen eine mit einem Zimmer und sechs Meldungen doppelt, nicht ein
   Drittel.

**Belegt:** zwei neue Tests in `backend/tests/test_vergleich.py`. Der
erste setzt einen zweiten Fühler in ein Zimmer und erwartet 21,0 °C statt
des gewogenen Werts; der zweite prüft die Faltung (zwei Zimmer à 24,0 °C
gegen eines mit 18,0 °C und sechs Meldungen → **22,0 °C**, alt 19,5 °C).
Beide gruppieren über einen Raumtyp, dessen Name das Laufzeit-Kürzel
trägt, und sind damit von Nachbarzeilen unabhängig (§5.39).

**Mutationsproben:** 3 für diese Datei (Gruppenmittel über alle
Messwerte / Gewichtung im Zimmer fallen lassen / Faltung wieder nach
`messwerte`) — alle drei rot.

**Handbuch: angepasst** (`seite-analyse.md`, Abschnitt „Unterreiter
Vergleich": der Vergleich wiegt Zimmer, nicht Fühler;
`stand: 2026-12-06`).

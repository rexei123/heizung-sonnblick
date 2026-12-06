# PR-A: Wetter aufzeichnen und Reiter „Analyse" (Haus, Wetter und Energie)

**Datum:** 05.12.2026
**Spezifikation:** `docs/specs/2026-12-05-analyse-tipps.md` (Teil A und
Teil B, Unterreiter 1 und 2)
**Zustand:** gebaut, nicht gemergt. Keine Server-Änderung, kein
Funkbefehl.

---

## Was drin ist

**Wetter (Teil A).** Ein eigener Adapter gegen den GeoSphere Austria Data
Hub (`httpx` + Pydantic, keine Schwergewicht-Bibliothek), zwei
Zeitreihentabellen, zwei Beat-Tasks, Lücken heilen von selbst.

**Reiter „Analyse" (Teil B).** Der Menüpunkt hieß „Temperaturverlauf" und
zeigte eine leere Seite; er heißt jetzt „Analyse" und hat zwei
Unterreiter: **Haus** (Tageswerte mit CSV-Export) und **Wetter und
Energie** (Wetterverlauf, Heizgradtage, Energiesignatur).

| Baustein | Ort |
|---|---|
| Adapter GeoSphere | `backend/src/heizung/services/geosphere.py` |
| Schreiben und Lesen | `backend/src/heizung/services/wetter.py` |
| Tageswerte, HGT, Signatur | `backend/src/heizung/services/hausanalyse.py` |
| Tabellen + Aggregat | `backend/alembic/versions/0045_wetter_und_tageswerte.py` |
| Beat-Tasks | `backend/src/heizung/tasks/wetter_tasks.py` |
| API | `backend/src/heizung/api/v1/analyse.py`, `schemas/analyse.py` |
| Oberfläche | `frontend/src/app/analyse/page.tsx`, `components/patterns/analyse-*.tsx` |
| Zod-Spiegel | `frontend/src/lib/api/analyse.ts` |
| Handbuch | `frontend/content/handbuch/seite-analyse.md` |
| Betrieb | RUNBOOK §10bo |

---

## Die Stationswahl — gemessen, nicht abgeleitet

Am 05.12.2026 gegen die API geprüft:

| Station | Nummer | Entfernung | TL/RF/FF/SO | GLOW |
|---|---|---|---|---|
| ZELL AM SEE | `11144` | ~3 km | ja | **in jedem Zeitfenster `null`** |
| MITTERSILL | `11073` | ~20 km | ja | ja (8 und 31 W/m² gemessen) |

Die nächstgelegene Station ist die Hauptstation; die **Globalstrahlung
kommt von der zweiten**, weil die erste sie nicht misst. Der Kandidat aus
der Spezifikation („Zell am See") ist damit bestätigt — mit einer Lücke,
die niemand erwartet hatte.

Die Stationsnummer steht **im Primärschlüssel** von
`weather_observation`. Zwei Stationen überschreiben sich damit nicht
gegenseitig, und eine dritte kostet keine Migration.

---

## Alle Schwellen und Startwerte

Alle in `backend/src/heizung/config.py`, alle `Decimal` wo sie eine
physikalische Größe sind:

| Einstellung | Startwert | Was sie entscheidet |
|---|---|---|
| `hotel_lat` / `hotel_lon` | `47.2700` / `12.7570` | Prognosepunkt |
| `wetter_station_id` | `"11144"` | Hauptstation |
| `wetter_strahlung_station_id` | `"11073"` | Globalstrahlung |
| `wetter_rueckblick_h` | `6` | wie weit jeder Lauf zurückholt (Lückenheilung) |
| `wetter_min_tage` | `14` | ab wann es eine Signatur gibt / „braucht Wetter" urteilt |
| `komfort_toleranz_k` | `0.5` | wie weit unter Soll noch Komfort ist |
| `heizgrenze_c` | `12.0` | Heiztag ja/nein (HGT 20/12) |
| `raumtemperatur_norm_c` | `20.0` | Bezug der Heizgradtage |
| `index_melde_intervall_min` | `10` | Dauer je Messung im Heizbedarf-Index |
| `signatur_ausreisser_pct` | `20.0` | ab wann ein Tag über der Linie liegt |

**Die Schwellen der zwanzig Auffälligkeiten stehen hier noch nicht** —
sie kommen mit PR-C, in derselben Datei.

---

## Entscheidungen, die Begründung brauchen

**Der Heizbedarf-Index heißt „Ventilstunden-%" und nie kWh.** Die Einheit
steht als `INDEX_EINHEIT` an **einer** Stelle und geht in der Antwort an
die Oberfläche — sie wird dort nicht getippt, weil eine getippte Einheit
„kWh" heißen kann. Ein Test hält es fest.

**Die Dauer je Messung ist der feste Takt, nicht der Abstand zur nächsten
Meldung.** Fällt ein Thermostat zwei Stunden aus, ist nicht bekannt, wie
sein Ventil stand; der Abstand würde den letzten Stand über die Lücke
strecken und eine Messung behaupten. Mit dem festen Takt wird der Index
bei Funkausfall **kleiner** — die ehrliche Richtung —, und die Zahl der
Messwerte steht in jeder Zeile daneben.

**Komfort und Belegung werden je Messwert geprüft, nicht je Tag.** Ein
Zimmer mit Anreise um 14:00 ist am selben Tag erst frei und dann belegt.
Abgefragt wird deshalb die Belegung zum Zeitpunkt der Messung und nicht
`room.status` — das ist der abgeleitete Stand von *jetzt* und für eine
Rückschau falsch.

**Die Tageswerte sind ein continuous aggregate** (`tageswerte_geraet`),
wie die Spezifikation verlangt. Zwei Eigenschaften mussten dafür gemessen
werden: TimescaleDB 2.26 legt Aggregate als `materialized_only = true` an
(dann fehlt genau der laufende Tag — die Migration schaltet es um), und
die Zeitzone muss als Zeichenkette in der Sicht stehen, weil eine Sicht
ihre Gruppierung nicht aus `global_config` lesen kann. Dass diese Zone mit
`rules.constants.DEFAULT_HOTEL_TIMEZONE` übereinstimmt, hält ein Test
fest.

**Die Panel-kWh kommen aus `relais_verlauf`**, nicht aus einer zweiten
Energie-Rechnung. Dort steht seit dem 16.11.2026 die Behandlung von
Zählerrücksprüngen, die Aufteilung an der Stundengrenze und die
Ortszeit-Bündelung. Eine zweite Rechnung wäre eine zweite Wahrheit.

**Kein Alarm bei Ausfall der Wetterquelle.** Die Heizung hängt an keinem
dieser Werte. Überwacht wird die **Wirkung**: wie viele Tage Wetter
vorliegen, steht im Reiter selbst (§5.76).

---

## Abweichungen von der Spezifikation

**1. Absenkstunden messen gegen die Komforttemperatur des Raumtyps, nicht
gegen den Vakanz-Sollwert.** Die Spezifikation sagt „Stunden freier
Zimmer abgesenkt", und das Haus hat eine Untergrenze von 18 °C. Der
Vakanz-Sollwert liegt aber nicht an einer Stelle:
`room_type.default_t_vacant` ist die Vorgabe, `rule_config.t_vacant` kann
sie je Zimmer, Raumtyp oder global überschreiben, und die Rangfolge löst
`rules.engine` in Python auf. Dieselbe Kaskade in SQL nachzubauen wäre
eine zweite Wahrheit (§5.53) — und sie würde dreißig Tage Historie gegen
die Konfiguration von **heute** rechnen.

Gemessen wird deshalb gegen `room_type.default_t_occupied`: „abgesenkt
heißt, das Zimmer stand unter dem, was ein Gast bekommen hätte".
**Die Unschärfe:** ein Zimmer mit zimmereigenem Sollwert knapp unter der
Komforttemperatur zählt als abgesenkt, obwohl es nicht wirklich
abgesenkt ist. Im Bestand ist das kein Fall — aber es ist einer, sobald
jemand einen zimmereigenen Sollwert setzt.

**2. Die Energiesignatur wird in `float` gerechnet, nicht in `Decimal`.**
Eine Regression nach kleinsten Quadraten ist eine Schätzung, kein Betrag;
`Decimal` bringt dort keine Genauigkeit, nur Laufzeit. Gerundet wird
**das Ergebnis**, und ab da ist es `Decimal`.

**3. Der Ausreißer ist nur nach oben einer.** Die Spezifikation nennt in
Regel 20 „Tageswert > Signatur + 20 %". Ein Tag deutlich **unter** der
Linie ist ein Sparerfolg oder ein Funkausfall, und beides ist kein
Hinweis. Das Diagramm markiert deshalb nur nach oben.

**4. Die Prognose wird aufgezeichnet, aber nicht angezeigt.** Die
Spezifikation verlangt die Aufzeichnung (Teil A); eine Anzeige verlangt
sie nicht, und ein Diagramm, das heute niemand für eine Entscheidung
liest, ist Gewicht (§0 S6). Die Daten liegen ab sofort da — das ist der
Zweck.

**5. Das Fenster „Saison" beginnt am 1. September**, als Konstante im
Router und nicht als Einstellung. Eine zweite Saisondefinition hat
niemand verlangt (S6).

---

## Geprüft

| Was | Ergebnis |
|---|---|
| `ruff check` / `ruff format --check` | grün (408 Dateien) |
| `mypy src` | grün (185 Dateien) |
| `pytest` (volle Suite, echtes TimescaleDB) | **2500 bestanden**, 71 übersprungen, 1 xfail |
| `tsc --noEmit` | grün |
| `eslint` | grün |
| `next build` | grün, Route `/analyse` vorhanden |
| Handbuch-Spiegel | grün (7 Zusicherungen) |
| Live gegen die echte API | Messwerte beider Stationen, Prognose 56 Stunden |
| Migration `0045` | hoch und zurück, ein `alembic head` |

**Neue Testdateien:** `test_geosphere.py` (10, mit **gemessenen**
API-Antworten als Fixtures, ohne Netz), `test_wetter.py` (7, gegen echtes
TimescaleDB), `test_hausanalyse.py` (11), `test_api_analyse.py` (8).

### Mutationsproben

Jede Zusicherung ist gegen eine gezielte Verschlechterung geprüft:

| Mutation | Erwartet rot | Ergebnis |
|---|---|---|
| Aggregat auf `materialized_only = true` | der laufende Tag fehlt | rot |
| `COALESCE` aus dem `UPSERT` entfernt | gemessener Wert wird gelöscht | rot |
| `.astimezone(zone)` vor `.date()` entfernt | Tag um eins verschoben | rot |
| Takt aus dem Index entfernt | 150 statt 25,0 | rot |
| Belegungsprüfung entwertet | Komfortquote 50 statt 67 | rot |
| freie Zimmer nicht gefiltert | 0,5 h statt 0,3 h | rot |
| Heizgrenze auf 15 °C (VDI 2067) | 12 °C wäre ein Heiztag | rot |

### Ein roter Lauf, der sich nicht wiederholt hat

Ein Lauf mit `-x` meldete
`test_event_log_verdichten.py::test_der_trockenlauf_aendert_nichts` rot.
Einzeln grün, im vollen Durchlauf danach grün (2500 bestanden), und
gegen meine vier neuen Dateien in **beiden** Reihenfolgen grün. Die
Datei berührt `event_log`; dieser PR schreibt nichts in `event_log`.
Der Befund ist damit **nicht zugeordnet** — er steht hier, weil ein
roter Lauf nicht verschwiegen gehört, und nicht als behoben.

---

## Was damit noch nicht da ist

Aus der Spezifikation offen: **Unterreiter 3 (Vergleich)** und **4
(Ventile)** — PR-B; **die zwanzig Auffälligkeiten mit Regel-Registry,
Unterreiter 5 und die Tipps-Kachel** — PR-C. Die Reiterzeile zeigt
deshalb heute zwei Unterreiter und keine leeren Platzhalter.

**Migration additiv: ja** (zwei neue Tabellen, ein continuous aggregate;
kein `DROP`, kein `RENAME`, kein nachträgliches `NOT NULL`).
**Handbuch: angepasst** (`seite-analyse.md`, aus
`seite-temperaturverlauf.md` fortgeschrieben; Route und Zuordnung
umgestellt).

---

## Nachtrag 06.12.2026 — Punkt 4 der Review: das Hausmittel zählt Zimmer

Die Review verlangt, die **Ø Innentemperatur** nicht nach der Zahl der
Meldungen zu wiegen. Ein Zimmer mit drei Thermostaten wog bisher
dreifach, eines mit einem einfach — das Mittel beschrieb damit die
Geräteverteilung des Hauses und nicht das Haus.

**Geändert, zweistufig** (`backend/src/heizung/services/hausanalyse.py`,
`_INNEN_SQL`): zuerst je Zimmer über seine Thermostate, **dort weiter
nach Messungen gewichtet**, dann **ungewogen** über die Zimmer. Beide
Stufen haben ihren eigenen Grund, und beide bleiben stehen:

* **Im Zimmer** wiegt die Messzahl weiter, weil ein halb ausgefallener
  Fühler sonst so viel zählt wie ein vollständiger. Das war die
  Begründung der ersten Fassung, und sie gilt unverändert — nur eben
  auf der Ebene, auf der sie stimmt.
* **Über die Zimmer** wiegt nichts, weil jedes Zimmer ein Zimmer ist.

**Beabsichtigte Nebenwirkung, benannt:** die Zwischenstufe gruppiert auf
`room_id`, und ein Thermostat ohne Zimmer (Pool, Lager) fällt damit aus
dem Mittel. Das ist richtig — es ist kein Zimmer. Der Heizbedarfs-Index
und die Summe `messwerte` rechnen bewusst **weiter über alle aktiven
Thermostate**, damit die Energiesignatur sich durch eine Korrektur am
Mittelwert nicht verschiebt (§5.1: ein Thema je Änderung).

**Belegt mit echten Daten:** zwei neue Tests in
`backend/tests/test_hausanalyse.py` — ein Zimmer mit zwei Thermostaten
(3× 24,0 °C und 1× 20,0 °C → 23,0 °C) neben einem mit einem (19,0 °C)
ergibt **21,0 °C**. Die alte Rechnung ergab 22,2 °C, eine durchgehend
ungewogene 20,5 °C; beide Zahlen stehen als Kommentar im Test, damit ein
Rückfall in die eine **oder** die andere Richtung auffällt. Der zweite
Test hält fest, dass ein Gerät ohne Zimmer das Mittel nicht bewegt,
`messwerte` aber schon.

**Mutationsproben:** 3 für diese Datei (wieder nach Messungen wiegen /
die Gewichtung im Zimmer fallen lassen / den Zimmer-Filter fallen
lassen) — alle drei rot.

**Handbuch: angepasst** (`seite-analyse.md`, Punkt „Innen": zwei Stufen,
jedes Zimmer zählt einmal, Pool-Thermostate bleiben draußen;
`stand: 2026-12-06`).

# Ungültige Ventilwerte fallen aus der Analyse — 15.12.2026

**Branch:** `feat/analyse-ventilwerte` · **Basis:** `feat/geraete-fehleranzeige` (PR A)
**Migration additiv:** **nein** — `0049_ventil_gueltig` löscht
`tageswerte_geraet` und legt es neu an. Begründung im Docstring der
Migration.
**Handbuch:** angepasst — `seite-analyse.md`, neuer Abschnitt „Wann ein
Ventilwert nicht gilt", `stand: 2026-12-15`.

## Der Befund

Eine Vicki meldet in jeder Messung eine Ventilstellung — auch dann, wenn
der Motor nichts bewegt hat. Bis zum 15.12.2026 sind diese Zahlen in jede
Auswertung eingegangen. Am Hauscheck desselben Tages standen zehn Geräte
mit genau diesen Befunden, sieben davon mit `motor_position = 0`, in der
Rechnung des Codecs „**ganz offen**". Ein Haus, das zu sieben Hundertsteln
aus abgefallenen Thermostaten besteht, sah damit heizbedürftiger aus, als
es war.

## Die Bedingung, an einer Stelle

`backend/src/heizung/services/ventilwerte.py` (neu). Ein Ventilwert gilt
als unbekannt, wenn die Meldung eines davon sagt:

```
attached_backplate IS DISTINCT FROM false
AND motor_range IS DISTINCT FROM 0
AND low_motor_consumption IS NOT TRUE
```

**`IS DISTINCT FROM` und nicht `!=` — das ist die teuerste Zeile des
PRs.** `motor_range` gibt es erst seit Migration `0048` vom selben Tag,
der Backfill reicht sieben Tage zurück; jede ältere Zeile trägt dort
`NULL`. In SQL ist `NULL != 0` nicht wahr, sondern `NULL`, und eine
`WHERE`-Bedingung, die `NULL` ergibt, filtert die Zeile weg. Mit `!=`
wäre der gesamte Bestand vor dem 15.12.2026 als ungültig gezählt worden
— bei 30 Tagen Zeitraum zwei Drittel der Historie, **lautlos**, und es
hätte wie ein Datenausfall ausgesehen und nicht wie ein Denkfehler.
Dasselbe für `attached_backplate`: `NULL` heißt „Feld stand nicht in der
Nutzlast" (S5), nicht „keine Rückplatte".

Nicht gefiltert wird `calibration_failed` — das Bit sagt, dass ein
Einmess-Versuch gescheitert ist, nicht, dass der aktuelle Wert ohne
Gegenstand wäre; ein Gerät kann danach mit dem alten, gültigen Bereich
weiterregeln. `motor_range = 0` trifft den Fall, der gemeint ist.

## Die vier Lesestellen

| Datei | Form | Warum diese Form |
|---|---|---|
| `services/ventile.py` | `AND` in der `WHERE` | Jede Zahl dieser Abfrage ist ventilbedingt; die Zeile fällt zu Recht ganz heraus |
| `services/vergleich.py` | `CASE WHEN … THEN valve_position END` in `zeilen` | **Zwei** Verbraucher darunter (`ventil_je_zimmer` und `sum(ventil_summe)`); so erbt jeder die Entscheidung |
| `auffaelligkeiten/datenlage.py` | `FILTER (WHERE …)` je Spalte, zweimal | Der Ventilwert steht **neben** `ist` und `soll` in derselben Zeile |
| Migration `0049` (`tageswerte_geraet`) | `FILTER` auf die zwei Ventilspalten | Der Heizbedarf liest das Aggregat, nicht `sensor_reading` (Lehre aus #465) |

**Die Temperatur bleibt überall unangetastet.** Ein Thermostat ohne
Rückplatte misst den Raum weiter richtig; nur sein Ventil sagt nichts.
Hätte die Bedingung in `datenlage.py` in der `WHERE`-Klausel gestanden,
wären `ist` und `soll` derselben Stunde mit verschwunden, und jede Regel
**ohne** Ventilbezug hätte plötzlich weniger Daten gesehen. Dasselbe im
Aggregat: `messungen` wiegt dort das Temperaturmittel des Hauses
(`sum(temperatur_mittel * messungen)`) und bleibt deshalb ungefiltert.

## Betroffene Auffälligkeiten-Regeln (sechs)

Über `services/ventile.py`: **„Ventil am Limit"** (14),
**„Zu warm ohne Heizen"** (16).
Über `auffaelligkeiten/datenlage.py`: **„Frei und Ventil offen"** (10),
**„Kühlt schnell aus"**, **„Nach Abreise warm"**,
**„Thermostate gegeneinander"** (17).

`batterien_schwach.py` liest `lage.ventile` ebenfalls — aber nur, um
Zimmernamen zu Geräte-Ids zu finden, nicht für Ventilwerte. Keine
Änderung der Aussage, deshalb hier genannt und nicht in der Liste.

## Warum die Migration vertretbar ist

TimescaleDB kennt kein `ALTER` auf die `SELECT`-Liste eines continuous
aggregate — jede Änderung ist `DROP` + `CREATE`. `WITH NO DATA` wie in
`0045`, aus demselben Grund (ein Deploy, der auf einem Aggregat wartet,
ist einer, bei dem niemand weiß, ob er hängt).

**Die Kachel bleibt trotzdem gefüllt**, und das ist die Eigenschaft, auf
der die Entscheidung ruht: `materialized_only = false`. TimescaleDB
vereinigt die zunächst leere Materialisierung mit der Rohtabelle und
rechnet die fehlenden Tage bei jeder Abfrage selbst. Bis die Policy
nachgezogen hat, ist der Unterreiter also **langsamer**, nicht leer.
Nachgemessen: `materialized_only = f`, Policy wieder da mit denselben
Abständen (`start_offset` 90 Tage, `end_offset` 1 h, stündlich).

Wäre das Aggregat `materialized_only = true`, stünde die Hauptzahl bis
zum ersten Policy-Lauf auf „keine Daten" — mitten in der Heizperiode.
Dann wäre dieser PR nicht so zu bauen.

## Die Bedingung steht zweimal — mit Klammer

In `ventilwerte.py` und ausgeschrieben in der Migration. **Kein Import**,
und das ist Absicht: eine Migration ist ein historischer Stand, und was
sie auf einer frischen Datenbank anlegt, darf sich nicht ändern, weil
jemand später das Dienst-Modul umbaut. Ein Import täte genau das, und
zwar lautlos.

`tests/test_tageswerte_ventil_gueltig.py` hält die beiden zusammen: der
Test liest `GUELTIG` aus der Migrationsdatei und vergleicht es mit
`ventilwert_gueltig()`. Ein Test ist hier die bessere Klammer als ein
Import — er fällt auf, wenn die beiden auseinanderlaufen, ohne dass das
alte Verhalten sich mitbewegt (§5.53).

## Der Hinweis in der Oberfläche

„N Geräte ohne gültige Ventilwerte im Zeitraum", über den Listen im
Unterreiter „Ventile", mit dem ⓘ-Knopf aus PR #468.

**Gezählt werden Geräte, nicht Messwerte.** Die Zahl entspricht einer
Liste von Zimmern, die der Betreiber abgehen kann; ein Anteil verworfener
Messwerte wäre präziser und niemandem nützlich. Gezählt wird „**kein**
gültiger Wert im ganzen Zeitraum": ein Gerät, das gestern abgefallen war
und heute wieder hängt, steht nicht in der Zahl — seine Werte von gestern
bleiben trotzdem draußen.

Bei `0` steht nichts. Das gilt für ein vollständiges Haus wie für einen
leeren Zeitraum: in beiden Fällen fehlt nichts, was jemand suchen müsste.

**Der Hinweis steht an einer Stelle und nicht an vieren.** Was die
anderen Unterreiter brauchen, ist kein zweiter Zähler, sondern dass ihre
Zahlen stimmen — und der ⓘ-Text sagt ausdrücklich, dass die Regel für
Heizbedarf, Vergleich und Auffälligkeiten mitgilt, damit niemand dort
nach einem zweiten Hinweis sucht.

## Prüfungen

| Prüfung | Ergebnis |
|---|---|
| `ruff check` / `ruff format --check` | All checks passed |
| `mypy src` | **Success, 224 source files** |
| `pytest tests/test_analyse_ventilwerte_db.py` (echtes Postgres) | **9 passed** |
| `pytest tests/test_tageswerte_ventil_gueltig.py` | **4 passed** |
| `pytest tests/test_handbuch_spiegel.py` | 7 passed |
| `alembic upgrade head` → `0049_ventil_gueltig` | läuft, Sicht mit neun Spalten, `materialized_only = f`, Policy wieder gesetzt |
| `tsc --noEmit` / `eslint .` / `next build` | je 0 Fehler |
| `playwright test` (eigener Build, Port 3128) | **507 passed** (2,5 min) |

### Mutationsproben

| # | Mutation | Biss |
|---|---|---|
| M1 | `motor_range IS DISTINCT FROM 0` → `!= 0` | **4 rot**, darunter `test_null_ist_kein_befund` und der Drift-Wächter |
| M2 | In `datenlage.py` von `FILTER` auf `WHERE` (Zeile statt Spalte) | **1 rot**: `test_die_temperatur_eines_abgefallenen_geraets_zaehlt_weiter` |
| M3 | Aggregat filtert auch `messungen` mit | **1 rot**: `test_das_tagesaggregat_zaehlt_nur_gueltige_ventilwerte` |
| M4 | Zähler auf „irgendein ungültiger Wert" (`gueltige >= 0`) | **1 rot**: `test_zaehler_nennt_nur_geraete_ganz_ohne_gueltige_werte` |

Nach jedem Rückbau erneut **13 passed**; die Quelldateien wurden danach
auf Mutationsreste durchsucht (`!= 0` steht nur noch in der Begründung,
nicht im Code).

## Abhängigkeit und offene Frage

**Dieser PR braucht PR A.** `motor_range` und `low_motor_consumption`
kommen aus Migration `0048`; auf `develop` gibt es die Spalten nicht. Der
Branch sitzt deshalb auf `feat/geraete-fehleranzeige` auf.

Der Auftrag sagt „je Thema ein eigener PR **gegen develop**". Das geht
hier nicht ohne die Migration zu verdoppeln, und zwei Migrationen mit
derselben Spalte kollidieren beim Merge. Der PR ist deshalb gegen
`develop` gestellt (§3.11) und zeigt bis zum Merge von PR A dessen
Commits mit; danach fällt der Diff auf die Dateien dieses PRs zusammen.
**Reihenfolge: A zuerst, dann B.**

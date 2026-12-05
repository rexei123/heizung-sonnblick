# PR-C: Auffälligkeiten, Unterreiter 5 und Tipps-Kachel

**Datum:** 05.12.2026
**Spezifikation:** `docs/specs/2026-12-05-analyse-tipps.md` (Teil C und D)
**Baut auf:** PR-A (`feat/analyse-wetter`) und PR-B
(`feat/analyse-vergleich-ventile`)
**Zustand:** gebaut, nicht gemergt. Keine Server-Änderung, kein
Funkbefehl.

---

## Was drin ist

Zwanzig Regeln sehen die letzten Tage durch. Jede sagt **einen** Satz:
hier ist etwas, so groß ist es, das wäre zu tun. Der Unterreiter zeigt
die Liste, die Kachel auf dem Dashboard die drei wichtigsten Zeilen.

| Baustein | Ort |
|---|---|
| Bausteine der Registry (`Regel`, `Befund`, `Vorschlag`, `Umfang`) | `backend/src/heizung/auffaelligkeiten/basis.py` |
| Datenlage (**ein** Ladevorgang für alle Regeln) | `backend/src/heizung/auffaelligkeiten/datenlage.py` |
| Gemeinsame Helfer (Median, Tage in Folge, freie Tage, Anteil) | `backend/src/heizung/auffaelligkeiten/helfer.py` |
| Registry (alle zwanzig, nach Nummer) | `backend/src/heizung/auffaelligkeiten/registry.py` |
| Dienst (Schranke, Wetter-Gate, Wegklicken, Tipps) | `backend/src/heizung/auffaelligkeiten/dienst.py` |
| Die Regeln, eine Datei je Regel | `backend/src/heizung/auffaelligkeiten/regeln/` |
| Gast-Drehungen mit Richtung (aus `vergleich` gehoben) | `backend/src/heizung/services/uebersteuerungen.py` |
| Nachtfenster-Rechnung (aus `rules/engine` gehoben) | `backend/src/heizung/uhrzeit.py` |
| Modell der Wegklick-Zeile | `backend/src/heizung/models/auffaelligkeit.py` |
| Migration (neue Tabelle) | `backend/alembic/versions/0046_auffaelligkeit_weggeklickt.py` |
| Schemas | `backend/src/heizung/schemas/analyse.py` |
| Endpunkte | `backend/src/heizung/api/v1/analyse.py` |
| Schwellen | `backend/src/heizung/config.py` |
| Unterreiter | `frontend/src/components/patterns/analyse-auffaelligkeiten.tsx` |
| Tipps-Kachel | `frontend/src/components/patterns/tipps-kachel.tsx` |
| Reiterzeile | `frontend/src/app/analyse/page.tsx` |
| Dashboard | `frontend/src/app/page.tsx` |
| Zod-Spiegel | `frontend/src/lib/api/analyse.ts` |
| Handbuch | `frontend/content/handbuch/seite-analyse.md`, `seite-dashboard.md` |

Vier Endpunkte:

```
GET  /api/v1/analyse/auffaelligkeiten?weggeklickte=false   require_user
POST /api/v1/analyse/auffaelligkeiten/wegklicken           require_user   204
POST /api/v1/analyse/auffaelligkeiten/zurueckholen         require_user   204
GET  /api/v1/analyse/tipps                                 require_admin
```

**Migration additiv: ja.** `0046_auffaelligkeit_weggeklickt` legt **eine
neue Tabelle** an (`auffaelligkeit_weggeklickt`), ändert keine Spalte und
verengt kein Enum. Eine Kette, ein Kopf:
`0045_wetter_tageswerte` → `0046_auffaelligkeit_weggeklickt` (`alembic
heads` nennt genau einen).

**Was ausdrücklich keine Tabelle bekommt: die Auffälligkeiten selbst.**
Sie werden gerechnet und nicht gespeichert. Ein gespeicherter Befund lebt
weiter, wenn seine Ursache verschwunden ist, und niemand kann dann
unterscheiden, welche der beiden Wahrheiten gilt (§5.53). Gespeichert
wird nur die **Entscheidung eines Menschen** — das Wegklicken.

---

## Die wichtigste Entscheidung: Regeln sind reine Funktionen

Jede Regel ist `Callable[[Datenlage], list[Befund]]` — keine Abfrage,
keine Uhr, kein Zufall. Das hat drei Folgen, und alle drei waren der
Grund:

- **Eine Abfragelast.** `lade_datenlage` liest das Fenster **einmal**;
  zwanzig Regeln mit eigenen Abfragen wären zwanzig Durchläufe durch
  `sensor_reading`.
- **Prüfbar ohne Datenbank.** 79 Prüfungen auf gebauten Datenlagen, dazu
  **zwei**, die das Laden und den ganzen Durchgang gegen das echte
  TimescaleDB stellen. Zwanzig Regeln mit je einer DB-Vorbereitung wären
  zwanzig langsame Tests, die alle dasselbe Laden prüfen.
- **Eine Wetter-Regel ist eine Datei.** Die Spezifikation verlangt das
  ausdrücklich („später Wetter-Regeln leicht ergänzbar").

**Was eine Regel nicht entscheidet**, steht in `dienst.py`, und zwar vier
Dinge:

1. **Die Schranke.** Ein Gruppen-Befund zählt erst ab
   `auffaellig_min_zimmer` Zimmern **oder** `auffaellig_min_anteil_pct`
   der Gruppe. Für `ZIMMER`, `GERAET` und `HAUS` gilt sie nicht.
2. **Das Wetter-Gate.** Regeln mit `braucht_wetter` urteilen erst ab
   `wetter_min_tage`; bis dahin stehen sie **mit Namen** in der Liste
   `wartend` und sagen „sammelt Daten" — nicht „in Ordnung" (§5.79).
3. **Wegklicken und Wiederkommen.** Ein weggeklickter Fall kommt zurück,
   wenn er um `wieder_zimmer_plus_pct` wächst oder der Anteil um
   `wieder_anteil_plus_punkte` **Prozentpunkte** steigt. Endet der Fall,
   verliert er seine Zeile — ein spätes Wiederauftreten ist ein neuer
   Fall und keine alte Entscheidung.
4. **Die Tipps.** Höchstens `tipps_max`, nur aus `TIPP_NUMMERN`, nur ab
   `tipps_min_tage_folge` Tagen in Folge, nie ein weggeklickter.

`TIPP_NUMMERN` steht als Nummernmenge (1, 3, 4, 5, 7, 8, 16) und nicht
als Kategorie-Filter: die Spezifikation nennt diese Regeln einzeln, und
„alle mit Kategorie KOMFORT oder SPAREN" wäre etwas anderes — Regel 2
spart auch, aber wenig, und Regel 10 ist ein Einzelfall und keine
Hausentscheidung.

---

## Zwei Extraktionen, beide verhaltensneutral

PR-C fasst zwei Rechnungen an, die PR-B und die Engine schon hatten —
weil die Regeln dieselbe Frage stellen und zwei Antworten darauf zwei
Wahrheiten wären (§5.53).

**`services/uebersteuerungen.py`** (neu): die Zuordnung „Drehung gegen
den damaligen Sollwert" samt `LATERAL`-Abfrage auf die jüngste
`HARD_CLAMP`-Zeile davor. `services/vergleich.py` hatte sie; die Regeln 1
bis 6 brauchen dieselben Zeilen, nur anders gruppiert (je Gruppe, je
Zimmer, je Tageszeit, gegen das Wetter). Der Dienst liefert die Drehungen
**mit** Richtung, gruppiert wird in Python — bei Dutzenden Drehungen je
Fenster kostet das nichts und erlaubt vier Fragen auf eine Abfrage.
`vergleich.GAST_QUELLEN` zeigt jetzt auf `uebersteuerungen.GAST_QUELLEN`,
damit es **eine** Liste bleibt.

**`uhrzeit.ist_in_nachtfenster`**: die Rechnung „liegt die Uhrzeit im
Nachtfenster, auch über Mitternacht" stand in `rules/engine.py`. Die
Regeln 1 bis 3 brauchen sie für „tagsüber" gegen „nachts".
`engine._is_in_night_window` bleibt als Hülle stehen und ruft sie —
Aufrufer und ihre Tests lesen unverändert (§5.47). Beide Extraktionen
sind daran geprüft, dass die **bestehenden** Tests ohne Anpassung grün
blieben; `test_vergleich.py` ist nur **gewachsen** (von 8 auf 9), nicht
umgeschrieben.

---

## Die zwanzig Regeln und ihre Schwellen

Alle Startwerte stehen in `backend/src/heizung/config.py`; die Zeile ist
die Fundstelle. Die Regeln lesen sie über `get_settings()`, nie als
Literal.

| Nr | Regel / Datei in `regeln/` | Schwelle (Startwert) | `config.py` |
|---|---|---|---|
| 1 | `tags_hoch.py` | `drehung_zimmer_anteil_pct` 30 %, `auffaellig_richtung_dominanz_pct` 70 %, `soll_schritt_k` 0,5 K | 940, 930, 936 |
| 2 | `tags_runter.py` | dieselben drei | 940, 930, 936 |
| 3 | `nachts_runter.py` | dieselben drei | 940, 930, 936 |
| 4 | `zimmer_immer_hoch.py` | `zimmer_gaeste_in_folge` 3 | 948 |
| 5 | `richtung_friert.py` | `richtung_faktor` 2,0 | 953 |
| 6 | `kaelte_hoch.py` ⛅ | `frost_grenze_c` −5,0 °C, `mild_grenze_c` 0,0 °C, `kaelte_faktor` 2,0 | 957, 964, 968 |
| 7 | `zu_frueh_vorgeheizt.py` | `vorheiz_vorlauf_h` 2,0 h | 973 |
| 8 | `anreise_kalt.py` | `anreise_kalt_anteil_pct` 30 % | 977 |
| 9 | `nach_abreise_warm.py` | `nach_abreise_ventil_pct` 20 %, `nach_abreise_stunden` 2,0 h | 981, 985 |
| 10 | `frei_zu_warm.py` | `frei_tage` 2, `frei_zu_warm_delta_k` 1,0 K | 989, 999 |
| 11 | `frei_ventil_offen.py` | `frei_ventil_pct` 30 %, `frei_ventil_stunden` 4,0 h | 1003, 1006 |
| 12 | `lueften_reinigung.py` | `lueften_sturz_k` 1,5 K, `lueften_von_uhr` 10, `lueften_bis_uhr` 13, `lueften_min_tage` 4 | 1010, 1014, 1015, 1018 |
| 13 | `kuehlt_schnell_aus.py` | `auskuehl_faktor` 2,0, `ventil_zu_pct` 5 % (PR-B) | 1022, 857 |
| 14 | `ventil_am_limit.py` | `ventil_limit_pct` 90 %, `ventil_anteil_pct` 50 % (beide PR-B) | 851, 871 |
| 15 | `etage_morgens_kalt.py` | `etage_morgens_anteil_pct` 50 %, `etage_morgens_bis_uhr` 8 | 1026, 1029 |
| 16 | `ventile_zu_warm.py` | `ventile_zu_zimmer_anteil_pct` 40 %, dazu `ventil_anteil_pct` 50 % und `ventil_zu_pct` 5 % | 1037, 871, 857 |
| 17 | `thermostate_gegeneinander.py` | `gegenlauf_offen_pct` 80 %, `gegenlauf_zu_pct` 10 %, `gegenlauf_anteil_pct` 50 % | 1041, 1045, 1048 |
| 18 | `batterien_schwach.py` | `batterie_sammeltausch_min` 5, dazu `battery_ok_min_v` 2,9 V (AE-73, Bestand) | 1054, 219 |
| 19 | `panel_dauernd_ein.py` | `relais_dauer_anteil_pct` 90 % | 1058 |
| 20 | `heizbedarf_hoch.py` ⛅ | `signatur_ausreisser_pct` 20,0 % (PR-A), `signatur_ausreisser_tage` 3, `signatur_fenster_tage` 90 | 842, 1063, 1075 |

⛅ = `braucht_wetter`.

**Dienst und Kachel:**

| Schwelle | Startwert | `config.py` |
|---|---|---|
| `auffaellig_fenster_tage` | 7 | 906 |
| `auffaellig_min_zimmer` | 5 | 917 |
| `auffaellig_min_anteil_pct` | 20 | 920 |
| `wieder_zimmer_plus_pct` | 50 | 1080 |
| `wieder_anteil_plus_punkte` | 20 | 1086 |
| `tipps_max` | 3 | 1091 |
| `tipps_min_tage_folge` | 3 | 1096 |
| `wetter_min_tage` (PR-A, Gate) | 14 | 803 |

**Keine dieser Zahlen steht in einem Text.** Oberfläche und Handbuch
lesen sie aus der Antwort; die Tests lesen sie aus `get_settings()`. Eine
getippte Zahl wäre nach dem ersten Nachjustieren genau dort falsch, wo
sie erklären soll (§5.77) — und zwanzig grüne Tests mit festen Zahlen
hätten nach einer geänderten Schwelle nichts mehr geprüft (§5.59).

---

## Unterreiter „Auffälligkeiten"

**Kein Bereichs-Umschalter**, anders als bei den vier Unterreitern davor.
Das Fenster steht in `auffaellig_fenster_tage` und ist **Teil der
Aussage**: „an mindestens vier von sieben Tagen" heißt nichts mehr, wenn
der Betrachter auf dreißig Tage zieht. Die Knöpfe oben bleiben sichtbar
und wirken hier nicht — ein Knopf, der je Reiter erscheint und
verschwindet, ist schlechter zu bedienen als einer, der einmal nichts
tut. Die Seite nennt ihr Fenster deshalb selbst.

Je Zeile: Titel, Kategorie, „seit N Tagen", der Befundsatz, der Vorschlag
mit Ziel und — wo die Regel einen Wert nennen kann — das Paar „alt →
neu", die betroffenen Zimmer und die Zahlen des Befunds.

**Kein Wertepaar, wo es keines gibt.** `Vorschlag.alt`/`neu` sind `None`,
wenn keine Richtung deutlich überwiegt oder die Regel nur „prüfen" sagt.
Die Zeile zeigt dann nur den Satz; eine Zahl wäre erfunden.

**Keine Links in die Zimmer.** `betroffene` trägt Zimmer**nummern**
(„12a"), nicht `room_id` — ein Link daraus wäre geraten. Bei Regel 20
stehen dort **Tage**, nämlich die im Streubild des Unterreiters „Wetter
und Energie" abgesetzten.

**Wegklicken und Zurückholen** sind `require_user`, nicht
`require_admin`: wer das Haus betreut, darf eine Zeile als gesehen
markieren. Die **Einstellung** ändert das nicht — die Seite verstellt
keinen Sollwert. Mitgeschickt wird der Zahlenstand **aus der Anzeige**,
nicht aus einem neuen Durchgang: zwischen Anzeige und Klick könnte eine
andere Zahl entstehen, und der Mensch hätte etwas anderes weggeklickt als
das, was er gesehen hat. Jedes Wegklicken steht mit diesen Zahlen in
`business_audit`.

---

## Tipps-Kachel

Auf dem Dashboard, **unter** dem Kachel-Raster und nicht darin: eine
Kachel, die je nach Rolle und Datenlage fehlt, würde im Raster eine Lücke
hinterlassen und die Reihenfolge der übrigen verschieben.

**Admin-only**, und das ist Zuständigkeit und nicht Vorsicht: ein Tipp
schlägt vor, eine Einstellung des **Hauses** zu ändern. Ein Mitarbeiter
würde dort einen Auftrag lesen, den er nicht geben kann; die Liste im
Reiter Analyse sieht er weiterhin. Das Gate steht an **zwei** Stellen —
`enabled` an der Abfrage (die 403 wird nicht einmal geholt) und die
Bedingung vor dem Rendern.

**Nichts Rotes, kein Schalter, kein Ladeskelett.** Die Kachel ist keine
Warnung; sie verschwindet ganz, wenn es nichts zu sagen gibt, und ebenso,
wenn der Abruf scheitert — eine Fehlermeldung an dieser Stelle wäre ein
Alarm über eine Empfehlung, und das Dashboard hat Kacheln, bei denen Rot
etwas bedeutet. Der einzige Weg aus der Kachel führt in den Reiter
Analyse.

---

## Abweichungen von der Spezifikation

**1. Ein vierter `Umfang`: `HAUS`.** Die Spezifikation kennt
`GRUPPE`, `ZIMMER` und `GERAET` und nimmt die beiden letzten von der
Schranke aus. Regel 20 (Heizbedarf ungewöhnlich hoch) ist keines von
dreien: ihr Gegenstand sind **Tage**, ihr `zimmer` ist 0 und ihr
`anteil_pct` ist `None`. Mit `GRUPPE` wäre sie durch **beide** Zweige der
Schranke gefallen und hätte **nie** gemeldet — ein Melder, der nie
meldet, ist schlimmer als keiner (§5.79). `HAUS` steht deshalb in
`basis.Umfang` und in `dienst.OHNE_SCHRANKE`, und die Begründung steht an
allen drei Stellen im Code. Die Oberfläche nennt die drei
schrankenfreien Umfänge ausdrücklich, damit eine Einzelzimmer-Regel nicht
wie ein Verstoß gegen die Schranke aussieht.

**2. `POST .../zurueckholen` ist nicht in der Spezifikation.** Sie
verlangt einen Filter, der weggeklickte Fälle zeigt. Ohne Rückweg wäre
das eine Sackgasse: wer versehentlich klickt, müsste warten, bis sich die
Zahl um die Hälfte ändert. Der Endpunkt antwortet **204 auch dann, wenn
es kein Wegklicken gab** — das Ziel ist erreicht, der Fall ist sichtbar;
ein 404 wäre hier nur lästig.

---

## Ein Befund im Bestand, nicht in diesem PR

`backend/src/heizung/api/v1/rooms.py:950` ruft den Audit-Dienst beim
Löschen eines Zimmers mit `new_value=None` auf. `business_audit.new_value`
ist seit Migration 0014 **`NOT NULL`** — der Aufruf fällt beim Commit,
also im Endpunkt, und das Löschen eines Zimmers würde mit 500 enden.
Gefunden beim Schreiben von `dienst.zuruecknehmen`, das denselben Fehler
hatte und ihn hier nicht mehr hat.

**Nicht in diesem PR behoben**: es ist eine andere Datei, ein anderer
Pfad und ein eigener Test (ein Zimmer löschen gegen das echte Schema).
Ein Zimmer wird im Betrieb kaum gelöscht — der Befund ist dadurch nicht
kleiner, aber er ist nicht scharf, und §5.1 sagt: ein Thema, ein PR.
Gehört in einen eigenen `fix/`-Branch, vor dem nächsten Umbau der
Zimmerverwaltung.

---

## Geprüft

| Was | Ergebnis |
|---|---|
| `ruff check` / `ruff format --check` | grün (446 Dateien) |
| `mypy src` (strict) | grün (216 Dateien) |
| `pytest` (volle Suite, echtes TimescaleDB) | **2661 bestanden**, 71 übersprungen, 1 xfail (5:49) |
| `tsc --noEmit` | grün |
| `eslint` (neue und geänderte Dateien) | grün |
| `next build` | grün, `/analyse` und `/` vorhanden |
| Playwright (neue Datei) | 7 bestanden |
| Handbuch-Spiegel | grün (7 Zusicherungen) |
| Migration | `0046`, additiv, ein Kopf |

**Neue Testdateien:**

- `backend/tests/bausteine_auffaelligkeiten.py` — kein Test, sondern der
  Baukasten: er baut genau die Datenstrukturen, die `lade_datenlage`
  füllt. `lage()` liefert eine Datenlage, in der **ohne Zutun keine
  Regel etwas findet** — jeder Test legt nur das dazu, was seine Aussage
  braucht.
- `backend/tests/test_auffaelligkeiten_regeln.py` (79): die Registry
  (Nummern 1–20 ohne Lücke und ohne Doppel, `TIPP_NUMMERN` zeigt auf
  vorhandene Regeln, genau zwei Regeln brauchen Wetter), jede Regel
  gegen eine leere Datenlage, und je Regel der Positiv- **und** der
  Grenzfall.
- `backend/tests/test_auffaelligkeiten_dienst.py` (27): die vier
  Entscheidungen. Die Tipps-Auswahl rein, alles übrige gegen das echte
  TimescaleDB — darunter `test_das_laden_laeuft_gegen_echte_tabellen`
  und `test_der_ganze_durchgang_laeuft_gegen_echte_tabellen`.
- `backend/tests/test_uebersteuerungen.py` (11, gegen echtes
  TimescaleDB): die jüngste Spur **vor** der Drehung, der Schicht-Filter,
  eine Drehung ohne Spur behält „Richtung unbekannt", das Fensterende
  gehört nicht zum Fenster, nur Gast-Quellen zählen, Zeitfolge.
- `frontend/tests/e2e/analyse-auffaelligkeiten.spec.ts` (7): Fenster und
  Schranke aus der Antwort, wartende Regel mit Namen, kein Wertepaar wo
  keines ist, Wegklicken mit dem gezeigten Zahlenstand, Filter und
  Rückweg, Kachel für Admin und das Fehlen beim Mitarbeiter.

`backend/tests/test_api_analyse.py` ist von 18 auf 31 Prüfungen gewachsen (401
ohne Anmeldung für beide neuen Lesepfade, Mitarbeiter darf lesen und
wegklicken, Tipps sind admin-only, Schranke in der Antwort, jede Zeile
trägt Regel, Fall und Zahlen, wartende Regeln mit Namen, der Dreiklang
wegklicken/zurückholen/noch einmal zurückholen, und vier unmögliche
Zahlenstände → 422).

**Die Mocks der Oberfläche tragen Decimal-Felder als Strings**, weil
Pydantic sie so schickt (der Vorfall vom 07.10.2026) — und ihre Schwellen
stehen bewusst auf **Nicht-Vorgabewerten** (9 Tage statt 7, 6 Zimmer
statt 5, 25 statt 20 Prozent, 4 statt 3 Tipps, 5 statt 3 Tage). Mit den
Vorgaben wäre eine getippte Zahl in der Oberfläche nicht von einer
gelesenen zu unterscheiden.

### Mutationsproben

Jede Zusicherung ist gegen eine gezielte Verschlechterung geprüft — **48
im Backend, 7 in der Oberfläche, alle wie erwartet rot.** Je Regel
mindestens eine, dazu zehn auf den Dienst.

Vier Befunde dabei, und keiner im Code — alle vier waren Lücken in der
Prüfung selbst:

- **Regel 4** („ein Gast ohne Drehung bricht die Kette"): der Test hatte
  drei Aufenthalte, und damit blieb auch die Zählung **ohne**
  Ketten-Bruch unter der Schwelle — der Befund entfiel aus dem falschen
  Grund. Neuer Test mit **vier** Gästen, von denen drei drehen (die
  Summe erreicht die Schwelle, die längste Folge nicht).
- **Regel 16** („ein leeres Zimmer gehört nicht in die Rechnung"): die
  Datenlage hatte **gar keine** Messwerte, also war `belegte_zimmer()`
  auch ohne den `belegt`-Filter leer. Der Test trägt jetzt Stunden, die
  da sind und unbelegt — allein die Belegung macht den Unterschied.

**Dritter Befund, und der hing nicht am Code, sondern an der Zeit.** Die
Probe „Rollen-Gate der Kachel entfernt" blieb **grün**: der
Mitarbeiter-Test prüfte die Abwesenheit der Kachel, **bevor** die Antwort
eintraf. Mit entferntem Gate war die Kachel also nur noch nicht da —
geprüft hat der Test nichts (§5.55-Familie). Er wartet jetzt erst auf
eine stille Seite (`networkidle`) und zählt zusätzlich die Abrufe von
`/analyse/tipps`: beim Mitarbeiter **null**, beim Betreiber mehr als
null. Damit prüft er das Gate und nicht die Ladereihenfolge. Danach: rot.

**Vierter Befund, in eigener Sache.** Das Probenskript der Oberfläche hat
bei zwei Änderungen in **derselben** Datei die erste Mutation als
„Original" gesichert und sie beim Zurücksetzen stehen gelassen —
`enabled: darf` war aus der Kachel verschwunden, und gefunden hat es ein
`grep`, nicht der Lauf. Eine Probe, die den Baum verändert zurückgibt,
ist schlimmer als keine; das Skript sichert jetzt je **Datei** einmal.

---

## Was damit fertig ist

Die Spezifikation vom 05.12.2026 ist mit PR-A, PR-B und PR-C
vollständig umgesetzt: fünf Unterreiter, zwanzig Regeln, die Kachel.
Offen bleibt aus der Spezifikation nur, was sie selbst offen lässt — die
**Wetterprognose** wird aufgezeichnet und noch nicht angezeigt; sie ist
die Grundlage für die wettergeführte Steuerung, und die kommt erst, wenn
genug Daten vorliegen. Die Heizung läuft heute unabhängig von diesen
Daten.

**Migration additiv: ja** (`0046_auffaelligkeit_weggeklickt`, neue
Tabelle).
**Handbuch: angepasst** (`seite-analyse.md`: Unterreiter und Kachel, der
Abschnitt „Was noch nicht da ist" nennt die Auffälligkeiten nicht mehr;
`seite-dashboard.md`: Abschnitt „Tipps", `stand` nachgezogen).

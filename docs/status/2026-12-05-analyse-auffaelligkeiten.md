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

## Ein Befund, der keiner war — zurueckgenommen am 06.12.2026

Hier stand: `backend/src/heizung/api/v1/rooms.py:950` rufe den
Audit-Dienst beim Loeschen eines Zimmers mit `new_value=None` auf,
`business_audit.new_value` sei seit Migration 0014 `NOT NULL`, und das
Loeschen eines Zimmers ende deshalb mit 500. Ein eigener `fix/`-PR war
dafuer vorgesehen (Punkt 6 der Review vom 06.12.2026).

**Der Befund ist falsch, und zwar in seinem Mechanismus.** Die Spalte ist
`JSONB`. SQLAlchemy schreibt Python-`None` dort als **JSON-null**, nicht
als SQL-NULL — `JSON.none_as_null` ist standardmaessig `False`. Die
`NOT NULL`-Bedingung ist damit erfuellt.

Gemessen statt behauptet (Paragraph 5.68), gegen die Testdatenbank am
06.12.2026:

```
INSERT ueber record_business_action(..., new_value=None)
-> new_value IS NULL = false,  jsonb_typeof(new_value) = 'null'
```

Und der Endpunkt selbst: `backend/tests/test_room_loeschen_audit.py` ist
mit **8 von 8** gruen, darunter
`test_die_audit_zeile_nennt_die_zahlen_und_ueberlebt` — es loescht ein
Zimmer ueber `DELETE /api/v1/rooms/{id}`, erwartet **204** und liest die
`ROOM_DELETED`-Zeile danach aus. Haette der Commit eine
Integritaetsverletzung ausgeloest, waere dieser Test nie gruen gewesen.
Er lief die ganze Zeit mit.

**Was der Fehler war.** Beim Schreiben von `dienst.zuruecknehmen` habe
ich die Spalte als `NOT NULL` gelesen, daraus auf das Verhalten
geschlossen und den Schluss als Befund notiert — in diese Datei, in
einen Code-Kommentar und in die Gesamtmeldung. Die Stelle in
`dienst.py` ist im selben Zug korrigiert; der dort gewaehlte Wert
(`{"regel": ..., "weggeklickt": false}`) bleibt, aber mit der
fachlichen Begruendung statt der technischen.

**Was wirklich dort steht**, und es ist klein: die Modell-Annotation
`BusinessAudit.new_value` (`backend/src/heizung/models/business_audit.py:56`)
schliesst `None` aus, obwohl JSON-null speicherbar ist und ein Aufrufer
genau das schreibt. `record_business_action` nimmt `Any`, deshalb faellt
es mypy nicht auf. Wer einen Konsumenten schreibt, der
`zeile.new_value["x"]` liest, darf sich auf die Annotation nicht
verlassen. Das ist eine Typ-Drift, kein Laufzeitfehler — und sie wird
hier **gemeldet, nicht geaendert**: der richtige Wert (`| None` an der
Annotation, oder `{"deleted": True}` am Aufrufer, wie `users.py:249` es
macht) ist eine Entscheidung und kein Versehen.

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

---

## Nachtrag 06.12.2026 — Punkt 1 und 2 der Review: die drei Wege

Die Review verlangt je Tipp in der Kachel drei Wege („Wegklicken",
„Einstellung öffnen", „Details") und in den Karten des Unterreiters
denselben Deep-Link plus Links auf die betroffenen Zimmer.

### Die Entscheidung: eine Marke in der Antwort, kein Textzerlegen

`Vorschlag.ziel` ist ein Satzteil für Menschen („Komfort-Sollwert
(Doppelzimmer)"). Daraus einen Pfad zu raten hieße, diesen Text zu
zergliedern — und beim ersten Umformulieren führt der Knopf ins Leere,
ohne dass ein Test es merkt. Stattdessen:

| Stelle | Was dort steht |
| --- | --- |
| `auffaelligkeiten/basis.py` | `ZielArt` (StrEnum) + `Vorschlag.ziel_id` |
| je Regel | welche Marke, und wo nötig welche Kennung |
| `schemas/analyse.py` | `ziel_art: str \| None`, `ziel_id: int \| None` |
| `frontend/src/lib/analyse/ziel.ts` | **die einzige** Marke→Pfad-Zuordnung |

Das Backend kennt **keine Pfade** — ein Pfad ist eine Eigenschaft der
Oberfläche, und zwei Wahrheiten darüber wären §5.53. Dass die Marke als
**Zeichenkette** herausgeht und im Frontend nicht als Zod-Enum geprüft
wird, ist Absicht: ein neuer Wert aus dem Backend darf `parse` nicht
werfen. Eine unbekannte Marke ergibt **keinen Knopf**, keinen geratenen
Pfad (§5.79).

`Vorschlag.__post_init__` hält die Zusicherung: `ZIMMER` und `GERAET`
brauchen eine `ziel_id`, alle anderen Marken dürfen keine haben. Ohne
sie entstünde in der Oberfläche `/zimmer/undefined` — eine Kennung zu
vergessen sieht harmlos aus.

### Zimmer-Links: die Regel sagt, was in der Liste steht

`Regel.betroffene_sind_zimmer` entscheidet, ob `Befund.betroffene`
Zimmernummern enthält; der Dienst löst sie gegen die Datenlage auf
`room_id` auf (`Betroffen(text, room_id)`). **Die Anzeige bleibt die
Nummer** — „12a" ist keine Kennung. Geraten wird nichts: Regel 20
(Heizbedarf) meldet dort **Tage** („05.12."), und ein Zimmer mit einer
Nummer, die wie ein Datum aussieht, bekäme bei Textabgleich
stillschweigend einen falschen Link. Ein Test mit einem Zimmer, das
buchstäblich „05.12." heißt, hält das fest.

### Die Kachel klickt denselben Zahlenstand weg wie der Reiter

Das Wiederkommen hängt am gespeicherten Zahlenstand („+50 Prozent Zimmer
oder +20 Punkte Anteil"). Kachel und Karte schicken deshalb **einen**
Nutzlast-Typ (`Wegklickbar = Pick<Auffaelligkeit, …>`), und der e2e-Test
prüft den **Rumpf** der Anfrage, nicht dass geklickt wurde. Sonst käme
derselbe Fall je nach Klickort verschieden wieder.

**Kein „Zurückholen" in der Kachel**, bewusst: eine Kachel mit höchstens
einer Handvoll Zeilen ist nicht der Ort für eine Liste des
Ausgeblendeten. Zurückgeholt wird im Reiter, und das Handbuch sagt es.

### Geprüft

| Was | Ergebnis |
| --- | --- |
| `tests/test_auffaelligkeiten_regeln.py` | 142, grün (inkl. Marke je Regel und „kein Knopf" bei 5/15/16/20) |
| `tests/test_auffaelligkeiten_dienst.py` | 32, grün (inkl. „05.12." als Zimmernummer) |
| `tests/test_api_analyse.py` | grün (Marke geht als Zeichenkette hinaus) |
| `tests/e2e/analyse-auffaelligkeiten.spec.ts` | **11 von 11**, grün |
| Mutationsproben Oberfläche | **8 neue, alle rot** |

Die acht Proben: unbekannte Marke ergibt doch einen Pfad · Kennung fällt
aus dem Gerätepfad · Raumtypen zeigen auf die Geräteliste · Zimmer ohne
Kennung bekommt doch einen Link · kein Zimmer wird verlinkt · Knopf
fehlt in der Kachel · „Details" verliert den Unterreiter · Kachel
schickt einen eigenen Zahlenstand. Dazu die sieben Proben vom 05.12.,
unverändert rot.

**Suspense-Grenzen:** `/analyse` und
`/einstellungen/temperaturen-zeiten` lesen jetzt `useSearchParams`
(`?unterreiter=`, `?reiter=`) und brauchen deshalb eine
`Suspense`-Grenze — dasselbe Muster wie `app/devices/page.tsx`.

**Handbuch: angepasst** (`seite-analyse.md` und `seite-dashboard.md`,
beide `stand: 2026-12-06`). Der Satz „Betroffene Zimmer stehen als
Nummern, **nicht als Link**" stand dort seit dem 05.12. und ist mit
diesem PR falsch geworden — genau die Klasse §5.77, und deshalb im
selben PR ersetzt und nicht ergänzt.

---

## Nachtrag 06.12.2026 — Punkt 5 der Review: die Migrationskette, gemessen

Die Review verlangt den Nachweis statt des Satzes „eine Kette, ein
Kopf". Gegen eine **leere** Datenbank (die flüchtige Test-DB nach
Neustart, 0 Tabellen) gefahren, `alembic upgrade head`:

```
0042_tagesplan_fenster -> 0043_event_log_policy
0043_event_log_policy  -> 0044_datenrate
0044_datenrate         -> 0045_wetter_tageswerte      (PR A, #455)
0045_wetter_tageswerte -> 0046_auffaelligkeit_weggeklickt  (dieser PR)
```

Und die Frage, die der Satz eigentlich beantworten soll:

```
$ alembic heads
0046_auffaelligkeit_weggeklickt (head)
```

**Ein** Kopf, kein zweiter Strang. Die beiden Migrationen des Stapels
hängen hintereinander und nicht nebeneinander — zwei Köpfe wären erst
beim Zusammenführen auf `develop` aufgefallen, und dann an einer Stelle,
an der niemand mehr hinsieht.

Beide Schritte sind **additiv**: 0045 legt zwei Tabellen an, 0046 eine;
kein `DROP`, kein `RENAME`, kein nachträgliches `NOT NULL` auf einer
gefüllten Spalte.

---

## Nachtrag 06.12.2026 — die Tipps-Kachel hat 51 e2e-Tests umgelegt

**Gefunden in CI, nicht hier** (Frontend CI `47516174124` auf `bf0354e`,
05.12.2026): `51 failed, 403 passed`. Der lokale Lauf vom 05.12. war
grün, weil er die Dateien dieses PRs gefahren hat und nicht die Suite.

Die Meldung nennt in allen 51 Fällen genau **eine** Route:

```
Error: Ungemockte API-Anfragen — … Jede dieser Routen braucht ein
page.route() im Test.
  + "GET /api/v1/analyse/tipps"
```

Betroffen: `kacheln-gleiche-hoehe` (9), `ok-kacheln-gruen` (23),
`sprint-14c-dashboard` (14), `sprint-15f-occupancy-import` (5). Keiner
dieser Tests prüft Tipps — sie prüfen Kachelhöhen, Icon-Farben und die
Belegungsliste. Die Kachel fragt auf dem Dashboard für **jeden
Administrator**, und Administrator ist durch die Fixture `angemeldet`
der Standard der Hülle.

**Derselbe Fall wie am 02.11.2026** (Paketverlust-Kachel, 23 Fehlschläge
in vier Dateien) und deshalb dieselbe Antwort: eine **Standard-Antwort
in `tests/e2e/fixtures.ts`** (`tippsStandard`, `auto: true`) mit einer
**leeren** Liste. Ohne Tipps gibt die Kachel `null` zurück und steht
nicht im Raster — die Höhen- und Farbtests messen damit dasselbe wie vor
der Kachel. Vier Mocks in vier Dateien wären eine Liste, die jede
künftige Spec-Datei mitpflegen muss, und das läuft lautlos auseinander.

Die Grenze des Musters gilt wie beim Paketverlust: nur **lesend**, auf
**jeder** Seite einer Art, **ohne Zustand**, den ein Test prüfen könnte.
`analyse-auffaelligkeiten.spec.ts` registriert seine eigene Route samt
Abruf-Zähler und gewinnt gegen den Standard (Playwright nimmt die
zuletzt registrierte Route zuerst).

**Gemessen nach der Korrektur:** die vier Dateien 58 von 58 grün, die
ganze Suite **458 von 458** (`npx playwright test`, 2,5 min). Die 454
aus CI plus die vier Prüfungen, die dieser Nachtrag an
`analyse-auffaelligkeiten.spec.ts` mitbringt.

**Die Lehre, und sie ist nicht neu:** ein Lauf über die Dateien des
eigenen PRs beweist nichts über die Suite. Eine Kachel, die auf einer
vielbesuchten Seite eine Anfrage mehr stellt, trifft jeden Test, der
diese Seite öffnet — und der Rückhalt aus `fixtures.ts` meldet das
absichtlich laut (§5.55-Familie: ein grüner Lauf, der nichts geprüft
hat).

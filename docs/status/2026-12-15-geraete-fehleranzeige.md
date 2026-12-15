# Fehleranzeige Thermostate — 15.12.2026

**Branch:** `feat/geraete-fehleranzeige` · **Basis:** `develop` (`48f9025`)
**Migration additiv: ja** (`0048_motorwerte`, drei nullable Spalten)
**Handbuch:** angepasst (`seite-thermostate.md`, Stand 15.12.2026)

## Anlass

Hauscheck vom 15.12.2026, 06:54, nur lesend. Seit PR #469 regeln die
Motoren wieder; dabei lösen sich Vickis von der Rückplatte. Zehn
Problemgeräte, die Geräte-Ansicht zeigte **eines** (065, „Ventil schließt
nicht"). Die anderen neun standen als grünes „Montiert" mit dem Zusatz
„Taster meldet aktuell nicht" — also als Funkproblem statt als Schaden.

- Ohne Rückplatte (36 Meldungen in 6 h, `motor_range` 0): 201/038,
  210 Bad/057, 210 Schlafzimmer/104, 301/067, 308 Bad/085,
  308 Schlafzimmer/084, 406 Bad/103.
- Motor läuft ins Leere (`lowMotorConsumption` in fast jeder Meldung,
  `motor_position` dauerhaft 0): 103 Bad/015, 104 Bad/017,
  215 Kinderzimmer/065.

**Warum nur eines sichtbar war.** Die bestehende Regel 3c in
`valve_health` prüfte die **gemeldete Ventilöffnung** (`valve_position`)
gegen eine Prozent-Schwelle. Der Codec setzt diese Öffnung auf 0, wenn
`motorRange == 0` ist (`mclimate-vicki.js:215-235`) — ein Gerät ohne
Rückplatte meldet also „ganz zu", obwohl in Wahrheit nichts darüber
bekannt ist. Die Prozentzahl war nicht falsch berechnet, sie war
bedeutungslos, und niemand konnte das der Zahl ansehen.

## Was dazugekommen ist

**Datenpfad.** Migration `0048_motorwerte` legt `motor_position`,
`motor_range` und `low_motor_consumption` auf `sensor_reading` (alle
nullable, SMALLINT bzw. BOOLEAN). Der Codec liefert diese Felder seit
jeher — geändert wurde nur die Abbildung im Subscriber
(`_map_to_reading`), **kein** Codec-Touch und damit kein Re-Paste in
ChirpStack nötig (§5.22). `attached_backplate` war bereits gefüllt.

`scripts/backfill_motorwerte.py` trägt die letzten sieben Tage aus
`raw_payload` nach: Probelauf ist die Vorgabe, `--ausfuehren` schreibt,
`WHERE motor_range IS NULL` steht im SELECT **und** in jedem UPDATE, also
idempotent.

**Am Lauf geprüft, nicht nur an den Tests** (15.12.2026, Testdatenbank, eine
Zeile mit `raw_payload = ARWOQBCgFKMA` und drei NULL-Spalten):

| Lauf | Ergebnis |
|---|---|
| Probelauf | „Zeilen angesehen: 1 · **WÜRDE FÜLLEN 1**" · „es wurde nichts geschrieben" — Spalten blieben NULL |
| `--ausfuehren` | „GEFÜLLT 1" → `motor_range = 1184`, `motor_position = 272`, `low_motor_consumption = t` |
| `--ausfuehren` erneut | „Zeilen angesehen: **0**" — idempotent |

Die drei Werte sind die, die die Byte-Rechnung von Hand ergibt
(`(0x14 & 0x0f) << 8 | 0xA0 = 1184`, `((0x14 >> 4) & 0x0f) << 8 | 0x10 = 272`,
`0xA3 & 0x02` gesetzt). Die Testzeilen sind wieder entfernt.

**Urteil.** Neues Modul `services/geraete_fehler.py`. Die Fakten holt
eine Aggregat-Abfrage (`_sammle`), das Urteil fällt eine **reine
Funktion** (`beurteile`) ohne Datenbank und ohne Uhr außer `jetzt`. Diese
Trennung ist der Grund, warum die Mutationsproben je Regel ohne Postgres
laufen.

Fünf Regeln, 24-h-Fenster, keine Vorrangregel — alle zutreffenden Fehler
stehen in der Liste:

| Fehler | Bedingung |
|---|---|
| `nicht_montiert` | letzte Meldung **mit** Rückplatte älter als `montage_fehlt_h` (24) |
| `motor_laeuft_leer` | `lowMotorConsumption` in > 50 % der Messmeldungen von `motor_fenster_h` (24) |
| `nicht_eingemessen` | `motor_range = 0` in **allen** Messmeldungen |
| `ventil_oeffnet_nicht` | Stellung 24 h unverändert = `motor_range` **und** Ø Ist < Ø Soll − `ventil_kalt_k` (2,0) |
| `ventil_schliesst_nicht` | Stellung 24 h unverändert = 0 **und** Ø Ist > Ø Soll + `valve_not_closing_delta_k` (2,0) |

`motor_range IS NOT NULL` ist der Messmeldungs-Filter — keine
Rohbyte-Auswertung im Produktivcode (Punkt 8), und zugleich schließt er
Zeilen von vor dieser Migration sauber aus.

Unter sechs Messmeldungen im Fenster gibt es **kein** Urteil, sondern
„unbeurteilt". Ein Gerät, das die Rückplatte gar nicht meldet (ältere
Firmware), bekommt `nicht_montiert` **nie**: keine Meldung ist keine
Aussage (S5).

**Regel 3c ist umgezogen, nicht kopiert.** `valve_health.ValveState`
kennt `ventil_schliesst_nicht` nicht mehr; die Bedingung auf
`valve_position`, ihre `bool_and`-Spalte und der ganze Verdict-Zweig sind
entfernt, ebenso die damit tote `calibration_failed`-Aggregation und die
Schwellen `open_min_pct` / `not_closing_delta_k` aus `ValveSchwellen`.
`valve_open_min_pct` trägt in der Konfiguration jetzt den Vermerk, dass
es **keinen Leser mehr hat** (§5.77), mit einem Test, der genau das
festnagelt. Die bisherige Fundstelle und Regel stehen im Modul-Docstring
von `valve_health.py` unter „Was am 15.12.2026 hier weggegangen ist".

**Mit dem Umzug ist eine Vorrangregel entfallen.** 3c stand vor 3b; wo
beide zutrafen, gewann „schließt nicht". Jetzt urteilen beide Module
unabhängig, und `test_ohne_vorrangregel_meldet_3b_wieder_selbst` hält
fest, dass dieselbe Lage nun `zimmer_zu_warm` **und** den Hardware-Befund
zeigt. Das ist eine Verhaltensänderung, keine Umbenennung.

**Oberfläche.** Neue Komponente `hardware-fehler-badge.tsx`, eine Pille je
Befund, Reihenfolge ist die der Diagnose. Auf der Geräteseite unter dem
`ValveHintBadge`, auf der Detailseite mit Erklärzeile je Pille. Die
Motorstellung steht als Zahlenpaar („0 von 492"), **nicht** in Prozent —
bei Bereich 0 steht „kein gültiger Bereich". Genau diese Verwechslung war
die Ursache oben.

**„Nicht montiert" ist dabei keine eigene Pille, sondern färbt die
bestehende.** Das war eine Korrektur an der eigenen Arbeit, kurz bevor
dieser PR stand: die erste Fassung hängte eine rote Pille „Nicht
montiert" **neben** den Montage-Status — und der stand bei allen zehn
Geräten weiter grün auf „Montiert", weil er seit Sprint 20e am
**Nachweis** (`device.mounted_confirmed_at`) hängt und nicht am letzten
Frame. Auf dem Bildschirm hätten dann zwei Pillen nebeneinander das
Gegenteil voneinander behauptet, und der Auftrag sagt ausdrücklich
„Nicht montiert **statt** Montiert".

`HardwareStatusBadge` bekommt deshalb `stundenOhneRueckplatte`; steht der
Befund, wird die Montage-Pille selbst rot und nennt in der Unterzeile die
gemessene Dauer. `HardwareFehlerBadge` lässt `nicht_montiert` aus seiner
Liste — begründet im Docstring, damit niemand es für ein Versehen hält.
**Aus der API ist der Fehler nicht verschwunden:** er steht weiter in
`hardware_fehler`, zählt in Filter und Kachel; nur die Darstellung liegt
woanders. Zwei E2E-Tests halten beide Richtungen fest (rot über 24 h,
grün darunter).

Filter „Ventil prüfen" und die Dashboard-Kachel zählen beide Achsen; ein
Gerät mit mehreren Befunden zählt **einmal** (`count_valve_alerts` zählt
eine Menge von Geräte-Kennungen, nicht Urteile). Keine Mail, keine neue
Seite, kein Quittier-Häkchen. Nur messen, Reserve-Pool und Relais werden
nicht geprüft (`wird_geprueft`).

**Leistung** (Punkt 9, Lehre aus #465). Eine Aggregat-Abfrage für alle
Geräte des Requests, **vor** der Schleife, Ergebnis als
Pflicht-Argument ohne Default — ein Default ließe eine Liste
stillschweigend „unbeurteilt" ausgeben, weil jemand das Argument
vergessen hat. Dasselbe Muster wie `battery_verdicts` (§5.73). Der
Pool-Endpoint fragt **gar nicht** ab: Pool-Geräte haben keine Zone, also
ist `wird_geprueft` dort immer falsch.

## Prüfungen

| Prüfung | Ergebnis |
|---|---|
| `ruff check` / `ruff format --check` | `All checks passed`, 418 Dateien formatiert |
| `mypy src` | `Success: no issues found in 223 source files` |
| `pytest tests/` gegen echtes Postgres + Redis | erst **2831 passed, 1 failed** (siehe unten), nach der Behebung **2833 passed, 0 failed** (5:29 min) |
| `pytest test_geraete_fehler.py` (rein) | 24 passed |
| `pytest test_geraete_fehler_db.py` (Postgres) | 11 passed |
| `pytest test_backfill_motorwerte.py` | 17 passed |
| `tsc --noEmit` | 0 Fehler |
| `eslint .` | 0 Fehler |
| `playwright test` (eigener Build, Port 3123/3124) | **501 passed** (2,4 min); nach der Montage-Pillen-Korrektur die betroffene Datei erneut, 6 passed |

**Der eine rote Test war ein echter Fang.**
`test_decimal_serialisierung.py` liest die Feld-Annotationen aller
Antwort-Modelle und verlangt für jedes `Decimal`-Feld eine JSON-**Zahl**.
`DeviceRead.stunden_ohne_rueckplatte` stand nicht im `field_serializer` —
genau die Lücke, die am 07.10.2026 `/devices` mit
`TypeError: a.toFixed is not a function` abgeschossen hat. Der Wachposten
hat gegriffen, bevor es jemand im Browser gesehen hat; das Feld steht
jetzt im Serializer und in `DEVICE_ZAHLENFELDER` (zweite Linie).

## Mutationsproben

Vierzehn, je Regel mindestens eine. Elf bissen sofort, drei nicht —
und diese drei sind die eigentliche Ausbeute:

| # | Eingriff | Gebissen |
|---|---|---|
| 1 | `>` → `>=` an der Montage-Schwelle | `test_23_stunden…` |
| 2 | NULL-Wächter für die Rückplatte entfernt | `test_ein_geraet_ohne_rueckplatten_feld…` |
| 3 | `>` → `>=` am Leerlauf-Anteil | `test_leerlauf_in_genau_der_haelfte…` |
| 4 | `range_immer_null` ignoriert | zwei Tests |
| 5 | Bedingung „Motor steht" weggelassen | `test_ein_motor_der_faehrt…` |
| 6 | `MIN_MESSUNGEN` entfernt | drei parametrisierte Tests |
| 7 | `array_agg` aufsteigend statt absteigend | `test_der_juengste_wert…` |
| 8 | Messmeldungs-Filter entfernt | `test_befehlsantworten…` |
| 9 | Rückplatten-Feldprüfung immer wahr | `test_alte_firmware…` |
| 10 | Fenstergrenze in der Abfrage entfernt | `test_messwerte_vor_dem_fenster…` |
| 11 | Nibbles im Backfill vertauscht | `test_der_clamp_fall…` |
| 12 | Lastbit `0x02` → `0x04` | `test_das_lastbit…[V2]` |
| 13 | Befehlsbyte-Prüfung im Backfill entfernt | **nein** → Lücke, siehe unten |
| 14 | Fenstergrenze aus der SQL-Zeile entfernt | **zweimal nein** → Lücke, siehe unten |

**Probe 13** biss nicht, weil die einzige Antwort-Fixture drei Byte lang
war und schon an der Längenprüfung hängenblieb. Behoben mit einer
konstruierten Antwort in **voller** Länge; danach biss sie.

**Probe 14** biss zweimal nicht. Beim ersten Anlauf lagen alle Fixtures
im Fenster. Beim zweiten — ältere kaputte Zeilen am gesunden Gerät —
drehte sich das Urteil trotzdem nicht, weil dessen frische Meldungen die
Rückplatte tragen und `bool_and(motor_range = 0)` falsch halten. Erst ein
Gerät **ohne** frische Meldungen zeigte die fehlende Grenze: mit ihr hat
es keine Messung, ohne sie steht es als „nicht montiert" in der Liste.
Die Begründung steht im Test, damit niemand die Zeilen für Beiwerk hält.

## Die Abfrage für den Betreiber (Punkt 11)

`docs/sql/2026-12-15-geraete-fehler-produktion.sql`, nur lesend, listet
Gerät / Zimmer / Zone / Fehler plus die gemessenen Werte.

**Sie ist belegt, nicht nur geschrieben.**
`test_sql_und_python_urteilen_gleich` liest **genau diese Datei**, setzt
die Hauscheck-Lage an (sieben ohne Rückplatte, drei mit Leerlauf, ein
gesundes, ein seit 30 h schweigendes) und verlangt, dass Abfrage und
Produktivcode **dieselben** Geräte und **dieselben** Fehler nennen. Eine
Kopie der Abfrage im Test hätte nur die Kopie geprüft.

Die Datei trägt dafür einen einzeiligen Zeitanker (`SELECT now() AS
jetzt`), den der Test durch einen festen Zeitpunkt ersetzt — sonst hinge
er am Kalender und würde über Nacht rot, ohne dass jemand etwas geändert
hat (§5.59, dritter Fall). Wer die Zeile umformuliert, bricht den Test;
das ist Absicht.

Die Schwellen stehen in der Datei als Literale (24 h, 50 %, 2,0 K) mit
dem Hinweis, dass im Code Konfiguration steht: wer sie auf dem Server
verstellt hat, setzt hier dieselben Werte ein, sonst vergleicht er zwei
verschiedene Regeln und nennt das eine Abweichung.

## Abweichungen vom Auftrag

1. **`05-aktueller-stand.md` gibt es in diesem Repo nicht.** Der Stand
   liegt seit dem 02.11.2026 als eigene Datei in `docs/status/`
   (Goldene Regel 5); dieselbe Abweichung ist in AE-78 §1 schon einmal
   festgehalten. Dieser Eintrag ist die Hausform davon.
2. **Die Oberfläche nennt keine Schwellenwerte.** Der Auftrag nennt die
   Startwerte; im Hinweistext stehen die **gemessenen** Zahlen. Eine
   Schwelle im Text wäre nach dem ersten Nachjustieren falsch (§5.77,
   und Handbuch-Regel „Zahlen gehören nicht in den Text").

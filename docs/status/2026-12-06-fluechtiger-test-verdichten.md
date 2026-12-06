# fix: Der flüchtige Test im Verdichten-Werkzeug — eingekreist und behoben

**Datum:** 06.12.2026
**Migration:** keine Migration
**Betrifft:** `backend/tests/test_event_log_verdichten.py` (nur Tests, kein
Produktionscode), `docs/RUNBOOK.md` §10i.1 + §10i.2, `CLAUDE.md` §5.39 +
§5.50, diese Datei
**Zustand:** gebaut, nicht gemergt. Keine Server-Änderung, kein Funkbefehl.

---

## Was rot war

Im **ersten** Gesamtlauf vom 06.12.2026 fiel genau ein Test:

```
FAILED tests/test_event_log_verdichten.py::test_der_trockenlauf_aendert_nichts
1 failed, 2670 passed, 71 skipped, 1 xfailed, 311 warnings in 319.81s (0:05:19)
```

Einzeln grün, mit seiner Nachbardatei grün, im identischen zweiten
Gesamtlauf grün (`2671 passed`). Der Traceback war verloren, weil die
Ausgabe durch `tail -15` lief — eigener Verfahrensfehler, Gesamtläufe
gehen seither vollständig in eine Datei.

## Der Mechanismus

Die Zusicherung ist eine Aussage über die **ganze** Datenbank: „kein Chunk
von `event_log` ist verdichtet". In dieser Datenbank gibt es dafür einen
**zweiten Akteur** — Migration `0043` legt einen Verdichtungs-Auftrag an,
und der läuft im Hintergrund der Datenbank, nicht in pytest.

Gemessen am 06.12.2026 gegen `heizung-test-db`:

| Messung | Wert |
|---|---|
| `event_log` | **0 Zeilen**, aber **3 Chunks** — zwei davon jenseits der 14-Tage-Grenze, leer, aus fremdem Aufräumen |
| Verdichtung auf `event_log` | **eingeschaltet** (vier Zeilen in `compression_settings`) |
| Container gestartet | `2026-12-06 06:06:02 UTC`, Planer verbunden `06:06:05` |
| Auftrag fällig seit | `03:00` Ortszeit (so legt `0043` ihn an: Folgetag 03:00) |
| Verzug bis zum Start | **12 Sekunden** nach Fälligkeit (`alter_job(next_start => now())`, dann `total_runs 0 → 1`) |
| Wirkung | **beide leeren Altchunks verdichtet** |
| Erster Gesamtlauf | `06:37:33 – 06:42:53 UTC` (aus Laufzeit 319,81 s zurückgerechnet) |

Der Container stand über Nacht. Beim Start war der Auftrag seit 03:00
fällig, der Planer startete ihn zwölf Sekunden später, und 31 Minuten
später fand der Gesamtlauf die verdichteten Chunks vor. Das Aufräumen der
Fixture packte sie danach aus — deshalb **ein** roter Test und alle
übrigen grün, und deshalb ein grüner zweiter Lauf.

## Warum die Nachschau in die falsche Richtung zeigte

Nach dem Lauf stand der Auftrag auf `total_runs = 0`,
`last_run_started_at = -infinity`, `next_start` am Folgetag 02:00 UTC —
und mit diesen Zahlen habe ich ihn am 06.12. **entlastet.** Die Zahlen
waren echt und die Folgerung falsch: `test_migrations_roundtrip` läuft
später in derselben Suite, nimmt die Policy weg (`downgrade`) und legt sie
wieder an (`upgrade`). Damit ist der Auftrag hinterher ein **anderer**, mit
frischen Zählern. Die Entlastung galt für ein Objekt, das es zur Tatzeit
nicht mehr gab.

Nachgemessen über **einen** Gesamtlauf am 06.12.2026: `job_id` **1264**
davor, **1324** danach. Eine Suite verbraucht sechzig Auftrags-Nummern —
wer hinterher Zähler liest, liest in aller Regel nicht den Auftrag, der
gelaufen ist.

Dieselbe Klasse wie Paragraph 5.68, eine Ebene tiefer: nicht eine
Behauptung ohne Diagnose-Ausgabe, sondern eine Diagnose-Ausgabe über den
falschen Gegenstand.

## Die Reproduktion

Altchunks verdichten (durch den echten Auftrag oder von Hand), dann die
Datei laufen lassen:

```
....F......                                                        [100%]
>       assert not any(c.verdichtet for c in danach)
E       assert not True
tests\test_event_log_verdichten.py:281: AssertionError
  Chunks jenseits:    2
  davon verdichtet:   2
  Faktor dieser Datenbank: 5.0 (0.2 MB -> 0.0 MB, aus den schon verdichteten Chunks)
1 failed, 10 passed in 1.91s
```

Zeile für Zeile dasselbe Bild wie im Gesamtlauf: ein Test rot, zehn grün.

## Zweiter Befund, auf den Tag berechenbar: der 09.12.2026

Die Fixture legte ihre Zeilen **20 Tage** zurück. Das Werkzeug sieht einen
Chunk, wenn dessen **Ende** vor mehr als 14 Tagen liegt; das
Chunk-Intervall ist sieben Tage, und die Grenzen liegen an Vielfachen von
sieben Tagen **seit der Epoche**, nicht relativ zum Einfügen. Das
Chunk-Ende liegt damit bis zu sieben Tage **nach** der eingefügten Zeit —
erst jenseits von 21 Tagen ist es in jedem Fall jenseits der Grenze.

Gerechnet gegen die Testdatenbank, Lauftag für Lauftag:

| Lauftag | Chunk-Ende bei 20 Tagen | jenseits der Grenze? | bei 22 Tagen |
|---|---|---|---|
| 06.–08.12. | 19.11. | ja | ja |
| **09.12.** | **26.11.** | **nein** | ja |
| 10.–13.12. | 26.11. | ja | ja |

Am 09.12.2026 wären `test_die_chunk_groesse_steht_nicht_auf_null` und
`test_die_groesse_nach_dem_lauf_kommt_aus_dem_internen_chunk` rot
geworden, ohne dass jemand eine Zeile geändert hätte — Paragraph 5.59,
dritte Fassung: ein Test, der an den Kalender gebunden ist, ohne dass es
im Test steht.

## Dritter Befund: die Test-Datenbank ist nicht flüchtig

RUNBOOK §10i.1 sagt zum Container der Test-Datenbank: „Volumen ist nicht
gemountet, DB ist nicht-persistent: nach `docker stop` weg, nächste
Session hat frische DB." Gemessen am 06.12.2026:

| Messung | Wert |
|---|---|
| `heizung-test-db` angelegt | **14.10.2026** 05:42:38 UTC |
| `AutoRemove` | **false** (nicht `--rm`) |
| `RestartPolicy` | **unless-stopped** |
| Volumen | **eines** |
| Datenbankdateien (`PG_VERSION`) | 14.10.2026 05:42:39 UTC |
| älteste Spur im Auftragskatalog | 14.10.2026 05:42:40 UTC |

Die Test-Datenbank ist **53 Tage alt**. Der Container, der läuft, ist
nicht der aus dem RUNBOOK — und genau daraus entstehen die beiden
Vorbedingungen des roten Laufs: die leeren Altchunks und ein
Verdichtungs-Auftrag, dessen Fälligkeit in der Vergangenheit liegt. Mit
einer wirklich frischen Datenbank je Sitzung gäbe es weder das eine noch
das andere.

Der Vermerk ist damit selbst ein Befund (Paragraph 5.77): er sagt einem
Leser, Reste zwischen Sitzungen seien unmöglich, und darauf lässt sich
eine Zusicherung bauen, die dann hält, bis jemand den Container anders
startet.

**Entschieden am 06.12.2026: die Test-Datenbank ist flüchtig** — und das
erzwingt jetzt der Startbefehl, statt es zu beschreiben. Umgesetzt und
gemessen am selben Tag:

| nach dem Tausch | Wert |
|---|---|
| `--tmpfs /var/lib/postgresql/data` | Datenverzeichnis im Arbeitsspeicher |
| `docker inspect` | `AutoRemove=true`, **null** Volumen, Restart-Policy `no` |
| `event_log` | **null Chunks** — die Altlast ist weg |
| Verdichtungs-Auftrag | neu, `job_id 1000`, fällig morgen 02:00 UTC |
| `alembic heads` | `0046_auffaelligkeit_weggeklickt (head)`, **ein** Kopf |

`mode=0700,uid=70,gid=70` gehört zum Befehl: ein tmpfs steht auf `1777`,
und `initdb` verweigert ein Datenverzeichnis mit Gruppen- oder
Welt-Zugriff; `postgres` ist in diesem Alpine-Image uid 70 (gemessen).

**Die Änderung an den Tests bleibt trotzdem nötig.** Eine flüchtige
Datenbank nimmt dem Auftrag die Gelegenheit, nicht die Möglichkeit: wer
einen dauerhaften Container fährt, hat sie wieder, und in einem Lauf, der
lange genug dauert, wird der Auftrag auch in einer frischen Datenbank
fällig. Zwei Schichten, keine davon allein (Paragraph 5.39).

## Was geändert ist

1. **Ausgepackt wird am Anfang, nicht nur am Ende.** Der Zustand „kein
   Chunk verdichtet" wird **hergestellt**, nicht angenommen. Das Anhalten
   des Auftrags (`_policy_angehalten`) bleibt — es wirkt aber erst ab
   Modulbeginn und nimmt nicht zurück, was vorher verdichtet wurde.
2. **`TAGE_ZURUECK = 22`** statt 20, mit der Rechnung an der Konstante.
   Zweiundzwanzig ist einundzwanzig mit einem Tag Luft; ein Wert genau auf
   der Grenze prüfte, wie der Vergleich rundet.
3. **Die Zusicherung sagt, was ihre Meldung behauptet.** Aus
   `assert chunks, "… Fixture greift nicht"` wurde eine Prüfung auf den
   **eigenen** Chunk (`_eigener_chunk`). Jenseits der Grenze stehen auch
   fremde leere Chunks; auf ihnen hielt die Zusicherung, während die
   Fixture ins Leere griff (Paragraph 5.39).
4. **Der Startbefehl der Test-Datenbank erzwingt die Flüchtigkeit**
   (RUNBOOK §10i.1, und derselbe Schnipsel in CLAUDE.md §5.50 — zwei
   Stellen, eine Wahrheit).
5. **`-c timescaledb.enable_job_execution_logging=on`** im Startbefehl.
   In der Vorgabe `off` hinterlässt ein **erfolgreicher** Auftrag keine
   Zeile; genau deshalb ist der Lauf von heute Morgen nur
   rekonstruierbar. Geprüft: `SHOW` sagt `on`, Quelle `command line`.
6. **RUNBOOK §10i.2 prüft nicht mehr mit `pg_isready`.** Der
   Einstiegspunkt des Images fährt beim ersten Start einen
   **vorläufigen** Server hoch; `pg_isready` meldet dort
   `accepting connections`, und die nächste Abfrage bekommt
   `FATAL: the database system is shutting down`. Beim Tausch heute genau
   so passiert. Jetzt wartet eine echte Abfrage in einer Schleife.
7. **CLAUDE.md §5.39 trägt einen Nachtrag** (15 Zeilen): ein
   Hintergrundakteur, den man nur nach vorn anhalten kann, und Zähler,
   die den falschen Täter entlasten.

## Proben

| Mutation | Erwartung | Ergebnis |
|---|---|---|
| Auspacken am Anfang entfernt | rot | rot — `test_der_trockenlauf_aendert_nichts` |
| Fixture 15 statt 22 Tage zurück | rot | rot — `test_der_trockenlauf_aendert_nichts` |
| 15 Tage **und** alte Zusicherung | rot erst später | rot — `test_die_chunk_groesse_steht_nicht_auf_null`, der Trockenlauf lief durch |

Die dritte Zeile ist die Gegenprobe zu Änderung 3: die alte Fassung ließ
eine nicht greifende Fixture an dieser Stelle durch.

## Was unbelegt bleibt

**Für den Lauf des Auftrags um 06:06 gibt es keinen Protokolleintrag.**
`timescaledb.enable_job_execution_logging` ist `off`, ein **erfolgreicher**
Auftrag wird also nicht in `bgw_job_stat_history` geschrieben (dort steht
genau eine Zeile, vom 14.10.2026, ein Fehlschlag), und die Zähler des
damaligen Auftrags hat der Roundtrip-Test gelöscht. Was belegt ist: der
Mechanismus (gemessen, zwölf Sekunden Verzug), die Vorbedingungen (leere
Altchunks, Verdichtung eingeschaltet, Fälligkeit um 03:00), die
Zeitpunkte, und dass **nichts anderes** in der Suite `event_log`
verdichtet (`grep` über `tests/`, `src/`, `alembic/`). Die Kette ist
widerspruchsfrei, aber sie ist eine Rekonstruktion und kein Protokoll.

**Das Auspacken am Ende hat keine Probe in dieser Datei.** Es schützt
andere Dateien vor einem verdichteten Rest; eine Probe dafür müsste nach
dem Lauf die Datenbank befragen, nicht pytest.

## Gates

`ruff check` grün · `ruff format --check` grün · gezielter Lauf
`test_event_log_verdichten` + `test_event_log_policy` +
`test_room_loeschen_audit` **26 grün** gegen den verdichteten Zustand.

**Zwei Gesamtläufe**, beide `2671 passed, 71 skipped, 1 xfailed`:

| Lauf | Ausgangszustand | Ergebnis |
|---|---|---|
| ohne Vorbereitung | kein Chunk verdichtet | grün, 309,36 s |
| **Gegenbeweis** | **zwei Altchunks verdichtet** — derselbe Zustand, der den Lauf um 06:37 rot gemacht hat | **grün, 306,70 s** |

**Dritter Gesamtlauf, auf der neuen flüchtigen Datenbank**: `2671 passed,
71 skipped, 1 xfailed in 296,80 s` — null rote Zeilen, und der schnellste
der drei (tmpfs). Davor `alembic upgrade head` auf der jungfräulichen
Datenbank: Kette `0043 -> 0044 -> 0045 -> 0046`, und `alembic heads`
nennt `0046_auffaelligkeit_weggeklickt (head)`, **einen** Kopf.

Dass die Protokollierung greift, ist an demselben Lauf zu sehen:
`_timescaledb_internal.bgw_job_stat_history` trug vorher **eine** Zeile
(14.10.2026, ein Fehlschlag), danach **zwölf** — elf mit
`succeeded = t`, überwiegend `policy_refresh_continuous_aggregate`. Ein
erfolgreicher Auftrag hinterlässt ab jetzt eine Spur; genau die hat heute
Morgen gefehlt.

Der Gegenbeweis-Lauf ist der Beleg für den Fix. Ein grüner Lauf ohne Vorbereitung sagt nichts:
der zweite Lauf von heute Vormittag war ohne jede Änderung auch grün
(Paragraph 5.55 — ein grüner Lauf, der nichts geprüft hat). Nach dem
Gegenbeweis-Lauf stand `event_log` wieder auf **null verdichteten
Chunks** — die Datei hinterlässt keinen Rest.

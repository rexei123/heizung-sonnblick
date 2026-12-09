# 09.12.2026 — Auffälligkeiten: vorausberechnet und zusammengefasst

**Migration additiv: ja.** `0047_auffaelligkeiten_stand` legt **eine neue
Tabelle** an und fasst keine bestehende an. Ein Rückfall per `PIN_SHA`
(RUNBOOK §10u) ist damit zulässig: die alte Fassung liest die Tabelle
nicht, und sie fällt nicht auf.

**Handbuch: nachgezogen** — `frontend/content/handbuch/seite-analyse.md`,
`stand: 2026-12-09`. Neu im Abschnitt „Auffälligkeiten": die Sammelkarte
mit aufklappbarer Zimmerliste, der Stand der Rechnung, „wird gerade
berechnet", die Allgemeinbereiche und die drei geschärften Regeln.

**Stand:** PR offen, nichts gemergt. Gestapelt auf
`fix/analyse-nachbesserung` (PR #463), weil beide Zweige dieselben
Dateien anfassen und ein Rebase ausgeschlossen ist.

## Der Befund, in Zahlen des Betreibers

Messung auf Produktion, 09.12.2026:

```
caddy=401 0,06 s, api=401 0,003 s      -> der Weg ist in Ordnung
lies_auffaelligkeiten direkt: 19,3 s, 93 Fälle
```

Zwei Befunde in einer Messung:

1. **19,3 Sekunden.** Der Browser bricht nach 15 ab
   (`frontend/src/lib/api/client.ts`, `DEFAULT_TIMEOUT_MS = 15_000`),
   TanStack hängt wegen `retry: 1` einen zweiten Versuch an — daher die
   zwei Anfragen, die im Netzwerk-Fenster „(ausstehend)" blieben. Im
   uvicorn-Log stand nichts, weil uvicorn seine Zeile erst **mit der
   Antwort** schreibt.
2. **93 Karten.** Verteilung: `nach_abreise_warm` 31,
   `frei_ventil_offen` 23, `frei_zu_warm` 19, `kuehlt_schnell_aus` 5,
   `etage_morgens_kalt` 3, `thermostate_gegeneinander` 3,
   `tags_hoch` 2, `tags_runter` 2, `zimmer_immer_hoch` 2,
   `zu_frueh_vorgeheizt` 1, `ventile_zu_warm` 1, `ventil_am_limit` 1.
   84 davon kommen aus neun Regeln, die je Zimmer oder je Gerät melden —
   derselbe Satz mit anderer Nummer.

## 1. Vorausberechnen: der teure Teil verlässt den Abruf

`dienst.rechne()` braucht die ganze Datenlage: rund zwanzig Abfragen
plus sechs je Relaiszone, breitestes Fenster 90 Tage. Das gehört nicht
in einen Abruf, auf den ein Mensch wartet.

**Die Naht liegt zwischen Zustand und Rechnung**, nicht zwischen
Abfrage und Antwort:

| Teil | Wo er jetzt läuft | Kosten |
| --- | --- | --- |
| `rechne()` — Datenlage, Regeln, Bündelung | Celery-Beat, `:07` und `:37` | 19,3 s, alle 30 min |
| `weggeklickte()` + `mit_wegklick()` | im Abruf | eine kleine Tabelle |

Der Schnappschuss enthält die Befunde **ohne** den Wegklick-Zustand.
Das ist der Grund, warum Wegklicken und Zurückholen weiterhin sofort
wirken: die Entscheidung eines Menschen wird bei jedem Abruf frisch
dazugelesen und nicht mit eingefroren.

**Die Tabelle hält eine Zeile.** Zwei Stände wären zwei Wahrheiten mit
einer Reihenfolge, die jemand lesen müsste; `schreibe_stand` löscht die
übrigen im selben Vorgang.

**Das Format hat eine Version** (`schnappschuss.VERSION = 1`). Eine
Zeile mit anderer Version oder einem Lesefehler wird übergangen und
geloggt — die Antwort ist dann `stand: null`, und die Oberfläche sagt
„wird berechnet". Nicht „nichts gefunden" (§5.79) und kein Fehler: der
nächste Lauf ist in höchstens dreißig Minuten da.

**Der Beat-Eintrag liegt auf `:07` und `:37`**, nicht auf `:00`/`:30`.
Dort sitzen schon die Engine-Bewertung, der Relais-Dirigent und der
Belegungs-Import; 19 Sekunden Datenbankarbeit daneben wären vermeidbares
Gedränge.

**Die 12-Sekunden-Grenze bleibt, aber bewacht jetzt das Lesen**
(`auffaellig_antwort_grenze_s`). Sie ist ein Netz, kein Werkzeug: wenn
das Lesen einer Zeile zwölf Sekunden braucht, ist etwas anderes kaputt,
und eine Antwort mit Grund ist besser als ein Abbruch im Browser, der
keine Meldung hat. Zwölf und nicht fünfzehn, weil fünfzehn der Punkt
ist, an dem der Browser selbst abbricht.

**Die Endpunkte schreiben nicht mehr.** Das Aufräumen beendeter
Wegklicks (`_vergessen`) ist in den Auftrag gewandert
(`dienst.vergessene_wegklicks`); ein Lesevorgang, der schreibt, war
ohnehin eine Eigenheit, die niemand erwartet.

## 2. Zusammenfassen: eine Karte je Regel

`Regel.buendelt` ist `umfang in (ZIMMER, GERAET) and not sammelt_selbst`.
Neun Regeln bündeln. `batterien_schwach` trägt `sammelt_selbst=True`,
weil sie schon einen Sammelbefund macht („Mehrere Batterien gleichzeitig
schwach") — eine Bündelung darüber wäre eine Karte mit einem Posten und
einem schlechteren Titel.

Die Sammelkarte trägt `schluessel = "<regel>:alle"`, den Titel mit der
Zahl („Frei, aber Ventil offen: 23 Zimmer"), den deutlichsten Fall im
Befundtext und die Zimmer als Posten — nach **Schwere** geordnet, jeder
mit seinen eigenen Zahlen und seiner `room_id`.

**Die Schwere wird nicht angezeigt.** Sie ist je Regel etwas anderes:
Stunden bei Regel 11, Kelvin über der Grenze bei Regel 10, ein Faktor
bei Regel 14. Eine Zahl ohne Einheit auf dem Schirm wäre eine Einladung,
sie zwischen Regeln zu vergleichen.

**Gebündelt wird auch bei einem Zimmer.** Sonst hieße „weggeklickt" bei
einem Zimmer etwas anderes als bei zwei, und der Schlüssel eines Falls
hinge an einer Zahl, die sich morgen ändert.

**Das Wiederkommen wirkt bei diesen Regeln erstmals.** Die Karte hat
eine Zimmerzahl, die wachsen kann; eine Einzelkarte stand immer auf
`zimmer = 1`, ein weggeklickter Einzelfall kam also nie von selbst
zurück.

**Alte Wegklick-Zeilen laufen aus.** Eine Zeile zu
`frei_ventil_offen:104` passt auf keine Karte mehr und wird vom
Aufräumen entfernt. Die betroffenen Fälle erscheinen damit **einmal**
wieder — richtig so: die Sammelkarte ist eine andere Aussage als die
Einzelkarte, und niemand hat sie weggeklickt.

### Die Rechnung von 93 auf zwölf

| Schritt | Karten |
| --- | --- |
| gemessen am 09.12. | 93 |
| 84 Einzelfälle aus neun Regeln werden sieben Sammelkarten | 16 |
| `tags_hoch` und `tags_runter` fallen weg (beide Richtungen) | 12 |
| zwei von drei `etage_morgens_kalt` fallen weg (ein Morgen) | ~10 |

Die letzte Zeile steht mit Tilde, weil sie von der Verteilung der
Morgen abhängt, die der Betreiber nicht je Etage gemeldet hat: zwei der
drei Etagen hatten nach seiner Meldung „nur 1 von 8 Morgen".

## 3. und 4. Die geschärften Regeln

| Regel | Vorher | Jetzt |
| --- | --- | --- |
| `tags_hoch`, `tags_runter`, `nachts_runter` | Befund auch bei 50:50, mit „kein Vorschlag" | kein Befund unter 70 % Dominanz (`auffaellig_richtung_dominanz_pct`) |
| `thermostate_gegeneinander` | alle Thermostate eines Zimmers | nur dieselbe Heizzone **und** derselbe gemeldete Sollwert (± `gegenlauf_soll_toleranz_k`, Vorgabe 0,5 K) |
| `etage_morgens_kalt` | ein kalter Morgen genügt | ab `etage_morgens_min_tage` Morgen (Vorgabe 3) |
| `frei_zu_warm`, `frei_ventil_offen`, `nach_abreise_warm`, `zu_frueh_vorgeheizt` | alle Zimmer | nur `buchbar` (`helfer.gaestezimmer`) |

**Warum die Toleranz beim Sollwert nötig ist:** die Geräte-Stunden sind
Mittelwerte. Eine Stunde, in der die Steuerung den Sollwert verstellt
hat, hätte bei exakter Gleichheit nie zwei gleiche Werte — und das sind
die interessanten Stunden. 0,5 K lässt dieselbe Einstellung, verschieden
gemittelt, durch und trennt 23 von 21 Grad.

**Ein Gerät ohne gemeldeten Sollwert lässt die Stunde ausfallen.** „Nicht
gemeldet" ist nicht „derselbe Wert" (§5.68).

**`buchbar` steht in der Datenlage, der Filter in den Regeln.** Die
Datenlage sagt, was ein Zimmer ist; welche Regel das interessiert, ist
die Sache der Regel. Sechzehn andere Regeln wollen die Allgemeinbereiche
sehen — „Panel dauernd ein" ist dort sogar der Normalfall.

## 5. Die N+1 in `datenlage.py` bleibt stehen, mit Grund

`relaiszonen` ruft `relais_verlauf.bericht()` je Zone, und jeder Aufruf
macht fünf Abfragen plus eine für die Fühler. Das ist eine N+1, und sie
bleibt.

**Der Grund ist nicht Aufwand, sondern Reichweite.** `bericht()` ist die
Grundlage des Relais-Verlaufs-Endpunkts und hat dort eigene Tests; eine
Sammelabfrage daraus zu machen heißt, einen produktiven Steuerpfad
anzufassen, um einen Hintergrund-Auftrag von 19 auf vielleicht 15
Sekunden zu bringen. Die 19 Sekunden stören niemanden mehr, seit sie
nicht im Abruf liegen (§5.1: ein Thema, ein PR; S6: Komplexität trägt
Beweislast).

Festgehalten als Backlog-Punkt, nicht als Versäumnis.

## Die Proben

**Neu, ohne Datenbank** (`tests/test_auffaelligkeiten_buendel.py`): die
Rechnung ist seit diesem PR eine reine Funktion auf der Datenlage
(`dienst.aus_datenlage`), prüfbar ohne Postgres — dieselbe Entscheidung
wie bei den Regeln selbst.

- 23 Zimmer werden **eine** Karte mit 23 Posten; die Gegenprobe steht im
  selben Test: die Regeln melden unverändert 27 Einzelbefunde.
- Die Zimmerliste ist nach Schwere geordnet, nicht nach Nummer.
- Ein Allgemeinbereich steht nicht darin.
- `batterien_schwach` bündelt nicht, keine Gruppen-Regel bündelt.
- Weggeklickt bei vier Zimmern, jetzt sechs → die Karte ist zurück;
  weggeklickt bei fünf → sie bleibt weg.
- Der Schnappschuss gibt zurück, was er bekommen hat, `Decimal`
  inbegriffen; eine fremde Formatversion und ein fehlendes Feld ergeben
  beide `None`.

**Neu, gegen Postgres** (`tests/test_auffaelligkeiten_dienst.py`):
rechnen, ablegen, lesen, und die Tabelle hält eine Zeile; der Auftrag
räumt eine beendete Wegklick-Zeile auf.

**Neu an den Endpunkten** (`tests/test_api_analyse.py`): ohne
Schnappschuss ist die Antwort `{"stand": null}` und die Tipps-Antwort
trägt `berechnet_am: null`. Das ist gleichzeitig der Beleg, dass der
Endpunkt den Stand **liest** und nicht rechnet — eine Antwort mit Zahlen
wäre hier der Befund, dass die 19 Sekunden noch im Abruf stecken.

**Geändert, weil die Domänenwahrheit sich geändert hat** (§5.51, nicht
der Dienst geschwächt):
`test_bei_beiden_richtungen_bleibt_der_befund_ohne_vorschlag` →
`…_gibt_es_keinen_befund`, und der Regel-15-Test prüft jetzt die
Morgen-Schwelle in beide Richtungen.

**Neu im Browser** (`tests/e2e/analyse-auffaelligkeiten.spec.ts`): der
Stand steht als Ortszeit da (13:37 UTC → „Stand: 14:37", §5.65), ohne
Stand steht „wird gerade berechnet" und **nicht** „nichts aufgefallen",
die Sammelkarte ist zugeklappt und öffnet sieben Zimmer in der
Reihenfolge der Antwort (sechs Links, eines ohne Kennung bleibt Text),
und ein Klick auf das X schickt den Schlüssel der **Karte** samt
Zimmerstand.

## Läufe

| Gate | Ergebnis |
| --- | --- |
| `mypy --strict` | 218 Dateien, keine Befunde |
| `ruff check` + `ruff format --check` | 401 Dateien, sauber |
| `pytest` **mit** Datenbank (§5.50) | 2695 bestanden, 71 übersprungen, 1 xfail |
| `tsc --noEmit` | sauber |
| `eslint` | sauber |
| `next build` | sauber |
| Playwright, ganze Suite | 477 bestanden |

Die Playwright-Läufe liefen gegen einen **eigenen** Build auf Port 3123
mit `API_PROXY_TARGET=http://127.0.0.1:9` — ein geerbter Server würde
den alten Build ausliefern (§5.55-Familie), und das Proxy-Ziel aus
`.env.local` zeigt auf die Produktion dieses Hauses.

## Was offen bleibt

- **Die Ladezeit auf Produktionsdatenmenge** ist hier nicht gemessen.
  Was gemessen ist: der Abruf liest eine Zeile aus einer Tabelle mit
  einer Zeile. Die Zahl aus dem Betrieb gehört in den ersten Bericht
  **nach** dem Merge, zusammen mit der Zahl der Karten, die der
  Betreiber dann sieht.
- **Die N+1 in `relaiszonen`** (oben, Punkt 5).
- **Wie oft gerechnet wird**, steht in `celery_app.py` und nicht in der
  Oberfläche. Falls der Betreiber die halbe Stunde ändern will, ist das
  ein Einzeiler plus eine Zeile im Handbuch.

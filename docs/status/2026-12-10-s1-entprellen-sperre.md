# 10.12.2026 — S1: das Entprellen hat die Anlage stillgelegt

**Migration additiv:** keine Migration.

**Handbuch: angepasst** — `seite-dashboard.md` (neue Kachel „Engine
sendet nicht") und `seite-analyse.md` (Hinweis auf die ungeregelten Tage,
Regel 7 schweigt), beide mit `stand: 2026-12-10`.

## Die Ursache, in einer Zeile

`services/redis_client.py:34` baut den Client **ohne**
`decode_responses`. Jede Antwort ist damit `bytes`.
`services/entprellen.py:121` las den Merker mit `roh.get("seit")` — ein
`str`-Schlüssel in einem Wortschatz aus `bytes`. Das Ergebnis war
**immer** `None`, also „kein Merker", also „sammeln". Bei jedem Tick, bei
jedem Gerät, ohne Ende.

Zwei Dinge haben das verborgen:

* ein `cast("dict[str, str]", client.hgetall(...))` in derselben Zeile —
  eine Behauptung, die mypy geglaubt hat;
* der Doppelgänger in `tests/test_sprint25_entprellen.py`, dessen
  `hgetall` `dict[str, str]` zurückgab. Die Suite war zwölf Tage grün
  und hat dabei eine Lage geprüft, die es nicht gibt (§5.55 in Reinform).

**Der Beleg aus der Produktion, nicht aus dem Code.** `entprellen.pruefe`
hat zwei Sammel-Gründe: `entprellt_gesammelt fenster=60s` (kein Merker
gefunden) und `entprellt_gesammelt alter=12s fenster=60s` (Merker
gefunden). Der Trace von Zimmer 104 zeigt an **jeder** Stelle die erste
Form — also den `seit is None`-Zweig, bei jeder Auswertung.

**Und der Tag passt.** #441 wurde am **28.11.2026 um 07:11:55 +01:00**
nach `develop` gemergt (`53c74dc`); der Timer zieht alle fünf Minuten.
Die Spalte `zuletzt_gesendet` steht bei fast allen 69 Geräten auf dem
**28.11. zwischen 01:00 und 11:00** — die Befehle enden in dem Moment, in
dem das Entprellen ausgerollt wurde.

## Der Fix

`entprellen._lies` normalisiert die Antwort von `HGETALL` auf
`dict[str, str]`, `cast` ist weg. Das ist die ganze Verhaltensänderung am
Befehlspfad.

**Keine zweite Bremse, und das war eine Entscheidung gegen den ersten
Entwurf.** Der sah eine „Notbremse" vor: liegt der letzte gesendete
Befehl länger als fünf Minuten zurück, wird nicht mehr gesammelt. Das
klingt wie ein Gurt und ist keiner — **„lange kein Befehl" ist im
gesunden Betrieb der Normalfall**, denn ein Gerät bekommt nur bei einer
Änderung einen. Die Grenze hätte bei der ersten Änderung nach jeder
Ruhephase gegriffen, das Sammeln übergangen und aus „20, dann 25 in
hundert Sekunden" wieder zwei Downlinks gemacht — genau den Schaden,
gegen den das Fenster gebaut wurde (§0 S4). Verworfen nach §0 S6. Beim
Bauen aufgefallen ist es daran, dass ein Bestandstest mit einem Befehl
„vor fünf Minuten" rot wurde: der Testwert lag genau auf der Grenze, und
die Grenze war am falschen Mass.

Was die Wiederholung verhindert, sind drei Dinge **ohne** Eingriff in den
Befehlspfad: der behobene Schlüssel, Test-Doppelgänger, die wie der
echte Client in `bytes` antworten, und ein Wächter auf die **Wirkung**
statt auf die Mechanik (§5.76).

**Der Abgleich war nie dauerhaft gesperrt** — geprüft, nicht vermutet:
`engine_abgleich` wird nur erreicht, wenn die Hysterese schweigt
(`engine_tasks.py:1055`), und umgeht das Entprellen dann
(`engine_tasks.py:1266`). Mit dem behobenen Schlüssel läuft das Fenster
nach spätestens zwei Ticks ab, und der normale Pfad sendet.

## Der Wächter

`services/engine_waechter` beantwortet eine Frage, die bisher keine
Kachel gestellt hat: **kommt am Ende etwas an?** Eine Abfrage über fünf
Tabellen liefert je Gerät den gemeldeten Sollwert, den Engine-Soll und
den letzten Engine-Befehl. Draussen bleiben Geräte mit laufender
Übersteuerung, mit Kindersicherung, nur messende und gesperrte — dort
ist „kein Befehl" richtig.

* **hausweit:** länger als `ENGINE_WAECHTER_HAUSWEIT_MIN` (120) kein
  Engine-Befehl, obwohl mindestens ein Gerät mehr als
  `ENGINE_WAECHTER_GRENZE_K` (1,0) neben seinem Soll steht → Kachel rot
  **und** Mail, Sperre `ENGINE_WAECHTER_MAIL_SPERRE_STUNDEN` (6 h).
* **je Gerät:** `ENGINE_WAECHTER_GERAET_MIN` (360) → Kachel.
* **Entwarnung ist Pflicht**, je Episode genau einmal. Der Zustand steht
  im Audit (`ENGINE_STILLE` / `ENGINE_STILLE_ENDE`), nicht in Redis:
  `alert_throttle` lässt bei Redis-Ausfall alles durch, und das wären
  bei Zehn-Minuten-Takt sechs Mails je Stunde — der Melder würde seinen
  eigenen Ausfall vertonen (§5.79).

„Noch nie gesendet" (`stille_min IS NULL`) ist der **schärfste** Fall und
nicht das Fehlen eines Befunds. Die Kachel schreibt dafür „noch kein
Befehl gesendet" statt „seit 0 h".

Die 180-Minuten-Regel für Ausfall-Mails ist unberührt — anderer
Melder, andere Frist, eigener Warnungstyp.

## Keine Downlink-Lawine — mit einer Einschränkung

Der Auftrag wollte bestätigt haben: „Queue je Gerät höchstens 1 offener
Sollwert-Befehl, alte Queue-Einträge werden ersetzt, nicht gestapelt."
**So ist es nicht**, und das gehört gesagt: `downlink_adapter` legt per
MQTT in die ChirpStack-Queue, und im Repo gibt es **keinen** Queue-Leerer
(`FlushDeviceQueue`, `DeleteDeviceQueueItem` kommen nirgends vor).
Einträge werden **angehängt**.

Was stattdessen begrenzt, und zwar belegbar:

1. Die Hysterese vergleicht gegen den letzten **gesendeten** Wert. Nach
   einem Befehl schweigt die Engine für dieses Gerät, bis sich der
   Wunsch ändert — nicht bei jedem Tick.
2. Der Abgleich ist auf eine Nachsendung je 30 Minuten gedrosselt
   (`DROSSEL_TTL_S=1800`) und nach drei Versuchen Schluss
   (`MAX_VERSUCHE=3`).
3. Class A heißt: ChirpStack sendet erst, wenn das Gerät von selbst
   meldet. Die 69 Nachzügler verteilen sich damit auf ihre eigenen
   Uplink-Zeitpunkte, nicht auf eine Funkspitze.

**Schlimmster Fall je Gerät:** ein Befehl sofort, danach bis zu drei
Nachsendungen in 90 Minuten — vier Queue-Einträge, zeitlich getrennt.
Das ist keine Lawine, aber es ist auch nicht „höchstens einer".

## Schalter `ABREISE_BEENDET_UEBERSTEUERUNG`

Vorgabe im Code von `false` auf **`true`**, gemeinsam mit diesem Fix. Der
Befund lag vor: Zimmer 310 — Widerruf greift ordentlich, das **Gerät**
bleibt sechs Tage auf 25,0 °C. Genau deshalb zusammen mit dem Fix: ohne
sendende Engine ändert der Schalter nichts, und ein eingeschalteter
Schalter ohne Wirkung ist bei der nächsten Durchsicht einer, von dem
jemand annimmt, er sei geprüft (§5.77). RUNBOOK §10bp ist umgeschrieben:
kein Einschalten mehr, dafür der Rückweg über ein `false` in der `.env`.

Der Test `test_die_vorgabe_ist_aus` heißt jetzt `..._ist_an` und bleibt
stehen — er ist die Stelle, an der ein versehentliches Zurücksetzen
auffällt.

## Regel 7 und die ungeregelten Tage

`STEUERUNG_AKTIV_AB` (10.12.2026) und `REGEL7_STUMM_TAGE` (14) sind
Konfigurationswerte. Reicht das Auswertungsfenster vor das Datum, steht
**ein** Hinweis über der Befundliste — nicht derselbe Satz in zwanzig
Regeltexten (§5.53). Er verschwindet von selbst, sobald das Fenster ganz
dahinter liegt.

Regel 7 („zu früh vorgeheizt") schweigt bis 14 Tage nach dem Datum und
steht mit **ihrem** Grund in der Liste der wartenden Regeln. 14 und nicht
7, weil das Fenster selbst sieben Tage lang ist: erst danach liegen die
vollen sieben Tage im geregelten Betrieb. Der Grund: in ungeregelten
Tagen war jedes Zimmer von Anfang an warm — ein Befund daraus würde zum
Späterlegen der Vorheizzeit auffordern und damit kalte Zimmer bei der
Anreise erzeugen.

`schnappschuss.VERSION` geht auf 2: ein alter Schnappschuss würde Regel 7
als „wartet auf Wetterdaten" zeigen.

## Tests

| Datei | Was sie belegt |
|---|---|
| `test_s1_entprellen_sperrt_dauerhaft.py` | die Ursache, ohne Datenbank: byte-treuer `FakeRedis`, die echte Abfolge (59/61/179/233 s), gestellte Uhr |
| `test_s1_entprellen_dispatch.py` | dieselbe Abfolge durch `_dispatch_downlinks_per_zone`: zwei Zonen je Zimmer, genau ein Befehl je Gerät, der letzte Wunsch im Fenster geht hinaus |
| `test_engine_waechter.py` | 8 pure Entscheidungen + 6 gegen Postgres mit den Zeitachsen von 104 und 310 |
| `test_engine_waechter_task.py` | Episode, Bremse, Entwarnung, fehlende Adresse — mit zwei Mutationsproben |

**Rot vor dem Fix, geprüft und nicht behauptet.** Mit
`git checkout origin/develop -- src/heizung/services/entprellen.py`:
**6 Fehlschläge**, darunter
`Urteil(senden=False, grund='entprellt_gesammelt fenster=60s', alter_s=0)`
— wortgleich mit dem Produktions-Trace. Danach grün.

Am Melder selbst zwei Mutationsproben: Episoden-Schutz entfernt →
`test_der_zweite_lauf_schreibt_keine_zweite_zeile` rot; Entwarnung
gestrichen → `test_die_entwarnung_kommt_und_zwar_einmal` rot.

## Abfragen für den Betreiber

| Datei | Frage |
|---|---|
| `docs/sql/2026-12-10-engine-stille-verlauf.sql` | Befehle je Tag Engine gegen Mensch, Anteil `entprellt` je Tag, seit 20.11. |
| `docs/sql/2026-12-10-ventil-offen-trotz-warm.sql` | hausweit Ventil ≥ 90 % bei Ist > Soll + 3 K; für 103 Bad die Motor-Rohwerte |
| `docs/sql/2026-12-10-geraete-soll-abweichung.sql` | Block 3 schliesst jetzt nur messende Geräte aus |

**Zum Betriebsmodus von 103 Bad:** er steht in **keinem** Uplink. Die
Hersteller-Doku nennt ihn als Antwort auf einen `0x18`-Downlink, und das
ist ein Funkbefehl — nicht gesendet. `motorRange`/`motorPosition` sind
dagegen **doch** zu bekommen: nicht als Spalte, aber in `raw_payload`
(base64), und die neue Abfrage rechnet sie aus den Bytes 4 bis 6 heraus.

## Was nach dem Ausrollen erwartet wird

* **nach 1 h:** Block 3 geht von 69 Geräten deutlich zurück, aber nicht
  auf null — Class A verteilt die Befehle auf die Uplink-Zeitpunkte, und
  ein Gerät, das halbstündlich meldet, ist noch nicht dran gewesen. Die
  Kachel „Engine sendet nicht" fällt von rot auf grün, sobald der erste
  Engine-Befehl draußen ist, und die Entwarnungs-Mail kommt.
* **nach 3 h:** nahe null. Was bleibt, hat eine **andere** Ursache —
  Geräte, die den Sollwert nicht übernehmen (`abgleich_erschoepft_seit`
  gesetzt, Kachel „Gerät nimmt den Sollwert nicht an"), und Zimmer 103
  Bad, dessen Ventil mit dem Sollwert nichts zu tun hat.
* **Temperaturen folgen langsamer als Befehle.** Ein Zimmer, das zwölf
  Tage überheizt war, braucht Stunden; der Befund in Block 3 ist der
  Sollwert-Abstand, nicht die Temperatur.

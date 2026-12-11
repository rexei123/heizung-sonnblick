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

## Nachtrag 11.12.2026 — der Vertrag, nicht die eine Zeile

Auf Anordnung des Betreibers (Zusatzauftrag zu #469) wurden **alle**
Redis-Lesestellen im Backend durchgegangen und die Ursache **zentral**
behoben, statt an der einen Fundstelle.

### Alle Lesestellen, Stand 11.12.2026

Gesucht wurde nicht nach Methodennamen, sondern am Client: es gibt
genau eine Fabrik (`redis_client.get_redis_client`), und jede Lesestelle
muss durch sie. 23 Aufrufe in 10 Modulen.

| Datei:Zeile | Befehl | Rückgabe wird … | betroffen |
|---|---|---|---|
| `services/entprellen.py:137` | `hgetall` | als Wortschatz nach `seit`/`wert` befragt | **ja — der Vorfall** |
| `tasks/health_tasks.py:90` | `get` | `cast(bytes \| None)` + `.decode("utf-8")` | **ja — wäre am Vertrag gebrochen** |
| `services/engine_abgleich.py:147` | `get` | durch `_zu_int` (deutete `bytes` **und** `str`) | nein, aber eigener Normalisierer |
| `services/resync_flag.py:153` | `getdel` | durch `_als_grund` (`isinstance(bytes)`-Zweig) | nein, aber eigener Normalisierer |
| `services/engine_abgleich.py:201` | `incr` | durch `_zu_int` | nein (`int`) |
| `services/deploy_lock.py:126` | `ttl` | `isinstance(ttl, int) and ttl >= 0` | nein (`int`) |
| `services/provision_lauf.py:91` | `exists` | `== 1` | nein (`int`) |
| `services/alert_throttle.py:127` | `set(nx=True)` | als Wahrheitswert | nein (`True`/`None`) |
| `services/engine_lock.py:50` | `set(nx=True)` | als Wahrheitswert | nein |
| `services/engine_abgleich.py:175` | `set(nx=True)` | `bool(...)` | nein |
| `services/provision_lauf.py:72` | `set(nx=True)` | als Wahrheitswert | nein |
| `services/relais_abfrage.py:80` | `set(nx=True)` | als Wahrheitswert | nein |
| `services/deploy_lock.py:79,96` · `resync_flag.py:124` | `set` | verworfen | nein |
| `services/mqtt_subscriber.py:439-443` | `pipeline`+`incr`+`expire` | `execute()` verworfen | nein |
| `alert_throttle.py:146` · `deploy_lock.py:112` · `engine_abgleich.py:229` · `entprellen.py:187` · `provision_lauf.py:108` | `delete` | verworfen | nein |
| `engine_abgleich.py:202` · `entprellen.py:203` | `expire` | verworfen | nein |

**`mget`, `smembers`, `lrange`, `scan`, `keys`, `hget`, `hkeys`,
`hvals`, `sismember`, `zrange`, `lpop`, `rpop`, `spop`, `getset` und
`pubsub` kommen im Backend nicht vor** — geprüft über `src/` am
11.12.2026, keine Fundstelle. Das ist Teil des Befunds und nicht
ausgelassen: der Vertrag muss nur für die Befehle gelten, die es gibt,
und für künftige steht die Regel im Modulkopf.

### Behoben, und zwar an einer Stelle

`services/redis_client.py` trägt jetzt den Vertrag:
`DECODE_RESPONSES = True`, an `redis.from_url` durchgereicht — Antworten
sind `str`, nie `bytes`. Dazu zwei gemeinsame Umwandler:

* `zu_int(wert, standard=0)` ersetzt `engine_abgleich._zu_int` **und**
  `entprellen._zu_int`. Zweimal derselbe Umwandler mit zwei eigenen
  Fassungen war selbst ein Teil des Problems (§5.53).
* `zu_wortschatz(wert)` für `hgetall`. **Das ist kein zweiter Vertrag**,
  sondern der Stub-Ärger aus §5.80: redis-py sagt
  `Awaitable[dict] | dict`, mypy kann daran kein `.get` lesen. Der
  Unterschied zur alten Zusicherung ist eine Zeile Arbeit — die
  Funktion **sieht hin** (`isinstance`) statt zu behaupten.

Entfernt: `entprellen._lies`, `entprellen._zu_int`,
`engine_abgleich._zu_int`, der `isinstance(bytes)`-Zweig in
`resync_flag._als_grund` und beide Täuschungen — `cast("dict[str, str]",
client.hgetall(...))` war schon in #469 weg, `cast(bytes | None,
client.get(...))` in `health_tasks` ist es jetzt. Die zweite war der
gefährlichere Fall: sie war **richtig**, solange der Client nicht
entschlüsselte, und wäre mit dem Vertrag ein `AttributeError` geworden,
weil `str` kein `decode` hat.

### Was damit anders ist als in #469

Der Fix in #469 hat die Lesestelle reparariert und im Docstring
begründet, warum er **nicht** zentral eingreift — §0 S6, weil ein
Vertrag am Client sechs Module gleichzeitig umstellt. Diese Begründung
ist vom Betreiber verworfen worden, und das war richtig: sechs Module
mit sechs eigenen Annahmen **sind** der Fehler, nicht seine
Vermeidung. Der Docstring, der das Gegenteil behauptete, ist mit
derselben Änderung weg — ein überholter Vermerk wird als Befund
gelesen (§5.77).

### Die Attrappe antwortet jetzt wie die Produktion

`tests/redis_doppelgaenger.py` ist der gemeinsame Doppelgaenger auf
Basis von `fakeredis` (neu in den Dev-Abhängigkeiten). Er nimmt
`decode_responses` aus `redis_client.DECODE_RESPONSES` und bietet
**keinen** eigenen Schalter: wer ihn freundlicher stellen will, dreht
den Vertrag und damit die Produktion mit. Ein `decode_responses`-Argument
wird verworfen, und ein Test hält das fest.

Umgestellt sind die drei Dateien, die das Entprellen prüfen — also die,
an denen der Fehler vorbeigelaufen ist: `test_sprint25_entprellen.py`,
`test_s1_entprellen_sperrt_dauerhaft.py`,
`test_s1_entprellen_dispatch.py`. Ihre Eigenbauten sind gelöscht.

`tests/test_redis_vertrag.py` ist die neue Stelle, an der der Vertrag
hängt. Der wichtigste Test dort ist nicht die Zusicherung über den
Client, sondern der **Vergleich**: derselbe Fragebogen
(`get`, `getdel`, `hgetall`, `incr`, `ttl`, `exists`, dazu die Fälle
„Schlüssel fehlt" und „zweimal `getdel`") geht an den Doppelgaenger und
an ein **echtes** Redis, und die Antworten müssen gleich sein — Typ
**und** Wert. Genau diese Prüfung hat dem Eigenbau gefehlt: niemand hat
ihn je gegen das Original gehalten. In CI läuft der Dienst
`redis:7-alpine` ohnehin; lokal überspringt der Test, wenn kein Server
erreichbar ist. **Lokal geprüft** am 11.12.2026 gegen `redis:7-alpine`
auf Port 6380 — gleiche Antworten, einschließlich des
`str`-Schlüssels in `hgetall`.

### Mutationsproben

| Probe | Erwartung | Ergebnis |
|---|---|---|
| `DECODE_RESPONSES = False` | der Vertragstest muss fallen | **6 Tests rot** in 3 Dateien, darunter `test_der_echte_client_entschluesselt` und der Vergleich mit dem echten Redis |
| `DECODE_RESPONSES = False` **plus** `entprellen.py` von `origin/develop` | der Vorfall muss wieder da sein | **7 Tests rot**, genau die Reproduktion |
| `entprellen.py` von `origin/develop`, Vertrag **an** | der Vertrag allein muss reichen | **8 Tests grün** — der unverbesserte Code funktioniert, weil der Client entschlüsselt |

Die dritte ist die Antwort auf die Frage, ob der zentrale Eingriff der
richtige war: **ja.** Er hätte den Vorfall ohne den Fix an der
Lesestelle verhindert.


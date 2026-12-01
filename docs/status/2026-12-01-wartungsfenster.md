# 01.12.2026 — Wartungsfenster: Neustart, Docker, `event_log` verdichten, Tailscale weg

**Migration dabei:** ja, `0043_event_log_policy` — additiv (keine
Spalte, keine Zeile; sie legt eine Verdichtungs-Policy an).

**Stand:** Der Termin ist **gelaufen**, 06:40–07:27 Ortszeit, nach der
Laufliste aus RUNBOOK §10bi. Was in diesem PR steht, ist die Nachlese:
zwei Fehler, die der Termin gezeigt hat, und die Policy, die der
Handgriff aus Schritt 3 jetzt nicht mehr jedes Mal braucht.

## 1. Was gelaufen ist (Protokoll des Betreibers)

| Schritt | Ergebnis |
|---|---|
| Server-Neustart | Kernel **6.8.0-151**, Stack vollständig zurück |
| Docker-Update | `docker-ce` **29.4.0 → 29.10.1**, `containerd.io` **2.2.3 → 2.4.2**, die sechs Pakete danach wieder `hold` |
| `event_log` verdichten | **28 Chunks** verdichtet, Platte **25 → 35 GB frei**, Zeilenzahl unverändert |
| Tailscale stilllegen | Snap entfernt, UFW-Regeln **5 und 11** gelöscht |

Kein Montage- oder Eingangstest lief; die Heizsteuerung war während der
Container-Neustarts unter der Grenze aus §10bc (Relais-Timer), kein
Panel ist ausgefallen.

**Das Wieder-Halten der sechs Docker-Pakete ist eine
Terminverschiebung, keine Lösung.** Gehaltene Pakete bekommen keine
Sicherheitsaktualisierung; der Grund für den Halt ist, dass `docker-ce`
und `containerd.io` beim Einspielen ihren Dienst neu starten und damit
alle Container inklusive Mosquitto. Nächste Prüfung im quartalsweisen
Durchgang (§10bg).

## 2. Befund 1 — der Deploy-Timer kommt nach dem Neustart wieder

Der Timer war vor dem Termin angehalten. Der Termin enthielt einen
Server-Neustart, und `heizung-deploy-pull.timer` ist `enabled`: nach dem
Hochfahren lief er wieder. **Um 07:21 hat er alle Container neu erstellt
und die Verdichtung bei Chunk `_hyper_2_218` abgebrochen.**

Verloren ging dabei nichts — jeder Chunk ist in
`event_log_verdichten` eine eigene Transaktion, und ein zweiter Aufruf
setzt auf. Teuer war die Zuordnung: ein Lauf bricht ab, und der Grund
steht in einem anderen Protokoll.

**Der Fehler lag in der Laufliste, nicht in der Ausführung.** §10bi
nannte den Timer überhaupt nicht — die Schlussprüfung erwartet ihn mit
einer nächsten Fälligkeit, ein Anhalten stand nirgends. Korrigiert in
diesem PR:

* **0e** hält ihn an, mit dem Grund und mit diesem Befund;
* 0e ist **nach jedem Neustart im Fenster zu wiederholen** —
  `systemctl stop` hält eine Unit bis zum Neustart an, nicht darüber
  hinaus;
* vor Schritt 3 wird **geprüft** (`systemctl is-active`), nicht
  erinnert;
* Schritt 4 startet ihn wieder, und zwar als **ersten** Befehl. Ein
  Timer, der ausbleibt, meldet sich nicht (§5.7).

## 3. Befund 2 — `0.0 MB` in jeder Zeile

Der Trockenlauf und der echte Lauf haben für **jeden** Chunk `0.0 MB`
gemeldet, obwohl in 28 Chunks zehn Gigabyte lagen
(`chunks_detailed_size`). Dass der Handgriff gewirkt hat, war nur an
`df` zu sehen.

**Die Ursache ist eine Signatur.** `chunks_detailed_size` nimmt eine
**Hypertable** und gibt eine Zeile je Chunk zurück. Das Werkzeug rief
sie mit einem **Chunk** auf; sie gibt dann keine Zeile zurück und
**keinen Fehler**, die Summe daneben wurde `NULL`, und das `coalesce`
machte eine Null daraus. Nachgestellt am 01.12.2026 gegen
`timescale/timescaledb:latest-pg16` (TimescaleDB 2.26.3, dieselbe
Version wie auf dem Server).

**Warum kein Test das gemerkt hat**, und das ist der eigentliche Punkt
(neue Lesson §5.94): Die Testdatei hatte zehn Zusicherungen gegen echtes
TimescaleDB — §5.50 war befolgt. Geprüft war, was das Werkzeug
**entscheidet**. Die Größe steuert keinen Zweig im Programm; sie wird nur
gedruckt. Der Betreiber liest aber genau sie.

Zwei Zusicherungen sind dazugekommen, und die zweite hält
`chunks_detailed_size` gegen `pg_total_relation_size`: der kürzere Weg
zeigt nach der Verdichtung 24 kB gegen 368 kB, also einen Gewinn von 99
Prozent, den es nicht gibt. Ein `> 0` allein hätte den nächsten Fehler
durchgelassen.

## 4. Die Policy (Sammelauftrag 3, Punkt 4)

Migration `0043` setzt die Verdichtungs-Eigenschaften und legt einen
Auftrag an: täglich geprüft, fällig ist, was vor mehr als **14 Tagen**
endete — dieselbe Grenze wie im Werkzeug. Beschreibung, Prüfung,
Anhalten und Entfernen: **RUNBOOK §10bm**.

**Beim Einspielen wird nichts verdichtet**, und das war die Bedingung des
Betreibers an diesen PR. `add_compression_policy` schreibt eine Zeile in
den Auftragskatalog, nicht mehr.
`backend/tests/test_event_log_policy.py` belegt es an einer **eigenen**
Hypertable mit Chunks jenseits der Grenze: nach den Anweisungen der
Migration steht der Auftrag mit einem Start in der Zukunft,
`total_runs = 0`, und kein Chunk ist verdichtet.

**Der erste Lauf liegt in der nächsten Nacht um 03:00 Ortszeit**,
gerechnet ab dem Zeitpunkt der Migration. Er ist der einzige, der mehr
als einen Chunk anfassen kann — nämlich wenn ein Rückstand offen ist, wie
der abgebrochene Lauf von 07:21. Deshalb nachts und nicht am Vormittag.

## 5. Tailscale ist entfernt — zwei Vermerke waren danach falsch

Mit dem Snap und der UFW-Regel ist der **zweite Netzweg** auf die
Maschine weg: Zugang ist die öffentliche IP, Notzugang die
Hetzner-Konsole — die damit nicht mehr der dritte Weg ist, sondern der
zweite. `CLAUDE.md` §4 behauptete nach dem Termin weiter, der Dienst
laufe als Snap und die UFW-Regel ließe sich „in einer Minute wieder
wirksam" machen. Beides ist in diesem PR nachgezogen (§5.77: ein
überholter Vermerk wird gelesen wie ein Befund).

Die Lesson aus dem 10.11.2026 bleibt stehen, weil sie keine Aussage über
den heutigen Zustand ist, sondern über das Werkzeug:
`systemctl is-active tailscaled` antwortete `inactive`, weil es diese
Unit nicht gab — nicht, weil der Dienst stand (§5.68).

## 6. Was offen bleibt

* **48-h-Kontrolle Sendeleistung** (§10bl Schritt 4.4): Fenster
  „nachher" ab **01.12. 07:27** bis **03.12. 07:27**. Die Minuten des
  Fensters zählen in diesem Vergleich als Paketverlust — deshalb beginnt
  es nach dem Termin und nicht beim Rollout um 10:00 des Vortags.
* **Port 1883 von außen** — braucht die externe IT (#385).
* **Der Rest der Verdichtung**: ob nach dem Abbruch von 07:21 noch
  offene Chunks liegen, sagt der Trockenlauf. Findet er welche, nimmt sie
  der erste Lauf der Policy mit.

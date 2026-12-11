# Claude-Kontext Heizungssteuerung Hotel Sonnblick

Dieses File wird automatisch geladen. Lies es **vor jeder Aktion** im Repo.

## 0. Stabilitätsregeln (oberste Priorität)

Dieses System steuert Heizungen im produktiven Hotelbetrieb.
Instabilität ist nicht akzeptabel. Stabilität schlägt Sprint-
Tempo, Feature-Vollständigkeit, Eleganz und Backlog-Sauberkeit.

### Operative Regeln

- **S1 — Keine Verschiebung scharfer Mängel:** Bekannte Race-
  Conditions, Doku-Drifts oder TODO-Kommentare in der Steuer-
  logik werden gefixt, sobald sie scharf werden — auch wenn
  das einen laufenden Sprint unterbricht. Kein "Hotfix danach"
  wenn der Mangel mit dem aktuellen Sprint produktiv aktiv
  wird.

- **S2 — Determinismus und Idempotenz:** Jede Steuer-
  entscheidung muss deterministisch sein. Mehrfach getriggerte
  Code-Pfade müssen identisch reagieren. Locks, SETNX,
  Idempotenz-Checks sind Pflicht, nicht Optimierung.

- **S3 — Auditierbarkeit:** Jede Setpoint-Änderung wird im
  Engine-Trace geloggt, mit Layer, Reason, Detail, Zeitstempel.
  Keine schnellen Pfade am Trace vorbei. Auch Hotfixes loggen.

- **S4 — Hardware-Schutz:** Keine doppelten Downlinks. Keine
  widersprüchlichen Setpoints in der ChirpStack-Queue. Keine
  Befehle ohne Bestätigungs-Strategie. Battery-Cost und
  Motor-Aktivität sind real.

- **S5 — Defensive bei externen Quellen:** PMS, IoT-Devices,
  Netzwerk dürfen keine Falschzustände erzeugen. Letzter
  bekannter guter Stand mit Zeitstempel schlägt jede Annahme.

- **S6 — Komplexität trägt Beweislast:** Wer ein Feature, eine
  Konfiguration oder einen Spezialpfad einbauen will, muss
  begründen, warum die einfachere Variante nicht reicht. Im
  Zweifel: einfacher.

### Eskalations-Regel

Wenn ein Sprint-Plan, Brief, Pull-Request oder Live-Deploy
gegen S1-S6 verstoßen würde: Strategie-Chat-Stop. Keine Merge-
Entscheidung ohne explizite Freigabe. Auch wenn der Sprint
dadurch länger dauert.

### Was diese Regeln NICHT sind

- Kein Vorwand, Sprints unkontrolliert auszudehnen — die Regeln
  greifen bei konkreten Stabilitätsrisiken, nicht bei "könnte
  man theoretisch schöner machen".
- Kein Schutz vor Bugs in neuem Code — neue Bugs werden gefixt
  wie immer. Die Regeln greifen bei strukturellen Risiken in
  der Steuerlogik.
- Kein Argument gegen YAGNI — S6 ist explizit pro Einfachheit.
  Stabilität bedeutet "wenig, robust", nicht "viel,
  abgesichert".

Querverweise:
- ADR AE-41 (Stabilitätsregeln + Autonomie-Default)
- §0.1 Autonomie-Default für Claude Code
- §5.20 Aspirative Code-Kommentare als Doku-Drift-Risiko
  (konkreter Fall, der zu S1 geführt hat)

## 0.1 Autonomie-Default für Claude Code

Claude Code arbeitet Sprint-Briefe autonom ab und stoppt nur
bei substantiellen Entscheidungen. Stop-Points werden nicht
inflationär gesetzt — der Hotelier prüft an wenigen, klaren
Punkten, nicht bei jedem Code-Edit.

### Pflicht-Stops (immer)

Claude Code stoppt und wartet auf Freigabe bei:

1. Abweichung vom Sprint-Brief (Pfad, Signatur, Migration-
   Nummer, Datenmodell-Erweiterung außerhalb des Plans)
2. Phase-0-Quellcheck-Befund mit Auswirkung auf andere Tasks
3. Race-Condition, Doku-Drift, TODO-Kommentar in Steuerlogik
   entdeckt (S1-Verstoß-Kandidat)
4. Test-Failure, der nicht durch das aktuelle Task entstanden
   ist
5. Mypy/Ruff/ESLint-Errors in fremden Dateien
6. Vor Pull-Request-Erstellung
7. Vor Tag-Vergabe
8. Vor Live-Deploy auf heizung-test oder heizung-main
9. S1-S6-Verstoß-Verdacht (siehe §0)
10. **Vor jedem Merge nach `develop`: fragen, ob gerade ein
    Montage- oder Eingangstest läuft** (siehe §0.3)

### §0.3 — Ein Merge nach develop ist ein Deploy auf heizung-test

Der Timer auf heizung-test zieht `origin/develop` und das gleitende
`develop`-Image alle fünf Minuten und ruft danach
`docker compose up -d`. Das rekreiert den api-Container, sobald das
Image neu ist.

**Folge:** Ein Batch-Eingangstest, der über
`docker compose exec` im Container läuft, stirbt dabei mitten im
Lauf — und zwar in dem Moment, in dem Downlinks in der
ChirpStack-Queue stehen, auf deren Bestätigung der Test wartet. Die
Geräte bekommen den Setpoint, der Lauf weiß es nicht mehr.

Was dabei **nicht** verloren geht: die bereits beurteilten Geräte.
`_finalize_device` schreibt und committet seit Sprint 19 (T6) je
Gerät, `--resume` setzt also korrekt auf. Verloren ist genau das
Gerät, das gerade in der Bestätigungs-Kette hing — es hat Downlinks
bekommen, aber kein Urteil, und der Resume-Lauf schickt sie
**erneut**. Das ist der S4-Punkt: nicht der Merge ist das Risiko,
sondern doppelte Befehle an ein Gerät, dessen erste Runde niemand
mehr zuordnen kann.

**Regel, ab 30.09.2026:** Vor jedem Merge nach `develop` wird
gefragt, ob ein Montage- oder Eingangstest offen ist. Die Frage
gehört in dieselbe Nachricht wie die Bitte um Merge-Freigabe, damit
sie nicht als Formalie durchgeht. Bei `main` gilt sie ohnehin
(Pflicht-Stop 8).

**Nachtrag vom selben Tag — das technische Gate steht.** Hier stand
zunächst, ein Timer, der einen laufenden Eingangstest erkennt und
den Pull aufschiebt, „wäre die belastbare Lösung", und die Frage sei
die Zwischenlösung. Das Gate ist inzwischen gebaut (Sprint 20a):
`services/deploy_lock.py` setzt einen Redis-Key mit TTL, und
`deploy-pull.sh` überspringt seinen ganzen Lauf, solange er steht.

**Die Frage bleibt trotzdem Pflicht**, und zwar nicht aus
Gewohnheit, sondern weil das Gate drei Lücken hat:

1. Es schützt nur, wenn die Sperre wirklich gesetzt wurde — also
   wenn der Lauf über die CLI kam. Ist Redis nicht erreichbar,
   bricht der Test ab (es gibt bewusst keinen Schalter dagegen) —
   aber dann kann auch der Timer den Key nicht abfragen und fährt
   fort. Wer in diesem Zustand am Gerät arbeitet, ist ungeschützt.
2. Es greift nur am Timer. Ein von Hand getipptes
   `docker compose up -d` geht daran vorbei (§5.78 ist die
   Schwesterlesson: die Gefahr liegt bei den Befehlen, die jemand
   selbst eingibt).
3. Es weiß nichts von anderen langlaufenden Handgriffen am Gerät —
   einem Downlink-Versuch aus RUNBOOK §10e etwa, oder einem
   Montage-Gang, bei dem gerade jemand an der Wand steht.

Ein Gate ersetzt also die Frage nicht, es fängt den Fall ab, in dem
sie vergessen wurde. Beides zusammen ist der Schutz; keines allein.

Anlass war der Merge von Sprint 20 / PR A am 30.09.2026, bei dem die
Frage zum ersten Mal gestellt wurde (Antwort: kein Lauf offen).

### Merge-Fenster ab 18.10.2026

**Merges nach `develop` nur werktags zwischen 10 und 12 Uhr. Doku-PRs
werden gebündelt. Ausnahme: Hotfix, mit Begründung im PR-Text.**

**Vorverlegt am 15.10.2026 vom 01.11. auf den 18.10.** Die erste Anreise
ist Sonntag, 18.10.2026; der Kessel läuft seit dem 15.10. Das Datum hing
nie am Kalender, sondern an der Frage, ob im Haus Gäste sind, wenn ein
Deploy etwas bricht — und die ist ab dem 18.10. mit ja zu beantworten.

**Für dieses eine Wochenende gilt zusätzlich:** bis Freitagabend
(16.10.) sind alle offenen PRs gemergt, Abnahme ist Samstag 17.10.
(RUNBOOK §10aa), danach **nur noch Hotfixes**. Kein neues Feature bis
nach dem ersten Gäste-Wochenende — Entscheidung des Hoteliers vom
15.10.2026.

Der Grund ist eine Eigenschaft, die mit H-6 dazukam: jeder Commit trägt
einen eigenen Image-Tag, und Compose entscheidet über einen Neustart auch
anhand der **Image-Referenz**, nicht nur anhand des Digests (AE-77 §1,
Korrektur vom 09.10.2026). **Jeder Merge startet damit `api`, `web`,
`celery_worker` und `celery_beat` neu** — auch ein reiner Doku-Merge, der
am Programm nichts ändert.

Einzeln sind das Sekunden. Entscheidend ist nicht die Dauer, sondern der
**Zeitpunkt**: ein Deploy um 22 Uhr, der etwas bricht, wird am nächsten
Morgen entdeckt. Zwischen 10 und 12 sind die Zimmer am leersten (Abreise
bis 11:00, Anreise ab 14:00), und es bleibt ein Arbeitstag für einen Fix
oder den Rückfall nach RUNBOOK §10u — mit jemandem am Rechner.

Ein Doku-PR kostet denselben Neustart wie ein Code-PR und bringt dafür
keine Änderung am Programm. Mehrere einzeln zu mergen ist deshalb mehrfach
derselbe Preis für keinen Nutzen.

Die Regel ist die Antwort auf eine **behebbare** Eigenschaft: referenziert
die Compose-Datei die Images per Digest statt per Tag (AE-77 Offen,
Variante 1, Backlog nach dem ersten Gäste-Wochenende), startet ein
Doku-Merge nichts mehr neu, und die Regel schrumpft auf das, was ohnehin
gilt. Wer sie liest,
prüft also zuerst, ob sie noch nötig ist (§5.77).

**Sie ersetzt nichts.** Die Frage nach einem laufenden Montage- oder
Eingangstest bleibt Pflicht, und die Deploy-Sperre greift unverändert. Ein
Montagegang um 10:30 ist ein Grund zu warten, auch wenn das Fenster offen
ist.

**Querverweise:** §5.78 (`docker compose` ohne `-f` auf dem
Server — dieselbe Familie: ein Eingriff, dessen Nebenwirkung man
nicht sieht, und gleichzeitig Lücke 2 des Gates), §0 S4
(Hardware-Schutz, keine doppelten Downlinks), §5.76 (Wirkung
überwachen statt Mechanik — der übersprungene Lauf pingt deshalb
mit Grund, statt zu schweigen), §5.83 (die Zusicherung, deren Korrektur
das Merge-Fenster nötig gemacht hat), RUNBOOK §10h.4 (Laufzeit des
Eingangstests: 1-3 h — so lange ist das Fenster), RUNBOOK §10p
(Sperre im Betrieb: prüfen, lesen, notfalls löschen), RUNBOOK §10v
(das Merge-Fenster mit Begründung, für den Hotelier).

### Auto-Continue (autonom)

- Code-Edits, die dem Brief 1:1 entsprechen
- Test-Erstellung gemäß Brief
- ruff/mypy/pytest/eslint/next build-Runs
- Doku-Updates gemäß Brief
- Routine-Bash-Commands (git status/diff/add, ls, cd, find,
  grep)
- Datei-Reads

### Berichts-Format

- **Auto-Continue:** Eine Zeile pro Task am Ende ("T1 done,
  alle Checks grün, Diff in Branch")
- **Pflicht-Stop:** Voller Bericht mit Diff, Befund, Optionen,
  Empfehlung
- **Sprint-Ende:** Sammelbericht mit allen Diffs, Test-Outputs,
  PR-Vorschlag, Tag-Vorschlag

### Eskalation bei Unsicherheit

Wenn unklar ist, ob ein Befund unter Pflicht-Stop fällt:
**immer stoppen.** Falsch-Positiv ist günstiger als
Falsch-Negativ. Stabilität schlägt Geschwindigkeit (S1+S2).

### Sprint-spezifische Stufen

Der Default ist Stufe 2. Der Sprint-Brief kann eine andere
Stufe explizit setzen:

- **Stufe 1** (volle Stop-Points): Engine-Logik mit
  Concurrency, neue Architektur-Schichten, Hardware-
  Befehlspfade
- **Stufe 2** (Default): Standard-Sprints
- **Stufe 3** (volle Autonomie): reine Markdown-Doku,
  Dependency-Bumps, Lint-Fixes ohne Logik-Änderung

Begründung der Stufe steht im Sprint-Brief, nicht im
Strategie-Chat.

## §0.2 — Source-of-Truth-Hierarchie nach Strategie-Refresh 2026-05-15

Bei Konflikt zwischen Dokumenten gilt diese Reihenfolge (oben schlägt
unten):

1. `docs/STRATEGIE-REFRESH-2026-05-15.md` (neuestes Strategie-Update,
   Phasen-Logik)
2. `docs/ARCHITEKTUR-REFRESH-2026-05-07.md` (Architektur-Master; §7
   Sprint-Plan-Adaption ist durch 1. überholt)
3. `docs/SPRINT-PLAN.md`
4. `STATUS.md` (für laufenden Stand)
5. `CLAUDE.md` (für Stabilitätsregeln + Lessons)
6. `docs/ARCHITEKTUR-ENTSCHEIDUNGEN.md`
7. `docs/STRATEGIE.md`
8. `docs/RUNBOOK.md`
9. `docs/WORKFLOW.md`
10. `Design-Strategie-2_0_1.docx`

Alles in `docs/features/` mit Datum vor 2026-05-07 ist historisch —
gilt nicht mehr für Pläne, gilt für Lessons.

**Trigger-Phrase pro Session** (siehe `docs/SESSION-START.md`):

> „Architektur-Refresh aktiv ab 2026-05-07. Lies `docs/SESSION-START.md`
> und bestätige."

Vor jeder Code-Änderung: Pflicht-Pre-Read aus SESSION-START.md →
Claude-Code-Rolle abarbeiten.

## 1. Identität & Stand

- **Projekt:** Heizungssteuerung für Hotel Sonnblick (Mandatar: hotelsonnblick@gmail.com)
- **Repo:** https://github.com/rexei123/heizung-sonnblick (public)
- **Lokales Working Copy:** `C:\Users\User\dev\heizung-sonnblick`
- **Aktueller Sprint:** **Sprint 9.10c abgeschlossen** (Vicki-Codec-Decoder-Fix: Cmd-Byte-Routing statt fPort-Routing). Sprint 9.11 Live-Test #2 in Vorbereitung.
- **Letzter Tag:** `v0.1.9-rc3-window-detection` (Sprint 9.10). Sprint 9.10c-Tag-Frage offen (Strategie-Chat).
- **Produktivumgebung:** `https://heizung.hoteltec.at` — **eine**, und sie
  ist der `develop`-Stand. Der Zweitname `heizung-test.hoteltec.at` wird seit
  dem Promote am 09.06.2026 **nicht bedient**: Caddy hält kein Zertifikat
  dafür, der TLS-Aufbau bricht ohne Zertifikat ab. Am 07.11.2026 aus der
  Liste genommen, nachdem er hier fünf Monate als zweite Umgebung stand
  (§5.77).

## 2. Pflicht-Lektüre vor Sprint-Arbeit

In dieser Reihenfolge:

0. CLAUDE.md §0 + §0.1 — Stabilitätsregeln und Autonomie-Default. Nicht überspringbar.
1. `CONTEXT.md` — Boot-Anker, aktueller Stand, nächster Schritt
2. `STATUS.md` — Gesamtstand, alle Sprints, aktuelle URLs, Tags. Die
   Einträge **ab 02.11.2026** liegen als eigene Dateien in
   `docs/status/` (`ls docs/status/` statt Index, siehe §3.5)
3. `docs/SPEC-FRAMEWORK.md` — verbindliche Code- und Doku-Regeln
4. `docs/WORKFLOW.md` — 5-Phasen-Feature-Flow mit User-Gates
5. `docs/RUNBOOK.md` — Operations, Rescue, UFW, GHCR-PAT, Domain
6. `docs/ARCHITEKTUR-ENTSCHEIDUNGEN.md` — ADR-Log

## 3. Goldene Regeln

1. **5-Phasen-Workflow:** Brief → Sprintplan → User-Gate → Execution → Tag. Keine Schritte überspringen.
2. **Branch-Naming:** `feat/sprintN-<slug>` für Features, `chore/<slug>` für Wartung, `fix/<slug>` für Bugs.
3. **Tag-Pattern:** `v0.<minor>.<sprint>-<slug>` (z. B. `v0.1.5-lorawan-foundation`).
4. **Commit-Trailer:** `Co-Authored-By: Claude` nur wenn explizit gewünscht. Bei Claude-Code-Commits: `Co-Authored-By: Claude` immer dranhängen.
5. **Doku-Pflicht:** Jeder Sprint hat einen Feature-Brief in
   `docs/features/YYYY-MM-DD-sprintN-<slug>.md`. Der Status-Eintrag ist
   **ab 02.11.2026 eine neue Datei** `docs/status/YYYY-MM-DD-<slug>.md`
   und wird **nicht** mehr an `STATUS.md` angehängt — zwei Branches
   kollidieren sonst am Dateiende, auch wenn sie inhaltlich nichts
   gemeinsam haben, und `git checkout --theirs` nimmt dabei die ganze
   Datei statt des strittigen Abschnitts (einmal fast passiert, §2cs bei
   #361). Begründung und Abgrenzung in `docs/status/README.md`. Der
   Altbestand §2a-§2cv bleibt in `STATUS.md`, es gibt **keinen Index**,
   und die **Kopfzeile** von `STATUS.md` bleibt dort und wird weiter im
   selben PR nachgezogen (§5.26) — sie darf kollidieren.
6. **Sprache:** Deutsch, Sie-Form, sachlich, maximal kurz, hohe Inhaltsdichte, keine Floskeln.
7. **Befehl-Markierung:** Jeden Befehl explizit als **PowerShell (lokal)**, **SSH (Server)** oder **Claude Code (im Repo)** kennzeichnen.
8. **Kritisches Denken:** Bei besseren Alternativen widersprechen. Nicht Ja-Sager sein.
9. **Kein Schreiben in main/develop direkt:** Branch-Protection ist aktiv, immer über PR.
10. **Migrations-Markierung (AE-77):** Jeder PR traegt die Zeile
    `Migration additiv: ja / nein / keine Migration`. Bei **nein** —
    `DROP COLUMN`, `RENAME`, nachtraegliches `NOT NULL`, Enum-Wert entfernt,
    Typ oder `CHECK` verengt — zusaetzlich eine Zeile im Docstring der
    Migration. Grund: ein Rueckfall per `PIN_SHA` (RUNBOOK §10u) ist nur
    ueber additive Migrationen zulaessig, und wer unter Druck zurueckrollt,
    muss das aus dem PR-Text sehen koennen. Eine `CHECK`-Bedingung zu
    **erweitern** ist additiv; sie zu **verengen** nicht.
11. **Claude-Code-Workflow:** Datei-Edits, Code-Änderungen und Tests laufen in Claude Code. Lokale git-Operationen (status, diff, add, commit) ebenfalls erlaubt in Claude Code. Branch-Wechsel und git push immer in PowerShell. Bei jedem schreibenden Schritt: Diff reviewen, dann freigeben. Cowork-Mount-Quirks aus §5.2 sind historisch, gelten nicht mehr.

12. **Fremde Prozesse bleiben unangetastet (ab 14.10.2026):** Prozesse, die
    nicht zu diesem Repo gehören, werden **nie** beendet — auch nicht, wenn sie
    hängen, Arbeitsspeicher fressen oder einen Port belegen, den dieses Projekt
    gerade braucht. Keine Ausnahme bei `taskkill`, `kill`, `Stop-Process`,
    `docker stop`. Stattdessen: **melden und fragen**, mit PID, Kommandozeile
    und Startzeit.

    Die Zugehörigkeit steht in der Kommandozeile bzw. im Arbeitsverzeichnis.
    Alles, was nicht unter `C:\Users\User\dev\heizung-sonnblick` liegt, ist
    fremd — insbesondere `C:\Users\User\hotelapp*` (eigene Projekte des
    Hoteliers, teils mit eigener laufender Claude-Sitzung).

    **Anlass:** Am 14.10.2026 habe ich während der Mutationsproben zu Sprint 22
    sieben hängende node-Prozesse beendet, die ich für meine eigenen hielt. Sie
    gehörten zu `C:\Users\User\hotelapp`. Der Auftrag lautete „laufende
    Playwright-/Node-Prozesse beenden", und ich habe ihn auf Prozesse
    angewandt, deren Herkunft ich **vorher gelesen hatte** — die
    Kommandozeilen standen im Diagnose-Output — und trotzdem nicht geprüft
    habe.

    **Der Fehler ist nicht das Beenden, sondern die Zuordnung.** Ein hängender
    Prozess sieht wie Müll aus, ganz gleich wem er gehört; die Frage „ist er
    meiner" lässt sich nur an der Kommandozeile beantworten und muss **vor**
    dem Befehl gestellt werden. Und sie ist nicht meine Frage: fremd heißt
    fragen, auch wenn die Antwort offensichtlich scheint.

    **Was gegen einen belegten Port stattdessen hilft:** einen anderen Port
    nehmen. Die Mutationsproben laufen seither mit eigenem `next build` auf
    Port 3123, statt sich um 3000 zu streiten — und das war ohnehin die bessere
    Lösung, weil `playwright.config.ts` lokal `reuseExistingServer: true` hat
    und ein geerbter Server den **alten** Build bedient (§5.55-Familie: ein
    grüner Lauf, der nichts geprüft hat).

13. **Handbuch wandert mit (ab 25.10.2026):** Jeder PR, der **Verhalten oder
    Oberfläche** ändert, passt den betroffenen Handbuch-Artikel in
    `frontend/content/handbuch` im **selben PR** an — samt `stand`-Datum. Die
    PR-Vorlage trägt dafür die Zeile `Handbuch: angepasst / nicht nötig,
    weil …`.

    **Warum im selben PR und nicht danach.** Ein Handbuch, das getrennt
    gepflegt wird, ist nach drei Sprints falsch — und dann schlimmer als
    keines, weil es wie ein Befund gelesen wird (§5.77 in Buchform). Die
    Artikel liegen deshalb als Markdown im Repo und nicht in einer Datenbank:
    wer das Verhalten ändert, hat die Beschreibung davon in derselben
    Änderung vor sich.

    **Was CI prüft** (`backend/tests/test_handbuch_spiegel.py`): jede Route
    der Seitenleiste hat einen Artikel, jeder Artikel hat `titel`,
    `kategorie` und ein gültiges `stand`-Datum, jeder Verweis zwischen
    Artikeln zeigt auf einen vorhandenen Artikel, und die Zuordnung in
    `lib/handbuch/routen.ts` stimmt in **beide** Richtungen. Was CI **nicht**
    prüfen kann, ist, ob der Text noch stimmt — dafür ist die PR-Zeile da.

    **Für eine neue Seite** gehören drei Dinge in den PR: der Artikel mit
    `route:` in den Kopfdaten, der Eintrag in `ROUTE_ZU_ARTIKEL`, und — wenn
    die Seite in die Seitenleiste kommt — der NAV-Eintrag. Fehlt eines,
    meldet der Spiegel-Test es; die richtige Antwort ist dann nicht, die
    Zuordnung nachzuziehen, sondern den Artikel zu schreiben.

    **Zahlen gehören nicht in den Text.** Sollwerte, Zeiten und Grenzen
    stehen als Marke `{{werte}}` im Artikel und werden beim Öffnen aus der
    Datenbank gelesen. Eine Zahl im Handbuch ist eine Aussage über den
    heutigen Stand und verfällt beim ersten Nachjustieren (§5.77). Dasselbe
    gilt für Schwellen, die pro Haus verstellbar sind.

## 3.11 — gh pr create IMMER mit --base develop

GitHub-Default für `gh pr create` ist `main`. Ohne explizites
`--base` landet jeder Feature-PR auf `main` statt `develop`.
Konsequenz: PR überspringt Test-Server-Gate, `build-images.yml`
triggert `:main`-Build, Branch-Modell `feature → develop → main`
ist gebrochen.

Pflicht: jeder `gh pr create`-Aufruf bekommt `--base develop`
explizit. Ausnahme nur bei Sync-PR `develop → main` (dort
`--base main` bewusst).

Bei Zweifel vor Push:

```bash
gh repo view --json defaultBranchRef -q .defaultBranchRef.name
```

Anlass: PR #116 (Sprint 9.11x) wurde irrtümlich auf `main` gemerged.
Frankenstein-`main` blieb durch `safe.directory`-Block auf
heizung-main ohne Live-Schaden, kostete aber 25 Min Aufräum-Zeit
(PR #117 Revert offen, PR #118 saubere v2 auf develop).

## 4. Operations-Highlights

- **SSH-Key:** `$HOME\.ssh\id_ed25519_heizung` (zwingend `-i ...`-Flag, Default-Key passt nicht)
- **Zugang zum Server:** `ssh -i $HOME\.ssh\id_ed25519_heizung root@157.90.17.150`
  — die **öffentliche IP**, Entscheidung des Betreibers vom 07.11.2026.
  Die Maschine heißt weiter `heizung-test` (ihr `hostname` sagt das), aber
  **über diesen Namen kommt man nicht mehr hin**: der Tailscale-Knoten ist
  **abgemeldet** („Logged out"), MagicDNS löst damit nichts auf. Wer
  `root@heizung-test` tippt, läuft in einen Zeitüberlauf — **nicht** in
  eine Fehlermeldung, die den Grund nennt.

  **Nachtrag vom 01.12.2026 — Tailscale ist entfernt.** Im
  Wartungsfenster vom 01.12.2026 (06:40–07:27) wurde das Snap mit
  `snap remove --purge tailscale` entfernt und die UFW-Regel auf
  `tailscale0` gelöscht. Es gibt damit **keinen zweiten Netzweg** mehr
  auf diese Maschine: der Zugang ist die öffentliche IP, der Notzugang
  die **Hetzner-Konsole** (unten) — und die ist seither nicht mehr der
  dritte Weg, sondern der zweite. Wer einen Befehl mit `tailscale`,
  `tailscale0` oder `snap.tailscale.tailscaled.service` liest, liest
  einen historischen Befund; RUNBOOK §10aw Block 2 beschreibt den Stand
  vom 10.11.2026 und ist damit erledigt
  (`docs/status/2026-12-01-wartungsfenster.md`).

  **Die Lesson dahinter bleibt** (§5.68). Bis zum 10.11.2026 stand hier,
  Tailscale sei „seit dem 17.10.2026 `inactive`, der Node-Key
  abgelaufen" — beides falsch. Entstanden war die Aussage aus
  `systemctl is-active tailscaled`: diese Unit gab es nicht, die Antwort
  `inactive` hieß „Unit unbekannt". Der Dienst lief als Snap, der Knoten
  war **abgemeldet** statt abgelaufen. Drei Zustände in drei Wochen, zwei
  Korrekturen im Nachhinein — wer hier etwas liest, prüft es gegen die
  Maschine, bevor er darauf aufsetzt (§5.77).
- **Notzugang, wenn SSH nicht mehr geht:** die **Web-Konsole bei Hetzner**
  (`https://console.hetzner.cloud` → Projekt → Server `heizung-test` →
  **Console**). Sie hängt am Hypervisor, nicht am Netzwerk-Stack des
  Servers — UFW, `sshd_config` und `fail2ban` sind dort **ohne Wirkung**.
  Anmeldung mit `root` und dem **Root-Passwort** (nicht dem Schlüssel;
  `PasswordAuthentication no` gilt nur für SSH). Geprüft am 10.11.2026:
  Passwort ist gesetzt (`passwd -S root` → `P`, 20.04.2026),
  `getty@tty1` ist `enabled`. **Die Voraussetzung ist nicht technisch:**
  das Passwort muss im Passwortspeicher liegen, sonst ist die Konsole im
  Notfall wertlos. Fehlt es, hilft nur Hetzner → Rescue → *Reset root
  password*, und das **startet die Maschine neu**. Einzelheiten und die
  Grenzen der Konsole: RUNBOOK, Kasten unter der H1.
- **Zweiter Server `heizung-main`** (`157.90.30.116`, CPX32): der **alte**
  Prod-Server, seit dem Promote am 09.06.2026 Rückfall-Reserve; die
  Stilllegung steht als C1 offen. In Tailscale seit etwa dem 18.10.2026
  `offline`. Befehle im RUNBOOK, die `root@heizung-main` nennen, sind damit
  **ohne geprüftes Ziel** — ob er über seine Public-IP erreichbar ist, habe
  ich nicht probiert, weil niemand danach gefragt hat. Wer ihn braucht,
  prüft es vorher (§5.68).
- **Container-Stack:** api, web, db (timescaledb), redis, caddy, mosquitto, chirpstack, chirpstack-postgres, chirpstack-gateway-bridge, celery_worker, celery_beat (plus Init-Sidecars `chirpstack-init`, `chirpstack-gateway-bridge-init`) — Compose-File: `infra/deploy/docker-compose.prod.yml` (zwingend `-f`)
- **Deploy:** GHCR Pull über systemd-Timer (5 Min), KEIN Push-Deploy
- **DNS:** Hetzner Online (konsoleH), NS `ns1.your-server.de`/`ns.second-ns.com`/`ns3.second-ns.de` — NICHT Hetzner Cloud DNS
- **UFW:** aktiv, Port 22/80/443 offen. **Die Regel für `tailscale0` ist
  am 01.12.2026 gelöscht**, zusammen mit dem Snap: ein zweiter Netzweg
  existiert nicht mehr.

  **Port 1883 entscheidet ufw nicht** (Korrektur vom 01.12.2026). Hier
  stand er in derselben Aufzählung, als wäre die ufw-Zeile der Datenweg
  des UG65. Er ist ein **veröffentlichter Container-Port**: Verkehr von
  außen läuft über `nat/PREROUTING` und **FORWARD**, also durch
  `DOCKER-USER`, nicht durch INPUT, wo die ufw-Regeln hängen. Belegt am
  07.11.2026 — eine Regel in `DOCKER-USER` hat die Anlage 31 Minuten
  stillgelegt, während ufw unverändert „ALLOW IN Anywhere" sagte
  (`docs/status/2026-11-07-vorfall-1883-sperre.md`). Wer auf 1883 darf,
  sagt **RUNBOOK §10bn** (`mqtt-firewall.sh zeigen`); dass eine Sperre
  dort die Anlage abschaltet, gilt unverändert.
- **SSH-Härtung** (gemessen 07.11.2026, `sshd -T`): `PasswordAuthentication
  no`, `KbdInteractiveAuthentication no`, `PermitRootLogin without-password`
  (also nur Schlüssel), `PermitEmptyPasswords no`, `MaxAuthTries 6`.
  `fail2ban` läuft, ein Jail `sshd`, 466 Sperren bisher.
- **PAT-Type:** Classic PAT (Fine-grained unterstützt GHCR nicht)

## 5. Lessons Learned (Pflicht-Lektuere, NICHT ueberspringen)

Diese Punkte sind harte Lehren aus echten Fehlern. Bei jedem Verstoss wiederholen sich Stunden-lange Hotfix-Spiralen.

### 5.1 Iteration vs. Reflexion

- EIN Thema -> EIN PR -> Merge -> Verifikation -> naechstes Thema. Niemals 2 Themen in einen PR. Niemals Folge-PR starten bevor der vorherige sauber durch ist.
- Wenn ein Befehl scheitert: STOP, NACHDENKEN, DIAGNOSE. Nicht reaktiv den naechsten Befehl geben. Wurzel-Ursache klaeren, dann gezielt einen Schritt.
- "Quick Fix" gibt es nicht. Jedes Item, das im Wartemodus zwischendrin "schnell mit reingenommen" wird, frisst 1+ Stunden.
- Im Pairing-/Wartemodus KEINE Architektur-Aenderungen. Nur fertige, getestete, klar abgegrenzte Items.

### 5.2 Cowork-Mount-Sandbox-Quirks (HISTORISCH — gilt nicht mehr seit Umstieg auf Claude Code)

Diese Lesson stammt aus der Cowork-Phase. Seit Umstieg auf Claude Code (Sprint 9.8c) nicht mehr relevant. Aufbewahrt als Wissensspeicher.

Der Cowork-Mount unter `/sessions/.../mnt/heizung-sonnblick/` ist NICHT 1:1 mit dem Windows-Repo synchron. Goldene Regel 10 (alte CLAUDE.md) ist eine Luege.

Tatsaechliches Verhalten:

- `Edit`/`Write`-Tool aus Sandbox kommt MEISTENS bei Windows an, aber NICHT immer. Neu erstellte Dateien werden mehrfach verschluckt. Bestehende Files werden meistens synced, aber manchmal mit eingestreuten Null-Bytes (binary diff statt text diff).
- Sandbox-`git`-Operationen (commit, branch) landen NICHT im Windows-Repo. Sandbox hat eigenen git-Layer.
- `.git/refs/heads/<subdir>/` im Cowork-Mount-FS hat Bugs: leere Sub-Directories werden als "existiert" gemeldet aber Schreiben schlaegt fehl. Branch-Naming `chore/<slug>` funktioniert nicht; Workaround: flacher Name wie `chore-<slug>`.
- `.git/config` und `.git/refs/heads/<branch>` haben oft Null-Byte-Pollution. Symptom: `fatal: bad config line` oder `bad signature 0x00000000`.

Konsequenz fuer Workflow:
1. Alle Datei-Edits via Sandbox `Edit`/`Write`.
2. SOFORT in PowerShell `git diff --stat <file>` verifizieren BEVOR weitere Schritte.
3. Wenn Diff `Bin <X> -> <Y> bytes` zeigt: Null-Byte-Cleanup noetig (PowerShell `Get-Content -Raw` + `-replace ` + `[System.IO.File]::WriteAllText` mit `UTF8Encoding $false`).
4. Branch + Commit + Push macht IMMER PowerShell, nie Sandbox-git.

### 5.3 PowerShell + Bash-Skripte: Encoding-Toedlich

- PS5 `Set-Content -Encoding UTF8` schreibt UTF-8 MIT BOM. Bash-Skripte mit BOM brechen mit `/bin/bash: not found`. PS7 waere OK, aber Standard-Win10/11 hat oft noch PS5.
- PS5 + Edit-Tool double-encoding erzeugt Mojibake.
- Sichere Pfade:
  - Bash-Skripte ASCII-only (keine Umlaute, keine em-dashes, keine Ellipsen)
  - Wenn Sonderzeichen noetig: `[System.IO.File]::WriteAllText((Resolve-Path X).Path, $content, (New-Object System.Text.UTF8Encoding $false))` statt Set-Content
  - Single-quote here-string `@'...'@` statt `@"..."@`, damit PowerShell keine `$VAR` expandiert (wichtig fuer Bash-Skripte mit `$VAR`)

### 5.4 CI + Image-Tagging muss man kennen BEVOR man Pinning-Logik baut

`build-images.yml` taggt mit dem GitHub-push-event-SHA (= Merge-Commit auf der Ziel-Branch). Eine Logik in `deploy-pull.sh`, die `IMAGE_TAG` aus `git log -- backend/...` ableitet, findet aber den Source-Branch-Commit. Bei `gh pr merge --merge` sind das verschiedene SHAs -> Tag-Mismatch -> Pull schlaegt fehl.

Konsequenz: SHA-Pinning (H-6) ist KEIN Quick-Fix. Erfordert sowohl `build-images.yml`-Anpassung (zusaetzlich Source-SHA taggen) als auch `deploy-pull`-Logik. Eigener Sprint, nicht im Pairing-Wartemodus.

### 5.5 PR-Workflow-Reihenfolge

Bei main-PR + Sync nach develop:
1. PR auf main pushen
2. CI durch (`gh pr checks <N> --watch`)
3. Merge (`gh pr merge <N> --merge --delete-branch --admin`)
4. Erst dann lokal `git checkout develop && git pull`
5. Sync-Branch erstellen, mergen, pushen
6. PR auf develop, CI, merge

Wenn Sync-PR vor dem main-Merge erstellt wird: `No commits between` Fehler.

### 5.6 Befehl-Trennung PowerShell vs. SSH

Jeder Code-Block muss EINDEUTIG als PowerShell (lokal) oder SSH (Server) markiert sein. Ein User-Versehen (PowerShell-Befehle im SSH-Terminal) kostet Zeit + erzeugt Folge-Fehler (z.B. `git config user.email` wird auf dem Server gesetzt, `gh: command not found`).

Empfehlung im Chat: jeden Code-Block mit explizitem Header oeffnen, z.B.:
- `**PowerShell (Windows lokal):**`
- `**SSH (heizung-test, root):**`

### 5.7 deploy-pull.sh schweigt bei git-ownership-Fehler (Sprint 8 Lesson)

Der Pull-Timer (`heizung-deploy-pull`) ruft intern `git fetch origin/develop` auf dem Server-Repo auf. Wenn der `/opt/heizung-sonnblick`-Ordner eine UID/GID hat, die nicht zu root passt (z.B. nach OS-Update oder beim Re-Install), wirft Git seit 2.35:

```
fatal: detected dubious ownership in repository at '/opt/heizung-sonnblick'
```

Symptom: Pull-Timer-Logs zeigen 22h+ FEHLER, Server-Code haengt auf altem Stand, Frontend zeigt veraltete UI ohne sichtbaren Hinweis.

**Diagnose:** `journalctl -u heizung-deploy-pull -n 50 --no-pager`

**Fix einmalig pro Server:**
```bash
git config --system --add safe.directory /opt/heizung-sonnblick
```

**Wichtig: `--system`, nicht `--global`.** Der `--global`-Eintrag in `/root/.gitconfig` wird vom `heizung-deploy-pull.service` trotz `User=root` und `HOME=/root` nicht gelesen (vermutlich systemd-Sandbox). `--system` schreibt nach `/etc/gitconfig` und wird zuverlässig gelesen.

Diese Korrektur basiert auf Diagnose vom 2026-05-05 (Sprint 9.8d). Vorherige Empfehlung `--global` war falsch.

**Sprint-Backlog:** `deploy-pull.sh` sollte beim ersten Run diesen Fix selbst setzen (`git config --system --add safe.directory ...`), damit neue Server out-of-the-box klappen. Bis dahin: Server-Setup-Dokumentation muss diesen Schritt explizit nennen.

### 5.8 Frontend AppShell nicht doppelt wrappen (Sprint 8.13a Lesson)

`frontend/src/app/layout.tsx` wrapped alle Pages bereits in `<AppShell>`. Wenn eine neue Page-Komponente nochmal `<AppShell>` aussen rum macht, wird die Sidebar zweimal nebeneinander gerendert (kein Build-/Lint-Fehler, nur kosmetisch im Browser).

**Korrekte Vorlage:** `frontend/src/app/devices/page.tsx` (Sprint 7) — gibt direkt `<div>...</div>` zurueck, kein AppShell-Wrapper.

**Falsch (Sprint 8.9-8.12 initial):** `<AppShell><div>...</div></AppShell>` als Page-Return.

### 5.9 Cowork-Mount verschluckt Konfig-Files unbemerkt (Sprint 8.15 Lesson)

Der Mount-Sync laut §5.2 ist nicht nur bei NEUEN Files unzuverlaessig — auch MODIFY-Edits an Konfig-Dateien koennen verschluckt werden, OHNE dass der Edit-Schritt fehlschlaegt. Sprint-8.15-Beispiel: `frontend/tailwind.config.ts` wurde via Sandbox `Edit` aktualisiert, Sandbox sagte "OK", aber der File ist NICHT im PowerShell-Repo angekommen. Der `git add frontend/src` hat ihn dann nicht erfasst, der PR ging ohne neue Tailwind-Tokens raus, der Build generierte keine `bg-add`/`text-error`/`border-error`-CSS-Klassen — sichtbar wurde es erst im Browser an weissen Buttons.

**Pflicht-Check nach Sandbox-Edits an Konfig-Dateien (`tailwind.config.ts`, `next.config.mjs`, `tsconfig.json`, `pyproject.toml`, `alembic.ini`, `*.toml`, `*.yml`, `Dockerfile`):**

```powershell
# PowerShell (lokal) — VOR jedem `git add`
git diff --stat frontend\tailwind.config.ts <weitere konfig-files>
```

Wenn `0 files changed` obwohl ein Edit gemacht wurde: Datei direkt in PowerShell ueberschreiben (`[System.IO.File]::WriteAllText`).

### 5.10 build-images.yml triggert nach `gh pr merge` nicht zuverlaessig (Sprint 8.15 Lesson)

`build-images.yml` ist konfiguriert mit `on: push: branches: [develop, main]` plus `paths: frontend/**`. Trotzdem hat es bei PR #63 (Sprint 8.15) NICHT auf den merge-Push reagiert — im GHCR blieb das alte `:develop`-Image. Vermutlich Race-Condition mit `concurrency.cancel-in-progress: true` oder `paths`-Matching-Edge-Case.

**Pflicht nach jedem PR-Merge mit Frontend- oder Backend-Aenderungen:**

```powershell
# PowerShell (lokal) — direkt nach `gh pr merge`
gh workflow run build-images.yml --ref develop  # oder --ref main
Start-Sleep -Seconds 5
$runId = (gh run list --workflow=build-images.yml --limit 1 --json databaseId --jq '.[0].databaseId').Trim()
gh run watch $runId --exit-status
```

### 5.11 `docker compose pull web` ist nicht beweisend (Sprint 8.15 Lesson)

Wenn das `:develop`-Tag im GHCR stale ist (siehe §5.10), zieht `docker compose pull` zwar ein Image, aber das ist das alte. Output `✔ Image ... Pulled` sagt NICHTS ueber Aktualitaet. Der Pull-Timer am Server schweigt dann ohne Hinweis stundenlang.

**Pflicht-Check nach `docker compose -f docker-compose.prod.yml pull`** (das `-f` ist auf dem Server nicht optional, siehe §5.78)**:**

```bash
# SSH (Server, root)
docker images ghcr.io/rexei123/heizung-web --format '{{.Tag}} {{.CreatedAt}} {{.ID}}' | head -3
```

CreatedAt muss nach dem letzten erwarteten Build liegen, ID muss sich vom vorherigen Stand unterscheiden. Sonst: §5.10-Workflow erneut anstossen.

### 5.12 PowerShell `$ErrorActionPreference = "Stop"` greift NICHT fuer native Tools (Sprint 9 Lesson)

Der PS-Switch fasst nur PowerShell-Cmdlets, NICHT externe `git.exe`/`gh.exe`/`docker.exe` mit non-zero exit. Beobachtet bei Sprint 9.0 + 9.0a: `gh pr merge` returnte exit 1 (BEHIND), Block lief stur weiter bis zum gruenen Write-Host am Ende — User glaubte alles gut, in Wahrheit war kein PR gemerged.

**Pflicht in jedem PowerShell-Block mit `gh`/`git`-Sequenz:**

```powershell
function Test-Exit($msg) { if ($LASTEXITCODE -ne 0) { throw $msg } }
gh pr merge $pr --merge --admin; Test-Exit "merge"
git push -u origin $branch; Test-Exit "push"
```

Alternativ ab PS 7.3: `$PSNativeCommandUseErrorActionPreference = $true`.

### 5.13 ChirpStack v4 verlangt `devEui` im Downlink-Payload (Sprint 9.6a Lesson)

Das Topic-Pattern `application/<APPID>/device/<DEVEUI>/command/down` reicht NICHT. Im JSON-Payload muss zusaetzlich `devEui` (lowercase) drin sein, sonst:

```
WARN chirpstack::integration::mqtt: Processing command error:
  Payload dev_eui  does not match topic dev_eui 70b3d52dd3034de4
```

Der Downlink wird stillschweigend verworfen. **Korrektes Format:**

```json
{
  "devEui": "70b3d52dd3034de4",
  "data": "<base64>",
  "fPort": 1,
  "confirmed": false
}
```

Test-Befehl fuer Diagnose:

```bash
docker logs deploy-chirpstack-1 --since 30s 2>&1 | grep -iE "command|enqueu"
```

`Command received` + `Device queue-item enqueued` = OK. Nur `Processing command error` = Payload-Fehler.

### 5.14 Celery-Worker braucht Engine-Reset pro Forked-Process (Sprint 9.6b Lesson)

asyncpg-Connections sind an einen Event-Loop gebunden. Celery `prefork` startet n Worker-Forks, die den DB-Pool des Master-Process erben. `asyncio.run()` in einer Task baut einen NEUEN Loop auf — alte Pool-Connections crashen mit:

```
RuntimeError: Task got Future <Future pending cb=[BaseProtocol._on_waiter_completed()]>
              attached to a different loop
```

**Fix:** `@worker_process_init.connect` in `celery_app.py` ruft `asyncio.run(engine.dispose())` + `create_async_engine` neu, ersetzt `db_module.engine` und `db_module.SessionLocal`. So bekommt jeder Fork einen eigenen frischen Pool.

Zusaetzlich: `pool_pre_ping=False` in `db.py`, sonst pingt der Pool im falschen Loop.

**Nachtrag 01.11.2026 — ein Test, der ``main()`` aufruft, startet einen
zweiten Loop, und der Schaden erscheint in einer anderen Datei.**

Zwei neue Tests sollten belegen, dass ein Werkzeug den Abbruch bei
zweideutigem ``--nur`` nach draussen traegt. Sie riefen ``main()``, und
``main()`` ruft ``asyncio.run``. Damit lief in der pytest-Sitzung ein
**zweiter** Event-Loop: die Verbindung wurde auf ihm geoeffnet,
``asyncio.run`` schloss ihn wieder, und im gemeinsamen Pool blieb eine
Verbindung an einem toten Loop zurueck.

**Rot wurde daraufhin ein Test in einer ganz anderen Datei**:
``test_geraetegrenzen_ende_zu_ende::test_codec_ausgabe_landet_als_grenzen_am_geraet``
mit der Meldung „die 0x15-Antwort hat keine Zeile erzeugt" — 0 Zeilen
statt 1. Einzeln lief er gruen, mit seinen Nachbarn in Suite-Reihenfolge
auch. Nur der Gesamtlauf fiel, und zwar an der Stelle, die den Pool als
naechste benutzte.

**Was die Diagnose so teuer macht, ist nicht der Loop, sondern das
Schweigen.** Der betroffene Schreibpfad faengt seine Fehler defensiv ab
und loggt sie (dieselbe Form wie
``_handle_firmware_version_report``). Die kaputte Verbindung erzeugte
also keinen Fehlschlag am Tatort, sondern **eine fehlende Zeile am
Zielort** — und das sieht aus wie ein kaputter Subscriber, nicht wie ein
kaputter Pool. Wer der Fehlermeldung glaubt, sucht im falschen Modul.

**Regel:** Ein Test darf die ``main()``-Funktion eines CLI-Werkzeugs
**nicht** aufrufen, solange die Suite einen eigenen Event-Loop fuehrt.
Wer den Fang, die Rueckgabewerte oder die Meldungen von ``main()``
pruefen will, trennt den Verteiler ab:

```python
def main() -> int:
    ...
    try:
        return _verteile(args)          # <- das ist die Naht
    except MehrdeutigeAuswahlError as exc:
        ...
        return 2


def _verteile(args) -> int:
    if args.befehl == "setzen":
        return asyncio.run(_befehl_setzen(args))
    ...
```

Der Test ersetzt dann ``_verteile`` und startet **keinen** Loop. Geprueft
ist damit genau der Sprung, der uns gehoert — Ausnahme aus dem Verteiler
zu Meldung und Rueckgabewert. Dass eine Ausnahme durch ``asyncio.run``
nach oben kommt, ist Python und braucht keinen Test.

**Und die Diagnose-Spur, falls es wieder passiert:** ein Test, der
einzeln gruen ist und nur im Gesamtlauf faellt, **und** dessen Meldung
„es wurde nichts geschrieben" lautet, ist ein Kandidat fuer diese
Ursache. Die Frage ist dann nicht „wer schreibt falsch", sondern „wer hat
vorher einen Loop geschlossen". ``grep -rn "asyncio.run" backend/tests``
ist der erste Griff.

**Querverweise:** §5.14 (die Wurzel: asyncpg-Verbindungen haengen am
Loop), §5.39 (Cross-Test-Leakage, die andere Sorte Nachbarschaftsschaden),
§5.87 (den Aufrufer pruefen — der Anlass fuer diese Tests), §5.76
(Wirkung statt Mechanik: hier hat ein defensives ``except`` die Mechanik
verborgen).

### 5.15 `event_log` wird beim manuellen Cleanup NICHT mit-cleared (Sprint 9.10 Lesson)

Engine-Decision-Panel zeigt Stale-Trace, wenn nur `control_command` geleert wird:

```sql
DELETE FROM control_command WHERE device_id = X;
-- event_log bleibt unangetastet -> Frontend zeigt alte Layer-Eintraege
```

**Bei Re-Trigger nach Bug-Fix beide Tabellen clearen:**

```sql
DELETE FROM control_command WHERE device_id = X;
DELETE FROM event_log WHERE room_id = Y;
```

UI macht jetzt einen Stale-Hinweis (orange Banner) wenn die juengste Evaluation > 1h zurueck ist — Frueh-Warnung statt Daten-Verwirrung.

### 5.16 Next.js typed-Object-`href` resolved zu Query-String, nicht Path-Param (Sprint 9.6b Lesson)

```tsx
// ❌ FALSCH — produziert /zimmer/[id]?id=1
<Link href={{ pathname: "/zimmer/[id]", query: { id: r.id } } as never}>

// ✅ RICHTIG — produziert /zimmer/1
<Link href={`/zimmer/${r.id}` as never}>
```

Der Object-Form-Cast `as never` umgeht die Typed-Routes-Auflosung von Next.js — das `[id]` bleibt literal in der URL. Template-Literal mit `${id}` ist die einzige zuverlassige Variante.

### 5.17 `docker logs --since Xs` ist nach Container-Restart leer (Sprint 9.6 Lesson)

Beim Re-Deploy via `docker compose up -d --force-recreate` wird der Container neu gestartet. Der vorherige `--since 60s`-Filter sieht das neue Container-Log mit Time-Offset und liefert evtl. NICHTS, obwohl Tasks gerade liefen.

**Pflicht nach Re-Deploy:** mindestens `--tail 30` ohne `--since` verwenden, dann zusaetzlich auf den Worker-Boot-Log (`worker@... ready`) als Marker achten.

### 5.18 Test-Fixtures muessen Schema-Constraints respektieren (Sprint 9.10 Lesson)

`room.number` ist `VARCHAR(20)`, `device.dev_eui` ist `VARCHAR(16)`. Im Sprint 9.10 hat ein zu langer Layer-4-Fixture-Suffix `t9-10-l4-{HHMMSSffffff}` (21 Zeichen) alle 7 DB-Tests auf einen Schlag gekippt — Pure-Function-Tests waren grün, Live-DB-Tests crashten mit `StringDataRightTruncationError`.

**Robuste Suffix-Strategie fuer Test-Fixtures in diesem Repo:**

```python
import uuid
suffix = uuid.uuid4().hex[:8]  # 8 Hex-Zeichen, deterministisch
rt = RoomType(name=f"l4-rt-{suffix}")          # 14 Zeichen, passt in VARCHAR(20)
room = Room(number=f"l4-{suffix}")              # 11 Zeichen
device = Device(dev_eui=f"deadbeef{suffix}")    # 16 Zeichen exakt -> VARCHAR(16) voll
```

8 Hex-Zeichen reichen fuer Test-Eindeutigkeit innerhalb einer Session (Rollback am Ende). Nie `datetime.strftime("%H%M%S%f")` ohne Laengen-Rechnung verwenden.

### 5.19 Live-DB-Verify zwischen DB-erzeugenden und DB-konsumierenden Tasks (Sprint 9.10 Lesson)

T1 (Sprint 9.10) hat `0009_sensor_reading_open_window` geschrieben, T2 hat den darauf bauenden Engine-Code geschrieben. Pre-Push-Routine (`mypy`, `ruff`, lokale `pytest`) war zwischen T1 und T2 grün — die Layer-4-DB-Tests wurden ohne `TEST_DATABASE_URL` skipped, der `String(20)`-Bug fiel nicht auf.

**Pflicht-Zwischenschritt nach Migration + DB-modifizierendem Code, BEVOR Folge-Task startet:**

```powershell
# PowerShell (lokal)
Set-Location "C:\Users\User\dev\heizung-sonnblick"
docker compose up -d db  # TimescaleDB hochfahren

# Bash (im Repo, backend-Verzeichnis)
export DATABASE_URL="postgresql+asyncpg://heizung:heizung_dev@localhost:5432/heizung"
export TEST_DATABASE_URL=$DATABASE_URL
./.venv/Scripts/python.exe -m alembic upgrade head
./.venv/Scripts/python.exe -m pytest tests/test_<neuer_layer>.py -v
```

Die DB-Tests muessen **gegen echtes Postgres** laufen, nicht nur skipped sein. CI deckt das spaeter ab — aber spaet, wenn der Folge-Task schon falsche Annahmen verbaut hat. Aufwand <2 Min, spart 15-30 Min Ruecksetz-Arbeit.

### 5.20 Aspirative Code-Kommentare als Doku-Drift-Risiko (Sprint 9.10 Lesson)

`celery_app.py:60-61` versprach seit Sprint 9.6 einen Redis-SETNX-Lock fuer Engine-Tasks, der nie geliefert wurde. Drei Folgesprints (9.7-9.9) haben Funktionalitaet darauf gestapelt, ohne dass der Lock real war. Erst Sprint 9.10 hat den Befund (`Grep -path src/heizung/tasks "SETNX|lock|acquire"` → leer) und die Race-Condition aktiv.

**Regel:** TODO/FIXME/„kommt in Sprint X"-Kommentare in produktiver Steuer- oder Sicherheitslogik sind kein neutraler Sprint-Plan, sondern aktive Doku-Drift. Pflicht-Stop-Trigger im Brief-Workflow: solche Kommentare im Quellcheck markieren und entweder a) im aktuellen Sprint mit-fixen oder b) explizit in den Backlog mit Ticket-ID.

### 5.21 Hardware-Annahmen defensiv interpretieren — Cmd-Byte > fPort beim Codec-Routing (Sprint 9.10c Lesson)

Sprint 9.0 hatte `fPort=2` als Marker fuer Setpoint-Replies angenommen und den Vicki-Codec entsprechend hartcodiert (`if fPort === 2 -> decodeCommandReply`). Live-Daten am 2026-05-07 zeigten: alle vier Vickis senden ihre Periodic Status Reports auf `fPort=2` (mit `bytes[0]=0x81`). Folge: Codec wuergte Periodics als `unknown_reply` ab, Subscriber persistierte `temperature/setpoint/valve/battery` als NULL — der Engine-Layer-Stack lief vier Tage lang ohne Ist-Daten.

**Regel:** Codec-Routing ueber das Payload-Byte `bytes[0]` ist robuster als ueber Transport-Felder wie fPort. `bytes[0]` ist Payload-immanent und unabhaengig vom Gateway/Netzwerk-Verhalten. fPort darf zur Diagnose mit-geloggt werden, aber NICHT als Routing-Schluessel dienen, solange der Vendor das Mapping nicht garantiert.

**Querverweise:** AE-40-Schwester-Pattern (Lock im Datenpfad statt Sprint-Plan), §5.22 (ChirpStack-Codec-Deploy ist nicht automatisch).

### 5.22 ChirpStack-Codec-Deploy ist NICHT automatisch (Sprint 9.10c Lesson)

Repo-Codec-Update bedeutet **nicht** ChirpStack-Live-Stand. Der Codec im Repo (`infra/chirpstack/codecs/mclimate-vicki.js`) ist Source of Truth — aber ChirpStack zieht ihn nicht selbst, er muss in der ChirpStack-UI je Server (heizung-test, spaeter heizung-main) im Device-Profile-Codec-Tab manuell eingefuegt werden.

Anlass: Sprint 9.10c Phase 0 — der Repo-Codec war seit Sprint 9.0 mit dem fPort-Routing-Bug angelegt; ChirpStack hatte denselben Stand; der Bug fiel erst in der Cowork-Live-QA von Sprint 9.10 auf. Hat zwei Sprints lang Verifikations-Arbeit gekostet, weil das Symptom (Sensor-Felder NULL) wie ein Subscriber-Problem aussah.

**Konsequenz:** Jeder Codec-Touch im Repo erfordert anschliessend
1. manuellen UI-Re-Paste auf jedem ChirpStack-Server, plus
2. Verifikation per **Events-Tab eines aktiven Vickis** — der `object`-Block muss die geaenderten/neuen Felder zeigen.

**Backlog (eigener Hygiene-Sprint):** Programmatisches Bootstrap-Skript via ChirpStack gRPC API, das `device_profile.payload_codec_script` aus dem Repo deployed. Bis dahin ist der manuelle Schritt im RUNBOOK §10c dokumentiert.

### 5.23 Engine-Trace-Konsistenz: alle Layer schreiben immer LayerStep (Sprint 9.10d Lesson)

Jeder Engine-Layer schreibt einen LayerStep — auch im No-Effect-Fall. Variante-B-Konvention: `setpoint_in == setpoint_out` (Pass-Through), `reason = prev_reason` durchgereicht, `detail = snake_case-Token` mit dem Grund warum die Schicht nichts getan hat. Begründung: S3 (Auditierbarkeit). Wenn Layer im inaktiven Pfad keinen Trace-Eintrag schreiben, ist das Engine-Decision-Panel als QA-Tool für genau diese Schicht blind — der Hotelier sieht nicht "Layer 0 hat geprüft und nichts getan", sondern gar nichts. Der Code-Review kann nicht unterscheiden zwischen "Layer war inaktiv" und "Layer wurde gar nicht ausgeführt".

Anlass: Sprint 9.10d Phase 0 — Layer 0 (Sommer) und Layer 2 (Temporal) gaben im inaktiven Fall `None` zurück und tauchten gar nicht im `event_log` auf. Layer 1/3/4/5 waren bereits always-on (Layer 3 explizit aus Sprint 9.9 T3, Layer 4 aus 9.10 T2). Die Inkonsistenz war historisch gewachsen, wurde aber erst beim Variante-B-Frontend-Refactor sichtbar.

**Sonderfall Layer 0 (Sommer):** Erste Schicht der Pipeline, hat keinen Vorgänger. Die Pass-Through-Konvention "setpoint_in == setpoint_out" greift hier nicht — es gibt keinen `setpoint_in`. Lösung: Schema-Erweiterung `LayerStep.setpoint_c: int | None`, wobei `None` ausschliesslich für Layer 0 inactive zugelassen ist und "Layer hat keinen eigenen Setpoint-Beitrag" bedeutet. Alle anderen Layer garantieren weiterhin einen Integer-Wert. Der Helper `_require_setpoint(step) -> int` (engine.py) engt den Typ an Call-Sites ein und raised AssertionError mit Layer-Name, falls die Invariante doch verletzt wird.

**Hysterese ist KEIN Layer.** `hysteresis_decision` produziert kein `LayerStep`, sondern wird in `engine_tasks.py` in jedes Layer-`details`-JSONB eingebettet. Frontend zeigt sie genau einmal pro Evaluation an (Footer unter dem LayerTrace), nicht pro Layer.

**Konsequenz für neue Layer:** Wer in Sprint 11+ einen `guest_override`-Layer oder vergleichbares anflanscht, schreibt von Anfang an always-on mit Pass-Through-LayerStep, snake_case-detail-Token im no-effect-Fall, und `setpoint_c: int` (nicht None — das ist und bleibt Layer 0 vorbehalten).

**Querverweise:** §5.18 Sprint 9.10 Lessons (Schema-Constraints), AE-40 (Engine-Lock), §5.20 (aspirative Code-Kommentare als Doku-Drift). detail-Konvention selbst ist heute heterogen (Layer 4 vorbildlich snake_case, Layer 1/2/3/5 f-string-Freitext) — Backlog B-9.10d-1 für die Vereinheitlichung vor `v0.1.9-engine`.

### 5.24 `ruff check` und `ruff format --check` sind verschiedene Gates (Sprint 9.10d Lesson)

Lokal `ruff check .` allein reicht nicht für CI. Der CI-Job ruft sowohl `ruff check` (Lint) als auch `ruff format --check` (Formatierungs-Drift) auf — beide müssen grün sein, sonst rot.

Symptom: lokal alles grün, CI rot mit Diff-Block in der Action-Log.

**Pflicht vor jedem Push, der Python-Code ändert:**

```powershell
cd backend
ruff check .
ruff format --check .
```

Falls `ruff format --check` rot: `ruff format .` läuft, dann diff reviewen, mit aufnehmen in den Commit. Kein Force-Push, kein Bypass.

Anlass: Sprint 9.10d PR #103 erster Push war wegen `ruff format --check` rot, weil lokal nur `ruff check` lief. Folge-Commit `ea0d53a` reformatierte eine `scalars()`-Kette in `test_engine_trace_consistency.py`. Hat einen zweiten CI-Round-Trip gekostet.

Backlog B-9.10d-6: Pre-Push-Hook oder pyproject-Config erzwingt beides automatisch — Hygiene-Sprint vor `v0.1.9-engine`.

### 5.25 `gh pr checks --watch` zeigt manchmal stale concurrency-cancel'd Runs (Sprint 9.10d Lesson)

Wenn ein Push während eines laufenden CI-Jobs erfolgt, cancelt GitHub-Actions per `concurrency.cancel-in-progress` den älteren Run. `gh pr checks --watch` rendert in dem Moment manchmal noch den canceled "pass in 3s"-Status, obwohl der finale Run für den neuen HEAD parallel läuft.

Symptom: `gh pr merge` failt mit `Required status check "e2e" is in progress`, obwohl `gh pr checks --watch` ein paar Sekunden vorher "all green" gemeldet hat.

**Fix:** zweiter `gh pr checks $prNum --watch` direkt nach Merge-Block. Wartet bis der echte Run für den aktuellen HEAD-Commit grün ist. Dann Merge erneut versuchen.

**Robust-Variante** für PR-Workflows in Skripten:

```powershell
# Vor jedem Merge: Run-ID des LETZTEN Pushes verifizieren
$headSha = gh pr view $prNum --json headRefOid -q .headRefOid
gh run list --commit $headSha --json status,name,conclusion
# Erst mergen, wenn alle conclusion="success" UND status="completed"
```

Anlass: Sprint 9.10d Merge — `gh pr checks --watch` zeigte "pass in 3s" für den e2e-Job, der erste `gh pr merge`-Versuch failte trotzdem mit `Required status check "e2e" is in progress`. Ein zweiter Watch-Durchlauf zeigte den echten Run mit ~1m46s Dauer; danach lief der Merge sauber.

### 5.26 — Strategie und Implementierung sauber trennen
(Architektur-Refresh 2026-05-07 Lesson)

Beim Refresh am 2026-05-07 zeigte sich: das Strategiepapier hatte vieles
korrekt vorgesehen, aber zwischen Strategie und Implementierung war ein
größerer Rückstand entstanden, als der Diff zwischen Strategie und
Referenzsystem (Betterspace).

**Lesson:** Bei jedem zweiten oder dritten Sprint kurz prüfen, ob die
implementierte Realität noch zur Strategie passt. Drift in einer
Richtung (Code holt Strategie ein, oder Strategie holt Realität ein) ist
normal — Drift in beide Richtungen gleichzeitig ist Refresh-Anlass.

**Konkret:**
- STATUS.md §1 alle 5 Sprints aktualisieren (nicht nur §2 anhängen)
- Strategie-Refresh nach Cowork-Inventarisierung oder externer Bestätigung
- Sprint-Plan und Backlog mindestens monatlich konsolidieren

**Nachtrag 2026-09-20 — der Kopf altert unbemerkt, weil ihn niemand liest,
der den Stand schon kennt.**

Beim Abschluss von Sprint 18 standen Kopf und §1 von `STATUS.md` auf dem
14.06. und Sprint 15g — **vier Sprints zurück**. In der Zwischenzeit sind
16, 17 und 18 gelaufen und jedes Mal ordentlich als eigener §2-Abschnitt
angehängt worden. Nur der Kopf nicht.

Das ist kein Schlampigkeitsbefund, sondern ein struktureller: Der Kopf
richtet sich an jemanden, der den Stand **nicht** kennt. Wer am Repo
arbeitet, überspringt ihn — er weiß ja, wo er steht. Die einzige Person,
die ihn wirklich liest, ist die nächste Session, die ohne Vorwissen
anfängt. Genau die bekommt dann den Stand von vor vier Sprints als
aktuellen serviert.

**Warum das gefährlicher ist als eine veraltete Lesson:** Der Kopf von
`STATUS.md` steht in der Pflicht-Lektüre (§2) und in der
Source-of-Truth-Hierarchie auf Rang 4 (§0.2). Was dort steht, geht ohne
weitere Prüfung in die nächste Brief-Verfassung ein — und damit ist es
genau der Weg, auf dem eine falsche Behauptung über den Systemzustand in
einen Sprint-Plan gelangt. §5.68 verlangt für operative Aussagen einen
Diagnose-Output; eine veraltete Kopfzeile umgeht diese Pflicht, weil sie
wie ein bereits geprüfter Befund aussieht. Verwandt mit §5.77: dort war
ein überholter Vermerk das Problem, hier eine überholte Zusammenfassung.

**Regel:** Der Kopf von `STATUS.md` (Stand-Zeile, Stichtag, „Aktueller
Sprint") wird im **selben PR** aktualisiert, der einen Sprint abschließt.
Nicht „bei Gelegenheit", nicht „alle fünf Sprints" — die Fünfer-Regel oben
hat vier Sprints Drift zugelassen, ohne verletzt zu sein.

**Automatisierbar, geschätzt:** Eine CI-Prüfung, die den im Kopf genannten
SHA gegen `git rev-parse --short develop` hält und bei Abweichung rot
meldet, ist ein Dutzend Zeilen in einem bestehenden Job und kostet
Sekunden — die eigentliche Arbeit steckt nicht im Bauen, sondern in der
Entscheidung, wie viele Commits Rückstand noch erlaubt sein sollen, damit
der Check nicht bei jedem Merge rot wird und man ihn abschaltet.

**Querverweise:** §5.68 (Behauptung vs. Befund — der Weg, den eine
veraltete Kopfzeile öffnet), §5.77 (überholter Vermerk, gleiche Klasse),
§0.2 (Source-of-Truth-Hierarchie, Rang 4), §2 (Pflicht-Lektüre).

### 5.27 Vicki-Hardware-Realität: Open-Window-Default + Algorithmus-Trägheit (Sprint 9.11 Lesson)

**Befund 2026-05-09 (Sprint 9.11 Live-Test #2 + Hersteller-Doku-Recherche):**

Die MClimate-Vicki sendet `openWindow=true` im Hotelbetrieb NICHT zuverlässig.
Drei Ursachen, alle real:

1. **Open-Window-Detection ist im Default DISABLED.** MClimate liefert die
   Funktion ab Werk ausgeschaltet. Aktivierung nur via Downlink (`0x4501020F`
   für FW >= 4.2, `0x06{...}` für FW < 4.2).
2. **Algorithmus arbeitet auf internem Vicki-Sensor**, der durch HK-Wärme
   dominiert wird. Hersteller-Zitat: „not 100% reliable, can be affected by
   outdoor temperature, position of the device on the radiator, position of
   the radiator in the room and more factors."
3. **Im Sommer / bei Außentemp >= 15 °C physikalisch nicht testbar.**
   Δ-T zu klein und zu langsam für Vicki-Schwellen.

**Konsequenzen für Code-Änderungen:**

- **Engine Layer 4 darf nicht NUR auf `sensor_reading.open_window` hören.**
  Hardware-First mit aktiven Triggern: Vicki-Flag UND `attached_backplate`.
  Backend-Inferenz nur passiv (siehe AE-47).
- **Window-Detection-Tests im Sommer:** Backend-Synthetic-Test in pytest
  (SQL-Inserts mit künstlichem Δ-T). Hardware-Test nur via Kältepack
  (RUNBOOK §10e), nicht in CI.
- **Vicki-Konfiguration vor Heizperiode prüfen:** Bei jedem Vicki-Tausch /
  Neu-Pairing Open-Window via Downlink aktivieren. Nicht annehmen, dass
  die Funktion läuft.
- **`attachedBackplate`-Bit gehört in `sensor_reading`.** Codec liefert es
  seit FW 4.1, ohne Persistenz keine Demontage-Erkennung.

**Quellen:**

- `docs/vendor/mclimate-vicki/` (vollständige Hersteller-Doku-Kopie 2026-05-09)
- `docs/ARCHITEKTUR-ENTSCHEIDUNGEN.md` AE-47

**Was diese Lesson für andere Sprints bedeutet:**

- Sprint 9.12 (Frostschutz pro Raumtyp): zurückgestellt 2026-05-11
  (AE-42) — Lesson zur Layer-4-Koexistenz mit drei Trigger-Reasons
  (`open_window`, `device_detached`, später ggf. `inferred_window`)
  bleibt für späteren Reaktivierungs-Sprint relevant.
- BR-16 (Backend-Eigenlogik aktiv): nicht voreilig aktivieren, erst nach
  2 Wochen produktiver Beobachtung in Heizperiode.

### 5.28 ChirpStack-Downlinks: MQTT-Pfad, NICHT gRPC (Sprint 9.11x.b Lesson)

**Befund 2026-05-09 (Recherche für AE-48):**

Repo hat etablierten MQTT-basierten Downlink-Pfad in
`backend/src/heizung/services/downlink_adapter.py` (`send_setpoint` mit
`0x51`, MQTT-Topic `application/{app_id}/device/{dev_eui}/command/down`,
fPort=1, base64-payload). `aiomqtt` als Client-Bibliothek.

`CHIRPSTACK_API_KEY`-Slot in `.env.example` ist Bootstrap-Vorbereitung für
spätere gRPC-Anbindung (Backlog B-9.10c-1: Codec-Bootstrap-Skript), aber
**nicht** für Device-Downlinks. Device-Downlinks laufen über MQTT.

**Konsequenzen für Code-Änderungen:**

- Neue Vicki-Commands erweitern `downlink_adapter.py` via AE-48-Hybrid-
  Helper-Architektur (`send_raw_downlink` + typisierte Wrapper).
- Codec-`encodeDownlink`-Section ist Spiegel, nicht Quelle —
  Drift-Schutz via pytest gegen identische Erwartungs-Bytes.
- gRPC-Pfad NICHT aufmachen für Device-Downlinks.
- `Decimal` als Domain-Eingabe für Temperaturen, Byte-Konvertierung im
  Wrapper.

**Quelle:**

- AE-48 in `docs/ARCHITEKTUR-ENTSCHEIDUNGEN.md`
- `backend/src/heizung/services/downlink_adapter.py` (bestehender Pfad)

### 5.29 passlib + bcrypt: unmaintained Wrapper bricht aktuelle Backend-Lib (Sprint 9.17 Lesson)

**Befund 2026-05-14 (Sprint 9.17 T12):**

`passlib 1.7.4` ist seit 2020-10 unmaintained und inkompatibel mit
`bcrypt >= 4.1`. Beim ersten `hash_password()`-Call läuft passlib's
`detect_wrap_bug`-Init durch, der probiert ein > 72-Byte-Secret zu
hashen — bcrypt 4.1+ wirft dafür `ValueError` statt zu truncaten, und
passlib's Backend-Mixin-Initialisierung crasht. Konsequenz wäre in
Production: CLI `hash_password`, `change-password`, `reset-password`
und User-`POST /users` werfen alle 500 beim ersten Aufruf.

Detection: nur möglich, wenn ein Test tatsächlich `hash_password()`
aufruft. Die 285 Bestandstests in Sprint 9.17 deckten den Pfad nicht
ab (Bootstrap-Admin wurde mit Placeholder-Hash inserted), die neuen
`test_api_auth`-Tests trafen ihn beim ersten Run.

**Regel für Auth-/Crypto-Libraries:** Wrapper-Libraries wie passlib,
die nicht aktiv gepflegt werden, sind ein verstecktes
Stabilitätsrisiko (S5: defensive bei externen Quellen — eine
unmaintained Library ist eine externe Quelle in Stasis). Wenn die
darunterliegende Lib (`bcrypt`, `cryptography`) eine direkte und
stabile API hat, ist der Direkt-Call die bessere Wahl: ein
Abhängigkeits-Glied weniger, kein Bug-Backlog bei Upstream-Breaks.

**Pflicht für Sprint-Briefe mit Auth-/Crypto-Stack:** Bei jeder
Wrapper-Library erst prüfen, ob sie überhaupt aktiv ist. Letzter
Release älter als 18 Monate → Risiko, Direkt-Call evaluieren.

**Konkret in 9.17 umgesetzt:**
- `backend/src/heizung/auth/password.py` ruft `bcrypt.hashpw` /
  `bcrypt.checkpw` direkt.
- `backend/pyproject.toml`: `passlib[bcrypt]>=1.7` ersetzt durch
  `bcrypt>=4.2`.
- AE-50 Punkt 1 dokumentiert die Brief-Abweichung.

### 5.30 Auth-Sprints: alle Endpoints absichern, nicht nur mutierende (Sprint 9.17a Lesson)

Sprint 9.17 hat das T6-Briefmandat 1:1 umgesetzt — "alle 21 mutierenden
Endpoints absichern". GET-Endpoints standen nicht im Inventar. Resultat:
nach Cutover lieferten 17 GET-Endpoints in 9 Routern Daten ohne
Auth-Check (Cowork-Befund 2026-05-14, im 9.17a-T1-Inventar bestätigt
— erste Schätzung "~9 in 5 Routern" war zu niedrig).

Brief-Lücke, nicht Implementierungs-Bug. Aber Konsequenz wäre Daten-Leak
sobald die Caddy-Basic-Auth-Schicht wegfällt.

**Regel für Auth-/Permission-Sprints:** Der Brief verlangt ein
vollständiges Endpoint-Inventar als Pflicht-Stop vor der eigentlichen
Absicherung. Inventar muss ALLE Methoden enthalten (GET inklusive), nicht
nur die mutierenden. Mitarbeiter-Lese-Recht ist ein authentifiziertes
Lese-Recht, nicht "darf jeder ohne Cookie sehen".

**Pflicht im Brief:** "T1: Endpoint-Inventar mit Soll-Dependency pro
Methode + Pfad, Pflicht-Stop für User-Review vor Absicherungs-Task".

**Brief-Regel-Abweichung dokumentieren (Sprint 9.17a Beispiel):**
`GET /users` blieb `require_admin` statt der allgemeinen GET→`require_user`-
Regel, weil User-Liste sensible Daten enthält (E-Mails, Rollen,
is_active). Solche Ausnahmen gehören in den T1-Inventar-Stop-Bericht
und in die finale Doku — nicht als stillschweigende Annahme im Code.

**Querverweise:** §5.20 (aspirative Kommentare als Doku-Drift — analog:
unvollständiger Brief als Risiko), AE-50 Punkt 6 (Feature-Flag-Pattern),
§5.29 (Auth-Library-Wahl, Sprint 9.17 Lesson).

### 5.31 FastAPI Response-Parameter vs. explicit Response-Return: zwei verschiedene Objekte (Sprint 9.17b Lesson)

Sprint 9.17 hatte Logout als

```python
async def logout(response: Response) -> Response:
    _clear_auth_cookie(response)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
```

implementiert. Die `delete_cookie`-Operation auf dem injizierten
`response`-Parameter wurde durch das explizit zurückgegebene neue
Response-Objekt überschrieben. Resultat: Logout liefert 204 ohne
Set-Cookie-Header, Browser behält das JWT-Cookie, Session bleibt
aktiv. B-9.17a-1 (Cowork-Smoke 9.17a). Der Sprint-9.17-Backend-Test
`test_logout_clears_cookie` war false-positive — er hat manuell
`http_client.cookies.clear()` gemacht und dann 401 verifiziert, statt
den Response-Header zu prüfen.

**Regel:** Bei FastAPI-Endpoints, die Cookies oder Header über
`response.set_cookie` / `response.delete_cookie` setzen, NIE
gleichzeitig ein neues Response-Objekt explizit zurückgeben. Entweder:

- Variante A: den injizierten `response`-Parameter mutieren + None
  zurückgeben (FastAPI nimmt dann den Parameter als finale Response).
- Variante B (verbindlich): eigenes Response-Objekt erzeugen UND die
  Header-Operation darauf anwenden, dann dieses zurückgeben:

```python
async def logout() -> Response:
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    _clear_auth_cookie(response)
    return response
```

Variante B ist die saubere Form, weil Datenfluss-Richtung eindeutig:
ein Objekt, eine Operation, ein Return.

**Pflicht für Auth-/Cookie-Sprints:** jeder Endpoint mit Cookie-
Set/Delete hat einen Backend-Test, der den Response-Header explizit
prüft (z.B. `assert "max-age=0" in resp.headers["set-cookie"].lower()`).
Browser-Smoke-Test allein reicht nicht — dort sieht man nur die
Folge-Symptome.

**Querverweise:** §5.30 (Endpoint-Inventar-Pflicht), AE-50 Punkt 4
(Inaktivitäts-Logout-Pattern — gleicher Stack betroffen).

**Backlog für später:** Server-side JWT-Blacklisting bei Logout.
Heute verlassen wir uns auf Browser-Cookie-Cleanup; ein gestohlener
JWT-Token bleibt 12h gültig. Für Single-Mandant-Hotelbetrieb
akzeptabel, für Multi-Mandant nicht. B-9.17b-1 (info).

### 5.32 Akzeptierter Container-Healthcheck-Drift ohne Engine-Auswirkung (Sprint 10 T3 Lesson)

> **Erledigt am 30.09.2026.** `celery_beat` hat einen eigenen Healthcheck
> bekommen (`docker-compose.prod.yml`, Beleg-Test
> `tests/test_celery_beat_healthcheck.py`): geprüft wird, ob Beat seinen
> Schedule in den letzten zehn Minuten geschrieben hat. Der Status ist damit
> aussagekräftig — `unhealthy` heißt dort jetzt wirklich, dass Beat nicht
> mehr tickt. **Der Absatz unten beschreibt den Zustand bis dahin**; die
> Diagnose-Anleitung („welcher HEALTHCHECK ist effektiv") gilt weiter, der
> konkrete Befund zu `celery_beat` nicht mehr.
>
> Die eigentliche Lesson war nicht „akzeptierter Drift", sondern dass ein
> Melder, den man ignorieren muss, nichts überwacht: RUNBOOK §10l musste dem
> Hotelier im Engine-Alarm-Handgriff ausdrücklich sagen, dieses eine
> `unhealthy` zu übergehen. Damit war der Status im einzigen Moment
> wertlos, in dem man ihn gebraucht hätte. Vgl. §5.76 (Wirkung statt
> Mechanik) und §5.79 (ein Melder, dem niemand glaubt).

Nicht jeder unhealthy-State im Container-Stack ist ein Stabilitätsrisiko.
Der celery_beat-Container auf heizung-test war seit Wochen unhealthy
(435 FailingStreak im Snapshot 2026-05-15), aber Engine-Eval läuft
ungebremst.

**Wurzel des Drifts:** Das geteilte API-Image `heizung-api` bringt im
Dockerfile einen HEALTHCHECK mit
(`curl -f http://localhost:8000/health || exit 1`). Der greift für den
`api`-Container, weil dort uvicorn auf Port 8000 horcht.
`celery_worker` überschreibt im Compose-File diesen HEALTHCHECK auf
`celery -A heizung.celery_app inspect ping -t 5` → healthy.
`celery_beat` hat KEINE Compose-Override → erbt den Dockerfile-HEALTHCHECK
→ curl gegen 8000 schlägt fehl, weil beat keinen uvicorn fährt → unhealthy.

**Warum trotzdem akzeptiert:**

1. **Kein depends_on auf celery_beat-Health.** Kein Service nutzt
   `condition: service_healthy` mit celery_beat. Worker startet
   unabhängig, api startet unabhängig.
2. **Beat schedulet weiter zuverlässig.** Log auf heizung-test zeigt
   `evaluate-due-rooms-every-60s` mit konstanter 60-s-Kadenz, kein
   Tick verloren.
3. **Engine-Eval läuft im Worker, nicht im Beat.** Beat ist nur
   Scheduler — er steckt Tasks in die Redis-Queue. Die werden vom
   gesunden celery_worker ausgeführt.
4. **`restart: always` reagiert auf Crash, nicht auf unhealthy.**
   Docker restartet bei Exit-Code, nicht bei failed HEALTHCHECK
   (außer mit Swarm/Kubernetes-Orchestrierung, die wir nicht haben).
   Unhealthy ohne Crash → kein Restart-Loop.

**Konsequenz für Hotelier-Wahrnehmung:** `docker ps` zeigt
celery_beat als unhealthy, das macht das Status-Dashboard rot —
aber die Steuerung läuft. Hotelier wird informiert, dass dieser
spezifische unhealthy-State akzeptiert ist und nicht alarmiert.

**Regel:** Vor einem unhealthy-Container-Fix erst Diagnose:

- Welcher Process läuft tatsächlich im Container?
- Welcher HEALTHCHECK ist effektiv (Compose ≻ Dockerfile)?
- Hat irgendwas anderes `depends_on` mit `condition: service_healthy`
  drauf?
- Funktioniert die fachliche Aufgabe (hier: Task-Scheduling)?

Wenn (1) keine Engine-Auswirkung + (2) niemand `service_healthy`
verlangt + (3) der Process tut seinen Job: **akzeptierter Drift**,
Backlog-Eintrag mit klarer Status-Beschreibung, KEIN Hotfix.

**Wenn doch fixen:** Compose-Override für celery_beat-Healthcheck
einbauen. Optionen:

- Healthcheck disabled: `healthcheck: disable: true` — am einfachsten,
  aber `docker ps`-Status bleibt `(starting)` ohne State.
- Realistischer Check: `celery -A heizung.celery_app inspect scheduled`
  oder Schedule-File-Mtime-Check
  (`stat /tmp/celerybeat-schedule | grep -q '60 seconds ago'`).
- Status-Dashboard (B-9.11x-4) explizit unhealthy-celery_beat
  ausblenden, weil-Doku im UI.

Bis ein Status-Dashboard die Sicht zentralisiert: Diese Lesson +
B-9.11-4 als „akzeptiert"-Marker reichen.

**Querverweise:** §5.10 (Cosmetic vs. functional Drift bei
build-images.yml), §5.20 (Doku-Drift in Steuerlogik — gegenteilig:
dort produktive Pfade, hier reine Observability), AE-40 (Engine-Lock
isoliert beat von worker), B-9.11-4 (Backlog-Eintrag).

**Backlog für später:** Status-Dashboard (B-9.11x-4) zeigt
celery_beat-„healthy" basierend auf Schedule-Tick-Latenz, nicht
auf Dockerfile-HEALTHCHECK.

### 5.33 Architektur-Entscheidungen Strategie-Chat 2026-05-15 (Sprint 11-Prep Lesson)

Vier neue ADRs verankern Mehrfach-Vicki, Fenster-Logik,
Health-State und Engine-Isolation:

- **Mehrfach-Vicki als Aggregat:** Lesen = Mittelwert, Schreiben
  symmetrisch (AE-51).
- **Fenster belegungs-abhängig:** frei → Frostschutz, belegt →
  Frei-Sollwert (AE-52).
- **Health-State-Modell** mit Plausi-Grenzen [-20 °C, 60 °C]
  (AE-53).
- **Engine-Zone-Isolation** als Pflicht — try/except pro Zone
  (AE-54).

**Master-Quelle:** `docs/STRATEGIE-THERMOSTAT-ZUORDNUNG.md`.
**ADRs:** AE-51..AE-54 in `docs/ARCHITEKTUR-ENTSCHEIDUNGEN.md`.

### 5.34 Migrations-Plan Phasen-Modell statt Big-Bang (Sprint 11-Prep Lesson)

Vicki-Rollout in Phasen, nicht als Cutover:

- **Betterspace** läuft parallel bis Frühjahr 2027.
- **Pre-Pairing** September auf Tisch im Hotel-Office, ohne
  Montage (alle ~100 Vickis).
- **Zimmerweiser Rückbau** ab Oktober Woche 1, ~5 Min pro Zimmer.
- **Fallback** jederzeit möglich (Vicki ab, Betterspace-eQ-3
  wieder dran).

**Details:** `docs/STRATEGIE-THERMOSTAT-ZUORDNUNG.md` §15.

### 5.35 Phase-0-Quellcheck muss Signaturen explizit ausweisen (Sprint 11 T4)

Brief-Annahmen ueber Funktions-Signaturen (Argumente, Return-Type,
sync/async) muessen vor jedem Code-Touch durch direkten Source-Check
verifiziert werden. T4-Brief schrieb `evaluate_all_zones`-Iteration
und `_evaluate_room_async -> None` — Code-Realitaet war Room-zentrisch
mit Dict-Return. Folge: Refactor-Welle mitten in der Implementation.
Pflicht ab Sprint 12: Phase-0-Bericht listet pro angefasster Funktion
die exakte Signatur aus dem File.

### 5.36 pytest-asyncio + caplog Quirk im Async-Call-Path (Sprint 11 T4)

In async-Tests, die ueber `pytest-asyncio` laufen und einen
`heizung.*`-Logger via `caplog` beobachten wollen, sind Records nach
dem await-Punkt nicht in `caplog.records` sichtbar. Workaround:
Verhaltens-Asserts statt Logger-Asserts. Falls Logger-Asserts
unverzichtbar: `_enable_subscriber_log_propagation`-Pattern aus
`tests/test_mqtt_subscriber.py` (monkeypatch auf `propagate=True` +
`disabled=False`).

### 5.37 caplog-Quirk betrifft ALLE heizung.*-Logger, nicht nur async (Sprint 11 T6)

§5.36 war zu eng formuliert. T6 hat gezeigt: sync-Tests mit `caplog`
auf `heizung.*`-Logger laufen ebenfalls leer, trotz `set_level
(logging.WARNING)`. Ursache vermutlich Repo-weite Logger-Konfiguration
in `heizung.main`-Import-Pfad (conftest.py importiert das). Strategie:

- Bei sync-Logger-Tests: gleiche Workaround-Familie wie §5.36
- Bevorzugt: Verhaltens-Smoke-Tests + Code-Review + journalctl-Audit
- T7-Backlog: Konsolidierung als `enable_heizung_log_propagation(...)`
  in `tests/conftest.py`

### 5.38 Async-Session-ORM-Zugriff nach expire_all (Sprint 11 T5)

`AsyncSession.expire_all()` markiert alle Attribute aller ORM-Objekte
in der Session als expired. Nach diesem Aufruf darf `obj.attr` (z.B.
`device.id`) nicht in Argument-Position weiterer async-Aufrufe stehen
— SQLAlchemy versucht dann einen sync-bridged Refresh, der unter dem
async-asyncpg-Dialekt mit `MissingGreenlet` knallt. Pattern: IDs vor
`commit()`/`expire_all` in lokale int-Variablen capturen, in Asserts
diese Variablen nutzen. Production-Code ist nicht betroffen, weil dort
kein `expire_all` aufgerufen wird.

### 5.39 DB-Tests gegen globalen Compute-Task brauchen Cleanup-Fixture + own_ids-Filter (Sprint 11 T5)

Tasks, die ueber alle Devices/Rows einer Tabelle iterieren (Health-
Compute, Engine-Eval, Cleanup-Tasks), produzieren Cross-Test-Leakage
wenn DB-Leftovers aus frueheren Test-Runs existieren. Two-Layer-
Defense:

1. Autouse-Fixture loescht test-spezifische Leftovers vor + nach
   jedem Test (Prefix-Pattern wie `t11t5-%`)
2. Asserts auf Compute-Returns filtern auf `own_ids = {device_id, ...}`,
   damit Tests bei Cleanup-Luecken trotzdem deterministisch sind

Pattern in `tests/test_health_compute.py` als Referenz. T7-Backlog:
Konsolidierung als wiederverwendbarer Helper in `tests/conftest.py`,
weil Sprint 12 das in MQTT-Subscriber-Tests genauso brauchen wird.

**Nachtrag 06.12.2026 — der zweite Akteur muss kein Test sein.** Auf
``event_log`` laeuft ein Verdichtungs-Auftrag aus Migration ``0043``, im
Hintergrund der Datenbank; er hat einen Gesamtlauf rot gemacht, waehrend
derselbe Test einzeln gruen blieb. Drei Regeln:

1. **Anhalten wirkt nur nach vorn.** Der Auftrag kann **vor** dem Modul
   gelaufen sein, und kein Anhalten nimmt das zurueck: den Zustand, den
   eine Zusicherung behauptet, stellt die Fixture **am Anfang** her.
2. **Zaehler entlasten den falschen Taeter.** ``total_runs = 0`` heisst
   „dieses Objekt lief nie", nicht „hier lief nichts" —
   ``test_migrations_roundtrip`` legt die Policy neu an (``job_id`` 1264
   -> 1324 in einem Lauf). Erst Kennung und Anlegezeit pruefen (5.68).
3. **Spur:** einzeln gruen, nur im Gesamtlauf rot, Zusicherung ueber die
   **ganze** Datenbank? ``timescaledb_information.jobs`` lesen. Beleg:
   ``docs/status/2026-12-06-fluechtiger-test-verdichten.md``.

### 5.40 §5.1-Verletzung in T4 Diagnose-Phase (Sprint 11 T4)

§5.1 (STOP, NACHDENKEN, DIAGNOSE bei Fail) gilt auch wenn Bugs
"harmlos" wirken. T4 hatte einen mypy-Fehler nach Test-Patch, Claude
Code hat reaktiv `cast(...)` eingefuegt ohne Strategie-Chat-Freigabe.
Folge: zweite Diagnose-Runde noetig, weil `cast` zwar funktional
korrekt war, aber der Strategie-Chat haette zuerst alternative
Type-Narrowing-Varianten gegen `cast` abwaegen wollen. Regel
bestaetigt: Bei jedem Fail STOP + voller Diagnose-Bericht + Optionen
mit Empfehlung, dann Strategie-Chat-Freigabe. Kein Eigen-Edit auch
bei trivialen Fixes.

### 5.41 Brief-Async/Sync-Annahmen ueber bestehende Helper explizit klaeren (Sprint 11 T5-prep)

T5-Brief nahm an, der Redis-Client in `services/engine_lock.py` sei
async. Code-Realitaet: sync via `redis.Redis()`. Folge: Mini-Refactor
T5-prep noetig (`get_redis_client()`-Helper aus `engine_lock._client`
in `services/redis_client.py` extrahiert), bevor T5-Hauptcode starten
konnte. Vor Brief-Verfassung: Phase-0-Check auf existierende Helper-
Signaturen (`grep "def get_" services/`, `grep "async def" services/`)
um sync/async-Annahmen zu verifizieren.

### 5.42 Sprint-Brief-Push-Pfad gegen Branch-Protection pruefen (Sprint 12 T0)

Sprint 12 T0 hatte „Commit direkt auf develop" im Brief und verstiess
damit gegen CLAUDE.md §3.9 (Branch-Protection auf `develop` ist aktiv).
Korrektur: T0 wurde via `git reset --soft HEAD~1` auf einen Feature-
Branch (`chore/sprint-12-t0-doku-und-fixtures`) umgebogen + PR #159
geoeffnet.

**Regel:** Strategie-Chat muss bei T0-Mini-Commits und allen anderen
Doku-/Code-Aenderungen den CLAUDE.md §3.9-Branch-Protection-Pfad
explizit pruefen. Default ist Feature-Branch + PR — direkter Commit
auf `develop` ist NICHT erlaubt, auch bei Mini-Doku-Commits.

### 5.43 Phase-0-Annahmen via grep belegen, nicht aus Modell-Feldern folgern (Sprint 12 T1)

Sprint 12 Brief enthielt US2 „Hotelier: Bad mit Handtuchtrockner-Logik
(Sprint 9) wird unabhaengig vom Schlafzimmer geregelt." Annahme
basierte auf dem `is_towel_warmer`-Feld in `HeatingZone`. Phase-0-grep
zeigte: das Feld ist reiner DB-Marker, in `models/`, `schemas/`,
`seed.py` referenziert — **keine** `engine.py`-Logik. Brief wurde
revidiert, US2 entfernt.

**Regel:** Brief-Annahmen ueber bestehende Engine-Verhalten muessen
durch `grep -rn <feature> backend/src/heizung/{services,rules,tasks}/`
belegt werden. Aus DB-Modell-Feldern allein kann man nicht auf
Engine-Logik schliessen — viele Felder sind Schema-Vorbereitungen
ohne Konsumenten.

### 5.44 EventLog-PK-Constraint zwingt Audit-Detail in JSONB (Sprint 12 T2)

T2-Brief verlangte „Sub-Trace pro Vicki" als Engine-Trace-Erweiterung.
`EventLog`-PK ist `(time, room_id, evaluation_id, layer)` — keine
eigenen Rows pro Device ohne PK-Migration moeglich (mehrere Rows mit
gleichem `(time, room_id, evaluation_id, layer)`-Tuple wuerden
kollidieren).

Loesung: JSONB-Aggregat-Pattern. `details["downlink_per_device"]` +
`details["downlink_zone_status"]` im `HARD_CLAMP`-Layer-Row (semantisch
„was wurde gesendet"). S3-Auditierbarkeit erhalten, PK-Migration auf
Hypertable verschoben bis konkreter Analytics-Bedarf (AE-55).

**Regel:** Per-Entity-Sub-Audits in Engine-Tick-Output kommen via
JSONB-Aggregat im bestehenden Layer-Row, **nicht** via neuer Tabellen-
Spalte oder PK-Migration, solange kein Analytics-Use-Case (z.B.
SQL-Query auf per-Vicki-Setpoint-Verlauf ueber Wochen) das verlangt.

### 5.45 CommandReason-Enum-Length-30 zwingt Detail-Differenzierung (Sprint 12 T3)

T3-Brief verlangte `reason="window_open_room_free_frost_protection"`
(38 chars) und `reason="window_open_room_occupied_setback"` (33 chars).
`CommandReason` ist als `SQLEnum(..., length=30, native_enum=False)` mit
default `create_constraint=True` (also mit DB-CHECK-Constraint auf den
existierenden Werten) definiert. Neue 30+-chars-Werte wuerden eine
Migration der `control_command.reason`- UND
`event_log_reason`-CHECKs erfordern.

Loesung: `reason` bleibt `CommandReason.WINDOW_OPEN`, Differenzierung
ueber `detail`-String-Prefix (`window_open_room_free_frost_protection`
oder `window_open_room_occupied_setback`) und `extras["setpoint_source"]`
(`frost_protection` / `default_t_vacant` /
`frost_protection_room_lookup_failed`). Konsistent mit Layer-3-Muster
(generischer MANUAL-Reason + `detail` mit `override_id source=...`).

**Regel:** Vor Reason-Enum-Erweiterungen Length-30-Constraint pruefen.
Falls neuer Wert > 30 chars: entweder
(a) shorten,
(b) Migration auf VARCHAR(50)+CHECK,
(c) Differenzierung in `extras` / `detail` packen.
Default ist (c), weil Migrationen DB-Schema-Aenderungen sind und nur
bei harten Analytics-Anforderungen rechtfertigbar.

### 5.46 Engine-internes Modul-Layout vermeidet zirkulaere Imports (Sprint 12 T4)

T4 Helper-Extraktion: `detect_open_window_zones` musste aus
`rules/engine.py` raus, weil `engine.py` bereits
`services/override_service` importiert (Layer 3 nutzt
`override_service.get_active`). Direkter Import `from
heizung.rules.engine import detect_open_window_zones` in
`override_service.py` waere zirkulaer (engine.py importiert
override_service, override_service importiert engine.py).

Loesung: Neutrales Modul `rules/window_state.py` mit dem Helper.
Sowohl `engine.py` als auch `services/override_service.py` importieren
von dort. Modul abhaengt nur von models + constants, nicht von Engine
oder Services.

**Regel:** Helper, die von `services/` UND `rules/engine` geteilt
werden, gehoeren in ein eigenes `rules/`-Modul (z.B.
`rules/<thema>_state.py`), nicht in `engine.py`. Lazy/Late-Imports
sind moeglich, aber haesslicher als sauberes Modul-Layout.

### 5.47 Helper-Extraktion muss verhaltensneutral sein, Tests beweisen es (Sprint 12 T4)

T4-Brief verlangte explizit: „alle bestehenden Layer-4-Tests gruen
OHNE Anpassung. Falls auch nur ein Test rot: Pflicht-Stop, Refactor-
Bug." Das hat als Sanity-Check funktioniert — nach
Helper-Extraktion liefen alle 7 bestehenden Layer-4-Tests
(test_engine_layer4.py) ohne Anpassung weiter.

**Regel:** Bei Helper-Extraktion aus bestehender Funktion ist die
Test-Suite-Greenness vor und nach Extraktion das Akzeptanz-Kriterium.
Test-Anpassung im selben Commit = Refactor war nicht
verhaltensneutral; dann separates Refactor + Verhaltens-Change-Commit
mit explizitem Brief-Hinweis.

### 5.48 TEST_DATABASE_URL vs DATABASE_URL-Split (Sprint 12 T5)

Bestands-Konvention zeigt Inkonsistenz:

- `test_engine_isolation.py`, `test_engine_aggregate.py`,
  `test_health_compute.py`, `test_engine_multivicki_write.py`,
  `test_engine_layer4.py` nutzen `TEST_DATABASE_URL`.
- `test_api_overrides.py` nutzt `DATABASE_URL`.
- `conftest.py:_ensure_test_admin` nutzt `DATABASE_URL`.

Sprint-12-E2E-Tests (`test_sprint12_e2e.py`) mischen beide Welten
(Engine-Tick + HTTP). Loesung: `TEST_DATABASE_URL` als primaere
Skip-Bedingung, `pin_database_url`-Fixture pinnt `DATABASE_URL` =
`TEST_DATABASE_URL` zur Laufzeit + clears `get_settings`-Cache. Eigene
module-scoped `_migrate_and_seed_admin`-Fixture parallel zu
conftest-Fixture.

**Konvention (ab Sprint 12):**
- `TEST_DATABASE_URL` hat Vorrang fuer Engine-Tick- und Pure-DB-Tests.
- `DATABASE_URL` fuer reine HTTP-API-Tests (Settings/App-Init).
- E2E-Verbund-Tests pinnen `DATABASE_URL = TEST_DATABASE_URL` via
  Fixture.
- Konsolidierung der beiden env-Var-Konventionen in einem dedizierten
  Hygiene-Sprint (siehe SPRINT-PLAN.md Backlog).

### 5.49 VARCHAR-Constraint-Pflicht-Check fuer Test-Fixtures (Sprint 12 T7-Hotfix)

Test-Fixtures muessen Schema-Constraints (VARCHAR-Laengen, NOT NULL,
CHECK, FK) respektieren. Bei jeder neuen Test-Helper-Funktion, die
DB-Records erzeugt: Schema-Definitionen aus `models/` pruefen, bevor
String-Felder mit Test-Prefixen + Suffixen befuellt werden.

Anlass: Sprint 12 T7-Hotfix. Sechs Tests in
`test_engine_multivicki_write.py` hatten `Room.number`-Suffixe mit
30 chars, Schema ist `VARCHAR(20)`. Lokal skipped (kein Postgres
auf Win-Host), CI rot mit
``asyncpg.exceptions.StringDataRightTruncationError: value too long
for type character varying(20)``.

Konsequenz fuer neue Test-Helper-Funktionen (`_make_room`,
`_make_device`, `_make_zone`, etc.): Schema-Constraint im
Helper-Docstring als ``# schema_constraint: <Tabelle>.<Spalte> max
N chars`` kommentieren oder analog fuer NOT NULL / CHECK. Plus
Pattern-Beispiel im Docstring (Beispiel-Wert + Char-Count), damit
spaetere Aenderungen das Limit nicht verletzen. Querverweis zu
§5.18 (Sprint 9.10 Vorbote dieser Lesson).

### 5.50 Lokal-DB-Verify-Pflicht fuer neue DB-Test-Dateien (Sprint 12 T7-Hotfix)

Bei jedem neuen Test-File mit ``@pytest.mark.db``,
``pytestmark = pytest.mark.db``, oder DB-Skip-Fixture
(`pytest.skip("TEST_DATABASE_URL nicht gesetzt")`-Pattern): VOR Push
muss das Test-File mit gestartetem Postgres-Container und gesetzter
``TEST_DATABASE_URL`` ausgefuehrt werden. Skipped-Tests in lokaler
Test-Run-Ausgabe sind KEIN Verify-Ersatz — sie verbergen
Schema-Constraint-Verletzungen (§5.49), Migration-Konflikte und
async-Fixture-Bugs.

Setup-Anleitung: ``docs/RUNBOOK.md`` §10i.

Anlass: Sprint 12 T7-Hotfix. 9 CI-Failures in T2 + T5 durch
nicht-lokal-verifizierte DB-Tests. Das Pattern „lokal gruen + CI rot"
ist im Backlog seit Sprint 9.10 (§5.18, §5.19) — Sprint 12 hat es
wiederholt, weil kein Lokal-DB-Setup-Pattern im RUNBOOK dokumentiert
war. Mit §10i jetzt strukturell behoben.

Pre-Push-Backend-Skript (vor Push bei neuen DB-Tests):
```
docker run -d --name heizung-test-db --rm \
  -e POSTGRES_USER=heizung -e POSTGRES_PASSWORD=heizung_test \
  -e POSTGRES_DB=heizung_test -p 5433:5432 \
  --tmpfs /var/lib/postgresql/data:rw,mode=0700,uid=70,gid=70 \
  timescale/timescaledb:latest-pg16 \
  -c timescaledb.enable_job_execution_logging=on
# bereit? eine echte Abfrage, nicht pg_isready — der antwortet beim
# ersten Start dem voruebergehenden Init-Server (RUNBOOK §10i.2)
until docker exec heizung-test-db psql -U heizung -d heizung_test \
  -At -c "SELECT 1" >/dev/null 2>&1; do sleep 1; done
# (PowerShell: $env:TEST_DATABASE_URL=...)
TEST_DATABASE_URL=postgresql+asyncpg://heizung:heizung_test@localhost:5433/heizung_test \
DATABASE_URL=$TEST_DATABASE_URL \
ENVIRONMENT=test ALLOW_DEFAULT_SECRETS=1 \
.venv/Scripts/pytest -q
docker stop heizung-test-db  # nach Session
```

### 5.51 Domain-Invariante einfuehren: Tests an Domain-Wahrheit anpassen, nicht Service schwaechen (Sprint 12a T2)

Wenn ein Sprint eine neue Domain-Invariante einfuehrt (Sprint 12a:
„Override existiert nur in OCCUPIED-Zimmern", AE-58), kollidiert das
mit Bestandstests, die diese Invariante nicht respektieren — in 12a
waren das ~13 Tests in `test_api_overrides.py`, `test_engine_layer3.py`
und `test_sprint12_e2e.py`, die Room ohne Occupancy anlegten und
trotzdem `override_service.create()` riefen.

Naheliegend, aber falsch: Service-Layer-Gate optional machen
(`enforce_occupied=False`), damit Bestandstests gruen bleiben. Das
schwaecht die Domain-Invariante an den Aufrufer aus und verschiebt
die Stabilitaets-Pruefung in die Tests — genau das Doku-Drift-Muster
aus §5.20 (aspirative Kommentare).

Richtig: Fixture-Anpassung gegen Domain-Wahrheit. Test-Setup, das
zu „OCCUPIED-Override anlegen" gehoert, muss eine aktive Occupancy
seeden — das ist der realistische Setup-Default. Variante A in
Sprint 12a T2: minimaler Fixture-Patch (~5 LoC pro Fixture in 3
Files), keine Assertion-Aenderung, keine Service-Schwaechung.

**Regel:** Bei neuer Domain-Invariante mit Backward-Compat-Klausel im
Brief, sind Test-Fixture-Updates die richtige Antwort, NICHT
Service-Optionalitaet. Erste Frage zum Strategie-Chat statt
Eigeninitiative: „Variante A (Fixtures anpassen) oder Service
loosen?".

Sonderfall: ein-zwei Tests, die explizit das VACANT-Verhalten
asserten (Sprint 12a: `test_layer3_no_op_passes_through` + Window-
Tests mit `default_t_vacant=18`), brauchen eigene `vacant_room_id`-
Fixture-Variante.

Querverweis: §5.20 (Doku-Drift), §5.30 (Brief-Luecken), §5.47
(Backward-Compat-Pflicht).

### 5.52 Off-Pipeline-Audit-Pattern mit synthetischer evaluation_id (Sprint 12a T4)

Wenn ein Code-Pfad eine Sicherheits-Entscheidung trifft, die KEINE
Steuer-Wirkung erzeugt (kein Setpoint, kein ControlCommand, kein
Downlink), aber dennoch auditiert werden muss (S3-Auditierbarkeit
aus §0), passt der bestehende `event_log`-Pfad nicht direkt:
`event_log.evaluation_id` ist Primary-Key-Bestandteil und gehoert
zu einer Engine-Tick-Eval.

Pattern aus Sprint 12a T4 (`device_adapter._write_blocked_event_log`):
- Neuer Layer-Enum-Wert `EventLogLayer.MANUAL_OVERRIDE_BLOCKED`
  semantisch off-pipeline, gehoert keiner Engine-Eval-Schleife
- Synthetische `evaluation_id = uuid.uuid4()` pro Skip — gehoert
  keinem Engine-Tick, ist eigenstaendig
- `setpoint_in` und `setpoint_out` bleiben `None` (keine Setpoint-
  Entscheidung getroffen)
- `details` JSONB traegt Kontext-Snapshot (`source: "device_adapter"`,
  `uplink_setpoint: "X.Y"`, …)
- Kein `ControlCommand`-Insert, kein Downlink-Versuch (S4
  Hardware-Schutz)

Anwendungsfaelle:
- Vicki-Drehring in VACANT-Raum (AE-58 OCCUPIED-Gate)
- Vicki-Drehring bei offenem Fenster (AE-52 Window-Gate)

**Regel:** Audit-Konsumenten (Engine-Decision-Panel, Trace-UI) muessen
mit Off-Pipeline-Rows umgehen koennen — sie haben kein
`evaluation_id`-Geschwister mit anderen Layern, sind also einzelne
Inseln im Log. Frontend-Filter sollten sie als separate Kategorie
zeigen (z.B. „Verworfene Drehring-Aktionen") statt sie in den
regulaeren Tick-Trace zu verschmelzen.

Querverweis: §5.23 (Engine-Trace-Konsistenz: alle Engine-Layer
schreiben LayerStep — gilt fuer Engine-Pipeline; diese Lesson ist
das Off-Pipeline-Komplement), AE-55 (JSONB-Sub-Trace-Pattern).

### 5.53 Dual-Source-of-Truth-Risiko bei Status-Feldern (Sprint 12a T5)

Wenn ein Service-Layer eine abgeleitete Status-Wahrheit berechnet
(`occupancy_service.derive_room_status` → `RoomStatus` aus aktiven
Occupancies), darf ein anderer Code-Pfad NICHT parallel das
persistierte Feld direkt lesen — sonst entstehen zwei Quellen-of-
Truth, die in Tests sichtbar werden.

Sprint-12a-Drift: T2 `override_service.create()` ruft
`derive_room_status` (Quelle: Occupancies). Sprint-12a-Test-Fixtures
seeden Occupancy → `derive_room_status` returnt OCCUPIED → Override-
Anlage gelingt. Aber Engine Layer 1 (`rules/engine.py:layer_base_target`)
liest `ctx.room.status` direkt — bleibt VACANT (Room-Model-Default),
weil `sync_room_status` nicht lief. T5-Tests, die OCCUPIED-Layer-1-
Defaults brauchen, mussten Helper `_force_room_status_occupied`
nutzen (testinternes Setup, kein Production-Pfad).

In Production gleichen sich die beiden Quellen via periodischen
`sync_room_status`-Aufruf an — aber: jeder Drift zwischen Cron-
Tick-Latenz und Override-Eingabe ist potentiell falsches Verhalten
(Engine sieht VACANT, Service sieht OCCUPIED).

**Regel:** Status-Felder, die im Service-Layer berechnet werden,
sollten **eine** Quelle-of-Truth haben. Wenn der Engine-Pfad
ebenfalls Status braucht, muss er denselben Helper rufen, NICHT
das persistierte Feld direkt lesen. Backlog B-12a-4: Engine soll
`derive_room_status` nutzen.

**Pflicht im Sprint-Brief:** Wenn neuer Service-Layer-Code ein
Status-Feld als Domain-Wahrheit etabliert (z.B. „Override gilt
nur in OCCUPIED"), Phase-0-Quellcheck muss verifizieren, dass
ALLE Konsumenten der Wahrheit denselben Helper nutzen. Andernfalls
Backlog-Eintrag als Drift-Risiko.

Querverweis: §5.20 (Doku-Drift in Steuerlogik), AE-58 Punkt 2
(OCCUPIED-Gate als zentrale Domain-Invariante).

### 5.54 Playwright page.route() glob-Pattern matchen NICHT zuverlaessig URLs mit Query-String (Sprint 12b T5)

Sprint 12b T5 hat einen Playwright-Test mit folgendem Mock-Pattern
geschrieben:

```typescript
await page.route("**/api/v1/rooms/101/overrides", async (route) => {
  if (route.request().method() === "POST") { ... }
  if (route.request().method() === "GET")  { ... }
});
```

Der Test passte den POST-Request korrekt ab. Aber das nachgelagerte
TanStack-Query-Refetch (`invalidateQueries` → erneuter GET) traf nicht
den Handler — der Refetch-URL war
`/api/v1/rooms/101/overrides?include_expired=true`, und das Glob-Pattern
``**/api/v1/rooms/101/overrides`` matchte ihn nicht. Die Konsequenz:
Playwright fiel auf das zuvor in ``mockBasicAuthAndRoom`` registrierte
Default-Pattern zurueck, das `[]` lieferte — der Test sah keinen
aktiven Override nach dem POST.

**Regel:** Wenn ein Test-Mock URLs mit Query-Strings abdecken muss,
**immer Regex statt Glob** verwenden:

```typescript
await page.route(/.*\/api\/v1\/rooms\/101\/overrides(\?.*)?$/, ...);
```

Das `(\?.*)?$` macht den Query-String optional und erfasst beide
Faelle (mit und ohne Query). Funktioniert deterministisch fuer GET-
Listen mit dynamischen Query-Params (`limit`, `include_expired`,
`zone_id`, ...).

**Diagnose-Pattern bei aehnlichen Bugs:** Wenn ein Mock fuer eine
URL „nur manchmal" greift und der Test mit „Element nicht sichtbar
nach Mutation" timeout-failed, immer pruefen: hat die Folge-URL
Query-Strings? Playwright-Glob `**` matched **nicht** ueber `?` hinweg
in allen Konstellationen — die Doku ist nicht klar zu diesem
Edge-Case, das Verhalten in der Praxis ist „glob nicht zuverlaessig
bei Query-Strings".

Querverweis: §5.51 (Domain-Invariante Tests), §5.10 (build-images.yml
triggert nicht zuverlaessig — analog: Tool-Verhalten weicht von der
Doku-Erwartung ab und braucht Workaround-Pattern).

### 5.55 Skip-Spiegel-Workflow-Pattern verfaelscht gh pr checks (Sprint 12b Lesson)

Symptom: gh pr checks <pr-nr> meldet „lint-and-build success 2s, e2e
success 3s" obwohl ein Frontend-PR mit echten UI-Aenderungen geprueft
werden muesste. Echte Test-Dauer waere 2-4 Minuten.

Ursache: Repo hat zwei Workflow-Files mit gleichem name: „Frontend CI"
und gleichen Job-Namen lint-and-build + e2e:
- .github/workflows/frontend-ci.yml (Real-Workflow, paths:
  [frontend/**, workflow-file])
- .github/workflows/frontend-ci-skip.yml (Spiegel, paths-ignore:
  [frontend/**, workflow-file])

Begruendung Spiegel-Pattern: Branch-Protection erwartet lint-and-build
+ e2e als Required Checks; ohne Spiegel wuerden PRs ohne Frontend-
Aenderungen ewig pending bleiben, weil der Real-Workflow durch Path-
Filter nicht startet. Spiegel meldet sofort success und entsperrt
den Merge.

Bei PRs mit gemischten Files (Frontend + Doku + Backend) laufen beide
Workflows parallel. Da der Skip-Workflow in 2-3s fertig ist und der
Real-Workflow 2-4 Minuten braucht, zeigt ein zu frueh abgesetztes
gh pr checks nur den Skip-Stand. Klassische Reporting-Race-Variante,
verwandt mit §5.10 und §5.25.

Regel: Vor jeder CI-Merge-Entscheidung an einem Frontend-PR:

```
gh run list --branch <feature-branch> --limit 5 --json \
  databaseId,workflowName,event,conclusion,createdAt,updatedAt
```

Pruefen:
1. Es existiert ein Run von frontend-ci.yml (nicht nur -skip.yml)
2. Dieser Run hat conclusion=success
3. Dauer ist plausibel (>30s fuer Frontend-PR mit Code-Aenderung)

Falls Real-Run noch laeuft: warten, nicht auf gh pr checks verlassen.

Diagnose-Befehl bei Verdacht:

```
gh run view <run-id> --log | grep -E "passed|failed|Running"
```

Echter Playwright-Step enthaelt „Running N tests" + „N passed (...m)";
Skip-Step enthaelt nur Echo-Output.

Querverweis: §5.10 (Workflow-Reporting-Race), §5.25 (stale concurrency-
cancel), §5.54 (Playwright route() Glob vs. Regex)

**Nachtrag 2026-09-18 — der Spiegel ist nicht mehr die Standardantwort.**
Beim Setzen von Backend CI und ChirpStack-Tools CI als Pflicht-Checks
stand dieselbe Frage erneut an: ein Pflicht-Check, der wegen eines
`paths`-Filters nicht startet, blockiert jeden PR dauerhaft. Statt zwei
weiterer Spiegel wurde bei beiden Workflows der `paths`-Filter
**entfernt** — sie laufen jetzt auf jedem PR.

Begruendung: ein Spiegel-Paar haelt zwei Listen (`paths` und
`paths-ignore`) von Hand synchron. Laufen sie auseinander, entsteht
genau die Luecke, die der Pflicht-Check schliessen soll — und zwar
unsichtbar, weil der Check gruen meldet. Bei einem Gate, das die
Produktion schuetzt, ist das kein akzeptabler Mechanismus. Der Preis
sind rund 2m40s CI pro PR, der `backend/**` nicht beruehrt.

**Nachtrag 2 vom selben Tag — das Spiegel-Pattern ist abgeschafft.**
Beim Setzen der Pflicht-Checks fiel auf, dass der Frontend-Spiegel nicht
nur schwer zu lesen, sondern unsicher ist. `paths-ignore` ueberspringt
einen Workflow nur, wenn ALLE geaenderten Dateien dem Muster entsprechen.
Bei einem gemischten PR — Frontend und Doku — lief der Spiegel deshalb
**zusaetzlich** zum echten Workflow, und beide meldeten `lint-and-build`
und `e2e`. Welcher den Pflicht-Check erfuellt, entscheidet der zuletzt
gemeldete Status. Dass bisher der echte gewann, lag allein an seiner
laengeren Laufzeit — verzoegert die Warteschlange den Spiegel ueber den
echten Lauf hinaus, ueberschreibt ein Vier-Sekunden-Echo ein rotes
Playwright-Ergebnis. Zufall als Schutzmechanismus.

`frontend-ci-skip.yml` ist geloescht, `frontend-ci.yml` laeuft ohne
`paths`-Filter. Damit hat das Repo **kein** Spiegel-Paar mehr.

**Regel ab jetzt:** Ein Workflow, dessen Job Pflicht-Check ist, laeuft
ohne `paths`-Filter — ausnahmslos. `paths` bleibt nur dort erlaubt, wo
der Workflow **kein** Pflicht-Check ist und ein Lauf echte Nebenwirkungen
haette; im Repo ist das ausschliesslich `build-images.yml` (es pusht
Images ins GHCR und soll nur bei echten Code-Aenderungen bauen).

Die Diagnose-Anleitung oben bleibt als Wissensspeicher stehen: sie gilt
weiterhin fuer die Frage "hat der echte Workflow gelaufen oder nur etwas,
das so heisst" — und das Muster kann in jedem anderen Repo wieder
auftauchen.

**Zweite Regel aus demselben Anlass:** Job-Namen sind repo-weit
eindeutig. Der Status wird unter dem Job-Namen gemeldet, nicht unter dem
Workflow-Namen — zwei Workflows mit einem Job `lint-and-test` erzeugen
einen Pflicht-Check, den ein beliebiger der beiden erfuellt. `backend-ci`
und `chirpstack-tools-ci` hatten genau das; der ChirpStack-Job heisst
seither `chirpstack-lint-and-test`.

### 5.56 Migration-Roundtrip-Tests muessen bei NOT-NULL ohne DB-Default revisionsabhaengig inserten (Sprint 12c Lesson)

Wenn eine Migration eine `NOT NULL`-Spalte hinzufuegt und der
Server-Default direkt danach via `alter_column(server_default=None)`
wieder entfernt wird (Default lebt im ORM-Modell), brechen alle
Raw-SQL-INSERTs in Bestands-Tests, die die neue Spalte nicht
explizit setzen. §5.49 deckt diese Klasse generell ab, aber
**Migration-Roundtrip-Tests sind ein Spezialfall**: sie inserten
absichtlich an unterschiedlichen Revision-Staenden (z.B. bei
`command.downgrade(0014)` ist `room.guest_override_blocked` noch
nicht vorhanden). Pauschales „Spalte ueberall ergaenzen" bricht
dann genau diese Tests in die Gegenrichtung — Spalte existiert
am downgrade-Punkt schlicht nicht.

**Regel fuer neue migrations-erweiternde Spalten:** In den
Roundtrip-Test-Files (`test_migrations_roundtrip.py`) jeden
Raw-SQL-`INSERT` einzeln pruefen:

- INSERT bei `command.upgrade(alembic_cfg, "head")` -> Spalte
  ergaenzen (`guest_override_blocked, false`).
- INSERT bei `command.downgrade(alembic_cfg, "<rev-vor-deiner>")`
  -> Spalte NICHT ergaenzen, kurzer Kommentar warum.

Sprint-12c-Beispiel: Migration `0017_room_guest_override_blocked`,
4 von 6 Raw-SQL-INSERTs in `test_migrations_roundtrip.py` +
`test_manual_override_model.py` mussten erweitert werden, 2
mussten unveraendert bleiben (Tests `test_migration_0015_default_
value_after_upgrade` insertiert bei rev `0014`, `test_migration_
0016_existing_rows_keep_null` insertiert bei rev `0015`).

**Diagnose-Pattern:** Wenn Roundtrip-Test mit `NotNullViolation`
auf die NEUE Spalte failt **am HEAD-INSERT** -> Spalte ergaenzen.
Wenn er mit `column does not exist` failt **am downgrade-INSERT**
-> Spalte entfernen (Fix war zu pauschal).

**Modul-Docstring-Pflicht:** Beide betroffenen Test-Files
bekommen einen §5.49-Hinweis im Header, damit spaetere
Spalten-Ergaenzungen den Mechanismus auf einen Blick verstehen.

Querverweis: §5.18 (VARCHAR-Constraint-Pflicht-Check), §5.49
(Schema-Constraint im Helper-Docstring), §5.50 (Lokal-DB-Verify-
Pflicht).

### 5.57 Tabellen-Header ohne sichtbaren Text sind semantisch blind (Sprint 12c.a UX-Befund)

Sprint 12c.a fuehrte eine schmale Indikator-Spalte ein (Schloss-Symbol
fuer `guest_override_blocked`). Brief-Entscheidung war: Header leer,
Semantik traegt `aria-label` + `title`-Tooltip am Symbol. Erste Live-
Sicht des Hoteliers zeigte: Spalte ist ohne Header semantisch blind.
Tooltip greift nur beim Hover, Screen-Reader-Label am Symbol greift
nur beim Vorlesen einer Body-Zelle. Bei einer Spalten-Tabelle erwarten
Nutzer den Header als primaere Sinngeber-Quelle — er ist das einzige
UI-Element, das ohne Interaktion lesbar ist.

**Regel:** Tabellen-Spalten brauchen sichtbaren Header-Text, auch wenn
die Spalte nur ein Symbol enthaelt. Ausnahmen sind nur fuer Action-
Spalten am Tabellen-Ende erlaubt (Detail-Link, Loeschen-Knopf), wo
Konvention den Header verzichtet — auch dort gerne mit `sr-only`-Label
fuer Screen-Reader.

**Anti-Pattern:** `<th aria-hidden></th>` + `title`-Attribut am Body-
Symbol. Header bleibt fuer Sehende leer, fuer Screen-Reader explizit
versteckt, Tooltip nur Hover-aktiv. Drei Wege blockiert, kein Weg
funktioniert.

**Konkret-Fix Sprint 12c.a:** Header-Text "Uebersteuerung" (Umlaut,
Endkunden-UI), `aria-hidden` entfernt. PR #169, Commit 3a9218d.

**Querverweise:** §5.20 (aspirative Kommentare = Doku-Drift, analog:
versteckte Semantik = UX-Drift), Sprint-12c.a-Brief-Pattern fuer
Vor-Entscheidungen die im Live-Verify kippen koennen.

### 5.58 Device-Queries brauchen Lifecycle-Filter (AE-57, Sprint 13-Hygiene-prep)

AE-57 fuehrt in Sprint 13b das Feld `device.retired_at` ein. Damit
verschiebt sich die Definition von „aktiver Vicki" von `device.is_active`
(historisch) auf `retired_at IS NULL` (ab 13b-Merge). Bis dahin gilt
`is_active` als Uebergangs-Filter (siehe AE-57 Entscheidung 2).

**Regel:** Jede Query, die `device`-Rows liest und an Engine,
Downlink-Dispatch oder Health-Aggregation weitergibt, MUSS aktive
Devices filtern. Aktuelle Quelle: `Device.is_active.is_(True)`. Nach
Sprint-13b-Merge: `Device.retired_at.is_(None)` ueber zentralen Helper
`get_active_devices_for_zone()`.

**Begruendung (S4 Hardware-Schutz):** Ein nicht-gefilterter Read
nach Retire+Pair-New trifft beide Rows (alter + neuer Vicki desselben
Heizkoerpers). Engine wuerde dann zwei widerspruechliche Downlinks an
zwei ChirpStack-DevEUIs senden — alter Vicki ist physisch entfernt,
neuer Vicki bekommt korrekt Setpoint, aber `control_command`-Tabelle
zeigt einen fehlgeschlagenen Downlink, der einen Alarm triggert.

**Anti-Pattern:**
```python
# FALSCH (greift auf retired Devices zu)
devices = await db.execute(
    select(Device).where(Device.heating_zone_id == zone_id)
)
```

**Richtig:**
```python
# UEBERGANG (bis Sprint 13b-Merge)
devices = await db.execute(
    select(Device).where(
        Device.heating_zone_id == zone_id,
        Device.is_active.is_(True),
    )
)

# NACH Sprint 13b (zentraler Helper)
devices = await get_active_devices_for_zone(db, zone_id)
```

**Pflicht-Stellen in Sprint 13b:** Migration 0018 + Umstellung der
5 Read-Stellen aus Phase-0-Bericht §L
(`tasks/engine_tasks._get_devices_for_zone`,
`rules/engine.layer_device_detached`,
`rules/window_state.detect_open_window_zones`,
`api/v1/devices`-Listen-Endpoint, plus `_device_room_id`/
`_device_zone_id`-Helper). Pflicht-Test pro Stelle: nach Retire-
Simulation darf der retired Row im Query-Result NICHT vorkommen.

**Querverweise:** AE-57 (Master-ADR Device-Lifecycle), AE-58
(Override-Modell, zone-aware Layer 3), §5.45 (Audit-Action-Konventionen).

### 5.59 freezegun greift nur auf Test-Body, nicht auf Fixture-Body (B-FlakyTime-2, Sprint 13-Hygiene-Followup)

`@freeze_time("...")` als Decorator auf einer Test-Funktion friert
die Zeit nur waehrend der Test-Body-Ausfuehrung ein. Pytest-Fixtures,
die der Test als Parameter erhaelt, werden VORHER evaluiert — mit
Real-Time, NICHT mit Frozen-Time.

**Symptom:** Test passt am Merge-Tag, schlaegt am naechsten Tag fehl.
Diagnose-Beweis: Fixture berechnet `Occupancy.check_in =
datetime.now(tz=UTC) - 2h`. Test-Body sieht via `@freeze_time` einen
Zeitpunkt, der vor `check_in` liegt — `derive_room_status` gibt
`RoomStatus.reserved` zurueck statt `occupied`, `AE-58`-Gate raised
`RoomNotOccupiedError`.

**Regel:** Wenn ein Test mit `@freeze_time` arbeitet UND Fixtures
nutzt, die zeit-abhaengige Werte in die DB schreiben
(`Occupancy.check_in/check_out`, `SensorReading.created_at`,
`ManualOverride.expires_at`, etc.), muessen diese Fixtures absolute
Datumswerte verwenden, NICHT `datetime.now(tz=UTC)`.

**Pattern:**

```python
# Modul-Top:
FROZEN_NOW = datetime(2026, 5, 22, 12, 0, 0, tzinfo=UTC)

@pytest_asyncio.fixture
async def room_id(db_session):
    occ = Occupancy(
        check_in=FROZEN_NOW - timedelta(hours=2),
        check_out=FROZEN_NOW + timedelta(days=2),
    )
    ...

# Test-Body mit gleicher FROZEN_NOW:
@freeze_time("2026-05-22T12:00:00Z")
async def test_xy(room_id):
    ...
```

**Anti-Pattern:**

```python
# FALSCH (Fixture nutzt Real-Now)
@pytest_asyncio.fixture
async def room_id(db_session):
    now = datetime.now(tz=UTC)   # <-- Real-Time, schluepft an freeze_time vorbei
    occ = Occupancy(check_in=now - timedelta(hours=2), ...)
```

**Naming-Hygiene zusaetzlich:** Suffix-Generierung in Fixtures auf
`uuid.uuid4().hex[:N]` umstellen, NICHT `datetime.now().strftime(...)`.
Tageszeit-basierte Suffixe haben Parallel-Test-Race-Potenzial.

**Nachtrag 01.11.2026 — absolute Zeitwerte *ohne* eingefrorene Uhr sind
kein halber Schutz, sondern ein Ablaufdatum.**

`test_soll_je_zone.py` trug im Modul-Docstring den Satz „§5.59: alle
Zeitpunkte sind **absolute** Werte gegen ``FROZEN_NOW``" — und keinen
einzigen `freeze_time`. Die Hälfte der Regel war befolgt, die andere
nicht, und die Datei war damit **auf einen Tag datiert**: der Lesehelfer
`latest_hard_clamp_zone_setpoints` vergleicht gegen ein Frischefenster von
einer Stunde (`datetime.now(tz=UTC) - _HARD_CLAMP_FRESHNESS`), die
Testzeile lag bei `FROZEN_NOW - 1 min`. Am 31.10.2026 war das eine Minute
alt, am 01.11.2026 um dieselbe Uhrzeit **25 Stunden**. Zwei von elf Tests
sind über Nacht rot geworden, ohne dass jemand eine Zeile geändert hatte —
und sie haben die Sammel-Freigabe von drei PRs blockiert.

**Warum §5.59 das nicht schon abdeckte.** Dort geht es um Fixtures, die
`datetime.now()` benutzen und deshalb an `freeze_time` vorbeirutschen —
also um **relative** Werte bei eingefrorener Uhr. Hier war es genau
umgekehrt: **absolute** Werte bei laufender Uhr. Beide Fassungen haben
dieselbe Wurzel — zwei Zeitquellen in einem Test —, und die Regel ist
deshalb in **beide** Richtungen zu lesen.

**Die Probe, und sie kostet dreißig Sekunden:** `FROZEN_NOW` auf ein
anderes Datum setzen und die Datei noch einmal laufen lassen. Bleibt sie
grün, hängt sie nicht am Kalender. Wird sie rot, gibt es eine zweite
Zeitquelle — und die ist zu finden, nicht zu umgehen. Dieselbe Probe
gehört zu jedem neuen Test, der einen **Zeitraum** prüft: Frischefenster,
Nachtfenster, TTL, „die letzten N Stunden".

**Zum Audit dieser Klasse** (§5.79): dass die Suite heute sonst grün ist,
heißt nicht, dass keine weitere Datei datiert ist — nur, dass ihr Fenster
heute noch passt. Wer eine solche Datei anfasst, macht die Probe oben.
Eine Suche über alle Dateien auf einmal findet die Klasse nicht, weil das
Muster nicht im Test steht, sondern in der **Beziehung** zwischen Test und
abgefragtem Fenster.

**Dritter Fall, 21.11.2026 — und er zeigt, wann „Uhr einfrieren" keine
Option ist.** `test_deploy_pull_aufraeumen.py` ist über Nacht rot
geworden, in einem PR, der weder den Test noch das geprüfte Skript
anfasst. Die Fixture-Liste trug die Erstellungsdaten, mit denen sie am
14.11. geschrieben wurde; `develop-aaaaaaa` stand auf dem 13.11. und war
damals „gestern, bleibt also". Das Skript löscht, was älter als sieben
Tage ist — am 21.11. war derselbe Wert acht Tage alt, und die Zusicherung
„der junge Tag bleibt" fiel. Erster roter Tag war mit
`date -d "7 days ago"` **auf den Tag berechenbar**: der 21.11.

**Der Unterschied zum Nachtrag oben:** dort wäre `freeze_time` die Lösung
gewesen. Hier nicht — die Grenze entsteht **in einem anderen Prozess**
(`deploy-pull.sh` ruft `date -d`), und eine eingefrorene Python-Uhr
erreicht ihn nicht. Dann bleibt nur die Umkehrung: der Test rechnet seine
Daten aus **derselben echten Uhr** und sagt **Alter statt Datum**
(`_vor(1)`, `_vor(45)`, `_vor(90)`).

**Regel:** Wer prüft, wie ein Fremdprozess ein Alter beurteilt, schreibt
kein Datum in die Fixture. Und die Abstände zur Grenze gehören mit
Luft gewählt — ein Wert genau auf der Grenze prüft, wie der Vergleich
rundet, nicht, was der Mechanismus tut.

**Querverweise:** B-FlakyTime-1 (Hygiene-Sprint `d2d5311`), B-FlakyTime-2
(Folge-Hot-Fix), §5.58 (Device-Lifecycle-Filter, andere Lesson aus
demselben Sprint-Block), §5.55 (ein grüner Lauf, der nichts geprüft hat —
hier die Umkehrung: ein roter Lauf, der nichts gefunden hat), §5.79 (ein
Audit gilt nur für den Stand, den es gesehen hat).

### 5.60 Race-Schutz via UPDATE-WHERE-Clause statt Python-Pre-Check (Sprint 13b.1 T5)

Service-Funktionen, die einen DB-Row exklusiv reservieren (z.B.
``replace_device``: ein Pool-Vicki darf nur einmal gleichzeitig in
eine Zone wandern), brauchen Race-Schutz auf DB-Ebene, nicht in
Python.

**Anti-Pattern (race-anfaellig):**

```python
# 1. Python liest State
new = await session.get(Device, new_pool_device_id)
if new.heating_zone_id is not None:
    raise PoolDeviceUnavailable(...)   # <-- stale-read moeglich

# 2. Python schreibt State
new.heating_zone_id = target_zone_id
```

Postgres-Default-Isolation READ COMMITTED zeigt jedem Reader den
zuletzt committeten Zustand. Zwei parallele Sessions koennen die
Pool-Cell beide als ``NULL`` lesen, beide passieren den Pre-Check,
beide schreiben — der Letzte gewinnt, der Erste sieht keinen Fehler.

**Richtig (race-safe):**

```python
# Pre-Check fuer klare Fehlermeldung bleibt (UX), aber der echte
# Wachposten ist die UPDATE-WHERE-Clause:
reserve_stmt = (
    update(Device)
    .where(Device.id == new_pool_device_id)
    .where(Device.heating_zone_id.is_(None))    # <-- atomare Pruefung
    .where(Device.retired_at.is_(None))          # <-- in derselben WHERE
    .values(heating_zone_id=target_zone_id)
    .returning(Device.id)
)
result = await session.execute(reserve_stmt)
if len(result.fetchall()) != 1:
    raise PoolDeviceUnavailable(
        "rowcount=0 -> parallel vergeben (race-Schutz)"
    )
```

Postgres serialisiert den ``UPDATE`` am Row-Lock. Der zweite UPDATE
findet keine matching Row mehr (WHERE-Clause schliesst die nun
nicht-mehr-NULL-Pool-Cell aus) und liefert ``rowcount=0``.

**Regel:** Pre-Check (Python-Read) liefert die klare Fehlermeldung,
``UPDATE``-WHERE-Rowcount-Check ist die race-safe Wachposten-Stelle.
Beide Schichten sind komplementaer — Pre-Check ist NICHT verzichtbar
(sonst kommt im typischen Pfad nur ``rowcount=0`` an, ohne Hinweis
**warum**).

**Test-Pattern fuer Race:** Zwei eigene ``AsyncSession``-Instanzen
aus ``async_sessionmaker(engine)``, beide rufen das Service via
``asyncio.gather(...)``. Sequentielles Setup committen (sonst sehen
die Race-Sessions die Test-Rows nicht via DB), Race-Assertion: genau
einer der zwei Aufrufe ist ``"ok"``, der andere
``PoolDeviceUnavailable``. Cleanup via FK-sicher sortiertes
``DELETE`` (Pflicht — Test commited, Rollback nicht greifbar).

**Querverweise:** AE-40 (Engine-Lock im Datenpfad analog),
§5.39 (DB-Tests gegen globalen Compute-Task — own_ids-Filter-Pattern),
AE-57 Entscheidung 6 (Tausch-Audit), STATUS §2au, Service-Pattern in
``services/device_service.py:replace_device``.

### 5.61 Live-Verify async-Services brauchen `await session.commit()` explizit (Sprint 13b.1 T7)

Services im Repo committen **bewusst nicht** — die Transaktions-
Verantwortung liegt beim FastAPI-Endpoint-Handler. Pattern aus
``replace_device``/``retire_device``:

```python
# Service mutiert + flush, KEIN commit:
async def replace_device(session, ...):
    old.retired_at = now
    await session.flush()
    await record_business_action(...)
    await session.refresh(old)
    return old   # Caller committed
```

Beim Live-Verify per ``docker exec deploy-api-1 python -c "..."``
gibt es **keinen** FastAPI-Handler, der committed. Wer den Service
nackt aufruft, sieht in der DB **nichts** nach dem ``with``-Block-
Exit — die Transaktion wird beim Garbage-Collect der Session
zurueckgerollt.

**Richtig (Live-Verify-Wrapper):**

```python
import asyncio
from heizung.db import SessionLocal
from heizung.services.device_service import replace_device

async def _main():
    async with SessionLocal() as s:
        d = await replace_device(s, old_device_id=3, new_pool_device_id=5)
        await s.commit()             # <-- expliziter Commit
        print(f"retired_at={d.retired_at}")

asyncio.run(_main())
```

**Regel:** Bei jedem direkten Service-Aufruf ausserhalb des FastAPI-
Stacks (Live-Verify, CLI-Skripts, manuelle Datenmigrationen) MUSS
``await session.commit()`` explizit vor dem ``async with``-Exit
stehen. Sonst Rollback ohne Fehlermeldung — typischer
"funktioniert lokal in den Pytest-Tests, schreibt aber auf
heizung-test nichts"-Bug.

Sprint-13a-Scripts (``pair_devices``) committen bewusst via
``await session.commit()`` am Ende ihrer ``_cmd_import``-Funktionen.
Sprint-13b.1-Services nicht — der Endpoint committed. Live-Verify-
Doku (RUNBOOK §10j, T7-Block) muss das Wrapper-Pattern explizit
zeigen, sonst replizieren Tester den Bug.

**Querverweise:** §5.59 (Race-Schutz UPDATE-WHERE), STATUS §2au
T7-Schritt-6/7/8, ``services/device_service.py``-Docstrings
("Caller committed die Transaktion").

### 5.62 DB-Schema gegen Brief-Annahme verifizieren bevor Tests + Doku festgelegt werden (Sprint 13b.1 T7)

Live-Verify-Befund 2026-05-23: erste Service-Tests in T5 nutzten
zunaechst ``audit["details"]`` zum Audit-Row-Verify, obwohl die
``business_audit``-Tabelle aus Sprint 9.17 (AE-50) die Spalten
``old_value JSONB`` + ``new_value JSONB`` hat, **nicht** ``details``.
Die Sprint-13b.1-Brief-Skizze (T5 + RUNBOOK §10j curl-Beispiel)
hatte ``details JSONB`` als Annahme — falsch. Auffallen kann das
nur im Live-Verify, wenn Tests auf Service-Code (nicht Schema)
zielen und der Test-Assert auf ``audit.new_value["new_device_id"]``
zugreift.

**Regel:** Vor dem Schreiben von Tests/RUNBOOK-Doku ueber bestehende
DB-Tabellen-Spalten:

```bash
docker exec deploy-db-1 psql -U heizung -d heizung -c "\d <table_name>"
```

oder lokal:

```bash
docker exec heizung-test-db psql -U heizung -d heizung_test -c "\d <table_name>"
```

Spalten-Namen + Typen verifizieren. Wenn die Sprint-Brief-Skizze
einen anderen Namen verwendet als das echte Schema, ist die Skizze
falsch — nicht das Schema. Phase-0-Quellcheck-Pflicht aus §5.43
(Brief-Annahmen via grep belegen) gilt analog fuer DB-Tabellen.

**Folge-Pflicht:** Bei Live-Verify-Befund "Doku-Sprache passt nicht
zu Schema" ist die Doku zu korrigieren (RUNBOOK + ADR + STATUS),
**nicht** das Schema. Sprint-13b.1 T7-Followup-Doku-Commit
korrigiert das in einem chore-Branch + PR.

**Querverweise:** §5.43 (Brief-Annahmen via grep belegen — analog
fuer DB-Schemas), §5.20 (aspirative Kommentare als Doku-Drift),
``services/business_audit_service.py`` (echte Schema-Source),
``backend/alembic/versions/0014_auth_and_business_audit.py``
(Migration mit Schema-Definition).

### 5.63 Backend-Schema-Change-Sprints brauchen expliziten Frontend-Type-Spiegel-T-Block (Sprint 13b.2 T1.c-prep)

Bei Sprint-Briefs, die ein Backend-Schema aendern (Spalte droppen,
Spalte umbenennen, neue Pflicht-Felder), reicht der reine Backend-
Sprint NICHT — der Frontend-TypeScript-Type-Spiegel zum Schema
muss explizit als eigener T-Block im NACHFOLGENDEN Frontend-
Sprint stehen, sonst sind die Konsumenten broken bis zur Hygiene-
Aufraeumung.

Anlass: Sprint 13b.1 (AE-57) hat ``device.is_active`` gedropped
und ``retired_at`` etc. ergaenzt. Sprint-13b.2-Brief T8 erwaehnte
zwar die CLAUDE.md-§5.58-Lesson ("is_active-Uebergang abgeschlossen
— komplett gedropped"), aber **kein** T-Block deckte den
Frontend-Type-Touch ab. Konsequenz: zwischen 13b.1-Merge und
13b.2-T1.c-prep zeigte die heizung-test-UI ALLE Devices als
"Eingerichtet: nein" (undefined-Property → falsy → cancel-Icon).
Live-UX-Bug ueber drei Tage, gefangen erst beim Phase-0-Check vor
T1.c-Implementation.

**Regel:** Bei jedem Sprint-Brief, der Backend-Schema-Felder
betroffener Frontend-Konsumenten aendert oder droppt, muss der
NACHFOLGENDE Frontend-Sprint einen expliziten T-Block enthalten:

   T<N>.X — types.ts-Lifecycle-Spiegel zum Backend-Schema
   <Migration> (XXXX): <Feld> drop/add + Konsumenten-Liste
   aus ``grep -rn "<feld>" frontend/src/``

Dieser T-Block ist Pflicht-Stop, nicht Auto-Continue. Konsumenten-
Liste muss vor Implementation komplett sein (analog §5.30
Auth-Endpoint-Inventar).

**Pflicht im Backend-Schema-Change-Sprint-Brief selbst:** Im
"Out of Scope" / "Folge-Sprint"-Abschnitt explizit nennen
"Frontend-Type-Spiegel kommt in Sprint <N+1> T<X>", damit der
Strategie-Chat den Brief des Folge-Sprints korrekt aufsetzt.

**Pflicht im Frontend-Folge-Sprint-Brief:** Im T-Block selbst
zumindest die `types.ts`-Datei + die globale grep-Anweisung
nennen. Brief T8-Doku-Verweis (CLAUDE.md-Lesson-Eintrag) alleine
reicht NICHT, weil Doku-Update ohne Code-Change die Konsumenten
broken laesst.

**Querverweise:** §5.30 (Auth-Sprints alle Endpoints absichern,
nicht nur mutierende — analoge Brief-Luecken-Klasse), §5.43
(Brief-Annahmen via grep belegen), §5.58 (Device-Queries brauchen
Lifecycle-Filter — gleiche AE-57-Familie, Backend-Seite).

### 5.64 Backend-Exceptions im Frontend brauchen maschinen-lesbaren Diskriminator (B-Sprint13b2-4)

Wenn ein Backend-Endpoint mehrere Fehler-Subtypen unter demselben
HTTP-Status liefert (z.B. 409 fuer PoolDeviceUnavailable +
DeviceStateError + SelfReplacementError), muss der Diskriminator als
strukturiertes Feld im Response-Body kommen — ``error_code`` als
Top-Level-Sibling neben ``detail``:

```json
{"detail": "<human-readable message>", "error_code": "POOL_DEVICE_UNAVAILABLE"}
```

String-Pattern-Match auf ``detail`` im Frontend ist fragil gegen
Backend-Wording-Refactor und bricht silent.

**Anlass:** Sprint 13b.2-Frontend hatte Regex-Konstanten
``RE_POOL_UNAVAILABLE`` + ``RE_DEVICE_STATE`` in
``ReplaceDeviceDialog``, weil Backend-Schema 13b.1 keinen
Diskriminator lieferte. B-Sprint13b2-4 (2026-05-24) hat das mit
``LifecycleError``-Hierarchie + app-weitem FastAPI-Handler +
Frontend-Type-Guard ``getErrorCode`` geloest.

**Regel fuer neue Sprints:** Bei jedem Endpoint, der mehrere
Backend-Exceptions pro Status-Code wirft, von Anfang an mit
``error_code``-Feld arbeiten. Refactor im Nachgang kostet 2-3 h
zusaetzlichen Aufwand (T1-T7 in B-Sprint13b2-4).

**Pflicht-Vorsichts-Punkt im Brief:** bei Schema-Erweiterung im
Response-Body immer pruefen ob der Frontend-Fetch-Wrapper das neue
Feld durchreicht. T4-Discovery in B-Sprint13b2-4: ``client.ts``
hatte ``body.error_code`` verworfen (extrahierte nur ``body.detail``),
ohne Anpassung waere der Diskriminator nie im Dialog-Catch
angekommen. Vor jeder ``error_code``-Aenderung: ``grep`` auf
``apiClient.*detail`` und ``ApiError``-Type-Definition.

**Querverweise:** AE-59 (Schema + Konvention), §5.30 (Brief-Luecken-
Klasse), §5.63 (Backend-Schema-Change-Sprints brauchen Frontend-
Type-Spiegel — Familie).

### 5.65 Hotelier-Konfigurations-Zeiten sind Lokal-Zeit, Engine konvertiert UTC->Lokal vor Vergleich (B-10-4-Fix)

Hotelier-konfigurierbare Zeit-Felder in der UI (``night_start``,
``night_end``, kuenftige Schedule-Profile, Wochentags-Plaene) sind
**immer als Lokal-Zeit des Hotels gemeint**, nicht als UTC. Spalten-
Typ ist ``Time`` ohne TZ (wall-clock-Intent), Persistenz ist OK so.

**Falle:** Engine speichert + rechnet in UTC (``datetime.now(tz=UTC)``,
TIMESTAMPTZ-Spalten). Wer einen Vergleich gegen die Lokal-Konfig
schreibt und ``now.time()`` direkt verwendet, vergleicht UTC-Wallclock
gegen Lokal-Wallclock → konstanter 1-2h-Offset je nach Sommer-/
Winterzeit. Bug ist Bestandteil-uebergreifend (bricht nicht beim DST-
Wechsel, sondern war schon vorher falsch und springt am DST-Wechsel
nur sichtbar um 1h).

**Pattern:**

```python
from zoneinfo import ZoneInfo

# ctx.timezone = "Europe/Vienna" aus global_config.timezone, geladen
# in _load_room_context mit defensivem Fallback DEFAULT_HOTEL_TIMEZONE.
local_now = now.astimezone(ZoneInfo(ctx.timezone))
local_t = local_now.time()
if _is_in_night_window(local_t, night_start, night_end):
    ...  # Setback aktiv
```

**Anti-Pattern:**

```python
now_t = now.time()   # UTC-Wallclock!
if _is_in_night_window(now_t, night_start, night_end):
    ...  # FALSCH — vergleicht UTC gegen Lokal-Konfig
```

**Regel fuer kuenftige Engine-Erweiterungen:** Jedes neue Hotelier-
konfigurierbare Zeit-Feld (Schedule-Profil, Wochenend-Plan, etc.)
muss durch denselben Konversionspfad. Pflicht-Stop im Sprint-Brief:
Phase-0-Quellcheck verifiziert dass kein ``.time()`` auf UTC-now ohne
``.astimezone(ZoneInfo(...))`` davor verwendet wird.

**DST-Wechsel ist DAS Trigger-Event** fuer Sichtbarkeit dieser
Bug-Klasse: Hotelier nimmt am Wechseltag eine ploetzliche 1h-
Verschiebung der effektiven Setback-Zeit wahr — aber die Wurzel-
Ursache ist nicht DST, sondern dass Engine in UTC vergleicht.
``ZoneInfo`` handelt den DST-Wechsel transparent (Test
``test_temporal_night_setback_dst_transition`` belegt das).

**Querverweise:** AE-60 (TZ-Handling-Konvention), B-10-4 Phase-0-Audit
(``docs/features/2026-05-25-b-10-4-dst-phase0-audit.md``), §5.59
(Time-Logic-Klasse — verwandtes Fixture-Drift-Pattern bei freezegun).

### 5.66 Multi-Badge-Cells brauchen feste Grid-/Tabellen-Slots (Sprint 14a.1)

UI-Cells, die mehrere inhaltsabhängig-breite Komponenten nebeneinander
rendern (z. B. Badge + Badge mit variabler Subline), brauchen feste
Grid-/Tabellen-Slots — niemals einen geteilten Inline-Flex-Slot.

Anlass: Sprint 14a hatte in der ``/devices``-Liste HardwareStatusBadge
(``variant="detailed"`` mit zustands-abhängiger Subline „Zuletzt: …" bzw.
„noch nie") **und** ZoneHealthBadge in einer gemeinsamen Status-Zelle
(``flex gap-3``). Die variable Hardware-Badge-Breite verschob die
Zone-Pille → optische Spalten-Drift, sichtbar erst im Cowork-Befund.

Fix (14a.1, PR #187): Spalten-Split in zwei eigene ``<td>``
(``device-hardware-cell`` / ``device-zone-cell``), Wrapper
``overflow-x-auto`` für Mobile.

**Regel:** Bei Cross-Sicht-UI mit Multi-Badge-Konsum **vor** dem T-Plan
klären, ob die Badges semantisch in dieselbe oder in getrennte Spalten
gehören. Inhaltsabhängige Breiten + geteilter Inline-Slot = Drift-Garant.

**Querverweis:** Sprint 14a.1 (PR #187), AE-61 (Geräte-Seiten read-only).

### 5.67 Tag mit Deploy-Stall ist erlaubt, aber „Live-Verify pending" ist Pflicht (Sprint 14a.1)

Tag-Setzung bei aktivem Deploy-Stall ist zulässig, **wenn** der Code-Stand
anderweitig solide verifiziert ist (lokale Tests + lokale Cowork-Begehung).
Pflicht: der STATUS-Eintrag markiert **explizit** „Live-Verify pending" und
benennt den Stall-Anlass.

Hintergrund: Ein Tag ist ein Repo-Marker, **keine** Live-Garantie. Ohne
expliziten „pending"-Vermerk übernimmt der nächste Sprint-Brief den Tag als
„ist live" → Folge-Annahmen auf Sand (z. B. Cowork-Begehung gegen einen
Server, der noch den alten Stand zeigt).

Anlass: Sprint 14a.1 — Tag ``v0.1.19a.1-cross-sicht-hotfix`` 2026-05-27
gesetzt, während heizung-test seit 2026-05-23 auf altem Deploy-Stand hängt
(Block-A-Stall). Lokale Cowork-Begehung war grün; produktive Verifikation
nachgezogen nach Block-A-Resolution.

**Regel:** Tag ohne produktive Live-Verify → STATUS-Eintrag MUSS „Live-Verify
pending" + Stall-Anlass tragen, und der Folge-Brief erbt diese offene Pflicht.

**Querverweis:** Sprint 14a.1 (Tag 2026-05-27 mit Block-A-Stall), §5.7
(deploy-pull Silent-Fail), §5.11 (Pull nicht beweisend).

### 5.68 Operative Server-State-Aussagen sind Behauptungen, keine Befunde (Block-A 2026-05-27)

Claude-Code-Sessions können stale Annahmen aus früheren Sitzungen oder
Halluzinationen als operative Fakten in den aktuellen Kontext einbringen.
Aussagen wie „Deploy hängt seit X", „Container Y ist down", „Migration Z
lief nicht" sind **Behauptungen, keine Diagnose-Befunde**.

Der Strategie-Chat (und jede Brief-Verfassung) muss bei jeder operativen
Aussage zum Server-State **Diagnose-Outputs einfordern** (`journalctl`,
`systemctl`, `docker compose ps`, `git rev-parse HEAD`), bevor die Aussage
als Fakt in Briefe oder Sprint-Pläne einfließt.

Anlass: Block-A-Diagnose 2026-05-27. Eine Claude-Code-Behauptung
„heizung-test hängt seit 2026-05-23 (Deploy-Stall)" hat Sprint 14a.1 in einen
unnötigen „Live-Verify pending"-Stop versetzt. Read-only-Diagnose (A1–A7)
zeigte: deploy-pull-Timer lief lückenlos `status=success`, Server-HEAD =
develop-HEAD, Frontend HTTP 200 — **kein Stall, Phantom-Befund**, ~30 Min
Aufmerksamkeit verbrannt.

**Regel:** „Live-Deploy bestätigt" UND „Deploy hängt" sind beide
verifikationspflichtig — nicht die eine blind glauben und die andere blind
fürchten. Server-Reality schlägt Session-Gedächtnis.

**Querverweis:** Block-A-Diagnose 2026-05-27
(`docs/operations/2026-05-27-block-a-deploy-stall-diagnose.md`), §5.67 (Tag
mit echtem Deploy-Stall — bleibt gültig; wurde hier auf eine falsche Annahme
aufgesetzt), §5.7/§5.11 (echte Deploy-Fehlerbilder).

### 5.69 Bestand-Komponente einbetten: erst Phase-1-Sub-Audit, sonst Link-out (Sprint 14b)

Wenn eine fachlich neue UI-Komponente eine bestehende, voll funktionsfähige
Bestand-Komponente **einbetten** soll, vor der Implementation ein Phase-1-
Sub-Audit der Bestand-Komponente machen:

- **Card-Chrome** (eigene Border/Padding/Heading) — kollidiert mit dem neuen
  Container?
- **State-Plumbing-Bedarf** (Hooks, Refs, Context, Props wie `isWindowOpen`/
  `lastEvalTime`) — muss der Parent Daten neu beschaffen/duplizieren?
- **Tab-/Container-Annahmen** — geht die Komponente von einem bestimmten
  Layout-Kontext aus?

Bei Kollision: **STOP + Strategie-Chat-Drift-Resolution, KEIN Eigen-Refactor**
der Bestand-Komponente (besonders wenn deren Tests in anderen Sprints liegen).
**Link-out** (CTA, der auf die bestehende, voll funktionale Sicht verweist —
z. B. Tab-Wechsel) ist oft die saubere Lösung, wenn der Bestand voll
funktioniert und nur die **Sichtbarkeit** erweitert werden soll.

Anlass: Sprint 14b. `ManualOverrideZoneCard` (Übersteuerung-Tab, Sprint 12b)
sollte als Footer in die neue `ZoneCard` eingebettet werden. P1-Sub-Audit
zeigte: eigene Card-Chrome + Zonen-Heading (Karte-in-Karte) **und** Bedarf an
`isWindowOpen`/`lastEvalTime` (AE-52, via `useEngineTrace`) — Einbettung hätte
einen Refactor der nicht-zu-refaktorierenden Komponente + Plumbing-Duplikat
erzwungen. Lösung (AE-62): Link-out-CTA „Wunschtemperatur setzen →" auf den
Übersteuerung-Tab; aktiver Override read-only via `useZoneOverride`.

**Querverweis:** Sprint 14b (PR #191), AE-62, P1-Sub-Audit-Befund
`ManualOverrideZoneCard`.

### 5.70 PowerShell-Here-Strings sind nicht backtick-sicher (Sprint 14c Phase-0)

`@"..."@`-Here-Strings in PowerShell interpretieren Backticks als
Escape-Zeichen. Ein PR-Body mit Markdown-Code-Fences (drei Backticks)
oder Inline-Code zersplittert beim Übergeben an `gh pr create --body`
in Einzelargumente und schlägt mit `unknown arguments … please quote
all values that have spaces` fehl.

**Lösung:** PR-Bodies (und allgemein native-Tool-Argumente), die
Backticks, Umlaute oder Sonderzeichen enthalten, immer via
`--body-file <utf8-datei>` übergeben. Temp-Datei nach Erfolg entfernen.

**Anti-Pattern:**

```powershell
gh pr create --body @"
... ```code``` ...
"@   # bricht — Backticks werden als Escape interpretiert
```

**Pattern:**

```powershell
# Datei BOM-frei schreiben (Write-Tool oder UTF8Encoding $false, §5.3),
# Set-Content -Encoding UTF8 schreibt UTF-8 MIT BOM — gh toleriert es,
# aber BOM-frei ist sauberer.
gh pr create --base develop --title "..." --body-file pr-body.md
Remove-Item pr-body.md -Force
```

Anlass: Sprint 14c Phase-0 PR #193 — erster `gh pr create`-Versuch mit
`@"..."@`-Body (Markdown-Code-Fences) zersplitterte in Einzelargumente;
zweiter Versuch via `--body-file` lief sauber durch.

**Querverweis:** §5.3 (PowerShell-Encoding/Escaping-Familie, BOM-Falle),
§5.6 (Befehl-Trennung), Sprint 14c Phase-0 (PR #193).

### 5.71 Vicki kommt nach Reboot mit gedriftetem Setpoint + fcnt-Reset (Sprint 15a/15c)

Beobachtet 2026-05-28 (Sprint 15a Live-Test) und behoben in Sprint 15c
(AE-63): Ein Vicki, der nach Batteriewechsel oder Power-Cycle wieder
online kommt, hat **drei** beobachtbare Hardware-Eigenheiten:

1. **fcnt-Reset:** LoRaWAN-Frame-Counter startet wieder bei `0..n`
   (Vicki persistiert FCntUp nicht über den Boot). Erster Frame nach
   Reboot hat `fcnt = 0`, zweiter `1`, usw. Tagealte Pre-Reboot-Frames
   in `sensor_reading` haben dagegen vierstellige fcnt-Werte
   (z. B. 4338).
2. **Setpoint-Drift:** Der interne Vicki-Setpoint nach Reboot ist der
   letzte vor dem Reboot gespeicherte Drehring-Wert ODER der Werks-
   Default — er weicht typischerweise mehrere Grad vom Engine-Sollwert
   ab. Das ist kein neuer Drehring-Akt, sondern eine Drift-Adoption
   des alten Werts.
3. **Auto-Detect-Trigger:** Der seit Sprint 9.9 (AE-45) etablierte
   Auto-Detect-Pfad in `device_adapter.handle_uplink_for_override`
   sieht "Uplink-Setpoint ≠ letzter Engine-Send" und würde diesen
   Wert als `source=DEVICE`-Override mit `expires_at=next_checkout_at`
   adoptieren (M1: Zimmer heizt bis zu 7 Tage nicht nach).

**Konsequenzen für Code-Änderungen:**

- **Reboot-Gate in `device_adapter`** ist ab AE-63 Pflicht-Bestandteil
  des Auto-Detect-Pfads. Vor jeder neuen Logik, die DEVICE-Overrides
  schreibt, prüfen, dass der Reboot-Gate vorher greift (Reihenfolge:
  detect_user_override → room_id → Reboot-Gate → Block/OCCUPIED/Window).
- **fcnt-Persistenz lebt in `sensor_reading.fcnt`** (Migration 0002).
  Kein `Device.last_fcnt`, kein Redis-Counter. Andere
  Reboot-/Replay-Logik in zukünftigen Sprints nutzt denselben Pfad
  (`SELECT fcnt WHERE device_id=$1 AND time < $received_at ORDER BY
  time DESC LIMIT 1` über `ix_sensor_reading_device_time`).
- **Re-Sync-Flag** `resync_pending:{dev_eui}` in Redis (TTL 1 h) ist
  die einzige Cross-Process-State zwischen Subscriber-Reboot-Erkennung
  und Worker-Hysterese-Bypass. Neue Bypass-Mechaniken sollten dem
  gleichen Pattern folgen (`services/resync_flag` als Vorlage —
  `mark_pending` / atomares `consume` via GETDEL).
- **Massen-Reboots** (Pre-Pairing Sprint 17, Hotel-Strom-Ereignis) sind
  über den Hysterese-Bypass-Pfad Duty-Cycle-fähig: pro Vicki ein
  forcierter Downlink, gestaffelt über die Heartbeat-Reihenfolge. Kein
  Sofort-Burst (Weg A, AE-63 §Verworfen).

**Test-Patterns:**

- Pure-Function-Tests für `is_reboot_frame` (Schwelle, Edge-Cases) ohne
  DB / Redis (`tests/test_fcnt_reboot_drift.py`).
- DB-Integration für `_get_prior_fcnt` + Reboot-Gate-End-to-End.
- `_FakeRedis` mit `getdel`-Support für `resync_flag.consume`-Tests —
  Vorlage in `test_fcnt_reboot_drift.py`, kann als zweiter Konsument
  neben `_FakeRedis` aus `test_engine_lock.py` stehen, bis ein
  Hygiene-Sprint die beiden konsolidiert.

**Querverweise:**

- AE-63 (Master-ADR Reboot-Diskriminator + Re-Sync).
- AE-45 (Drehring-Auto-Detect, unangetastet).
- AE-58 §9 (Off-pipeline-Audit-Pattern mit synthetischer
  `evaluation_id` — Reboot-Audit nutzt dasselbe Muster).
- AE-09 / AE-32 (Hysterese — der Bypass-Punkt).
- §5.21 (Hardware-Realität via Payload-Byte, nicht Transport-Feld —
  analoge Lesson aus Sprint 9.10c).
- §5.44 (Per-Entity-Sub-Audits ohne neue PK-Migration — gleiche
  Schema-Diät-Linie).
- `docs/SESSION-START.md` "Kritische Hardware-Befunde" verlinkt
  diese Lesson plus AE-63.

### 5.72 Vicki-Batterie ist 2xAA-Alkaline mit nicht-linearer Entladekurve (Sprint 15a/15b)

Beobachtet 2026-05-28 (Sprint 15a Cowork-Befund) und behoben in
Sprint 15b (AE-64): Eine intakte Vicki mit frischen 2xAA-Alkaline zeigte
`battery_percent = 0 %`, weil der Subscriber den Codec-Output
`battery_voltage` über eine LiPo-Linear-Skala (3.0-4.2 V) auf 0..100 %
umrechnete. Doppelter Fehler:

1. **Falscher Spannungsbereich.** Codec emittiert die Vicki-Geräte-
   Spannung als `V = 2.0 + nibble * 0.1` (Bytes 7-Hi-Nibble, 4-Bit,
   `infra/chirpstack/codecs/mclimate-vicki.js:119-121`). Wertebereich
   **2.0-3.5 V** in 0.1-V-Schritten — das sind die in Reihe geschalteten
   2xAA-Zellen, KEINE LiPo-Spannung.
2. **Falsche Kurvenform.** Alkaline hat nicht-linear-flache Entladung im
   oberen Plateau und einen steilen Knie am Lebensende. Lineare Skala
   produziert systematisch zu niedrige Werte.

**MClimate-Spec** (Quelle: `docs/vendor/mclimate-vicki/README.md` „Power"
+ Hauptdoku):

- Betriebsspannung **2.7-3.6 VDC**.
- Wechsel-Empfehlung **< 2.8 V**.
- Power **2x AA Alkaline (1.5 V)**, keine Akkus.
- Optional Lithium-AA bis 3.6 V Geräte-Spannung.

**Konsequenzen für Code-Änderungen:**

- **Batterie-Skala ab AE-64 lebt in `BATTERY_CURVE_2XAA`** in
  `services/mqtt_subscriber.py`. Stützstellen-Interpolation mit Decimal-
  Vergleich gegen Float-Drift an der Wechsel-Schwelle. Live-kalibrierte
  Anker (4 produktive Vickis 2026-06-02): 2.70 V → 0 %, 2.80 V → 10 %,
  2.90 V → 30 %, 3.00 V → 50 %, 3.20 V → 80 %, 3.50 V → 100 % (Codec-
  Sättigung Nibble=15).
- **Codec-Sättigung beachten:** Nibble 15 (= 3.5 V im Decoder) ist das
  4-Bit-Maximum; oberhalb von ~3.4 V tatsächlicher Geräte-Spannung gibt
  es keine Codec-Auflösung mehr (Live-Beleg: 3 von 4 Vickis dauerhaft
  saturiert). 2-stellige Prozentzahlen sind Scheinpräzision —
  B-15b-2 (kein Bug, eigener UI-Sprint) bewegt sich Richtung
  Stufen-Badge statt Prozentzahl.
- **Kein Backfill:** historische `sensor_reading.battery_percent`-Rows
  bleiben mit alter Skala. Rohspannung ist nicht persistiert, nur
  `raw_payload` (base64). Re-Decode wäre möglich, aber Aufwand >> Nutzen
  (UI zeigt Werte nur in Diagnose-Kacheln).
- **Kein Konsument auf `battery_percent` in der Engine.** `services/`
  und `tasks/` reagieren nicht auf den Wert — die Steuerlogik ist von der
  Batterie unabhängig, das gilt weiterhin.
- **`global_config.alert_battery_warn_percent` existiert nicht mehr in
  Schema und Oberfläche** (Stand 2026-09-30, Sprint 20 / AE-72). Die Spalte
  bleibt in `global_config`, wird aber nicht ausgeliefert und nicht
  gesetzt. Grund: die Batteriestufen rechnen auf der
  **Spannung**, eine konfigurierbare Prozent-Schwelle hat keinen Konsumenten
  mehr. Mit ihr entfallen `battery_health_state`, `BATTERY_CRITICAL_PCT` und
  `DEFAULT_BATTERY_WARN_PCT`. Eintrag (3) in STATUS.md B-18-7.

  **Seit 2026-10-01 (AE-73) sind die Spannungs-Schwellen selbst wieder
  konfigurierbar** — aber in den Backend-Settings (`BATTERY_OK_MIN_V` /
  `BATTERY_CRITICAL_MAX_V`, Vorgabe 2,9 / 2,6 V), nicht in `global_config`
  und nicht in der Oberfläche. Der Unterschied ist der Grund für die
  Änderung: eine Prozent-Schwelle hatte keinen Konsumenten, eine
  Spannungs-Schwelle hat einen. Wer diese Zeile liest, prüft sie gegen
  `config.Settings`, bevor er darauf aufsetzt.

  Die Geschichte dieser Zeile ist selbst die Lesson §5.77: Bis 2026-06 war
  der Schalter tot, bis 2026-09-19 stand hier trotzdem „toter Schalter",
  obwohl Sprint 15d ihn verdrahtet hatte; dann war er vier Monate lang
  verdrahtet und die Lesson sagte das Gegenteil; seit 2026-09-30 ist er
  weg. **Drei Zustände, zwei Korrekturen im Nachhinein.** Wer hier etwas
  liest, prüft es gegen den Code, bevor er darauf aufsetzt.

- **Prozent hat keinen Lesepfad mehr** (Sprint 20 / AE-72).
  `_battery_pct_from_volts` und `BATTERY_CURVE_2XAA` stehen weiter im
  Subscriber und füllen `sensor_reading.battery_percent` — als
  **Rückfallpfad** für ein Rollback, nicht als Grundlage einer Anzeige. Die
  Stufen lesen `sensor_reading.battery_voltage` (Migration 0024). Wer
  Prozent wieder an einen Konsumenten hängt, streicht diesen Absatz und den
  Vermerk im Docstring von `_battery_pct_from_volts` im selben PR.

- **B-15b-1 bleibt offen, aber verengt:** was fehlt, ist allein der
  **Mailversand an der Schwelle**. Sprint 18 hat den Versandweg gebaut
  (`services/mailer.py`) und zwei Alarme verdrahtet — die Batterie-Schwelle
  gehört nicht dazu. Die UI weist das aus: „Wirkt auf die Batterie-Anzeige
  und die Dashboard-Kachel. Löst noch keine E-Mail aus."
- **Cell-Typ-Annahme:** Standard 2xAA Alkaline. Wenn Hotel-Sonnblick auf
  Lithium-AA wechselt (Spec erlaubt bis 3.6 V Geräte-Spannung), bleibt
  die Kurve im oberen Bereich konservativ (höhere Lithium-Spannung
  ohnehin auf 100 % geclampt). Untere Schwelle 2.8 V wäre für Lithium
  pessimistisch — separater Sprint, falls relevant.

**Test-Patterns:**

- Pure-Function-Tests pro Codec-Stufe (`2.0..3.5 V` in 0.1-V-Schritten),
  Anchor-Werte exakt, Monotonie über das gesamte Raster, Decimal-Sub-
  Quantisierungs-Interpolation
  (`tests/test_mqtt_subscriber.py`-Sektion `_battery_pct_from_volts`).
- Schutz-Test gegen versehentliches Verschieben der Anker:
  `test_battery_curve_anchors_match_adr_definition` vergleicht die
  Konstante direkt gegen die AE-64-Tabelle.
- Live-Frame-Regression:
  `test_map_to_reading_live_codec_output_fport2_periodic` (3.5 V →
  100 %, war vorher 42 % unter LiPo-Linear).

**Querverweise:**

- AE-64 (Master-ADR Kennlinie).
- §5.27 (Vicki-Hardware-Realität, Open-Window-Default — gleiche Lesson-
  Familie „Vicki-Verhalten weicht von Default-Annahme ab").
- §5.21 (Codec-Routing über Payload-Byte vs. Transport-Feld — analoge
  Hardware-Annahme-Korrektur aus Sprint 9.10c).
- AE-53 (Health-Modell — heute ohne Batterie-Trigger; B-15b-1 schließt
  die Lücke).
- `docs/SESSION-START.md` „Kritische Hardware-Befunde": verlinkt diese
  Lesson + AE-64.

### 5.73 Batterie ist eine orthogonale Health-Achse, nicht Teil von health_state (Sprint 15d)

Geräte-Health hat seit Sprint 15d **drei** Achsen, die NICHT in einen
String gehören:

- `device.health_state` (`{healthy, degraded, silent, suspicious}`,
  persistiert, 5-min-Beat) bündelt **offline-Alter** + **implausible
  Readings** (AE-53).
- `device.battery_state` (`{ok, warn, kritisch, unbekannt}`, read-time
  abgeleitet, AE-65) ist eine **separate** Achse.

Ein Vicki kann `health_state = healthy` UND `battery_state = kritisch`
sein — beide Wahrheiten gleichzeitig. Wer eine schwache Batterie in
`health_state` faltet (z. B. ein neuer Wert `battery_low`), zerstört
genau diese Orthogonalität: das Gerät verliert entweder seinen
online-Status oder seinen Batterie-Status. **Eigene Achse ist die
einzige verlustfreie Form.**

**Schwellen — seit Sprint 20 (AE-72) auf der Spannung, seit Sprint 20b
(AE-73) in den Settings** (`config.Settings`, nicht mehr als Konstante in
`services/battery_health.py`):

- `BATTERY_OK_MIN_V` (Vorgabe **2.9**), `BATTERY_CRITICAL_MAX_V` (Vorgabe
  **2.6**), beide Grenzen inklusiv auf ihrer Seite. Dazwischen liegen bei
  0,1-V-Raster **zwei** Schritte (2,7 und 2,8 V), und die sind `warn`.
  Eingangsgröße ist der **24-h-Median**, nicht der letzte Frame.
- Die Vorgabe liegt **unter** der Hersteller-Wechselempfehlung („< 2,8 V")
  und `kritisch` sogar unter der Spec-Untergrenze von 2,7 VDC. Das ist eine
  Abwägung zwischen Ausfallrisiko und Gangzahl des Hausmeisters, keine
  Herleitung aus der Spec (AE-73) — wer sie wieder herleiten will, bekommt
  die AE-72-Werte 3,0 / 2,8.
- `battery_stage_from_volts(volts, schwellen)` nimmt die Grenzen als
  **Pflicht-Argument**. Gelesen werden sie einmal pro Bewertung über
  `battery_schwellen()`, nicht pro Gerät. Ein Default wäre eine zweite
  Wahrheit, die beim ersten Nachjustieren stumm auseinanderläuft.
- Ein Startup-Validator weist `critical_max >= ok_min` ab. Sonst wäre der
  Grenzwert selbst gleichzeitig `kritisch` und `ok`, und die Reihenfolge der
  Vergleiche im Code entschiede — nicht die Konfiguration.
- Reihenfolge im Mapping verbindlich: `unbekannt` → `kritisch` → `warn`
  → `ok`.
- `BATTERY_MIN_SAMPLES = 3` (Konstante, nicht konfigurierbar — eine
  Eigenschaft der Messung, nicht der Abwägung): unter drei Messwerten im Fenster gibt es keine
  Stufe, sondern „unbekannt". Ein einzelner Frame kann ein Lastabfall
  während einer Motorbewegung sein — genau daran lag der Fehlbefund zu
  Gerät 001 am 29.09.2026.
- `BATTERY_JUMP_V = 0.3`: springt der jüngste Wert um so viel über den
  Median, gilt die Batterie als getauscht und nur die Reihe ab dem Sprung
  wird bewertet.

Die vorherige Fassung stand auf Prozent (`BATTERY_CRITICAL_PCT = 10` fix,
warn-Schwelle aus `alert_battery_warn_percent`). Beides ist entfallen;
AE-72 §1 begründet, warum Prozent an dieser Stelle Scheinpräzision war.

**B-15b-1 ist neu zu fassen** (Stand 2026-09-30): Der offene Rest war „Mail
an der Batterie-Schwelle". Diese Schwelle ist mit AE-72 entfallen — ein
Alarm würde jetzt an der **Stufe** hängen, nicht an einer Konfiguration.
Das ist eine andere Aufgabe als die notierte, und wer den Backlog-Eintrag
liest, findet dort eine Schwelle, die es nicht mehr gibt.

**Regel für neue abgeleitete Status-Felder:** Wenn ein Wert deterministisch
aus vorhandenen Daten ableitbar ist, **read-time im Schema-Assembler
ableiten** statt persistieren — keine Migration, kein zweiter Schreibpfad,
keine zwei Wahrheiten.

Sprint 20 hat diese Regel gegen die naheliegende Versuchung verteidigt: der
Planungsstand sah sechs Spalten auf `device`, einen stündlichen Beat-Task
und einen Streak-Zähler vor, um „Abstufung erst nach drei Meldungen in
Folge" umzusetzen. Der 24-h-Median bremst schon; die zweite Bremse hätte
einen Zustand eingeführt, der bei Ausfall des Taktgebers **plausibel
einfriert** — das Fehlerbild aus §5.76. Verworfen, read-time geblieben.
Kosten: eine Aggregat-Query je Request statt einer je Stunde, 22 ms bei 104
Geräten (gemessen in CI, AE-72 §4).

**Wenn read-time, dann gehoben, nicht je Zeile:** Die Bewertung braucht
ein Fenster über `sensor_reading`, und die Geräteliste rendert 104 Zeilen.
Eine Aggregat-Query für alle Geräte des Requests, **vor** der Schleife; das
Ergebnis wird als Pflicht-Argument durchgereicht, nicht mit Default. Ein
Default würde eine Liste erlauben, die stillschweigend „unbekannt" ausgibt,
weil jemand das Argument vergessen hat.

**Frontend:** Das `BatteryBadge` ist an die `battery_state`-Achse
gekoppelt — **keine eigene Skala, keine zweite Schwelle**. 3+1 Zustände
direkt aus `device.battery_state`. Sprint 20b (AE-73) liess die Labels
die **Handlung** sagen: „Batterie OK" · „Beobachten" · „Tauschen" ·
„Batterie unbekannt".

**Am 08.10.2026 teilweise zurueckgenommen**, auf Entscheidung des Hoteliers
und mit Befund: „Tauschen" war ein Auftrag, und die Betriebsregel lautet
anders — **getauscht wird bei drei Stunden Funkstille, nicht bei einer
Spannung.** Geraet 102 meldete am 04.10. einen 24-h-Median von 2,6 V, `fCnt`
lief lueckenlos weiter, seit 06.10. wieder 3,5 V: ein gehaltener Einbruch
unter Last, kein Lebensende. Ein Einbruch ueber Stunden ueberlebt auch den
Median (AE-72), die Stufe ist also schwaecher als ihr Name versprach.

Die Labels heissen seither „Batterie OK" · „Batterie schwach" ·
„Batterie niedrig" · „Batterie unbekannt" — Zustaende. Die Handlung steht im
Hinweistext und nennt ihre Bedingung. Das Prinzip aus AE-73 („das Label sagt
die Handlung") gilt weiter, wo die Handlung stimmt; hier stimmte sie nicht.

**Folge fuer die Sortierung:** `statusScore` auf `/devices` stellt seither
`silent` ueber `battery_state kritisch` — Funkstille ist der Auftrag,
niedrige Spannung Information. Das dreht eine Entscheidung vom Vormittag
desselben Tages (PR #276) wieder um; die Begruendung steht im Docstring der
Funktion. Farben, Icons und die vier API-Werte sind
unverändert. Die Hint-Texte nennen **keine Schwellenwerte** mehr — die
Grenzen sind pro Haus verstellbar, eine Zahl im Text wäre eine zweite
Wahrheit (§5.77). Was dort an Zahlen steht, sind Hardware-Eigenschaften
(Spec-Untergrenze 2,7 V), und die ändert keine Konfiguration. Seit Sprint 20 (AE-72) steht die Zahl
**sichtbar** neben der Stufe („Batterie OK · 3,1 V") und ist die
**Spannung in Volt**, nämlich `device.battery_voltage_median` — nicht
`latest_reading.battery_voltage`. Wer den Einzelwert an den Badge hängt,
baut einen Badge, der sich selbst widerspricht, sobald ein Frame unter
Motorlast einbricht. Bei „unbekannt" steht bewusst keine Zahl. Jede
UI-Stelle, die zuvor eine eigene
Batterie-Schwelle hartkodierte (Detail-Kachel war `battery_percent < 20`),
zieht ihren Tone aus `battery_state` — sonst entsteht ein zweiter
Schwellwert, der vom Config-Wert driftet. `statusScore` (Geräte-Sortierung)
nimmt das **Maximum über beide Health-Achsen** (`health_state` schlägt
`battery_state`); battery ist nie ein additiver, separater Sort, sondern Teil
EINER Fehlerstatus-Rangfolge. Visuelle Invariante: Badge gelb/rot ⇔ Gerät in
`battery_low_count` (Dashboard-Kachel) — dieselbe Achse.

**Querverweise:** AE-65 (Master-ADR, inkl. Frontend-Teil), **AE-72
(Umstellung auf die Spannung — was hier steht, gilt mit dieser
Eingangsgröße)**, **AE-73 (die Grenzen selbst: in den Settings und tiefer
gelegt; die Zahlen in AE-72 §1 gelten nicht mehr)**, AE-53 (offline/implausible-Achse), §5.72 (Kennlinie und
Codec-Sättigung), §5.58 (Lifecycle-Filter im Aggregat), §5.63/§5.64
(Frontend-Type-Spiegel + Zod-Strip-Falle), §5.76 (Wirkung überwachen statt
Mechanik — der Grund gegen den Beat-Task), §5.77 (der Schalter, der hier
dreimal seinen Zustand gewechselt hat).

### 5.74 Kalendertag-Strings (`YYYY-MM-DD`) nie durch `new Date()` (Sprint 15f)

Ein **Kalendertag** aus dem Backend (`list_date: "2026-06-06"`, ein
date-only-Feld ohne Uhrzeit) darf im Frontend **nicht** durch `new Date()`
oder die Intl-DateTime-Pipeline laufen. `new Date("2026-06-06")` parst als
**UTC-Mitternacht**; in einer Zeitzone westlich von UTC kippt die Anzeige auf
den **Vortag**. Für Europe/Vienna (UTC+1/+2) wäre der Fehler heute unsichtbar
(Mitternacht-UTC liegt am selben lokalen Tag) — also eine **latente** Falle,
die erst bei anderer TZ oder am Datumsrand zuschlägt.

**Regel:** date-only-Felder rein als String formatieren. Im Repo:
`formatCalendarDate("2026-06-06") -> "06.06.2026"` (`lib/format.ts`, Regex-
Split, kein `Date`). Nur echte **Zeitstempel** (UTC ISO mit Uhrzeit, z. B.
`received_at`/`last_success_at`) gehen durch `formatDateTime`/`formatRelative`
(→ Europe/Vienna, §5.65).

**Abgrenzung zu §5.65:** §5.65 ist der Engine-Backend-Fall (UTC-Wallclock vs.
Lokal-Konfig). §5.74 ist der Frontend-Anzeige-Fall (date-only-String vs.
Timestamp). Gleiche Wurzel — Datum/Zeit ohne expliziten TZ-Kontext
interpretiert — verschiedene Fix-Pfade.

**Querverweise:** §5.65 (UTC→Vienna Engine), AE-66 (Belegungs-Import-
Sichtbarkeit, erster Konsument), §5.63 (Type-Spiegel).

### 5.75 ChirpStack antwortet auf `Get` mit unbekannter ID UNAUTHENTICATED, nicht NOT_FOUND (Sprint 17 Hotfix)

Beobachtet 2026-09-18 im Dry-Run von `provision_devices.py` auf
heizung-test: Der Pre-Flight lief sauber durch — Application gefunden,
Device-Profile gefunden, `GetKeys` am Referenzgerät gelesen. Der erste
`DeviceService.Get` auf ein **noch nicht angelegtes** DevEUI brach dann
mit `StatusCode.UNAUTHENTICATED` ab, `details` leer. Der API-Key war
gültig; er hatte Sekunden vorher drei andere Objekte gelesen.

**Ursache:** ChirpStack löst die Autorisierung **über das angefragte
Objekt** auf den Tenant auf. Ein Objekt, das es nicht gibt, hat keinen
Tenant — die Berechtigungsprüfung scheitert also vor der Existenzprüfung
und antwortet UNAUTHENTICATED. Das betrifft `DeviceService.Get` ebenso
wie `ApplicationService.Get` und `DeviceProfileService.Get` mit einer
falsch getippten UUID.

**Regel:** `Get` ist in ChirpStack **keine Existenzprüfung**. Wer wissen
will, ob ein Objekt existiert, fragt die übergeordnete Sammlung ab:

```python
# FALSCH — bricht beim ersten unbekannten Geraet ab
for dev in devices:
    remote = client.get_device(dev.dev_eui)   # UNAUTHENTICATED statt None

# RICHTIG — einmal ueber die Application, die nachweislich existiert
existing = client.list_device_euis(application_id)   # DeviceService.List
for dev in devices:
    remote = client.get_device(dev.dev_eui) if dev.dev_eui in existing else None
```

`List` läuft gegen die Application — ein existierendes Objekt, an dem die
Berechtigung hängt. Nebeneffekt: ein bis zwei Aufrufe statt 104.

**Was NICHT die Lösung ist:** UNAUTHENTICATED pauschal als „existiert
nicht" zu behandeln. Der Code kann nicht unterscheiden, ob das Objekt
fehlt oder der Key ungültig ist — bei einem abgelaufenen Token würde
das Skript dann 104 Geräte anlegen wollen und jeden Fehlschlag als
neuen Befund melden. Wo die Unterscheidung unmöglich ist (Pre-Flight,
bevor der Key sich bewährt hat), nennt die Fehlermeldung **beide**
Möglichkeiten statt zu raten.

**Test-Pattern:** Der Doppelgänger im Test muss das Produktionsverhalten
abbilden — `FakeClient.get_device` wirft für unbekannte DevEUIs. Ein
Rückfall auf „Get pro Zeile" fällt damit in der Suite auf und nicht erst
beim nächsten Probelauf auf dem Server.

**Querverweise:** §5.13 (ChirpStack-Downlink verlangt `devEui` im Payload
— gleiche Familie: ChirpStack-API-Verhalten weicht von der naheliegenden
Annahme ab), §5.21 (Hardware-/Protokoll-Annahmen defensiv interpretieren),
§5.68 (Server-Realität schlägt Annahme), AE-69 (gRPC-Provisioning).


### 5.76 Zwei Fehler koennen sich gegenseitig verdecken — Alarme gehoeren auf die Wirkung, nicht auf die Mechanik (Sprint 18)

Am 19.09.2026 lag folgende Kette vor, ohne dass sie jemand geplant haette:

1. `infra/deploy/backup.sh` stand im Repo als `100644`, also **ohne**
   Ausfuehrungs-Bit. `heizung-backup.service` ruft es per `ExecStart`
   direkt auf — das haette `status=203/EXEC` gegeben.
2. `install-backup-timer.sh` setzte das Bit bei der Installation per
   `chmod +x`. Der Timer lief also.
3. `deploy-pull.sh` macht `git reset --hard origin/<branch>`. Das stellt
   auch den **Dateimodus** aus dem Repo wieder her und haette den `chmod`
   zurueckgedreht.
4. Aber: der Deploy auf heizung-test stand seit 09.06. still. Der
   `reset --hard` lief drei Monate lang nie erfolgreich durch.

**Der Deploy-Stillstand hat das Backup am Leben gehalten.** Und die
Reparatur des Deploys am 18.09. haette das Backup stillgelegt — genau die
Handlung, die ein Problem behebt, haette ein zweites scharf geschaltet.
Dass es nicht passierte, lag an einem dritten Zufall: `core.fileMode=false`
war auf dem Server gesetzt, wodurch git den Modus gar nicht mehr
zuruecksetzte.

Keiner dieser drei Umstaende war jemandem als Schutzmechanismus bewusst.

**Die Lesson ist nicht "pruefe Ausfuehrungs-Bits".** Sie ist: **ein
Ueberwachungssystem, das Mechanik prueft, findet solche Ketten nie.** Wer
haette gewarnt? Ein Check auf "Timer aktiv" haette gruen gemeldet — er war
ja aktiv. Ein Check auf "Dateimodus stimmt" haette gemeldet, was auf dem
Server galt, nicht was im Repo stand. Erst ein Alarm auf die **Wirkung** —
"das juengste Backup ist aelter als 48 Stunden" — haette gegriffen, und
zwar unabhaengig davon, welcher der drei Umstaende gerade kippt.

**Regel:** Fuer jede Sache, deren Ausbleiben teuer ist, wird die Wirkung
ueberwacht, nicht der Mechanismus.

| Statt zu pruefen … | … das ueberwachen |
|---|---|
| laeuft der Backup-Timer | ist das juengste Backup juenger als 48 h |
| laeuft der Deploy-Timer | entspricht der Server-HEAD dem Branch-HEAD |
| laeuft der MQTT-Subscriber | kam in den letzten 2 h ein Uplink an |
| laeuft der Beat | ist die juengste Engine-Evaluation juenger als X |

Der Mechanik-Check ist nicht wertlos — er sagt einem *warum* etwas kaputt
ist. Aber er darf nie die einzige Ueberwachung sein, denn er kann nur die
Fehler finden, an die jemand beim Schreiben gedacht hat.

**Zweiter Teil, unbequem:** Der Befund vom 19.09. war ein **Handgriff** —
jemand hat aus einem konkreten Anlass nachgesehen. Bei einem echten
Ausfall haette niemand diesen Anlass gehabt. Der Aufwand fuer einen
Wirkungs-Alarm rechtfertigt sich nicht aus der Wahrscheinlichkeit des
Fehlers, sondern daraus, dass ihn sonst **niemand bemerkt**.

**Dritter Teil, in eigener Sache (§5.68 wiederholt):** Der PR-Text zu
#234 enthielt den Satz "Der Timer lief also genau bis zum ersten Deploy
nach der Installation." Das war eine Behauptung ueber den Server-Zustand,
**abgeleitet aus dem Code**, ohne einen einzigen Diagnose-Output — und sie
war falsch. Der Mechanismus stimmte, die Folge trat nie ein. §5.68 sagt
genau das, und der Verstoss ist trotzdem in die Repo-Historie gelangt.
Eine plausible Kausalkette ist kein Befund. Wer im PR-Text von einem
Mechanismus auf einen Server-Zustand schliesst, schreibt eine Vermutung
in eine Quelle, die spaeter als Beleg gelesen wird.

**Querverweise:** §5.68 (Server-State-Aussagen sind Behauptungen — hier
erneut verletzt, diesmal von Claude selbst), §5.7 (deploy-pull schweigt
bei Fehlern — dieselbe Familie: stiller Ausfall ohne Melder), §5.11
(`docker compose pull` ist nicht beweisend), §5.32 (akzeptierter
Healthcheck-Drift — Gegenstueck: dort war der Mechanik-Check rot und die
Wirkung in Ordnung), B-18-1 (Alarm "Backup aelter als 48 h").

### 5.77 Ein veralteter „wirkungslos"-Vermerk ist selbst ein Schalter ohne Wirkung (Sprint 18 / T7)

§5.72 trug seit Sprint 15b den Satz, `global_config.alert_battery_warn_percent`
sei ein „**toter Schalter** — kein Konsument". Sprint 15d (AE-65, §5.73) hat
ihn verdrahtet: die Schwelle speist seither das Batterie-Badge an jedem Gerät
und die Dashboard-Kachel `battery_low_count`. Die Lesson wurde nicht
nachgezogen.

Vier Monate später setzte ein Sprint-Auftrag auf der veralteten Stelle auf
und verlangte, den Schalter in der Oberfläche **als unverdrahtet zu
kennzeichnen**. Aufgefallen ist es nur, weil ein Vorab-`grep` die Prämisse
prüfte statt sie zu übernehmen — zwei Fundstellen, beide produktiv.

**Die Lesson:** Ein „wirkt nicht"-Vermerk, der nicht mehr stimmt, ist
gefährlicher als gar keiner. Er hält jemanden davon ab, etwas zu benutzen,
das funktioniert — und er pflanzt sich fort, weil er wie ein Befund gelesen
wird. Hier wäre am Ende die **Oberfläche** mit einer Falschaussage versehen
worden, also genau dort, wo der Hotelier hinschaut. Ein Schalter ohne Wirkung
ist schlimmer als kein Schalter; ein Hinweis, der eine Wirkung
fälschlicherweise bestreitet, ist dasselbe eine Ebene höher.

**Regel:** Wer einen „noch nicht verdrahtet"/„kein Konsument"/„tot"-Vermerk
in Doku, Kommentar oder UI schreibt, schreibt eine **Aussage über den
aktuellen Code**, keine dauerhafte Eigenschaft. Sie verfällt, sobald jemand
den Konsumenten baut.

Daraus zwei Pflichten:

1. **Beim Verdrahten:** Wer einen bisher folgenlosen Wert an einen
   Konsumenten hängt, sucht im selben PR nach Vermerken, die das Gegenteil
   behaupten — `grep -rn "<feld>" CLAUDE.md docs/ STATUS.md` — und zieht sie
   nach. Das ist Teil des Features, nicht Nacharbeit.
2. **Beim Aufsetzen auf einen solchen Vermerk:** Ein Auftrag, dessen
   Prämisse „X hat keinen Konsumenten" lautet, beginnt mit dem `grep`, der
   sie belegt. Fällt die Prämisse, wird gemeldet statt umgesetzt — die
   Umsetzung hätte hier eine Lüge in die Oberfläche geschrieben.

Verwandt, aber nicht dasselbe: §5.20 behandelt Kommentare, die etwas
versprechen, das es **nie gab** (aspirativ). Hier geht es um Vermerke, die
einmal **richtig waren** und durch einen späteren Sprint überholt wurden.
Die erste Sorte findet man, indem man den versprochenen Code sucht; die
zweite nur, indem man die Verneinung selbst nachprüft — und genau das tut
niemand von sich aus, weil eine Verneinung wie eine erledigte Frage aussieht.

**Querverweise:** §5.20 (aspirative Kommentare — Schwester-Klasse), §5.68
(Behauptung vs. Befund — dieselbe Wurzel, andere Domäne: dort Server-Zustand,
hier Code-Zustand), §5.72 (die korrigierte Stelle), §5.73 (der Sprint, der
sie überholt hat), B-15b-1 (der verbliebene offene Rest: Mailversand an der
Schwelle).

### 5.78 Auf dem Server gibt es kein `docker compose` ohne `-f` (Sprint 18, Abschluss)

Das Repo enthaelt **zwei** Compose-Dateien:

| Datei | Beschreibt | Dienste |
|---|---|---|
| `docker-compose.yml` (Wurzel) | Entwicklungs-Stack | db, redis, mosquitto, chirpstack*, api, web |
| `infra/deploy/docker-compose.prod.yml` | produktiver Stack | dieselben **plus** `celery_worker`, `celery_beat`, `caddy` |

`docker compose` ohne `-f` nimmt die Standarddatei — also die
Entwicklungs-Datei. Auf dem Server liegt sie im selben Arbeitsverzeichnis
wie alles andere, es kommt also keine Fehlermeldung.

Die beiden Fehlerbilder, in aufsteigender Kostenordnung:

1. **`ps` gibt eine leere Liste zurueck.** Sie sieht aus wie "alles aus" und
   heisst in Wahrheit "falsches Projekt gefragt". Wer daraufhin einen Ausfall
   diagnostiziert, jagt ein Gespenst.
2. **`up -d` startet einen zweiten, unvollstaendigen Stack daneben.** Der
   Entwicklungs-Datei fehlen genau die drei Dienste, die im Betrieb tragen:
   `celery_worker` (keine Engine-Auswertung, keine Downlinks), `celery_beat`
   (kein Takt) und `caddy` (kein HTTPS). Dazu bekommen die beiden Stacks aus
   ihrem Verzeichnisnamen verschiedene Projektnamen und damit **eigene
   Volumes** — der zweite startet mit leerer Datenbank und streitet sich
   zugleich mit dem laufenden um die Ports.

Das ist die teure Variante von §5.32: dort meldete ein Mechanik-Check rot,
waehrend die Wirkung in Ordnung war. Hier meldet er **gruen** (der zweite
Stack laeuft ja), waehrend die Steuerung stillsteht.

**Regel:** Jeder `docker compose`-Aufruf gegen heizung-test oder
heizung-main traegt `-f`. Die Form, die aus jedem Verzeichnis funktioniert:

```bash
docker compose -f /opt/heizung-sonnblick/infra/deploy/docker-compose.prod.yml ps
```

Die Skripte im Repo machen es richtig (`deploy-pull.sh` setzt
`COMPOSE_FILE` und uebergibt es bei jedem Aufruf). Die Gefahr liegt
ausschliesslich bei **von Hand getippten** Befehlen — und damit bei jedem
Befehl, den dieser Chat dem Hotelier zum Kopieren gibt.

**Der Anlass, unbequem:** Am 20.09.2026 ging genau so ein Befehl ohne `-f`
an heizung-test. Er blieb folgenlos — aber nicht, weil jemand aufgepasst
haette. Im selben Aufruf war ein Dienstname falsch geschrieben
(`worker` statt `celery_worker`), und Compose brach deshalb ab, bevor es
etwas starten konnte. **Ein Tippfehler hat den zweiten Stack verhindert.**

Das ist dasselbe Muster wie §5.76, nur eine Woche spaeter und diesmal ohne
Schaden: eine Kette von Umstaenden, von denen niemand wusste, dass sie
gerade als Schutz wirkt. Der Unterschied zwischen "ist gutgegangen" und
"war abgesichert" ist genau die Sorte Unterschied, die man nach einem
ruhigen Ausgang nicht mehr sieht — und deshalb aufschreiben muss, solange
man ihn noch kennt.

**Querverweise:** RUNBOOK §5.0 (die Begruendung fuer den Hotelier, mit
beiden Fehlerbildern), §5.11 (`docker compose pull` ist nicht beweisend —
dort ist der Aufruf ebenfalls serverseitig und braucht `-f`), §5.32
(Mechanik-Check gruen bei kaputter Wirkung), §5.76 (zwei Fehler, die sich
gegenseitig verdecken), §5.6 (Befehl-Trennung PowerShell / SSH — dieselbe
Familie: ein Befehl im falschen Kontext).

### 5.79 Ein abgeschlossenes Audit gilt nur fuer den Code-Stand, den es gesehen hat (Belegungs-Import-Zeitzonen-Fix)

**Anlass, 26.09.2026:** Der Belegungs-Import-Waechter hat seinen ersten
echten Alarm ausgeloest — 23 Minuten **bevor** die Liste faellig war. Sie kam
puenktlich um 10:38 Ortszeit, wie an den 20 Tagen davor.

Die Kette, von hinten:

1. `payload.received_at` von mailparser traegt **keine** Zeitzonen-Angabe,
   der Wert ist aber **UTC**. Der Service las ihn mit
   `.replace(tzinfo=tz)` — das *behauptet* eine Zeitzone, statt umzurechnen.
   Der gespeicherte Eingang lag damit zwei Stunden zu frueh.
2. Die Oberflaeche zeigte diesen falschen Wert als `08:38`, **ohne Einheit**,
   direkt neben `Erwartet bis 09:00 Uhr` — ebenfalls ohne Einheit, aber
   Ortszeit. Zwei Zahlen in verschiedenen Einheiten, die wie ein Vergleich
   aussahen.
3. Aus dieser Ansicht wurde die Schwelle **09:00** abgeleitet. Sie haette
   hinter 10:38 liegen muessen.
4. Der Beat prueft um 08:15 UTC = 10:15 MESZ. Nach 09:00, vor 10:38 → Alarm,
   jeden Tag.

**Der Vergleich selbst war die ganze Zeit richtig.** Ortszeit gegen Ortszeit,
genau nach AE-60. Wer nur dorthin gesehen haette, haette nichts gefunden.

#### Warum AE-60 das nicht abgedeckt hat

AE-60 (B-10-4) hat 2026-05-25 genau diese Fehlerklasse behoben: UTC-Wallclock
gegen Lokal-Konfiguration, damals in der Nachtabsenkung. Das Audit dazu ist
als abgeschlossen dokumentiert, mit dem Satz, es seien alle Stellen geprueft.

Der Belegungs-Import war nicht dabei — **nicht weil er uebersehen wurde,
sondern weil er noch nicht existierte.** Er kam mit Sprint 15e am
2026-06-06, zwoelf Tage nach dem Audit.

Das ist der eigentliche Punkt: Das Audit war zu seinem Zeitpunkt vollstaendig
und ist heute unvollstaendig, **ohne dass sich an ihm etwas geaendert hat.**
Ein Leser im September sieht "alle Stellen geprueft" und glaubt es — zu Recht
sogar, nur bezog sich "alle" auf einen Code-Stand, der nicht mehr der
aktuelle ist.

**Regel:** Ein Audit, das eine Fehlerklasse ueber den ganzen Code sucht
("alle `.time()`-Aufrufe", "alle Endpoints ohne Auth", "alle Device-Queries
ohne Lifecycle-Filter"), dokumentiert **den Code-Stand, den es gesehen hat**
— Commit-SHA oder Datum plus Umfang, zum Beispiel:

> Geprueft am 2026-05-25 gegen `d2d5311`: `rules/`, `services/`, `tasks/`.
> Neue Zeitvergleiche nach diesem Stand sind **nicht** abgedeckt.

Und der Umkehrschluss, der in der Praxis mehr traegt: **wer eine neue
Zeit-, Auth- oder Query-Stelle baut, prueft die zugehoerige Lesson gegen
seinen eigenen Code, statt sich auf ein "abgeschlossen" zu verlassen.** Ein
Audit ist eine Momentaufnahme, keine Garantie mit Zukunftswirkung. Sprint 15e
haette §5.65 lesen und den eigenen Zeitvergleich pruefen muessen — und hat
das fuer den Vergleich sogar getan, nur nicht fuer die **Eingangsdaten**.

#### Zweiter Teil: ein Test aus dem beobachteten Verhalten bestaetigt den Fehler

Die Fixtures in `test_occupancy_import_service.py` trugen
`"received_at": "2026-06-06T05:14:15+00:00"` — also genau den um zwei Stunden
verschobenen Wert, den der Code produzierte. Sie kamen nicht aus der
Spezifikation ("mailparser liefert UTC, also muss der Eingang unveraendert
gespeichert werden"), sondern aus dem Lauf des Codes.

Damit war der Fehler **testseitig zementiert**. Jede Suite lief gruen, und
ein Umbau, der den Wert korrigiert haette, waere als Regression aufgefallen.

**Regel:** Ein Test, dessen Erwartungswert aus dem beobachteten Verhalten
kopiert wurde, prueft nur, dass sich nichts geaendert hat. Das ist fuer
Refactorings wertvoll und fuer die Frage "ist es richtig" wertlos. Bei jedem
Erwartungswert, der eine **Umrechnung** betrifft (Zeitzone, Einheit, Skala,
Waehrung), muss die Herkunft im Test stehen — woher der Sollwert kommt, nicht
nur welcher es ist:

```python
# 08:38:27 UTC — NICHT 06:38:27. mailparser liefert UTC (RUNBOOK 10d.9),
# der Augenblick wird unveraendert gespeichert.
assert nv["received_at"] == "2026-09-26T08:38:27+00:00"
```

Die Probe: Wer den Erwartungswert **ohne** den Code herleiten kann, hat eine
Spezifikation. Wer ihn nur durch Ausfuehren bekommt, hat eine Momentaufnahme.

#### Dritter Teil: eine Uhrzeit ohne Einheit ist eine offene Falle

Der Versatz allein haette nicht gereicht. Gefaehrlich wurde er erst dadurch,
dass **beide** Zahlen ohne Einheit dastanden — sonst waere beim Setzen der
Schwelle aufgefallen, dass da UTC neben Ortszeit steht.

**Regel:** Jede Uhrzeit in der Oberflaeche, in einer Mail oder in einem Log,
die neben einer anderen Uhrzeit steht oder mit einer Schwelle verglichen
wird, traegt ihre Zeitzone sichtbar ("10:38 MESZ"). Das ist keine Kosmetik,
sondern die einzige Stelle, an der ein Mensch den Einheitenfehler ueberhaupt
sehen kann. Im Repo: `formatDateTimeTz` im Frontend, `fmt_local_time` im
Backend; `Intl.DateTimeFormat` bekommt **immer** ein explizites `timeZone`,
nie die Zone des Betrachters.

#### Vierter Teil: die Schwelle gehoert nicht in eine Konstante

Der richtige Wert haengt am Versandzeitpunkt in **Casablanca** — fremde
Software, deren Einstellung sich aendern kann, ohne dass wir es erfahren.
Eine hartkodierte Schwelle waere danach entweder blind (zu spaet) oder
laermend (zu frueh), und beides fiele erst auf, wenn es zaehlt.

Seit Migration 0022 steht sie in `global_config` und ist in der Oberflaeche
editierbar, **auf derselben Seite wie der Eingang** — wer die Schwelle setzt,
muss sehen, wann die Liste tatsaechlich kommt, sonst raet er.

Der Beat-Slot lief dazu passend von `crontab(hour=8, minute=15)` auf
**stuendlich**. Der alte Kommentar dort sagte ausdruecklich, man muesse den
UTC-Slot nachziehen, wenn die Schwelle spaeter gestellt wird — genau die
Kopplung, die man nicht haben will, sobald die Schwelle in der Oberflaeche
liegt. Wer sie auf 14:00 stellt, haette sonst einen Waechter, der um 10:15
prueft und **nie** etwas melden kann. Lautlos.

#### Und die Einordnung, die die Prioritaet bestimmt hat

Ein Waechter, der taeglich zu frueh anschlaegt, wird nach einer Woche
ignoriert. Das ist derselbe Verlust wie ein stiller Ausfall — nur mit Laerm
statt Schweigen. §5.76 sagt, dass man die Wirkung ueberwachen muss statt der
Mechanik; hier kommt dazu: **ein Melder, dem niemand mehr glaubt, ueberwacht
nichts.** Falsch-Alarme sind kein kosmetisches Problem.

**Querverweise:** §5.65 / AE-60 (die Fehlerklasse, dort behoben — und das
Audit, das diesen Code-Stand nicht sehen konnte), §5.74 (Kalendertag-Strings
im Frontend — dieselbe Wurzel, andere Richtung), §5.76 (Alarme auf die
Wirkung; hier der Gegenfall: ein Alarm, der zu oft kommt), §5.20 (Doku-Drift
— hier war die Doku-Aussage bei ihrem Entstehen korrekt), §5.77 (ein
veralteter Vermerk, der wie ein Befund gelesen wird — Schwesterfall zu Teil
eins), AE-66 / AE-71 (Belegungs-Import), Migration 0022.

### 5.80 Ein gruener CI-Lauf von gestern beweist nichts ueber heute, solange eine Abhaengigkeit unfixiert ist

**Anlass, 26.09.2026.** Zwei Laeufe desselben CI-Jobs (`backend-ci` /
`lint-and-test`), fuenf Stunden auseinander, verschiedene Ergebnisse — ohne
eine Zeile Code-Aenderung dazwischen:

| Lauf | Zeit (UTC) | Ergebnis |
|---|---|---|
| PR #240 | 26.09. 05:0x | **gruen**, 2m56s |
| PR #241 | 26.09. 10:13 | **rot**, 4 Fehler |
| PR #241 nach dem mypy-Pin | 27.09. 16:03 | **rot**, 6 Fehler |

`backend/pyproject.toml` sagte `"mypy>=1.9"` — untere Grenze, keine obere,
und das Backend hat **kein Lockfile**. CI loest deshalb bei jedem Lauf
*alle* Abhaengigkeiten frisch auf.

**Meine erste Diagnose war falsch, und das gehoert hierher.** Ich habe die
unterschiedlichen mypy-Versionen gesehen (lokal 1.20.2, CI 2.3.1) und daraus
die Ursache geschlossen. Nach dem Pin auf `<2` installierte CI dieselbe
mypy-Version wie lokal — und meldete **sechs** Fehler statt vier. Der
Vergleich der uebrigen Pakete zeigte den wahren Grund:

| | lokal | CI |
|---|---|---|
| mypy | 1.20.2 | 1.20.2 |
| **SQLAlchemy** | **2.0.49** | **2.1.1** |

SQLAlchemy 2.1 hat seine Typisierung geaendert: eine nullable Spalte kommt
beim Row-Unpacking als `X | None` heraus, und in manchen Pfaden als `object`.
Alle sechs Meldungen sind Folgen davon, keine mypy-Eigenheit. **mypy 2 hatte
sogar weniger gemeldet als 1.20.2.**

Das ist §5.68 in eigener Sache: Ich hatte eine korrelierte Beobachtung (die
mypy-Versionen wichen ab) fuer den Befund genommen, ohne die anderen
Variablen zu pruefen. Zwei Dinge hatten sich geaendert, ich habe nur eines
gesehen und gemeldet. Der Pin auf `mypy<2` war deshalb nicht falsch, aber
er hat das Problem nicht behoben — er hat nur eine von zwei beweglichen
Teilen festgestellt.

**Die Fehlermeldung zeigte auf Dateien, die der PR nicht angefasst hat.** Das
ist das verwirrende Teil: der Job wirkt, als haette die Aenderung etwas
kaputt gemacht, und die naheliegende Reaktion ist, in den fremden Dateien
herumzubauen — unter Zeitdruck, in einem Produktions-Hotfix-PR.

**Die Lesson ist nicht "pinne deine Werkzeuge".** Sie ist: **die
Reproduzierbarkeit ist selbst ein Pruefgegenstand.** Ein CI-Job, dessen
Ergebnis von der Tageszeit abhaengt, ist kein Gate, sondern ein Wuerfel mit
guten Quoten. Und er faellt genau dann um, wenn man ihn braucht — hier vier
Tage vor dem Montagefenster, waehrend die Sichtprobe an der einzigen
verfuegbaren Beweisstelle hing (Docker Desktop lief lokal nicht, siehe
B-18-5).

**Regel:** Jedes Werkzeug, das ein **Urteil** faellt — Linter, Typechecker,
Testrunner, Formatter —, bekommt eine Obergrenze. Nicht weil neuere
Versionen schlechter sind, sondern weil der Zeitpunkt des Versionssprungs
sonst von aussen bestimmt wird und mit der eigenen Arbeit zusammenfaellt.
Der Sprung kommt dann als eigener PR, der nichts anderes tut.

Aber — und das ist die Korrektur aus diesem Fall — **es reicht nicht, die
Werkzeuge zu pinnen.** Ein Typechecker urteilt ueber Code *plus* die
Typ-Informationen der Bibliotheken. SQLAlchemy, Pydantic und FastAPI sind
damit Teil des Gates, auch wenn sie Laufzeit-Abhaengigkeiten sind. Wer nur
den Checker festnagelt, hat die Haelfte der Eingabe fixiert.

Die belastbare Form ist deshalb nicht "pinne die Werkzeuge", sondern
**fixiere die Auflösung**: ein Lockfile oder eine `constraints.txt`, die CI
mit `pip install -c` benutzt. Dann aendert sich eine Version nur durch einen
Commit — sichtbar, datiert, und mit einem eigenen Testlauf.

Bis es das gibt, gilt die Zwischenregel: **Obergrenze fuer alles, dessen
Ausgabe ein Urteil ist** — Linter, Typechecker, Testrunner **und** die
Bibliotheken, deren Typ-Stubs in dieses Urteil eingehen.

#### Dritter Fall, einen Tag spaeter: Alembic

| | lokal | CI |
|---|---|---|
| Alembic | 1.18.4 | 1.20.0 |

Eine Revision-ID mit 33 Zeichen lief **lokal durch** und scheiterte in CI
an `alembic_version.version_num VARCHAR(32)`. Folge: die Migration bricht
ab, und mit ihr 804 DB-Tests.

Dieser Fall ist der unangenehmste der drei. Die ersten beiden machten ein
**Gate** rot — laut, an der richtigen Stelle, vor dem Merge. Der dritte
traf die **Migration**, also den Pfad, der beim naechsten Deploy scharf
wird. Waere er durchgerutscht, haette er beim ersten Deploy mit Migration
zugeschlagen: am 29.09., im Montagefenster.

Damit sind es drei Belege in acht Tagen — mypy, SQLAlchemy, Alembic. Der
Punkt ist belegt und nur noch zu terminieren (B-18-6).

#### Vierter Fall, 05.10.2026: Typ-Stubs, die sich widersprechen

| | lokal | CI |
|---|---|---|
| redis-py-Stub von `client.incr()` | `Awaitable[Any] \| Any` | `int` |

Derselbe **synchrone** Client, zwei Signaturen. Eine Typ-Zusicherung
(`cast`) ist damit lokal **notwendig** und in CI **redundant**, und mypy
meldet beides als Fehler. Lokal gruen, CI rot mit
`Redundant cast to "int"` — in einer Datei, die der PR gerade angelegt
hatte, also ohne jeden Hinweis auf eine Umgebungsursache.

Dieser Fall ist unangenehmer als die drei oberen, weil die naheliegende
Reaktion ihn **nicht** behebt: wer die Zusicherung entfernt, macht CI gruen
und lokal rot. Wer sie behaelt, umgekehrt. Ein `type: ignore` scheitert an
derselben Spaltung (in der einen Umgebung unbenutzt).

**Die Loesung gehoert nicht ins Typsystem, sondern in den Code.** Eine
Funktion, die `object` nimmt und zur Laufzeit entscheidet, ist gegen beide
Stub-Varianten zuweisbar:

```python
def _zu_int(wert: object, *, standard: int = 0) -> int:
    if isinstance(wert, bool):
        return int(wert)
    if isinstance(wert, int):
        return wert
    ...
```

Und sie ist nicht nur ein Trick gegen mypy: zur Laufzeit liefert Redis je
nach `decode_responses` tatsaechlich `int`, `bytes` oder `str`. Der Stub war
also in **beiden** Fassungen ungenau, und der Code hat vorher auf eine
Zufaelligkeit der Umgebung gebaut. Die Tests dazu halten die drei
Laufzeit-Formen fest, damit die Funktion nicht spaeter "vereinfacht" wird.

**Regel:** Wo ein Stub je nach Fassung verschieden aussieht, wird nicht die
Zusicherung gepflegt, sondern die Schnittstelle so geschnitten, dass sie
ohne Zusicherung auskommt. Eine Typ-Zusicherung, die von der installierten
Paketversion abhaengt, ist kein Typ-Wissen — sie ist eine Wette.

#### Was ein Lockfile daran aendert

Im Frontend steht in `package.json` ueberall `^` — und das ist **kein**
Problem derselben Klasse, weil `package-lock.json` im Repo liegt und CI
`npm ci` benutzt. `npm ci` installiert exakt den Lockfile-Stand und ignoriert
die Ranges. Ein Versionssprung braucht dort also einen Commit, und damit ist
er sichtbar und datiert.

Das Backend hat **kein** Lockfile (`pip install -e ".[dev]"` loest die Ranges
bei jedem Lauf frisch auf). Deshalb tragen die Obergrenzen dort die ganze
Last. Ein `constraints.txt` oder `uv.lock` waere die strukturelle Antwort —
eigener Hygiene-Sprint, nicht unter Frist.

#### Der Diagnose-Handgriff

Wenn ein CI-Job rot ist und die Meldung auf Dateien zeigt, die der PR nicht
beruehrt: **erst die Werkzeugversionen vergleichen, dann den Code lesen.**

```bash
# lokal
cd backend && ./.venv/Scripts/python.exe -m mypy --version
# in CI: im Log den "Install dependencies"-Schritt oeffnen, Zeile
# "Successfully installed ... mypy-X.Y.Z ..."
```

Weichen sie ab, ist die Versionsdifferenz die erste Hypothese und nicht der
Code. **Und dann weiter, nicht aufhoeren:** stimmt die Werkzeugversion
ueberein und der Job bleibt rot, ist die naechste Frage, welche *anderen*
Pakete abweichen. `pip list` lokal gegen die Zeile `Successfully installed
…` im CI-Log — vollstaendig, nicht nur das eine Paket, das man im Verdacht
hat. Ein zweiter Beleg ist ein **frueherer gruener Lauf desselben Jobs auf
einem anderen PR** — findet man mit

```bash
gh api repos/<owner>/<repo>/commits/develop/check-runs \
  --jq '.check_runs[] | "\(.name) \(.conclusion) \(.completed_at)"'
```

Zwei verschiedene Ergebnisse bei gleichem Code sind ein Umgebungsbefund,
kein Codebefund.

**Querverweise:** §5.29 (unmaintained Wrapper als verstecktes
Stabilitaetsrisiko — Schwesterfall: dort eine Library, die *nicht* mehr
bewegt wird, hier eine, die sich *ohne uns* bewegt), §5.68 (Behauptung vs.
Befund — der fruehere gruene Lauf ist der Befund, der die Hypothese stuetzt),
§5.24 (`ruff check` und `ruff format --check` sind verschiedene Gates — beide
werden von derselben unfixierten `ruff>=0.3`-Zeile bedient), §5.79 (ein
Audit gilt nur fuer den Stand, den es gesehen hat — hier gilt ein *Testlauf*
nur fuer die Umgebung, in der er lief), B-18-6 (Lockfile fuers Backend — der Zug, der
skaliert), B-18-4 (Anpassung an SQLAlchemy 2.1 und mypy 2),
B-18-5 (Docker Desktop als einzelner Punkt des Versagens).

### 5.81 Bei einem roten CI-Lauf ist die Laufzeit mitzulesen

Ein Gate, das **deutlich frueher abbricht als sonst**, hat die spaeteren
Stufen nicht geprueft. Wer danach einen Fehler behebt und den Lauf gruen
sieht, hat zwei Dinge erfahren; wer ihn gruen *erwartet*, hat geraten.

**Anlass, 26./27.09.2026.** Der Job `backend-ci` / `lint-and-test` fuehrt
`ruff check`, `ruff format --check`, `mypy` und dann `pytest` gegen eine
Postgres-Instanz aus — in dieser Reihenfolge, mit Abbruch beim ersten
Fehler. Die Laufzeiten desselben Jobs am Zeitzonen-Fix:

| Lauf | Dauer | Wie weit gekommen |
|---|---|---|
| mit mypy 2 (unfixiert) | **1m17s** | bis mypy, **pytest nie gestartet** |
| nach dem SQLAlchemy-Pin | **10m30s** | durch mypy, pytest gelaufen |
| nach den Korrekturen | 3m12s | gruen |

Der Sprung von 1m17s auf 10m30s ist der eigentliche Fund. **Vorher hat
pytest nie gelaufen.** Und dahinter warteten zwei echte Fehler: eine
Revision-ID mit 33 Zeichen (`alembic_version.version_num` ist
`VARCHAR(32)`), die die Migration abbrechen liess und damit **804**
DB-Tests, plus eine Shape-Zusicherung, die am neuen Antwortfeld anschlug.

**Ohne den Pin waere der rote mypy-Lauf der einzige sichtbare Mangel
geblieben.** Man haette ihn behoben, den Lauf gruen gesehen — mit mypy 2
gruen, aber pytest immer noch nicht erreicht, weil der Abbruch schon davor
lag — und gemergt. Die kaputte Migration waere dann beim **ersten Deploy
mit Migration** aufgefallen: am 29.09., mitten im Montagefenster.

**Regel:** Ein rotes Gate meldet, was es gefunden hat, **nicht was es
geprueft hat.** Bei jedem roten Lauf gehoert die Frage "wie weit ist er
gekommen" in die Diagnose.

**Nachtrag 30.09.2026 — der Beleg ist die Testzahl, nicht die Dauer.**
Diese Lesson stand zuerst auf einer Laufzeit-Schwelle: "unter 2 Minuten
heisst abgebrochen vor pytest". Die Zahl stammte aus einer Suite, die
10 Minuten brauchte. Nach dem Sprint-19-Fix (§5.82) laeuft dieselbe Suite
in 80 Sekunden, der Job in 2m35s — **unter** der alten Schwelle, bei
vollstaendig gelaufener Suite. Die Schwelle haette einen gesunden Lauf als
Abbruch gemeldet.

Der Anker ist deshalb:

> **`collected N` gleich `passed + xfailed`, und `skipped` gleich 0.**

Das misst die Sache selbst statt den Runner mit (Image-Cache,
Postgres-Startzeit, Warteschlange) — und bleibt richtig, wenn die Suite
schneller oder langsamer wird. Fehlt die `collected`-Zeile ganz, ist
`pytest` nie gestartet; steht dort ein `skipped`, haben sich Tests wegen
einer fehlenden Datenbank selbst uebersprungen, und genau das sieht man an
der Statusfarbe nicht.

Die Dauer bleibt ein **Hinweis**: weicht sie stark ab, sieht man nach — und
zwar mit `--durations=15`, das im Job fest eingeschaltet ist. Sie ist nur
kein Beleg mehr.

Und die Umkehrung, die genauso zaehlt: ein **gruener** Lauf ohne
`collected`-Zeile hat nichts geprueft (§5.55 ist genau dieser Fall, dort
ein Vier-Sekunden-Echo anstelle eines Playwright-Laufs).

Vergleichswerte und der Handgriff stehen in RUNBOOK §10n.

**Warum das nicht selbstverstaendlich ist:** Die Oberflaeche zeigt die
Dauer klein neben dem Status, und der Status ist das, worauf man sieht.
`gh pr checks` gibt sie sogar in derselben Zeile aus — man muss sie nur
lesen. Der Fehler ist nicht, sie nicht zu finden, sondern nicht nach ihr
zu fragen.

**Querverweise:** §5.80 (unfixierte Abhaengigkeiten — der Grund, warum der
Lauf ueberhaupt frueh abbrach; Alembic 1.18.4 gegen 1.20.0 ist dort der
dritte Fall), §5.55 (gruener Kurzlauf, der nichts geprueft hat — das
Gegenstueck), §5.25 (stale Checks: der angezeigte Lauf gehoert womoeglich
zu einem anderen Commit), §5.50 (Lokal-DB-Verify — waere er moeglich
gewesen, haette die Migration hier nie CI gebraucht; B-18-5).

### 5.82 Eine halb gefaelschte Zeitquelle ist schlimmer als keine

**Anlass, 29./30.09.2026.** Der CI-Job `lint-and-test` sprang von rund 3 auf
**18 Minuten**. Ich habe das zunaechst als "neues Normal" eingeordnet — mehr
Tests, laengere Laufzeit — und vorgeschlagen, den Vergleichswert in RUNBOOK
§10n aufzuweiten. Der Hotelier hat widersprochen und eine Ursachenanalyse
verlangt. Er hatte recht.

Gemessen mit einer Uhr, die pro Aufruf eine Millisekunde weiterlaeuft:

```
Fenster: 15 min = 900 s
Schleifen-Durchlaeufe bis Ablauf: 900 000
Vorgesehen waren 30 (alle 30 s).
Faktor: 30 000x
```

Die Ursache steht in zwei Zeilen einer Test-Fixture:

```python
async def fake_sleep(seconds): return None      # ersetzt
# _now bleibt die echte Wanduhr                 # NICHT ersetzt
```

Die Warte-Schleife rechnet `deadline = _now() + timeout` und wartet dann in
Runden `await _sleep(poll_interval)`. Faelscht man **nur** `_sleep`, laeuft
sie so schnell, wie die Datenbank antwortet — bis das Fenster in *echter*
Zeit abgelaufen ist. Ein einziger Test (`test_inbound_test_no_heartbeat_
aborts`, ohne Reading, also volles Fenster) trug damit **15 Minuten** der
18-Minuten-Laufzeit.

**Warum das schlimmer ist als gar keine Attrappe:** Eine Schleife ohne Fake
wartet 15 Minuten und ist offensichtlich zu langsam — das faellt beim ersten
Lauf auf. Eine halb gefaelschte sieht aus wie eine Attrappe, verhaelt sich
wie die Wirklichkeit und versteckt sich hinter einer Gesamtlaufzeit, die
niemand einem einzelnen Test zuordnet. Sie hat zwei Sprints ueberlebt.

#### Die Regel: Zeit ist EIN Wert, nicht zwei Funktionen

Getrennte Einhaengepunkte fuer "jetzt" und "warten" lassen sich einzeln
ersetzen — und genau das ist der Fehler, den man nicht sehen kann. Im Repo
seit Sprint 19:

```python
@dataclass(frozen=True, slots=True)
class Clock:
    now: Callable[[], datetime]
    sleep: Callable[[float], Awaitable[None]]

REAL_CLOCK = Clock(now=_real_now, sleep=_real_sleep)   # Produktions-Default
def virtual_clock(start): ...                          # Tests, springt beim sleep
```

`scripts/pairing/clock.py`. Wer die Uhr ersetzt, ersetzt beides; die Haelfte
gibt es nicht mehr. Der Default ist die **echte** Uhr — sonst wuerde ein
vergessener Parameter im Betrieb nicht warten.

**Regel:** Jede Warte-Schleife, die eine Frist gegen eine Uhr haelt, bekommt
Uhr und Warten als **einen** injizierten Wert. Zwei getrennte
`monkeypatch`-Ziele sind ein Konstruktionsfehler, keine Bequemlichkeit.

**Und die Gegenprobe gehoert in die Suite:** ein Test, der die
Schleifen-Durchlaeufe **zaehlt** und gegen `Fenster / Abstand` haelt. Ohne
ihn kommt derselbe Fehler beim naechsten Fake zurueck, und wieder sieht man
nur eine Gesamtlaufzeit.

#### Zweiter Teil: `--durations` gehoert in den CI-Job, nicht in die Diagnose

§5.81 sagt, bei einem roten Lauf ist die Laufzeit mitzulesen. Das hat hier
funktioniert — aber es sagt nur, **dass** es langsam ist, nicht **wo**. Die
Suche nach dem Verursacher kostete einen eigenen Lauf.

`pytest --durations=15` steht seither fest im Job. Es kostet nichts und
liefert die Antwort im Log desselben Laufs, der die Laufzeit gemeldet hat.

**Regel:** Ein Diagnose-Schalter, der nichts kostet, gehoert eingeschaltet
und nicht in eine Anleitung. Eine Anleitung braucht jemanden, der sie im
richtigen Moment liest.

#### Dritter Teil, in eigener Sache

Ich habe eine Laufzeit-Verschlechterung um den Faktor sechs als Normalwert
eingeordnet und vorgeschlagen, den Vergleichswert nachzuziehen. Das ist
dieselbe Bewegung wie ein aufgeweiteter Schwellwert an einem Alarm, der zu
oft anschlaegt: der Melder wird leiser gestellt, statt die Ursache zu
suchen. §5.79 sagt, ein Melder, dem niemand mehr glaubt, ueberwacht nichts —
ein Vergleichswert, der jeder Messung nachgibt, vergleicht nichts.

**Regel:** Ein Normalwert wird nicht an eine neue Messung angepasst, solange
die Abweichung nicht erklaert ist. Erst die Ursache, dann die Zahl — und
wenn die Ursache ein Fehler ist, bleibt die Zahl.

**Querverweise:** §5.81 (Laufzeit als Diagnose-Signal — die Regel, die den
Befund ueberhaupt sichtbar gemacht hat), §5.59 (freezegun greift nicht in
Fixtures — dieselbe Familie: Zeit, die nur teilweise kontrolliert ist),
§5.79 (ein Melder, dem niemand glaubt; hier der Vergleichswert statt des
Alarms), §5.68 (Behauptung vs. Befund — "neues Normal" war eine Behauptung
ohne Messung), RUNBOOK §10n (der Beleg-Anker — von der Laufzeit-Schwelle
auf die Testzahl umgestellt, weil die alte Schwelle nach diesem Fix einen
gesunden Lauf als Abbruch gemeldet haette).

### 5.83 Eine Zusicherung gilt nur auf der Ebene, auf der sie geprueft wurde (H-6, 09.10.2026)

H-6 hat einen Rueckfallpunkt gebaut und fuer belastbar erklaert. Innerhalb
von zwei Tagen fielen **drei** Zusicherungen auf, die nicht hielten — alle
drei vom Hotelier gefunden, keine im Code, den der Sprint angefasst hatte:

| Zusicherung | Stimmte auf Ebene | Widerlegt auf Ebene |
|---|---|---|
| „`PIN_SHA` ueberlebt den Timer" | das **Skript** tut, was es soll | das Skript **liegt im Working-Tree** und geht beim Pin mit zurueck; der naechste Tick startet die alte Fassung |
| „Rueckfall ueber additive Migrationen ist zulaessig" | das **Schema** ist vorwaertskompatibel | **Alembics Buchfuehrung**: die Revision in `alembic_version` steht nicht im `versions/` des alten Images, `upgrade head` bricht ab, bevor Schema geprueft wird |
| „Digest bitgleich, also rekreiert `up -d` nichts" | die **Registry**: der Digest ist tatsaechlich identisch | **Compose' Neustart-Urteil**: es vergleicht auch die Image-**Referenz**, und die aendert sich mit jedem Commit-Tag |

Der dritte Fall ist der lehrreichste, weil die Zusicherung dort in der
**Begruendungs-Spalte einer Entscheidung** stand (AE-77 §1, Weg C gegen
Weg A). Eine falsche Zusicherung in einer Begruendung ueberlebt die
Entscheidung: wer spaeter liest, warum C gewaehlt wurde, erbt den Satz als
Eigenschaft des Systems. Die Wahl war trotzdem richtig — sie hing nie an
diesem Punkt. **Begruendungen gehoeren deshalb genauso gemessen wie
Zusicherungen**, und eine, die nur plausibel ist, wird als solche
gekennzeichnet.

Jedes Mal war die Begruendung richtig und unvollstaendig, und jedes Mal
war das Fehlerbild **leise**: der Lauf von Hand meldete korrekt, die
Pruefung nach der Anleitung war gruen, und der Schaden trat erst danach
ein — nach fuenf Minuten, beim Hochfahren der Container, oder als
unnoetiger Neustart, den niemand als Fehler erkennt.

**Die Lesson ist nicht „denke an den Working-Tree" oder „denke an
Alembic".** Sie ist: **wer eine Eigenschaft zusichert, nennt die Ebene, auf
der er sie geprueft hat.** „Der Pin haelt" ist keine Aussage, solange nicht
dabeisteht, *was* gehalten wurde — die Variable, die Datei, der Prozess,
der naechste Lauf. Eine Zusicherung ohne Ebene liest sich wie eine
Zusicherung ueber alle Ebenen, und genau so wird sie spaeter verwendet.

Praktisch heisst das fuer jede Infrastruktur-Zusicherung die Frage: **wer
fuehrt das aus, von welchem Dateistand, und was liest es dabei?** Bei H-6
haetten beide Faelle daran haengen muessen:

- *Wer fuehrt es aus?* → `ExecStart` zeigt in den Working-Tree, der
  zurueckgeht (Fall 1).
- *Was liest es dabei?* → `alembic_version` in der Datenbank, die nicht
  zurueckgeht (Fall 2).

**Der unbequeme Teil.** Ich habe in allen drei Faellen eine plausible
Kausalkette fuer einen Beweis genommen — §5.68 und §5.76 sagen genau das,
und es ist trotzdem dreimal in einen Sprint gelangt, der **selbst** von
Rueckfaellen handelt. Jede Messung war billig: Fall 2 war in zehn Minuten
belegt (alembic-Baum des Ziel-Commits gegen die Datenbank laufen lassen),
Fall 3 in fuenf (ein Image zweimal taggen, `up -d` zweimal laufen lassen,
Container-ID vergleichen) — jeweils **nachdem** die Frage gestellt war.
Das Teure ist nicht die Messung, sondern darauf zu kommen, dass eine
faellig ist.

Der brauchbare Ausloeser dafuer ist nicht „pruefe alles", sondern: **jede
Zusicherung, die ein Wort wie „also" enthaelt, ist eine Ableitung.** „Der
Digest bleibt bitgleich, `up -d` rekreiert **also** nichts" — der erste
Halbsatz war gemessen, der zweite nur gefolgert, und das Wort dazwischen
hat den Unterschied verdeckt.

**Und der konstruktive Teil:** In beiden Faellen war die Antwort derselbe
Mechanismus — **ein Waechter an der Stelle, an der der Zustand noch
pruefbar ist**, statt eines Satzes in der Anleitung. Das Skript prueft vor
dem Rueckfall, ob das Ziel-Skript den Pin kennt; es prueft vor dem
Rueckfall, ob das Ziel-Image den Revisions-Vorcheck mitbringt; und der
Entrypoint prueft vor dem Upgrade, ob er die Revision kennt. Eine Anleitung
braucht jemanden, der sie im richtigen Moment liest — und der richtige
Moment ist hier einer, in dem etwas kaputt ist (§5.82, dritter Teil, in
derselben Sache).

**Querverweise:** §5.68 (Behauptung vs. Befund — hier zweimal in eigener
Sache), §5.76 (Wirkung statt Mechanik; beide Faelle waren Mechanik, die
stimmte, bei Wirkung, die ausfiel), §5.79 (ein Audit gilt nur fuer den
Stand, den es gesehen hat — Schwesterfall: dort die Zeit, hier die Ebene),
§5.4 (CI und Image-Tagging kennen, **bevor** man Pinning baut — dieselbe
Familie, und der Grund, warum H-6 ein eigener Sprint war), §5.3 (ASCII in
allem, was Shell- und Locale-Grenzen ueberquert — der Vorcheck haette sonst
still versagt), AE-77 §10 und §11 (die beiden Faelle mit ihren Messungen),
RUNBOOK §10u Schritt 0a und 0b.

### 5.84 Ein Melder gegen eine Umwelt braucht ein relatives Kriterium, nicht eine hoehere Schwelle (Sprint 20e-b)

Regel 3b sollte ein abgefallenes Thermostat finden: ein Ventil ohne Kopf
steht offen, das Zimmer wird heiss. Umgesetzt als `Ist >= Soll + 5 K`, und
die 5 K waren gegenueber den 3 K des Gates schon der **vorsichtigere** Wert
(§5.27: der Vicki-Sensor verzerrt nur in diese Richtung).

**Am Tag der Freigabe meldete die Kachel 14 Geraete. Echt waren zwei.** Es
war Herbst, der Kessel aus, und die leeren Zimmer standen bei 22-24 °C ueber
ihrem Sollwert von 18 °C.

**Die naheliegende Reaktion ist die falsche.** „Dann 7 K" verschiebt den
Fehler in die Jahreszeit: im Januar waere dieselbe Schwelle blind. Eine Zahl,
die zweimal im Jahr von Hand nachgezogen werden muss und zwischendurch falsch
ist, ist keine Schwelle, sondern ein Wartungsvertrag. Und es ist derselbe
Zug, den §5.82 schon als Fehler benennt: den Melder leiser stellen, statt die
Ursache zu suchen.

**Die Ursache war die Bezugsgroesse, nicht ihr Wert.** Der Sollwert sagt, was
das Zimmer haben soll — nicht, was ein gesundes Zimmer unter denselben
aeusseren Bedingungen hat. Das zweite ist die Frage, die der Melder stellen
wollte.

**Regel:** Ein Melder, dessen Messgroesse von der Umwelt mitbewegt wird
(Aussentemperatur, Sonne, Jahreszeit, Netzlast, Tageszeit), braucht ein
Kriterium **relativ zu einer vergleichbaren Grundgesamtheit** — nicht einen
absoluten Grenzwert. Die Grundgesamtheit bewegt sich mit der Umwelt mit, der
Ausreisser nicht. Praktisch heisst das drei Entscheidungen, und alle drei
gehoeren benannt:

1. **Wer ist vergleichbar?** Hier: die nicht belegten Zimmer, weil in
   belegten Gaeste 22-24 °C einstellen. Eine falsche Grundgesamtheit ist
   schlimmer als eine absolute Schwelle, weil sie Objektivitaet vorspiegelt.
2. **Was, wenn die Grundgesamtheit zu klein ist?** Eine Mindestzahl, und
   darunter **kein** Urteil — nicht ein Rueckfall auf das absolute
   Kriterium. „Besser etwas als nichts" waere der alte Zustand, nur seltener
   und damit unberechenbar.
3. **Wo liegt die Grenze der Statistik?** Ein Median traegt bis 50 %
   Verunreinigung. Darueber ist der Melder blind, und das ist keine
   Nachlaessigkeit, sondern eine Eigenschaft. Sie gehoert in den Code, in die
   Betriebsdoku **und** in einen Test, der beide Richtungen festhaelt — sonst
   wird aus einer bekannten Grenze stillschweigend eine Zusicherung.

**Und die Schwelle wird gemessen, bevor sie gewaehlt wird.** Der relative
Abstand hat keinen Wert, den man aus der Physik herleiten kann. Die T0-Abfrage
am echten Datenstand hat gezeigt, dass der knappste echte Fall bei genau
3,0 K lag — deshalb 3,5 und nicht 3,0. **Eine Schwelle, die einen bekannten
Fall genau trifft, ist keine Schwelle, sondern ein Zufall.** Ein Test haelt
beide Werte fest, damit der naechste, der sie senken will, die Zahl daneben
findet.

**Was diese Lesson nicht sagt:** dass absolute Schwellen falsch sind. Die
Batterie-Stufen (§5.73) stehen zu Recht auf absoluten Spannungen — aber
**nicht**, weil eine bestimmte Spannung „leer" bedeutete.

Hier stand zuerst „eine Zelle bei 2,6 V ist leer". Das ist falsch, und der
Befund dazu liegt im Haus: Geraet 102 zeigte am 04.10.2026 um 15:02 einen
Median von 2,6 V, hielt ihn zwei Tage, und war ab dem 06.10. wieder bei
3,5 V — **ohne Tausch, mit lueckenlosem fCnt**. Der Wert war unter Last
gemessen, kein Lebensende. Die Betriebsregel lautet deshalb: **getauscht
wird bei drei Stunden Funkstille, die Spannung ist Information** (§5.73
Nachtrag). Eine Stufe ist kein Auftrag.

Der Grund, warum sie trotzdem **absolut** bleibt, ist ein anderer — und er
ist das Spiegelbild dieser Lesson. Bei der Zellspannung ist die gemeinsame
Bewegung **genau das, was man finden will**: die Zellen wurden im
September gemeinsam eingebaut (RUNBOOK §10h) und werden deshalb absehbar in
derselben Zeitspanne schwach. Faellt ein Median ueber sie mit ihnen, meldet
„relativ zu den anderen" **nichts** — ausgerechnet, wenn alle zu tauschen
sind. Das ist eine Erwartung aus dem gemeinsamen Einbaudatum und keine
Messung; sie taugt als Konstruktionsgrund, nicht als Befund. Bei der Raumtemperatur ist die
gemeinsame Bewegung das Wetter, also gerade **nicht** das Gesuchte.

**Die Probe ist deshalb nicht** „hat die Messgroesse eine gemeinsame aeussere
Ursache" — die hat sie fast immer irgendwie. Sie ist: **ist die gemeinsame
Bewegung das Stoersignal oder das Nutzsignal?** Wetter ueber 45 Zimmern:
Stoersignal, also relativieren. Gemeinsames Altern von 104 Zellen:
Nutzsignal, also nicht relativieren. Wer das verwechselt, baut einen Melder,
der im Normalfall ruhig ist und im Ernstfall schweigt.

**Querverweise:** §5.79 (ein Melder, dem niemand mehr glaubt, ueberwacht
nichts — der Grund, warum 14 Fehlalarme kein Kosmetikproblem sind), §5.82
(den Vergleichswert nachziehen statt die Ursache suchen — derselbe Zug, hier
an einer Schwelle), §5.76 (Wirkung statt Mechanik — 3b misst die Wirkung,
und diese Lesson ist, wie man sie richtig misst), §5.27 (die Verzerrung des
Vicki-Sensors, die zu den 5 K gefuehrt hat), §5.73 (der Gegenfall: absolute
Schwellen, wo sie hingehoeren), AE-74 (die Entscheidung mit ihren Messungen),
RUNBOOK §10t (was „ueber vergleichbaren Zimmern" fuer den Betrieb heisst).

### 5.85 Ein Knopf, der seinen Zustand zeigt, liest sich wie eine Beschriftung (Sprint 21 A3)

Auf `/devices` stand ein Knopf **„Sortierung: Fehlerstatus"**. Er war ein
Umschalter mit zwei Zuständen: ein Klick wechselte auf „Bezeichnung" und
schrieb `?sort=label` in die Adresse.

**Erkannt hat ihn niemand** — der Hotelier hat im Sprint-21-Brief
verlangt, ihn „als Beschriftung darzustellen oder zu entfernen", und ich
habe das in den Brief übernommen, ohne den Code zu lesen. Entfernen hätte
bei 104 Geräten die Suche nach Bezeichnung mitgenommen.

Der Grund ist nicht die Farbe oder die Größe: **der Knopf zeigte den
Zustand, nicht die Handlung.** „Sortierung: Fehlerstatus" ist eine
Aussage. Ein Knopf verspricht etwas zu tun.

**Regel:** Die Beschriftung eines Knopfes nennt die **Handlung**
(„Nach Bezeichnung sortieren"). Wer den **Zustand** zeigen will, nimmt eine
Form, die als wählbar gelesen wird — ein Auswahlfeld mit Beschriftung
daneben („Sortieren: Fehlerstatus"), wie es A3 jetzt tut.

**Die Probe:** die Beschriftung laut lesen. Kommt ein Satz heraus, der
etwas *behauptet*, ist es keine Schaltfläche. Kommt eine Aufforderung
heraus, stimmt es.

**Querverweise:** §5.57 (Tabellen-Header ohne sichtbaren Text — dort fehlte
die Bedeutung ganz, hier war die Handlung als Zustand getarnt), §5.77 (ein
Schalter ohne Wirkung; hier der Gegenfall: eine Wirkung, deren Schalter
nicht als solcher zu erkennen war).

### 5.86 Eine fremde Abhilfe ist eine Behauptung, bis die Meldung weg ist (Sprint 21 A1)

Recharts meldete `The width(-1) and height(-1) of chart should be greater
than 0` und nannte in derselben Zeile die Abhilfe: „add a minWidth(200) or
minHeight(288)". Genau diese beiden Werte hatte ich zu diesem Zeitpunkt
**schon gesetzt** — die Bibliothek zählte meine eigene Konfiguration auf
und warnte trotzdem, weil sie warnt, *bevor* sie die Mindestwerte anwendet.

Dazu kam eine zweite Falle: die naheliegende Abhilfe („Mindesthöhe am
Container") war seit Sprint 7 vorhanden (`h-72`). Wer sie einbaut, ohne
nachzusehen, baut nichts und glaubt, etwas behoben zu haben.

**Regel, drei Schritte und keiner davon optional:**

1. **Vorher messen** und den **Wortlaut** festhalten. Eine Warnung, die man
   nur vom Erzählen kennt, ist eine Behauptung (§5.68).
2. Die Abhilfe einbauen — und zuerst prüfen, ob sie nicht schon da ist.
3. **Nachher messen.** Ist die Meldung noch da, war die Abhilfe falsch,
   nicht unvollständig. Dann hilft die Ursache, nicht mehr davon.

Im Fall A1 war die Ursache, dass `ResponsiveContainer` seine Größe selbst
messen wollte; die Hülle misst sie jetzt und übergibt Zahlen statt
Prozente. Die Bibliothek wurde dafür nicht überredet, sondern an dieser
Stelle nicht mehr gebraucht.

**Und die Messung gehört in die Suite, nicht in eine Anleitung:** zwei
e2e-Tests lesen die Konsole mit und fallen, wenn die Meldung
zurückkommt (§5.82, dritter Teil — ein Diagnose-Schalter, der nichts
kostet, gehört eingeschaltet).

**Querverweise:** §5.68 (Behauptung vs. Befund), §5.83 (eine Zusicherung
gilt nur auf der Ebene, auf der sie geprüft wurde — hier: „die Abhilfe ist
dokumentiert" sagt nichts darüber, ob sie wirkt), §5.80 (dieselbe Familie
bei Abhängigkeiten: zwei Dinge hatten sich geändert, gesehen habe ich
eines).

### 5.87 Ein Test, der selbst committet, kann einen fehlenden Commit nicht sehen (Sprint 23 T4-A2b, 30.10.2026)

**Der Befund.** `mqtt_subscriber._handle_override_detection` hat so
committet:

```python
override = await handle_uplink_for_override(...)
if override is not None:
    await session.commit()
```

Der Dienst dahinter hat aber **vier** Pfade, die etwas schreiben und
`None` zurueckgeben — die abgewiesene Drehung unter der Gast-Sperre, das
freie Zimmer, das offene Fenster, der erkannte Geraete-Neustart. Alle
vier rufen `session.add(...)` plus `flush` und bekamen keinen Commit:
beim Verlassen des `async with` rollte die Sitzung zurueck.

Damit hat der einzige produktive Aufrufer dieses Pfades **seit Sprint 12a
T4 jede Off-Pipeline-Audit-Zeile verworfen.** Die Mechanik war gebaut,
in zwei Dokumenten beschrieben (AE-58 §9, §5.52) und wirkungslos. Erst
ein Rad-Test im Betrieb hat in die Naehe geleuchtet.

**Warum es kein Test gefunden hat, und das ist der eigentliche Punkt.**
Es gibt acht Tests zu diesen Gates, und alle acht pruefen die
`event_log`-Zeile. Sie rufen aber `handle_uplink_for_override`
**direkt**, mit ihrer eigenen Sitzung, und die committen oder lesen
innerhalb derselben Transaktion. Eine geflushte Zeile ist dort sichtbar —
mit Commit wie ohne.

Der Dienst war also vollstaendig geprueft und sein einziger Aufrufer gar
nicht. §5.61 sagt, dass in `services/` der Aufrufer committet; was dort
fehlte, ist die Umkehrung: **wer den Aufrufer nicht prueft, prueft die
Regel nicht.**

**Und beim Nachbauen wiederholt sich der Fehler sofort.** Der erste Test
zu genau diesem Befund lieh dem Subscriber die Test-Sitzung und las die
Zeile danach aus **derselben** Sitzung. Er war gruen — auch mit wieder
entferntem Commit. Aufgefallen ist das nur, weil die Mutationsprobe zu
dieser Aussage gruen blieb (§5.55: ein gruener Lauf, der nichts geprueft
hat). Der Test liest jetzt ueber eine zweite Verbindung.

**Regel, zwei Teile:**

1. **Fuer jeden Dienst, dessen Transaktion der Aufrufer traegt, gibt es
   mindestens einen Test, der durch den echten Aufrufer geht.** Nicht
   jeden Pfad — einen, der belegt, dass der Aufrufer committet. Bei
   mehreren Rueckgabe-Pfaden ist das der, der **nichts** zurueckgibt und
   trotzdem schreibt; der andere ist ohnehin gedeckt.
2. **Ein Test auf „ist persistiert" liest ueber eine zweite Verbindung.**
   Innerhalb der schreibenden Transaktion ist „geflusht" von
   „committet" nicht zu unterscheiden, und genau diesen Unterschied soll
   er pruefen.

**Die Gegenprobe, die man sich sparen kann:** ein Commit ohne offene
Aenderung kostet nichts. Eine Bedingung davor ist deshalb kein
Sparprogramm, sondern die Stelle, an der das naechste Gate vergessen
wird. In diesem Pfad steht der Commit jetzt unbedingt.

**Nachtrag vom 31.10.2026 — vier Faelle in drei Tagen.** Diese Lesson ist
am 30.10. aus **einem** Befund entstanden. Seither hat sie in jedem PR
dieses Sprints wieder gegriffen, und jedes Mal hat eine **Mutationsprobe**
sie gefunden und kein Test:

| | Der Dienst war geprueft | Der Aufrufer nicht |
|---|---|---|
| #351 | `handle_uplink_for_override` | der Subscriber committet nicht |
| #352 | der Lesehelfer fuer den Zonen-Sollwert | der Dispatch schreibt das Feld nicht |
| #353 | `sende_bei_aenderung` | der Sperr-Knopf ruft sie nicht |
| §10as | `pair_device(kind=…)` | `--kind` erreicht den Dienst nicht |

In allen vier Faellen lief der Test gegen die Funktion und nicht gegen den
Weg, der sie benutzt — und in allen vier Faellen war der Weg genau der, den
ein Mensch im Betrieb nimmt: der MQTT-Pfad, die Engine, der Knopf an der
Wand, die Kommandozeile am Montagetag.

**Die Regel oben ist richtig formuliert; was fehlt, ist der Reflex.**
Deshalb die Zaehlung hier: eine Lesson, die man vier Mal neu lernt, hat
ihre Zahl verdient. Beim naechsten Dienst mit genau einem Aufrufer ist der
erste Test der durch den Aufrufer, nicht der durch den Dienst.

**Querverweise:** §5.61 (der Aufrufer committet — hier aus der anderen
Richtung verletzt), §5.52 (Off-Pipeline-Audit-Muster, dessen Zeilen
betroffen waren), §5.55 (der gruene Lauf, der nichts prueft — doppelt:
beim alten Test und beim ersten neuen), §5.76 (Mechanik stimmt, Wirkung
fehlt), §0 S3 (Auditierbarkeit), STATUS §2cm.

### 5.88 Eine Pruefung auf Nutzzeilen, nicht auf die Datei (15.11.2026)

Nach dem Zurueckziehen des ADR-Plugins (#415) steht in
`chirpstack.toml` ein Abschnitt, der **erklaert**, warum der Eintrag
`adr_plugins` fehlt — und der nennt ihn dabei mehrfach. Ein
`grep -c adr_plugins` auf diese Datei zaehlt die Kommentarzeilen mit und
meldet eine Zahl groesser null, obwohl die Konfiguration richtig ist.

Dieselbe Falle war im Test schon einmal da, nur in der anderen Richtung:
`test_die_datei_steht_in_der_plugin_liste` suchte urspruenglich den
Dateinamen im ganzen TOML und blieb gruen, als eine Mutationsprobe die
Zeile aus der **Liste** entfernte — der Name stand noch im Kommentar
darueber.

**Regel:** Eine Pruefung auf eine Konfigurationszeile prueft die
**Zeile**, nicht das Vorkommen der Zeichenkette:
`grep -c '^[[:space:]]*adr_plugins'`, im Test die Zeilen ohne `#`.
Begruendung nicht Eleganz, sondern §5.79: ein Melder, der bei gesundem
Zustand rot zeigt, wird nach dem zweiten Mal ignoriert — und dann
ignoriert ihn auch, wer ihn braeuchte.

**Querverweise:** §5.79 (ein Melder, dem niemand glaubt), §5.55 (ein
gruener Lauf, der nichts geprueft hat — dieselbe Falle, andere Richtung),
§5.89.

### 5.89 Eine Konfiguration mit Geheimnissen wird gezielt geprueft, nie mit einem Zeilenfenster (15.11.2026)

Beim Ausfall vom 15.11.2026 (ChirpStack in der Neustart-Schleife, sieben
Minuten ohne Verarbeitung) lautete der Notfall-Befehl, den ich gegeben
habe, am Ende:

```bash
... && sed -i '/relais-feste-datenrate.js/d' /vol/chirpstack.toml && sed -n '36,46p' /vol/chirpstack.toml
```

Das Fenster `36,46` sollte den geaenderten Block zeigen. Durch das
Loeschen der Pfadzeile rutschte die Datei um **eine** Zeile nach oben, und
damit lag Zeile 46 auf `secret = "..."` — dem aufgeloesten
`CHIRPSTACK_API_SECRET`. Es stand auf dem Bildschirm und in der
Terminal-Historie.

**Der Fehler ist nicht der Zahlendreher, sondern das Mittel.** Ein
Zeilenfenster ist eine Angabe ueber die Datei **vor** der Aenderung; es
verschiebt sich genau in dem Moment, in dem man es benutzt, naemlich nach
dem Loeschen oder Einfuegen. Und es weiss nichts darueber, was sonst in
der Naehe steht.

**Regel:** Eine Konfigurationsdatei, in der ein Geheimnis stehen kann,
wird **gezielt** geprueft — `grep -n <schluessel>`, `grep -c
'^[[:space:]]*<schluessel>'` — und nie mit `sed -n 'a,bp'`, `head`,
`tail` oder `cat`. Das gilt fuer gerenderte Dateien in Volumes genauso
wie fuer `.env`; die gerenderte Fassung ist die gefaehrlichere, weil in
ihr die Platzhalter **aufgeloest** sind.

Zwei Befehle statt einem sind der Preis. Beim naechsten Notfall ist das
die billigere Haelfte.

**Folge im konkreten Fall:** `CHIRPSTACK_API_SECRET` rotieren (Liste
Mi 18.11.). Es signiert die API- und UI-Sitzungstoken von ChirpStack;
nach dem Wechsel sind laufende Anmeldungen in der ChirpStack-Oberflaeche
und ausgestellte API-Token ungueltig. Die Anwendung ist nicht betroffen,
der Downlink-Weg laeuft ueber MQTT (§5.28).

**Querverweise:** §5.88 (dieselbe Datei, die andere Pruefung), RUNBOOK
§10bb (die Notreparatur, aus der es kam), §5.3 (Encoding — die andere
Familie von Fehlern, die man erst am Ausgabestrom sieht).

### 5.91 Ein Digest kann die richtige Form und die falsche Bedeutung haben (16.11.2026)

Beim Festnageln der acht fremden Images habe ich die Digests aus einer
Uebergabe uebernommen und vor dem Einbauen nachgelesen. Dabei stand bei
**allen acht** derselbe Wert zweimal da:

```
redis:7-alpine
  RepoDigests: ["redis@sha256:7aec734b2bb2…"]
  Id:          sha256:7aec734b2bb2…
```

Das sieht nach einem Fehler aus — normalerweise ist `.Id` der
**Config**-Digest und `.RepoDigests[0]` der **Manifest**-Digest, und die
beiden sind verschieden. Hinter `image: name@sha256:…` gehoert der
Manifest-Digest; ein Config-Digest laesst sich nicht ziehen.

**Die Erklaerung war keine Verwechslung, sondern der Image-Store.** Der
Server laeuft mit Docker 29.4.0 und dem containerd-Store
(`docker info` → `Storage Driver: overlayfs`, `driver-type:
io.containerd.snapshotter.v1`). Dort liefert `.Id` den Manifest-Digest,
und die Gleichheit ist richtig. Bestaetigt am `Descriptor`:
`application/vnd.oci.image.index.v1+json` — der Digest des Multi-Arch-Index,
genau der ziehbare Wert.

**Warum das eine Lehre ist und nicht eine Fussnote.** Haette ich die
Gleichheit als Tippfehler abgetan und „den anderen" Wert genommen, waere
nichts aufgefallen: das Image liegt lokal, Compose zieht per Vorgabe
`missing`, und kein Neustart haette es gemerkt. Der falsche Digest waere
erst in dem Moment aufgeschlagen, fuer den das Festnageln gebaut ist —
wenn das Image **fehlt** und wirklich gezogen werden muss, also
mitten im Stoerfall. Ein Fehler, der genau dann zuschlaegt, wenn die
Absicherung greifen soll, ist schlimmer als keine Absicherung.

**Regel:** Bei einem Digest, einer ID oder einem Hash, der aus einem
Werkzeug kommt, nicht nur den Wert pruefen, sondern **welche Art von Wert
es ist**. Konkret fuer Images: immer `.RepoDigests` lesen, nie `.Id` —
auch wenn beide gleich aussehen, denn auf einem Host mit `overlay2`
tun sie das nicht.

**Das Muster dahinter** ist §5.51 (ein Feld, zwei Bedeutungen) eine Ebene
tiefer: hier hat **ein Wert** zwei Bedeutungen, je nach Umgebung, aus der
er kommt. Und es ist §5.68: die Uebergabe nannte „Digest", und das war ein
Anspruch, kein Befund — der Befund brauchte `docker info`.

**Querverweise:** §5.51 (ein Feld, zwei Bedeutungen), §5.68 (Anspruch
gegen Befund), RUNBOOK §10bg (das Nachzieh-Ritual, in dem der Hinweis als
Warnkasten steht), `docs/status/2026-11-16-image-digests.md`.
### 5.92 Ein Protokoll in UTC neben einer Uhr in Ortszeit (16.11.2026)

Am 16.11.2026 habe ich dem Betreiber gemeldet, der Regler stehe seit
einer Stunde. Die Begruendung sah zwingend aus:

```
Serverzeit: 2026-11-16 08:52:01 CET
letzte Worker-Zeile: [2026-11-16 07:52:00] Task ... received
```

Eine Aufgabe angenommen, keine Abschlusszeile, eine Stunde Stille. Ich
habe daraufhin nach Sperren, OOM-Kills und Warteschlangen gesucht --
alles leer -- und das Ganze als dringend eskaliert.

**Es war nichts.** Die Container protokollieren in **UTC**, die Shell
antwortet in **CET**. „07:52" war 08:52 Ortszeit, also eine Minute vor
meinem Blick. Der Beweis lag die ganze Zeit daneben: juengste
``event_log``-Zeile 08:53:23, **1078 Zeilen in fuenf Minuten**.

**Zum zweiten Mal in zwei Tagen.** Am 15.11. hatte dieselbe
Verwechslung mich eine Downlink-Verzoegerung vermuten lassen, die es
nicht gab -- Class C liefert in einer Sekunde. Beim zweiten Mal war der
Schaden groesser, weil ich die Fehldiagnose nicht nur gedacht, sondern
als dringenden Befund gemeldet habe.

**Die Regel, und sie ist mechanisch:** Ein Zeitstempel aus
``docker logs`` wird **nie** mit einer Wallclock-Erwartung verglichen.
Entweder beide Zeiten in einem Befehl holen und umrechnen, oder -- besser
-- die Frage an die Datenbank stellen, wo ``AT TIME ZONE
'Europe/Vienna'`` die Zone erzwingt:

```sql
SELECT max(time) AT TIME ZONE 'Europe/Vienna' FROM event_log;
```

**Und die Gegenprobe vor der Meldung:** „Laeuft der Dienst?" wird an
**Daten** gemessen, nicht an Protokollzeilen. Eine fehlende Logzeile hat
viele harmlose Ursachen (Zone, Puffer, Loglevel, Rotation); eine fehlende
``event_log``-Zeile hat keine. Wer eine Stoerung melden will, holt
vorher den Zaehler.

**Das Muster dahinter** ist §5.68 mit einem Zeitstempel: zwei Zahlen
nebeneinanderzulegen ist noch kein Befund, solange nicht geprueft ist,
ob sie dieselbe Einheit haben. Und es ist §5.79 von der anderen Seite --
diesmal war nicht der Melder unglaubwuerdig, sondern der Leser.

**Querverweise:** §5.65 (dieselbe Verwechslung im Code, nicht in der
Diagnose), §5.68 (Anspruch gegen Befund), §5.79 (ein Melder, dem niemand
glaubt), RUNBOOK §10bd (``relais_auswertung`` rechnet deshalb in
Ortszeit und sagt es in der Kopfzeile).

### 5.93 Ein Fehler, der auf seinen ersten echten Wert wartet (18.11.2026)

Am 18.11.2026 stand auf beiden Relais-Seiten in Rot: **„Der Stand des
Relais ist nicht abrufbar."** Nicht ein Wert fehlte — die **ganze Karte**
war weg: Schaltzustand, Sperrgrund, Wächter-Zeile und alle vier
Handgriffe.

Der Weg dorthin war nicht der naheliegende. Gemessen im Browser:

```
GET /api/v1/devices/109/relay   ->  200
"snr_db": "-8.0"        (String)
"rssi_dbm": -105        (Zahl)
```

**200, richtige Daten, kein Auth-Problem, keine Route kaputt.** Der
Spiegel verlangte ``snr_db: z.number()``, Pydantic schreibt ein
``Decimal`` ohne ``field_serializer`` aber als **String** — ``parse``
warf, und TanStack Query zeigte den Fehler-Zustand der Karte.

**Warum es zwei Tage nach dem Einbau losging.** Das Feld kam am
16.11. dazu (Migration 0041). Solange die Relais keine ``rxInfo``
schickten, war es ``null`` — und ``null`` passt in jeden Spiegel. Der
Fehler lag fertig da und wartete auf den ersten echten Wert. Das ist die
Sorte Defekt, die **nicht** mit dem Deploy auffällt, sondern mit dem
ersten Datensatz, der das Feld füllt: ein neues optionales Feld ist erst
dann geprüft, wenn es nicht ``null`` war.

**Drei Wachposten haben nebeneinander geschwiegen:**

1. ``test_decimal_serialisierung.py`` prüft genau das — aber über eine
   **handgepflegte Modell-Liste**, und ``RelaisStand`` stand nicht darin.
   Der Kopf der Datei warnt vor dieser Falle **für Felder** („eine
   handgepflegte Liste waere dieselbe Falle eine Ebene hoeher") und ist
   ihr auf der Ebene der **Modelle** selbst erlegen.
2. Der Backend-Test sagte ``assert Decimal(str(koerper["snr_db"])) ==
   Decimal("-6.0")``. Das ``str()`` nimmt Zahl **und** String entgegen:
   **eine Zusicherung, die den Typ erst wegkonvertiert, prüft ihn
   nicht.** Sie war grün, während die Produktion rot war.
3. Der Playwright-Mock trug ``snr_db: null`` — meine Annahme darüber,
   was das Backend sendet, statt dessen Ausgabe (§5.79 Teil zwei).

**Dasselbe Muster, zum zweiten Mal.** Am 07.10.2026 hat ``Decimal``
ohne Serializer die Geräteliste abgeschossen
(``a.toFixed is not a function``, ``lib/api/zahlen.ts``). Damals war die
Lehre „Feld in den Serializer". Sie war zu klein: die Lehre ist **„die
Liste, die das sichert, darf nicht von Hand gepflegt sein"**.

**Die Regeln daraus:**

- Ein ``Decimal`` an einer API-Grenze ist ohne ``field_serializer`` ein
  **String**. Das gilt auch für Modelle, die direkt in
  ``api/v1/*.py`` stehen und nicht in ``schemas/``.
- Eine Typ-Zusicherung wird **auf den Typ** geschrieben
  (``isinstance(wert, int | float)``), nicht auf den Wert nach einer
  Umrechnung.
- Ein neues optionales Feld braucht einen Test mit einem **Wert**, nicht
  nur mit ``null`` — sonst verschiebt sich der erste Lauf in die
  Produktion.
- Eine Karte, deren Spiegel streng ist, fällt **vollständig** aus. Für
  eine Zierzahl am Fuß ist das die falsche Härte; die zweite Linie
  (``dezimalFeld``) nimmt ihr diese Macht.

**Querverweise:** §5.63 (Zod als Spiegel der Pydantic-Schemata), §5.79
(ein Erwartungswert, der nicht aus der Spezifikation kommt), §5.88 (eine
Zusicherung auf die ganze Datei ist keine auf die Stelle), §5.89
(Konfiguration mit Geheimnissen gezielt prüfen — dieselbe Familie:
gezielt statt pauschal).

### 5.94 Eine Zahl, die das Programm nur ausgibt, prüft kein Test (01.12.2026)

`event_log_verdichten` hat vom 27.11. bis zum 01.12.2026 in **jeder**
Zeile `0.0 MB` gemeldet — im Trockenlauf und im echten Lauf. Die Ursache
steckte in einer Signatur: `chunks_detailed_size` nimmt eine
**Hypertable** und gibt eine Zeile je Chunk zurück. Mit einem **Chunk**
aufgerufen gibt sie **keine Zeile** und **keinen Fehler**; die Summe
daneben wurde `NULL`, und das `coalesce` machte daraus eine Null.

**Die Testdatei hatte zehn Zusicherungen gegen echtes TimescaleDB** —
§5.50 war befolgt, und keine davon las die Bytes. Geprüft war, was das
Werkzeug **entscheidet**: wie viele Chunks jenseits der Grenze liegen,
welche davon verdichtet sind, dass der Trockenlauf nichts ändert, dass
nach dem Lauf alle Zeilen noch da sind. Die Größe steuert keinen Zweig im
Programm. Sie wird nur gedruckt. Deshalb hat sie niemand geprüft.

**Der Betreiber liest aber genau sie.** Am 01.12.2026 liefen 28 Chunks
mit zehn Gigabyte als „0,0 MB" durch; dass der Handgriff gewirkt hatte,
war erst an `df` zu sehen (25 → 35 GB frei). Eine Ausgabe, auf die
jemand eine Entscheidung stützt, gehört zum Vertrag des Programms — auch
wenn im Code niemand sie liest.

**Regel:** Für jeden Wert, den ein Werkzeug **ausgibt**, damit ein Mensch
daran etwas entscheidet, gehört eine Zusicherung in die Tests. Sie muss
nicht genau sein: ein `> 0` hätte hier gereicht.

**Aber sie muss auf dasselbe Verfahren zielen.** `pg_total_relation_size`
auf den sichtbaren Chunk wäre nach der Verdichtung fast null (gemessen:
24 kB gegen 368 kB), also ein Gewinn von 99 Prozent, den es nicht gibt.
Die Zusicherung hält deshalb die zwei Zahlen gegeneinander, statt nur
„größer als null" zu sagen — sonst deckt sie den einen Fehler ab und
lässt den nächsten durch.

**Querverweise:** §5.68 (Behauptung gegen Befund — hier war die
Behauptung eine gedruckte Zahl), §5.50 (gegen echtes Postgres laufen —
war erfüllt und hat nicht genügt), §5.55 (ein grüner Lauf, der nichts
geprüft hat), §5.76 (Wirkung statt Mechanik: `df` hat es gezeigt, der
Status nicht), §5.88 (eine Zusicherung auf die Stelle statt auf die ganze
Datei), RUNBOOK §10bh und §10bm.

### 5.95 Eine Ortszeit-Mitternacht, die `.date()` auf den Vortag legt (05.12.2026)

`time_bucket('1 day', time, 'Europe/Vienna')` gibt die **Ortszeit**-
Mitternacht zurück — als `timestamptz`, also als Zeitpunkt. Im Winter ist
das `2026-12-05T00:00+01:00`, und derselbe Zeitpunkt in UTC ist
`2026-12-04T23:00Z`. asyncpg liefert ihn als UTC-`datetime`, und
`.date()` darauf ergibt **den 4.** — einen Tag zu früh.

Gefunden beim ersten Lauf von `services/wetter.lies_aussentage` gegen die
echte Datenbank: 36 Messwerte vom 05.12. standen als Tageszeile des
04.12. da. **Der Fehler ist unsichtbar**, weil die Zeile plausibel
aussieht: ein Tag, ein Mittelwert, nichts fehlt. Sichtbar wird er erst
neben einer zweiten Reihe — Belegung, Heizbedarf, Gasrechnung —, und dann
ist die Verschiebung eine Aussage über den falschen Tag.

**Richtig:** erst in die Ortszone, dann der Tag.

```python
zone = ZoneInfo(DEFAULT_HOTEL_TIMEZONE)
tag = zeile.tag.astimezone(zone).date()   # nicht zeile.tag.date()
```

**Dasselbe gilt für `::date` in SQL.** Ein `t.tag::date` liest den
Zeitpunkt in der **Sitzungszone** des Servers (bei uns UTC) und hat
genau denselben Fehler — nur ohne Python-Code, in dem man ihn sucht. Wer
den Tag als Tag braucht, lässt die Marke als `timestamptz` kommen und
rechnet sie oben um, oder schreibt `AT TIME ZONE` explizit dazu.

**Die Probe, und sie kostet eine Minute:** einen Messwert um **23:30
UTC** schreiben und prüfen, in welcher Tageszeile er landet. Im Winter
muss es der **Folgetag** sein. Ein Test, der nur Werte um die Mittagszeit
prüft, ist gegen diese Klasse blind — und Mittagswerte sind das, was man
beim Schreiben eines Tests zuerst hinschreibt.
(`test_wetter.py::test_der_tag_ist_ein_ortszeit_tag`)

**Querverweise:** §5.74 (Kalendertag-Strings im Frontend nie durch
`new Date()` — dieselbe Wurzel, eine Ebene höher), §5.65 (UTC-Wallclock
gegen Lokal-Konfiguration in der Engine — dieselbe Wurzel, eine Ebene
tiefer), §5.59 (zwei Zeitquellen in einem Test), §5.53 (die Zone steht in
Migration `0045` **und** in `rules.constants`; ein Test hält sie
gegeneinander), RUNBOOK §10bo.

---

## 6. Pre-Push-Backend (Win-Host, PowerShell)

Lokale Toolchain auf `C:\Users\User\dev\heizung-sonnblick\backend\.venv` — ersetzt CI-Format-Loops und den ruff-`--diff`-Trick aus Sprint 9.9 T1-T5.

**Einmaliges Setup (bereits durch, falls fehlt erneut):**

```powershell
winget install --id Python.Python.3.12 -e --silent
winget install --id astral-sh.uv -e --silent
# Neue Shell oeffnen, damit PATH greift
cd C:\Users\User\dev\heizung-sonnblick\backend
uv venv --python 3.12
.\.venv\Scripts\Activate.ps1
uv pip install -e ".[dev]"
```

**Vor jedem Backend-Push (Pflicht):**

```powershell
cd C:\Users\User\dev\heizung-sonnblick\backend
.\.venv\Scripts\Activate.ps1
ruff format .
ruff check . --fix
mypy src
pytest -x
```

Erst nach allen vier grün: `git push`. Lokaler Voll-Lauf <10 Sek; ersetzt 1-2 Min CI-Iteration und alle Format-Fix-Cascades aus Sprint 9.9 T1-T5.

**DB-Tests:** skippen lokal (kein `DATABASE_URL`); CI-Pipeline hat den Postgres-Service-Container und führt sie aus.

**Frontend (analog):**

```powershell
cd C:\Users\User\dev\heizung-sonnblick\frontend
npm run type-check
npm run lint
npm run build
```

**e2e lokal (Playwright), ab 25.10.2026 mit Schranke.** Ein Lauf bricht ab,
wenn `API_PROXY_TARGET` nicht auf localhost zeigt. Grund: ungemockte
API-Anfragen gehen über den Rewrite aus `next.config.mjs` an dieses Ziel,
und in `frontend/.env.local` steht lokal ein Produktions-Ziel — also **die
Produktion dieses Hauses**. (Stand 07.11.2026 steht dort noch
`heizung-test.hoteltec.at`, ein Name, der nicht mehr bedient wird; die
Schranke greift unabhängig davon, weil sie nur auf „nicht localhost" sieht.) Die Begründung samt
Anlass steht im Docstring von `frontend/tests/proxy-ziel.ts`.

Die Datei des Betreibers bleibt unverändert; der Wert aus der Shell
gewinnt (Next überschreibt keine gesetzte Variable):

```powershell
cd C:\Users\User\dev\heizung-sonnblick\frontend
$env:API_PROXY_TARGET = "http://127.0.0.1:9"
$env:PORT = "3133"   # eigener Port, nicht 3000 — siehe Goldene Regel 12
npx playwright test
```

Dort lauscht nichts, und das ist beabsichtigt: eine Anfrage, die dort
ankommt, ist ein fehlender Mock. Der Rückhalt in
`frontend/tests/e2e/fixtures.ts` bricht sie schon im Browser ab und nennt
den Pfad im Test, der sie ausgelöst hat.

**Der eigene Port ist nicht Kosmetik.** Lokal gilt
`reuseExistingServer: true`. Läuft auf dem Port schon ein Next — ein
`npm run dev` des Betreibers etwa, oder ein Server, der vom vorigen Lauf
noch herunterfährt —, startet Playwright keinen eigenen. Dann erreicht die
geprüfte Umgebung diesen Prozess nie, und er proxyt weiter nach **seiner**
`.env.local`. Zweimal beobachtet am 25.10.2026: einmal als Lauf, der
`ERR_CONNECTION_REFUSED` auf 231 Tests meldete (§5.55-Familie: ein Lauf,
der nichts geprüft hat).

### 5.96 Sechs Lesestellen mit sechs eigenen Annahmen, und eine Attrappe, die nie gegen das Original gehalten wurde (11.12.2026)

Vom 28.11. bis zum 10.12.2026 hat die Engine hausweit keinen Sollwert
mehr gesendet. Zwölf Tage, 69 Geräte, 39 Zimmer. Die Ursache war eine
Zeile: `entprellen` las seinen Merker mit `roh.get("seit")` — einem
`str`-Schlüssel in einem Wortschatz aus `bytes`, weil
`redis_client.get_redis_client` den Client **ohne** `decode_responses`
baute. Das Ergebnis war immer `None`, also „kein Merker", also
„sammeln". Jeden Tick, jedes Gerät, für immer.

**Die Lesson ist nicht „achte auf bytes".** Sie hat zwei Hälften, und
beide sind strukturell.

**Erste Hälfte: der Fehler war nicht die Zeile, sondern dass es sechs
Zeilen gab.** Sechs Stellen lasen aus Redis, und jede traf die Frage
„was kommt hier eigentlich zurück" **neu**. Fünf trafen sie richtig,
jede mit eigenem Normalisierer: `engine_abgleich._zu_int` und
`entprellen._zu_int` — zweimal derselbe Umwandler in zwei Fassungen —,
`resync_flag._als_grund` mit einem `isinstance(bytes)`-Zweig,
`health_tasks` mit `cast(bytes | None, ...)` und `.decode()`. Jeder
davon war korrekt und jeder war eine **private** Annahme.

Die erste Reparatur (PR #469) hat die eine Zeile gerichtet und im
Docstring begründet, warum sie **nicht** zentral eingreift: §0 S6, ein
Vertrag am Client stellt sechs Module gleichzeitig um. Das war falsch,
und der Betreiber hat es verworfen. **Sechs Module mit sechs Annahmen
sind der Fehler, nicht seine Vermeidung** — die siebte Lesestelle, die
jemand schreibt, trifft die Frage wieder neu und kann sie wieder falsch
treffen. S6 verlangt Beweislast für Komplexität; sechs Normalisierer
**sind** die komplexere Variante.

Der Vertrag steht seither an einer Stelle
(`redis_client.DECODE_RESPONSES`), mit zwei gemeinsamen Umwandlern und
einem Test, der ihn festhält. Die Mutationsprobe, die das belegt:
`entprellen.py` von `origin/develop` — also **unverbessert** — läuft
unter dem Vertrag grün. Der zentrale Eingriff hätte den Vorfall ohne
den Fix an der Lesestelle verhindert.

**Zweite Hälfte, die teurere: der Doppelgaenger war nie gegen das
Original gehalten.** `_FakeRedis.hgetall` in `test_sprint25_entprellen.py`
gab `dict[str, str]` zurück. Der echte Client gab `dict[bytes, bytes]`.
Die Attrappe war nicht nachlässig geschrieben — sie war **plausibel**,
und niemand hat sie je gefragt, ob sie stimmt. Zwölf Tage hat sie
gemeldet, dass alles in Ordnung ist (§5.55 in Reinform: ein grüner Lauf,
der eine Lage geprüft hat, die es nicht gibt).

**Regel:** Eine selbstgebaute Attrappe für eine externe Schnittstelle
braucht einen Test, der **denselben Fragebogen** an sie und an das
Original stellt und die Antworten vergleicht — Typ **und** Wert. Nicht
Zusicherung gegen Zusicherung: nur der Vergleich mit dem Original kann
eine Attrappe überführen. Wo es ein gepflegtes Paket gibt (`fakeredis`,
`moto`, `responses`), ist der Eigenbau ohnehin die schlechtere Wahl —
er ist eine zweite Implementierung der Fremdsoftware, und niemand
pflegt sie.

**Und der Schalter gehört nicht zweimal.** Der Doppelgaenger liest
`decode_responses` jetzt aus `redis_client` und bietet keinen eigenen
Parameter an; ein mitgegebener wird verworfen. Der Schutz ist nicht
Sorgfalt, sondern die **fehlende zweite Stelle** — wer ihn freundlicher
stellen will, dreht den Vertrag und damit die Produktion mit.

**Die Diagnose-Spur, falls es wieder passiert.** Der Produktionstrace
trug die Antwort im Text: `entprellen.pruefe` hat zwei Zweige, die
„gesammelt" sagen, und sie sind unterscheidbar — mit `alter=` wurde ein
Merker gefunden, ohne `alter=` nicht. Auf Produktion stand in **jeder**
Zeile die Form ohne. Dass zwei Zweige mit gleichem Ausgang verschiedene
Begründungen schreiben, hat die Ursache in Minuten statt Stunden
geliefert; das ist §0 S3 (Auditierbarkeit) in seiner nützlichsten Form.

**Was an dieser Sorte Fehler nicht normal ist: die Dauer.** Ein Melder,
der die **Wirkung** überwacht — „die Engine hat seit zwei Stunden
hausweit keinen Befehl gesendet" — hätte am 28.11. um 09:00 gemeldet,
unabhängig davon, welcher Mechanismus kippt. Er ist mit #469 gebaut
(`services/engine_waechter.py`). §5.76 sagt genau das, und es hat zwölf
Tage gekostet, es hier zu lernen.

**Querverweise:** §5.55 (ein grüner Lauf, der nichts geprüft hat — die
Familie), §5.53 (eine Wahrheit; zwei `_zu_int` waren zwei), §5.77 (der
Docstring, der die zentrale Lösung ausredete und nach der Umstellung
als Befund gelesen worden wäre), §5.76 (Wirkung statt Mechanik — warum
es zwölf Tage dauerte), §5.80 (der redis-py-Stub, der die Täuschung
überhaupt nötig erscheinen ließ), §5.75 (ein Doppelgaenger, der das
Produktionsverhalten abbilden muss — dort ChirpStack), §0 S6
(Beweislast: sechs Normalisierer sind die komplexere Variante),
`docs/status/2026-12-10-s1-entprellen-sperre.md` (Befund, Lesestellen
und Mutationsproben).

---

## 7. Aktuelle Backlog-Punkte

- Caddy `fmt --overwrite` (kosmetisch, mit Sprint 6 wenn Caddy-Touch fuer ChirpStack-UI ohnehin)
- `~/.ssh/config`-Eintraege auf work02
- Caddy: `/_health` als oeffentlicher Health-Endpoint trennen vom internen `/api/*`-Routing
- ChirpStack-Bootstrap-Skript (Tenant + App + DeviceProfile + Codec) fuer reproduzierbares Setup nach `docker compose down -v` (Sprint 6 oder spaeter)
- `.github/CODEOWNERS` einrichten, wenn weitere Mitwirkende dazukommen
- `services/_common.py` (Sprint 9.9-Backlog): konsolidiert duplicates `_task_session` aus `engine_tasks.py`/`override_cleanup_tasks.py`
- `services/event_log`-Wrapper (Sprint 9.9-Backlog): strukturierte Cap-/Revoke-Events ausserhalb der Engine-Pipeline

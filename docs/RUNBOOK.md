# RUNBOOK — Heizungssteuerung Hotel Sonnblick

> ### Zugang zum Server — **die öffentliche IP**, seit 07.11.2026
>
> ```
> ssh -i $HOME\.ssh\id_ed25519_heizung root@157.90.17.150
> ```
>
> **Nicht** `root@heizung-test`. Tailscale ist auf dem Server seit dem
> 17.10.2026 `inactive` (Node-Key abgelaufen) und wird nach Entscheidung des
> Betreibers **nicht wiederbelebt**. Der MagicDNS-Name läuft deshalb in einen
> Zeitüberlauf, und ein Zeitüberlauf sagt nicht, warum — man sucht dann den
> Fehler am Server, obwohl er im Namen steckt.
>
> Die Maschine heißt weiter `heizung-test`; der Text unten nennt sie so, und
> das bleibt richtig. Was sich geändert hat, ist allein der Weg dorthin.
>
> **Eine URL:** `https://heizung.hoteltec.at`. Der Zweitname
> `heizung-test.hoteltec.at` wird seit dem Promote am 09.06.2026 nicht
> bedient — Caddy hält dafür kein Zertifikat, der TLS-Aufbau bricht ohne
> Zertifikat ab. Bis zum 07.11.2026 standen in diesem Dokument rund zwanzig
> `curl`-Zeilen auf diesen Namen; sie wären alle ins Leere gelaufen. Zwei
> Stellen hatten den Befund notiert (§10g-Hinweis, §4.4-Tabelle) — **notiert,
> nicht nachgezogen**, und damit war er wertlos (§5.77).
>
> ### Notzugang: die Hetzner-Konsole
>
> **Wenn SSH nicht mehr geht** — Firewall zugedreht, `sshd` kaputt,
> Netzwerk weg, Schlüssel verloren —, bleibt die **Web-Konsole bei
> Hetzner**. Sie hängt am Hypervisor und nicht am Netzwerk-Stack des
> Servers: UFW, `sshd_config` und `fail2ban` sind dort **ohne Wirkung**.
> Genau deshalb ist sie der Notweg und nicht ein zweiter Komfortweg.
>
> **Wo.** `https://console.hetzner.cloud` → Projekt → Server
> `heizung-test` (`157.90.17.150`) → **Console** (Symbol `>_` oben
> rechts). Es öffnet sich ein Terminal im Browser.
>
> **Wie anmelden.** Am Anmeldefeld `root` und das **Root-Passwort** —
> **nicht** der SSH-Schlüssel. Das ist der Grund, warum dieser Weg
> überhaupt trägt: `PasswordAuthentication no` gilt nur für **SSH**, die
> lokale Konsole nimmt das Passwort.
>
> | Geprüft am 10.11.2026 | Befund |
> |---|---|
> | Root-Passwort gesetzt? | **ja** — `passwd -S root` → `P`, zuletzt geändert **20.04.2026** |
> | Anmeldefeld vorhanden? | **ja** — `getty@tty1.service` ist `enabled` |
> | Plattform | Hetzner **Cloud** (`sys_vendor` = Hetzner, `product_name` = vServer) |
>
> **Die eine Voraussetzung, die nicht technisch ist:** das Passwort muss
> **auffindbar** sein. Ein gesetztes Passwort, das niemand kennt, macht
> die Konsole im Notfall wertlos. Wenn es nicht im Passwortspeicher
> liegt, gehört es dort hinein — **jetzt**, nicht im Notfall.
>
> **Wenn das Passwort fehlt:** Hetzner-Konsole → Server → **Rescue** →
> *Reset root password*. Hetzner zeigt ein neues Passwort an und **startet
> die Maschine dafür neu** — im Notfall vertretbar, im Betrieb nicht. Die
> Alternative ist dasselbe Menü → *Enable rescue & power cycle*, also ein
> Rettungssystem per Netzboot; damit kommt man an die Platte, aber die
> Dienste laufen nicht.
>
> **Was die Konsole nicht kann:** Kopieren und Einfügen ist je nach
> Browser eingeschränkt, und lange Befehle tippt man dort von Hand. Sie
> ist zum **Aufschließen** gedacht — Firewall öffnen, `sshd` starten —,
> nicht zum Arbeiten.
>
> **SSH-Härtung, gemessen am 07.11.2026** mit `sshd -T`:
>
> | Einstellung | Wert |
> |---|---|
> | `PasswordAuthentication` | **no** |
> | `KbdInteractiveAuthentication` | **no** — damit gibt es keinen Passwort-Pfad |
> | `PermitRootLogin` | **without-password** (= nur Schlüssel) |
> | `PermitEmptyPasswords` | no |
> | `MaxAuthTries` | 6 |
> | `fail2ban` | **active**, ein Jail `sshd`, 6432 Fehlversuche, 466 Sperren |
>
> Eine Feinheit, falls jemand die Datei liest: `/etc/ssh/sshd_config` sagt in
> Zeile 42 `PermitRootLogin no`, und das gilt **nicht**. Das `Include
> /etc/ssh/sshd_config.d/*.conf` steht in Zeile 12, und in sshd gewinnt der
> **erste** gefundene Wert — also `prohibit-password` aus
> `00-root-login.conf`. Wer die Hauptdatei allein liest, bekommt die falsche
> Antwort; `sshd -T` gibt die richtige.

Operations-Handbuch für Test- und Main-Server. Stand: 2026-04-28.

**Regel Nr. 1:** Bei Rescue-Einsatz IMMER den kompletten Fix-Block aus §3 in einem Shot ausführen. Niemals inkrementell fixen.

---

## 1. Server-Übersicht

**Die Tailscale-Spalte ist Geschichte, kein Zugangsweg** (07.11.2026):
`tailscaled` ist auf dem Prod-Server `inactive`, der Node-Key ist am
17.10.2026 abgelaufen, und er wird nicht wiederbelebt. Zugang ist die
Public-IP. Die Spalte bleibt stehen, weil die Adressen in älteren
Einträgen dieses Dokuments vorkommen.

| Rolle | Hetzner | Public-IP / Hostname | Tailscale (**außer Betrieb**) | GHCR-Tag | Branch |
|---|---|---|---|---|---|
| Test (= **Prod** seit 2026-06-09) | CPX22 | `157.90.17.150` / **`heizung.hoteltec.at`** (Prod, develop-Stand; `heizung-test.hoteltec.at` nicht mehr bedient) | `heizung-test` = `100.82.226.57` | `develop` | `develop` |
| Main (**alter Live-Prod-Server**) | CPX32 | `157.90.30.116` / — (bediente `heizung.hoteltec.at` bis zum Promote; jetzt Rollback-Reserve, Stilllegung C1 offen) | `heizung-main` = `100.82.254.20` | `main` | `main` |
| Entwickler-Client | — | — | `work02` = `100.78.38.29` | — | — |

**Stand 2026-06-09 (Sprint 15g / AE-67):** Single-Server-Prod — heizung-test
ist die Produktion unter `heizung.hoteltec.at`, `STAGE` bleibt bewusst `test`
(kein main-Strang, develop=Prod). heizung-main ist der alte Live-Prod-Server
(Rollback-Reserve, DNS-Schwenk zurück → `157.90.30.116`); Stilllegung (nur
Stop) ist C1 und noch offen.

**SSH-Key lokal:** `$HOME\.ssh\id_ed25519_heizung` (Pubkey in Hetzner als `ssh-heizung` registriert, gilt auch im Rescue-Modus).

**Deploy-Zyklus:** Merge auf `develop`/`main` → GitHub Actions baut Image → systemd-Timer auf Server zieht innerhalb 5 Min.

---

## 2. SSH-Zugang

**Standard (via Tailscale MagicDNS):**

```powershell
ssh -i $HOME\.ssh\id_ed25519_heizung root@157.90.17.150
ssh -i $HOME\.ssh\id_ed25519_heizung root@heizung-main
```

**Notfall (via Public-IP, falls Tailscale down):**

```powershell
ssh -i $HOME\.ssh\id_ed25519_heizung root@157.90.17.150
ssh -i $HOME\.ssh\id_ed25519_heizung root@157.90.30.116
```

---

## 3. Rescue-Mode (Hetzner Cloud) — Pflicht-Ablauf

**NUR betreten mit vollständigem Fix-Block ready im Clipboard. Jeder Extra-Reboot kostet 90 Sek.**

### 3.1 Rescue aktivieren

1. Hetzner Dashboard → Server öffnen → **Rescue** Tab
2. OS: `linux64`, SSH-Key: `ssh-heizung` auswählen
3. **Rescue aktivieren** klicken → Passwort notieren
4. **Power** Tab → **Neu starten** (Reset, NICHT Graceful Shutdown)
5. 60–90 Sek warten

### 3.2 SSH in den Rescue

```powershell
ssh -i $HOME\.ssh\id_ed25519_heizung root@157.90.17.150   # oder heizung-main
# Fingerprint akzeptieren falls anders (Rescue hat eigenen Host-Key)
```

### 3.3 Universal-Fix-Block (copy-paste in einem Rutsch)

Löst: UFW-Lockout + PermitRootLogin=no + fehlender Key + fail2ban-Ban.

```bash
set -e
mount /dev/sda1 /mnt
# UFW abschalten (falls es aussperrt)
sed -i 's/^ENABLED=yes/ENABLED=no/' /mnt/etc/ufw/ufw.conf 2>/dev/null || true
rm -f /mnt/etc/systemd/system/multi-user.target.wants/ufw.service
# root-Login mit Key erlauben, Passwort-Auth bleibt aus
mkdir -p /mnt/etc/ssh/sshd_config.d
echo 'PermitRootLogin prohibit-password' > /mnt/etc/ssh/sshd_config.d/00-root-login.conf
# Eigenen Pubkey dazu-mergen + dedupen
mkdir -p /mnt/root/.ssh && chmod 700 /mnt/root/.ssh
cat /root/.ssh/authorized_keys >> /mnt/root/.ssh/authorized_keys
sort -u /mnt/root/.ssh/authorized_keys -o /mnt/root/.ssh/authorized_keys
chmod 600 /mnt/root/.ssh/authorized_keys
# fail2ban-Bans zurücksetzen
rm -f /mnt/var/lib/fail2ban/fail2ban.sqlite3 2>/dev/null || true
umount /mnt
reboot
```

Nach dem Reboot (90 Sek warten) ist der Rescue-Modus verbraucht. Server bootet normal, SSH funktioniert wieder.

---

## 4. SSH-Fehlerbilder — Diagnose-Baum

| Fehlermeldung | Ursache | Soforthilfe |
|---|---|---|
| `Connection timed out` (Port 22) | UFW DROP oder Cloud Firewall blockt | Rescue-Mode → §3.3 |
| `Connection refused` | sshd läuft nicht | Rescue-Mode → `chroot /mnt systemctl enable ssh` |
| `Permission denied (publickey)` + Verbose zeigt `Server accepts key` | `PermitRootLogin=no` | Rescue-Mode → §3.3 (sshd_config.d-Teil) |
| `Permission denied (publickey)` direkt | Key nicht in authorized_keys | Rescue-Mode → §3.3 (authorized_keys-Teil) |
| Abwechselnd Permission denied + Timeout | fail2ban-Ban (10 Min) | warten ODER §3.3 (fail2ban-DB löschen) |

**Port-Check vor Rescue:**

```powershell
Test-NetConnection 157.90.30.116 -Port 22   # SSH
Test-NetConnection 157.90.30.116 -Port 443  # Caddy (HTTPS)
```

Beide offen, aber SSH antwortet nicht → sshd-Problem. Nur 443 offen → UFW. Beide zu → Hetzner Cloud Firewall prüfen (aktuell NICHT konfiguriert für diesen Account).

---

## 5. Deploy-Fehler

### 5.0 Jeder `docker compose`-Aufruf auf dem Server braucht `-f docker-compose.prod.yml`

Es gibt **zwei** Compose-Dateien im Repo:

| Datei | Beschreibt | Gilt für |
|---|---|---|
| `docker-compose.yml` (Wurzelverzeichnis) | Entwicklungs-Stack | die lokale Maschine, §10 |
| `infra/deploy/docker-compose.prod.yml` | produktiver Stack | heizung-test, heizung-main |

`docker compose` ohne `-f` sucht die **Standarddatei** — also die
Entwicklungs-Datei. Auf dem Server, wo beide im Arbeitsverzeichnis liegen,
heißt das:

- `docker compose ps` im Repo-Wurzelverzeichnis lädt den Entwicklungs-Stack.
  Der läuft dort nicht, also kommt eine **leere Liste** zurück. Sie sieht aus
  wie „alles aus" und ist in Wahrheit „falsches Projekt gefragt".
- `docker compose up -d` wäre der teure Fall: Compose startet daneben einen
  **zweiten, unvollständigen Stack**. Der Entwicklungs-Datei fehlen genau die
  drei Dienste, die im Betrieb tragen — `celery_worker`, `celery_beat` und
  `caddy`. Kein Worker heißt: keine Engine-Auswertung, keine Downlinks. Kein
  Beat heißt: kein Takt. Kein Caddy heißt: kein HTTPS.
- Die beiden Stacks bekommen aus dem Verzeichnisnamen verschiedene
  Projektnamen (`heizung-sonnblick` gegenüber `deploy`) und damit **eigene
  Volumes**. Der zweite Stack startet also mit einer **leeren Datenbank** und
  streitet sich zugleich mit dem laufenden um die Ports.

Die verlässliche Form, die aus jedem Verzeichnis funktioniert:

```bash
docker compose -f /opt/heizung-sonnblick/infra/deploy/docker-compose.prod.yml ps
```

Wer vorher nach `infra/deploy` wechselt, darf `-f docker-compose.prod.yml`
relativ schreiben. Ganz weglassen darf man es nie.

> **Warum das hier so ausführlich steht:** am 20.09.2026 wurde genau dieser
> Fehler gemacht — ein `docker compose` ohne `-f` auf heizung-test. Er blieb
> folgenlos, weil im selben Aufruf ein Dienstname falsch geschrieben war
> (`worker` statt `celery_worker`) und Compose deshalb vorher abbrach. Der
> Tippfehler hat den zweiten Stack verhindert, nicht die Vorsicht. Siehe
> CLAUDE.md §5.78.

### 5.0a Firewall, Port oder Bindung ändern: vorher belegen, nachher messen

**Gilt für jede Änderung an einer Firewall-Regel, einem veröffentlichten
Port oder einer Dienst-Bindung** — `iptables`, `ufw`, Hetzner Cloud
Firewall, `ports:` in der Compose-Datei.

> **Anlass, 07.11.2026.** Eine Regel
> `-i eth0 -p tcp --dport 1883 -j DROP` in `DOCKER-USER` hat die Anlage
> **31 Minuten** ohne Messwerte stehen lassen. Die Begründung dafür stand
> auf der Annahme, auf Port 1883 käme von außen nichts Legitimes — und
> das Gateway publiziert seine Uplinks genau dort, angemeldet als
> `gateway-ug65`. Einzelheiten:
> `docs/status/2026-11-07-vorfall-1883-sperre.md`.

#### Schritt 1 — vorher belegen, wer den Port benutzt

**Nicht ableiten. Nicht aus der `.env` schließen. Lesen.** Eine fehlende
Umgebungsvariable sagt **nichts** darüber, wer sich anmelden kann: die
Benutzerdatenbank des Brokers ist eine gemountete Datei und überlebt das
Entfernen der Variablen.

**SSH (heizung-test, root)** — welche Benutzer der Broker kennt:

```bash
docker exec deploy-mosquitto-1 sh -c 'cut -d: -f1 /mosquitto/config/passwd'
```

Welche **externen** Clients tatsächlich verbunden sind oder waren:

```bash
docker compose -f /opt/heizung-sonnblick/infra/deploy/docker-compose.prod.yml logs mosquitto | grep -E 'New client connected' | grep -vE '127\.0\.0\.1|172\.1[0-9]\.' | tail -20
```

Und was gerade offen ist:

```bash
ss -tn state established '( sport = :1883 )' | grep -v 127.0.0.1
```

> **Die Falle, in die ich gelaufen bin:** eine **stehende** Sitzung
> erzeugt **keine** Logzeilen. Wer Verbindungs*versuche* zählt, zählt
> Störungen — nicht Benutzer. Ein Client, der seit Tagen verbunden ist,
> ist im Protokoll **unsichtbar** und in `ss` sichtbar. Beides lesen.

Für HTTP-Ports dasselbe im Caddy-Zugriffsprotokoll:

```bash
docker compose -f /opt/heizung-sonnblick/infra/deploy/docker-compose.prod.yml exec -T caddy sh -c 'tail -200 /var/log/caddy/cs-test.access.log'
```

#### Schritt 2 — nachher innerhalb von zwei Minuten messen

**SSH (heizung-test, root)**, direkt nach der Änderung:

```bash
cd /opt/heizung-sonnblick/infra/deploy && docker exec -i deploy-db-1 psql -U "$(grep '^POSTGRES_USER=' .env | cut -d= -f2-)" -d "$(grep '^POSTGRES_DB=' .env | cut -d= -f2-)" -P pager=off -tAc "SELECT count(*) AS meldungen_2min, count(DISTINCT device_id) AS geraete, max(time) AS letzte FROM sensor_reading WHERE time > now() - interval '2 minutes';"
```

**Erwartung: rund 20 Meldungen von 20 Geräten.** Bleiben sie aus:
**sofort zurück**, ohne weitere Diagnose. Die Ursache sucht man mit
laufender Anlage, nicht mit stehender.

**Warum zwei Minuten und nicht fünf.** Die Geräte senden im
10-Minuten-Takt, aber über hundert Geräte verteilt — in zwei Minuten
kommen normal rund zwanzig Meldungen, das ist eindeutig genug. Und zwei
Minuten sind kurz genug, dass der **Gerätepuffer** die Lücke noch deckt:
das UG65 hat am 07.11. rund zwölf Minuten gepuffert und nachgeliefert.
Diese Reserve ist aus **einem** Fall geschätzt und kein Versprechen —
aber zwei Minuten liegen sicher darin.

> **Der Rückweg gehört vor die Änderung, nicht danach.** Wer eine Regel
> einfügt, hat den `-D`-Befehl mit identischer Regelangabe **vorher**
> bereitliegen. Nach dem Einfügen ist keine Zeit, ihn zu formulieren.


### 5.1 Deploy-Timer-Status

```bash
systemctl status heizung-deploy-pull.timer
systemctl list-timers heizung-deploy-pull.timer
journalctl -u heizung-deploy-pull.service --since '1 hour ago'
```

### 5.2 Manueller Deploy

```bash
cd /opt/heizung-sonnblick
./infra/deploy/deploy-pull.sh
```

### 5.3 Container-Status

**Das `-f` ist nicht optional.** Ohne die explizite Datei sucht Compose die
Standarddatei `docker-compose.yml` — die gibt es im Repo-Wurzelverzeichnis,
und sie beschreibt den **Entwicklungs-Stack**. Siehe §5.0.

```bash
cd /opt/heizung-sonnblick/infra/deploy
docker compose -f docker-compose.prod.yml ps
docker compose -f docker-compose.prod.yml logs -f api --tail 100
```

### 5.4 Image-Pull schlägt fehl

```bash
docker login ghcr.io -u rexei123 --password-stdin   # PAT aus .env
docker pull ghcr.io/rexei123/heizung-api:main       # bzw. :develop
```

Danach den Pull über Compose wiederholen — auch hier mit expliziter Datei:

```bash
docker compose -f /opt/heizung-sonnblick/infra/deploy/docker-compose.prod.yml pull api web
```

### 5.5 Auto-Migration-Logs

```bash
docker compose -f /opt/heizung-sonnblick/infra/deploy/docker-compose.prod.yml logs api 2>&1 | grep -E 'alembic|upgrade'
```

### 5.6 Deploy-Pull-Skript: Phasen + Sync-Branch

Seit Sprint 6.6.2 macht `infra/deploy/deploy-pull.sh` drei Phasen:

1. **Working-Tree-Sync** — `git fetch + checkout + reset --hard` auf den passenden Branch (Mapping: `STAGE=test → develop`, `STAGE=main → main`, override via `DEPLOY_BRANCH` in `.env`). Holt damit Compose-, Caddy-, Mosquitto- und ChirpStack-Konfig vom Repo.
2. **Image-Pull** — `docker compose -f docker-compose.prod.yml pull api web` aus GHCR.
3. **Container-Up** — `docker compose -f docker-compose.prod.yml up -d --remove-orphans` ohne `--no-deps`. Recreate erfolgt nur bei Config- oder Image-Drift, sonst keine Down-Time.

**Sicherheitsnetz:** Lokale Aenderungen am tracked Content (z.B. Hand-Hotfix per `vim` auf Server) brechen das Skript ab — kein silentes `reset --hard`. Untracked Files (`.env`) sind ok.

**Wichtig fuer Hand-Hotfixes:** Wenn Sie auf einem Server temporaer am Working-Tree etwas anpassen muessen, danach `git stash` ODER systemd-Timer disablen, sonst macht der naechste Pull-Run einen Deploy-Abbruch und schickt die fehlende Aenderung nie aus.

```bash
# Hotfix-Workflow (Notfall)
sudo systemctl stop heizung-deploy-pull.timer
# ... Aenderung am Working-Tree ...
# Spaeter: Aenderung in Repo bringen, dann
sudo systemctl start heizung-deploy-pull.timer
```

---

## 6. Git auf Server (read-only, ohne PAT)

Das Repo ist **public**. Serverseitiger `git fetch` braucht **keinen** Token:

```bash
cd /opt/heizung-sonnblick
git config --global --add safe.directory /opt/heizung-sonnblick
git remote set-url origin https://github.com/rexei123/heizung-sonnblick.git
git fetch origin
git reset --hard origin/main   # bzw. origin/develop auf Test
```

Schreibzugriffe (Push/Merge) passieren **nicht** auf dem Server. Produktiv-Deploy läuft ausschließlich über GHCR-Pull — siehe §5 und §6.1.

### 6.1 GHCR-PAT rotieren (getestetes Verfahren, Sprint 1)

**Zweck:** Der Pull-Deploy-Service `heizung-deploy-pull.service` macht `docker compose -f docker-compose.prod.yml pull` und liest Credentials aus `/root/.docker/config.json`. Dieser Eintrag muss einen gültigen GHCR-Token enthalten.

**Wichtig:**
- **Classic PAT** zwingend (Fine-grained PATs unterstützen GHCR nicht).
- **Scope:** ausschließlich `read:packages`.
- **Ablauf:** Name-Konvention `heizung-ghcr-pull-YYYY-MM`, Expiration 90 Tage, ins Kalender-Reminder setzen.

**Rotations-Skripte im Repo-Root (`sprint1.3.ps1`, `sprint1.4.ps1`, `sprint1.5.ps1`) bleiben als Vorlage für zukünftige Rotationen erhalten.**

#### Ablauf

1. **Neuen Token erstellen:** https://github.com/settings/tokens → Generate new token (classic) → Scope **nur** `read:packages` → Name `heizung-ghcr-pull-YYYY-MM` → Token kopieren.

2. **Token in PowerShell-Session laden (nie auf Disk, nie in Argv):**

   ```powershell
   $secure = Read-Host -AsSecureString "Neuen PAT einfuegen"
   $bstr = [System.Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
   $env:NEW_PAT = [System.Runtime.InteropServices.Marshal]::PtrToStringAuto($bstr)
   [System.Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr)
   ```

3. **Rotation auf Test-Server (heizung-test):**

   ```powershell
   .\sprint1.3.ps1
   ```

   Tut intern: `docker login ghcr.io -u rexei123 --password-stdin` via SSH+stdin-Pipe, Test-Pull `heizung-api:develop` + `heizung-web:develop`, Verifikation `/root/.docker/config.json`.

4. **Rotation auf Main-Server (heizung-main):**

   ```powershell
   .\sprint1.4.ps1
   ```

   Identisch, nur Ziel `100.82.254.20` und Tag `:main`.

5. **Verifikation Deploy-Timer beider Server:**

   ```powershell
   .\sprint1.5.ps1
   ```

   Triggert `heizung-deploy-pull.service` manuell und prüft `Result=success`, `ExecMainStatus=0`, Log ohne `Pull fehlgeschlagen`.

6. **Alten Token widerrufen:** https://github.com/settings/tokens → alten Token (vorige Rotation) löschen. Ab jetzt ist die alte Credential überall tot.

7. **Session-Variable aufräumen:**

   ```powershell
   Remove-Item Env:NEW_PAT
   ```

#### Troubleshooting

- **`Host key verification failed`** beim ersten SSH auf einen Server nach Server-Neuaufbau → `ssh-keygen -R <IP>` und Skript nochmal starten. Die Skripte haben `StrictHostKeyChecking=accept-new`, akzeptieren also den neuen Key beim zweiten Versuch.
- **Skript hängt bei `docker login`** → Tailscale nicht verbunden. `tailscale status` in separater Konsole prüfen, ggf. `tailscale up`.
- **`systemctl is-active` liefert `inactive` / ExitCode 4** → Unit-Name falsch. Korrekter Name ist `heizung-deploy-pull.timer` / `heizung-deploy-pull.service` (nicht `heizung-deploy`).
- **PAT in `.env` eintragen?** Nein. Der PAT liegt ausschließlich in `/root/.docker/config.json` nach Login. Die `.env` kennt keinen GHCR-Token.

---

## 7. Tailscale-Reconnect

```bash
tailscale status
tailscale up --ssh --accept-routes   # falls down
tailscale ip -4                      # zeigt eigene IP
```

MagicDNS ist aktiv — Hostnames `heizung-test`, `heizung-main`, `work02` sind direkt auflösbar.

---

## 8. UFW-Hardening

**Stand 2026-04-22:** UFW aktiv auf `heizung-main` und `heizung-test` mit identischem Regelwerk:

```
22/tcp (OpenSSH)      ALLOW IN   Anywhere       # Fallback für Tailscale-Ausfall (Entscheidung B)
80/tcp                ALLOW IN   Anywhere       # Caddy HTTP (ACME)
443/tcp               ALLOW IN   Anywhere       # Caddy HTTPS
Anywhere on tailscale0 ALLOW IN  Anywhere       # Tailscale-Interface
# + v6-Pendants
```

**Entscheidung B (2026-04-22, Sprint 3):** Port 22 bleibt public offen als Fallback. Absicherung: `PermitRootLogin prohibit-password` + Schlüssel `id_ed25519_heizung`. Kein Passwort-Login möglich.

### 8.1 Re-Aktivierungs-Reihenfolge (Pflicht)

**WICHTIG:** Reihenfolge zwingend. Falsche Reihenfolge → Lockout → Rescue-Mode (§3). **Immer mit `at`-Watchdog** aus 8.2 arbeiten, sobald der `ufw --force enable`-Schritt beteiligt ist.

```bash
ufw default deny incoming
ufw default allow outgoing
ufw allow in on tailscale0           # 1. Tailscale zuerst
ufw allow 22/tcp                     # 2. SSH-Fallback (Entscheidung B)
ufw allow 80/tcp                     # 3. Caddy HTTP
ufw allow 443/tcp                    # 4. Caddy HTTPS
ufw --force enable                   # 5. Aktivieren
ufw status verbose                   # Kontrolle
```

### 8.2 `at`-Watchdog bei UFW-Enable über Remote-SSH

Vor jedem `ufw --force enable` setzen. Bei Fehlkonfiguration wird UFW nach 5 Min automatisch deaktiviert, bevor die Session hängen bleibt.

```bash
# Watchdog setzen
echo 'ufw --force disable' | at now + 5 minutes
atq                                  # Kontrolle: Job-ID registriert

# … UFW-Regeln setzen + enable …

# Watchdog wieder entfernen nach erfolgreicher Verifikation
for j in $(atq | awk '{print $1}'); do atrm $j; done
atq                                  # sollte leer sein
```

Falls UFW zwischendurch hängt und der Watchdog zuschlägt: Verbindung bleibt, UFW ist dann `inactive`. Regeln prüfen, korrigieren, neuen Watchdog setzen, erneut aktivieren.

### 8.3 Verifikation nach Enable

```powershell
# 1. SSH via Tailscale (Primär-Pfad)
ssh -i $HOME\.ssh\id_ed25519_heizung root@heizung-main "uptime"

# 2. Caddy HTTPS öffentlich erreichbar
(Invoke-WebRequest https://heizung.<domain>/ -Method Head -UseBasicParsing).StatusCode   # erwartet 200

# 3. Port 22 public (Fallback-Zugang)
Test-NetConnection <public-ip> -Port 22   # erwartet TcpTestSucceeded = True
```

### 8.4 Rein additive Änderungen (ohne Watchdog)

Für `ufw allow …`-Ergänzungen oder `ufw delete …` an **bereits aktiven** Regelwerken ohne `enable`-Toggle ist **kein** Watchdog nötig — kein Cutoff-Risiko:

```bash
ufw allow in on tailscale0           # Beispiel: fehlende Regel nachziehen
ufw status verbose
```

### 8.5 SSH-Key-Pfad-Hinweis

Der Default-Key `~/.ssh/id_ed25519` funktioniert **nicht** mit den Heizungs-Servern. Immer explizit `-i $HOME\.ssh\id_ed25519_heizung` angeben (oder `~/.ssh/config`-Eintrag setzen).

---

## 9. Domain & DNS (hoteltec.at)

**Stand 2026-04-22 (Sprint 4):** Produktiv unter `hoteltec.at`, LE-Zertifikate laufen.
**Update 2026-06-09 (Sprint 15g / AE-67):** `heizung.hoteltec.at` zeigt seit dem
Prod-Domain-Promote auf **`157.90.17.150`** (heizung-test). Der alte Server
`157.90.30.116` bedient die Prod-Domain nicht mehr (Rollback-Reserve, C1 offen).

| Rolle | Hostname | IP |
|---|---|---|
| **Prod** (heizung-test) | `heizung.hoteltec.at` | `157.90.17.150` |
| Zweitname (nicht mehr bedient) | `heizung-test.hoteltec.at` | `157.90.17.150` |
| alter Live-Prod (heizung-main) | — (kein aktiver Prod-Hostname; Rollback-Reserve) | `157.90.30.116` |

**DNS-Hosting:** Hetzner Online / konsoleH (NICHT Hetzner Cloud DNS).
Admin-Konsole: https://console.hetzner.com/ → Domain `hoteltec.at` → DNS-Records.
Nameserver: `ns1.your-server.de`, `ns.second-ns.com`, `ns3.second-ns.de`.

A-Records (TTL 300):

| Name | Wert |
|---|---|
| `heizung` | `157.90.17.150` (seit 2026-06-09, Sprint 15g; vorher `157.90.30.116`) |
| `heizung-test` | `157.90.17.150` |

### 9.1 Neue Subdomain hinzufügen / Server umschalten

1. **DNS setzen** in konsoleH (Link oben), A-Record anlegen, TTL 300.
2. **Propagation verifizieren** (lokal):
   ```powershell
   nslookup neue-subdomain.hoteltec.at
   ```
   Erst wenn die richtige IP kommt, weiter — sonst Let's-Encrypt-Rate-Limit-Risiko.
3. **Port 80 offen?** (für ACME HTTP-01):
   ```bash
   ufw status | grep 80
   ```
4. **`.env` auf dem Server anpassen:**
   ```bash
   cd /opt/heizung-sonnblick/infra/deploy
   nano .env                          # PUBLIC_HOSTNAME=...
   docker compose -f docker-compose.prod.yml up -d caddy
   docker compose -f docker-compose.prod.yml logs -f caddy
   ```
   Warten auf `certificate obtained successfully` (typisch 10–30 Sek).
5. **Verifikation (lokal):**
   ```powershell
   (Invoke-WebRequest https://neue-subdomain.hoteltec.at/ -Method Head -UseBasicParsing).StatusCode
   # erwartet 200
   ```

### 9.2 Rollback bei Cert-Fehler

```bash
cd /opt/heizung-sonnblick/infra/deploy
# .env: alten PUBLIC_HOSTNAME wiederherstellen
nano .env
docker compose -f docker-compose.prod.yml up -d caddy
```

Das `caddy_data`-Volume ist persistent — das alte Zertifikat wird reused, kein erneuter ACME-Call nötig.

### 9.3 Frontend-API-Aufrufe

Frontend ruft **immer relativ** (`/api/...`), nie absolut. Grund: `NEXT_PUBLIC_*`-Env-Vars werden zur Build-Zeit in den Client-Bundle gebacken — ein Hostname-Wechsel würde sonst einen Rebuild erfordern. Caddy routet `/api/*` intern an den FastAPI-Container.

### 9.4 Let's-Encrypt-Rate-Limits (Merkposten)

- 5 fehlgeschlagene Validierungen/h pro Account
- 50 Certs/Woche pro eTLD+1 (hier `hoteltec.at`)

Bei wiederholten Versuchen ohne propagiertes DNS → rate-limited. Deshalb: **immer erst `nslookup`, dann Caddy starten.**

---

## 10. LoRaWAN-Pipeline (lokale Entwicklung)

**Stand 2026-04-28 (Sprint 5):** ChirpStack v4 + Mosquitto + FastAPI-MQTT-Subscriber lauffaehig auf `work02`. Test-/Main-Server haben den Stack noch NICHT - das ist Sprint 6 zusammen mit Hotel-LAN + echter Hardware.

> **Zum `docker compose` ohne `-f` in diesem Abschnitt:** hier ist es
> richtig. Dieser Abschnitt beschreibt die **lokale** Maschine, und dort ist
> `docker-compose.yml` im Wurzelverzeichnis die gemeinte Datei. Auf
> heizung-test und heizung-main gilt das Gegenteil — siehe §5.0.

### 10.1 Stack-Topologie lokal

```
[mosquitto_pub / Mock-Uplink]
          |
          v MQTT (127.0.0.1:1883, anonymous)
[mosquitto] ---- [chirpstack v4] -- [chirpstack-postgres]
          |            |
          |            +-- Web-UI: http://localhost:8080  (admin/admin)
          |
          v Subscribe application/+/device/+/event/up
[FastAPI api] -- aiomqtt -- _persist_uplink() -- INSERT sensor_reading
          |
          v REST: GET /api/v1/devices/{id}/sensor-readings
```

### 10.2 Stack hochfahren (Erstinstallation)

```powershell
cd C:\Users\User\dev\heizung-sonnblick
cp .env.example .env   # Falls noch nicht vorhanden
# Mosquitto-Auth ist lokal anonymous; .env-Variablen MQTT_*_PASSWORD koennen leer bleiben.
docker compose up -d
# Nach ~30 Sek alle Services ready
docker compose ps
```

ChirpStack-Initialisierung (einmalig, in der Web-UI):
- Tenant „Hotel Sonnblick" (Default umbenennen oder neu)
- Application „heizung"
- DeviceProfile „MClimate Vicki" mit Codec aus `infra/chirpstack/codecs/mclimate-vicki.js`
- Gateway + Device anlegen, Application Key vergeben

(Wiederholbar: Bootstrap-Skript noch nicht implementiert - Sprint 6 oder spaeter.)

### 10.3 Mock-Uplink senden (Pipeline testen)

```powershell
docker run --rm --network heizung-sonnblick_default -v "${PWD}/infra/chirpstack/test-uplinks:/data:ro" eclipse-mosquitto:2 mosquitto_pub -h mosquitto -p 1883 -t "application/<app-id>/device/<dev-eui>/event/up" -f /data/vicki-status-001.json
```

Verifikation:
```powershell
docker compose exec -T db psql -U heizung -d heizung -c "SELECT time, device_id, fcnt, temperature, setpoint FROM sensor_reading ORDER BY time DESC LIMIT 5;"
(Invoke-WebRequest -UseBasicParsing http://localhost:8000/api/v1/devices/1/sensor-readings).Content
```

### 10.4 MQTT live mitlauschen

```powershell
docker compose exec -T mosquitto mosquitto_sub -h localhost -p 1883 -t 'application/#' -v
```

### 10.5 Subscriber-Logs

```powershell
docker compose logs -f api | Select-String -Pattern "uplink|MQTT"
```

### 10.6 Troubleshooting

- **„relation 'user' does not exist" beim ChirpStack-Login:** `pg_trgm`-Extension fehlt. Fix:
  ```powershell
  docker compose exec -T chirpstack-postgres psql -U chirpstack -d chirpstack -c "CREATE EXTENSION IF NOT EXISTS pg_trgm;"
  docker compose exec -T chirpstack-postgres psql -U chirpstack -d chirpstack -c "DROP TABLE IF EXISTS __diesel_schema_migrations;"
  docker compose restart chirpstack
  ```
  Bei frischer Installation greift jetzt `infra/chirpstack/postgres-init/01-extensions.sql` automatisch.
- **Mosquitto „Unable to open pwfile":** auf Windows-Bind-Mount sind die Permissions fuer Container-User `mosquitto` unzugaenglich. Dev-Loesung: `allow_anonymous true` in `infra/mosquitto/config/mosquitto.conf` (bereits aktiv).
- **„exec docker-entrypoint.sh: no such file":** Linenden im Backend-Entrypoint sind CRLF. Fix:
  ```powershell
  docker compose run --rm api sed -i 's/\r$//' /app/docker-entrypoint.sh
  ```
  Plus: nicht mit Editoren bearbeiten, die die `.gitattributes`-Regel ignorieren.
- **API-Routes erscheinen nach Code-Aenderung nicht:** Image wurde mit `pip install .` (non-editable) gebaut, Code-Mount greift nicht. Seit Sprint 5 ist Dockerfile auf `pip install -e ".[dev]"` umgestellt → `docker compose restart api` reicht.

### 10.7 Pipeline auf Test-/Main-Server (Sprint 6, geplant)

- `docker-compose.prod.yml` um `mosquitto`, `chirpstack-postgres`, `chirpstack` erweitern
- ACL + Passwd-File aktiv (Linux-Bind-Mount = keine Permission-Pannen)
- Mosquitto/ChirpStack NUR via Tailscale-Interface erreichbar (kein Public-Listener)
- Caddy-Routing fuer ChirpStack-UI nur intern oder als separate Subdomain mit Basic-Auth

---

## 10a. MQTT-Auth-Setup (Sprint 6.6.4, ab 2026-04-30)

Mosquitto laeuft seit Sprint 6.6.4 mit `allow_anonymous false`, `password_file` und `acl_file`. Drei User: `chirpstack`, `gateway-ug65`, `heizung-api`.

### 10a.1 Erst-Setup pro Server

```bash
# 1. .env aktualisieren (drei Passwoerter, jeweils mind. 32 Zeichen)
cd /opt/heizung-sonnblick
sudo openssl rand -hex 32     # Wert in MQTT_CHIRPSTACK_PASSWORD eintragen
sudo openssl rand -hex 32     # Wert in MQTT_GATEWAY_UG65_PASSWORD eintragen
sudo openssl rand -hex 32     # Wert in MQTT_HEIZUNG_PASSWORD eintragen
sudo nano infra/deploy/.env

# 2. passwd-Datei erzeugen (.env muss vorher gesetzt sein)
. infra/deploy/env-neu.sh; ENV_LESEN
ENV_BRAUCHE MQTT_CHIRPSTACK_PASSWORD MQTT_HEIZUNG_PASSWORD   # bei FEHLER hier anhalten
sudo touch infra/mosquitto/config/passwd
sudo docker run --rm -v "$PWD/infra/mosquitto/config:/conf" \
  eclipse-mosquitto:2 \
  mosquitto_passwd -b /conf/passwd chirpstack "$MQTT_CHIRPSTACK_PASSWORD"
sudo docker run --rm -v "$PWD/infra/mosquitto/config:/conf" \
  eclipse-mosquitto:2 \
  mosquitto_passwd -b /conf/passwd gateway-ug65 "$MQTT_GATEWAY_UG65_PASSWORD"
sudo docker run --rm -v "$PWD/infra/mosquitto/config:/conf" \
  eclipse-mosquitto:2 \
  mosquitto_passwd -b /conf/passwd heizung-api "$MQTT_HEIZUNG_PASSWORD"

# 3. Datei-Permissions: nur root + mosquitto-User darf lesen
sudo chmod 0640 infra/mosquitto/config/passwd

# 4. Mosquitto + abhaengige Container neu starten
sudo docker compose -f infra/deploy/docker-compose.prod.yml up -d --force-recreate --no-deps \
  mosquitto chirpstack chirpstack-gateway-bridge api

# 5. Verifikation: Auth aktiv?
sudo docker compose -f infra/deploy/docker-compose.prod.yml logs mosquitto --tail 20 | grep -i auth
# Erwartung: keine "anonymous client" Eintraege
sudo docker exec deploy-mosquitto-1 \
  mosquitto_sub -h 127.0.0.1 -p 1883 -t '$SYS/#' -C 1 -W 3
# Erwartung: Connection Refused (kein User+Pass) -> Auth funktioniert
sudo docker exec deploy-mosquitto-1 \
  mosquitto_sub -h 127.0.0.1 -p 1883 -u heizung-api -P "$MQTT_HEIZUNG_PASSWORD" -t '$SYS/#' -C 1 -W 3
# Erwartung: ein $SYS-Topic-Wert
```

### 10a.2 UG65-Reconfigure

UG65 Web-UI (LAN-IP) -> Application -> Packet Forwarder -> ID 1 -> Edit:

- User Credentials: **ON**
- Username: `gateway-ug65`
- Password: <Wert aus `MQTT_GATEWAY_UG65_PASSWORD`>
- Save -> System -> Reboot

Verifikation: nach UG65-Reboot in der Mosquitto-Console:
```bash
sudo docker exec deploy-mosquitto-1 \
  mosquitto_sub -h 127.0.0.1 -p 1883 -u heizung-api -P "$MQTT_HEIZUNG_PASSWORD" \
  -t 'eu868/gateway/+/event/stats' -C 1 -W 60
```

### 10a.3 ChirpStack-Pruefung

ChirpStack-UI -> Tenants -> Hotel Sonnblick -> Gateways: UG65 muss als "online" angezeigt werden, "Last seen" < 30 s.

### 10a.4 Rollback

Falls Auth-Setup einen Container blockiert: temporaer auf alte anonymous-Konfig zurueck:

```bash
sudo nano infra/deploy/docker-compose.prod.yml
# Zeile entfernen: command: mosquitto -c /mosquitto/config/mosquitto.prod.conf
sudo docker compose -f infra/deploy/docker-compose.prod.yml up -d --force-recreate --no-deps mosquitto
```

Zurueck-Schalten ohne Skript-Lauf: einmalig manuell. Nicht committen — der naechste deploy-pull bringt die Auth-Konfig zurueck.

---

## 10b. Basic-Auth fuer Heizung-API (Sprint 8a, K-1)

Seit Sprint 8a sind `/api/*`, `/openapi.json`, `/docs` und `/redoc` auf `heizung.hoteltec.at` und `heizung.hoteltec.at` per HTTP-Basic-Auth geschuetzt. **Ein** Hotel-User: `hotel`. `/health` (Backend-Liveness) und `/healthz` (Frontend) bleiben public fuer Uptime-Monitoring.

Browser cached Credentials nach erstem Login. TanStack-Query-Calls vom Frontend funktionieren ohne Code-Aenderung weil der Browser den `Authorization`-Header automatisch dranhaengt.

### 10b.1 Hash erzeugen + .env setzen

```bash
# bcrypt-Hash erzeugen
docker run --rm caddy:2 caddy hash-password --plaintext "<starkes-passwort>"
# Output sieht so aus: $2a$14$xxxxxxxxxxxxxxxxxxxxxx...

# In .env eintragen — JEDES $ verdoppeln (Compose-Interpolation):
# HOTEL_BASIC_AUTH_HASH=$$2a$$14$$xxxxxxxxxxxxxxxxxxxxxx...
sudo nano /opt/heizung-sonnblick/infra/deploy/.env
```

### 10b.2 Caddy neu starten

```bash
cd /opt/heizung-sonnblick
sudo docker compose -f infra/deploy/docker-compose.prod.yml up -d --force-recreate --no-deps caddy
sudo docker compose -f infra/deploy/docker-compose.prod.yml logs caddy --tail 10
```

### 10b.3 Verifikation

```bash
# Ohne Auth: 401
curl -I https://heizung.hoteltec.at/api/v1/devices
# HTTP/2 401

# Mit Auth: 200
curl -u hotel:<starkes-passwort> https://heizung.hoteltec.at/api/v1/devices

# /health bleibt public
curl https://heizung.hoteltec.at/health
# {"status":"ok",...}
```

### 10b.4 Limitierung (Sprint 9-Backlog)

Single-User, kein Logout, kein Audit-Trail. Browser-Native-Auth-Dialog ist UX-maessig nicht ideal. Sprint 9 oder spaeter: echte Session-Auth (NextAuth oder FastAPI-Users) mit User-Tabelle + Login-Form + Logout + Audit-Log.

### 10b.5 Passwort-Rotation

```bash
# 1. Neues Hash erzeugen + in .env eintragen (siehe 10b.1)
# 2. Caddy neu starten (siehe 10b.2)
# 3. Browser-Cache loeschen (sonst nimmt der das alte Passwort)
```

---

## 10c. Codec-Deploy auf ChirpStack (Sprint 9.10c)

**Hintergrund.** Repo-Codec (`infra/chirpstack/codecs/mclimate-vicki.js`) ist Source of Truth, ChirpStack zieht ihn aber nicht selbst. Jeder Repo-Codec-Touch erfordert anschliessend einen manuellen Re-Paste in der ChirpStack-UI je Server. Siehe CLAUDE.md §5.22.

**Zielserver:** `heizung-test` (= **Prod**, `heizung.hoteltec.at` seit AE-67). Der frühere Zusatz „`heizung-main` nachgezogen, sobald Production-Migration ansteht" **entfällt** — kein main-Strang, heizung-main wird stillgelegt (AE-67 / Sprint 15g).

### 10c.1 UI-Re-Paste

1. Browser → `https://cs-test.hoteltec.at`
2. Login mit dem ChirpStack-Admin-User (separat von der Heizung-API; Passwort-Rotation: §10ab Teil 2, C5).

   > **Korrigiert am 21.10.2026.** Hier stand `https://heizung-test.hoteltec.at/chirpstack/` — zweifach falsch: der Host wird seit dem Promote am 09.06.2026 nicht mehr bedient (AE-67), und den Pfad `/chirpstack/` routet **keine** Caddy-Regel. Die Oberfläche liegt auf einer eigenen Subdomain (`CHIRPSTACK_HOSTNAME`, AE-243).
3. **Tenants → Hotel Sonnblick → Device Profiles → Heizung**.
4. Tab **Codec** öffnen.
5. Bestehenden JS-Code komplett markieren und löschen.
6. Inhalt von `infra/chirpstack/codecs/mclimate-vicki.js` (aktueller Repo-Stand auf `develop` bzw. dem zu deployenden Branch) einfügen.
7. **Update Device Profile** klicken.

Kein Container-Restart nötig — ChirpStack lädt Codec-Änderungen für jedes neue Event neu.

### 10c.2 Verifikation

Nach 1–2 Minuten muss ein neues Vicki-Event mit dem geänderten Codec laufen:

1. Im ChirpStack-UI: **Devices → Vicki-001 → LoRaWAN frames** (oder Events) → letztes Event aufklappen.
2. Decoded-`object`-Block muss die geänderten/neuen Felder enthalten. Beispiel-Erwartung nach Sprint 9.10c (Cmd-Byte-Routing):
   ```
   { "report_type": "periodic",
     "command": 129,
     "temperature": 22.71,
     "target_temperature": 18,
     "valve_openness": 0,
     "battery_voltage": 3.4,
     "openWindow": false, ... }
   ```
   (vorher: `{ "command": 129, "report_type": "unknown_reply" }` ohne Sensor-Felder.)

3. Subscriber-Side per SSH gegenchecken:
   ```bash
   # SSH (heizung-test, root)
   docker logs deploy-api-1 --since 5m 2>&1 | grep "uplink persistiert" | tail -5
   ```
   Erwartung: Log-Zeilen mit `temp=...` und `setpoint=...`, NICHT `temp=None`.

### 10c.3 Backlog: Bootstrap-Skript

UI-Re-Paste je Server ist fehleranfällig (Copy-Paste-Verlust, ungetesteter Stand). Eigener Hygiene-Sprint via ChirpStack gRPC-API (`UpdateDeviceProfile`-RPC mit `payload_codec_script`-Feld) macht Repo → ChirpStack reproduzierbar. Siehe STATUS.md §6 Backlog-Eintrag „ChirpStack-Codec-Bootstrap-Skript".

**Production-Hinweis:** Die Live-Vickis laufen auf **heizung-test = Prod** (AE-67); jeder Repo-Codec-Touch erfordert dort den UI-Re-Paste. Der frühere Verweis auf einen separaten heizung-main-Prod **entfällt** (kein main-Strang). Backlog: B-9.10c-2 (programmatisches Bootstrap).

---

## 10d. Geräte-Zuordnung via API (Sprint 9.11a)

Vicki-Thermostate werden produktiv via REST-API einer Heizzone
zugewiesen. Bis zur UI-Pairing-Lösung in Sprint 9.13 ist dies der
einzige unterstützte Weg. Direkter DB-Edit ist NICHT mehr nötig.

### 10d.1 Voraussetzungen

- Device existiert (via ChirpStack-Pairing aus §10) und ist in der
  `device`-Tabelle persistiert.
- Heizzone existiert (`heating_zone`-Tabelle, ID via UI oder
  `GET /api/v1/rooms/{room_id}/heating-zones`).
- Basic-Auth-Credentials für heizung-test (siehe §10b).

### 10d.2 Gerät einer Heizzone zuweisen

```bash
curl -X PUT \
  -u "<user>:<pass>" \
  -H "Content-Type: application/json" \
  -d '{"heating_zone_id": 42}' \
  https://heizung.hoteltec.at/api/v1/devices/2/heating-zone
```

Erwartete Response (200):

```json
{
  "device_id": 2,
  "dev_eui": "70b3d52dd3034de4",
  "heating_zone_id": 42,
  "label": "Vicki-002",
  "updated_at": "2026-05-08T14:23:11.482Z"
}
```

### 10d.3 Re-Assign (Hardware-Tausch)

Identisch zu §10d.2 — die API behandelt Re-Assign idempotent. Der
neue Wert überschreibt den alten ohne 409-Konflikt.

### 10d.4 Gerät von Heizzone trennen (Detach)

```bash
curl -X DELETE \
  -u "<user>:<pass>" \
  https://heizung.hoteltec.at/api/v1/devices/2/heating-zone
```

Response (200): `heating_zone_id` ist `null`.

### 10d.5 Verifikation via DB

```bash
docker exec deploy-db-1 psql -U heizung -d heizung -c \
  "SELECT id, dev_eui, label, heating_zone_id FROM device ORDER BY id;"
```

Erwartet nach Sprint 9.11a Live-Setup: alle 4 Vickis mit
`heating_zone_id IS NOT NULL`.

### 10d.6 Fehlerbilder

| HTTP | Detail | Bedeutung |
|---|---|---|
| 404 | `device_not_found` | Device-ID existiert nicht |
| 404 | `heating_zone_not_found` | Zone-ID existiert nicht |
| 422 | Pydantic-Default | Body fehlt, `heating_zone_id <= 0`, oder Extra-Feld |
| — | (Stub) | Device-Health-Status per API abrufbar — siehe Sprint 11 (AE-53). Endpoint folgt mit Health-State-Modell. |

### 10d.7 Verwandte API-Endpunkte (Sprint 9.11 verifiziert)

#### Manual-Override anlegen

```bash
curl -u "<user>:<pass>" -X POST -H "Content-Type: application/json" \
  -d '{"setpoint": "23", "source": "frontend_4h", "reason": "Test"}' \
  https://heizung.hoteltec.at/api/v1/rooms/{room_id}/overrides
```

Erlaubte `source`-Werte:

- `device_manual` — vom System bei einer gemeldeten Drehung (AE-45,
  Sprint 20f) — manuell nicht setzen, 24 h Gültigkeit
- `frontend_24h` — Auswahl der Rezeption, 24 h Gültigkeit
- `frontend_checkout` — gültig bis Check-out der aktiven Belegung
- `device`, `frontend_4h`, `frontend_midnight` — **historisch**, werden
  nicht mehr neu angelegt (§10ah). Die Werte bleiben erlaubt, damit
  Bestandszeilen lesbar bleiben.

`setpoint` muss ganzzahlig sein (Vicki-Hardware-Constraint, Dezimalstellen werden mit 422 abgelehnt).

**Sprint 12 (AE-52):** Bei mindestens einer HeatingZone des Raums mit aktivem `open_window=True`-Reading (frisch, healthy Device) wird der POST mit HTTP 409 abgelehnt. Body:

```json
{
  "detail": {
    "error": "override_rejected_window_open",
    "zones": [{"zone_id": 42, "reading_at": "2026-05-19T09:18:12.123456+00:00"}]
  }
}
```

Kein DB-Insert in `manual_override`, kein `business_audit`-Eintrag, kein Engine-Trigger. Fenster schliessen, dann erneut versuchen. Symmetrie-Caveat: Helper filtert auf `Device.health_state='healthy'` — bei All-Unhealthy-Cluster geht der Override durch, obwohl physisch ein Fenster offen sein koennte (Sprint-12a-Frontend-Hinweis dazu kommt).

#### Manual-Override revoken

```bash
curl -u "<user>:<pass>" -X DELETE \
  https://heizung.hoteltec.at/api/v1/overrides/{override_id}
```

#### Belegung anlegen

```bash
curl -u "<user>:<pass>" -X POST -H "Content-Type: application/json" \
  -d '{"room_id": 2, "check_in": "2026-05-09T06:00:00Z", "check_out": "2026-05-11T11:00:00Z", "source": "manual"}' \
  https://heizung.hoteltec.at/api/v1/occupancies
```

#### Belegung stornieren

DELETE ist nicht erlaubt. Stornierung via PATCH:

```bash
curl -u "<user>:<pass>" -X PATCH -H "Content-Type: application/json" \
  -d '{"cancel": true}' \
  https://heizung.hoteltec.at/api/v1/occupancies/{id}
```

Begründung: Belegungen sind audit- und PMS-Sync-relevant, dürfen nicht gelöscht werden.

#### Wartung/Renovierung via fiktive Belegung (Sprint 12a, AE-58)

Sprint 12a hat das Override-Modell konsolidiert (AE-58): Override existiert nur in OCCUPIED-Zimmern. Wartungs-Szenarien (Renovierungs-Setpoint 12 °C über mehrere Tage, Wartungs-Aufheizung vor Handwerker-Termin, technische Trocknung nach Wasserschaden) laufen NICHT mehr ueber `manual_setpoint_event` (AE-29 abgeloest), sondern ueber eine **fiktive Belegung**:

**Schritt-Anweisung:**

1. Fiktive Belegung anlegen via Belegungs-API (oder Frontend „Belegungen → Neu"):

   ```bash
   curl -u "<user>:<pass>" -X POST -H "Content-Type: application/json" \
     -d '{"room_id": 42, "check_in": "2026-10-15T07:00:00Z", "check_out": "2026-10-18T16:00:00Z", "source": "manual"}' \
     https://heizung.hoteltec.at/api/v1/occupancies
   ```

   `source="manual"` markiert die Belegung als manuell angelegt (nicht PMS-synchronisiert). `check_in`/`check_out`-Zeitfenster deckt die Wartungs-Phase ab.

2. Mitarbeiter-Override „bis Check-out" setzen (Renovierungs-Setpoint 12 °C, Aufheiz-Setpoint 21 °C usw.):

   ```bash
   curl -u "<user>:<pass>" -X POST -H "Content-Type: application/json" \
     -d '{"setpoint": "12", "source": "frontend_checkout", "reason": "Renovierung"}' \
     https://heizung.hoteltec.at/api/v1/rooms/42/overrides
   ```

   Override bekommt `expires_at = check_out` der fiktiven Belegung (Hard-Cap 7 Tage greift defensiv). `reason` ist Audit-Klartext.

3. Wartung läuft, Engine hält den Setpoint.

4. Am Ende der Wartung Belegung beenden (PATCH cancel oder check_out vorzeitig stornieren):

   ```bash
   curl -u "<user>:<pass>" -X PATCH -H "Content-Type: application/json" \
     -d '{"cancel": true}' \
     https://heizung.hoteltec.at/api/v1/occupancies/<id>
   ```

   `sync_room_status` wechselt automatisch `OCCUPIED → VACANT`, und `auto_revoke_on_checkout` (`revoke_all_active_overrides`) widerruft den Wartungs-Override — Audit-Spur bleibt, Raum laeuft anschliessend auf globalen Einstellungen.

   **Korrigiert am 20.10.2026:** hier stand „wenn kein Folge-Checkin innerhalb 4 h ansteht". Dieses Gnaden-Fenster ist mit **Sprint 20f (T5)** entfallen — ein Override endet seither mit **jeder** Abreise, ohne Ausnahme. Der Satz hat die alte Bedingung vier Monate lang als geltend beschrieben (§5.77).

**Begruendung:** Eine Override-Quelle weniger (AE-29 entfaellt), eine konsistente Lifecycle-Logik (Override + Belegung sind gekoppelt), saubere Audit-Spur in `occupancy` + `manual_override` + `business_audit` statt eines parallelen `manual_setpoint_event`-Pfads. Referenz: `docs/ARCHITEKTUR-ENTSCHEIDUNGEN.md` AE-58.

### 10d.8 Health-Status-Compute-Task (Sprint 11 T5, AE-53)

Periodische Health-State-Berechnung laeuft via Celery-Beat alle
5 Minuten in `tasks/health_tasks.py::compute_health_state`. Pure-
Function-Helper `_compute_health_state_async` ist separat importier-
bar fuer Tests und Ad-hoc-Trigger.

**Beat-Schedule-Verifikation:**

```bash
# Im Container (heizung-test oder heizung-main)
celery -A heizung.celery_app inspect scheduled
# Erwarteter Eintrag: compute-health-state-every-5min, schedule=300.0s,
# queue=heizung_default
```

**Manueller Trigger (Debug/Diagnose):**

```bash
# SSH auf heizung-test
docker exec heizung-worker python -c \
  "from heizung.tasks.health_tasks import compute_health_state; print(compute_health_state.delay())"
# Async-Result-ID wird ausgegeben; Status via celery inspect oder
# direkten Aufruf des Pure-Function-Helpers fuer sync-Debug:
docker exec heizung-worker python -c \
  "import asyncio; from heizung.tasks.health_tasks import _compute_health_state_async; print(asyncio.run(_compute_health_state_async()))"
```

**Container-Log-Filter:**

```bash
# Live-Tail aller Health-Alerts (Stufe 2 + 3)
journalctl -u heizung-worker -f | grep health_alert

# Letzte 100 Health-Alerts retrospektiv
journalctl -u heizung-worker -n 1000 | grep health_alert | tail -100
```

**Erwarteter Output bei Stufe-2-Alarm (Gerät ist `silent` geworden):**

```
WARNING ... heizung.services.health_alerts ... health_alert
  [level=2, device_id=42, dev_eui="58a0cb..", reason="offline_24h"]
```

> **Die `24h` im Grund ist ein Name, keine Schwelle** — hier stand bis zum
> 07.11.2026 „offline > 24h", und das war falsch. Der Alarm hängt am
> Übergang nach `silent`, also an `HEALTH_DEGRADED_MAX_AGE_H` (**Vorgabe
> 3 h**). Die Zeichenkette `offline_24h` stammt aus Sprint 11, als die
> Grenze wirklich bei 24 h lag; Sprint 20e hat die Grenze bewegt, den
> Namen nicht. Wer danach sucht, sucht also nach `offline_24h` und meint
> drei Stunden (§5.77).

**Erwarteter Output bei Stufe-3-Alarm (implausible Readings >= 10):**

```
WARNING ... heizung.services.health_alerts ... health_alert
  [level=3, device_id=17, dev_eui="58a0cb..", reason="implausible_readings_24h"]
```

**Implausible-Counter im Redis pruefen.** Dieser Aufruf ist **absichtlich
interaktiv** — `redis-cli` ohne Argument öffnet eine Sitzung, und die `>`-Zeilen
darunter werden **in dieser Sitzung** getippt, nicht in der Shell. Deshalb
behält er sein `-it`, und deshalb ist er die **letzte Zeile einer Einfügung**:
alles, was man dahinter mit einfügt, landet in `redis-cli` statt in der Shell
und ist für die Shell verloren — ohne Fehlermeldung. Beenden mit `exit`.

```bash
docker exec -it heizung-redis redis-cli
> KEYS implausible:*
> GET implausible:58a0cb1234567890
> TTL implausible:58a0cb1234567890   # Sekunden bis 86400-TTL ablaeuft
```

**Troubleshooting:**

- Compute-Task laeuft nicht: `celery inspect active` pruefen, ob Worker
  ueberhaupt aktiv ist. Beat-Process kann via `ps aux | grep celery.*beat`
  gefunden werden (oder `-B`-Flag im Worker bei Embedded-Beat-Deployment).
- Keine `health_alert`-Logs trotz Compute-Task-Laufs: vermutlich kein
  Device im `silent_transitions`-Pfad (Devices, die zwar silent sind,
  aber schon vorher silent waren, loesen KEINEN Alarm aus — Idempotenz).
- Falsche `health_state`-Werte: `_compute_health_state_async` ist pure-
  function-tauglich, kann lokal gegen Test-DB laufen (siehe
  `tests/test_health_compute.py`).

### 10d.9 Belegungs-Import-Webhook (Sprint 15e, AE-66)

**Bezug:** AE-66, Endpoints in `api/v1/integrations.py`, Service
`services/occupancy_import_service.py`. Mail-Surrogat für Casablanca
(mailparser.io → Webhook), bis FIAS (Sprint 16a) kommt.

**Secret setzen (je Server, einmalig):** in
`/opt/heizung-sonnblick/infra/deploy/.env`:

```
OCCUPANCY_IMPORT_TOKEN=<openssl rand -hex 32>
```

Leeres/fehlendes Token = der Endpoint lehnt **jede** Anfrage mit 401 ab
(fail-closed). In mailparser.io denselben Wert als Custom-Header
`X-Webhook-Token` hinterlegen.

**`OCCUPANCY_IMPORT_EXPECTED_BY_LOCAL` gibt es hier nicht mehr.** Die
Erwartungszeit steht seit dem 26.09.2026 in der Oberfläche unter
*Einstellungen / API & Webhooks* (Vorgabe **12:00 Ortszeit**) und wird dort
geändert — sie hängt am Versandzeitpunkt in Casablanca, also in fremder
Software, deren Einstellung sich ohne unser Wissen ändern kann. Ein in der
`.env` verbliebener Eintrag hat keine Wirkung mehr.

**Endpoint A — Import (Webhook):**

```
POST /api/v1/integrations/occupancy-import
Header: X-Webhook-Token: <secret>
Content-Type: application/json
```

Body (mailparser „Nested - array of objects", „One request per email"):

```json
{
  "id": "a149d8a3-...",
  "received_at": "2026-06-06 07:14:15",
  "liste": [
    { "Zimmer": "103", "Anreise": "04.06.", "Abreise": "06.06.2026", "Aufenthaltstyp": "Abreise" },
    { "Zimmer": "52\n⇒ 101", "Anreise": "05.06.", "Abreise": "07.06.2026", "Aufenthaltstyp": "Zimmerwechsel" }
  ]
}
```

- **Datumsformat (Sprint 15e-1):** `Anreise` kommt real OHNE Jahr (`TT.MM.`),
  `Abreise` MIT Jahr (`TT.MM.JJJJ`). Der Server leitet das Anreise-Jahr aus der
  Abreise ab — Jahreswechsel inklusive (Anreise `29.12.` + Abreise `02.01.2027`
  → Anreise 29.12.2026). Beide Formen werden defensiv akzeptiert.
- **`received_at` ist UTC**, obwohl es keine Zeitzonen-Angabe trägt. Befund
  vom 26.09.2026, belegt in der Produktion: `business_audit.ts` (echter
  Eingang) stand auf `08:38+00`, das Feld daneben auf `06:38+00` — derselbe
  Vorgang, zwei Stunden auseinander. Bis dahin las der Server den Wert als
  Ortszeit und speicherte den Eingang 21 Tage lang zwei Stunden zu früh.
  Das `list_date` kommt aus der **Ortszeit** desselben Augenblicks, nicht aus
  dem UTC-Datum — sonst gehörte eine spät abends versandte Liste zum Vortag.
  `id` = Idempotenz (gleiche `id` + `list_date` zweimal →
  `{"status":"already_processed"}`).

  **Wer den Wert nachprüfen will:** mailparser zeigt Import Date / Date
  Parsed / Dispatch Date in **Ortszeit**. Steht dort 10:38 und im Feld
  `08:38`, ist das Feld UTC — und die beiden gehören zusammen.
- Zimmerwechsel (`⇒`): nur das Zielzimmer zählt.
- Unbekannte Zimmernummer → **422, nichts geschrieben** (atomar).
- Leere `liste` → alle aktiven pms-Belegungen des Tages werden geschlossen.

```bash
# SSH (heizung-test) — Smoke-Test gegen das webhook.site-Beispiel
curl -sS -X POST https://heizung.hoteltec.at/api/v1/integrations/occupancy-import \
  -H "X-Webhook-Token: $OCCUPANCY_IMPORT_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"id":"smoke-1","received_at":"2026-06-06 07:14:15","liste":[{"Zimmer":"103","Anreise":"04.06.","Abreise":"06.06.2026","Aufenthaltstyp":"Abreise"}]}'
# -> {"status":"applied","rooms_occupied":1,"rooms_closed":0,"conflicts":0}
# Zweiter identischer POST -> {"status":"already_processed"}
```

**Endpoint B — Status/Log (Login-Session, NICHT das Webhook-Token):**

```
GET /api/v1/integrations/occupancy-import/log
```

Liefert `status` (green/yellow/red, Backend-berechnet), `last_success_at`
(UTC), `expected_by_local`, `today_received`, `imports` (letzte 30, neueste
zuerst). Quelle ist `business_audit` — kein eigenes Log-Modell.

**Watchdog:** `heizung.check_occupancy_import_freshness` (Celery-Beat
täglich 08:15 UTC). Kein Import bis `expected_by_local` → Audit
`OCCUPANCY_IMPORT_STALE`. Gibt **keine** Zimmer frei (letzter Stand bleibt
eingefroren). Diagnose:

```bash
docker logs deploy-celery_beat-1 --since 24h 2>&1 | grep -i occupancy
# business_audit nach STALE/APPLIED fragen (DB):
#   SELECT ts, action, new_value FROM business_audit
#   WHERE action LIKE 'OCCUPANCY_IMPORT%' ORDER BY ts DESC LIMIT 10;
```

Email-Alarm bei STALE ist NICHT aktiv (an B-15b-1 gekoppelt).

---

## 10e. Vicki-Konfiguration via Downlink (Sprint 9.11x.b)

**Status:** Implementiert ab Sprint 9.11x.b (mergeCommit folgt).
**Bezug:** AE-48 (Downlink-Helper-Architektur), AE-47 (Window-Detection-Hybrid),
Vendor-Doku `docs/vendor/mclimate-vicki/`.

Drei Konfigurations-Downlinks via MQTT-Pfad (`downlink_adapter.py`,
`aiomqtt`, fPort=1, `confirmed=False`). Vicki antwortet asynchron mit
dem nächsten Keepalive (~10 Min Periodic-Cycle) — kein blockierendes
Warten im Helper.

### 10e.1 Vendor-Byte-Layouts

| Command | Bytes | Antwort | Subscriber-Handler |
|---|---|---|---|
| FW-Query | `0x04` | `0x04 {HW_maj} {HW_min} {FW_maj} {FW_min}` (5 Bytes) | `_handle_firmware_version_report` → `device.firmware_version` |
| OW-Set (FW≥4.2) | `0x45 {enable} {duration_min/5} {delta_c×10}` | (kein expliziter Reply, nur GET-Verify) | — |
| OW-Get | `0x46` | `0x46 {enabled} {duration_byte} {delta_byte}` (4 Bytes) | `_handle_open_window_status_report` → `journalctl` |

**Vendor-Beispiele** (aus `docs/vendor/mclimate-vicki/04-commands-cheat-sheet.md`):

- `0x4501020F` — enable, `0x02 × 5 = 10` Min, `0x0F / 10 = 1.5 °C` Delta
- `0x4501060D` — enable, `0x06 × 5 = 30` Min, `0x0D / 10 = 1.3 °C` Delta
- `0x4501020A` — enable, 10 Min, 1.0 °C (aggressive Variante, mehr Falsch-Positive)

### 10e.2 Bulk-Aktivierung der 4 Hotel-Vickis

**SSH (heizung-test, root):**

```bash
docker exec <api-container> python -m heizung.scripts.activate_open_window_detection
# Empfohlen für realistische Wartezeit (4 Vickis × 10 Min Periodic):
docker exec <api-container> python -m heizung.scripts.activate_open_window_detection   --wait-secs 600
```

> **Pfad-Änderung Sprint 17 (B-Sprint13a-1):** Das Skript liegt seit
> Sprint 17 unter `backend/src/heizung/scripts/` und wird wie
> `seed_rooms` / `pair_devices` mit `python -m heizung.scripts.<name>`
> aufgerufen. Der alte Aufruf
> `python scripts/activate_open_window_detection.py` existiert nicht mehr.
> Container-Namen nicht hart annehmen (`docker ps`, Prod-Pattern
> `deploy-api-1`).

3-Phasen-Logik:

1. **Phase 1**: `0x04` an alle Devices mit `kind=thermostat AND heating_zone_id IS NOT NULL` (sequentiell, 0.5 s Pause).
2. **Wait**: `--wait-secs N` (default 60). Vickis antworten beim
   nächsten Periodic-Report. Default 60 ist best-effort — bei 4 Vickis
   mit 10-Min-Cycle realistisch nur 0-1 Antworten. Empfohlen: 600-1200.
3. **Phase 3**: pro Device `device.firmware_version` aus DB lesen,
   parsen (`"4.5"` → `(4, 5)`), Vergleich gegen `(4, 2)`:
   - **FW ≥ 4.2**: `0x45` (mit Vendor-Defaults `enabled=True, 10 Min, 1.5 °C`) + `0x46` senden.
   - **FW < 4.2**: skip + Hinweis auf B-9.11x.b-2 (0x06-Fallback).
   - **FW NULL**: skip + Hinweis "Vicki hat nicht geantwortet".

**Erwarteter Tabellen-Output** (Phase 4):

```
=== Ergebnis ===
  dev_eui          | label    | fw_version | action          | result
  -----------------+----------+------------+-----------------+----------------------------------
  70b3d52dd3034de4 | Vicki-001| 4.5        | 0x45+0x46 sent  | verify-pending (siehe journalctl)
  70b3d52dd3034dxx | Vicki-002| 4.5        | 0x45+0x46 sent  | verify-pending (siehe journalctl)
  70b3d52dd3034dyy | Vicki-003| (NULL)     | skip            | no FW (Vicki hat nicht geantwortet)
  70b3d52dd3034dzz | Vicki-004| 4.1        | skip            | FW<4.2 (B-9.11x.b-2: 0x06-Fallback)

Total: 4  aktiviert: 2  geskippt: 2  fehlgeschlagen: 0
```

Exit-Code 0 (kein Failure), 1 (mind. ein Failure).

### 10e.3 Failure-Patterns

| Symptom | Ursache | Fix |
|---|---|---|
| Alle Devices `fw_version=(NULL)` nach Phase 3 | `--wait-secs` zu kurz, Vickis hatten noch keinen Periodic-Cycle | Re-Run mit `--wait-secs 1200` |
| Exception in Phase 3 | MQTT-Connect-Fehler oder ChirpStack down | `docker compose -f /opt/heizung-sonnblick/infra/deploy/docker-compose.prod.yml ps` + `journalctl -u deploy-api` |
| `device.firmware_version` bleibt NULL trotz Wait | Codec emittiert `firmware_version` nicht (alter Codec-Stand) | RUNBOOK §10c Codec-Re-Paste |
| Validation-Error `duration_min muss 5..1275 in 5-Min-Schritten sein` | Aufrufer-Bug: nicht-durch-5-teilbar | Wert korrigieren (Skript hat Defaults, sonst CLI prüfen) |
| Validation-Error `delta_c muss Decimal sein, ist float` | Aufrufer-Bug: Float statt Decimal | `Decimal("1.5")` statt `1.5` |

### 10e.4 ROUND_HALF_UP-Charakteristik (delta_c-Encoding)

Backend-Encoder `_encode_ow_set_payload` rundet `delta_c` mit
`Decimal.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)` auf
0.1 °C — **NICHT** Banker's Rounding. Tests in
`backend/tests/test_downlink_adapter.py::test_ow_set_delta_c_round_half_up_matrix`
verriegeln das Verhalten:

| `delta_c` Input | `delta_byte` (hex) | Hardware-Wirkung |
|---|---|---|
| `Decimal("1.0")` | `0x0A` (10) | 1.0 °C |
| `Decimal("1.5")` | `0x0F` (15) | 1.5 °C |
| `Decimal("1.54")` | `0x0F` (15) | 1.5 °C (quantize abrunden) |
| `Decimal("1.55")` | `0x10` (16) | 1.6 °C (Half-Up, NICHT 1.5!) |
| `Decimal("1.56")` | `0x10` (16) | 1.6 °C |
| `Decimal("2.0")` | `0x14` (20) | 2.0 °C |

Codec-Spiegel (`mclimate-vicki.js encodeDownlink`) nutzt JS
`Math.round(deltaC * 10)` — verhalten-gleich für positive Floats
(was hier alles ist, da `delta_c ∈ [0.1, 6.4]`). Spiegel-Test
`backend/tests/test_codec_mirror.py` verriegelt Vendor-Bytes.

### 10e.5 FW < 4.2 Fallback (Backlog B-9.11x.b-2)

Vendor unterstützt für FW < 4.2 die alte 1.0 °C-Variante:
**Command** `0x06 {enable} {duration_min/5} {motor_pos+delta}` — eigene
Encoder-Funktion, eigene Payload-Struktur (5 Bytes statt 4). In
9.11x.b NICHT implementiert. Bulk-Skript skipped Devices mit FW<4.2
und gibt einen Hinweis im Output. Bei Bedarf manuell:

**SSH (heizung-test, root):**

```bash
# Beispiel: enable, 20 Min, motor-pos 540, delta 3.0 °C
docker exec deploy-api-1 python -c "
import asyncio, base64
from heizung.services.downlink_adapter import send_raw_downlink
asyncio.run(send_raw_downlink(
    'aabbccdd11223344',
    bytes([0x06, 0x01, 0x04, 0x1C, 0x23]),
))
"
```

(`0x0601041C23` aus Vendor-Cheat-Sheet, FW < 4.2.)

### 10e.6 Hardware-Kältepack-Test (T1 aus Sprint 9.11)

Verifiziert Vicki-Open-Window-Algorithmus physikalisch — nur sinnvoll
nach erfolgreicher 0x45-Aktivierung und außerhalb der Heizperiode
(im Sommer ist der Δ-T sonst zu klein).

**Vor Ort am Vicki:**

1. Vicki demontieren oder im Raum nahe Sensor positionieren.
2. **Kältepack** (z.B. Tiefkühlfach 5+ Min) direkt an die Vicki-Front
   halten (interner Sensor sitzt im Display-Bereich).
3. 1-2 Min Kontakt halten — interner Sensor soll von ~18 °C auf
   ~4 °C fallen.
4. Vicki sollte innerhalb 60-120 s `openWindow=true` melden (via
   nächstem Periodic-Report sichtbar).
5. Nach Test: Kältepack entfernen, 5 Min warten, dann sollte
   `openWindow=false` zurückkommen.

**SSH (heizung-test, root):** Live-Beobachtung:

```bash
docker exec heizung-postgres psql -U heizung -d heizung -c \
  "SELECT time, temperature, open_window
   FROM sensor_reading sr JOIN device d ON sr.device_id = d.id
   WHERE d.dev_eui = '70b3d52dd3034de4'
   ORDER BY time DESC LIMIT 5;"
```

### 10e.7 Audit-Log-Patterns

**SSH (heizung-test, root):** alle Vicki-Konfig-Reports zeigen:

```bash
journalctl -u deploy-api --since "1 hour ago" | grep "MAINTENANCE_VICKI_CONFIG_REPORT"
# Beispiel-Output:
# event_type=MAINTENANCE_VICKI_CONFIG_REPORT dev_eui=70b3d52dd3034de4 enabled=True duration_min=10 delta_c=1.5
```

FW-Persist-Events:

```bash
journalctl -u deploy-api --since "1 hour ago" | grep "firmware_version persistiert"
# Beispiel-Output:
# firmware_version persistiert dev_eui=70b3d52dd3034de4 fw=4.5
```

Downlink-Send-Events (alle Commands):

```bash
journalctl -u deploy-api --since "5 minutes ago" | grep "downlink gesendet"
# Beispiel-Output:
# downlink gesendet dev_eui=70b3d52dd3034de4 cmd=0x04 topic=application/...
# downlink gesendet dev_eui=70b3d52dd3034de4 cmd=0x45 topic=application/...
# downlink gesendet dev_eui=70b3d52dd3034de4 cmd=0x46 topic=application/...
```

### 10e.8 Re-Run-Idempotenz

Bulk-Skript ist idempotent:

- `0x04`: stateless, Vicki antwortet jedes Mal mit aktueller FW.
- `0x45`: setzt OW-Konfig (überschreibt, kein additives Verhalten).
  Re-Run mit gleichen Parametern → identische Hardware-Konfig, kein
  Schaden.
- `0x46`: read-only, keine Hardware-Aktion.

Re-Run-Indikation:

- Nach Codec-Re-Paste (RUNBOOK §10c) — alle Devices haben evtl. neue
  FW-Strings.
- Nach Hardware-Tausch eines Vickis.
- Nach Sprint-Update mit geänderten OW-Defaults.

---

## 10f. Pre-commit-Hook (Sprint 10 T8, B-9.10d-6)

Lokaler Hook, der vor jedem Commit `ruff check` und
`ruff format --check` auf `backend/(src|tests)/` ausfuehrt. Konfig:
`.pre-commit-config.yaml` im Repo-Root.

Zweck: §5.24-Wiederholungsfehler (lokal vergessen `ruff format`, CI
bricht) blockieren, bevor der Commit raus geht.

### Setup pro Klon (einmalig)

```powershell
# PowerShell (Windows lokal), Working-Tree muss heizung-sonnblick sein
pip install pre-commit
pre-commit install
```

`pip` ist hier das System-Python oder eine globale venv — der Hook
laeuft NICHT durch die `backend/.venv`, sondern via `pre-commit`'s
isolierte Tool-Envs.

### Versionspflege

`.pre-commit-config.yaml` pinnt `ruff-pre-commit` auf eine konkrete
Version (heute `v0.15.12`). Diese MUSS zur ruff-Version in
`backend/pyproject.toml [project.optional-dependencies] dev` und zum
CI-Workflow `.github/workflows/backend-ci.yml` passen — sonst entsteht
Format-Drift (lokal greener als CI oder umgekehrt).

Update-Workflow:

```powershell
pre-commit autoupdate          # zieht neueste ruff-pre-commit rev
# anschliessend backend/pyproject.toml `ruff>=...` Pflicht-Bump
```

### Manueller Lauf ueber alle Files

```powershell
pre-commit run --all-files
```

Praktisch nach `pre-commit install` einmal anstossen, damit alle Files
durch sind und nicht beim ersten Commit eine grosse Diff aufpoppt.

### Hook umgehen

`git commit --no-verify` umgeht den Hook. CLAUDE.md erlaubt das nur
nach expliziter User-Anweisung. Bei Hook-Fail: Format-Fix einarbeiten,
neu commiten.

---

## 10g. Secrets-Rotation auf heizung-test / heizung-main (Sprint 10 T6, B-9.17-S1)

`POSTGRES_PASSWORD` + `SECRET_KEY` rotieren ohne die Werte ueber den
Strategie-Chat oder shell-history zu leaken. Werkzeug:
`infra/deploy/rotate-secrets.sh` — One-Shot-Tool, generiert die neuen
Werte direkt auf dem Server (`openssl rand -hex 32`), wechselt das
Postgres-Userpasswort via `ALTER USER ... STDIN-Heredoc`, aktualisiert
`.env` per `sed -i` (POSTGRES_PASSWORD, SECRET_KEY, DATABASE_URL-embed),
restartet den Stack.

### Pflicht-Stop vor Lauf

Strategie-Chat-Freigabe einholen mit:

- Aktueller `.env`-Pfad (`/opt/heizung-sonnblick/infra/deploy/.env`).
- Geplante Backup-Konvention: `.env.bak-pre-rotation-<UTC-ISO-Compact>`
  (z.B. `.env.bak-pre-rotation-20260515T135700Z`).
- Test-Login-Credential bereit (operativer Admin, z.B.
  `kaprun@hotel-sonnblick.at`).
- Rollback-Plan dokumentiert (siehe unten).

### Lauf

```powershell
# PowerShell (Windows lokal), aus Repo-Root
scp -i $HOME\.ssh\id_ed25519_heizung `
    infra/deploy/rotate-secrets.sh `
    root@157.90.17.150:/tmp/rotate-secrets.sh

ssh -i $HOME\.ssh\id_ed25519_heizung root@157.90.17.150 `
    "cat -n /tmp/rotate-secrets.sh"
# Sichtpruefung aller Zeilen, dann:

ssh -i $HOME\.ssh\id_ed25519_heizung root@157.90.17.150 `
    "bash /tmp/rotate-secrets.sh"
```

Erwarteter Output (Schritte [1/8] bis [8/8]):

- `BACKUP: .env.bak-pre-rotation-<TS>`
- `ALTER ROLE`
- compose-Restart-Block, am Ende Container-Status-Tabelle.

### Verify (Login-Roundtrip, lokal)

```bash
# Bash (Git Bash auf Windows oder Linux-Shell). Passwort versteckt.
read -rsp "kaprun@hotel-sonnblick.at PW: " P; echo
curl -s -o /tmp/lv.body -D /tmp/lv.headers -w "status=%{http_code}\n" \
  -X POST https://heizung.hoteltec.at/api/v1/auth/login \
  -H 'Content-Type: application/json' \
  -d "{\"email\":\"kaprun@hotel-sonnblick.at\",\"password\":\"$P\"}"
unset P
grep -i "set-cookie" /tmp/lv.headers || echo "NO COOKIE"
rm -f /tmp/lv.body /tmp/lv.headers
```

Erwartung: `status=200`, `Set-Cookie: heizung_session=...` Zeile. Plus
Browser-Smoke auf `https://<host>/zimmer` (Sidebar zeigt Glyphen,
Inhalte laden).

### Cleanup (7 Tage nach Rotation)

```bash
# SSH (heizung-test, root)
cd /opt/heizung-sonnblick/infra/deploy
ls -la .env.bak-pre-rotation-*
# Manuell loeschen, sobald 7 Tage verstrichen sind und Rotation
# als stabil bestaetigt wurde:
rm .env.bak-pre-rotation-<TS>
```

7-Tage-Retention deckt: Verzoegerte Fehler (z.B. JWT-Ablauf nach 12h
sichtbar erst beim naechsten Login-Versuch), Rollback-Reaktion auf
Hotelier-Beschwerden, externe Service-Drifts. Laenger als 7 Tage ist
Risiko (gestohlene Server-FS-Snapshots koennten den OLD-Wert
zurueckziehen).

### Rollback bei Verify-Fail

Wenn Login-Verify rot oder Container nicht hochkommen:

```bash
# SSH (Server, root)
cd /opt/heizung-sonnblick/infra/deploy

BACKUP=$(ls -t .env.bak-pre-rotation-* | head -1)
[ -n "$BACKUP" ] || { echo "no backup"; exit 1; }
echo "rolling back from: $BACKUP"

OLD_PWD=$(grep '^POSTGRES_PASSWORD=' "$BACKUP" | cut -d= -f2-)

docker exec -i deploy-db-1 psql -U heizung -d postgres <<SQL
ALTER USER heizung WITH PASSWORD '$OLD_PWD';
SQL

cp -p "$BACKUP" .env
docker compose -f docker-compose.prod.yml down
docker compose -f docker-compose.prod.yml up -d
```

Nach Rollback: Strategie-Chat-Stop, kein zweiter Rotation-Versuch
ohne Diagnose der Failure-Ursache.

### Was nicht ueber dieses Skript laeuft

- `MQTT_*_PASSWORD`, `CHIRPSTACK_*` Secrets: nicht in Sprint-10-T6-
  Scope. Eigene Rotation, weil sie zusaetzlich Mosquitto-passwd-Datei
  + ChirpStack-DB-User-Update brauchen (RUNBOOK §10a fuer MQTT-Setup,
  spaetere Sprint-Backlog fuer reguläre Rotation).
- GHCR-PAT: RUNBOOK §6.1.
- Caddy-Basic-Auth-Hash (`HOTEL_BASIC_AUTH_HASH`,
  `CHIRPSTACK_BASIC_AUTH_HASH`): RUNBOOK §10b.

---

## 10h. Mass-Pairing und Montage September/Oktober 2026

**Stand 2026-09-18 (Sprint 17).** Diese Sektion ist der vollständige
Arbeitsplan. Sie ersetzt den Stub von 2026-05-15 und die frühere §10h.2.

### 10h.0 Überblick und Reihenfolge

| # | Schritt | Wann | Abschnitt |
|---|---|---|---|
| 1 | Zimmer-Seed (falls noch nicht geschehen) | vor allem anderen | §10h.1 |
| 2 | ChirpStack-Provisioning | 26.09. | §10h.2 |
| 3 | Pool-Import in die Heizungs-DB | 26.09. | §10h.3 |
| 4 | Batch-Eingangstest + Firmware-Inventar | 26.09. | §10h.4 |
| 5 | Open-Window-Rollout | 28.09. | §10h.5 |
| 6 | Montage Pilotzimmer + `assign` | 29.09. | §10h.6 |
| 7 | Tagesabschluss-Kontrolle | jeden Montage-Abend | §10h.7 |
| 8 | Pilot-Gate | ab 02.10. (≥ 72 h nach Pilotmontage) | §10h.8 |
| 9 | Rest-Montage | nach Go | §10h.6 (wiederholt) |

**Die Reihenfolge ist nicht beliebig.** Ohne ChirpStack-Registrierung joint
kein Vicki; ohne Join kommt kein Uplink; ohne Uplink scheitert der
Eingangstest an Schritt 1 und das Firmware-Inventar bleibt leer.

### 10h.0.1 Was Sie über die Mengen wissen müssen

**104 Geräte auf 103 Zonen. Das ist genau eine Reserve.**

Die Nachbestellung von 3 Vickis kommt erst **ca. 30.10.** — während des
gesamten Montagefensters gibt es also **kein** Ersatzgerät. Jeder Ausfall im
Eingangstest reduziert unmittelbar die Zahl besetzbarer Zonen.

**Für jede Zone ohne funktionierendes Gerät bleibt das Betterspace-Thermostat
montiert.** Nicht abbauen. Diese Zonen kommen in die Nachrüstliste (§10h.9)
und werden nach der Lieferung umgebaut.

### 10h.0.2 Rollen

Für **Zuordnen, Trennen und Tauschen** in der Oberfläche ist die
**Admin-Rolle** nötig. Das Mitarbeiter-Konto reicht nicht — es darf lesen,
aber nicht zuordnen.

Betroffen sind:

| Aktion | Endpoint | Rolle |
|---|---|---|
| Gerät einer Zone zuweisen | `PUT /api/v1/devices/{id}/heating-zone` | **Admin** |
| Gerät von der Zone trennen | `DELETE /api/v1/devices/{id}/heating-zone` | **Admin** |
| Gerät aus dem Pool tauschen | `POST /api/v1/devices/{id}/replace/from-pool` | **Admin** |
| Gerät stilllegen | `POST /api/v1/devices/{id}/retire` | **Admin** |
| Alles Lesen (Listen, Detail, Status) | `GET …` | Mitarbeiter genügt |

> **Anlass:** Am 17.09. scheiterte das Trennen eines Geräts an fehlenden
> Rechten, nicht an der Technik. Vor dem Montagetag prüfen, dass das Konto,
> mit dem gearbeitet wird, die Admin-Rolle hat.

#### `--user-email` in den CLI-Aufrufen

Die Adresse muss einem **aktiven Konto aus der Benutzer-Tabelle** entsprechen.
Steht sie dort nicht oder ist das Konto deaktiviert, bricht der Aufruf ab:

```
[FAIL] User-Email 'tippfehler@hotel-sonnblick.at' nicht gefunden oder inaktiv.
```

Das ist kein Schönheitsfehler: `import`, `inbound-test` und `assign` brechen
**vor** dem ersten Schreibvorgang ab. Ein Tippfehler am Montage-Abend kostet
einen zweiten Anlauf, mehr nicht — aber prüfen Sie die Adresse vorher.

**Es muss ein Admin-Konto sein.** Seit 19.09. prüft die CLI die Rolle — die
Admin-Pflicht aus der Tabelle oben gilt damit für Oberfläche **und** Skripte
gleichermaßen. Der Eintrag landet als Urheber im Audit (`DEVICE_PAIRED`,
`DEVICE_INBOUND_TEST`, `DEVICE_ZONE_ASSIGNED`) und beantwortet später die
Frage „wer hat das zugeordnet".

Die drei Abbruchgründe nennen jeweils den nächsten Schritt mit:

| Lage | Meldung (gekürzt) |
|---|---|
| Adresse existiert nicht | `Es gibt kein Konto mit der Adresse '…'. Adresse pruefen (Tippfehler?) …` |
| Konto deaktiviert | `Das Konto '…' ist deaktiviert … oder das Konto in der Benutzerverwaltung wieder aktivieren.` |
| falsche Rolle | `Das Konto '…' hat die Rolle 'mitarbeiter'. Fuer diesen Aufruf ist ein Konto mit der Rolle 'admin' noetig …` |

Prüfen, welche Konten es gibt und welche Rolle sie haben:

```bash
# SSH (Prod-Server, root)
cd /opt/heizung-sonnblick/infra/deploy && . ./env-neu.sh && ENV_LESEN
docker compose -f docker-compose.prod.yml exec -T db \
  psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" \
  -c "SELECT email, role, is_active FROM \"user\" ORDER BY role, email;"
```

### 10h.0.3 Zwei CSV-Varianten aus derselben Excel

Die Master-Liste ist `Zimmer_Geraete_Liste.xlsx` am Office-Laptop. Sie
enthält AppKeys und gehört **nicht** ins Repo, nicht in Slack, nicht per Mail.

| Variante | Spalten | Verwendung |
|---|---|---|
| **Import-CSV** | alle, **mit** Spalte F (`app_key`) | §10h.2 Provisioning |
| **Montage-CSV** | **ohne** Spalte F | §10h.3 Import, §10h.6 `assign` |

**Warum zwei:** nur das **Provisioning** braucht den AppKey. Ihn weiter
mitzuführen hieße, das Geheimnis ein zweites Mal über den Tisch und auf
den Server zu tragen, ohne Gegenwert.

> **Korrigiert am 31.10.2026.** Hier stand der Import in der ersten Zeile:
> `pair_devices import` **verlangte** den AppKey. Das war ein Überrest aus
> der 104er-Lieferung, bei der eine Datei beide Schritte gefüttert hat —
> der Import **speichert den AppKey nirgends**. Die Pflicht ist entfallen,
> die Spalte bleibt erlaubt und wird ignoriert. Eine Bestands-CSV mit
> Spalte F läuft also unverändert; eine neue braucht sie nicht
> (§10as).

**Export:** Blatt `Pairing` aktivieren → *Speichern unter* → Dateityp
**CSV UTF-8 (durch Trennzeichen getrennt)**. Excel exportiert nur das aktive
Blatt; das Blatt `Hinweise` kommt nicht mit. Für die Montage-CSV vorher
Spalte F löschen (**in der .xlsx stehen lassen**, nur im Export weg).

Der Parser toleriert: Semikolon oder Komma, BOM aus dem deutschen Excel,
Groß-/Kleinschreibung im Header, unbekannte Spalten (`hinweis` wird
ignoriert) und leere Spalten ohne Überschrift.

**Nach jedem Lauf die CSV löschen — auf dem Server UND im Container:**

```bash
# SSH (Prod-Server, root)
rm -f /tmp/pairings.csv /tmp/montage.csv
docker exec <api-container> rm -f /tmp/pairings.csv /tmp/montage.csv
```

### 10h.0.4 Container-Namen nicht hart annehmen

Alle Befehle unten schreiben `<api-container>`. Den echten Namen ermitteln:

```bash
# SSH (Prod-Server, root)
docker ps --format '{{.Names}}' | grep -E 'api|chirpstack'
```

Prod-Pattern ist `deploy-api-1`, aber das ist nicht garantiert.

---

### 10h.1 Zimmer-Seed (Vorbedingung)

Die echten Zimmer und Zonen müssen in der Datenbank stehen, bevor Geräte
Zonen zugeordnet werden. Vollständige Anleitung: **§10h.1a** (unverändert aus
der bisherigen §10h.0).

**Kurzprüfung, ob der Seed schon gelaufen ist:**

```bash
# SSH (Prod-Server, root), im Deploy-Verzeichnis
cd /opt/heizung-sonnblick/infra/deploy && . ./env-neu.sh && ENV_LESEN
docker compose -f docker-compose.prod.yml exec -T db \
  psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c \
"SELECT (SELECT count(*) FROM room) AS zimmer,
        (SELECT count(*) FROM heating_zone) AS zonen;"
```

**Erwartung nach dem Seed:** `45 | 103`.

**Wichtig:** Die Zonen-Schreibweise in der Excel (`Bad`, `Schlafzimmer`,
`Schlafzimmer L`, `Schlafzimmer R`, `Kinderzimmer`) stimmt **exakt** mit dem
Seed überein — das wurde am 18.09. Zeile für Zeile geprüft. Die im
Hinweis-Blatt der Excel offengelassene Frage, ob die Datenbank womöglich
`Badezimmer` führt, ist damit beantwortet: **nein**. `Badezimmer` ist nur der
Wert der Spalte `Room_Type` und wird auf den Zonentyp `bathroom` abgebildet,
nicht auf den Namen. **Kein Suchen-und-Ersetzen nötig.**

Ebenfalls beantwortet: das Pairing-Skript **liest** die Spalte
`hardware_nummer` (seit Sprint 17). Spalte G bleibt im Export drin.

---

### 10h.2 ChirpStack-Provisioning (26.09.)

Legt die 100 fehlenden Geräte in ChirpStack an. Ohne diesen Schritt joint
kein Vicki.

#### Vorbereitung

```bash
# SSH (Prod-Server, root)
# 1. API-Key bereitlegen (ChirpStack-UI -> Tenant -> API Keys).
#    NIE als Kommandozeilen-Argument - er stuende in der Shell-History
#    und in "docker inspect".
export CHIRPSTACK_API_KEY='<token>'

# 2. Import-CSV (MIT app_key) auf den Server kopieren - vom Office-Laptop:
#    scp pairings.csv root@157.90.17.150:/tmp/pairings.csv

# 3. Compose-Netz ermitteln (der Einmal-Container muss hinein)
docker network ls | grep deploy
```

#### Dauerhafte Werte (H2, Stand 2026-09-18)

| Wert | |
|---|---|
| Application-ID | `b7d74615-6ea9-4b54-aa05-fd094e3c2cae` |
| DeviceProfile-ID | `ca52f5f7-59b3-4376-94dd-ed0c7bf2fa44` (einziges Profil „Heizung") |
| gRPC-Adresse im Compose-Netz | `chirpstack:8080` |

Beide IDs stehen unten in den Aufrufen. Sie sind **Argumente**, keine
Skript-Defaults — bewusst: `Settings.chirpstack_app_id` trägt seit Sprint 9
einen Platzhalter mit demselben ersten Segment (`b7d74615-aaaa-…`), und das
ist jahrelang niemandem aufgefallen. Ein fehlendes Argument bricht laut; ein
falscher Default legt 104 Geräte in die falsche Application.

#### Schritt 0 — Probelauf am Vortag (25.09.)

**Am Tag vorher ausführen, nicht am 26.09.** Der Aufruf lädt `chirpstack-api`,
`grpcio` und `protobuf` **zur Laufzeit** aus dem Internet — es gibt kein
vorgebautes Image. Ohne funktionierenden Paketzugriff des Servers scheitert
Schritt A, und zwar erst nach dem Kopieren der CSV und dem Setzen des Tokens.

```bash
# SSH (Prod-Server, root)
docker run --rm \
  --network "$(docker network ls --format '{{.Name}}' | grep -m1 deploy)" \
  -v /opt/heizung-sonnblick/infra/chirpstack:/app:ro \
  python:3.12-slim sh -c '
    pip install -q -r /app/requirements-provision.txt &&
    python /app/provision_devices.py --help >/dev/null &&
    echo PROBELAUF-OK'
```

**Erwartung:** genau eine Zeile `PROBELAUF-OK`. Der Lauf braucht ein bis zwei
Minuten, davon fast alles für den Download.

**Abbruchkriterium:** erscheint `PROBELAUF-OK` nicht, ist Schritt A am 26.09.
**nicht** durchführbar. Häufigste Ursachen, in dieser Reihenfolge prüfen:

| Symptom in der Ausgabe | Ursache |
|---|---|
| `Could not resolve host` / `Temporary failure in name resolution` | Kein DNS im Container-Netz |
| `Connection timed out` zu `pypi.org` | Ausgehender Verkehr blockiert (UFW, Proxy) |
| `manifest unknown` / `pull access denied` | `python:3.12-slim` nicht ladbar |
| `No such file or directory: /app/requirements-provision.txt` | Repo-Stand auf dem Server veraltet — Deploy-Timer prüfen (§5.7) |

Der Probelauf berührt **weder** ChirpStack **noch** die CSV: kein Token, kein
Bind-Mount der Geräteliste, nur `--help`. Er kann beliebig oft laufen.

#### Schritt A — Vorschau über die volle Liste

```bash
# SSH (Prod-Server, root)
docker run --rm -i \
  --network "$(docker network ls --format '{{.Name}}' | grep -m1 deploy)" \
  -e CHIRPSTACK_API_KEY \
  -v /tmp/pairings.csv:/data/pairings.csv:ro \
  -v /opt/heizung-sonnblick/infra/chirpstack:/app:ro \
  python:3.12-slim sh -c '
    pip install -q -r /app/requirements-provision.txt &&
    python /app/provision_devices.py /data/pairings.csv
      --application-id b7d74615-6ea9-4b54-aa05-fd094e3c2cae
      --device-profile-id ca52f5f7-59b3-4376-94dd-ed0c7bf2fa44
      --expected-app-id "$CHIRPSTACK_APP_ID"
      --key-reference-dev-eui 70b3d52dd3034de4'
```

**Erwartung:**

```
Pre-Flight: Application + Device-Profile vorhanden, 104 CSV-Zeilen.
  Referenz 70b3d52dd3034de4: nwk_key=gesetzt, app_key=leer
  -> 'nwk_key' bestaetigt.
Bestand in der Application: 4 Geraete — Abgleich gegen 104 CSV-Zeilen.
[WUERDE ANLEGEN] Zeile 2 70b3d52dd30333de name=001 join_eui=70b3d52dd3000000 nwk_key=<32 Hex-Zeichen, nicht angezeigt>
...
[OK]             Zeile 93 70b3d52dd3034de4 (101) — bereits vorhanden.
Resultat: 100 anzulegen, 4 unveraendert, 0 Abweichungen, 0 Fehler.
```

> **Am 18.09. auf heizung-test gelaufen und bestätigt.** Die Vorschau lieferte
> genau dieses Resultat — `100 anzulegen, 4 unveraendert, 0 Abweichungen,
> 0 Fehler` — und die Key-Referenz meldete `nwk_key`. Die Erwartungswerte
> oben sind damit gemessen, nicht gerechnet.

**Zur Key-Feld-Spiegelung:** `--key-reference-dev-eui` nennt ein Gerät, das
nachweislich joint — eines der vier Testgeräte (hier 101). Das Skript liest
dessen Feldbelegung und bricht ab, wenn sie nicht zur Wahl passt. Bei
LoRaWAN 1.0.x (hier MAC 1.0.3, RegParams A) gehört der AppKey vom Aufkleber
in `nwk_key`; `app_key` ist ungenutzt.

| Befund an der Referenz | Verhalten |
|---|---|
| nur `nwk_key` belegt | bestätigt, Lauf geht weiter |
| nur `app_key` belegt | **Abbruch** — Widerspruch zur Wahl |
| **beide belegt** | **Abbruch.** Daraus ist nicht ablesbar, welches beim Join wirksam ist. Im ChirpStack-UI klären, dann `--key-field` bewusst setzen |
| keines belegt | **Abbruch** — nichts zu spiegeln |

**Schlüsselwerte erscheinen nie in der Ausgabe**, auch nicht gekürzt.

**Am 18.09. auf heizung-test bestätigt:** Der Probelauf hat an Gerät 101
`nwk_key=gesetzt, app_key=leer` gelesen. Die Spiegelung ist damit kein
Vorgriff mehr, sondern belegt — `nwk_key` ist das richtige Feld. Der
Pre-Flight prüft es beim Echtlauf trotzdem erneut; die Zeile im Protokoll
ist der Nachweis für den jeweiligen Lauf.

#### Schritt B — Ein-Gerät-Gate

**Nicht die volle Liste scharf schalten.** Erst ein einziges Gerät anlegen,
einschalten, Join abwarten. Erst wenn der Join durch ist, die restlichen 99.
Das verhindert 100 falsch eingetragene Keys.

**Das Testgerät muss eines sein, das in ChirpStack noch NICHT existiert** —
zum Beispiel `hardware_nummer` **001**. Mit einem der vier Testgeräte wäre
der scharfe Lauf ein No-op: nichts angelegt, kein Join, Key-Feld ungeprüft.

```bash
# SSH (Prod-Server, root)
# Ein-Zeilen-CSV erzeugen: Kopfzeile + genau die Zeile von Geraet 001
head -1 /tmp/pairings.csv > /tmp/eins.csv
awk -F',' 'NR>1 && $7=="001"' /tmp/pairings.csv >> /tmp/eins.csv
cat /tmp/eins.csv | cut -d',' -f1-5,7-   # Kontrolle OHNE app_key-Spalte
```

Dann denselben Aufruf wie in Schritt A, aber mit `/data/eins.csv` und
**`--apply`**.

**Erwartung:** `[ANGELEGT] Zeile 2 … name=001` und
`Resultat: 1 angelegt, 0 unveraendert, 0 Abweichungen, 0 Fehler.`

**Jetzt Gerät 001 einschalten und den Join abwarten:**

```bash
# SSH (Prod-Server, root)
cd /opt/heizung-sonnblick/infra/deploy
docker compose -f docker-compose.prod.yml logs chirpstack --since 10m 2>&1 \
  | grep -iE 'join|otaa'
```

**Erwartung:** eine Join-Request- und eine Join-Accept-Zeile mit der DevEUI
von 001. Zusätzlich muss innerhalb weniger Minuten ein Uplink ankommen:

```bash
cd /opt/heizung-sonnblick/infra/deploy && . ./env-neu.sh && ENV_LESEN
docker compose -f docker-compose.prod.yml exec -T db \
  psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c \
"SELECT max(time) FROM sensor_reading s
   JOIN device d ON d.id = s.device_id WHERE d.label = '001';"
```

> **Kein Join?** Nicht die restlichen 99 anlegen. Erst klären: richtiges
> Key-Feld? AppKey korrekt abgetippt? Gateway online (§10h.8, Funk-Abfrage)?

#### Schritt C — die restlichen 99

Erst nach bestätigtem Join: Aufruf aus Schritt A mit `--apply` und der
vollen `/data/pairings.csv`. Die bereits angelegten Geräte erscheinen als
`[OK] … bereits vorhanden` — der Lauf ist idempotent.

**Exit-Codes:** `0` = alles angelegt oder nichts zu tun · `1` =
Pre-Flight-Fehler, Abweichung oder Anlage-Fehler.

Eine **Abweichung** heißt: das Gerät steht mit anderem Namen oder Profil in
ChirpStack. Es wurde **nichts** überschrieben. Entweder CSV korrigieren oder
das Gerät im UI bewusst anpassen.

---

### 10h.3 Pool-Import in die Heizungs-Datenbank (26.09.)

Legt die `device`-Zeilen an. **Sendet keine Downlinks** (Sprint 17).

**Zuerst die CSV in den Container kopieren.** Das Server-`/tmp` ist **nicht**
das Container-`/tmp` — `docker exec` sieht nur das Dateisystem des Containers:

```bash
# SSH (Prod-Server, root)
docker cp /tmp/pairings.csv <api-container>:/tmp/pairings.csv
docker exec <api-container> ls -l /tmp/pairings.csv
```

> **Nach jedem Container-Neustart wiederholen**, also nach jedem Deploy. Der
> Deploy-Timer läuft alle 5 Minuten; zieht er zwischen zwei Aufrufen ein neues
> Image, ist die Kopie weg und der nächste Aufruf endet in
> `FileNotFoundError`. Genau das ist am 18.09. passiert.
>
> `provision_devices` (§10h.2) ist **nicht** betroffen — es bekommt die Datei
> über `-v … :ro` als Bind-Mount, nicht über eine Kopie.

```bash
# SSH (Prod-Server, root)
docker exec <api-container> python -m heizung.scripts.pair_devices \
  validate /tmp/pairings.csv
```

**Erwartung:**

```
[OK] 104 CSV-Rows validiert. Bereit fuer import.
[INFO] 4 der 104 DevEUIs stehen bereits in der DB — diese Zeilen reichern
       Metadaten an, statt ein Geraet anzulegen:
  - 70b3d52dd3034d7b (device_id=4)
  ...
```

Die vier Testgeräte sind **kein Fehler** mehr. Sie holen sich aus derselben
CSV ihre AppEUI und Seriennummer nach.

```bash
docker exec <api-container> python -m heizung.scripts.pair_devices \
  import /tmp/pairings.csv --dry-run

docker exec <api-container> python -m heizung.scripts.pair_devices \
  import /tmp/pairings.csv --user-email admin@hotel-sonnblick.at
```

> `--user-email` muss ein **aktives Konto mit der Rolle `admin`** sein, sonst bricht der Aufruf vor dem ersten Schreibvorgang ab und nennt den Grund. Die Adresse steht als Urheber im Audit (§10h.0.2).

**Erwartung:**
`Resultat: 100 angelegt, 4 ergaenzt, 0 unveraendert, 0 Konflikte, 0 Fehler.`

| Status | Bedeutung |
|---|---|
| `[OK]` angelegt | neue Device-Zeile |
| `[ERG]` ergänzt | Gerät war da, leere Metadaten-Felder wurden gefüllt |
| `[SKIP]` unverändert | Gerät war da, nichts zu ergänzen |
| `[KONFLIKT]` | Gerät war da, die CSV nennt für ein Feld einen **anderen** Wert. **Nichts überschrieben.** Exit-Code 1 |
| `[FAIL]` | Zeile nicht angelegt |

**Ein Konflikt ist zu erwarten**, wenn ein Testgerät sein gewachsenes Label
(`Vicki-001`) behält und die CSV `101` nennt. Der Bestand gewinnt. Entweder
die CSV anpassen oder das Label bewusst über die Geräte-Detailseite ändern.

**Wichtig:** Der Import setzt die Zone **nicht** für Geräte, die schon eine
haben — er hängt nichts um. Umhängen ist `assign` (§10h.6) oder der
Tausch-Dialog.

**Danach aufräumen — es gibt zwei Kopien:**

```bash
# SSH (Prod-Server, root)
rm -f /tmp/pairings.csv
docker exec <api-container> rm -f /tmp/pairings.csv
```

Die Datei enthält die AppKeys aller 104 Geräte. Beide Kopien müssen weg,
nicht nur die auf dem Server.

---

### 10h.4 Batch-Eingangstest und Firmware-Inventar

> **Der Lauf sperrt den Deploy** (ab 30.09.2026, Sprint 20a). Beim Start
> setzt er einen Redis-Key; der Deploy-Timer überspringt seinen Lauf,
> solange er steht, und holt ihn nach, sobald der Test fertig ist. Sie
> müssen dafür nichts tun und nichts beachten — die Erklärung samt
> Handgriffen steht in §10p. Wichtig ist nur: **bricht der Test ab, weil
> die Sperre nicht gesetzt werden kann, ist Redis das Problem**, nicht das
> Gerät.

Prüft **alle Pool-Geräte gleichzeitig** und erstellt dabei das
Firmware-Inventar. Das Inventar muss **vor** dem Open-Window-Rollout
vorliegen, nicht erst dabei — die Firmware der 100 neuen Geräte ist unbekannt.

> **Stand 30.09.2026 (Sprint 19):** Der Ablauf hat sich gegenüber der
> Fassung vom 26.09. geändert. Was hier steht, gilt; die alte Reihenfolge
> (Firmware zuerst, Urteil aus dem Readback-Frame, Rückfragen am Gerät)
> ist überholt.

#### Was der Lauf tut, in dieser Reihenfolge

| # | Schritt | Downlink | Warum in dieser Reihenfolge |
|---|---|---|---|
| 1 | **Vor-Check**: frischer Uplink + Backplate | **keiner** | Ohne Backplate ist `motorRange 0`, das Ventil bewegt sich nie. Ein Sollwert-Test kann dort nichts belegen — also wird auch keiner gesendet |
| 2 | Sollwert **28 °C** → Readback → **Setzframe** | `0x51` | Der Readback-Uplink ist der, mit dem der Downlink erst zugestellt wurde. Der Motor fährt **danach**. Bewertet wird der **Folge**-Uplink |
| 3 | Sollwert **10 °C** → Readback → Setzframe | `0x51` | dito |
| 4 | Rückstellen auf **21 °C** → Readback | `0x51` | Ohne diesen Schritt bleibt jedes geprüfte Gerät auf 10 °C stehen und heizt nicht |
| 5 | Firmware-Abfrage → Antwort abwarten | `0x04` | **zuletzt**, weil je Gerät immer nur **ein** Befehl unterwegs sein darf |

**Die Regel hinter der Reihenfolge:** Class A liefert einen Downlink pro
Uplink aus. Zwei Befehle in der Warteschlange heißen, dass der zweite eine
ganze Periode später zugestellt wird — und bis dahin nicht von „nicht
angekommen" zu unterscheiden ist. Bis Sprint 18 lagen Firmware-Abfrage und
Sollwert hintereinander in der Queue.

#### Laufzeit — bitte vorher lesen

**Rechnen Sie mit einer bis drei Stunden für einen Batch.** Je Gerät sind es
bis zu **sieben Wartefenster** (Vor-Check, zwei Sollwerte mit je Readback und
Setzframe, Rückstellung, Firmware). Bei 10 Minuten Keepalive sind das 60–90
Minuten pro Gerät — parallel über alle Geräte bleibt es bei der Summe der
Fenster, nicht bei der Summe der Geräte.

**Der Lauf meldet jeden Abschnitt und jedes fertige Gerät**, damit er nicht
für hängend gehalten wird:

```
  * Vor-Check: Funk und Backplate fuer 104 Geraet(e), ohne Downlink.
  * Sollwert 28 °C an 98 Geraet(e), dann warten.
  * Readback 28 °C da, warte auf den Setzframe.
  [PASS]       001: Readback beidseitig korrekt, Ventil 0 % bei 10 °C -> 80 % bei 28 °C.
  [OHNE MOTOR] 017: Vicki nicht auf der Backplate ...
```

**Ein Abbruch ist nicht mehr teuer.** Jedes fertige Geräte-Urteil wird sofort
festgeschrieben. Fortsetzen:

```bash
# SSH (Prod-Server, root)
docker exec <api-container> python -m heizung.scripts.pair_devices \
  inbound-test --all-pool --resume --user-email admin@hotel-sonnblick.at
```

`--resume` überspringt Geräte mit **endgültigem** Ergebnis (`PASS`,
`OHNE MOTOR`, `FAIL`). `TIMEOUT` gilt als **offen** und wird wiederholt —
dort ist kein Urteil gefallen, das Gerät hat nur nicht geantwortet.

#### Lauf 1 — alle Geräte, Standardfenster

**Alle Geräte einschalten**, dann:

```bash
# SSH (Prod-Server, root)
docker exec <api-container> python -m heizung.scripts.pair_devices \
  inbound-test --all-pool --user-email admin@hotel-sonnblick.at
```

> `--user-email` muss ein **aktives Konto mit der Rolle `admin`** sein, sonst bricht der Aufruf vor dem ersten Schreibvorgang ab und nennt den Grund. Die Adresse steht als Urheber im Audit (§10h.0.2).

#### Lauf 2 — nur die TIMEOUT-Geräte, verlängertes Fenster

Mit `--resume` brauchen Sie die Nummern nicht mehr abzuschreiben:

```bash
# SSH (Prod-Server, root)
docker exec <api-container> python -m heizung.scripts.pair_devices \
  inbound-test --all-pool --resume --timeout 14400 \
  --user-email admin@hotel-sonnblick.at
```

**Erwartung:** eine erste Zeile wie
`--resume: 99 von 104 Geraet(en) haben schon ein endgueltiges Ergebnis`,
danach der gewohnte Ablauf für die restlichen.

**Warum nicht gleich alle mit 14400 s:** das Zeitfenster gilt **je Schritt**,
und es gibt bis zu sieben. Ein Lauf über alle 104 Geräte mit vier Stunden
Fenster belegt im ungünstigen Fall mehrere Tage — für ein Ergebnis, das für
die meisten Geräte schon nach einer Stunde feststand.

> **Anlass:** Gerät 101 zeigte am 17./18.09. Uplink-Lücken von 1 bis 4
> Stunden. Mit dem Standardfenster (2700 s) erscheint es als TIMEOUT, obwohl
> es in Ordnung ist. Genau dafür ist Lauf 2 da.

Die Auswahl per `--devices 017,042` gibt es weiterhin; ein Tippfehler bricht
ab, statt das Gerät still zu überspringen:

```
[FAIL] Nicht im Pool gefunden: 0177. Erwartet werden Hardware-Nummern
       wie im Report oder DevEUIs.
```

#### Der Montage-Lauf braucht `--require-motor`

Am Tisch ist `attached_backplate=false` der **erwartete** Zustand — dort
heißt „ohne Motor" nur, dass der Test nicht durchführbar war. **Nach der
Montage ist dasselbe ein Befund**, denn dort ist das Gerät montiert.

```bash
# SSH (Prod-Server, root) — nach der Montage, NICHT am Tisch
docker exec <api-container> python -m heizung.scripts.pair_devices \
  inbound-test --all-pool --require-motor --user-email admin@hotel-sonnblick.at
```

`--require-motor` macht aus zwei stillen Erfolgen einen Fehler:

| Lage | ohne `--require-motor` | mit `--require-motor` |
|---|---|---|
| `attached_backplate` false **oder** NULL | `OHNE MOTOR` | `FAIL` |
| kein Reading trägt eine Ventilstellung | `PASS` mit Vermerk | `FAIL` — *„Ventildaten fehlen (Codec?)"* |

Der zweite Fall entsteht, wenn in ChirpStack noch der alte Codec läuft
(§10c, CLAUDE.md §5.22). `--no-valve-check` **und** `--require-motor`
zusammen sind ein Widerspruch und brechen beim Start ab (Exit 2).

#### Die Status im Report

| Status | Bedeutung | Exit trägt bei |
|---|---|---|
| `[PASS]` | Readback beidseitig korrekt, Ventil bewegt sich in beide Richtungen | 0 |
| `[OHNE MOTOR]` | Gerät funkt und antwortet, aber keine Backplate — **Motor ungeprüft** | 0 |
| `[FAIL]` | Hardware-Verdacht: Sollwert falsch, Ventil klemmt, Sensor defekt, Downlink gescheitert | 1 |
| `[TIMEOUT]` | kein Uplink im Fenster. Funk, Duty-Cycle oder Batterie — **kein** Hardware-Verdacht | 1 |

**Nur `FAIL` gehört zurück in den Karton.**

#### Die Schwellen des Ventilkriteriums

| Kriterium | Wert | Beleg |
|---|---|---|
| Bei 10 °C (Sollwert unter Raumtemperatur) | Openness **≤ 10 %** | Geräte 101 und 002 erreichen 0 % (Feldtest 29.09.) |
| Bei 28 °C | Openness **≥ 40 %** | Gerät 002 erreicht 59 % bei 28 °C |

Der **niedrige** Sollwert trägt das Urteil und wird zuerst geprüft: sein
Erwartungswert ist an zwei Geräten scharf belegt, und er trifft den
gefährlichen Fehler — ein klemmend offenes Ventil heizt ein leeres Zimmer
durch, ein klemmend geschlossenes lässt es nur kalt.

> **Keine Batteriewarnung in diesem Lauf.** Eine Schwelle auf drei
> Feldwerten, die zwischen zwei benachbarten Quantisierungsstufen des Codecs
> liegt (4 Bit, `2 + nibble * 0.1`), trägt kein Kriterium. Der Batteriestand
> steht weiterhin je Uplink in `sensor_reading.battery_percent`; die
> Auswertung mit **Spannungsstufen** kommt als eigener Vorgang.

#### Wenn das Rückstellen nicht bestätigt wird

```
  ACHTUNG: Ruecksetzen auf 21 °C nicht bestaetigt — diese Geraete stehen
  moeglicherweise noch auf 10 °C und heizen nicht: 042, 088
```

Diese Geräte einzeln nachfahren:

```bash
# SSH (Prod-Server, root)
docker exec <api-container> python -m heizung.scripts.pair_devices \
  inbound-test --devices 042,088 --no-valve-check \
  --user-email admin@hotel-sonnblick.at
```

`--no-valve-check` genügt hier, weil es nur um die Rückstellung geht.

---

### 10h.5 Open-Window-Rollout (28.09.)

**Einen Tag vor Montagebeginn.** Setzt die Fenstererkennung auf allen
Geräten, die sie können.

```bash
# SSH (Prod-Server, root)
docker exec <api-container> python -m heizung.scripts.activate_open_window_detection \
  --wait-secs 1200
```

> **Pfad-Änderung Sprint 17:** Der frühere Aufruf
> `python scripts/activate_open_window_detection.py` existiert nicht mehr.
> Alle vier Hotelier-Skripte laufen jetzt einheitlich über
> `python -m heizung.scripts.<name>`.

**Wichtig:** Das Skript beschickt Geräte **mit Zone** (`heating_zone_id IS
NOT NULL`). Vor der Montage sind die neuen Geräte noch im Pool — der Rollout
gehört deshalb **nach** die erste `assign`-Runde, oder er wird pro
Montagetag wiederholt. Für den 28.09. heißt das: er erreicht zunächst nur
die bereits zugeordneten Geräte. **Nach jeder Montagerunde wiederholen.**

**Erwartungswert:** genau die Anzahl aus dem Firmware-Inventar (§10h.4) wird
übersprungen — nicht „eines". Stand 2026-09-18 sind mindestens 103 und 104
darunter.

Geräte ohne Fenstererkennung **werden trotzdem montiert**. Sie regeln
normal; nur der Fenster-Trigger fehlt. Die betroffenen Zonen kommen in die
Liste in §10h.9, damit später niemand aus dem fehlenden Trigger ein
Engine-Problem konstruiert. Bevorzugt gehören solche Geräte in Zonen mit
geringem Fensterbezug — Bad statt Schlafzimmer.

---

### 10h.6 Montage und Zuordnung (ab 29.09.)

#### Reihenfolge am ersten Tag

Das Gateway steht im **3. Stock**. Montiert wird **von unten nach oben**,
damit der kritischste Funkfall zuerst gemessen wird:

| # | Zimmer | Etage | Zonen | Geräte |
|---|---|---|---|---|
| 1 | **54** | 0 | Schlafzimmer L · Schlafzimmer R · Bad | 006, 007, 008 |
| 2 | **102** | 1 | Schlafzimmer L · Schlafzimmer R · Bad | 011, 012, 013 |
| 3 | **207** | 2 | Schlafzimmer · Kinderzimmer · Bad | 049, 050, 051 |
| 4 | **310** | 3 | Schlafzimmer · Kinderzimmer · Bad | 088, 089, 090 |
| 5 | **406** | 4 | Schlafzimmer · Bad | 102, 103 |

**14 Geräte.** Zimmer 310 ist die **Referenz** — gleiches Geschoss wie das
Gateway.

> Beachten Sie die unterschiedlichen Zonennamen: 54 und 102 haben
> `Schlafzimmer L` / `Schlafzimmer R`, 207 und 310 dagegen `Schlafzimmer` /
> `Kinderzimmer`. In der Montage-CSV muss die Schreibweise exakt stimmen.

#### Die Reihenfolge je Gerät: montieren → prüfen → zuordnen

**Verbindlich. Der Eingangstest läuft, solange das Gerät noch im Pool ist —
also nach der Montage und vor `assign`.**

```
1. Vicki am Heizkörper montieren, einschalten
2. Eingangstest mit --require-motor        (Gerät ist noch Pool: heating_zone_id IS NULL)
3. erst dann assign                        (Gerät bekommt seine Zone)
```

**Warum in dieser Reihenfolge und nicht anders:**

Der Eingangstest fährt das Ventil absichtlich auf 28 °C und dann auf 10 °C.
Wäre das Gerät zu diesem Zeitpunkt schon einer Zone zugeordnet, würde die
Regel-Engine im selben Zeitraum ihre eigenen Sollwerte an dasselbe Gerät
schicken — zwei Quellen für einen Sollwert, widersprüchliche Befehle in der
ChirpStack-Queue, und ein Testergebnis, das nicht mehr dem Test gehört
(S4 Hardware-Schutz).

**Belegt, nicht angenommen:** Die Engine erreicht ein Pool-Gerät nicht. Die
Kette ist

- `backend/src/heizung/tasks/engine_tasks.py:442` —
  `devices = await _get_zone_devices(session, zone.id)`, aufgerufen in der
  Schleife über die Zonen eines Raums;
- `backend/src/heizung/tasks/engine_tasks.py:379` — `_get_zone_devices`
  delegiert an `get_active_devices_for_zone`;
- `backend/src/heizung/services/device_service.py:68` —
  `.where(Device.heating_zone_id == zone_id)`.

Ein Pool-Gerät hat `heating_zone_id IS NULL`. In SQL ist `NULL = <zahl>`
niemals wahr — das Gerät kann also in **keiner** Zonen-Abfrage auftauchen,
unabhängig davon, wie viele Zonen es gibt. Es gibt keinen zweiten Pfad: die
Engine liest Geräte ausschließlich über diese Funktion.

**Der Test nach `assign` wäre also nicht nur unsauber, sondern messbar
anders** — und der Fehler fiele als „Ventil bewegt sich nicht wie erwartet"
auf, an einem Gerät, das in Ordnung ist.

**Die Rückstellung deckt den Übergang ab:** Schritt 4 des Eingangstests
stellt auf 21 °C zurück (§10h.4). Das Gerät steht danach auf einem
vernünftigen Wert, bis die Engine es nach `assign` übernimmt — es gibt keine
Lücke, in der ein montiertes Gerät auf 10 °C hängt.

---

#### Abends: Zuordnung eintragen

```bash
# SSH (Prod-Server, root)
# Montage-CSV (OHNE Spalte app_key) vom Office-Laptop kopieren:
#   scp montage.csv root@157.90.17.150:/tmp/montage.csv

# Dann in den Container — Server-/tmp ist nicht Container-/tmp (§10h.3):
docker cp /tmp/montage.csv <api-container>:/tmp/montage.csv

docker exec <api-container> python -m heizung.scripts.pair_devices \
  assign /tmp/montage.csv --rooms 54,102,207,310,406 --dry-run
```

> An jedem Montage-Abend neu kopieren. Der Deploy-Timer kann den Container
> tagsüber ersetzt haben.

**Erwartung:**

```
Wuerde zuordnen: 14 Geraet(e)
  Nr 006    70b3d52dd30333de  ->  Zimmer 54 / Schlafzimmer L
  ...
Vorschau. Zum Schreiben denselben Aufruf ohne --dry-run wiederholen.
```

Dann scharf:

```bash
docker exec <api-container> python -m heizung.scripts.pair_devices \
  assign /tmp/montage.csv --rooms 54,102,207,310,406 \
  --user-email admin@hotel-sonnblick.at
```

> `--user-email` muss ein **aktives Konto mit der Rolle `admin`** sein, sonst bricht der Aufruf vor dem ersten Schreibvorgang ab und nennt den Grund. Die Adresse steht als Urheber im Audit (§10h.0.2).

**`--rooms` ist Pflicht.** Die CSV enthält alle 103 Zonen; ohne Filter würden
Geräte Zimmern zugeordnet, an denen noch niemand war. Die Zimmernummern sind
Ihre Bestätigung „diese habe ich heute montiert".

**Exit-Codes:**

| Code | Bedeutung |
|---|---|
| `0` | alles zugeordnet, alle Geräte melden sich als montiert |
| `1` | **Pre-Flight-Fehler — nichts geschrieben.** Alle Probleme stehen in einer Liste; einmal korrigieren, erneut laufen |
| `2` | zugeordnet, aber mindestens ein Gerät meldet sich nicht als montiert. **Kein Rollback** |

**Zu Exit-Code 2:** Die Zuordnung in der Datenbank ist richtig. Das Gerät hat
sich seit der Montage nur noch nicht gemeldet (Vicki-Periodik ~15 Minuten)
oder sitzt nicht richtig auf der Halterung. Am nächsten Morgen erneut prüfen
(§10h.7). Meldet es sich dann immer noch nicht, sitzt es nicht richtig.

**Danach aufräumen, beide Kopien:**

```bash
# SSH (Prod-Server, root)
rm -f /tmp/montage.csv
docker exec <api-container> rm -f /tmp/montage.csv
```

#### Wenn der Monteur zwei Geräte vertauscht hat

**`assign` verhindert keine Doppelbelegung einer Zone strukturell — das tut
nur sein Pre-Flight.** Die Datenbank erlaubt mehrere Geräte pro Zone
ausdrücklich (AE-51, Mehrfach-Vicki). Wer über die Oberfläche zuordnet,
kann eine Zone doppelt belegen, ohne dass etwas bremst.

Hat der Monteur getauscht und hängen zwei Geräte an einer Zone:

1. **Trennen** über die Oberfläche: Geräte-Liste → Gerät → Zone trennen.
   **Admin-Rolle nötig** (§10h.0.2).
2. `assign` erneut laufen lassen, mit korrigierter CSV.

Doppelbelegungen finden Sie mit Abfrage 4 in §10h.7.

---

### 10h.7 Tagesabschluss-Kontrolle

Abends nach dem `assign`-Lauf. Zeigt in einer Ausgabe: was heute zugeordnet
wurde, was noch offen ist, und ob eine Zone doppelt belegt ist.

```bash
# SSH (Prod-Server, root)
cd /opt/heizung-sonnblick/infra/deploy && . ./env-neu.sh && ENV_LESEN
docker compose -f docker-compose.prod.yml exec -T db \
  psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" <<'SQL'
\echo '=== 1. Heute zugeordnet ==='
SELECT r.number AS zimmer, z.name AS zone, d.label AS nummer, d.dev_eui,
       to_char(a.ts AT TIME ZONE 'Europe/Vienna', 'HH24:MI') AS uhrzeit,
       a.new_value ->> 'source' AS weg
  FROM business_audit a
  JOIN device       d ON d.id = a.target_id
  JOIN heating_zone z ON z.id = (a.new_value ->> 'heating_zone_id')::int
  JOIN room         r ON r.id = z.room_id
 WHERE a.action = 'DEVICE_ZONE_ASSIGNED' AND a.target_type = 'device'
   AND a.ts >= (current_date::timestamp AT TIME ZONE 'Europe/Vienna')
 ORDER BY r.number, z.name;

\echo ''
\echo '=== 2. Noch unbesetzte Zonen ==='
SELECT r.floor AS etage, r.number AS zimmer, z.name AS zone
  FROM heating_zone z
  JOIN room r ON r.id = z.room_id
  LEFT JOIN device d ON d.heating_zone_id = z.id AND d.retired_at IS NULL
 WHERE d.id IS NULL
 ORDER BY r.floor NULLS LAST, r.number, z.name;

\echo ''
\echo '=== 3. Zaehlwerk ==='
SELECT (SELECT count(*) FROM heating_zone) AS zonen_gesamt,
       (SELECT count(DISTINCT heating_zone_id) FROM device
         WHERE heating_zone_id IS NOT NULL AND retired_at IS NULL) AS zonen_belegt,
       (SELECT count(*) FROM heating_zone z
         WHERE NOT EXISTS (SELECT 1 FROM device d
                            WHERE d.heating_zone_id = z.id
                              AND d.retired_at IS NULL)) AS zonen_offen,
       (SELECT count(*) FROM device
         WHERE heating_zone_id IS NULL AND retired_at IS NULL) AS pool_frei;

\echo ''
\echo '=== 4. Doppelbelegungen (muss leer sein) ==='
SELECT r.number AS zimmer, z.name AS zone, count(*) AS geraete,
       string_agg(COALESCE(d.label, d.dev_eui), ', ' ORDER BY d.label) AS nummern
  FROM heating_zone z
  JOIN room   r ON r.id = z.room_id
  JOIN device d ON d.heating_zone_id = z.id AND d.retired_at IS NULL
 GROUP BY r.number, z.name
HAVING count(*) > 1
 ORDER BY r.number, z.name;
SQL
```

**So lesen Sie das:**

- **Block 1** ist das **Ist** des Tages. Vergleichen Sie es Zeile für Zeile
  mit dem **Soll** aus Ihrer Excel für die heute montierten Zimmer. Die
  Differenz ist das, was schiefgelaufen ist.
- **Block 2** ist die Liste der noch offenen Zonen. Am Ende der Montage muss
  sie leer sein — bis auf die Zonen der Nachrüstliste (§10h.9).
- **Block 3**: `zonen_belegt + zonen_offen` muss `zonen_gesamt` (103)
  ergeben. `pool_frei` zeigt die verbleibende Reserve — **am Anfang 1**.
- **Block 4 muss leer sein.** Ist sie es nicht, hat der Monteur getauscht:
  trennen und erneut zuordnen (§10h.6).

#### Direkt nach dem `assign`: die Spalte „Zone“ zeigt noch „Kein Gerät“

**Das ist richtig so und kein Fehler.** Bis zu **fünf Minuten** nach der
Zuordnung steht in der Geräteliste in der Spalte „Zone“ noch
„Kein Gerät“, obwohl die Spalte „Zuordnung“ daneben schon
das richtige Zimmer und die richtige Zone nennt.

Der Grund: die Spalte „Zuordnung“ liest die Zuordnung selbst, die mit
dem `assign` geschrieben ist. Die Spalte „Zone“ liest den
**Gesundheitszustand** der Zone, und den berechnet ein eigener Hintergrund-Lauf
alle fünf Minuten neu. Bis der das erste Mal nach der Zuordnung läuft,
steht dort noch das Ergebnis von vorher — und vorher hatte die Zone
tatsächlich kein Gerät.

**Die Steuerung ist davon nicht betroffen.** Sie nimmt die Geräte einer Zone
aus der Zuordnung, nicht aus diesem Feld.

Nach fünf Minuten die Seite neu laden. Steht dort dann immer noch
„Kein Gerät“, ist es ein Befund — diese Abfrage klärt ihn:

```bash
# SSH (Prod-Server, root)
cd /opt/heizung-sonnblick/infra/deploy && . ./env-neu.sh && ENV_LESEN
docker compose -f docker-compose.prod.yml exec -T db   psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c   "SELECT d.label AS nr, d.health_state AS geraet, z.health_state AS zone,
          r.number AS zimmer, z.name AS zone_name,
          to_char(max(s.time) AT TIME ZONE 'Europe/Vienna','DD.MM HH24:MI')
            AS letzter_uplink
     FROM device d
     JOIN heating_zone z ON z.id = d.heating_zone_id
     JOIN room r         ON r.id = z.room_id
     LEFT JOIN sensor_reading s ON s.device_id = d.id
    WHERE d.retired_at IS NULL
    GROUP BY d.label, d.health_state, z.health_state, r.number, z.name
    ORDER BY r.number, z.name;"
```

Steht `geraet` auf `silent`, obwohl `letzter_uplink` jünger als zwei Stunden
ist, hat der Hintergrund-Lauf nicht geschrieben — **dann ist es keine
Kosmetik mehr**, denn die Steuerung schickt nur an Geräte mit `healthy`.
Prüfen, ob der Lauf überhaupt läuft:

```bash
# SSH (Prod-Server, root)
docker compose -f /opt/heizung-sonnblick/infra/deploy/docker-compose.prod.yml   logs celery_worker --tail 200 | grep -c compute_health_state
```

Bei Fünf-Minuten-Takt müssen in 200 Zeilen mehrere Treffer stehen.

**Anlass:** Montage-Abend 02.10.2026. Alle zehn frisch zugeordneten Geräte
zeigten „Kein Gerät“; die Prüfung ergab, dass es genau dieses
Zeitfenster war. Die Frage hat einen Abend gekostet — deshalb steht sie
hier, bevor sie am nächsten Montagetag erneut aufkommt.

---

### 10h.8 Pilot-Gate (ab 02.10., ≥ 72 h nach der Pilotmontage)

Entscheidung über die Rest-Montage. Master-Beschreibung: **AE-70**.

**Alle vier Kriterien müssen erfüllt sein.**

#### a) Montage bestätigt

Alle 14 Pilotgeräte melden `attached_backplate=true`, keines ist auf
`health_state='silent'` gewechselt.

```bash
cd /opt/heizung-sonnblick/infra/deploy && . ./env-neu.sh && ENV_LESEN
docker compose -f docker-compose.prod.yml exec -T db \
  psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c \
"SELECT r.number AS zimmer, z.name AS zone, d.label AS nummer,
        d.health_state, s.attached_backplate, s.time AS letzter_uplink
   FROM device d
   JOIN heating_zone z ON z.id = d.heating_zone_id
   JOIN room r ON r.id = z.room_id
   LEFT JOIN LATERAL (SELECT * FROM sensor_reading sr
                       WHERE sr.device_id = d.id
                       ORDER BY sr.time DESC LIMIT 1) s ON true
  WHERE r.number IN ('54','102','207','310','406') AND d.retired_at IS NULL
  ORDER BY r.number, z.name;"
```

#### b) Regelung wirkt

In **mindestens zwei** Pilotzimmern eine Belegung von Hand setzen. Erwartet:
der Sollwert steigt, der Readback bestätigt ihn **innerhalb von zwei
Uplinks**, und nach Belegungsende senkt die Engine wieder ab. Belegung
anlegen: §10d.7.

#### c) Funk trägt — pro Geschoss

**Nicht als Gesamtwert auswerten.** Ein Mittelwert über fünf Zimmer versteckt
ein schlechtes Erdgeschoss hinter vier guten Etagen.

```bash
# Zeitfenster als Parameter: hier 24 Stunden.
cd /opt/heizung-sonnblick/infra/deploy && . ./env-neu.sh && ENV_LESEN
docker compose -f docker-compose.prod.yml exec -T db \
  psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -v fenster="'24 hours'" -c "
SELECT r.floor AS etage, r.number AS zimmer, z.name AS zone, d.label AS nummer,
       count(*)                                   AS frames,
       round(percentile_cont(0.5) WITHIN GROUP (ORDER BY s.rssi_dbm)::numeric, 0) AS rssi_median,
       round(percentile_cont(0.5) WITHIN GROUP (ORDER BY s.snr_db)::numeric, 1)   AS snr_median,
       max(s.fcnt) - min(s.fcnt) + 1              AS erwartet,
       round(100.0 * ((max(s.fcnt) - min(s.fcnt) + 1) - count(*))
             / NULLIF(max(s.fcnt) - min(s.fcnt) + 1, 0), 1) AS luecken_prozent
  FROM sensor_reading s
  JOIN device d ON d.id = s.device_id
  JOIN heating_zone z ON z.id = d.heating_zone_id
  JOIN room r ON r.id = z.room_id
 WHERE s.time >= now() - :fenster::interval
   AND d.retired_at IS NULL
   AND r.number IN ('54','102','207','310','406')
 GROUP BY r.floor, r.number, z.name, d.label
 ORDER BY r.floor, r.number, z.name;"
```

**Bewertung — Referenz ist Zimmer 310** (Gateway-Geschoss):

> **Go**, wenn `luecken_prozent` je Zone **≤ 10** ist **und** höchstens
> **doppelt so hoch** wie der Wert in 310.

**Messen Sie 310 zuerst.** Liegt es deutlich unter 5 %, ist die 10-%-Schranke
die bindende. Liegt 310 selbst darüber, ist das schon der Befund — dann
trägt das Netz auch im Gateway-Geschoss nicht, und die Entfernung ist nicht
die Ursache.

> **Herkunft der Schwelle:** Bei ~15 Minuten Periodik sind rund 96 Uplinks
> pro Tag zu erwarten. Gerät 101 zeigte Lücken von 1 bis 4 Stunden; vier
> Stunden sind 16 fehlende Frames, also rund 17 % eines Tages. Die Schwelle
> liegt bewusst darunter. Sie ist ein **Vorschlag aus Rechnung**, keine
> Messung — es gab bisher keinen Produktionsdatensatz dafür.

#### d) Keine Fehlauslösung

Kein `DEVICE_DETACHED`-Eintrag in den Pilotzimmern:

```bash
docker compose -f docker-compose.prod.yml exec -T db \
  psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c \
"SELECT r.number, e.time, e.reason, e.details ->> 'detached_devices' AS geraete
   FROM event_log e JOIN room r ON r.id = e.room_id
  WHERE e.layer = 'device_detached' AND e.reason = 'device_detached'
    AND e.time >= now() - interval '72 hours'
    AND r.number IN ('54','102','207','310','406')
  ORDER BY e.time DESC;"
```

**Erwartung: keine Zeile.**

#### Entscheidung

| Ergebnis | Konsequenz |
|---|---|
| Alle vier erfüllt | **Go** — Rest-Montage nach §10h.6, Zimmer für Zimmer |
| **Nur (c), und nur in unteren Geschossen** | **Kein Abbruch.** Die oberen Geschosse sind nachweislich versorgt und werden weiter montiert. Konsequenz ist ein **zweites Gateway** — Beschaffungsvorlauf einplanen |
| (a), (b) oder (d) verletzt | **Stopp.** Betterspace-Thermostate **pro Zimmer beschriftet** einlagern, Abo läuft bis Frühjahr 2027 weiter. Der Rückweg bleibt offen |

---

### 10h.9 Listen, die mitzuführen sind

Beide Listen leben **hier**, nicht in der Excel — sie beschreiben den
Ist-Zustand der Anlage, nicht die Planung.

#### Nachrüstliste — Zonen ohne Vicki

Zonen, deren Gerät im Eingangstest durchgefallen ist (FAIL) und an denen das
**Betterspace-Thermostat montiert bleibt**. Umbau nach der Nachlieferung
(3 Stück, ca. 30.10.).

| Zimmer | Zone | Grund | Betterspace montiert seit | Umgebaut am |
|---|---|---|---|---|
| _(leer — wird am 26.09. gefüllt)_ | | | | |

#### Zonen ohne Fenstererkennung

Geräte mit FW < 4.2 oder ohne FW-Antwort. Sie sind montiert und regeln
normal; nur der Open-Window-Trigger fehlt.

| Zimmer | Zone | Nummer | Firmware | Auflösung |
|---|---|---|---|---|
| _(leer — wird am 26.09. aus dem FW-Inventar gefüllt)_ | | | | |

> **Warum namentlich:** Ohne diese Liste sieht später jemand, dass in
> bestimmten Zonen nie ein Fenster-Trigger auslöst, und beginnt, einen
> Engine-Fehler zu suchen. Es ist keiner — das Gerät kann es schlicht nicht.
> Auflösung kommt mit B-9.11x.b-2 (0x06-Fallback für FW < 4.2).

---

### 10h.1a Zimmer-Seed im Detail (unveraendert aus Sprint 15)

**Pflicht VOR dem Pairing:** Die echten Zimmer + Zonen müssen in der DB
stehen, bevor Vickis Zonen zugeordnet werden. Das Skript
`heizung.scripts.seed_rooms` ersetzt die fiktiven Test-Zimmer durch die
echte Zimmerliste (**45 Zimmer / 103 Zonen**) aus `Zimmerliste_seed.csv`.

**Reiner Stammdaten-Seed** — kein device-Bezug, kein MQTT-Downlink, keine
Migration, kein Enum-Touch, keine neue Spalte (Weg A, Mapping auf das
Bestandsschema). Mapping:
`Zimmer_Kategorie → room.room_type_id` (RoomType Doppelzimmer/Suite),
`Room_Type → heating_zone.kind` (Schlafzimmer/Kinderzimmer → bedroom,
Badezimmer → bathroom), `Zone_Label → heating_zone.name`. PMS_Mapping wird
ignoriert (== Zimmernummer, kein Konsument).

Die CSV ist als **Package-Data** ins Image eingebettet
(`heizung/scripts/seed_data/Zimmerliste_seed.csv`) → **Lauf ohne scp**.
Ein optionaler Positionsparameter überschreibt den Pfad.

**Blockierende Vorstufe:** Hängt an einer bestehenden `heating_zone` ein
Device, **bricht `import` ab** (kein Wipe, keine Vicki-Orphans) und nennt
die betroffenen Devices. Wipe nur bei null Pairings — daher Zimmer-Seed
**vor** dem Pairing ausführen.

**Container-Name nicht hart annehmen** (Prod-Pattern `deploy-api-1`,
heizung-test ggf. anders — via `docker ps` prüfen):

```bash
# 1) Schema-Pre-Flight (kein Side-Effekt, keine DB):
docker exec <api-container> python -m heizung.scripts.seed_rooms validate

# 2) Trockenlauf (Wipe+Reseed, danach Rollback — zeigt Step-0 + Counts):
docker exec <api-container> python -m heizung.scripts.seed_rooms import --dry-run

# 3) Scharf (in EINER Transaktion: room+heating_zone löschen, neu anlegen):
docker exec <api-container> python -m heizung.scripts.seed_rooms import
```

**Schritt 0 (automatisch):** fehlt RoomType `Doppelzimmer`/`Suite`, legt
das Skript sie mit Default-Setpoints an (21/18/19 °C). Zonentyp-RoomTypes
(Schlafzimmer/Bad/Kind) werden **nicht** angelegt — das ist Absicht.

**Erwartetes Resultat:** `45 room + 103 heating_zone`, jedes Zimmer genau 1
`bathroom`-Zone, 9 Zonen `name="Kinderzimmer"` (alle `bedroom`) an den
Zimmern 107/115/207/215/302/303/306/310/401.

**Achtung Daten-Wipe:** `import` löscht **alle** `room` + `heating_zone`;
per FK-Cascade auch raumbezogene `occupancy`/`manual_override`/`event_log`/
room-scope-`rule_config`. Globale + Raumtyp-Configs (room_id NULL) bleiben.
Auf produktiven Daten nur bewusst und nach `--dry-run`-Sichtung.

---

## 10i. Lokale Test-DB starten (Sprint 12 T7-Hotfix)

Pflicht vor Push bei neuen DB-Tests (siehe CLAUDE.md §5.50). Patternfolgt
exakt der CI-Konfiguration aus `.github/workflows/backend-ci.yml`
(timescaledb-Image, Port-Mapping, User/Passwort/DB-Name) — damit lokal
und CI dieselben Schema-Constraints + Migration-Pfade sehen.

> Hinweis Numerierung: Brief der T7-Hotfix-Sektion bezog sich auf
> „§10e", aber §10e ist seit Sprint 9.11x.b durch
> Vicki-Konfiguration-via-Downlink belegt — und §10f/§10g/§10h
> ebenfalls. Erste freie Sektion ist §10i.

### 10i.1 Container starten (einmalig pro Session)

```bash
docker run -d --name heizung-test-db --rm \
  -e POSTGRES_USER=heizung \
  -e POSTGRES_PASSWORD=heizung_test \
  -e POSTGRES_DB=heizung_test \
  -p 5433:5432 \
  --tmpfs /var/lib/postgresql/data:rw,mode=0700,uid=70,gid=70 \
  timescale/timescaledb:latest-pg16 \
  -c timescaledb.enable_job_execution_logging=on
```

Port-Mapping `5433:5432` lokal — vermeidet Konflikt mit
`docker-compose.yml`-Dev-DB auf `5432`.

**Die Datenbank ist flüchtig, und das erzwingt jetzt der Befehl**
(Entscheidung des Betreibers vom 06.12.2026). `--tmpfs` legt das
Datenverzeichnis in den Arbeitsspeicher: kein Volumen, nichts auf der
Platte, bei jedem Start eine frische Datenbank mit frischen Migrationen.
Geprüft am 06.12.2026 — `docker inspect` meldet `AutoRemove=true`, **null**
Volumen und keine Restart-Policy.

`mode=0700,uid=70,gid=70` ist keine Zierde. Ein tmpfs steht
standardmäßig auf `1777`, und `initdb` verweigert ein Datenverzeichnis,
auf das Gruppe oder Welt zugreifen darf. `postgres` ist in diesem
Alpine-Image **uid 70** — gemessen, nicht die 999 der Debian-Images.

`-c timescaledb.enable_job_execution_logging=on` schaltet das Protokoll
der Hintergrund-Aufträge ein. In der Vorgabe (`off`) hinterlässt ein
**erfolgreicher** Auftrag keine Zeile in
`_timescaledb_internal.bgw_job_stat_history` — deshalb ließ sich der
flüchtige Testlauf vom 06.12.2026 nur rekonstruieren und nicht belegen
(`docs/status/2026-12-06-fluechtiger-test-verdichten.md`). Geprüft:
`SHOW timescaledb.enable_job_execution_logging` → `on`, Quelle
`command line`.

**Warum der Befehl so ausdrücklich ist.** Bis zum 06.12.2026 stand hier
nur „Volumen ist nicht gemountet, DB ist nicht-persistent" — und der
Container, der wirklich lief, war vom **14.10.2026**, ohne `--rm`, mit
`restart: unless-stopped` und einem Volumen: 53 Tage alte Daten, während
drei Zeilen darüber von einer frischen Datenbank die Rede war. Genau
darin lagen die beiden Vorbedingungen des flüchtigen Laufs — leere alte
Chunks und ein fälliger Verdichtungs-Auftrag. Eine Eigenschaft, die der
Befehl **erzwingt**, hält; eine, die er nur beschreibt, hält so lange,
bis jemand anders startet (Paragraph 5.77).

### 10i.2 Container bereit verifizieren

```bash
for i in $(seq 1 40); do
  docker exec heizung-test-db psql -U heizung -d heizung_test -At -c "SELECT 1" \
    >/dev/null 2>&1 && { echo "bereit nach ${i}s"; break; }
  sleep 1
done
```

Erwartung: `bereit nach 1s` (mit tmpfs; mit Volumen etwas länger).

**Nicht `pg_isready`** (korrigiert am 06.12.2026). Der Einstiegspunkt des
Images fährt beim ersten Start einen **vorläufigen** Server hoch, legt
Benutzer und Datenbank an und fährt ihn wieder herunter. `pg_isready`
antwortet diesem vorläufigen Server mit `accepting connections` — und die
nächste Abfrage bekommt dann `FATAL: the database system is shutting
down`. Am 06.12.2026 genau so passiert. Eine echte Abfrage in einer
Schleife wartet auf den Server, der bleibt.

### 10i.3 Tests gegen Container laufen (Backend-Dir)

Linux/Mac/Git-Bash:

```bash
cd backend
export TEST_DATABASE_URL=postgresql+asyncpg://heizung:heizung_test@localhost:5433/heizung_test
export DATABASE_URL=$TEST_DATABASE_URL
export ENVIRONMENT=test
export ALLOW_DEFAULT_SECRETS=1
.venv/Scripts/pytest -q
```

PowerShell (Windows):

```powershell
cd backend
$env:TEST_DATABASE_URL = "postgresql+asyncpg://heizung:heizung_test@localhost:5433/heizung_test"
$env:DATABASE_URL = $env:TEST_DATABASE_URL
$env:ENVIRONMENT = "test"
$env:ALLOW_DEFAULT_SECRETS = "1"
.venv\Scripts\pytest -q
```

Beim ersten Aufruf migriert `conftest._ensure_test_admin` automatisch
auf `head` (alembic upgrade) und legt einen Test-Admin-User an.
Idempotent — folgende Test-Runs ueberspringen das.

Erwartete Test-Counts mit gestartetem Container (Stand Sprint 12 T7):
- ohne Container:  ~189 passed, ~197 skipped (DB-Tests skip)
- mit Container:   ~370-390 passed, ~10-20 skipped (nur reine
  PMS-Stubs / Test-API-Skip-Faelle bleiben skipped)

### 10i.4 Container stoppen (nach Session)

```bash
docker stop heizung-test-db
```

Container hat `--rm`-Flag, wird beim Stop automatisch entfernt.
Daten sind nicht-persistent — Re-Start liefert frische DB.

### 10i.5 Troubleshooting

- **Port 5433 belegt**: anderer Container/Service nutzt 5433. Entweder
  diesen Container auf anderen Port mappen
  (`-p 5434:5432` und `TEST_DATABASE_URL` entsprechend), oder den
  bestehenden Belegungs-Prozess identifizieren
  (`netstat -an | grep 5433` / `ss -tlnp | grep 5433`).
- **`asyncpg.exceptions.InvalidCatalogNameError: database "heizung_test"
  does not exist`**: Container wurde mit anderen ENV-Vars gestartet —
  `docker stop heizung-test-db && docker run …` erneut mit korrekten
  Env-Vars.
- **Test-Failures nach Code-Push, lokal grun**: nicht alle Tests
  gegen Container gefahren — vor Push die Test-Counts mit/ohne
  Container vergleichen (siehe §10i.3).

---

## 10j. Vicki-Tausch via API (Sprint 13b.1, AE-57)

Operative Anleitung fuer den Hardware-Tausch eines defekten Vickis
gegen einen Reserve-Pool-Vicki. Drei API-Endpoints unter
`/api/v1/devices/...`, alle `require_admin` fuer Mutationen und
`require_user` fuer den Pool-Read.

**Voraussetzungen:**

- Defekter Vicki ist im System bekannt (eingebucht, in Zone, evtl.
  bereits silent/inactive). Wir nennen ihn ``OLD_ID``.
- Reserve-Vicki ist im Pool (``heating_zone_id IS NULL``,
  ``retired_at IS NULL``). Pre-Pairing im Hotel-Office wurde
  durchlaufen (Sprint 13a, heute §10h.3). Wir nennen ihn ``POOL_ID``.
- Admin-Cookie im Browser oder als ``-b ...``-Header in curl.

### 10j.1 Pool-Liste anzeigen

```bash
curl -s -b "${COOKIE}" https://heizung.hoteltec.at/api/v1/devices/pool
```

Liefert die aktiven Reserve-Vickis sortiert ``created_at DESC``
(neueste zuerst). Wenn die Liste leer ist: Hotelier muss zuerst
einen Pool-Vicki anlegen (§10h.3 Pool-Import).

### 10j.2 Tausch alt -> Pool-Vicki

```bash
curl -s -X POST \
  -H 'Content-Type: application/json' \
  -b "${COOKIE}" \
  -d '{"new_pool_device_id": ${POOL_ID}}' \
  https://heizung.hoteltec.at/api/v1/devices/${OLD_ID}/replace/from-pool
```

Atomarer Pool-Reassign-Tausch:

- ``OLD`` bekommt ``retired_at=NOW``, ``retired_reason='replaced_by_pool'``,
  ``replaced_by_device_id=POOL_ID``, ``heating_zone_id=NULL``.
- ``POOL`` uebernimmt die Zone des alten Vickis.
- ``DEVICE_REPLACED``-BusinessAudit-Row in derselben Transaktion
  (target_id=OLD_ID).
- Engine-Tick auf der Zone-Room triggert automatisch nach Commit
  (Pattern HF-9.13a-2) — Layer 4 + Engine-Decision-Panel zeigen den
  neuen Stand innerhalb 5-10 Sek.

**Status-Codes:**

- 200 — Tausch ok, Response-Body ist der retired ``OLD``-Device-Row.
- 404 — ``OLD_ID`` oder ``POOL_ID`` existiert nicht.
- 409 — ``OLD`` bereits retired, ``OLD`` ohne Zone (Pool-zu-Pool
  Tausch nicht erlaubt), ``POOL`` nicht im Pool, Selbst-Tausch.
- 401 — fehlende/falsche Auth.

**Race-Schutz:** Bei zwei parallelen Tausch-Versuchen auf
denselben ``POOL_ID`` (zwei Hotelier-Sessions gleichzeitig) gewinnt
einer mit 200, der zweite bekommt 409 mit ``UPDATE-Rowcount=0``-
Detail. Postgres-Default-Isolation READ COMMITTED reicht — der
``UPDATE``-WHERE-Block ist die Wachposten-Stelle.

### 10j.3 Stilllegung ohne Ersatz

```bash
curl -s -X POST \
  -H 'Content-Type: application/json' \
  -b "${COOKIE}" \
  -d '{"reason": "battery_dead"}' \
  https://heizung.hoteltec.at/api/v1/devices/${OLD_ID}/retire
```

Setzt ``retired_at`` + ``retired_reason``. ``heating_zone_id``
BLEIBT (Historie-Anker fuer sensor_reading-FK, AE-57 Konsequenz).
``DEVICE_RETIRED``-BusinessAudit + Engine-Tick analog.

### 10j.4 Audit-Trail verifizieren

```bash
docker exec deploy-db-1 psql -U heizung -d heizung -c "
SELECT id, action, target_id, created_at,
       (new_value->>'new_device_id')::int AS new_dev,
       new_value->>'reason' AS reason
FROM business_audit
WHERE action IN ('DEVICE_REPLACED','DEVICE_RETIRED')
ORDER BY created_at DESC
LIMIT 10;
"
```

### 10j.5 Backup vor Tausch (Pre-Production)

Vor groesseren Tausch-Aktionen (z.B. >1 Vicki gleichzeitig) ein
data-only Backup von ``device`` + ``business_audit`` anlegen:

```bash
# SSH (heizung-test/main, root)
TS=$(date -u +%Y%m%d-%H%M%S)
mkdir -p /opt/heizung-sonnblick/backups
docker exec deploy-db-1 pg_dump -U heizung -d heizung \
    -t device --data-only \
    > /opt/heizung-sonnblick/backups/sprint13b1-device-${TS}.sql
docker exec deploy-db-1 pg_dump -U heizung -d heizung \
    -t business_audit --data-only \
    > /opt/heizung-sonnblick/backups/sprint13b1-audit-${TS}.sql
```

**Achtung pg_dump-Warnung:** ``device`` hat eine zirkulaere
self-referenzielle FK (``fk_device_replaced_by`` zeigt auf
``device.id``). ``pg_dump --data-only`` warnt darum mit
``WARNING: there are circular foreign-key constraints on this
table``. Das ist OK — das Backup ist trotzdem konsistent.

**Restore-Verfahren** falls Rollback noetig:

```bash
# Option A (empfohlen): psql mit deferrable FKs aus -- Restore
# in einer Transaktion mit ALTER CONSTRAINT DEFERRED.
docker exec -i deploy-db-1 psql -U heizung -d heizung <<'SQL'
BEGIN;
SET CONSTRAINTS ALL DEFERRED;
\COPY device FROM '/opt/heizung-sonnblick/backups/sprint13b1-device-<TS>.sql';
COMMIT;
SQL

# Option B: pg_restore mit --disable-triggers (umgeht FK-Checks
# fuer den Restore, FKs sind danach wieder aktiv).
docker exec -i deploy-db-1 pg_restore --disable-triggers \
    -U heizung -d heizung \
    < /opt/heizung-sonnblick/backups/sprint13b1-device-<TS>.sql

# Option C (sicherste): vollen Schema+Data-Dump zurueckspielen.
# Voraussetzung: keine konkurrierenden Schreiber.
```

Wenn Backup nur als Forensik-Reserve liegen soll und nicht
restored wird: pg_dump-Warnung folgenlos.

### 10j.6 Frontend-Dialog (Sprint 13b.2, 2026-05-24)

Hotelier-Workflow auf `/zimmer/{id}` Geraete-Tab — kein CLI noetig
fuer Tausch im laufenden Betrieb.

**Vicki tauschen (defektes/leeres Geraet gegen Reserve aus dem
Lager):**

1. Hotelier oeffnet `/zimmer/{id}`, klickt Tab "Geraete".
2. Neben dem defekten Vicki: Klick auf `swap_horiz Tauschen`.
3. Dialog "Thermostat tauschen" oeffnet. Pool-Dropdown zeigt alle
   Reserve-Vickis aus dem Lager (Label oder DevEUI). DevEUI als
   Hover-Tooltip.
4. Reserve waehlen, "Tauschen" klicken.
5. Toast oben-rechts: "Thermostat getauscht — Engine uebernimmt in
   ≤ 60 s." Geraete-Liste refetcht automatisch; alter Vicki
   verschwindet (Backend-Default-Filter blendet `retired_at !=
   NULL` aus), neuer Vicki erscheint mit derselben Zone.
6. Engine-Tick laeuft in 5-6 Sek nach API-Call (Pattern HF-9.13a-2,
   Worker-Pickup-Latenz, B-9.13a-hf2-2). Layer 4 sieht den neuen
   Vicki sofort.

**Vicki stilllegen (ohne Ersatz, z.B. Zone wird aus Betrieb
genommen oder Vicki wird zur Reparatur eingeschickt):**

1. Klick `power_off Stilllegen` neben dem Vicki.
2. Dialog "Thermostat stilllegen". Bei letztem aktiven Vicki der
   Zone: Warning-Box "Heizung in dieser Zone wird nach Stilllegung
   inaktiv, bis ein neuer Thermostat zugewiesen wird."
3. Grund waehlen: Defekt / Batterie leer / Verlust / Wartung.
4. "Stilllegen" klicken (Destruktiv-Variante in rot).
5. Toast: "Thermostat stillgelegt." Vicki verschwindet aus der
   Liste; Stilllegung dauerhaft (kein Re-Activate-Pfad, neuer
   Vicki via Pre-Pairing-Skript §10h einbringen + Tausch §10j.2
   gegen den retired Row).

**Pool-Race-Verhalten:** Wenn zwei Hotelier-Sessions parallel
denselben Reserve-Vicki waehlen, gewinnt der schnellere; der
zweite sieht Toast "Reserve bereits vergeben. Bitte Auswahl erneut
treffen." und der Dropdown laedt sofort neu (jetzt ohne den
vergebenen Eintrag). Backend-Race-Schutz via UPDATE-WHERE-Clause
(CLAUDE.md §5.60).

**CLI-Pfad (§10h.3) bleibt fuer Operator:** Pool-Refill nach
Defekten (Mass-Import neuer Vickis via CSV), Forensik-Lookup
(`list-pool`-Subcommand), Bulk-Eingangstest neuer Vickis.
Frontend-Tausch + CLI-Bulk-Import komplementaer.

---

## 10k. Sofort room.status-Sync (Sprint 15g, AE-68)

**Zweck:** Zimmer, die auf einem falschen `room.status` haengen, einmalig
auf den korrekten Stand ziehen — z.B. Anreisen, die als RESERVED stehen,
weil vor dem Beat-Task-Deploy kein periodischer Sweep lief. Im Normalbetrieb
haelt der celery_beat-Task `heizung.sync_room_statuses` (alle 60 s) denselben
Stand; diese Prozedur ist der manuelle Anstoss.

**Was es tut:** ruft `occupancy_service.sync_active_rooms` einmal — leitet
`room.status` aller Raeume mit anstehendem Belegungs-Uebergang aus den
aktiven Belegungen ab (uhrzeitgenau, `check_in`/`check_out` sind
UTC-Timestamps mit den Import-Defaults 14:00/11:00 lokal). CLEANING/BLOCKED
bleiben unangetastet (Schutzklausel in `sync_room_status`). Back-to-back-Gap
(11:00–14:00) ist bewusst RESERVED (AE-68).

**Befehl** (Prod = heizung-test, Container-Name nicht hart annehmen,
Prod-Pattern `deploy-api-1`):

```bash
# SSH (Prod-Server, root), im Deploy-Verzeichnis
docker compose -f infra/deploy/docker-compose.prod.yml exec -T api \
  python -m heizung.scripts.sync_room_statuses
```

**Erwartete Ausgabe:**

```
[OK] room.status-Sync: <N> aktive Raeume synchronisiert (now=<UTC-ISO>).
```

**Verifikation:** im Frontend (Zimmer-Liste / Dashboard) zeigen laufende
Aufenthalte „Belegt", abgereiste „Frei", kuenftige „Reserviert". Danach
haelt der Beat-Task den Stand ueber die 14:00-/11:00-Uebergaenge.

**Idempotent:** mehrfaches Ausfuehren ist unschaedlich — Schreib-Side-Effect
nur bei echtem Status-Wechsel, kein doppelter Audit-Eintrag.

---

## 10l. Dead-Man-Checks (Sprint 18)

Drei Vorgänge laufen unbeaufsichtigt und fallen still aus, wenn etwas
klemmt: der Engine-Takt, der Deploy und das Backup. Ein externer Monitor
(healthchecks.io) erwartet von jedem einen regelmäßigen Ping. **Bleibt der
Ping aus, meldet sich der Monitor** — unabhängig davon, ob Beat, Worker,
systemd-Timer, Skript oder Netzwerk der Grund war.

Das ist Absicht und der Kern von CLAUDE.md §5.76: überwacht wird die
**Wirkung**, nicht die Mechanik. Eine Prüfung „läuft der Timer?" hätte am
19.09. grün gemeldet, obwohl drei Fehler ineinandergriffen.

### Was wo eingestellt ist

| Check | Periode | Karenzzeit | Gepingt von |
|---|---|---|---|
| engine | 5 min | 15 min | `evaluate_due_rooms`, gedrosselt auf einen Ping je 5 Min |
| deploy | 5 min | 20 min | `deploy-pull.sh`, am Ende des Erfolgspfads |
| backup | 1 Tag | 6 h | `backup.sh`, **nur** bei lokalem Dump **und** Off-Site-Push |

Die drei URLs stehen in `infra/deploy/.env` als `HEALTHCHECK_ENGINE_URL`,
`HEALTHCHECK_DEPLOY_URL`, `HEALTHCHECK_BACKUP_URL`. **Leer = Check aus.**
Sie gehören nicht ins Repo: wer die URL kennt, kann den Monitor grün halten
und damit genau den Ausfall verdecken, den er melden soll.

### Was eine Meldung bedeutet — und was zu tun ist

| Meldung | Bedeutung | Erster Handgriff |
|---|---|---|
| **engine** | Seit über 15 Minuten kein Beat-Tick. Die Heizung regelt **nicht** mehr nach — sie hält den letzten Sollwert. | `docker compose -f docker-compose.prod.yml ps celery_beat celery_worker redis`. **Ab 30.09.2026 ist der Status von `celery_beat` aussagekräftig:** `unhealthy` heißt dort jetzt, dass Beat seit über zehn Minuten nichts geschrieben hat — das ist dann die Ursache und nicht mehr zu ignorieren. Bis dahin war dieses `unhealthy` dauerhaft und akzeptiert (§5.32); wer eine ältere Fassung dieses Handgriffs im Kopf hat, liest hier neu. |
| **deploy** | Seit über 20 Minuten kein erfolgreicher Deploy-Lauf. Neuer Code kommt nicht auf den Server; die Steuerung läuft unverändert weiter. | `journalctl -u heizung-deploy-pull -n 30 --no-pager`. Häufigste Ursachen: abgelaufener ghcr-Login, `safe.directory` (§5.7), lokale Änderungen am Working-Tree. |
| **backup** | Seit über 30 Stunden kein vollständiges Backup. Kein akutes Betriebsproblem — aber ab jetzt ist ein Datenverlust nicht mehr abgedeckt. | `journalctl -u heizung-backup -n 30 --no-pager` und `tail -40 /var/log/heizung-backup.log`. Steht dort `OFFSITE_PUSH_FAILED`, ist das lokale Backup in Ordnung und nur die Spiegelung hängt. |

### Eine Besonderheit beim Deploy-Check (Sprint 20a)

Läuft ein Batch-Eingangstest, überspringt der Deploy-Timer seinen Lauf
(§10p) — und **pingt trotzdem**, mit `skipped: inbound_test lock (TTL bis …)`
als Text. Sonst schlüge der Monitor bei jedem Montage-Lauf nach 20 Minuten
an, und ein Melder mit regelmäßigen Falsch-Alarmen meldet nach einer Woche
nichts mehr.

Im Monitor steht der Grund also mit. Wer dort mehrfach hintereinander
`skipped: inbound_test lock` sieht, **ohne** dass jemand testet, sieht auf
dem Server nach: die Sperre hat eine TTL und kann nicht hängen bleiben, aber
ein von Hand geschriebener Key ohne Ablauf könnte es (§10p, letzter
Abschnitt).

### Eine Besonderheit beim Backup-Check

Gepingt wird **nur**, wenn der lokale Dump *und* der Off-Site-Push
erfolgreich waren. Das ist strenger als der Exit-Code des Skripts: ein
fehlgeschlagener Push lässt den Lauf mit `exit 0` enden (Off-Site ist
fail-soft), erzeugt aber keinen Ping.

Begründung: eine Sicherung, die nur auf demselben Server liegt, hilft
gegen den Ausfall genau dieses Servers nicht — und der ist der Grund,
warum es überhaupt ein Backup gibt.

**Folge, die man kennen muss:** auf einem Server ohne konfigurierten
Off-Site-Push (`BACKUP_OFFSITE_TARGET` leer) wird nie gepingt, der Monitor
schlägt also täglich Alarm. Wer einen zweiten Server ohne Off-Site
aufsetzt, lässt dort `HEALTHCHECK_BACKUP_URL` leer.

### Was der Engine-Check NICHT leistet

Der Ping belegt, dass **Beat und Worker die Kette durchlaufen**: der Beat
hat getaktet, der Task lief bis zum Ende, die Datenbank war erreichbar.

Er belegt **nicht**, dass die Auswertung je Zimmer korrekt war. Nach AE-54
ist jede Raum-Evaluation einzeln gekapselt — ein Lauf, in dem *jede*
Zimmer-Evaluation scheitert, kommt trotzdem bis zum Ping und meldet grün.

Wer das abdecken will, braucht einen Alarm auf die **Fehlerquote**, nicht
auf den Takt. Das ist bewusst nicht Teil von Sprint 18: es verlangt eine
Entscheidung darüber, ab welcher Quote ein Alarm gerechtfertigt ist, und
die lässt sich erst nach ein paar Wochen Heizbetrieb mit echten Zahlen
treffen.

### Prüfen, ob die Pings wirklich abgehen

**SSH (heizung-test, root):**

```bash
grep -c "Dead-Man-Ping deploy: ok" /var/log/heizung-deploy-pull.log 2>/dev/null; journalctl -u heizung-deploy-pull -n 20 --no-pager | grep -i "dead-man"; docker compose -f /opt/heizung-sonnblick/infra/deploy/docker-compose.prod.yml logs celery_beat --tail 200 2>&1 | grep -ci "engine_healthcheck_ping_fehlgeschlagen"
```

Erwartung: Deploy-Pings im Log, und **null** fehlgeschlagene Engine-Pings.
Der Engine-Ping schreibt im Erfolgsfall nichts — nur Fehlschläge werden
protokolliert, sonst stünde alle fünf Minuten eine Zeile ohne Aussage im
Log.

---


## 10m. Alarm-Mails einrichten und prüfen (Sprint 18)

Bis Sprint 18 hat dieses System **nie** eine Mail verschickt. Alarme
standen im Container-Log, wo sie niemand liest. Ab jetzt gehen Alarme
an die Adresse, die in der Oberfläche unter *Einstellungen /
Hotel* als **E-Mail für Warnungen** eingetragen ist.

> **Abschlussbedingung Sprint 18 — verbindlich, keine Empfehlung.**
> Der Sprint gilt erst als abgeschlossen, wenn auf heizung-test
> a) die SMTP-Werte in der `.env` gesetzt sind und
> b) `send_test_mail` erfolgreich gelaufen ist und die Nachricht im
>    Postfach angekommen ist.
>
> Bis dahin ist der Alarmweg gebaut, aber nicht in Betrieb: jeder Alarm
> scheitert still. Ein Alarmweg, von dem man nur annimmt, dass er
> funktioniert, ist schlechter als gar keiner — er erzeugt die
> Zuversicht, gewarnt zu werden.

### Schritt 1: Zugangsdaten in die .env

Die Zugangsdaten kommen aus der Umgebung, **nie** aus der Datenbank. Der
Empfänger dagegen steht in der Oberfläche — er ist eine Hotelier-
Einstellung, keine Serverkonfiguration.

**SSH (heizung-test, root):**

```bash
nano /opt/heizung-sonnblick/infra/deploy/.env
```

Einzutragen:

```
SMTP_ENABLED=true
SMTP_HOST=<mailserver des hotel-kontos>
SMTP_PORT=587
SMTP_SECURITY=starttls
SMTP_USER=<das hotel-mailkonto>
SMTP_PASSWORD=<passwort dieses kontos>
SMTP_FROM=
```

`SMTP_FROM` leer lassen: dann wird `SMTP_USER` als Absender verwendet.
Die meisten Anbieter verlangen ohnehin, dass Absender und angemeldetes
Konto übereinstimmen, und weisen eine abweichende Absenderadresse ab.

**Zu `SMTP_SECURITY`:** `starttls` auf Port 587 ist der Normalfall und die
Vorgabe. `ssl` gehört zu Port 465 (verschlüsselt ab dem ersten Byte).
`none` ist nur für einen Relay im selben Netz vertretbar — über das
Internet gingen Passwort und Inhalt offen.

Danach die Container neu starten, damit sie die neuen Werte lesen:

```bash
cd /opt/heizung-sonnblick/infra/deploy && docker compose -f docker-compose.prod.yml up -d api celery_worker celery_beat
```

### Schritt 2: Verbindung testen

**SSH (heizung-test, root):**

```bash
docker exec deploy-api-1 python -m heizung.scripts.send_test_mail
```

Ohne Argument geht die Nachricht an die in der Oberfläche hinterlegte
Alarm-Adresse — genau die soll ja geprüft werden. Mit `--to adresse@…`
an eine andere.

**Erwartete Ausgabe:**

```
Konfiguration:
  Versand aktiv : ja
  Server        : mail.example.com:587
  Sicherheit    : starttls
  Benutzer      : alarm@example.com
  Passwort      : gesetzt
  Absender      : alarm@example.com
  Zeitlimit     : 20 s

Sende an chef@hotel-sonnblick.at (aus den Einstellungen) ...
[OK] Nachricht an chef@hotel-sonnblick.at uebergeben.

Der Server hat die Nachricht angenommen. Das ist noch keine Zustellgarantie —
bitte im Postfach nachsehen, auch im Spam-Ordner.
```

Das Passwort wird **nie** ausgegeben, nur „gesetzt" oder „NICHT gesetzt".
Exit-Code 0 bei Erfolg, 1 sonst. Der Befehl ist beliebig oft
wiederholbar: er löst keinen Alarm aus und berührt die
Wiederholungsbremse nicht.

**Der Test ist erst bestanden, wenn die Nachricht im Postfach liegt.**
„Der Server hat angenommen" heißt nur, dass die Übergabe geklappt hat —
danach kann die Mail immer noch im Spam landen oder verworfen werden.

### Schritt 3: Die drei häufigsten Fehlermeldungen

**1. `[FEHLER] SMTPAuthenticationError: 535 5.7.8 Username and Password not accepted`**

Benutzername oder Passwort stimmen nicht — oder der Anbieter verlangt für
Programmzugriffe ein eigenes Kennwort. Bei Google-Konten mit
Zwei-Faktor-Anmeldung ist das der Regelfall: das normale Passwort wird
abgelehnt, es braucht ein App-Passwort. Auch prüfen, ob `SMTP_USER` die
vollständige Adresse ist und nicht nur der Teil vor dem `@`.

Kein Netzwerkproblem: der Server war erreichbar und hat geantwortet.

**2. `[FEHLER] OSError: [Errno 111] Connection refused` — oder der Befehl hängt bis zum Zeitlimit**

Niemand horcht auf dieser Adresse und diesem Port. Fast immer eine falsche
Kombination aus Port und `SMTP_SECURITY`: **587 gehört zu `starttls`, 465
zu `ssl`.** Wer `ssl` auf 587 einstellt, wartet auf einen
TLS-Aushandlungsversuch, der nie kommt, und läuft ins Zeitlimit.

Zweite Möglichkeit: die ausgehende Verbindung ist blockiert. Prüfen mit

```bash
docker exec deploy-api-1 python -c "import socket;socket.create_connection(('mail.example.com',587),10);print('erreichbar')"
```

**3. `[FEHLER] SMTPSenderRefused` oder `SMTPRecipientsRefused`**

Die Anmeldung hat geklappt, der Server nimmt aber diesen Absender oder
Empfänger nicht an. Beim Absender: `SMTP_FROM` leeren, damit `SMTP_USER`
verwendet wird. Beim Empfänger: die Adresse in der Oberfläche auf Tippfehler
prüfen.

Ein Sonderfall, der wie ein Fehler aussieht, aber keiner ist:
`[FEHLER] SMTP ist nicht aktiviert (SMTP_ENABLED).` Dann fehlt
`SMTP_ENABLED=true` oder die Container wurden nach der Änderung nicht neu
gestartet.

### Schritt 4: Im laufenden Betrieb — wo man den Zustand sieht

Unter *Einstellungen / Hotel*, direkt unter der Alarm-Adresse, steht eine
Zeile zum Versand:

| Anzeige | Bedeutung |
|---|---|
| „Versand: noch nicht versucht" | Es gab seit der Inbetriebnahme keinen Anlass — oder die Einrichtung steht noch aus. |
| „Versand zuletzt erfolgreich am …" | Der Weg funktioniert. |
| „Versand fehlgeschlagen am … · Zuletzt erfolgreich: …" | Der Grund steht in derselben Zeile. Das Datum daneben sagt, seit wann. |

Diese Zeile ist der Grund, warum `send_test_mail` seinen Versuch mit
festhält: nach einem erfolgreichen Test steht dort sofort das Ergebnis,
und nicht weiter „noch nicht versucht".

Steht dort ein Fehler, **ohne** dass jemand etwas geändert hat, ist meist
das Passwort des Mailkontos abgelaufen oder das Konto gesperrt.

### Welche Alarme es gibt

| Alarm | Auslöser | Frühestens wieder |
|---|---|---|
| **Thermostat meldet sich nicht** | Ein Gerät ist über `HEALTH_DEGRADED_MAX_AGE_H` stumm — **Vorgabe 3 h**, nicht 24. Das sind dieselben 180 Minuten wie bei den beiden anderen Ausfall-Meldungen; diese Zeile hat sich am 28.11.2026 **nicht** geändert. Mehrere im selben Takt → eine Sammelmail. **Seit 27.11.2026 unterdrückt**, wenn die Zone des Geräts gerade eine laufende Episode „Zone ohne Fühlerwert" hat: dort stehen Gerät und letzter Kontakt schon im Text. | nach 6 h je Gerät |
| **Keine Belegungsliste** | Bis zur erwarteten Uhrzeit ist keine Liste eingetroffen. Die Uhrzeit steht in der Oberfläche unter *Einstellungen / API & Webhooks* (Vorgabe **12:00 Ortszeit**) und ist dort änderbar. | am nächsten Tag |
| **Funkqualität gefallen** | Der hausweite SNR-Mittelwert der letzten zwei Stunden liegt mehr als 2,0 dB unter dem Mittel der Vorwoche. Siehe unten. | nach 24 h |
| **Keine Messwerte** | Seit `TOTALAUSFALL_MIN` (Vorgabe **180 min**, bis 28.11.2026: 15) kommt hausweit **keine einzige** Meldung an. Die Kachel „Funk-Empfang" wird unverändert nach 15 min rot — sie zeigt, sie weckt nicht. Dazu eine **Entwarnung**, wenn sie zurückkommen. Siehe unten. | nach 2 h |
| **Relais wird warm** | Die **drei** jüngsten Gehäusetemperaturen eines Relais liegen alle auf oder über `RELAY_GEHAEUSETEMPERATUR_MAIL` (Vorgabe **50**). Dazu eine **Entwarnung**, wenn drei Meldungen unter 45 liegen. **Nicht** zu verwechseln mit `RELAY_GEHAEUSETEMPERATUR_ALARM` (40) — die färbt nur die Karte. Siehe §10aj Schritt d. | **gar nicht** — einmal je Ereignis |
| **Relais hat sich abgeschaltet** | Der Schutz des Geräts (Überhitzung, Überspannung, Überstrom, Überlast) hat ausgelöst und die Steuerung das Relais gesperrt. **Der Bereich heizt nicht mehr**, bis ein Administrator die Sperre aufhebt. Siehe §10aj Schritt d. | **gar nicht** — einmal je Auslösung |
| **Zone ohne Fühlerwert** | Eine Zone, in der ein Relais **in Betrieb** hängt, hat keinen aktuellen Istwert. Drei Anlässe, die die Mail unterscheidet: die Zone hat **gar keinen** Fühler, ihr Fühler schweigt länger als `RELAIS_ZONE_STUMM_MIN` (Vorgabe **180 min**, bis 28.11.2026: 30), oder die **Relais selbst** schweigen. Dazu eine **Entwarnung**, wenn der Wert zurückkommt — **aber erst, wenn er `RELAIS_ZONE_RUECKKEHR_STABIL_MIN` (Vorgabe 30 min) gehalten hat.** Geprüft alle 5 min; bei laufendem Totalausfall übersprungen, damit nicht beide Melder dasselbe Ereignis schicken. | nach `RELAIS_ZONE_WIEDERHOLUNG_H` (Vorgabe **6 h**) je Zone |
| **Gerät nimmt den Sollwert nicht an** | Ein Thermostat meldet nach `MAX_VERSUCHE` (**3**) Befehlen im 30-Minuten-Abstand weiter einen anderen Wert als den gesendeten. Die Lage steht als Merker am Gerät (`device.abgleich_erschoepft_seit`) und endet erst, wenn das Gerät den gesendeten Wert **übernimmt**. | **einmal je Episode**, mit 24 h als Boden |
| **Belegungsliste überfällig** | Eine Liste ist gekommen, die **nächste** fehlt zu lange. Eigener Text neben „Keine Belegungsliste": dort kam gar keine, hier fehlt die Folgeliste — und zu tun ist jeweils etwas anderes. | am nächsten Tag |
| **Stand festgesetzt** | Der Server läuft seit `REMINDER_AFTER_DAYS` (**7 Tagen**) auf einem festgenagelten Abbild (`PIN_SHA`, §10u) statt auf dem gleitenden Stand. Kein Fehler, sondern eine Erinnerung: ein vergessener Pin bekommt keine Fehlerbehebung mehr. | nach 7 Tagen |
| **Platte läuft voll** | Die Festplatte des Servers ist voller als `PLATTE_WARN_PROZENT` (Vorgabe **85 %**). Dazu eine **Entwarnung**, wenn sie wieder darunter liegt. Geprüft stündlich. **Betrifft keine Zone und kein Gerät** — läuft die Platte voll, hört die Datenbank auf zu schreiben, und dann endet die Steuerung ohne eine einzige rote Kachel. | nach `PLATTE_WIEDERHOLUNG_H` (Vorgabe **24 h**) |
| **Engine sendet nicht** | Seit `ENGINE_WAECHTER_HAUSWEIT_MIN` (Vorgabe **120 min**) ist kein Engine-Befehl hinausgegangen, obwohl mindestens ein steuerbares Gerät mehr als `ENGINE_WAECHTER_GRENZE_K` (Vorgabe **1,0 K**) neben dem Engine-Soll steht. Geräte mit laufender Übersteuerung, Kindersicherung oder gesperrter Gast-Übersteuerung zählen nicht mit — dort ist „kein Befehl“ richtig. Geprüft alle 10 min. **Anlass:** vom 28.11. bis 10.12.2026 hat die Engine hausweit nichts gesendet, 69 Geräte in 39 Zimmern standen am Ende neben ihrem Soll, und kein Melder hat angeschlagen. | nach `ENGINE_WAECHTER_MAIL_SPERRE_STUNDEN` (Vorgabe **6 h**) |
| **Engine sendet wieder** | Die Entwarnung zur Zeile darüber: es steht kein Gerät mehr ohne Erklärung neben seinem Soll. Eigene Zeile und nicht ein Nebensatz, weil sie **ohne** Sperre hinausgeht — sie kommt je Episode genau einmal, weil sie den Zustand umschaltet (Merker `ENGINE_STILLE` / `ENGINE_STILLE_ENDE` in `business_audit`). | **gar nicht** — einmal je Episode |

Alle gehen an dieselbe Adresse. Ab **zehn** stummen Geräten wechselt die
Mail in eine Kurzform: Anzahl und Zimmerliste statt Einzelheiten, und als
erstes die Prüfreihenfolge Gateway / Strom / Geschoss. Denn ab dieser Menge
ist die gemeinsame Ursache wahrscheinlicher als zehn einzelne.

**Was ausdrücklich keine Mail auslöst:** implausible Messwerte (ein Gerät
sendet, misst aber Unsinn) und eine schwache Batterie. Beides ist in der
Oberfläche sichtbar, aber nicht als Mail.

**Drei Alarme sind von jeder Bündelung und von jeder Wartezeit
ausgenommen und gehen unverzüglich hinaus:** Relais hat sich
abgeschaltet, Relais wird warm, Platte läuft voll. Sie melden ein
**Ereignis** und keinen Ausfall über Zeit — ein Schutz, der ausgelöst
hat, hat ausgelöst, und Warten macht die Aussage nicht sicherer, nur
später. Es gibt **keinen Ruhezeiten-Filter** — nachts unterdrückte
Alarme hätte niemand bestellt, und eine Steuerung, die um drei Uhr
schweigt, weil es Nacht ist, ist um sieben Uhr nicht mehr zu retten.
Zwei Tests halten die Ausnahme fest (`test_mail_episoden.py` für die
Bündelung, `test_ausfall_schwellen.py` für die Wartezeit), damit sie
nicht beim nächsten Nachjustieren mitgenommen wird.

**Bis zum 28.11.2026 waren es vier** — „keine Messwerte" stand mit in
dieser Liste, weil es nach 15 Minuten mailte. Es ist weiterhin von der
Bündelung ausgenommen, wartet aber jetzt wie die beiden anderen
Ausfall-Meldungen 180 Minuten.

### Die drei Wartezeiten sind seit dem 28.11.2026 gleich

**Entscheidung des Betreibers.** Drei Meldungen sagen „etwas ist
ausgefallen", und sie warteten unterschiedlich lang. Jetzt warten alle
drei **180 Minuten**:

| Meldung | Einstellung | vorher | jetzt |
|---|---|---|---|
| Zone ohne Fühlerwert | `RELAIS_ZONE_STUMM_MIN` | 30 min | **180 min** |
| Keine Messwerte | `TOTALAUSFALL_MIN` | 15 min | **180 min** |
| Thermostat meldet sich nicht | `HEALTH_DEGRADED_MAX_AGE_H` | 3 h | **3 h** |

Die dritte Zeile stand schon richtig — 3 Stunden sind 180 Minuten.

**Zwei Startup-Validatoren halten die Werte ein.** Beide brechen den
Start der API ab und nennen das Feld im Container-Log:

* **nach unten mindestens 30 Minuten** (`AUSFALL_MELDUNG_MIN_MIN` in
  `config.py`) — bei Zehn-Minuten-Takt sind das drei verpasste
  Meldungen, darunter weckt ein einzelner verlorener Uplink das Haus;
* **nach oben muss `RELAIS_ZONE_STUMM_MIN` unter dem Frischefenster des
  Reglers bleiben**, also unter `HEALTH_HEALTHY_MAX_AGE_H` mal 2,5 in
  Minuten (mit den Vorgaben unter 300). Ab dort schaltet der
  Zweipunktregler die Zone ohnehin zwangsweise ab, und eine Meldung
  danach wäre eine Meldung über etwas, das schon passiert ist. Mit 180
  bleiben **120 Minuten Vorlauf** statt vorher 270.

**Daraus folgt eine Kopplung, die man beim Nachjustieren kennen muss:**
wer `HEALTH_HEALTHY_MAX_AGE_H` auf 1 senkt, muss
`RELAIS_ZONE_STUMM_MIN` mitnehmen (dann sind höchstens 149 erlaubt),
sonst startet die API nicht mehr.

**Was das kostet, offen notiert.** Der Funk-Ausfall vom 07.11.2026
dauerte 31 Minuten und war der Anlass für den Totalausfall-Alarm. Mit
180 Minuten Wartezeit hätte er **keine Mail** erzeugt. Sichtbar wäre er
geblieben: die Kachel „Funk-Empfang" wird nach 15 Minuten rot. Ein Test
hält diesen Fall namentlich fest
(`test_der_ausfall_vom_07_11_waere_heute_ohne_mail_geblieben`), damit
niemand später einen Fehler sucht, wo eine Entscheidung steht.

**Dieselbe Zahl färbt die Dashboard-Kachel** „Zonen ohne Fühlerwert"
(`api/v1/dashboard`). Eine stumme Zone erscheint dort seither erst nach
drei Stunden. Zwei Grenzen für Kachel und Mail wären zwei Wahrheiten
über dieselbe Frage.

### Episoden: warum seit 27.11.2026 weniger Mails kommen

Anlass war die Nacht vom 26. auf den 27.11.2026: die Zone Barbereich hat
**sechs** Mails für zwei Vorfälle erzeugt (Alarm 22:40, Entwarnung 23:00,
Alarm 01:10, Gerät offline 109 Panel 03:40, Gerät offline 027 Bar 03:50,
Entwarnung 06:30). Dieselbe Nacht ergibt heute **vier**.

Eine **Episode** ist der Zeitraum von „die Zone schweigt" bis „sie meldet
wieder, und zwar verlässlich". Darin gibt es einen Alarm, eine Entwarnung
und — wenn sie länger als `RELAIS_ZONE_WIEDERHOLUNG_H` dauert — eine
Erinnerung. Der Zustand steht im `business_audit` und übersteht einen
Neustart; vier Marken, und nur zwei davon schicken eine Mail:

| Marke | Bedeutung | Mail |
|---|---|---|
| `RELAIS_ZONE_STUMM` | Alarm oder Erinnerung | **ja** |
| `RELAIS_ZONE_RUECKKEHR` | meldet wieder, Entwarnung steht aus | nein |
| `RELAIS_ZONE_STUMM_ERNEUT` | schweigt wieder, bevor die Rückkehr stabil war | nein |
| `RELAIS_ZONE_STUMM_ENDE` | Entwarnung | **ja** |
| `GERAETEMAIL_UNTERDRUECKT_ZONE_STUMM` | eine Geräte-Mail entfiel, weil die Zonen-Mail sie enthält | nein |

Nachzulesen ist eine Nacht damit so — **SSH (Server)**:

```bash
docker exec deploy-db-1 psql -U heizung -d heizung -c "SELECT (ts AT TIME ZONE 'Europe/Vienna')::timestamp(0) AS zeit, action, target_id AS zone FROM business_audit WHERE action LIKE 'RELAIS_ZONE%' OR action = 'GERAETEMAIL_UNTERDRUECKT_ZONE_STUMM' ORDER BY ts DESC LIMIT 30;"
```

**Wenn eine erwartete Mail ausblieb**, ist das die erste Abfrage: steht
dort `RELAIS_ZONE_RUECKKEHR` ohne folgendes `..._ENDE`, läuft die
Wartezeit noch oder die Zone ist wieder stumm geworden. Steht dort
`GERAETEMAIL_UNTERDRUECKT_ZONE_STUMM`, nennt die Zonen-Mail derselben
Episode das Gerät.

**Die Wartezeit verzögert nur die Entwarnung, nie den Alarm.** Wer sie
hochsetzt, fasst mehr Flackern zu einer Episode zusammen und erfährt die
Rückkehr später; wer sie auf 0 setzt, bekommt das Verhalten von vor dem
27.11.2026 zurück (`RELAIS_ZONE_RUECKKEHR_STABIL_MIN` in `.env`, dann
`api`, `celery_worker` und `celery_beat` neu starten).

> **Korrektur vom 27.11.2026.** Hier stand, die Batterie-Schwelle unter
> *Einstellungen / Hotel* färbe Anzeige und Kachel. **Diesen Schalter gibt
> es dort nicht mehr** — mit Sprint 20 (AE-72) ist
> `alert_battery_warn_percent` aus Schema und Oberfläche entfallen, die
> Spalte steht nur noch ungelesen in `global_config`. Die Batterie-Stufe
> rechnet seither auf der **Spannung**, und ihre Grenzen stehen in den
> Backend-Settings (`BATTERY_OK_MIN_V` / `BATTERY_CRITICAL_MAX_V`), nicht
> in der Oberfläche. Wer dem alten Satz folgte, suchte ein Feld, das es
> nicht gibt (§5.77).
>
> **B-15b-1 ist damit anders zu lesen**, als der Eintrag sagt: der offene
> Rest ist nicht „Mail an der konfigurierten Prozent-Schwelle", sondern
> „Mail an der Batterie-Stufe". Das ist eine andere Aufgabe.

### Der Funk-Alarm — was er sagt und was zu tun ist

**Der Anlass, 04./05.11.2026.** Nach der Stromtrennung am UG65 kam das
Gateway **4 dB schlechter** zurück, hausweit, und es fiel erst einen Tag
später auf — zufällig, bei der Prüfung einer anderen Vermutung. Jeder
Mechanismus war grün: die Geräte waren `healthy`, weil sie ja noch
sendeten, die Batterien in Ordnung, und die Meldungsmenge fiel hausweit
nur von 605 auf 580 je Stunde. Ausgefallen sind dabei die Geräte mit dem
längsten Weg — eines ging von 144 Meldungen am Tag auf **6**.

**Was der Alarm meint.** Er rechnet über das **ganze Haus**, nicht über
ein Gerät. Ein einzelnes schwaches Gerät löst ihn nicht aus. Kommt er,
ist der Verdacht **zuerst beim Gateway** — die Schritte stehen in §10ay
Schritt 6.

**Was er bewusst nicht tut:**

* **Keine Alarme je Gerät.** 107 einzelne Melder wären Lärm.
* **Kein Alarm bei zu wenigen Daten.** Sind im Messfenster weniger als
  100 Meldungen von 40 Geräten, lautet das Urteil **„unbekannt"** und
  nicht „Warnung". Ein Melder, der beim Ausfall des Messwegs anschlägt,
  meldet seinen eigenen Ausfall und verliert Gewicht (§5.79).
* **Er greift nicht in die Steuerung ein.** Rein lesend.

**Die Grenze, die man kennen muss.** Die Vergleichsgröße sind die sieben
Tage, die **24 Stunden vor jetzt enden**. Hält eine Störung länger als
sieben Tage an, wandert sie in diese Vergleichsgröße und der Alarm
**verstummt** — nicht weil es behoben ist, sondern weil der schlechte
Zustand zur Normalität geworden ist. Deshalb ist der Alarm die Meldung
über eine **Änderung**, und die Frage „wo stehen wir" beantwortet der
Befehl aus §10ay Schritt 6.

Der Alarm kommt **einmal in 24 Stunden**, solange es anhält — nicht genau
einmal. Das ist Absicht: eine strikte Einmal-Regel bräuchte einen
gespeicherten Zustand, und fällt ein Lauf aus, bliebe der stehen und die
Meldung käme nie. Eine Sperrzeit kann höchstens zu viel melden, und das
ist die bessere Richtung.

**Die Werte sind in der `.env` verstellbar**, nicht in der Oberfläche —
wer sie verschiebt, muss wissen, wie viel dB Streuung ein Haus normal
hat:

```
FUNK_WARN_DELTA_DB=2.0
FUNK_GRUNDLINIE_TAGE=7
FUNK_FENSTER_STUNDEN=2
FUNK_MIN_MELDUNGEN=100
FUNK_MIN_GERAETE=40
FUNK_MAIL_SPERRE_STUNDEN=24
```

**Woher die 2,0 dB kommen, und was daran schwach ist:** am 04.11. lagen
die Stundenwerte bei −2,0 bis −2,4 dB gegen den Vortag, die Tage davor
schwankten um weniger als 0,5 dB. 2,0 trennt diese beiden Zustände.
**Kalibriert ist das an genau einem Ereignis** — wer den Wert anwendet
und etwas anderes sieht, korrigiert ihn hier.

Die Ausfälle von Engine, Deploy und Backup laufen **nicht** über diesen
Weg, sondern über die Dead-Man-Checks in §10l. Das ist Absicht: ein Alarm,
der das eigene System zur Zustellung braucht, schweigt genau dann, wenn
dieses System steht.

---

## 10n. Hat der Lauf wirklich geprüft? Der Anker ist die Testzahl, nicht die Dauer

Ein rotes Gate meldet, **was es gefunden hat, nicht was es geprüft hat.**
Die Jobs brechen beim ersten Fehler ab — eine Meldung aus `mypy` bedeutet
also, dass `pytest` gar nicht gelaufen ist.

**Der belastbare Beleg ist die Testzahl, nicht die Laufzeit:**

```
collected N items
...
N-1 passed, 1 xfailed, ... in 80.55s
```

Die Prüfung, die zählt:

> **`collected N` muss gleich `passed + xfailed` sein, und `skipped` muss
> `0` sein.**

Beides gleichzeitig heißt: jeder gesammelte Test ist gelaufen, und keiner
hat sich wegen einer fehlenden Datenbank selbst übersprungen. Die DB-Tests
sind genau die, die bei fehlender `TEST_DATABASE_URL` still auf `skipped`
gehen — und damit die, deren Ausbleiben man an der Statusfarbe nicht sieht.

```bash
gh run view --job <job-id> --log | grep -E "collected|passed"
```

**Erwartung** (Stand 30.09.2026, `develop` = `f9b4244`):
`collected 885 items` und `884 passed, 1 xfailed`. Ein `skipped` in dieser
Zeile ist ein Befund, auch wenn der Job grün ist.

Die absolute Zahl wächst mit jedem Sprint und ist deshalb **kein**
Kriterium — sie steht hier als Größenordnung. Geprüft wird die **Gleichung**
`collected = passed + xfailed` und `skipped = 0`; die gilt unabhängig davon,
wie viele Tests es sind. Wer stattdessen die Zahl vergleicht, hat in einem
Monat einen Vermerk, der bei jedem grünen Lauf anschlägt (§5.77).

### Warum nicht mehr die Laufzeit

Bis zum 30.09. stand hier eine Schwelle: `lint-and-test` unter 2 Minuten
heiße „abgebrochen vor `pytest`". Die Zahl stammte aus einer Suite, die
10 Minuten brauchte. Nach dem Sprint-19-Fix läuft dieselbe Suite in
**80 Sekunden** — der Job in 2m35s, also **unter** der alten Schwelle, bei
vollständig gelaufener Suite.

Eine Schwelle auf der Gesamtdauer misst den Runner mit: Image-Cache,
Postgres-Startzeit, Warteschlange. Die Testzahl misst die Sache selbst. Sie
ist damit nicht nur genauer, sondern **stabil gegen jede
Geschwindigkeitsänderung** — und muss nicht nachgezogen werden, wenn die
Suite schneller oder langsamer wird.

### Die Dauer bleibt ein Hinweis, nur kein Beleg

Grobe Vergleichswerte, damit „auffällig anders" nicht Bauchgefühl bleibt:

| Job | beobachtet (voll durchgelaufen) | Stufen in dieser Reihenfolge |
|---|---|---|
| `lint-and-test` (Backend) | 2–4 min, `pytest` darin ~80 s | ruff check → ruff format --check → mypy → **pytest mit DB** |
| `lint-and-build` (Frontend) | 1–2 min | eslint → tsc → next build |
| `e2e` (Playwright) | 2–5 min | Build + Browser-Tests |
| `chirpstack-lint-and-test` | ~15 s | ruff → mypy → pytest (ohne DB) |

Weicht eine Dauer stark ab, ist das ein Anlass nachzusehen — **und zwar
mit `--durations=15`**, das im Job fest eingeschaltet ist:

```bash
gh run view --job <job-id> --log | grep -A 16 "slowest 15 durations"
```

Ein einzelner Test, der Minuten braucht, steht dort namentlich. Genau so
wurde am 30.09. der Leerlauf gefunden, der die Suite von 80 s auf 995 s
getrieben hatte (CLAUDE.md §5.82).

### Der Anlass für diesen Abschnitt

Am 26.09. lief `lint-and-test` in **1m17s** rot — Abbruch in `mypy`, weil
eine unfixierte Abhängigkeit gesprungen war. Nach dem Pin lief derselbe
Job **10m30s** und fand zwei echte Fehler dahinter: eine Revision-ID mit
33 Zeichen (`alembic_version.version_num` ist `VARCHAR(32)`), die die
Migration und damit **804** DB-Tests abbrechen ließ, plus eine
Shape-Zusicherung am neuen Antwortfeld.

Hätte man nur den mypy-Fehler behoben und den nächsten roten Lauf als
„derselbe Fehler, gleich behoben" gelesen, wäre die kaputte Migration auf
`develop` gelandet — und beim **ersten Deploy mit Migration** aufgefallen,
also am 29.09. mitten im Montagefenster.

Mit dem Testzahl-Anker wäre derselbe Befund direkt sichtbar gewesen: der
1m17s-Lauf hatte **kein** `collected`, also gar keine Suite.

Umgekehrt gilt dasselbe: ein **grüner** Lauf ohne `collected`-Zeile hat
nichts geprüft. Das ist der Fall aus CLAUDE.md §5.55 (ein
Vier-Sekunden-Echo anstelle eines Playwright-Laufs) — dort war es ein
Workflow, der nur so hieß wie der echte.

**Querverweise:** CLAUDE.md §5.81 (die Regel „Laufzeit mitlesen" — gilt
weiter als *Hinweis*, der Beleg ist seit 30.09. die Testzahl), §5.82 (die
halb gefälschte Zeitquelle, die die alte Schwelle unbrauchbar machte),
§5.80 (unfixierte Abhängigkeiten als Auslöser), §5.55 (grüner Kurzlauf),
§5.25 (stale Checks: der angezeigte Lauf gehört womöglich zu einem anderen
Commit — `head_sha` prüfen), §5.50 (Lokal-DB-Verify), B-18-5 (Docker
lokal), B-18-6 (Lockfile).

---

## 11. Notfall-Links

- Hetzner Cloud Console: https://console.hetzner.cloud
- Tailscale Admin: https://login.tailscale.com/admin/machines
- GitHub Repo: https://github.com/rexei123/heizung-sonnblick
- GHCR Packages: https://github.com/rexei123?tab=packages

**SSH-Key Pfad lokal:** `$HOME\.ssh\id_ed25519_heizung`

---

## Anhang: Lessons Learned 2026-04-20

- Hetzner Web Console (noVNC) hat US-Keyboard-Mapping → `|`, `:`, `"` werden zerlegt. Nur für kurze Single-Word-Commands nutzen.
- Hetzner Cloud Firewall ist für diesen Account NICHT konfiguriert — Blockaden kommen server-seitig (UFW).
- Rescue-Modus ist nach einem Reboot verbraucht, Server bootet normal zurück.
- `ssh-heizung`-Key in Hetzner gilt sowohl für Rescue-Auth als auch produktiven SSH-Zugang.

## 10o. Batterie wechseln — was die Anzeige sagt und was sie nicht sagt

Seit Sprint 20 (AE-72) zeigt jedes Gerät eine Stufe **und** die Spannung:
„Batterie OK · 3,1 V". Kein Prozent mehr.

### Die drei Stufen

Die Schwellen sind seit Sprint 20b (AE-73) **einstellbar**; die Tabelle zeigt
die Vorgabe. Wie man sie ändert, steht in §10q.

| Anzeige | Spannung | Was sie bedeutet |
|---|---|---|
| **Batterie OK** (grün) | ab 2,9 V | nichts |
| **Batterie schwach** (gelb) | 2,7–2,8 V | Vorrat geht zu Ende |
| **Batterie niedrig** (rot) | 2,6 V und darunter | Vorrat fast zu Ende |
| **Batterie unbekannt** (grau) | — | keine Aussage möglich, siehe unten |

Gewechselt werden **zwei Mignon-Zellen (AA)** je Gerät.

### Wann wirklich getauscht wird — und es ist nicht diese Tabelle

**Betriebsregel ab 08.10.2026: getauscht wird, wenn sich ein Gerät drei
Stunden nicht meldet. Die Spannung ist Information, kein Auftrag.**

Vorher hieß die rote Stufe „Tauschen" und war damit ein Auftrag. Sie war der
falsche Auftrag, und das hat ein Fall gezeigt:

**Gerät 102, 04.10.2026.** Der 24-h-Median fiel auf 2,6 V, die Anzeige sagte
„Tauschen". Nachgesehen: `fCnt` lief **lückenlos** weiter — das Gerät sendete
also ununterbrochen —, und seit dem 06.10. meldet es wieder 3,5 V. Es war ein
**gehaltener Einbruch unter Last**, kein Lebensende. Ein Tausch wäre ein Gang
für nichts gewesen.

Der 24-h-Median (AE-72) soll genau solche Einbrüche abfangen. Bei einem
Einbruch, der **über Stunden** anhält, kann er es nicht — die Hälfte der
Messwerte liegt dann unten. Die Stufe ist also schwächer, als ihr alter Name
versprach.

**Was stattdessen zählt:** ein Gerät, das drei Stunden schweigt, ist ein
Gerät, das die Engine nicht mehr sieht (Funkstille-Alarm, §10m). Das ist der
Zeitpunkt für den Gang — und dann sagt die Batterie-Anzeige, ob Zellen
mitzunehmen sind.

**Die Stufen bleiben nützlich**, nur anders: sie sagen, **wie viele** Zellen
man mitnimmt, wenn man ohnehin geht. Wer bei einem Zimmergang ein Gerät mit
„Batterie niedrig" sieht, kann es gleich mitmachen. Was man **nicht** tun
muss: wegen der Farbe allein losgehen.

**Zu den Schwellen selbst** (unverändert, AE-73): der Hersteller gibt den
Betriebsbereich mit 2,7–3,6 V an und empfiehlt den Wechsel unter 2,8 V. Die
Vorgabe liegt darunter — rot beginnt erst bei 2,6 V. Das nutzt die Zellen
weiter aus; in einem thermisch sanierten Haus kostet ein Ventil, das einen
Tag nicht regelt, kaum Komfort.

**Lithium oder Alkaline ist gleichgültig.** Die Schwellen liegen auf der
Spannung und gelten für beide. Ab Werk sind Lithium-Zellen drin; Alkaline
beim Tausch ist in Ordnung.

### Die Zahl ist ein Mittelwert über 24 Stunden, kein Momentwert

Das ist wichtig für die Erwartung: **die Anzeige reagiert langsam, und das
ist gewollt.** Die Spannung eines Zellenpaars bricht ein, während der Motor
läuft — und genau dann sendet das Gerät. Ein Momentwert hätte deshalb
regelmäßig „kritisch" gezeigt, wo nichts zu tun war. Genau das ist am
29.09.2026 bei Gerät 001 passiert.

Gerechnet wird der Median (der mittlere Wert) über die letzten 24 Stunden.
Bei Gleichstand nach oben gerundet — eine vollere Batterie wird nie als
leerer angezeigt.

### „Unbekannt" ist keine Störung

Drei Gründe, alle harmlos:

1. **Das Gerät meldet sich noch nicht lange.** Für eine Aussage braucht es
   mindestens drei Messwerte in 24 Stunden. Bei einem Uplink alle zehn
   Minuten ist das eine halbe Stunde.
2. **Die Batterie wurde gerade gewechselt.** Dann steht unter dem Badge
   „Batteriewechsel erkannt — Messwerte sammeln sich." Das System erkennt
   einen Sprung von 0,3 V oder mehr nach oben und rechnet ab diesem Moment
   neu, statt eine halbe Woche den alten Wert mitzuschleppen. Auch hier:
   rund eine halbe Stunde.
3. **Das Gerät ist alt bestückt und hat noch keinen neuen Frame gesendet.**
   Messwerte von vor dem 30.09.2026 tragen keine Spannung — sie zählen
   nicht mit. In der Messwert-Tabelle der Geräteseite steht dort ein Strich.

Was „unbekannt" **nicht** heißt: leer. Es heißt, dass niemand es weiß.

### Nach dem Wechsel: prüfen, ohne zu warten

Die Stufe braucht eine halbe Stunde. Wer sofort sehen will, ob die neuen
Zellen sitzen, schaut auf die **Geräteseite → Messwerte**, Spalte „Batt":
dort steht der letzte Einzelwert. Frische Alkaline zeigt 3,1 V, frische
Lithium 3,5 V.

**3,5 V ist der Anschlag, nicht die Wahrheit.** Das Codec-Feld ist vier Bit
breit; oberhalb von etwa 3,4 V tatsächlicher Spannung kann das Gerät nicht
feiner melden. Eine frische Lithium-Zelle steht deshalb monatelang auf
3,5 V, ohne dass man den Verbrauch sieht — und fällt dann relativ zügig.
Bei Lithium ist die Stufe also erst im unteren Bereich aussagekräftig.

### Was die Anzeige nicht kann

- **Sie schickt keine Mail.** Es gibt heute keinen Alarm an der
  Batterie-Schwelle (Backlog B-15b-1). Wer den Bestand im Blick behalten
  will, sieht auf die Dashboard-Kachel „Schwache Batterie" — sie zählt
  gelbe und rote Geräte zusammen.
- **Sie hat drei Stufen und nicht fünf.** Das Gerät meldet die Spannung in
  Schritten von 0,1 V, von 2,0 bis 3,5 V. Zwischen „Batterie OK" und
  „Tauschen" liegen bei der Vorgabe zwei dieser Schritte — mehr Stufen
  würden mehr Auflösung brauchen, als die Hardware liefert.
- **Sie sagt nichts über die Restlaufzeit.** Die Entladekurve von Alkaline
  ist am Ende steil; von 2,8 V auf 2,6 V kann es Wochen oder Tage sein.
  Deshalb heißt „Tauschen" jetzt und nicht demnächst.

### Einbau-Hinweis

Nach dem Zellentausch kommt das Gerät mit **gedriftetem Sollwert** und
zurückgesetztem Frame-Counter zurück (CLAUDE.md §5.71, AE-63). Das Backend
erkennt das und schickt den richtigen Sollwert nach — es ist kein
Drehring-Akt des Gastes und wird nicht als solcher übernommen. Kein
Eingriff nötig.

## 10p. Deploy-Sperre während des Eingangstests (Sprint 20a)

Der Deploy-Timer zieht alle fünf Minuten `origin/develop` und ruft
`docker compose up -d`. Das erneuert den api-Container, sobald ein neues
Image da ist — und der Batch-Eingangstest läuft in genau diesem Container.

**Was ein Deploy mitten im Lauf anrichtet:** Die schon beurteilten Geräte
sind sicher, die werden einzeln festgeschrieben. Verloren ist das Gerät, das
gerade auf seine Bestätigung wartete. Es hat den Befehl bekommen, aber kein
Urteil — und der Wiederaufsetz-Lauf (`--resume`) schickt ihn **erneut**.
Zwei Befehle an ein Gerät, dessen erste Runde niemand mehr zuordnen kann.

Seit Sprint 20a verhindert das eine Sperre, ohne dass jemand daran denken
muss.

### Wie es abläuft

Der Eingangstest setzt beim Start einen Redis-Key, verlängert ihn während
des Laufs und löscht ihn am Ende — auch bei Strg-C und bei `docker stop`.
Der Deploy-Timer fragt den Key **vor** allem anderen ab und überspringt
seinen ganzen Lauf, solange er steht. Nicht nur den Container-Neustart: ein
halber Deploy (Dateien neu, Container alt) wäre ein Zustand, den der nächste
Lauf auch nicht als solchen erkennt.

Im Log auf dem Server steht dann:

```
UEBERSPRUNGEN: Eingangstest laeuft (Sperre heizung:lock:inbound_test, TTL 7845s).
               Naechster Versuch beim naechsten Timer-Lauf.
Dead-Man-Ping deploy: ok (skipped: inbound_test lock (TTL bis 2026-10-05T14:21:00+02:00)).
```

Der Deploy geht also nicht verloren — er kommt beim nächsten Timer-Lauf,
sobald die Sperre weg ist. Bei einem Montage-Lauf sind das ein bis drei
Stunden Verzögerung.

### Warum der Monitor trotzdem grün bleibt

Der übersprungene Lauf **pingt healthchecks.io** — mit dem Grund im Text.
Ohne Ping würde der Deploy-Monitor nach 20 Minuten Karenz anschlagen, und
das bei jedem Montage-Lauf. Ein Melder, der regelmäßig ohne Anlass
anschlägt, wird nach einer Woche ignoriert, und dann meldet er auch den
echten Ausfall nicht mehr.

Der Preis, und der soll hier stehen: während einer gesetzten Sperre sagt der
Monitor „Deploy in Ordnung", obwohl keiner läuft. Vertretbar ist das nur,
weil die Sperre eine **TTL** hat und von selbst verfällt — hängen bleiben
kann sie nicht. Im Monitor steht der Grund samt Ablaufzeit; wer dort
mehrfach hintereinander `skipped: inbound_test lock` sieht, ohne dass jemand
testet, sieht auf dem Server nach.

### Handgriffe

**Steht gerade eine Sperre?**

```bash
docker compose -f /opt/heizung-sonnblick/infra/deploy/docker-compose.prod.yml \
  exec -T redis redis-cli TTL heizung:lock:inbound_test
```

| Antwort | Bedeutung |
|---|---|
| `-2` | keine Sperre, Deploys laufen normal |
| eine Zahl | Sperre steht, so viele Sekunden noch |
| `-1` | Sperre **ohne Ablauf** — das darf nicht vorkommen, siehe unten |

**Wann wurde sie gesetzt?** Der Wert des Keys ist der Setz-Zeitpunkt:

```bash
docker compose -f /opt/heizung-sonnblick/infra/deploy/docker-compose.prod.yml \
  exec -T redis redis-cli GET heizung:lock:inbound_test
```

**Sperre von Hand löschen.** Nur, wenn nachweislich kein Test läuft — ein
abgebrochener Lauf, dessen Prozess hart gestorben ist:

```bash
docker compose -f /opt/heizung-sonnblick/infra/deploy/docker-compose.prod.yml \
  exec -T redis redis-cli DEL heizung:lock:inbound_test
```

Nötig ist das im Normalfall **nicht**: die TTL räumt selbst auf, spätestens
eine Viertelstunde nach dem längsten Wartefenster des Laufs.

**Eine Sperre mit `-1` (kein Ablauf)** legt der Eingangstest nie an — er
setzt immer eine TTL. Steht sie trotzdem so da, hat jemand den Key von Hand
geschrieben. Das Deploy-Skript sperrt dann und sagt es deutlich im Log,
statt still zu deployen oder still zu blockieren. Löschen wie oben.

### Wenn die Sperre nicht gesetzt werden kann

Dann **bricht der Eingangstest ab**, mit dieser Meldung:

```
Deploy-Sperre konnte nicht gesetzt werden (Redis nicht erreichbar).
Ohne sie koennte ein Deploy den Lauf mitten in einer Bestaetigungs-Kette
abbrechen und ein Geraet mit ausstehendem Downlink zuruecklassen.
Redis starten, dann erneut versuchen:
  docker compose -f infra/deploy/docker-compose.prod.yml up -d redis
```

Es gibt **keinen Schalter**, der den Lauf trotzdem startet. Das ist eine
bewusste Entscheidung und keine Unterlassung:

* Redis ist ein Container im selben Stack wie der api-Container, in dem der
  Test läuft. Der Neustart oben behebt den Ausfall in Sekunden — schneller,
  als die Überlegung dauert, ob man einen Schalter setzen darf.
* In genau diesem Zustand wäre die Sperre ohnehin wirkungslos: auch das
  Deploy-Skript kann den Key nicht abfragen und fährt fort (siehe oben,
  „nicht abfragbar"). Ein Schalter hätte also nicht geschützt, sondern nur
  erlaubt, ungeschützt zu fahren.

Ein erster Entwurf hatte den Schalter, und sein Name stand in genau dieser
Fehlermeldung. Wer eine Meldung liest, in der die Umgehung mitsteht, kopiert
eher die Umgehung als die Ursachenbehebung.

**Querverweise:** CLAUDE.md §0.3 (die Regel, und was das Gate nicht
abdeckt), §10h.4 (Laufzeit des Eingangstests), §10l (Dead-Man-Checks),
§5.78 (`docker compose` von Hand — daran geht die Sperre vorbei).

## 10q. Batterie-Schwellen ändern (Sprint 20b)

Die beiden Grenzen der Batterie-Stufen stehen seit Sprint 20b (AE-73) in der
`.env` des Servers und nicht mehr im Code. Gedacht ist das für **eine**
Situation: nach der Montage zeigt sich, dass die Vorgabe zu früh oder zu
spät warnt, und das soll ohne neues Image korrigierbar sein.

**Nicht** gedacht ist es als laufende Einstellung. Wer hier dreht, verschiebt
die Aussage aller 104 Geräte gleichzeitig.

### Die zwei Werte

| Variable | Vorgabe | Bedeutung |
|---|---|---|
| `BATTERY_OK_MIN_V` | `2.9` | ab hier (einschließlich) ist die Stufe grün |
| `BATTERY_CRITICAL_MAX_V` | `2.6` | bis hier (einschließlich) ist die Stufe rot |

Dazwischen liegt gelb. `BATTERY_CRITICAL_MAX_V` **muss** kleiner sein als
`BATTERY_OK_MIN_V` — sonst startet die API nicht und sagt im Log, warum. Das
ist Absicht: eine Anzeige, die nach einem Tippfehler stumm das Gegenteil
meldet, wäre schlimmer als ein Container, der nicht hochkommt.

### Der Handgriff

**SSH (heizung-test bzw. heizung-main, root):**

```bash
cd /opt/heizung-sonnblick/infra/deploy
grep BATTERY .env
```

Stehen die Zeilen nicht da, gilt die Vorgabe. Zum Ändern die beiden Zeilen
anfügen oder anpassen:

```bash
nano .env
```

```
BATTERY_OK_MIN_V=2.9
BATTERY_CRITICAL_MAX_V=2.6
```

Danach die drei Container neu starten, die die Settings lesen:

```bash
docker compose -f /opt/heizung-sonnblick/infra/deploy/docker-compose.prod.yml up -d api celery_worker celery_beat
```

Ein Neustart genügt, kein neues Image und keine Migration. Die Stufe wird bei
jedem Aufruf neu gerechnet — die Geräteliste zeigt den neuen Stand sofort
nach dem Neuladen.

### Prüfen, dass der Wert angekommen ist

```bash
docker compose -f /opt/heizung-sonnblick/infra/deploy/docker-compose.prod.yml exec -T api env | grep BATTERY
```

Kommt hier nichts zurück, hat der Container die `.env` nicht gelesen —
dann steht die Datei im falschen Verzeichnis (sie muss neben der
`docker-compose.prod.yml` liegen).

### Was sinnvolle Werte sind

Das Gerät meldet die Spannung nur in Schritten von 0,1 V (2,0 bis 3,5 V).
Werte zwischen zwei Schritten verschieben deshalb **nichts** — `2.85`
verhält sich genau wie `2.9`. Sinnvoll sind nur Werte auf dem Raster.

Zur Orientierung: frische Alkaline meldet 3,1 V, frische Lithium 3,5 V
(Codec-Anschlag). Die Spec-Untergrenze des Geräts ist 2,7 V, die
Hersteller-Wechselempfehlung „unter 2,8 V".

- **Konservativ** (Spec folgen, häufiger wechseln): `3.0` / `2.8` — das war
  die Vorgabe von Sprint 20. Grün endet dann, bevor das Gerät die
  Herstellerempfehlung erreicht.
- **Vorgabe seit Sprint 20b**: `2.9` / `2.6` — nutzt die Zelle aus, nimmt in
  Kauf, dass bei Rot das Ventil stehen kann.
- **`BATTERY_OK_MIN_V` auf 3.1 setzen ist ein Fehler**, auch wenn es
  vorsichtig wirkt: 3,1 V **ist** der frische Alkaline-Zustand. Jedes
  Alkaline-Gerät stünde ab dem ersten Rasterschritt dauerhaft auf gelb — und
  einem Melder, dem niemand mehr glaubt, sieht man nicht mehr zu
  (CLAUDE.md §5.79).

**Querverweise:** §10o (was die Anzeige sagt, für den Hausmeister), AE-73
(die Entscheidung und was sie in Kauf nimmt), AE-72 (warum die Stufen auf der
Spannung rechnen und nicht auf Prozent).

---

## 10r. Zeigt die Oberfläche wirklich alles? (Sprint 20d)

**Wofür:** Eine Liste in der Oberfläche gegen die Datenbank halten. Der
Handgriff ist der Nachweis, der in Sprint 20c und 20d zweimal gefehlt hat —
eine abgeschnittene Liste sieht vollständig aus und meldet nichts.

**Wann:** Nach jedem Deploy, der eine Listen-Ansicht berührt; außerdem
immer, wenn Ihnen in einer Liste etwas fehlt, das es geben müsste.

### 10r.1 Die vier Zahlen aus der Datenbank

**SSH (heizung-test oder heizung-main, root):**

```bash
docker compose -f /opt/heizung-sonnblick/infra/deploy/docker-compose.prod.yml \
  exec -T db psql -U heizung -d heizung -c "
SELECT 'Geräte (aktiv)' AS liste, count(*) FROM device WHERE retired_at IS NULL
UNION ALL SELECT 'Zimmer',        count(*) FROM room
UNION ALL SELECT 'Raumtypen',     count(*) FROM room_type
UNION ALL SELECT 'Belegungen (aktiv)', count(*) FROM occupancy WHERE is_active;"
```

Das `-f` ist nicht optional (§5.78 in CLAUDE.md, RUNBOOK §5.0): ohne es
fragt der Befehl das **Entwicklungs**-Projekt und gibt eine leere oder
falsche Antwort.

### 10r.2 Was die Oberfläche zeigen muss

| Liste | Seite | Soll |
|---|---|---|
| Geräte | `/devices` | **genau** die Zahl aus 10r.1 |
| Zimmer | `/zimmer` ohne Filter | **genau** die Zahl |
| Raumtypen | `/raumtypen` | **genau** die Zahl |
| Belegungen | `/belegungen`, Bereich **Alle** | Kopfzeile „**N von M**", und `M` ist die Zahl aus 10r.1 |

Die ersten drei Listen werden vollständig geladen — es gibt dort keinen
Knopf zum Blättern, und wenn die Zahl nicht stimmt, ist das ein Befund.

Die Belegungen werden **seitenweise** geladen, und das ist Absicht: es sind
über 900, und sie werden täglich mehr. Entscheidend ist dort nicht, dass
alle Zeilen auf einmal zu sehen sind, sondern dass die Seite **sagt**, wie
viele es insgesamt gibt. Solange `N < M` ist, steht der Knopf „Weitere
laden" darunter; nach genug Klicks steht `N = M` und der Knopf verschwindet.

### 10r.3 Wenn eine Zahl nicht stimmt

Erst klären, ob ein **Filter** aktiv ist:

- `/zimmer` hat Filter für Raumtyp, Status und Etage. Ein gesetzter Filter
  erklärt jede kleinere Zahl.
- `/belegungen` hat die Bereiche „Heute", „Nächste 7 Tage" und „Alle". Nur
  „Alle" ist mit der Zahl aus 10r.1 vergleichbar; die anderen beiden zeigen
  ein Zeitfenster, und ihr `M` ist entsprechend kleiner.
- `/devices` zählt nur **aktive** Geräte; ein stillgelegtes (`retired_at`
  gesetzt) erscheint nicht und ist in der SQL-Abfrage oben bereits
  ausgenommen.

Stimmt die Zahl trotz passender Filter nicht, ist das derselbe Befund wie
B-20c-1 — dann bitte melden, mit der SQL-Zahl und der angezeigten Zahl. Der
Unterschied selbst ist die Diagnose; die Ursache liegt immer im Client, nicht
im Endpoint.

### 10r.4 Was eine Fehlermeldung statt einer Liste bedeutet

Seit Sprint 20c bricht die Oberfläche eine Liste ab, statt sie
unvollständig zu zeigen — bei Geräten, Zimmern und Raumtypen. Sie sehen dann
einen Fehler statt einer Tabelle. Das ist **gewollt**: eine Fehlermeldung
kann man melden, eine stillschweigend gekürzte Liste nicht.

Ausgelöst wird das erst oberhalb von 10 000 Zeilen, also nur bei einem
Fehler im Backend, nicht bei normalem Wachstum.

**Querverweise:** §5.0 (`docker compose` ohne `-f`), §10h.7 (die
Zone-Spalte hinkt nach `assign` bis zu fünf Minuten nach — ein anderer Fall
von „Oberfläche zeigt nicht, was in der Datenbank steht"), CLAUDE.md §5.76
(Wirkung überwachen statt Mechanik: dieser Handgriff prüft die Wirkung),
AE-75 (warum Belegungen geblättert werden und die anderen drei nicht).

---

## 10s. Das Gerät steht auf einem falschen Wert — was tun (Sprint 20f)

**Wofür:** Am Vicki steht eine andere Temperatur, als die Oberfläche anzeigt.
Seit Sprint 20f holt die Engine das meist selbst zurück; dieser Handgriff
sagt, wie lange das dauert und was zu tun ist, wenn es nicht passiert.

### 10s.1 Erst einmal abwarten — mit einer klaren Frist

Die Engine vergleicht seit Sprint 20f nicht mehr nur ihren eigenen letzten
Befehl, sondern auch den Wert, den das Gerät **meldet**. Weicht er ab und es
gibt keine Übersteuerung, sendet sie nach.

| Lage | Was passiert | Wie lange |
|---|---|---|
| Zimmer **belegt**, Gast hat am Rad gedreht | Gastwert bleibt | **24 h**, oder bis zur Abreise (§10ah) |
| Zimmer **nicht belegt** (Montage, Leerstand) | Engine holt den Sollwert zurück | **spätestens 45 min** |

Die 45 Minuten sind der schlechteste Fall: bis zu 30 Minuten Sperre plus
eine Heartbeat-Periode, bis das Gerät den neuen Wert meldet. Meistens geht
es schneller.

**Vor Ablauf dieser Frist ist nichts zu tun.** Ein Downlink von Hand
dazwischen kostet eine Motorbewegung und bringt nichts, was nicht ohnehin
käme.

### 10s.2 Nach 45 Minuten immer noch falsch — dann nachsehen

Zuerst: **gibt es eine Übersteuerung?** Die Engine lässt einen aktiven
Override absichtlich stehen — das ist kein Fehler, sondern der Gastwunsch.

Zimmer-Detailseite → Tab **Übersteuerung**. Steht dort ein aktiver Eintrag,
ist der abweichende Wert erklärt. Soll er weg, dort widerrufen; danach holt
die Engine innerhalb von 45 Minuten den Sollwert zurück.

Steht dort nichts, hat die Engine es dreimal versucht und aufgegeben. Dann
liegt ein Audit-Eintrag vor:

**SSH (heizung-test oder heizung-main, root):**

```bash
docker compose -f /opt/heizung-sonnblick/infra/deploy/docker-compose.prod.yml \
  exec -T db psql -U heizung -d heizung -c "
SELECT ts, target_id,
       new_value->>'hardware_nummer' AS geraet,
       new_value->>'gemeldeter_sollwert' AS steht_auf,
       new_value->>'engine_sollwert'     AS soll,
       new_value->>'versuche'            AS versuche
FROM business_audit
WHERE action = 'ENGINE_ABGLEICH_ERSCHOEPFT'
  AND ts > now() - interval '7 days'
ORDER BY ts DESC;"
```

Das `-f` ist nicht optional (§5.0).

Ein Eintrag hier heißt: **die Engine hat gesendet, das Gerät hat nicht
übernommen.** Die Ursache liegt dann nicht in der Software. Zu prüfen, in
dieser Reihenfolge:

1. **Funk.** Meldet das Gerät überhaupt noch? Geräteliste → Spalte
   Hardware-Status. „Stumm" heißt: Downlinks kommen nicht an.
2. **Batterie.** Badge „Tauschen" (siehe §10o). Ein Gerät mit schwacher
   Batterie empfängt schlechter als es sendet.
3. **Kalibrierung.** Seit Sprint 20f wird `calibrationFailed` mitgeschrieben.
   Meldet das Gerät das, hilft ein Recalibrate (Cmd `0x03`) — der
   Eingangstest nennt diesen Befund inzwischen beim Namen.

### 10s.3 Warum die Engine nicht einfach weiter sendet

Nach drei erfolglosen Versuchen hört sie auf. Das ist Absicht: jeder
Downlink ist eine Motorbewegung und kostet Batterie. Ein Gerät an der
Funkgrenze würde sonst bei jedem Takt angefunkt — also jede Minute, bis die
Batterie leer ist.

Nach einer Behebung läuft es von selbst wieder an: sobald das Gerät den
richtigen Wert meldet, wird der Zähler zurückgesetzt, und beim nächsten
Abweichen stehen wieder drei Versuche zur Verfügung.

### 10s.4 Von Hand nachhelfen — wenn es eilt

Nur, wenn ein Zimmer belegt ist und nicht gewartet werden kann. Der Weg über
die Oberfläche ist der richtige: Zimmer-Detailseite → Tab **Übersteuerung**
→ Wunschtemperatur setzen. Das erzeugt einen Override, den die Engine
respektiert, und er endet mit der Abreise.

Der direkte Downlink über die ChirpStack-Queue (`5100b4` für 18 °C) bleibt
der Notnagel. Er ist der Engine **nicht** bekannt: beim nächsten Takt sieht
sie eine Abweichung und sendet ihren eigenen Wert — der Handgriff hält also
höchstens eine Heizperiode lang.

### Wie lange der Abgleich braucht

**Bis zu 15 Minuten, und das ist seit dem 13.10.2026 Absicht.** Der
Abgleich fragt erst, wenn der letzte erfolgreich gesendete Downlink
mindestens so alt ist.

Vorher sendete er beim nächsten Takt, also rund eine Minute nach einer
Sollwert-Änderung — und das Gerät hatte den ersten Downlink da noch nicht
abgeholt. Ein Vicki empfängt nur im Fenster nach einem eigenen Uplink
(alle zehn Minuten), die zweite Sendung war also meist für nichts.
Gemessen an Gerät 008: zwei Downlinks mit demselben Sollwert, 82 Sekunden
auseinander.

**Was Sie davon merken:** ein Gerät, das nach einer Montage-Drehung falsch
steht, kann eine Viertelstunde falsch stehen, bevor die Engine nachsetzt.
Wer nicht warten will, nimmt den Weg über die Oberfläche (oben) — der
wirkt sofort.

**Querverweise:** §5.0 (`docker compose` ohne `-f`), §10o (Batterie
wechseln), §10h.4 (Eingangstest), AE-76 (die Entscheidung dahinter, was
sie in Kauf nimmt, und der Nachtrag zum Doppel-Downlink), CLAUDE.md §5.76
(Wirkung überwachen statt Mechanik — genau das tut der Abgleich).

---

## 10t. „Ventil prüfen" und „Zimmer zu warm" — was zu tun ist (Sprint 20e)

**Wichtig vorweg: diese beiden Hinweise schicken keine Mail.** Sie stehen in
der Oberfläche — am Gerät und als zwei Kacheln auf dem Dashboard. Wer sie
nicht ansieht, erfährt nichts. Das ist gewollt: eine Mail, die manchmal zu
viel zeigt, kostet die Glaubwürdigkeit aller Mails, und die zwei echten
Alarme (Gerät meldet sich nicht, Belegungsliste fehlt) sollen ihre Wirkung
behalten.

**Und: seit Sprint 20e ist die Dashboard-Kachel „Zimmer zu warm" der einzige
automatische Melder für ein abgefallenes Gerät.** Layer 4 erkennt das nicht
mehr, sobald ein Gerät einmal belegt montiert war (AE-74). Ein Blick auf die
beiden Kacheln gehört deshalb in den Tagesablauf, so wie der Blick auf
„Geräte online".

### Was die beiden Hinweise bedeuten

| Anzeige | Farbe | Was gemessen wurde | Was wahrscheinlich ist |
|---|---|---|---|
| **Zimmer zu warm** | rot | Ist-Temperatur liegt über zwei Stunden durchgehend deutlich über dem Sollwert **und** über vergleichbaren Zimmern | Thermostatkopf ist ab (das Ventil steht dann **offen**), oder das Ventil klemmt offen |
| **Ventil schließt nicht** | rot | Zimmer liegt über dem Sollwert, und das Gerät meldet über zwei Stunden durchgehend ein weit offenes Ventil | Der Antrieb fährt nicht zu, oder das Gerät ist nicht kalibriert |
| **Ventil prüfen** | gelb | Sollwert liegt über zwei Stunden durchgehend deutlich über dem Ist, Ventil meldet trotzdem geschlossen | Ventil klemmt zu, oder das Gerät ist nicht kalibriert |

**Zwei Etiketten, eine Kachel.** „Ventil schließt nicht" und „Ventil prüfen"
zählen beide in die Dashboard-Kachel **„Ventil prüfen"**. Die Kachel ist eine
Zahl für den Tagesblick — *am Ventil ist etwas*. Welche Sorte, steht am
Gerät. Entscheidung vom 12.10.2026: eine Zahl weniger, und der Handgriff ist
ohnehin derselbe.

### „Ventil schließt nicht" — warum es diesen dritten Hinweis gibt

**Weil „Zimmer zu warm" im Herbst nur die starken Fälle findet.** Am
10.10.2026 lief der Kessel, und von den beiden Köpfen, die offen klemmten,
meldete die Kachel **einen**: 027/110 mit 7,2 K über Soll und 3,7 K über dem
Median. 100/405 lag nur 3,1 K über dem Median — die Schwelle liegt bei 3,5.

Die Ursache ist die Jahreszeit: im Herbst heben die heizenden Zimmer den
Median, und der Abstand eines defekten Zimmers dazu schrumpft. Im Winter
läge derselbe Fall klar darüber.

**„Ventil schließt nicht" umgeht das**, statt die Schwelle zu senken: es
vergleicht das Gerät mit **sich selbst**. Ein funktionierendes Vicki, dessen
Zimmer über dem **eigenen** Sollwert liegt, schließt — meldet es stattdessen
zwei Stunden durchgehend ein weit offenes Ventil, arbeitet seine Regelung
nicht. Das hängt an keiner Jahreszeit und an keiner Referenz.

**Beide Hinweise ergänzen sich, keiner ersetzt den anderen:**

| Lage | Gerät meldet | Wer findet es |
|---|---|---|
| Antrieb fährt nicht zu | **offen** | „Ventil schließt nicht" |
| Kopf ab, letzte Stellung war offen | offen (veraltet) | „Ventil schließt nicht" |
| Kopf ab, letzte Stellung war **zu** | zu | **nur** „Zimmer zu warm" |
| Ventil klemmt, Antrieb meldet erfolgreich zu | zu | **nur** „Zimmer zu warm" |

Die unteren zwei Zeilen sind der Grund, warum „Zimmer zu warm" bleibt, auch
wenn es eine Weile still ist.

**Der Handgriff ist derselbe** wie bei „Zimmer zu warm" (unten), mit einem
Unterschied: bei „Ventil schließt nicht" **redet das Gerät**. Sitzt der Kopf
also auf der Halterung, ist das Rekalibrieren (`0x03`, §10e) der erste
Griff und nicht der zweite — der Antrieb muss den Ventilhub neu ausmessen,
bevor der Heizungsmonteur gerufen wird.

**Ein Gerät ohne Zimmer kann diesen Hinweis tragen** (Pool, Lager): es ist
eine Aussage über das Gerät, nicht über ein Zimmer. „Zimmer zu warm"
dagegen nicht — ein Zimmer, das es nicht gibt, kann nicht zu warm sein.

Beide nennen den gemessenen Abstand in Kelvin, zum Beispiel „Ist liegt 6,2 K
über Soll". Das ist der **knappste** Wert der zwei Stunden, nicht der
Spitzenwert — die Lage ist also mindestens so deutlich wie die Zahl sagt.

### „über vergleichbaren Zimmern" — warum da eine zweite Zahl steht

Seit Sprint 20e-b nennt „Zimmer zu warm" **zwei** Abstände:

> Ist liegt 6,2 K über Soll und **4,1 K über vergleichbaren Zimmern
> (Median 20,0 °C)**.

Der Grund steht in einem Befund vom 07.10.2026: die Kachel meldete **14**
Geräte, echt waren zwei. Es war Herbst, der Kessel aus, und die leeren
Zimmer standen bei 22–24 °C über ihrem Sollwert von 18 °C — jedes einzelne
also „deutlich über dem Soll". Der Satz war wahr und nutzlos: **das
absolute Kriterium kann Wetter nicht von einem klemmenden Ventil
unterscheiden.**

Deshalb muss jetzt **beides** zutreffen, damit der Hinweis kommt:

1. Ist-Temperatur deutlich über dem Sollwert — wie bisher.
2. Ist-Temperatur deutlich über dem **Median der anderen Zimmer**.

Die zweite Bedingung geht mit der Jahreszeit mit. Wird das ganze Haus
wärmer, wandert der Median mit, und nur ein Zimmer, das aus der Reihe
fällt, bleibt übrig. Ein einzelnes abgefallenes Gerät fällt aus der Reihe —
Wetter nicht.

**Welche Zimmer „vergleichbar" sind, wechselt mit der Belegung.** Das ist
Absicht, und der Hinweistext sagt es jedes Mal mit:

| Im Text steht | Verglichen wurde gegen | Wann |
|---|---|---|
| „über **vergleichbaren** Zimmern" | die **nicht belegten** Zimmer | der Normalfall |
| „über **allen** Zimmern" | alle Zimmer, auch belegte | Hochsaison: zu wenige Zimmer frei |
| *(kein zweiter Abstand)* | — | zu wenige Zimmer mit Messwerten → **kein** Hinweis |

Warum nicht immer alle Zimmer: **in belegten Zimmern stellen Gäste 22–24 °C
ein.** Ein Median darüber liegt höher und hebt die Hürde genau dann, wenn
ohnehin niemand nachsieht. Deshalb sind die nicht belegten Zimmer die erste
Wahl — sie sind thermisch dieselbe Lage wie ein Zimmer mit einem defekten
Ventil, nur ohne den Defekt. Beim Rückfall auf alle Zimmer gilt ein
**größerer** Abstand (Vorgabe 4,0 K statt 3,5 K), damit der Rückfall
vorsichtiger wird und nicht empfindlicher.

**Und die Grenze, die man kennen muss:** Der Median verträgt es, wenn bis zu
**der Hälfte** der Zimmer betroffen ist. Sitzen nach einer Reinigungsrunde
auf einem Stockwerk mehr als die Hälfte der Köpfe ab, sind diese Zimmer heiß
und ziehen den Median mit hoch — dann meldet die Kachel **nichts**, obwohl
etwas ist. Das ist keine Nachlässigkeit, sondern die Eigenschaft eines
Medians; ein Test hält sie fest. Praktischer Schluss: nach einer Runde, bei
der viele Köpfe abgenommen wurden, **selbst nachsehen** statt sich auf die
Kachel zu verlassen.

### „Zimmer zu warm": Handgriff

1. **Ins Zimmer gehen und das Gerät ansehen.** Sitzt der Thermostatkopf auf
   der Ventilhalterung, oder liegt er auf der Fensterbank? Das ist der
   häufigste Fall und in fünf Sekunden entschieden.
2. **Sitzt er nicht:** aufsetzen, handfest andrehen. Danach einmal
   rekalibrieren (`0x03`, siehe §10e) — der Motor muss den Ventilhub neu
   ausmessen.
3. **Sitzt er:** das Ventil klemmt mechanisch offen. Dann hilft kein
   Downlink. Ventilunterteil von Hand prüfen (Stift lässt sich eindrücken und
   federt zurück?), sonst Heizungsmonteur.
4. **Zimmer belegt?** Dann vorher nachsehen, ob gerade jemand im Zimmer ist —
   ein Handgriff am Heizkörper im belegten Zimmer gehört angekündigt.

Der Hinweis verschwindet von selbst, sobald zwei Stunden ohne die Bedingung
vergangen sind. Nach einem Handgriff also **nicht** sofort nachsehen, sondern
am nächsten Tag.

### „Ventil prüfen": Handgriff

1. **Erst rekalibrieren** (`0x03`, §10e). „Ventil meldet geschlossen" heißt
   auch bei einem nicht kalibrierten Gerät 0 %, und das ist der billigere
   Fall.
2. **Hilft das nicht:** Ventilunterteil prüfen. Ein Stift, der sich nicht
   eindrücken lässt, ist festgesetzt — das ist Heizungsmonteur-Arbeit und
   kein Thermostat-Problem.
3. **Gegenprobe, wenn das Zimmer trotzdem warm ist:** dann stimmt der
   Ist-Wert nicht. Der Vicki-Sensor sitzt am Heizkörper und wird von ihm
   mitgezogen; in einem Zimmer, in dem ein anderer Heizkörper heizt, kann der
   gemessene Ist-Wert weit unter der Raumtemperatur liegen.

### Ein Gerät im Lager kann „Ventil prüfen" tragen

**Das ist bekannt und akzeptiert** (Entscheidung vom 12.10.2026), und es ist
kein Fehler — aber es sieht beim ersten Mal wie einer aus.

Regel 3 und Regel 3c sind Aussagen über das **Gerät**, nicht über ein
Zimmer: „Sollwert liegt über Ist, Ventil meldet zu" und „Zimmer über Soll,
Ventil meldet offen". Beide gelten deshalb auch für Geräte **ohne
Zuordnung** — Pool und Lager. Am Tisch ist genau das die Auskunft, die ein
Eingangstest braucht.

**Die Folge:** ein Gerät, das mit eingelegten Batterien im kalten Lager
liegt, meldet womöglich Sollwert 18 °C bei einem Ist von 10 °C und ein
geschlossenes Ventil. Das erfüllt Regel 3, und die Kachel „Ventil prüfen"
zählt es mit.

| Lage | Kachel |
|---|---|
| Lager, **Batterien drin** | kann als „Ventil prüfen" erscheinen |
| Lager, **Batterien raus** | verschwindet — ohne Messwerte gibt es kein Urteil („unbekannt“) |
| Stillgelegt (`retired_at`) | verschwindet aus Liste und Kacheln |

**Was zu tun ist: nichts.** Wer ein Gerät im Lager in der Kachel findet,
prüft die Spalte Zimmer — ist sie leer, liegt es im Pool und der Hinweis
betrifft kein Zimmer. Die Alternative wäre, Regel 3 auf zugeordnete Geräte
zu beschränken, und damit verlöre der Eingangstest am Tisch sein
brauchbarstes Kriterium.

**Nicht verwechseln mit „Zimmer zu warm":** der Hinweis gilt **nur** für
Geräte mit Zuordnung (Sprint 20e-c). Ein Zimmer, das es nicht gibt, kann
nicht zu warm sein.

### Wenn ein Hinweis zu oft kommt

Das ist kein Kosmetikproblem. Ein Hinweis, den man nach zwei Wochen übergeht,
überwacht nichts — und bei „Zimmer zu warm" ist er der Ersatz für einen
abgeschalteten Melder. Also lieber nachjustieren als ignorieren.

Die vier Werte stehen in der Umgebung des api-Containers, nicht in der
Oberfläche:

| Variable | Vorgabe | Wirkung |
|---|---|---|
| `ROOM_TOO_WARM_DELTA_K` | `5.0` | ab wie viel Kelvin über dem Soll „Zimmer zu warm" gilt |
| `VALVE_STUCK_DELTA_K` | `3.0` | ab wie viel Kelvin unter dem Soll „Ventil prüfen" gilt |
| `VALVE_STUCK_OPENNESS_MAX` | `0` | bis zu welcher Ventilöffnung in Prozent „geschlossen" gilt |
| `VALVE_WINDOW_H` | `2` | Fensterlänge beider Regeln in Stunden |
| `ROOM_REL_DELTA_K` | `3.5` | ab wie viel Kelvin über dem Median der **nicht belegten** Zimmer (20e-b) |
| `VALVE_OPEN_MIN_PCT` | `80` | ab welcher gemeldeten Ventilöffnung „Ventil schließt nicht" gilt (20e-c) |
| `VALVE_NOT_CLOSING_DELTA_K` | `2.0` | ab wie viel Kelvin über dem **eigenen** Sollwert, dazu (20e-c) |
| `ROOM_REL_DELTA_ALL_K` | `4.0` | dasselbe beim Rückfall auf **alle** Zimmer; darf nicht kleiner sein als der Wert darüber |
| `REF_MIN_ROOMS` | `5` | wie viele Zimmer die Referenz mindestens braucht; darunter **kein** Hinweis |

**Die beiden Deltas sind absichtlich verschieden** (AE-74): der Vicki-Sensor
verzerrt nur in Richtung „zu warm", deshalb braucht diese Richtung mehr
Abstand. Wer sie gleichsetzt, bekommt „Zimmer zu warm" in halb leeren
Zimmern.

**`ROOM_REL_DELTA_K` ist gemessen, nicht geschätzt.** Am 08.10.2026 lag der
Median der 44 nicht belegten Zimmer bei 21,7 °C; von 15 absolut gemeldeten
Geräten blieb mit 3,0 K genau **eines** übrig, und das lag bei exakt 3,0.
Deshalb 3,5: eine Schwelle, die einen bekannten Fall genau trifft, ist keine
Schwelle. Wer sie senkt, holt sich diesen Fall zurück.

**Nach zwei Wochen Heizperiode nachjustieren.** Kommen im Frühjahr wieder
Fehlalarme, ist `ROOM_REL_DELTA_K` die Schraube — nicht
`ROOM_TOO_WARM_DELTA_K`. Die erste geht mit dem Wetter mit, die zweite
nicht.

**Die beiden 20e-c-Werte sind gemessen und sitzen nicht knapp:** am
10.10.2026 meldeten die zwei defekten Köpfe durchgehend **100 %** bei 7,2
bzw. 6,1 K über dem Sollwert. Zwischen 80 und 100 liegen also 20 Punkte
Luft, zwischen 2 und 6 K vier Kelvin. Ein Nachjustieren ist hier
unwahrscheinlich nötig — und `VALVE_NOT_CLOSING_DELTA_K` muss **kleiner**
bleiben als `ROOM_TOO_WARM_DELTA_K`, sonst startet die API nicht.

Ändern wie bei den Batterie-Schwellen (§10q):

**SSH (heizung-test bzw. heizung-main, root):**

```bash
cd /opt/heizung-sonnblick
# Wert in die .env eintragen oder ändern:
grep -n "ROOM_TOO_WARM_DELTA_K" .env || echo "ROOM_TOO_WARM_DELTA_K=6.0" >> .env
docker compose -f infra/deploy/docker-compose.prod.yml up -d api celery_worker celery_beat
```

Das `-f` ist nicht optional (§5.78). Es müssen **alle drei** Container neu
starten: die Werte werden beim Hochfahren gelesen.

**Danach prüfen**, dass die API wirklich läuft:

```bash
docker compose -f infra/deploy/docker-compose.prod.yml logs --tail 20 api | grep -i "valve\|error\|Uvicorn running"
```

Ein unsinniger Wert (Delta 0 oder negativ, Ventil-Prozent über 100,
Fenster 0) lässt die API **nicht starten** — der Fehler steht dann im Log.
Das ist Absicht: eine Konfiguration, die stumm das Falsche tut, ist
schlimmer als eine API, die beim Hochfahren meckert.

### Welche Geräte gerade einen Hinweis tragen

Ohne Oberfläche, direkt in der Datenbank — nützlich, wenn man eine Liste zum
Mitnehmen braucht. Das Urteil selbst entsteht erst beim Lesen, die Abfrage
baut es deshalb nach:

**SSH (Server, root):**

```bash
docker compose -f infra/deploy/docker-compose.prod.yml exec -T db psql -U heizung -d heizung -c "
SELECT d.label, d.dev_eui,
       count(*) AS messwerte,
       bool_and(sr.setpoint >= sr.temperature + 3.0 AND sr.valve_position <= 0) AS ventil_klemmt,
       bool_and(sr.temperature >= sr.setpoint + 5.0) AS zu_warm
FROM device d
JOIN sensor_reading sr ON sr.device_id = d.id
WHERE d.retired_at IS NULL
  AND sr.time >= now() - interval '2 hours'
  AND sr.setpoint IS NOT NULL
  AND sr.temperature IS NOT NULL
GROUP BY d.id, d.label, d.dev_eui
HAVING count(*) >= 6
   AND (bool_and(sr.setpoint >= sr.temperature + 3.0 AND sr.valve_position <= 0)
        OR bool_and(sr.temperature >= sr.setpoint + 5.0))
ORDER BY d.label;"
```

Die Zahlen `3.0`, `5.0`, `0` und `6` in der Abfrage sind die Vorgabewerte.
Wer die Schwellen geändert hat, muss sie hier mit ändern — die Abfrage liest
die Einstellungen nicht. Die `6` ist die Mindest-Stichprobe: unter sechs
Messwerten in zwei Stunden gibt es kein Urteil, sondern „unbekannt".

### Was die Hinweise NICHT sagen

- **Nicht, ob das Gerät online ist.** Das steht auf der Health-Achse
  („Geräte online", `health_state`). Ein Gerät, das schweigt, trägt keinen
  Ventil-Hinweis — es hat zu wenige Messwerte und ist damit „unbekannt", und
  „unbekannt" rendert nichts.
- **Nicht, ob der Montage-Status stimmt.** Die Pille „Montiert" oben auf der
  Geräteseite kommt seit 20e aus dem Montage-Nachweis und kann „Montiert"
  sagen, während die Kachel „Fenster + Backplate" weiter unten „abgenommen"
  zeigt. Das ist kein Widerspruch: oben steht das Urteil, unten der Rohwert
  des letzten Frames. Die Kachel ist entsprechend gekennzeichnet.
- **Nicht, dass es dringend ist.** Beide Hinweise brauchen zwei Stunden, bis
  sie erscheinen, und verschwinden genauso langsam. Für die Frage „läuft die
  Steuerung gerade" ist der Engine-Trace zuständig (§10l).

### Die Kachel „Geräte online" zählt Zimmergeräte (ab 14.10.2026)

**„101 von 101" heißt: jedes zugeordnete Gerät meldet sich.** Gezählt
werden nur Geräte, die einer Heizzone zugeordnet sind — also die, von denen
ein Zimmer abhängt. Darunter steht, wie viele im **Lager** liegen
(„3 im Lager"); diese Zeile färbt die Kachel **nicht** und fehlt, wenn das
Lager leer ist.

Vorher zählte der Nenner das Lager mit: aus „101 von 101" wurde
„101 von 104", und weil ein Ersatzteil ohne Batterie zu Recht nicht online
ist, stand die Kachel **dauerhaft auf Gelb**. Eine Warnung, die immer
leuchtet, sagt nichts mehr.

**Gelb heißt jetzt wieder etwas:** ein zugeordnetes Gerät meldet sich
nicht. Dann auf `/devices` nachsehen, Sortierung „Fehlerstatus" (§10r).

**Der Preis, und er ist bewusst in Kauf genommen:** wer ein Gerät vom
Zimmer löst und **kein** Ersatzgerät zuordnet, verschwindet aus Zähler
**und** Nenner — die Kachel bleibt grün, obwohl der Heizkörper unversorgt
ist. Vorher wäre er als „silent" im Nenner aufgefallen.

> **Regel für den Tausch:** erst das Ersatzgerät zuordnen, dann das alte
> lösen. Wer unterbrechen muss, schreibt sich das Zimmer auf — die Kachel
> erinnert nicht daran.

Sichtbar bleibt es trotzdem: `/devices` zeigt Geräte ohne Zone als
„— Reserve-Pool", und das Zimmer hat im Reiter „Geräte" dann keine Zeile.

**Querverweise:** §10e (Downlinks von Hand, inkl. Rekalibrieren), §10h.4
(Eingangstest, Ventilkriterium), §10o (Batterie wechseln — dieselbe Form),
§10q (Batterie-Schwellen ändern — dasselbe Vorgehen), §10j (Tausch und
Lösen — der Preis oben), §10r (zeigt die Oberfläche alles), AE-74 (die
Entscheidung und die 5-K-Begründung).

---

## 10u. Stand zurückdrehen — Schritt für Schritt (H-6, Sprint 20g)

**Wofür das gut ist.** Ein Merge hat etwas gebrochen, und die Heizung läuft.
Sie setzen den Server auf einen früheren Stand zurück, ohne auf einen Fix zu
warten. Der Rückfall hält, bis Sie ihn aufheben — der Timer überschreibt ihn
**nicht**.

**Was dabei zurückgeht:** der Programmcode (beide Images) **und** der
Working-Tree, also auch Compose-Datei, Caddyfiles, ChirpStack-Konfiguration
und Mosquitto-Config. Das muss zusammen gehen: alte Container mit neuer
Compose-Datei ist ein Zustand, den niemand getestet hat.

**Lesen Sie zuerst Schritt 0.** Es gibt zwei Fälle, in denen ein Rückfall
nicht zulässig ist, und beide sind von außen nicht zu sehen.

**Lesen Sie diese Anleitung nicht von der Platte des Servers.** Der
Working-Tree geht mit zurück, und mit ihm `docs/RUNBOOK.md` — mitten im
Handgriff wäre der Text verschwunden, den Sie gerade befolgen. Nehmen Sie
GitHub, diesen Chat oder einen Ausdruck.

---

### Schritt 0a — Kennt das Ziel-Skript den Pin? (Pflicht)

**Der Timer startet das Deploy-Skript aus dem Working-Tree** — und der
Working-Tree geht beim Pin mit zurück. Zeigt der Pin auf einen Commit von
**vor** dem 09.10.2026, liegt dort ein `deploy-pull.sh` **ohne** Pin-Logik.
Beim nächsten Tick läuft dann das alte Skript, ignoriert den Pin und zieht
wieder den Branch-Kopf: **der Rückfall hebt sich nach fünf Minuten selbst
auf.**

Das ist der unangenehmste Fall in diesem Abschnitt, weil er *leise* ist. Der
Lauf von Hand meldet korrekt, Schritt 5 ist grün — und fünf Minuten später
ist der kaputte Stand zurück.

**So sehen Sie nach, ob ein Commit pin-fähig ist:**

**SSH (heizung-test bzw. heizung-main, root):**

```bash
cd /opt/heizung-sonnblick && git show <ZIEL-SHA>:infra/deploy/deploy-pull.sh | grep -q 'read_env_key PIN_SHA' && echo "PIN-FAEHIG" || echo "NICHT pin-faehig -- neueren Commit waehlen"
```

* **`PIN-FAEHIG`** → weiter mit Schritt 0b.
* **`NICHT pin-faehig`** → diesen Commit **nicht** nehmen. Pin-fähig sind
  `805c31c` und alles danach.

**Das Skript prüft das seit 09.10.2026 selbst** und bricht mit
`ABBRUCH: Ziel-Commit … ohne Pin-Logik` ab, statt einen Rückfall zu fahren,
der nicht hält. Der Befehl hier erspart Ihnen diesen Abbruch — er ist kein
Ersatz für ihn und der Abbruch keiner für ihn.

---

### Schritt 0b — Darf zurückgerollt werden? (Migrationen)

Der api-Container führt beim Start `alembic upgrade head` aus. Vorwärts
geschieht das von selbst; **rückwärts nicht.** Ein Image von vor einer
Migration startet also gegen eine Datenbank, die weiter ist als der Code.

**So sehen Sie nach, ob Migrationen im Weg sind:**

**SSH (heizung-test bzw. heizung-main, root):**

```bash
cd /opt/heizung-sonnblick && git log --oneline <ZIEL-SHA>..HEAD -- backend/alembic/versions/
```

* **Keine Ausgabe** → keine Migration dazwischen. **Weiter mit Schritt 1**,
  dieser Schritt ist damit erledigt.
* **Eine oder mehrere Zeilen** → zwei Dinge müssen stimmen, siehe unten.

#### Erstens: startet der alte Container überhaupt?

**Ja, aber erst für Ziele ab dem 09.10.2026.** Liegt eine Migration
dazwischen, steht in der Datenbank eine Revision, die das alte Image in
seinem eigenen Verzeichnis **nicht kennt**. Alembic bricht dann ab:

```
FAILED: Can't locate revision identified by '0028_global_config_pin_seen'
```

Der Entrypoint versucht es fünfmal und beendet sich. Weil api,
celery_worker und celery_beat dasselbe Image fahren und sich selbst neu
starten, wäre das Ergebnis kein halber Rückfall, sondern ein
Neustart-Karussell **ohne Oberfläche und ohne Heizungssteuerung** — im
Moment, in dem Sie zurückrollen.

Seit dem 09.10.2026 prüft der Container das vor dem Start, überspringt das
Upgrade und läuft. **Das muss im Ziel-Image drin sein**, so wie beim Pin
selbst (Schritt 0a):

```bash
cd /opt/heizung-sonnblick && git show <ZIEL-SHA>:backend/docker-entrypoint.sh | grep -q 'db_revision_check' && echo "startet" || echo "startet NICHT -- neueren Commit waehlen"
```

Das Deploy-Skript bricht in diesem Fall von selbst ab, statt den Stack ins
Karussell zu schicken. Der Befehl hier erspart Ihnen den Abbruch.

#### Zweitens: läuft der alte Stand auch fachlich?

**Nur über *additive* Migrationen.** Dass der Container startet, heißt
nicht, dass er arbeiten kann.

Bei einer **additiven** Migration ist es harmlos: eine neue, leere Spalte
liest der alte Code nicht, und er stört sich nicht an ihr. Bei einer
**nicht-additiven** — Spalte entfernt, umbenannt, nachträglich `NOT NULL`,
Enum-Wert gestrichen, Typ oder `CHECK` verengt — ist es nicht harmlos: der
alte Code sucht etwas, das es nicht mehr gibt. Er startet dann und
scheitert später an der Abfrage, also an einer Stelle, an der niemand den
Zusammenhang zum Rückfall sieht.

Jede Zeile aus dem `git log` oben im zugehörigen Pull-Request nachlesen.
Seit Sprint 20g trägt jeder PR die Zeile `Migration additiv: ja/nein`.
Steht dort **nein** oder fehlt die Zeile, **nicht per Pin zurückrollen** —
dann ist es ein Handgriff mit `alembic downgrade`, und der gehört
besprochen.

---

### Schritt 1 — Ziel-Commit wählen

**SSH (Server, root):**

```bash
cd /opt/heizung-sonnblick && git log --oneline -15
```

Nehmen Sie den letzten Stand, der lief. Die siebenstellige Kurzform links ist
der Wert, den Sie brauchen — zum Beispiel `805c31c`.

Seit H-6 hat **jeder** Commit auf `develop` ein Image: berührt ein Commit ein
Image nicht, hängt der Build-Workflow den Tag des Vorgängers um, statt neu zu
bauen. Die Liste ist also nicht löchrig — aber sie reicht weiter zurück, als
Sie zielen dürfen: **nur Commits ab `805c31c` sind pin-fähig** (Schritt 0a),
und liegt eine **Migration** dazwischen, muss das Ziel zusätzlich den
Revisions-Vorcheck mitbringen — den gibt es ab `09.10.2026` (Schritt 0b).
Image, Pin-Fähigkeit und Migrations-Lage müssen zusammen stimmen.

---

### Schritt 2 — Prüfen, dass es das Image gibt

**Vor** dem Pin, nicht danach. Fehlt das Image, bricht der Deploy ab und der
Server bleibt auf dem alten (kaputten) Stand — der Rückfall wäre dann nur
halb passiert.

**SSH (Server, root):**

```bash
for i in heizung-api heizung-web; do printf '%s: ' "$i"; docker manifest inspect ghcr.io/rexei123/$i:develop-<ZIEL-SHA> >/dev/null 2>&1 && echo vorhanden || echo FEHLT; done
```

Beide müssen `vorhanden` melden. Fehlt eines, ist der Build zu diesem Commit
nicht gelaufen — nehmen Sie den Commit davor.

---

### Schritt 3 — Pin setzen

**SSH (Server, root):**

```bash
cd /opt/heizung-sonnblick/infra/deploy && [ -n "$(tail -c1 .env)" ] && printf '\n' >> .env; grep -q '^PIN_SHA=' .env && sed -i "s|^PIN_SHA=.*|PIN_SHA=<ZIEL-SHA>|" .env || echo "PIN_SHA=<ZIEL-SHA>" >> .env; grep -c '^PIN_SHA=' .env; grep '^PIN_SHA=' .env
```

Die Ausgabe muss **genau `1`** sein und danach `PIN_SHA=<ZIEL-SHA>`.

**Bei `0` oder `2` abbrechen** und die Datei von Hand ansehen
(`cat .env`), bevor Sie weitermachen:

* **`2`** → zwei `PIN_SHA`-Zeilen. Gefährlich, weil das Skript die
  **letzte** liest: Sie würden einen anderen Stand fahren als den, den Sie
  gerade eingetragen haben.
* **`0`** → der Eintrag ist in der letzten Zeile gelandet, statt eine neue
  zu bilden (`STAGE=testPIN_SHA=…`). Ursache ist eine `.env` **ohne
  Zeilenumbruch am Ende**; `echo >>` hängt dann direkt an. Das `tail -c1`
  am Anfang des Befehls setzt den Umbruch vorher — aufgefallen bei der
  Übung am 09.10.2026, davor fehlte er.

Der Befehl ersetzt einen vorhandenen Eintrag und legt keinen zweiten an.

---

### Schritt 4 — Deploy anstoßen, ohne auf den Timer zu warten

**SSH (Server, root):**

```bash
systemctl start heizung-deploy-pull.service && sleep 20 && tail -25 /var/log/heizung-deploy.log
```

**Läuft gerade ein Eingangs- oder Montagetest**, überspringt der Lauf sich
selbst (§10p) und schreibt `UEBERSPRUNGEN` ins Log. Das ist richtig so — ein
Deploy mitten in einem Lauf lässt ein Gerät mit ausstehendem Downlink zurück.
Dann erst den Test beenden, danach diesen Schritt wiederholen.

**Steht im Log `pull fehlgeschlagen` für den Tag, den Sie gerade wollen**,
und haben Sie **kurz vorher gemergt**: dann läuft der Build in GitHub noch.
Das ist kein Fehler des Pins, sondern ein Wettlauf — der Timer zieht alle
fünf Minuten, der Build braucht zwei bis vier Minuten. Der Lauf bricht
dabei **vor** Phase 3 ab, kein Container wird angefasst. Entweder den
nächsten Timer-Lauf abwarten oder, nach `gh run watch`, diesen Schritt
wiederholen.

Aufgefallen bei der Übung am 09.10.2026 (09:56, `pull failed
develop-f7475a7`). Vor H-6 trat das nicht auf — der gleitende `develop`-Tag
zeigte dann eben noch auf das **alte** Image, der Pull gelang, und der
Server blieb still auf dem alten Stand. Der laute Abbruch ist der Fortschritt.

---

### Schritt 5 — Prüfen, dass der Rückfall wirkt

Im Log aus Schritt 4 müssen **drei** Dinge stehen:

```
PIN_SHA gesetzt: <ZIEL-SHA> -> ...   Automatik aus,
IMAGE_TAG=develop-<ZIEL-SHA>
Fertig. HEAD=<voller ZIEL-SHA> IMAGE_TAG=develop-<ZIEL-SHA> api=sha256:... web=sha256:... PIN=<ZIEL-SHA>
```

Steht `ABBRUCH: PIN_SHA ... ist in diesem Repo kein Commit`, haben Sie sich
vertippt. Das Skript fällt dann **nicht** auf den neuesten Stand zurück —
richtig so, denn das wäre das Gegenteil dessen, was Sie wollten. Schritt 3
mit dem richtigen Wert wiederholen.

**Dann die Container und die Anwendung:**

```bash
docker compose -f /opt/heizung-sonnblick/infra/deploy/docker-compose.prod.yml ps
```

Alle Dienste `Up`. Das `-f` ist nicht optional (§5.0).

**Normal ist, dass *alle* Dienste neu starten** — auch `web`, auch wenn
dessen Image-Digest sich nicht geändert hat. Grund: Compose entscheidet
über den Neustart auch anhand der **Image-Referenz** (des Tags), nicht nur
anhand des Digests. Siehe AE-77 Offen; es ist kein Zeichen dafür, dass der
Rückfall nur halb gegriffen hätte.

Dann die Anwendung — **die Adresse des Servers, auf dem Sie gerade
arbeiten:**

```bash
curl -sS -o /dev/null -w '%{http_code}\n' https://heizung.hoteltec.at/
```

Auf dem Test-Server stattdessen `https://heizung.hoteltec.at/`.

`200`. Und zum Schluss die Sicht, um die es Ihnen ging — die Geräteliste oder
das Zimmer, das nicht mehr ging.

---

### Schritt 6 — Zurück zum laufenden Stand

Wenn der Fix gemergt ist: Pin leeren, Deploy anstoßen, prüfen.

**SSH (Server, root):**

```bash
cd /opt/heizung-sonnblick/infra/deploy && sed -i "s|^PIN_SHA=.*|PIN_SHA=|" .env && grep '^PIN_SHA=' .env && systemctl start heizung-deploy-pull.service && sleep 20 && tail -15 /var/log/heizung-deploy.log
```

Im Log steht danach **kein** `PIN_SHA gesetzt` mehr, und `IMAGE_TAG` zeigt
auf den aktuellen Branch-Kopf. Der Server folgt wieder `develop`.

---

### Was Sie über einen gesetzten Pin wissen müssen

**Der Server zieht keine Merges mehr.** Das ist der Zweck — und die Gefahr,
wenn man es vergisst. Zwei Dinge erinnern daran:

* Jeder Deploy-Ping trägt den Pin im Monitor-Eintrag
  (`ok: pinned to develop-… (automatik aus)`), nicht nur im Server-Log.
* Nach **sieben Tagen** kommt eine Mail an die Alarm-Adresse, danach
  wöchentlich, solange der Pin steht. Sie ist eine Erinnerung, kein Alarm:
  ein gesetzter Pin ist eine Entscheidung. Sie nennt den Commit, seit wann
  er steht und den Weg zurück (Schritt 6).

  Die Uhr beginnt bei dem **Deploy**, der den Pin wirksam gemacht hat —
  nicht beim Eintrag in die `.env`. Wird der Lauf wegen eines Eingangstests
  übersprungen (§10p), zählt erst der Lauf danach. Wandert der Pin später
  auf einen anderen Commit, läuft die Uhr **weiter**: gezählt wird, wie
  lange der Server dem Branch nicht folgt, nicht wie lange dieser eine
  Commit steht.

  Voraussetzung ist eine Alarm-Adresse unter Einstellungen. Fehlt sie,
  steht der Hinweis nur im Server-Log — dann ist die Erinnerung so viel
  wert wie das Log, in das niemand sieht.

**Ein Pin ist kein Dauerzustand.** Er hält den Betrieb am Laufen, während
jemand den Fehler behebt. Je länger er steht, desto größer wird der Sprung,
den der Server beim Lösen macht — und desto weniger weiß man, ob der Sprung
funktioniert.

---

### Was dieser Handgriff NICHT kann

* **Daten zurückdrehen.** Overrides, Belegungen, Messwerte bleiben, wie sie
  sind. Nur Code und Konfiguration gehen zurück.
* **Eine nicht-additive Migration rückgängig machen.** Siehe Schritt 0b.
* **Über die Pin-Logik hinaus zurückgehen.** Vor `805c31c` gibt es sie
  nicht, und das Skript würde sich selbst mit zurückdrehen. Siehe
  Schritt 0a.
* **Über eine Migration hinaus auf ein Image ohne Revisions-Vorcheck.**
  Der Container käme nicht hoch. Siehe Schritt 0b.
* **Einen Fehler auf dem ChirpStack-Codec beheben.** Der Codec lebt in der
  ChirpStack-Oberfläche und wird von Hand eingefügt (§5.22, §10c) — ein
  Rückfall des Repos berührt ihn nicht.
* **Etwas an den Geräten rückgängig machen.** Ein Downlink, der raus ist, ist
  raus.

**Querverweise:** §10p (Deploy-Sperre während des Eingangstests — greift auch
hier), §10q (Einstellungen ändern, dasselbe `.env`-Muster), §5.0 (`-f` bei
`docker compose`), §10n (hat der Lauf wirklich geprüft), AE-77 (die
Entscheidung hinter Pinning und Rückfallpunkt).

---

## 10v. Wann gemergt wird — das Merge-Fenster ab 18.10.2026

**Regel:** Merges nach `develop` nur **werktags zwischen 10 und 12 Uhr**.
Doku-PRs werden **gebündelt** und nicht einzeln gemergt. Ausnahme:
**Hotfix**, mit Begründung im PR-Text.

**Vorverlegt am 15.10.2026 vom 01.11. auf den 18.10.** Die erste Anreise ist
Sonntag, 18.10.2026, der Kessel läuft seit dem 15.10. Das Datum hing nie am
Kalender, sondern an der Frage, ob Gäste im Haus sind, wenn ein Deploy etwas
bricht.

**Für dieses eine Wochenende zusätzlich:** bis Freitagabend (16.10.) sind
alle offenen PRs gemergt, Abnahme ist Samstag 17.10. (§10aa), danach **nur
noch Hotfixes**.

### Warum es diese Regel gibt

Ein Merge nach `develop` ist ein Deploy auf den Server (§0.3 in CLAUDE.md).
Seit H-6 trägt jeder Commit einen eigenen Image-Tag — und Compose entscheidet
über einen Neustart auch anhand der **Image-Referenz**, nicht nur anhand des
Digests. **Folge: jeder Merge startet `api`, `web`, `celery_worker` und
`celery_beat` neu**, auch wenn sich am Programm nichts geändert hat.

Was dabei kurz aussetzt:

| Dienst | Folge des Neustarts |
|---|---|
| `web` | Die Oberfläche ist für Sekunden nicht erreichbar |
| `api` | Dasselbe, plus: ein laufender Handgriff (Tausch, Zuordnung) bricht ab |
| `celery_worker` | Ein Engine-Tick kann ausfallen. Er läuft jede Minute und ist idempotent (S2), der nächste holt es |
| `celery_beat` | Der Takt setzt für einen Zyklus aus |

Einzeln ist das nichts. In der Heizperiode mit Gästen im Haus ist es etwas
anderes, und zwar nicht wegen der Sekunden, sondern wegen des **Zeitpunkts**:
ein Deploy um 22 Uhr, der etwas bricht, wird am nächsten Morgen entdeckt.

### Warum 10 bis 12

* **Die Zimmer sind leer.** Anreise ab 14:00, Abreise bis 11:00 — zwischen
  10 und 12 ist die geringste Zahl an Gästen im Haus.
* **Es bleibt ein Arbeitstag übrig.** Bricht etwas, ist bis zum Abend Zeit
  für einen Fix oder den Rückfall nach §10u — mit jemandem am Rechner, nicht
  am Telefon.
* **Werktags**, weil am Wochenende niemand da ist, der den Rückfall
  ausführen kann.

### Doku-PRs bündeln

Ein PR, der nur `docs/`, `STATUS.md` oder `CLAUDE.md` berührt, ändert am
Programm **nichts** — und startet den Stack trotzdem neu. Mehrere solche PRs
einzeln zu mergen ist deshalb mehrfach derselbe Preis für keinen Nutzen.
Sammeln und in einem Lauf mergen.

### Ausnahme Hotfix

Ein Fehler, der im Betrieb wirkt, wartet nicht auf den nächsten Werktag. Der
PR-Text nennt dann den Grund — ein Satz genügt, aber er muss dastehen. Ohne
ihn ist in sechs Wochen nicht mehr unterscheidbar, ob die Regel bewusst
übergangen oder vergessen wurde.

### Wann die Regel wieder weggeht

Sie ist die Antwort auf eine **behebbare** Eigenschaft, nicht auf ein Gesetz.
Referenziert die Compose-Datei die Images per Digest statt per Tag (AE-77
Offen, Variante 1, ~2 h, Backlog nach dem ersten Gäste-Wochenende),
startet ein Doku-Merge
nichts mehr neu, und die Regel schrumpft auf das, was ohnehin gilt: §0.3 und
die Deploy-Sperre.

**Was die Regel NICHT ersetzt:** die Frage nach einem laufenden Montage- oder
Eingangstest (§0.3) und die Deploy-Sperre (§10p). Ein Montagegang um 10:30
ist ein Grund zu warten, auch wenn das Fenster offen ist.

**Querverweise:** CLAUDE.md §0.3 (die Frage vor jedem Merge, dort steht die
Regel ebenfalls), §10p (Deploy-Sperre), §10u (Rückfall, wenn es schiefgeht),
AE-77 §1 und Offen (der Neustart und seine Behebung).

---

## 10w. Wunschtemperatur setzen — und warum der Knopf manchmal grau ist

**Seit 14.10.2026 (Sprint 21 A2).** Auf der Zimmerseite steht oben rechts
der Knopf **„Temperatur ändern"**. Ein Klick führt in den Reiter
„Übersteuerung", dort wird der Wert je Heizzone gesetzt.

### Der Knopf ist grau — „nur bei belegtem Zimmer"

Eine Wunschtemperatur gilt nur für ein **belegtes** Zimmer. Das ist keine
Anzeige-Entscheidung, sondern die Regel dahinter: ein Übersteuern wird beim
Check-out ohnehin aufgehoben, und in einem freien Zimmer würde es gegen die
Absenkung arbeiten.

**Vorher** ließ sich das Formular öffnen und ausfüllen — abgewiesen wurde
erst nach „Anwenden". Der Grund steht jetzt davor.

**Ein Sonderfall, der vorkommen kann:** Der Belegungs-Status wird einmal pro
Minute nachgezogen. In der Minute direkt nach einem Check-in kann der Knopf
noch grau sein, obwohl der Gast schon da ist. Dann hilft **Seite neu laden**,
und wenn das nicht reicht, §10k (Status sofort synchronisieren). Umgekehrt
gilt dasselbe: unmittelbar nach dem Check-out kann er noch aktiv sein — der
Versuch wird dann mit einem Hinweis abgewiesen, und das ist richtig so.

### Was „Übersteuerung sperren" daneben tut

Derselbe Platz, aber nur als Umriss: der seltene Handgriff. Er verhindert,
dass **Gäste** am Drehring übersteuern (und hebt bestehende Übersteuerungen
auf). Nicht zu verwechseln mit dem grauen Knopf links davon — das ist der
Belegungs-Status, keine Sperre.

### „Zimmer löschen" ist umgezogen

Es steht nicht mehr in der Kopfzeile, sondern im Reiter **Stammdaten**, unten
im abgesetzten Abschnitt **„Gefahrenbereich"**. Der Bestätigungsdialog ist
unverändert. Grund: eine Kopfzeile, in der die endgültigste Handlung einer von
zwei Knöpfen ist, lädt zum Fehlgriff ein.

### Was ein Mitarbeiter sieht und was nicht

| Handgriff | Mitarbeiter | Administrator |
|---|---|---|
| Temperatur ändern (Übersteuerung) | ja | ja |
| Übersteuerung sperren / freigeben | ja | ja |
| Stammdaten speichern, Raumtyp ändern | **nein** | ja |
| Zimmer löschen | **nein** | ja |
| Gerät zuordnen, tauschen, stilllegen, lösen | **nein** | ja |

Was ein Mitarbeiter nicht darf, wird ihm seit A2 auch nicht mehr angeboten.
Die Stammdaten bleiben **lesbar**, nur der Speichern-Knopf ist gesperrt und
sagt warum.

**Wichtig für die Einordnung:** Das ist Bedienung, kein Zugangsschutz. Der
Server weist dieselben Handlungen unabhängig davon ab, auch wenn jemand den
Weg ohne Oberfläche findet (CLAUDE.md §5.30). Wer die Rollen-Zuordnung ändern
will: Einstellungen → Benutzer (nur Administrator).

**Querverweise:** §10k (`room.status` sofort synchronisieren — der
Sonderfall oben), §10t (Ventil-Hinweise auf derselben Seite), CLAUDE.md
§5.30 (Verstecken ist keine Beschränkung), §5.53 (zwei Wahrheiten beim
Belegungs-Status), AE-58 (Übersteuerung nur in belegten Zimmern).

---

## 10x. Den Verlauf eines Zimmers lesen (Sprint 21 A1)

**Seit 14.10.2026.** Zimmerseite → Reiter **„Verlauf"**. Umschalter oben
rechts: **24 Stunden** oder **7 Tage**.

### Was die Linien sind

| Linie | Bedeutung |
|---|---|
| **durchgezogen** | gemessene Ist-Temperatur der Zone |
| **gestrichelt, gleiche Farbe** | Sollwert, den **die Geräte melden** |

Je Heizzone ein Farbpaar. Zonen ohne Messwerte im Zeitraum stehen in der
Legende, aber ohne Linie — „es gibt diese Zone, sie hat nichts gemeldet".

**Der Sollwert ist eine Treppe, keine Rampe.** Er gilt bis zur nächsten
Änderung; eine schräge Linie würde einen Übergang zeigen, den es nicht
gab.

**Der Sollwert kommt vom Gerät, nicht aus der Steuerung.** Das ist
Absicht: ein Downlink, der nicht angekommen ist, bleibt damit **sichtbar**
— die Treppe springt erst, wenn das Gerät den neuen Wert bestätigt. Wer
wissen will, was die Steuerung *wollte*, sieht in den Reiter „Engine".

### Was die hinterlegten Flächen sind

| Fläche | Bedeutung |
|---|---|
| **blau hinterlegt** | Zimmer war belegt (Check-in bis Check-out) |
| **grau hinterlegt** | Nachtabsenkung war aktiv |

Stornierte Belegungen werden **nicht** hinterlegt — das Zimmer war dann
nicht belegt, und die Fläche würde den Temperaturverlauf falsch erklären.

Die Absenkungs-Zeiten stehen als Text über dem Diagramm („Absenkung
22:00–06:00 Ortszeit"). Sie kommen aus derselben Konfiguration, nach der
die Steuerung regelt (Einstellungen → Temperaturen & Zeiten), und sind in
**Ortszeit** gezeichnet — auch über die Zeitumstellung hinweg.

### Warum es keine Einzelmesswerte sind

Der Verlauf ist **zusammengefasst**: 24 Stunden in Zehn-Minuten-Schritten,
7 Tage in Stunden-Schritten. Der Text über dem Diagramm sagt, welcher
Takt gilt.

Bei vier Geräten und Zehn-Minuten-Uplinks sind eine Woche rund **4000**
Messwerte je Zimmer. Ein Diagramm mit allen zeigt die Streuung der
einzelnen Frames statt des Verlaufs. Wer einzelne Messwerte braucht:
Geräteseite, Tabelle unter dem Diagramm.

**Folge, die man kennen muss:** ein kurzer Ausschlag von wenigen Minuten
kann im 7-Tage-Bild verschwinden. Bei Verdacht erst auf 24 Stunden
umschalten, dann auf die Geräteseite.

### Eine Grenze: nach einem Gerätetausch beginnt der Verlauf neu

Beim Tausch (§10j) verliert der alte Kopf seine Zonen-Zuordnung — der neue
übernimmt sie. Die Messwerte des alten Geräts sind damit **über das Zimmer
nicht mehr erreichbar**: der Verlauf des Zimmers beginnt praktisch beim
neuen Gerät.

Die Zeilen sind **nicht gelöscht**, nur nicht mehr zugeordnet; über die
Geräteseite des alten Kopfes sind sie noch da, solange er nicht
stillgelegt und gelöscht ist.

**Ein ohne Ersatz stillgelegtes Gerät** (§10j, „Stilllegen") behält seine
Zuordnung und bleibt deshalb im Verlauf sichtbar. Das ist der Unterschied
zwischen den beiden Handgriffen, und er fällt genau hier auf.

**Querverweise:** §10j (Tausch und Stilllegen — die Grenze oben), §10t
(Ventil-Hinweise: „Zimmer zu warm" hat hier ihr Bild), §10w (Temperatur
ändern — der Sollwert-Sprung, den man danach im Verlauf sieht), CLAUDE.md
§5.65 (Ortszeit gegen UTC), §5.71 (Class A: warum ein Downlink verzögert
in der Treppe erscheint), AE-51 (eine Zone liest als Mittelwert).

---

## 10y. Nur die Geräte sehen, um die es geht (Sprint 21 A3)

**Seit 14.10.2026.** Über der Geräteliste stehen zwei Auswahlfelder:

| Feld | Was es tut |
|---|---|
| **Anzeigen** | filtert die Liste auf eine Fehlerart. Die Zahl in Klammern sagt, wie viele es sind |
| **Sortieren** | Fehlerstatus (Vorgabe) oder Bezeichnung |

Beide stehen in der Adresszeile — ein Link auf
`/devices?zeige=ventil&sort=label` zeigt genau diese Ansicht wieder. Das
ist der Weg, eine Ansicht per Nachricht weiterzugeben.

### Die Einträge und was sie bedeuten

| Eintrag | Zeigt |
|---|---|
| **Alle** | jedes aktive Gerät |
| **Nicht online (Funkstille)** | **zugeordnete** Geräte, die sich nicht melden oder unplausible Werte schicken |
| **Batterie niedrig** | Stufe „Batterie schwach" oder „Batterie niedrig" |
| **Zimmer zu warm** | der rote Ventil-Hinweis (§10t) |
| **Ventil prüfen** | „Ventil klemmt zu" **und** „Ventil schließt nicht" (§10t) |
| **Im Lager** | Geräte ohne Zimmer — Pool und Ersatzteile |

**„Nicht online" zeigt nur zugeordnete Geräte.** Ein Ersatzteil im Lager
ohne Batterie meldet sich zu Recht nicht und steht unter „Im Lager", nicht
hier. Das passt zur Kachel: die zählt seit T1 ebenfalls nur Zimmergeräte
(§10t).

### Die Kacheln sind Wege, nicht nur Zahlen

Ein Klick auf **Geräte online**, **Schwache Batterie**, **Ventil prüfen**
oder **Zimmer zu warm** öffnet die Liste mit der passenden Auswahl. Die
klickbaren Kacheln heben sich beim Darüberfahren ab; die übrigen
(Belegte Zimmer, Ø Raumtemperatur, Aktive Übersteuerungen, Fenster offen,
Letzter Algorithmen-Lauf) führen nirgends hin, weil sich dort keine Zahl in
eine Geräteliste auflöst.

### Zwei Zahlen, die sich um Sekunden unterscheiden können

Die Kachel rechnet in der Datenbank, die Auswahl zählt in der geladenen
Liste. Beide fragen dasselbe, aber zu unterschiedlichen Zeitpunkten — nach
einem Statuswechsel kann die Kachel „2" sagen und die Liste drei Zeilen
zeigen, bis **Aktualisieren** gedrückt oder die Seite neu geladen ist.

Das ist Absicht: die Zahl in Klammern kommt aus **derselben** Liste, aus
der die Tabelle rendert. Käme sie aus der Kachel-Abfrage, stünden Zahl und
Tabelle für verschiedene Datenstände, und das fiele niemandem auf.

**Wenn der Unterschied bleibt** (nach Aktualisieren immer noch verschieden),
ist das ein Befund und kein Anzeigefehler — dann §10r.

### „Kein Gerät in dieser Auswahl"

Steht das da, ist die Auswahl leer — **nicht** die Liste. Der Knopf „Alle
Geräte zeigen" führt zurück. Eine Adresse mit einem unbekannten
`?zeige=`-Wert zeigt ebenfalls alle Geräte, nicht nichts: eine leere
Tabelle sähe aus wie „kein Gerät betroffen".

**Querverweise:** §10t (die Hinweise selbst und die Kachel „Geräte
online"), §10r (zeigt die Oberfläche alles — wenn die Zahlen dauerhaft
auseinanderliegen), §10o (Batterie), CLAUDE.md §5.53 (zwei Quellen für
eine Zahl).

---

## 10z. Wer darf was — das Gate-Inventar (Sprint 22, 14.10.2026)

**Geprüft am 14.10.2026 gegen `085c73f` (develop) für die Server-Seite und
gegen Sprint 22 PR 1-3 für die Oberfläche. Umfang: alle 33 schreibenden
Endpunkte in `backend/src/heizung/api/v1/` und alle 18 Seiten in
`frontend/src/app/`. Endpunkte, die nach diesem Stand dazukommen, sind
hier nicht erfasst** (CLAUDE.md §5.79: ein Inventar gilt nur für den
Code-Stand, den es gesehen hat).

**Anlass:** zwei Befunde aus Ihrer Sichtprobe vom 14.10. — als Mitarbeiter
waren der Sommermodus-Schalter und „Zone löschen" sichtbar.

### Das Wichtigste in zwei Sätzen

**Serverseitig war und ist nichts offen.** Beide Befunde waren
Oberflächen-Fehler: ein Knopf, der nach dem Klick mit „403 — keine
Berechtigung" endet. Kein Mitarbeiter konnte den Sommermodus schalten oder
eine Zone löschen; der Server weist das ab, auch wenn jemand die Adresse
von Hand eingibt.

### Die Zählung serverseitig

| Gate | Anzahl | Was |
|---|---|---|
| `require_admin` | 23 | Stammdaten, Konfiguration, Szenarien, Geräte, Benutzer |
| `require_mitarbeiter` | 6 | Belegungen (3), Übersteuerung setzen/aufheben, Sperre umschalten |
| `require_real_user` | 1 | eigenes Passwort ändern |
| `X-Webhook-Token` | 1 | `POST /integrations/occupancy-import` (mailparser) |
| bewusst offen | 2 | `POST /auth/login`, `POST /auth/logout` |

### Seite für Seite

„Sieht Mitarbeiter" meint den Stand **nach** Sprint 22. „lesbar" heißt:
die Seite und ihre Werte sind sichtbar, das Speichern ist gesperrt und
nennt den Grund.

| Seite | Knopf / Feld | Endpunkt | Gate | Sieht Mitarbeiter |
|---|---|---|---|---|
| **Dashboard** | — | — | — | ja, vollständig |
| **Zimmerübersicht** | „Zimmer anlegen" | `POST /rooms` | admin | **nein** |
| **Zimmer → Stammdaten** | „Aktualisieren" | `PATCH /rooms/{id}` | admin | lesbar |
| **Zimmer → Stammdaten** | „Zimmer löschen" (Gefahrenbereich) | `DELETE /rooms/{id}` | admin | **nein** |
| **Zimmer → Kopfzeile** | „Temperatur ändern" | `POST /rooms/{id}/overrides` | mitarbeiter | **ja**, bedienbar |
| **Zimmer → Kopfzeile** | „Übersteuerung sperren" | `PATCH /rooms/{id}/override-block-state` | mitarbeiter | **ja**, bedienbar |
| **Zimmer → Übersteuerung** | „Anwenden" / „Aufheben" | `POST`/`DELETE …/overrides` | mitarbeiter | **ja**, bedienbar |
| **Zimmer → Heizzonen** | Zonenname (Stift) | `PATCH /heating-zones/{id}` | admin | **nein** |
| **Zimmer → Heizzonen** | „Neue Heizzone" | `POST /heating-zones` | admin | **nein** |
| **Zimmer → Heizzonen** | „Zone löschen" | `DELETE /heating-zones/{id}` | admin | **nein** |
| **Zimmer → Geräte** | „Gerät zuordnen" / „Lösen" | `PUT`/`DELETE …/heating-zone` | admin | **nein** |
| **Zimmer → Geräte** | „Tauschen" / „Stilllegen" | `POST …/replace/from-pool`, `…/retire` | admin | **nein** |
| **Zimmer → Verlauf / Engine** | — | — | — | ja, vollständig |
| **Belegungen** | Anlegen / Ändern / Stornieren | `POST`/`PATCH`/`DELETE /occupancies` | mitarbeiter | **ja**, bedienbar |
| **Thermostate (Liste)** | Bezeichnung (Stift) | `PATCH /devices/{id}` | admin | **nein** |
| **Thermostate (Liste)** | „Gerät hinzufügen" | → Pairing | admin | **nein** |
| **Thermostate → Detail** | Bezeichnung (Stift) | `PATCH /devices/{id}` | admin | **nein** |
| **Thermostate → Detail** | Hardware-Nummer (Stift) | `PATCH /devices/{id}` | admin | **nein** |
| **Thermostate → Pairing** | ganzer Assistent | `POST /devices`, `PUT …/heating-zone`, `PATCH /devices/{id}` | admin | **nein** (Schranke am Eingang) |
| **Szenarien** | „Sommermodus" ein/aus | `POST /scenarios/{code}/activate`/`deactivate` | admin | Zustand lesbar, Schalter **nein** |
| **Raumtypen** | Anlegen / Ändern / Löschen | `POST`/`PATCH`/`DELETE /room-types` | admin | lesbar |
| **Temperaturen & Zeiten** | Werte speichern | `PATCH /rule-configs/global` | admin | lesbar |
| **Einstellungen → Hotel** | „Speichern" | `PATCH /global-config` | admin | lesbar |
| **Einstellungen → API & Webhooks** | Erwartungs-Uhrzeit | `PATCH /global-config` | admin | lesbar (Import-Status ist eine Mitarbeiter-Frage) |
| **Einstellungen → Benutzer** | Anlegen / Rolle / Passwort / Löschen | `POST`/`PATCH`/`DELETE /users`, `…/reset-password` | admin | **nein** — Seite ausgeblendet |
| **Einstellungen → Saison** | — (in Vorbereitung) | — | — | ja, leer |
| **Einstellungen → Gateway** | — (in Vorbereitung) | — | — | ja, leer |
| **Profile** | — (in Vorbereitung) | — | — | ja, leer |
| **Analyse → Temperaturverlauf** | — (in Vorbereitung) | — | — | ja, leer |
| **Passwort ändern** | „Speichern" | `POST /auth/change-password` | real_user | **ja**, für das eigene Konto |
| *(keine Seite)* | mailparser-Eingang | `POST /integrations/occupancy-import` | `X-Webhook-Token` | — |

### Warum „Benutzer" die einzige ausgeblendete Seite ist

Weil dort für einen Mitarbeiter **nichts zu lesen** ist: fremde
E-Mail-Adressen, Rollen, Aktiv-Kennzeichen. Deshalb ist schon das Lesen
serverseitig `require_admin` — die einzige Ausnahme von „sehen darf jeder
Angemeldete".

Die **Konfigurations-Seiten bleiben sichtbar und lesbar**, und das ist
Absicht: ab wann wird abgesenkt, ist die Belegungsliste von heute
angekommen — das ist Betriebswissen, und eine verschwundene Seite erzeugt
die Frage „wo ist das hin?" statt der Antwort „das darf ich nicht ändern".
Seit Sprint 22 sagen die Seiten das selbst.

### Was dieses Inventar nicht ist

**Kein Zugangsschutz.** Ein ausgeblendeter Knopf ist Bedienung. Abgewiesen
wird serverseitig, und zwar auch dann, wenn jemand den Knopf nie gesehen
hat (CLAUDE.md §5.30). Wenn Sie wissen wollen, ob jemand etwas **konnte**,
ist die Antwort die Gate-Spalte — nicht die letzte.

### Wenn Sie eine Stelle finden, die hier fehlt

Dann ist das ein Befund und kein Versehen Ihrerseits. Zwei Fragen
beantworten ihn:

1. **Was passiert nach dem Klick?** Kommt „403" oder „keine Berechtigung",
   ist es ein Oberflächen-Fehler wie die beiden vom 14.10. — unangenehm,
   aber ohne Wirkung.
2. **Passiert etwas?** Dann ist es ein fehlendes Gate, also S1: sofort
   melden, nicht auf den nächsten Sprint warten.

**Querverweise:** `frontend/src/lib/auth/rechte.ts` (jede Funktion nennt
das Gate, das sie spiegelt, mit Datei und Zeile), CLAUDE.md §5.30 (alle
Endpunkte absichern, nicht nur die mutierenden), §5.79 (ein Inventar gilt
nur für den Stand, den es gesehen hat), §5.77 (ein Vermerk über den
Code-Zustand verfällt), `docs/features/2026-10-14-sprint22-rollen.md` (der
Sprint-Brief mit den zehn Lücken und ihren Tasks).

---

## 10aa. Abnahme vor den ersten Gästen — Checkliste (17.10.2026)

**Anlass:** Erste Gäste ab Sonntag 18.10.2026, Kessel läuft seit 15.10.
Diese Liste ist für **einen** Durchgang am Samstag gedacht, in dieser
Reihenfolge, und sie dauert mit Abfragen rund 20 Minuten.

**Jede Abfrage ist zum Kopieren fertig.** Sie enthalten keine Zugangsdaten
— `$POSTGRES_USER` und `$POSTGRES_DB` kommen aus der `.env` auf dem Server.

### Vorbereitung: einmal pro Sitzung

**SSH (heizung-test, root):**

```bash
cd /opt/heizung-sonnblick/infra/deploy && . ./env-neu.sh && ENV_LESEN && echo "DB=$POSTGRES_DB USER=$POSTGRES_USER"
```

Zeigt die Zeile `DB=… USER=…`, ist alles geladen. Zeigt sie `DB= USER=`,
liegt die `.env` nicht dort — dann nicht weiterraten, sondern melden.

Alle folgenden Abfragen laufen über diese Hülle (das `-f` ist nicht
optional, §5.78):

```bash
SQL() { docker compose -f /opt/heizung-sonnblick/infra/deploy/docker-compose.prod.yml exec -T db psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -P pager=off -c "$1"; }
```

### Schritt 0 — Rückfallpunkt notieren (vor allem anderen)

**SSH (heizung-test, root):**

```bash
cd /opt/heizung-sonnblick && git rev-parse --short HEAD && git log -1 --format='%ci %s'
```

**Diesen SHA aufschreiben.** Er ist der Stand, auf den RUNBOOK §10u
zurückdreht, wenn am Wochenende etwas bricht. Ohne ihn fängt der Rückfall
mit einer Suche an — und zwar in dem Moment, in dem niemand Zeit dafür hat.

### Schritt 1 — Melden sich alle zugeordneten Geräte?

**Soll: `still` = 0.** Geräte im Lager sind nicht dabei (sie haben keine
Zone und sollen sich nicht melden).

```bash
SQL "SELECT count(*) AS zugeordnet, count(*) FILTER (WHERE letzte > now() - interval '30 minutes') AS frisch, count(*) FILTER (WHERE letzte IS NULL OR letzte <= now() - interval '30 minutes') AS still FROM (SELECT d.id, max(sr.time) AS letzte FROM device d LEFT JOIN sensor_reading sr ON sr.device_id = d.id WHERE d.retired_at IS NULL AND d.heating_zone_id IS NOT NULL GROUP BY d.id) t;"
```

Ist `still` grösser als 0, zeigt diese Abfrage **welche**:

```bash
SQL "SELECT r.number AS zimmer, z.name AS zone, d.id, d.label, max(sr.time) AS letzter_frame, now() - max(sr.time) AS abstand FROM device d JOIN heating_zone z ON z.id = d.heating_zone_id JOIN room r ON r.id = z.room_id LEFT JOIN sensor_reading sr ON sr.device_id = d.id WHERE d.retired_at IS NULL GROUP BY r.number, z.name, d.id, d.label HAVING max(sr.time) IS NULL OR max(sr.time) <= now() - interval '30 minutes' ORDER BY abstand DESC NULLS FIRST;"
```

**Was 30 Minuten bedeuten:** ein Vicki meldet sich von selbst etwa
viertelstündlich. Ein Gerät, das 30 Minuten schweigt, hat zwei Takte
verpasst. Drei Stunden sind die Schwelle, bei der getauscht wird (§10o) —
am Abnahmetag ist jedes stille Gerät ein Befund, auch wenn es die drei
Stunden noch nicht erreicht hat.

### Schritt 2 — Sitzt jedes Gerät auf seinem Ventil?

**Soll: `ohne_nachweis` = 0 und die zweite Abfrage leer.**

```bash
SQL "SELECT count(*) FILTER (WHERE mounted_confirmed_at IS NOT NULL) AS mit_nachweis, count(*) FILTER (WHERE mounted_confirmed_at IS NULL) AS ohne_nachweis FROM device WHERE retired_at IS NULL AND heating_zone_id IS NOT NULL;"
```

Der **Nachweis** (`mounted_confirmed_at`, Sprint 20e) ist einmalig: er wird
gesetzt, sobald ein Frame `attached_backplate=true` **und** eine
Ventilstellung über 0 zeigt. Er sagt „war montiert", nicht „ist montiert".
Deshalb die zweite Abfrage — sie liest den **jüngsten** Frame:

```bash
SQL "SELECT r.number AS zimmer, d.id, d.label, j.time AS letzter_frame, j.attached_backplate FROM device d JOIN heating_zone z ON z.id = d.heating_zone_id JOIN room r ON r.id = z.room_id JOIN LATERAL (SELECT sr.time, sr.attached_backplate FROM sensor_reading sr WHERE sr.device_id = d.id AND sr.attached_backplate IS NOT NULL ORDER BY sr.time DESC LIMIT 1) j ON TRUE WHERE d.retired_at IS NULL AND j.attached_backplate IS FALSE ORDER BY r.number;"
```

Jede Zeile hier ist ein Gerät, das sich **gerade** als abgenommen meldet —
Heizkörper offen, Zimmer heizt ungebremst. Das ist der Befund, für den es
Regel 3b gibt (§10t).

### Schritt 3 — Steht an jedem Gerät der Sollwert der Engine?

**Soll: leer.** Die Abfrage zeigt nur Abweichungen ab 0,5 K.

```bash
SQL "WITH gemeldet AS (SELECT DISTINCT ON (device_id) device_id, setpoint, time FROM sensor_reading WHERE setpoint IS NOT NULL ORDER BY device_id, time DESC), gesendet AS (SELECT DISTINCT ON (device_id) device_id, target_setpoint, sent_to_gateway_at FROM control_command WHERE sent_to_gateway_at IS NOT NULL ORDER BY device_id, sent_to_gateway_at DESC) SELECT r.number AS zimmer, d.id, d.label, g.setpoint AS am_geraet, s.target_setpoint AS von_engine, g.setpoint - s.target_setpoint AS differenz, now() - s.sent_to_gateway_at AS seit_downlink FROM device d JOIN heating_zone z ON z.id = d.heating_zone_id JOIN room r ON r.id = z.room_id LEFT JOIN gemeldet g ON g.device_id = d.id LEFT JOIN gesendet s ON s.device_id = d.id WHERE d.retired_at IS NULL AND (g.setpoint IS NULL OR s.target_setpoint IS NULL OR abs(g.setpoint - s.target_setpoint) >= 0.5) ORDER BY r.number;"
```

**Wann eine Zeile hier harmlos ist:** `seit_downlink` unter 15 Minuten. Der
Vicki holt seinen Befehl erst im Fenster nach einem eigenen Uplink ab, und
der Engine-Abgleich wartet bewusst 15 Minuten, bevor er nachsendet
(AE-76, §2cc). Dann die Abfrage in einer Viertelstunde wiederholen.

**Wann sie ein Befund ist:** `seit_downlink` über 15 Minuten, oder
`von_engine` leer (dem Gerät wurde noch nie etwas gesendet). Dann §10s.

**Was diese Abfrage vergleicht, und was nicht:** „von Engine" ist der
**zuletzt gesendete** Wert, nicht der gerade errechnete. Beide fallen im
Normalfall zusammen; unmittelbar nach einem Belegungswechsel kann die
Engine schon anders rechnen, als sie gesendet hat. Die Zeile im Zimmer
(Reiter „Engine") zeigt den errechneten Wert.

### Schritt 4 — Keine aktiven Übersteuerungen, keine Phantome

**Soll: leer** (am Samstag ist noch kein Gast da, der eine wollen könnte).

```bash
SQL "SELECT mo.id, r.number AS zimmer, mo.heating_zone_id AS zone, mo.setpoint, mo.source, mo.created_at, mo.expires_at, mo.created_by FROM manual_override mo JOIN room r ON r.id = mo.room_id WHERE mo.revoked_at IS NULL AND mo.expires_at > now() ORDER BY mo.created_at DESC;"
```

**Eine Zeile mit `source = device` oder `device_manual` ist ein Phantom**,
solange niemand am Rad gedreht hat: sie entsteht, wenn die Engine eine
Abweichung als Gastwunsch liest (Sprint 20f-b). Aufheben geht in der
Oberfläche, Zimmer → Übersteuerung → „Aufheben".

Dazu die Gegenprobe, ob die Engine in den letzten 24 Stunden Drehungen
**verworfen** hat — das ist der gesunde Fall und zeigt, dass das Gate
greift:

```bash
SQL "SELECT count(*) AS verworfen_24h FROM event_log WHERE layer = 'manual_override_blocked' AND time > now() - interval '24 hours';"
```

### Schritt 5 — Die Oberfläche, mit eigenen Augen

Nicht alles steht in der Datenbank. Am Dashboard (https://heizung.hoteltec.at):

| Kachel / Stelle | Soll am 17.10. |
|---|---|
| **Geräte online** | „N von N" ohne Gelb, Lager-Zeile darunter |
| **Zimmer zu warm** | 0 (Kessel läuft erst seit zwei Tagen, aber die Zimmer sind leer) |
| **Ventil prüfen** | 0 |
| **Schwache Batterie** | Zahl notieren — Zellen sind von September (§10h) |
| **Letzter Algorithmen-Lauf** | jünger als zwei Minuten |
| **Fußzeile** | Version ohne das Wort „Test" |
| **Belegungen** | die Liste für Sonntag ist da (§10r.1) |

### Was nach der Abnahme passiert

1. **Tag setzen** (`v0.3.0-heizperiode`) — erst nach Ihrer Freigabe,
   Pflicht-Stop 7.
2. **Merge-Fenster gilt ab Sonntag 18.10.** — werktags 10 bis 12 Uhr
   (§10v). Ab Freitagabend ohnehin nur noch Hotfixes.
3. Der SHA aus Schritt 0 bleibt notiert, bis das erste Gäste-Wochenende
   vorbei ist.

---

## 10ab. Secrets-Rotation Schritt für Schritt (B-18-2, Termin 20.10.2026, 10 Uhr)

**Anlass:** Am 19.09.2026 war der Inhalt der `.env` von heizung-test in
einem Screenshot sichtbar. Rotiert wird **nach** dem ersten
Gäste-Wochenende, am Dienstag 20.10. um 10 Uhr, mit dem Hotelier am
Rechner (Entscheidung vom 15.10.2026).

**Warum nicht vorher:** die Rotation berührt die MQTT-Passwörter, und ein
falscher Wert davon stoppt die Uplinks — also die Regelung. Am ersten
Gastwochenende ist das der teuerste mögliche Zeitpunkt. Warum es
überhaupt wartet, statt sofort zu laufen, steht in B-18-2: der Server ist
nur über Tailscale und Basic-Auth erreichbar.

**Dauer:** rund 90 Minuten für alle sieben Werte, davon etwa die Hälfte
Wartezeit auf Prüfungen. Die Rotation ist **abbrechbar nach jedem Wert** —
jeder Block steht für sich und hat seinen eigenen Rückweg.

**§10g bleibt daneben stehen.** Dort liegt das One-Shot-Skript
`rotate-secrets.sh` (drei Werte in einem Zug, Stack-Neustart am Ende).
**Am 20.10. wird es nicht benutzt**, weil es genau das überspringt, was
hier verlangt ist: die Prüfung zwischen den Schritten. Es bleibt der
schnelle Weg für den Tag, an dem niemand zusieht.

### Am Server geprüft am 20.10.2026 — drei Abweichungen

Diese Anleitung war zuerst **aus dem Repo** geschrieben
(`docker-compose.prod.yml`, `.env.example`, §10a, §10g), nicht am Server.
Schritt 0.3 wurde am Morgen des 20.10. vor der Rotation ausgeführt und hat
drei Abweichungen gezeigt. Alle drei sind unten eingearbeitet; was hier
steht, ist der **gemessene** Stand, nicht der vermutete:

| Befund | Folge für diese Anleitung |
|---|---|
| ~~`MQTT_GATEWAY_UG65_PASSWORD` existiert in der Server-`.env` **nicht**. Das Gateway läuft über Basic Station …~~ **Falsch, Korrektur 07.11.2026:** die fehlende Variable sagt nichts über die Benutzerdatenbank des Brokers. Das Gateway meldet sich als `gateway-ug65` per MQTT auf 1883 an. | ~~Schritt B3 entfällt~~ **B3 bleibt offen** und braucht einen Termin an der UG65-Oberfläche. |
| Die Bridge meldet sich bei Mosquitto als User **`chirpstack`** an (`MQTT_GATEWAY_BRIDGE_USER=chirpstack`), und `MQTT_GATEWAY_BRIDGE_PASSWORD` ist **derselbe Wert** wie `MQTT_CHIRPSTACK_PASSWORD`. | **B2 setzt beide Zeilen gemeinsam** und erzeugt die Bridge mit ihrem Init-Sidecar neu. Sonst stoppen **alle** Uplinks. |
| `CHIRPSTACK_API_KEY` existiert in der Server-`.env` **nicht**. | **A4 Teil 2 schreibt nichts in die `.env`.** Der Key wird nur beim Provisionieren gebraucht und dort in der Umgebung mitgegeben. |

**Die zweite Zeile ist die gefährlichste**, und sie wäre bei der alten
Fassung mit hoher Wahrscheinlichkeit zugeschlagen: B2 hätte den
Mosquitto-Hash für `chirpstack` neu gesetzt und `MQTT_CHIRPSTACK_PASSWORD`
nachgezogen, die Bridge hätte aber weiter mit dem **alten** Passwort
angeklopft — abgewiesen, keine Uplinks, und der Fehler sieht aus wie ein
Gateway-Ausfall. Dass sie sich denselben Mosquitto-User teilen, stand
nirgends; `.env.example` nennt `MQTT_GATEWAY_BRIDGE_USER` ohne Vorgabe,
und die Bridge-Zeile stand in der Tabelle „bewusst nicht mitrotiert“ mit
der Begründung, sie werde „womöglich gar nicht benutzt“ (§5.77 — ein
Vermerk, der mehr behauptete, als er wusste).

---

### Schritt 0 — vor dem ersten Wert (zehn Minuten)

**SSH (heizung-test, root):**

**0.0 Sitzung gegen Verbindungsabbrüche sichern.** Die Rotation läuft
rund 90 Minuten über Tailscale, und `$TS` aus Schritt 0.4 lebt nur in
dieser Shell — reißt die Verbindung, ist der Rückweg ohne den Wert
mühsamer.

```bash
tmux new -s rotation
```

Bricht die Verbindung ab: neu verbinden und `tmux attach -t rotation`. Die
Sitzung läuft weiter, `$TS` ist noch gesetzt. Am Ende `exit`.

**Woran man merkt, dass man *nicht* in tmux ist:** nach dem Neuverbinden
steht oben wieder `Last login: …`. Das ist eine **neue** Shell — dort sind
`$TS`, `SQL` und `ENV_NEU` nicht gesetzt, und ein Rückweg, der `$TS`
braucht, läuft ins Leere. Erst `tmux attach -t rotation`, dann
weiterarbeiten. Zur Kontrolle: `echo $TMUX` ist in der tmux-Sitzung
nicht leer.

**Im Windows Terminal** fühlen sich Pfeiltasten und Esc in tmux
verzögert an, weil tmux auf eine Escape-Sequenz wartet. Einmal pro
Sitzung genügt:

```bash
tmux set -g escape-time 50
```

**Befehle mit `docker compose` einzeln einfügen, nicht als Block.** Das ist
am 04.11.2026 Geld wert geworden: ein eingefügter `docker compose`-Aufruf
hat die **Folgezeilen aus derselben Einfügung verschluckt**. Sie sind
nicht ausgeführt und auch nicht sichtbar liegengeblieben — sie waren weg.

**Warum das gefährlicher ist als ein Fehler:** eine Fehlermeldung sieht
man. Hier läuft der erste Befehl, die Shell kommt zurück, und der Rest
existiert nicht mehr. **Es sieht aus wie Erfolg.** In einer Laufliste, die
Blöcke zum Kopieren anbietet, ist das die schlechteste Eigenschaft, die
ein Handgriff haben kann.

**Der Mechanismus, soweit er feststeht:** `docker compose exec` und
`docker compose run` laufen **ohne `-T`** interaktiv und ziehen die
Standardeingabe an sich — was dahinter eingefügt wurde, wird zur Eingabe
des **Containers**. Deshalb trägt in dieser Datei seit dem 04.11. jeder
`exec`-Aufruf ein `-T`.

**Nicht erklärt ist damit der beobachtete Fall**, denn dort stand ein
`docker compose restart`, und `restart` liest keine Eingabe. Die
naheliegende Erklärung ist die Fortschrittsanzeige von Compose v2, die
das Terminal für ihre Darstellung in Anspruch nimmt — **das ist eine
Vermutung und nicht nachgesehen.** Die Regel oben gilt unabhängig davon,
weil sie den Fall nicht erklären muss, um ihn zu verhindern.

**Zwei Stellen, an denen das Anhängen Absicht ist** und auch bleibt: die
Init-Sidecars werden mit `up --force-recreate --no-deps` **ohne `-d`**
gestartet, damit ihr Exit-Code sichtbar wird. Diese Aufrufe hängen sich
also absichtlich an das Terminal — und gehören damit erst recht allein
eingefügt.

**0.1 Rückfallpunkt notieren.**

```bash
cd /opt/heizung-sonnblick && git rev-parse --short HEAD
```

Aufschreiben. Dieser SHA ist der Stand, auf den §10u zurückdreht, falls
etwas anderes als ein Secret schiefgeht.

**0.2 Datenbank sichern** (zwei der Werte ändern DB-Passwörter):

```bash
/opt/heizung-sonnblick/infra/deploy/backup.sh && ls -lt /var/backups/heizung | head -3
```

Die jüngste Datei muss von heute sein. Ist sie es nicht: **abbrechen**
und §10l (Dead-Man-Checks) nachgehen, nicht rotieren.

**0.3 Bestand der `.env` prüfen — nur die Namen, keine Werte:**

```bash
cd /opt/heizung-sonnblick/infra/deploy && grep -oE '^[A-Z_]+=' .env | tr -d '=' | sort
```

Erwartet werden mindestens diese sieben Namen:

| Nr. | Name | Block |
|---|---|---|
| 1 | `SECRET_KEY` | A |
| 2 | `POSTGRES_PASSWORD` | A |
| 3 | `DATABASE_URL` (enthält Nr. 2) | A |
| 4 | `CHIRPSTACK_DB_PASSWORD` | A |
| 5 | `CHIRPSTACK_API_SECRET` | A |
| 6 | `MQTT_HEIZUNG_PASSWORD` | B |
| 7 | `MQTT_CHIRPSTACK_PASSWORD` | B |
| 8 | `MQTT_GATEWAY_BRIDGE_PASSWORD` (gleicher Wert wie Nr. 7) | B |

Dazu `MQTT_GATEWAY_BRIDGE_USER` — **kein** Geheimnis, sondern der
Benutzername, und er steht auf `chirpstack`. Er wird **nicht** geändert;
er ist nur der Beleg dafür, dass Nr. 7 und Nr. 8 denselben Mosquitto-User
betreffen:

```bash
cd /opt/heizung-sonnblick/infra/deploy && grep '^MQTT_GATEWAY_BRIDGE_USER=' .env
```

Erwartung: `MQTT_GATEWAY_BRIDGE_USER=chirpstack`. **Steht dort etwas
anderes, ist B2 unten falsch** — dann melden und nicht rotieren, denn dann
braucht die Bridge einen eigenen Hash.

**Fehlt ein Name oder steht einer da, der hier nicht steht: melden, nicht
weitermachen.** `MQTT_GATEWAY_UG65_PASSWORD` gehört **nicht** dazu — steht
die Zeile wider Erwarten doch da, ist sie ein Überrest, und dann gehört
sie geprüft statt rotiert (am 20.10. war sie nicht vorhanden).

**0.4 Backup der `.env` und der MQTT-Passwortdatei:**

```bash
cd /opt/heizung-sonnblick/infra/deploy && TS=$(date -u +%Y%m%dT%H%M%SZ) && cp -p .env ".env.bak-pre-rotation-$TS" && chmod 600 ".env.bak-pre-rotation-$TS" && cp -p ../mosquitto/config/passwd "../mosquitto/config/passwd.bak-$TS" && echo "BACKUP=$TS"
```

**Den `TS`-Wert aufschreiben.** Jeder Rückweg unten greift auf diese zwei
Dateien zu. Die Variable `$TS` bleibt in der Sitzung gültig — wer das
Terminal schließt, braucht den Wert von Hand.

**0.5 Deploy-Sperre setzen**, damit der Timer nicht mitten in der
Rotation Container neu startet:

```bash
docker compose -f /opt/heizung-sonnblick/infra/deploy/docker-compose.prod.yml exec -T redis redis-cli SET heizung:lock:inbound_test "secrets-rotation 20.10." EX 7200 && docker compose -f /opt/heizung-sonnblick/infra/deploy/docker-compose.prod.yml exec -T redis redis-cli TTL heizung:lock:inbound_test
```

Erwartung: `OK`, dann eine Zahl um `7200`.

**Der Schlüssel heißt `inbound_test`, und das ist hier bewusst
zweckentfremdet** — `deploy-pull.sh` fragt genau diesen einen Schlüssel
ab und überspringt seinen Lauf, solange er steht (§10p). Die Alternative
wäre `systemctl stop heizung-deploy-pull.timer`, und die ist semantisch
sauberer, hat aber das schlechtere Fehlerbild: ein gestoppter Timer muss
**erinnert** werden, eine TTL erinnert sich selbst. Nach zwei Stunden
verfällt die Sperre, auch wenn die Sitzung abbricht.

**0.6 Zwei Helfer und eine Ausgangsmessung:**

```bash
cd /opt/heizung-sonnblick/infra/deploy
. /opt/heizung-sonnblick/infra/deploy/env-neu.sh
ENV_NEU
SQL "SELECT max(time) AS juengster_frame, count(*) FILTER (WHERE time > now() - interval '15 minutes') AS frames_15min FROM sensor_reading;"
```

Die Zahl `frames_15min` ist der Vergleichswert für **jede** Prüfung in
Block B. Aufschreiben.

**Die Helfer stehen seit dem 04.11.2026 in einer Datei im Repo**
(`infra/deploy/env-neu.sh`) und nicht mehr als Zeile zum Kopieren hier.
Der Grund ist keine Schönheit: die alte Zeile hat an diesem Tag Caddy von
06:59 bis 07:04 in einen Crashloop geschickt. Was sie falsch gemacht hat
und warum es keine andere richtige Antwort gibt, steht gleich darunter in
„Die Env-Falle". Die Datei definiert vier Aufrufe und `SQL`:

| Aufruf | wofür |
|---|---|
| `ENV_NEU` | vor **jedem** `docker compose`. Lädt die Werte und setzt `IMAGE_TAG` auf den Stand des Servers. Sagt laut, welchen Tag |
| `ENV_LESEN` | vor einer **Abfrage**. Lädt dieselben Werte, setzt **keinen** `IMAGE_TAG` und bleibt still — damit eine Antwort, die aus einer Zahl besteht, nicht zwischen zwei Zeilen Rauschen steht |
| `ENV_BRAUCHE NAME…` | bevor ein Wert als **Argument** in einen Shell-Befehl geht. Bricht ab, wenn er fehlt — `mosquitto_passwd -b` würde sonst stillschweigend ein leeres Passwort anlegen |
| `PRUEF_HASH_UMGEBUNG NAME…` | die Prüfung, die am 04.11. gefehlt hat: sieht auf Datei **und** Umgebung, nennt keinen Wert |

Die Datei ist in `backend/tests/test_env_neu.py` geprüft, fünfzehn Fälle.
Das ist der Unterschied zu vorher: an einer Zeile in Prosa kann niemand
einen Test festmachen.

**Eine Abhängigkeit, die man einmal wissen muss:** die Datei kommt mit dem
Repo. Der Server muss auf einem Stand sein, der sie enthält — das ist
Schritt 0.1 (`git pull`), und wer ihn überspringt, bekommt bei
`. ./env-neu.sh` ein „No such file or directory". Das ist die harmlose
Fehlermeldung an dieser Stelle; die gefährliche war die alte.

---

### Die Env-Falle — der Grund für `ENV_NEU` vor jedem `compose`

**Diese Stelle hat am 20.10. rund zwei Minuten Uplinks gekostet.** Sie
gehört vor Block A gelesen, nicht nachgeschlagen.

**Und am 04.11. rund fünf Minuten Basic-Auth.** Dieselbe Stelle, ein
zweiter Mechanismus — der untenstehende Abschnitt „Die zweite Hälfte der
Falle" ist am 04.11. dazugekommen und ist der Grund, warum die Helfer
jetzt in einer Datei stehen.

`docker compose` löst `${VAR}` in der Compose-Datei **zuerst aus der
Umgebung der Sitzung** auf und erst dann aus der `.env`. Wer die Datei mit
`set -a; . ./.env` lädt, trägt ab da **Kopien** aller Werte in der Shell.
Ein `sed` schreibt dann die Datei neu, die Shell behält den **alten**
Wert, und `compose` nimmt ihn.

**Was am 20.10. passiert ist:** A3 hat `CHIRPSTACK_DB_PASSWORD` in der
Datenbank und in der `.env` geändert. `chirpstack-init` rendert seine
Konfiguration aus `POSTGRES_DSN: "postgres://chirpstack:${CHIRPSTACK_DB_PASSWORD}@…"`
(`docker-compose.prod.yml:90`) — und bekam aus der Sitzung das **alte**
Passwort. ChirpStack startete mit `db error`, die Uplinks standen, bis der
Lauf mit frisch geladener Umgebung wiederholt wurde.

**Die Regel:** nach **jedem** `sed` an der `.env` und vor **jedem**
`docker compose`-Aufruf `ENV_NEU` ausführen. Auch in den Rückwegen — dort
ist der stale Wert besonders tückisch, weil man dann glaubt,
zurückgedreht zu haben.

### Die zweite Hälfte der Falle — Werte mit Dollarzeichen (04.11.2026)

**Die erste Hälfte kostet den alten Wert. Die zweite macht aus dem Wert
eine Zahl.**

Ein bcrypt-Hash enthält Dollarzeichen. In der `.env` stehen sie
**verdoppelt**, weil `compose` die Verdopplung zu einem Zeichen auflöst
(§10ab C3 sagt das, und `docker-compose.prod.yml` auch). Lädt die
**Shell** dieselbe Datei, löst sie die Verdopplung zur
**Prozessnummer** auf. Danach trägt die Sitzung eine Zahl, `compose`
nimmt die Umgebung vor der Datei, und Caddy bekommt Zeichenfolge statt
Hash: `base64-decoding password … byte 46`, Crashloop, **alle**
ausgesperrt. Am 04.11. von 06:59 bis 07:04, und **auch der Weg zurück war
kaputt** — der alte Hash wurde genauso zerstört wie der neue.

**Daraus folgt die einzige richtige Antwort, und sie ist nicht
„vorsichtiger sourcen":**

> **Ein Wert mit Dollarzeichen gehört nicht in die Umgebung.** `compose`
> muss ihn selbst aus der `.env` lesen, weil nur `compose` die Verdopplung
> richtig auflöst. Die Umgebung kann ihn **nur falsch** tragen — als
> Prozessnummer, wenn die Shell expandiert, oder mit doppelten
> Dollarzeichen, wenn sie es nicht tut.

Genau das tut `env-neu.sh`: es liest die `.env` ohne Expansion, legt
`$`-Werte **nicht** in die Umgebung, nennt deren **Namen** (nie die
Werte), und entfernt einen schon vorhandenen Wert — wer vorher von Hand
`set -a; . ./.env` getippt hat, wird damit geputzt statt bestätigt.

**Zwei Dinge kommen dabei gratis mit.** `. .env` **führt** Backticks und
`$(…)` in Werten aus; gelesen wird jetzt, nicht interpretiert. Und ein
`#` innerhalb eines Wertes bleibt Teil des Wertes — die Shell hat dort
einen Kommentar gesehen, `compose` nicht, und da die Werte für `compose`
gedacht sind, ist `compose` der Maßstab.

**Was am 04.11. wirklich gefehlt hat, war aber die Prüfung.** Die
Kontrolle vor dem Neustart war ein `grep` auf die **Datei**. Die Datei
war in Ordnung. Kaputt war die Umgebung, und darauf sah niemand hin.
**Eine Prüfung, die eine andere Stelle ansieht als die, die der nächste
Befehl benutzt, ist keine Prüfung.** Dafür gibt es jetzt
`PRUEF_HASH_UMGEBUNG`.

**Welche Werte betroffen sind** (Interpolation `${…}`, löst über die
Umgebung auf):

| Stelle | Wert |
|---|---|
| `db` | `POSTGRES_PASSWORD` (Zeile 26) |
| `mosquitto`-Healthcheck | `MQTT_HEIZUNG_PASSWORD` (62) |
| `chirpstack-postgres` | `CHIRPSTACK_DB_PASSWORD` (73) |
| `chirpstack-init` | `CHIRPSTACK_DB_PASSWORD`, `MQTT_CHIRPSTACK_PASSWORD`, `CHIRPSTACK_API_SECRET` (90, 92, 93) |
| `chirpstack-gateway-bridge-init` | `MQTT_GATEWAY_BRIDGE_USER`, `MQTT_GATEWAY_BRIDGE_PASSWORD` (117, 118) |
| `api`, `celery_worker`, `celery_beat` | `MQTT_PASSWORD` (179, 205, 242) |
| alle vier Images | `IMAGE_TAG` (171, 197, 236, 314) |

**Nicht betroffen:** was über `env_file: .env` kommt (Zeilen 174, 200,
239) — also `SECRET_KEY` und `DATABASE_URL`. Diese Werte liest der
Container beim Start direkt aus der **Datei**, nicht aus der Sitzung.
Deshalb lief A1 und A2 unauffällig, und A3 nicht: der Unterschied ist
nicht die Wichtigkeit des Werts, sondern **wie** die Compose-Datei ihn
holt.

**`IMAGE_TAG` gehört in dieselbe Zeile.** Steht er nicht in der
Umgebung, nimmt `compose` die Vorgabe `develop` — das **gleitende** Tag.
Ein von Hand getippter `up`-Aufruf zieht damit womöglich ein neueres
Image als das laufende, und aus einer Secrets-Rotation wird nebenbei ein
Deploy. `ENV_NEU` setzt ihn auf `develop-<HEAD>`, also auf genau den
Stand, der schon läuft.

**Zwei Zusätze bei jedem `up`:**

- **`--no-deps`** — ohne das zieht `compose` abhängige Dienste mit und
  erzeugt sie womöglich ebenfalls neu. Bei einer Rotation soll genau der
  genannte Container neu entstehen und sonst keiner.
- **Init-Sidecars ohne `-d`** (`chirpstack-init`,
  `chirpstack-gateway-bridge-init`). Sie laufen einmal und beenden sich;
  im Vordergrund sieht man ihre Ausgabe und ihren Exit-Code. Mit `-d`
  bestätigt `compose` nur, dass er gestartet ist — ob er **erfolgreich**
  war, sieht man nicht, und der Dienst danach startet trotzdem.

---

### Block A — die vier Werte ohne Funk-Wirkung

Reihenfolge innerhalb von A ist beliebig, die hier ist nach steigender
Reichweite sortiert.

#### A1 — `SECRET_KEY` (JWT-Signatur)

**Wirkung:** alle angemeldeten Sitzungen werden ungültig. Das Personal
muss sich neu anmelden — **vorher ankündigen**, sonst ist der erste
Befund am Dienstagmittag „ich bin rausgeflogen“.
Keine Wirkung auf die Regelung.

**Ändern und wirksam machen:**

```bash
cd /opt/heizung-sonnblick/infra/deploy
NEU=$(openssl rand -hex 32)
sed -i "s|^SECRET_KEY=.*|SECRET_KEY=${NEU}|" .env
unset NEU
ENV_NEU
docker compose -f docker-compose.prod.yml up -d --force-recreate --no-deps api
```

Der Wert erscheint **nie auf dem Bildschirm** und nicht in der History —
die History speichert die getippte Zeile (`${NEU}`), nicht ihren Inhalt.

**Prüfen — im Browser, nicht in der Shell.** Ein `curl` mit Passwort in
der Kommandozeile ist unter PowerShell zusätzlich fehleranfällig
(Anführungszeichen, `read -rsp` gibt es dort nicht), und die Anmeldung ist
genau das, was geprüft werden soll:

1. `https://heizung.hoteltec.at` öffnen. Erwartung: Sie landen auf
   **`/login`** — die alte Sitzung ist ungültig, und genau das ist der
   Beleg, dass der neue Wert gewirkt hat (§10ad).
2. Anmelden. Erwartung: Dashboard mit Kennzahlen, Konto und Rolle in der
   Seitenleiste.
3. Die Fußzeile zeigt die Version. Steht dort „Wert nicht verfügbar“ auf
   allen Kacheln, ist nicht der `SECRET_KEY` das Problem, sondern der
   `api`-Container — dann §10l.

**Erledigt am 07.11.2026.** Hier stand ein Hinweis, §10g nenne noch
`heizung-test.hoteltec.at`. Das war am 09.06.2026 richtig notiert und ist
**fünf Monate als Hinweis stehen geblieben, statt behoben zu werden** —
rund zwanzig `curl`-Zeilen in diesem Dokument standen weiter auf dem
toten Namen. Sie sind jetzt umgestellt. Ein Hinweis auf einen Fehler
ersetzt die Korrektur nicht; er verlängert nur die Zeit, in der jemand
den Fehler trotzdem kopiert (§5.77).

**Rückweg:**

```bash
cd /opt/heizung-sonnblick/infra/deploy
ALT=$(grep '^SECRET_KEY=' ".env.bak-pre-rotation-$TS" | cut -d= -f2-)
sed -i "s|^SECRET_KEY=.*|SECRET_KEY=${ALT}|" .env
unset ALT
ENV_NEU
docker compose -f docker-compose.prod.yml up -d --force-recreate --no-deps api
```

#### A2 — `POSTGRES_PASSWORD` und `DATABASE_URL`

**Wirkung:** API, Worker und Beat verlieren die Datenbank, bis sie neu
starten. Rund 30 Sekunden ohne Engine-Tick — der nächste holt es nach
(S2, idempotent).

**Ändern:**

```bash
cd /opt/heizung-sonnblick/infra/deploy
NEU=$(openssl rand -hex 32)
docker compose -f docker-compose.prod.yml exec -T db psql -U "$POSTGRES_USER" -d postgres <<SQL
ALTER USER ${POSTGRES_USER} WITH PASSWORD '${NEU}';
SQL
sed -i "s|^POSTGRES_PASSWORD=.*|POSTGRES_PASSWORD=${NEU}|" .env
sed -i "s|://${POSTGRES_USER}:[^@]*@|://${POSTGRES_USER}:${NEU}@|" .env
unset NEU
```

Erwartung: `ALTER ROLE`. Die zweite `sed`-Zeile zieht
`DATABASE_URL` nach — **beide Zeilen gehören zusammen**, eine allein
hinterlässt einen Stand, der nicht startet.

**Gegenprobe, dass das alte Passwort weg ist** (ohne Werte zu zeigen):

```bash
ALT=$(grep '^POSTGRES_PASSWORD=' ".env.bak-pre-rotation-$TS" | cut -d= -f2-); grep -c "$ALT" .env; unset ALT
```

Erwartung: `0`.

**Wirksam machen:**

```bash
ENV_NEU
docker compose -f /opt/heizung-sonnblick/infra/deploy/docker-compose.prod.yml up -d --force-recreate --no-deps api celery_worker celery_beat
```

**Prüfen** (drei Dinge, in dieser Reihenfolge):

```bash
curl -s https://heizung.hoteltec.at/health
. /opt/heizung-sonnblick/infra/deploy/env-neu.sh; ENV_LESEN
SQL "SELECT count(*) FROM room;"
SQL "SELECT max(time) FROM event_log;"
```

Erwartung: `status: ok` mit `version 0.3.0`; eine Zimmerzahl; und ein
`event_log`-Zeitpunkt, der **jünger als zwei Minuten** ist.

**`/health` ist die API, nicht die Oberfläche** — Caddy leitet genau
diesen Pfad an `api:8000` (`Caddyfile.test`, Matcher `@backend_health`);
`/healthz` wäre der web-Container und würde über die Datenbank nichts
sagen — das ist der
Beleg, dass die Engine wieder rechnet, und nicht nur, dass die API
antwortet (§5.76).

**Rückweg:**

```bash
cd /opt/heizung-sonnblick/infra/deploy
ALT=$(grep '^POSTGRES_PASSWORD=' ".env.bak-pre-rotation-$TS" | cut -d= -f2-)
docker compose -f docker-compose.prod.yml exec -T db psql -U "$POSTGRES_USER" -d postgres <<SQL
ALTER USER ${POSTGRES_USER} WITH PASSWORD '${ALT}';
SQL
cp -p ".env.bak-pre-rotation-$TS" .env
unset ALT
ENV_NEU
docker compose -f docker-compose.prod.yml up -d --force-recreate --no-deps api celery_worker celery_beat
```

**Wichtig:** das `cp` setzt die **ganze** Datei zurück — also auch A1.
Wer nur A2 zurückdrehen will, nimmt die beiden `sed`-Zeilen mit dem alten
Wert statt des `cp`.

#### A3 — `CHIRPSTACK_DB_PASSWORD`

**Wirkung:** ChirpStack verliert seine Datenbank, bis es neu startet.
Währenddessen werden **keine Uplinks verarbeitet** — die Geräte senden
weiter, das Gateway puffert nicht. Rund eine Minute Datenlücke, keine
Fehlsteuerung (die Engine rechnet mit dem letzten bekannten Stand).

**Ändern und wirksam machen:**

```bash
cd /opt/heizung-sonnblick/infra/deploy
NEU=$(openssl rand -hex 32)
docker compose -f docker-compose.prod.yml exec -T chirpstack-postgres psql -U chirpstack -d postgres <<SQL
ALTER USER chirpstack WITH PASSWORD '${NEU}';
SQL
sed -i "s|^CHIRPSTACK_DB_PASSWORD=.*|CHIRPSTACK_DB_PASSWORD=${NEU}|" .env
unset NEU
ENV_NEU
docker compose -f docker-compose.prod.yml up --force-recreate --no-deps chirpstack-init
docker compose -f docker-compose.prod.yml up -d --force-recreate --no-deps chirpstack
```

**Der Sidecar läuft im Vordergrund und muss mit `exit 0` enden.** Steht in
seiner Ausgabe ein Fehler, ist die gerenderte Konfiguration falsch — dann
**nicht** `chirpstack` starten, sondern erst `ENV_NEU` prüfen. Genau hier
ist am 20.10. das alte Passwort durchgekommen.

**Die beiden `up`-Aufrufe sind nicht austauschbar.** Die ChirpStack-Konfig
wird von `chirpstack-init` mit `envsubst` gerendert und liegt in einem
Named Volume — ohne den Init-Lauf liest ChirpStack die **alte**
Konfiguration mit dem alten Passwort, und der Fehler sieht aus wie ein
falsch gesetztes `ALTER USER`.

**Prüfen:**

```bash
docker compose -f /opt/heizung-sonnblick/infra/deploy/docker-compose.prod.yml logs chirpstack --tail 30 | grep -iE "error|started|listen"
```

Erwartung: ein `Starting ChirpStack`/`listen`-Eintrag **nach** dem
Neustart, keine `error`-Zeilen zur Datenbank. Dann die Wirkung, nicht die
Mechanik:

```bash
. /opt/heizung-sonnblick/infra/deploy/env-neu.sh; ENV_LESEN
SQL "SELECT count(*) FROM sensor_reading WHERE time > now() - interval '5 minutes';"
```

Erwartung: grösser als 0 innerhalb von fünf Minuten nach dem Neustart.
Dazu in der ChirpStack-UI (https://cs-test.hoteltec.at): Gateway
**online**, „Last seen“ unter 30 Sekunden.

**Rückweg:** wie A3, mit dem alten Wert:

```bash
cd /opt/heizung-sonnblick/infra/deploy
ALT=$(grep '^CHIRPSTACK_DB_PASSWORD=' ".env.bak-pre-rotation-$TS" | cut -d= -f2-)
docker compose -f docker-compose.prod.yml exec -T chirpstack-postgres psql -U chirpstack -d postgres <<SQL
ALTER USER chirpstack WITH PASSWORD '${ALT}';
SQL
sed -i "s|^CHIRPSTACK_DB_PASSWORD=.*|CHIRPSTACK_DB_PASSWORD=${ALT}|" .env
unset ALT
ENV_NEU
docker compose -f docker-compose.prod.yml up --force-recreate --no-deps chirpstack-init
docker compose -f docker-compose.prod.yml up -d --force-recreate --no-deps chirpstack
```

#### A4 — `CHIRPSTACK_API_SECRET` (und damit `CHIRPSTACK_API_KEY`)

**Wirkung, und das ist die unangenehmste im Block A:** mit diesem Wert
signiert ChirpStack seine API-Token. Nach der Rotation sind **alle
bestehenden API-Keys ungültig** — also auch `CHIRPSTACK_API_KEY` in der
`.env`, den das Provisionierungs-Skript benutzt (§10h). Die Steuerung
hängt nicht daran (Downlinks laufen über MQTT, §5.28), ein künftiger
Geräte-Rollout schon.

**Deshalb ist A4 zweiteilig und braucht die ChirpStack-UI.**

```bash
cd /opt/heizung-sonnblick/infra/deploy
NEU=$(openssl rand -hex 32)
sed -i "s|^CHIRPSTACK_API_SECRET=.*|CHIRPSTACK_API_SECRET=${NEU}|" .env
unset NEU
ENV_NEU
docker compose -f docker-compose.prod.yml up --force-recreate --no-deps chirpstack-init
docker compose -f docker-compose.prod.yml up -d --force-recreate --no-deps chirpstack
```

**Prüfen, Teil 1:** in der ChirpStack-UI neu anmelden
(https://cs-test.hoteltec.at). Dass die Anmeldung **nicht mehr ohne
Neu-Login geht**, ist der Beleg, dass der Wert gewirkt hat.

**Prüfen, Teil 2 — nichts in die `.env`.** Am 20.10. geprüft: die Zeile
`CHIRPSTACK_API_KEY` existiert auf dem Server **nicht**, und das ist
stimmig. Der Wert wird ausschliesslich von
`infra/chirpstack/provision_devices.py` aus der **Umgebung** gelesen
(Zeile 737; das Skript bricht ab, wenn er fehlt). Weder das Backend
(`config.py` kennt ihn nicht) noch ein Container braucht ihn.

**Was stattdessen gilt:** vor dem **nächsten** Provisionieren einen neuen
Key in der UI erzeugen (Tenants → Hotel Sonnblick → API Keys → Add) und
ihn für diesen einen Lauf in der Umgebung mitgeben, nicht in die `.env`
schreiben. Heute ist nichts zu tun und nichts neu zu starten.

**Rückweg:**

```bash
cd /opt/heizung-sonnblick/infra/deploy
ALT=$(grep '^CHIRPSTACK_API_SECRET=' ".env.bak-pre-rotation-$TS" | cut -d= -f2-)
sed -i "s|^CHIRPSTACK_API_SECRET=.*|CHIRPSTACK_API_SECRET=${ALT}|" .env
unset ALT
ENV_NEU
docker compose -f docker-compose.prod.yml up --force-recreate --no-deps chirpstack-init
docker compose -f docker-compose.prod.yml up -d --force-recreate --no-deps chirpstack
```

Der alte API-Key gilt danach wieder — ein inzwischen erzeugter neuer
nicht mehr. In der `.env` ist dazu nichts zu tun (siehe Teil 2); wer das
Provisionieren in der Zwischenzeit benutzt hat, braucht danach wieder den
alten Key in der Umgebung.

---

### Block B — die MQTT-Werte, in zwei Schritten

**Hier hängt die Regelung dran.** Es sind **zwei** Schritte für **zwei**
Mosquitto-User: `heizung-api` (B1) und `chirpstack` (B2). Der dritte
Schritt der alten Fassung — das UG65 mit eigenen Zugangsdaten — wurde
~~als entfallen geführt~~ **und das war falsch** (Korrektur 07.11.2026):
das Gateway publiziert per **MQTT auf 1883** als `gateway-ug65`, es
spricht **nicht** Basic Station. **Das UG65 ist damit ein dritter
Rotations-Teilnehmer** — sein Passwort mitzudrehen erfordert einen Zugang
zur UG65-Oberfläche und gehört in einen Termin am Gerät. Bis dahin bleibt
der User unverändert; ihn zu entfernen ist ein Totalausfall (§10ab C4).

Jeder Wert lebt an **zwei**
Stellen: in der `.env` (für den Dienst, der sich anmeldet) und als
bcrypt-Hash in `infra/mosquitto/config/passwd` (für Mosquitto, das die
Anmeldung prüft). **Beide müssen zusammenpassen**, sonst meldet sich der
Dienst nicht mehr an — und das Fehlerbild ist still: keine Uplinks, keine
Fehlermeldung in der Oberfläche, nur eine Kachel, die langsam altert.

**Deshalb nach jedem der drei Werte: fünf Minuten warten und die
Frame-Zahl aus Schritt 0.6 gegenprüfen.** Ohne diese Pause ist die
Prüfung wertlos, weil ein Vicki sich nur etwa viertelstündlich meldet.

Die Passwortdatei ist in den Container **nur lesend** eingehängt; geändert
wird sie über ein Wegwerf-Mosquitto mit Schreibrechten auf das
Host-Verzeichnis (so hat §10a.1 sie auch angelegt).

#### B1 — `MQTT_HEIZUNG_PASSWORD` (API, Worker, Beat)

```bash
cd /opt/heizung-sonnblick
NEU=$(openssl rand -hex 32)
docker run --rm -v "$PWD/infra/mosquitto/config:/conf" eclipse-mosquitto:2 mosquitto_passwd -b /conf/passwd heizung-api "$NEU"
sed -i "s|^MQTT_HEIZUNG_PASSWORD=.*|MQTT_HEIZUNG_PASSWORD=${NEU}|" infra/deploy/.env
unset NEU
chown --reference="infra/mosquitto/config/passwd.bak-$TS" infra/mosquitto/config/passwd
chmod --reference="infra/mosquitto/config/passwd.bak-$TS" infra/mosquitto/config/passwd
stat -c '%u:%g %a %n' infra/mosquitto/config/passwd
ENV_NEU
docker compose -f infra/deploy/docker-compose.prod.yml up -d --force-recreate --no-deps mosquitto api celery_worker celery_beat
```

**Die zwei `--reference`-Zeilen sind nicht Kosmetik.** `mosquitto_passwd`
läuft hier in einem Container **als root**, und die Datei gehört danach
`root:root`. Mosquitto läuft als **1883** und kann sie dann nicht mehr
lesen — die Anmeldung schlägt für **alle** User fehl, nicht nur für den
gerade geänderten. Das Fehlerbild ist dasselbe wie bei einem falschen
Passwort, die Ursache eine andere.

`stat` muss **`1883:1883 640`** zeigen. Zeigt es etwas anderes: nicht
weitermachen, sondern die Rechte aus dem Backup
(`passwd.bak-$TS`) wiederherstellen. Das `--reference` nimmt genau diese
Datei als Vorlage, weil sie vor dem ersten Eingriff kopiert wurde und
damit den richtigen Stand trägt.

**Prüfen:**

```bash
sleep 300
. /opt/heizung-sonnblick/infra/deploy/env-neu.sh; ENV_LESEN
SQL "SELECT count(*) FILTER (WHERE time > now() - interval '5 minutes') AS frames_5min, max(time) AS juengster FROM sensor_reading;"
docker compose -f /opt/heizung-sonnblick/infra/deploy/docker-compose.prod.yml logs api --tail 40 | grep -iE "mqtt|auth|refused"
```

Erwartung: `frames_5min` grösser als 0 und `juengster` von jetzt; in den
Logs **kein** `Connection Refused` und kein `not authorised`. Dazu der
Container-Status:

```bash
docker ps --format '{{.Names}}\t{{.Status}}' | grep -E "mosquitto|api|celery"
```

`mosquitto` muss `healthy` sein — sein Healthcheck meldet sich selbst mit
`heizung-api` an, prüft also genau diesen Wert.

**Rückweg:**

```bash
cd /opt/heizung-sonnblick
cp -p "infra/mosquitto/config/passwd.bak-$TS" infra/mosquitto/config/passwd
stat -c '%u:%g %a %n' infra/mosquitto/config/passwd
ALT=$(grep '^MQTT_HEIZUNG_PASSWORD=' "infra/deploy/.env.bak-pre-rotation-$TS" | cut -d= -f2-)
sed -i "s|^MQTT_HEIZUNG_PASSWORD=.*|MQTT_HEIZUNG_PASSWORD=${ALT}|" infra/deploy/.env
unset ALT
ENV_NEU
docker compose -f infra/deploy/docker-compose.prod.yml up -d --force-recreate --no-deps mosquitto api celery_worker celery_beat
```

**Achtung:** das `cp` der Passwortdatei setzt **beide** MQTT-User zurück
(`heizung-api` und `chirpstack`). Wer B1 zurückdreht, nachdem B2 schon
gelaufen ist, muss B2 danach erneut setzen — oder gleich beide Werte aus
dem Backup zurückschreiben. `cp -p` erhält Eigentümer und Rechte, ein
`stat` danach kostet nichts.

#### B2 — `MQTT_CHIRPSTACK_PASSWORD` **und** `MQTT_GATEWAY_BRIDGE_PASSWORD`

**Zwei `.env`-Zeilen, ein Mosquitto-User, ein Wert.** ChirpStack und die
Gateway-Bridge melden sich **beide** als `chirpstack` an
(`MQTT_GATEWAY_BRIDGE_USER=chirpstack`, in Schritt 0.3 geprüft). Es gibt
deshalb nur **einen** bcrypt-Hash, aber **zwei** Stellen, die ihn lesen.

**Wer nur eine der beiden Zeilen setzt, stoppt alle Uplinks.** Die Bridge
bekommt ihre Zugangsdaten nicht direkt aus der Umgebung, sondern über
`chirpstack-gateway-bridge-init`, das die TOML mit `envsubst` rendert
(`docker-compose.prod.yml`, Zeilen 111-130). **Der Init-Sidecar muss also
mitlaufen**, sonst behält die Bridge die alte Datei — und wird abgewiesen.

```bash
cd /opt/heizung-sonnblick
NEU=$(openssl rand -hex 32)
docker run --rm -v "$PWD/infra/mosquitto/config:/conf" eclipse-mosquitto:2 mosquitto_passwd -b /conf/passwd chirpstack "$NEU"
sed -i "s|^MQTT_CHIRPSTACK_PASSWORD=.*|MQTT_CHIRPSTACK_PASSWORD=${NEU}|" infra/deploy/.env
sed -i "s|^MQTT_GATEWAY_BRIDGE_PASSWORD=.*|MQTT_GATEWAY_BRIDGE_PASSWORD=${NEU}|" infra/deploy/.env
unset NEU
chown --reference="infra/mosquitto/config/passwd.bak-$TS" infra/mosquitto/config/passwd
chmod --reference="infra/mosquitto/config/passwd.bak-$TS" infra/mosquitto/config/passwd
stat -c '%u:%g %a %n' infra/mosquitto/config/passwd
```

**Vor dem Neustart prüfen, dass beide Zeilen gleich sind** — ohne den Wert
zu zeigen:

```bash
cd /opt/heizung-sonnblick/infra/deploy && [ "$(grep '^MQTT_CHIRPSTACK_PASSWORD=' .env | cut -d= -f2-)" = "$(grep '^MQTT_GATEWAY_BRIDGE_PASSWORD=' .env | cut -d= -f2-)" ] && echo "GLEICH" || echo "VERSCHIEDEN - NICHT NEU STARTEN"
```

Erst bei `GLEICH` weiter:

```bash
cd /opt/heizung-sonnblick
ENV_NEU
docker compose -f infra/deploy/docker-compose.prod.yml up -d --force-recreate --no-deps mosquitto
docker compose -f infra/deploy/docker-compose.prod.yml up --force-recreate --no-deps chirpstack-init
docker compose -f infra/deploy/docker-compose.prod.yml up -d --force-recreate --no-deps chirpstack
docker compose -f infra/deploy/docker-compose.prod.yml up --force-recreate --no-deps chirpstack-gateway-bridge-init
docker compose -f infra/deploy/docker-compose.prod.yml up -d --force-recreate --no-deps chirpstack-gateway-bridge
```

Jeder Dienst einzeln, Sidecars im Vordergrund: der Wert steht in der
**gerenderten** Konfiguration, nicht in der Umgebung von ChirpStack
selbst, und ein Sidecar, dessen Exit-Code niemand gesehen hat, ist kein
erledigter Schritt.

**`not authorised` im Mosquitto-Log ist zwischendurch normal.** Zwischen
dem Neustart von Mosquitto und der Neuerzeugung von `chirpstack` und der
Bridge laufen die **alten** Container noch mit dem alten Passwort und
klopfen weiter an. Diese Meldungen gehören zum Ablauf — wer sie für den
Fehler nimmt, dreht einen gelungenen Schritt zurück.

**Das Prüfkriterium ist deshalb nicht „keine Meldung“, sondern „keine
Meldung mehr":**

```bash
docker compose -f /opt/heizung-sonnblick/infra/deploy/docker-compose.prod.yml logs mosquitto --since 4m | grep -ci "not authorised"
```

Erwartung **0**, gezählt **nach** dem letzten `up` dieses Schritts. Steht
dort eine Zahl grösser 0, klopft noch etwas mit einem alten Wert — dann
`docker ps --format '{{.Names}}\t{{.CreatedAt}}'` ansehen: ein Container,
der älter ist als der Mosquitto-Neustart, wurde nicht neu erzeugt.

**Prüfen:** wie B1, fünf Minuten warten, dann Frame-Zahl. Zusätzlich die
Gegenrichtung — ein Downlink muss ankommen:

```bash
SQL "SELECT count(*) FROM control_command WHERE sent_to_gateway_at > now() - interval '10 minutes';"
```

Erwartung grösser als 0, sobald die Engine das nächste Mal etwas zu senden
hat. **Wenn gerade nichts zu senden ist, ist eine 0 kein Befund** — dann
die ChirpStack-UI öffnen, ein Gerät wählen, LoRaWAN-Frames-Tab: dort
müssen Uplinks laufen.

**Rückweg — und der ist hier länger als bei B1**, weil zwei Zeilen und
zwei zusätzliche Container dranhängen. Ein Rückweg, der nur eine der
beiden Zeilen zurückdreht, stoppt die Uplinks genauso wie ein halber
Vorwärtsschritt:

```bash
cd /opt/heizung-sonnblick
cp -p "infra/mosquitto/config/passwd.bak-$TS" infra/mosquitto/config/passwd
stat -c '%u:%g %a %n' infra/mosquitto/config/passwd
ALT=$(grep '^MQTT_CHIRPSTACK_PASSWORD=' "infra/deploy/.env.bak-pre-rotation-$TS" | cut -d= -f2-)
sed -i "s|^MQTT_CHIRPSTACK_PASSWORD=.*|MQTT_CHIRPSTACK_PASSWORD=${ALT}|" infra/deploy/.env
sed -i "s|^MQTT_GATEWAY_BRIDGE_PASSWORD=.*|MQTT_GATEWAY_BRIDGE_PASSWORD=${ALT}|" infra/deploy/.env
unset ALT
ENV_NEU
docker compose -f infra/deploy/docker-compose.prod.yml up -d --force-recreate --no-deps mosquitto
docker compose -f infra/deploy/docker-compose.prod.yml up --force-recreate --no-deps chirpstack-init
docker compose -f infra/deploy/docker-compose.prod.yml up -d --force-recreate --no-deps chirpstack
docker compose -f infra/deploy/docker-compose.prod.yml up --force-recreate --no-deps chirpstack-gateway-bridge-init
docker compose -f infra/deploy/docker-compose.prod.yml up -d --force-recreate --no-deps chirpstack-gateway-bridge
```

`stat` muss `1883:1883 640` zeigen — `cp -p` erhält Eigentümer und Rechte
des Backups, und das Backup stammt von vor dem ersten Eingriff.

**Danach dieselbe Prüfung wie vorwärts:** Uplinks zählen. Ein Rückweg,
den niemand nachgemessen hat, ist eine Hoffnung.

#### B3 entfällt (Befund 20.10.2026)

Hier stand ein dritter Schritt für `MQTT_GATEWAY_UG65_PASSWORD` — das
UG65 sollte sich mit eigenen Zugangsdaten bei Mosquitto anmelden. **Die
Zeile existiert auf dem Server nicht**, und sie wird auch nicht
gebraucht: das Gateway spricht **Basic Station** gegen
`chirpstack-gateway-bridge` (Caddy macht die WSS-Termination davor,
`docker-compose.prod.yml` Zeilen 132-147), und die Bridge meldet sich
als `chirpstack` an — also mit dem Wert aus **B2**.

**Damit entfällt auch die einzige Funk-Lücke der alten Fassung.** Dort
stand, zwischen dem Ändern des Hashes und dem UG65-Reboot sei eine
Unterbrechung unvermeidbar. Sie ist es nicht — es gibt keinen
Gateway-Reboot in dieser Rotation. Was in B2 kurz unterbrochen wird,
ist die Bridge, und die kommt mit ihrem Neustart von selbst zurück.

> **Korrektur vom 07.11.2026: `gateway-ug65` ist NICHT verwaist.** Es ist
> der Benutzer, mit dem das UG65 seine Uplinks publiziert — belegt an den
> Anmeldezeilen des Brokers. Ihn zu entfernen ist ein **Totalausfall**,
> keine Aufräum-Aufgabe. Siehe §10ab C4 (**nie ausführen**) und
> `docs/status/2026-11-07-vorfall-1883-sperre.md`.

Der Mosquitto-User `gateway-ug65` wird hier **nicht** angefasst. ~~Backlog
B-22-3~~ — **entfallen**, der User bleibt.

---

### Schritt 8 — `db` und `chirpstack-postgres` kontrolliert neu erzeugen

**Warum das ein eigener Schritt ist.** A2 und A3 haben die Datenbank-Passwörter
geändert — in der Datenbank per `ALTER USER` **und** in der `.env`. Die beiden
Postgres-Container lesen ihren Wert über `${…}` (Zeilen 26 und 73), wurden
während der Rotation aber **nicht** neu erzeugt: sie mussten es nicht, weil das
Passwort im Container nur beim ersten Anlegen des Datenverzeichnisses eine
Rolle spielt.

**Compose merkt sich das trotzdem.** Die Umgebung der laufenden Container
weicht jetzt von der Datei ab, und beim **nächsten** `docker compose up -d` —
also beim nächsten Deploy oder nach einem Reboot — erzeugt Compose sie neu,
ungeplant und zu einem Zeitpunkt, den niemand gewählt hat. Genau das soll
hier vorweggenommen werden: lieber jetzt, mit jemandem am Rechner.

```bash
cd /opt/heizung-sonnblick
ENV_NEU
docker compose -f infra/deploy/docker-compose.prod.yml up -d --force-recreate --no-deps db
docker compose -f infra/deploy/docker-compose.prod.yml up -d --force-recreate --no-deps chirpstack-postgres
```

**Die Daten bleiben.** Beide Container halten ihr Datenverzeichnis in einem
Named Volume; ein neuer Container hängt sich an dasselbe Volume. Was neu
entsteht, ist der Prozess, nicht die Datenbank.

**Prüfen — beide müssen `healthy` sein, und die Dienste darüber müssen sie
erreichen:**

```bash
docker compose -f /opt/heizung-sonnblick/infra/deploy/docker-compose.prod.yml ps --format '{{.Service}}\t{{.Status}}' | grep -E "^db|^chirpstack-postgres"
```

```bash
cd /opt/heizung-sonnblick/infra/deploy && ENV_NEU && SQL "SELECT count(*) FROM sensor_reading WHERE time > now() - interval '5 minutes';"
```

Erwartung: beide `healthy`, und eine Zahl grösser 0 innerhalb von fünf
Minuten. Dazu in der ChirpStack-UI: Gateway **online**.

**Rückweg:** keiner nötig — es wird kein Wert geändert, nur ein Container
neu gebaut. Startet einer nicht, ist das ein echter Befund und gehört nach
§10l, nicht in einen Rückweg.

---

### Schritt 9 — Abschluss

**9.1 Deploy-Sperre lösen** (sonst wartet der nächste Deploy bis zu zwei
Stunden):

```bash
docker compose -f /opt/heizung-sonnblick/infra/deploy/docker-compose.prod.yml exec -T redis redis-cli DEL heizung:lock:inbound_test
```

**9.2 Nachlauf, 30 Minuten später** — die Prüfung, die alle Einzelschritte
zusammenfasst:

```bash
. /opt/heizung-sonnblick/infra/deploy/env-neu.sh; ENV_LESEN
SQL "SELECT count(DISTINCT device_id) AS geraete_30min, count(*) AS frames_30min FROM sensor_reading WHERE time > now() - interval '30 minutes';"
SQL "SELECT max(time) FROM event_log;"
```

`geraete_30min` muss in der Größenordnung der zugeordneten Geräte liegen
(§10aa Schritt 1 hat die Zahl), `event_log` jünger als zwei Minuten.

**9.3 Deploy-Timer einmal zusehen:**

```bash
journalctl -u heizung-deploy-pull -n 20 --no-pager | tail -5
```

Erwartung: ein `status=success`-Lauf **nach** dem Lösen der Sperre. Das
ist der Beleg, dass 9.1 gewirkt hat — und nicht nur, dass der Befehl
`1` zurückgegeben hat.

**9.4 Aufräumen, sieben Tage später** (nicht am 20.10.):

```bash
cd /opt/heizung-sonnblick
ls -la infra/deploy/.env.bak-pre-rotation-* infra/mosquitto/config/passwd.bak-*
# Erst löschen, wenn die Rotation eine Woche gehalten hat:
# rm infra/deploy/.env.bak-pre-rotation-<TS> infra/mosquitto/config/passwd.bak-<TS>
```

Sieben Tage, weil verzögerte Fehler erst beim nächsten Anmelden auffallen
(§10g). Länger ist eigenes Risiko: die Backups tragen die **alten**
Werte im Klartext.

### Was bewusst nicht mitrotiert wird

| Wert | Warum nicht |
|---|---|
| `OCCUPANCY_IMPORT_TOKEN` | Er lebt zur Hälfte bei **mailparser**. Wird er hier geändert und dort nicht, kommt die Tagesliste nicht mehr an, und das fällt erst am nächsten Morgen auf. Eigener Termin, mit der mailparser-Oberfläche offen. Im Screenshot vom 19.09. war diese Zeile **nicht** unter den benannten acht — wenn Sie unsicher sind, ob sie sichtbar war, gehört sie dazu. |
| `CHIRPSTACK_API_KEY` | Existiert auf dem Server **nicht** (geprüft 20.10.). Wird nur von `provision_devices.py` aus der Umgebung gelesen, nicht von einem Dienst. A4 macht die bestehenden Keys ungültig; ein neuer wird beim nächsten Provisionieren erzeugt und dort mitgegeben. |
| `MQTT_GATEWAY_BRIDGE_USER` | Kein Geheimnis, sondern der Benutzername (`chirpstack`). Er wird in Schritt 0.3 **geprüft**, nicht geändert — er ist die Begründung dafür, dass B2 zwei Zeilen setzt. |

**Querverweise:** §10g (das One-Shot-Skript und seine Verify-Routine),
§10a (das MQTT-Auth-Setup, aus dem die Passwortdatei stammt), §10a.2
(UG65-Oberfläche), §10p (Deploy-Sperre), §10u (Rückfall auf einen
SHA — falls nicht ein Secret, sondern der Stand das Problem ist),
§10aa (Abnahme-Checkliste, dieselben Prüf-Abfragen), §10l
(Dead-Man-Checks), B-18-2 (der Anlass und die Werte-Liste).

---

## 10ac. Ist und Soll in der Zimmerübersicht (seit 15.10.2026)

Die Liste zeigt je Zimmer zwei Temperaturen:

| Spalte | Was dort steht |
|---|---|
| **Ist** | gemessen im **Schlafzimmer** — nicht im Bad (das läuft wärmer) und nicht im Kinderzimmer (oft unbelegt) |
| **Soll** | der Wert, den die **Engine** gerade fährt: inklusive Vorheizen, Nachtabsenkung, Übersteuerung und Fenster-Sicherheit |

**Bei den vier Suiten mit zwei Schlafzimmern (52, 54, 102, 202) ist es das
linke** („Schlafzimmer L"). Die Regel steht im Programm
(`services/referenzzone.py`), nicht in der Oberfläche — sie hängt an den
Zonen-Namen aus der Zimmerliste des Hauses.

### Die blaue Zahl

Steht das **Ist** mehr als 2 °C unter dem Soll, wird es blau. **Das ist
kein Alarm**, es kommt keine Mail, und es ist oft harmlos: ein Zimmer, in
das gerade jemand eingecheckt hat, heizt erst hoch. Die Farbe sagt „hier
lohnt ein Blick", nicht „hier ist etwas kaputt".

**Wann ein Blick sich lohnt:** wenn dieselbe Zeile über Stunden blau
bleibt. Dann weiter mit §10t (Ventil prüfen) oder §10s (Gerät steht auf
einem falschen Wert).

### Wenn „–" steht

Kein Wert, drei mögliche Gründe — alle sehen in der Liste gleich aus:

1. In der Referenzzone ist **kein Gerät** zugeordnet.
2. Das Gerät hat sich länger **nicht gemeldet** oder liefert keine
   Temperatur (dann steht es auch in der Geräteliste unter „Nicht online",
   §10y).
3. Beim **Soll**: die Engine hat für dieses Zimmer seit über einer Stunde
   nichts gerechnet. Das ist ein Befund — §10l (Dead-Man-Checks).

**Warum die Liste nicht sagt, welcher der drei Gründe gilt:** sie hat eine
Spalte und drei Antworten. Das Zimmer selbst zeigt es (Reiter „Geräte" und
„Engine"), und ein Rateversuch in der Übersicht wäre eine Zahl, die
aussieht wie ein Befund.

**Querverweise:** §10y (Geräteliste und ihre Filter), §10t (Ventil-Hinweise
und „Zimmer zu warm"), §10s (falscher Wert am Gerät), §10w
(Wunschtemperatur setzen), §10aa (Abnahme-Checkliste — dieselben Werte in
SQL).

---

## 10ad. Anmeldung, Sitzungsdauer und Schichtwechsel (seit 16.10.2026)

**Was sich geändert hat:** Wer eine Seite ohne gültige Anmeldung öffnet,
landet jetzt auf dem Anmelde-Formular — und **nach** der Anmeldung wieder
auf der Seite, die er eigentlich wollte. Vorher zeigte die Oberfläche in
diesem Fall ihr leeres Gerüst mit „Wert nicht verfügbar" auf allen Kacheln
und ohne Weg zur Anmeldung. Das sah aus wie eine defekte Anlage und war
eine abgelaufene Sitzung.

### Zwei Fristen, und sie bedeuten Verschiedenes

| Frist | Wert | Was sie bewirkt |
|---|---|---|
| **Untätigkeit** | **15 Minuten** | kein Tastendruck, kein Klick, keine Berührung → automatische Abmeldung, ohne Vorwarnung |
| **Sitzung insgesamt** | **12 Stunden** | danach ist die Anmeldung in jedem Fall abgelaufen, auch bei Benutzung |

Mausbewegung zählt **nicht** als Tätigkeit (eine Pause am Schreibtisch
verlängert die Sitzung nicht), ein Hintergrund-Tab auch nicht. Wer in
einem Tab arbeitet, verlängert die Frist in allen offenen Tabs.

### Der Punkt, der im Schichtbetrieb zählt

**Ein geschlossenes Browser-Fenster ist keine Abmeldung.** Die Anmeldung
gilt bis zu zwölf Stunden weiter. Wer am Empfangsrechner das Fenster
schließt und nach Hause geht, hinterlässt eine gültige Sitzung: der
nächste Dienst öffnet den Browser und ist **als die Vorgängerin
angemeldet**. Jede Handlung steht dann im Protokoll unter dem falschen
Namen — Belegungen, Temperaturen, Stammdaten.

**Deshalb beim Schichtwechsel: „Abmelden" drücken** (unten links in der
Seitenleiste). Das ist der einzige Weg, der die Zuordnung im Protokoll
richtig hält; die 15-Minuten-Frist hilft dort nicht, weil sie den Browser
nicht kennt, sondern nur offene Tabs.

### Was wir nach dem ersten Gäste-Wochenende entscheiden

Die 15 Minuten stammen aus einer Festlegung von Sprint 9.17 (AE-4, harter
Schnitt ohne Warnhinweis). Ob sie für einen Empfang passen, ist eine
Betriebsfrage und keine technische — **und sie ist messbar**: wie oft
musste sich jemand tatsächlich neu anmelden? Nach dem Wochenende stehen
drei Wege zur Wahl:

1. **so lassen** — der Schmerz ist seit diesem Hotfix kleiner, weil man
   nach der Anmeldung wieder auf derselben Seite landet;
2. **Frist verlängern** (z. B. 60 Minuten) — eine Zahl in der
   Oberflächen-Konfiguration, kein Umbau;
3. **Vorwarnung einbauen** („Sie werden in einer Minute abgemeldet") —
   das dreht eine Entscheidung von AE-4 um und braucht eine eigene
   Begründung.

**Erst die Zahl, dann die Frist** (§5.82: ein Vergleichswert, der jeder
Messung nachgibt, vergleicht nichts).

**Querverweise:** §10w (Wunschtemperatur setzen — dort hängt die Rolle
dran), RUNBOOK §10z (Gate-Inventar: wer darf was),
`frontend/src/lib/auth/routen.ts` (die Umleitung und ihre Prüfung),
CLAUDE.md §5.20 (der Kommentar, der die Umleitung vier Monate lang
behauptet hat).

---

## 10ae. Bad-Zonen haben eigene Werte (seit 18.10.2026)

**Was sich geändert hat:** Bäder folgten bisher dem Zimmertyp — nachts also
19 °C wie das Schlafzimmer. Seit dem 18.10. gilt für jede Zone mit der Art
„Bad“ der **Raumtyp „Bad“** als Vorlage: belegt 22, frei 18, nachts 22,
Grenzen 18 bis 25 °C.

### Wo Sie die Bad-Werte ändern

**Einstellungen → Raumtypen → „Bad“.** Dieser Raumtyp ist **keinem Zimmer**
zugeordnet und sieht deshalb aus wie ein übriggebliebener Eintrag — er ist
die Vorlage für alle Bäder im Haus. Die Seite kennzeichnet ihn, und beim
Löschen kommt eine Warnung: ohne ihn folgen die Bäder wieder dem Zimmertyp.

Die Werte wirken **beim nächsten Algorithmen-Lauf** (eine Minute), ohne
Neustart.

### Was Vorrang hat

Von oben nach unten — das erste, was zutrifft, gewinnt:

| Rang | Was | Wirkung aufs Bad |
|---|---|---|
| 1 | **Sommermodus** | Frostschutz, auch im Bad |
| 2 | **Fenster offen** oder **Gerät abgenommen** | Sicherheitswert, auch im Bad |
| 3 | **Übersteuerung für das Zimmer** | das Bad folgt dem Zimmerwert |
| 4 | **Übersteuerung für die Bad-Zone** | dieser Wert |
| 5 | **Einstellung am einzelnen Zimmer** | gilt auch fürs Bad |
| 6 | **Raumtyp „Bad“** | die Vorlage |
| 7 | hausweite Einstellung (Temperaturen & Zeiten) | nur, wo die Vorlage nichts sagt |

**Die Grenzen der Vorlage halten gegen eine Einstellung am Zimmer.**
Stellt jemand am Zimmer 17 °C ein, geht das Schlafzimmer auf 17 — das Bad
bleibt bei **18**, seiner Untergrenze.

**Nicht aber gegen eine Übersteuerung der Bad-Zone selbst** (Rang 4 oben):
die wird gegen die Grenzen des **Zimmers** gekappt, nicht gegen die der
Vorlage. Hier stand zunächst „in jedem Fall“ — das war zu weit gefasst,
korrigiert am 18.10.2026 beim Bauen des Hotfix in §10af. Praktisch macht
es heute keinen Unterschied, weil beide Obergrenzen 25 sind; wer die des
Bades tiefer setzt, muss es wissen.

**Die Zeiten kommen weiter vom Haus.** Nachtfenster und Vorheiz-Vorlauf
stehen unter „Temperaturen & Zeiten“ und gelten für Bad und Schlafzimmer
gleich; die Vorlage setzt nur **Temperaturen**.

### Wo Sie es sehen

- **Zimmer → Heizzonen:** die Bad-Karte zeigt ihren eigenen Sollwert (22),
  die Schlafzimmer-Karte den des Zimmers (19).
- **Zimmerübersicht:** unverändert — die Spalten „Ist“ und „Soll“ zeigen das
  **Schlafzimmer** (§10ac), nie das Bad.
- **Engine-Reiter:** der Bad-Wert steht im Trace der jüngsten Auswertung.

### Was das für „Ventil prüfen“ und „Zimmer zu warm“ bedeutet

**Nichts an den Regeln** — sie vergleichen jedes Gerät mit **seinem eigenen**
gemeldeten Sollwert (§10t). Ein Bad mit Sollwert 22 schlägt bei „Zimmer zu
warm“ erst ab 27 °C an, nicht ab 24.

**Ein Nebeneffekt, der beobachtet werden sollte:** der Vergleichswert von
Regel 3b ist der Median über **alle** vergleichbaren Zonen, Bäder und
Schlafzimmer gemischt. Weil Bäder jetzt wärmer laufen, steigt dieser Median
leicht — für Schlafzimmer wird 3b damit etwas unempfindlicher. Es entstehen
keine Fehlalarme (3b braucht **beide** Bedingungen), aber die Kachel „Zimmer
zu warm“ sollte in den nächsten Tagen beobachtet werden. Vergleichszahl vor
der Änderung: aus §10aa Schritt 5.

**Querverweise:** §10ac (Ist/Soll in der Übersicht), §10t (Ventil-Hinweise),
§10w (Wunschtemperatur setzen), §10u (Rückfall),
`backend/src/heizung/rules/badvorlage.py` (die Regel und ihre Begründung).

---

## 10af. Die Obergrenze gilt auch am Gerät (seit 18.10.2026)

**Was ein Gast am Drehrad tun kann.** Das Vicki lässt sich bis 29 °C
drehen — die Steuerung kappt den Wunsch auf die Obergrenze des Zimmertyps
(Doppelzimmer und Suite 25, Bad 25 bei Untergrenze 18) und schickt die
Grenze an das Gerät zurück. Das Zimmer heizt also auf 25, auch wenn am
Rad 29 steht.

**Was bis zum 18.10. schiefging.** Die Rückmeldung erfolgte nur, wenn sich
der gekappte Wert dabei **änderte**. Zweimal hintereinander über die
Grenze gedreht — erst 29, dann 26 — und das zweite Mal blieb ohne Folge:
beide Male ist das Ziel 25, und die Steuerung sendet nur bei Änderung. Das
Gerät blieb auf 26, über der Grenze, bis zum nächsten regelmäßigen Abgleich
(bis zu sechs Stunden). Gefunden vom Betreiber am 18.10. in Zimmer 306.

**Seit dem Hotfix** prüft die Steuerung bei jedem Lauf, ob das Gerät
**außerhalb** der Grenzen steht, und zieht es zurück — höchstens einmal
alle 15 Minuten je Gerät, und nach drei erfolglosen Versuchen mit einem
Eintrag im Protokoll statt weiterer Funkversuche (jeder Downlink ist eine
Motorbewegung).

### Was das im Betrieb heißt

- **Innerhalb der Grenzen bleibt der Gastwunsch unangetastet.** Dreht
  jemand auf 23, bleibt es bei 23, auch wenn die Steuerung gerade 21
  rechnen würde. Nur außerhalb greift sie ein.
- **Nach unten gilt dasselbe.** Unter die Untergrenze gedreht (15 im
  Zimmer, 18 im Bad) wird ebenso zurückgezogen — dort ist es
  Frostschutz, nicht Sparsamkeit.
- **Es dauert bis zu 15 Minuten.** Zwischen Drehen und Rückzug liegt
  mindestens ein Lauf; am Rad steht der Gastwert weiter, am Ventil nicht.

**Die Grenzen selbst** stehen unter Einstellungen → Raumtypen, je Typ
(„Höchste Temperatur“ / „Tiefste Temperatur“). Bäder bekommen ihre eigenen
über den Raumtyp „Bad“ (§10ae).

**Noch offen:** das Drehrad lässt sich weiterhin über 25 drehen, die
Steuerung korrigiert nur hinterher. Der Bereich lässt sich auch am Gerät
selbst begrenzen (Vicki-Befehl `0x08`) — Backlog B-22-1, nach dem ersten
Gäste-Wochenende. Dann dreht sich das Rad gar nicht erst höher.

**Querverweise:** §10w (Wunschtemperatur setzen), §10ae (Bad-Zonen),
§10t (Ventil-Hinweise), B-22-1 (Bereich am Gerät begrenzen).

---

## 10ag. Verlängerung und Gästewechsel kommen an (seit 19./20.10.2026)

**Was bis zum 19.10. passierte.** Verlängert ein Gast seinen Aufenthalt,
steht das in der nächsten Tagesliste aus Casablanca. Unser Import hat das
**ignoriert**: bestand für das Zimmer schon eine Belegung, wurde die Zeile
übersprungen — ohne Hinweis, ohne Protokolleintrag. Das Zimmer galt ab dem
ursprünglich gemeldeten Abreisetag als frei und wurde abgesenkt, während
der Gast noch da war.

Gefunden am 19.10. in **Zimmer 306**: Aufenthalt bis 04.11., im System bis
18.10. Die Listen vom 16., 17. und 18.10. trugen die richtige Abreise —
dreimal verworfen.

**Seit dem 19.10.** zieht der Import die Abreise nach, in beide Richtungen:
**verlängern und verkürzen**. Das Zimmer wird dabei sofort neu bewertet,
nicht erst beim nächsten Minutentakt.

### Was Sie im Protokoll sehen

**Einstellungen → API & Webhooks**, Spalte **„Abreise geändert“**. Eine Zahl
größer 0 heißt: so viele laufende Aufenthalte hat die Liste heute korrigiert.
Jede Änderung steht einzeln im Audit, mit altem und neuem Datum.

### Was der Import **nicht** anfasst

| Lage | Verhalten |
|---|---|
| Sie haben die Belegung **von Hand** angelegt | unangetastet, Konflikt-Eintrag wie bisher — Ihre Eingabe gewinnt |
| Die Liste meldet eine **andere Anreise** und die Zeiträume überschneiden sich | keine Verlängerung, nichts angelegt, Eintrag „andere_anreise“ |
| Abreise **in der Vergangenheit** | keine Änderung, Eintrag „abreise_vergangen“ |
| Abreise **vor der Anreise** | keine Änderung, Eintrag „abreise_vor_anreise“ |

Die zweite Zeile ist die wichtige: die Liste liefert **keine Buchungsnummer**,
die einzige Handhabe ist die Anreise. Stimmt sie nicht überein, ist es eine
andere Buchung — und dann wird **nichts verlängert**.

Überschneiden sich die Zeiträume dabei **nicht** (der übliche Gästewechsel:
alte Abreise 11:00, neue Anreise 14:00), wird die neue Buchung ganz normal
angelegt. Siehe unten.

### Wenn Sie von Hand nachgetragen haben

Dann übernimmt der Import dieses Zimmer **nicht mehr**, solange Ihre Belegung
läuft, und schreibt stattdessen jeden Tag einen Konflikt. Das ist richtig so
und kein Fehler. Soll das PMS wieder führen, stornieren Sie Ihre Belegung
(Zimmerseite → Belegungen); der nächste Import legt die richtige an.

### Gästewechsel am selben Tag

Reist morgens ein Gast ab und kommt nachmittags ein neuer ins selbe Zimmer,
wird die neue Buchung **sofort** übernommen — seit 20.10.2026. Beide
Belegungen stehen nebeneinander: die alte endet um 11:00, die neue beginnt
um 14:00.

Dazwischen gilt das Zimmer als **reserviert**, nicht als frei. Das ist der
Unterschied, auf den es ankommt: die Steuerung kennt die Anreise und kann
vorheizen.

**Vorher** belegte die abreisende Buchung den ganzen Listentag, die neue
wurde übersprungen und erst am Folgetag angelegt — der neue Gast kam bis zum
nächsten Vormittag in ein abgesenktes Zimmer, ohne Vorheizen.

**Eine Einstellung, die das kippen würde:** die Uhrzeiten kommen nicht aus
der Liste, sondern aus den hausweiten Einstellungen (Vorgabe Anreise 14:00,
Abreise 11:00). Wer die Anreisezeit **vor** die Abreisezeit legt,
überschneiden sich die beiden Buchungen am Wechseltag, und die neue wird mit
dem Hinweis „andere_anreise“ abgewiesen statt angelegt. Die beiden Zeiten
gehören in dieser Reihenfolge.

**Echte Überschneidungen werden weiter abgewiesen.** Melden zwei Buchungen
für dasselbe Zimmer sich überlappende Zeiträume, legt der Import nichts an
und protokolliert — zwei Gäste gleichzeitig in einem Zimmer sind ein Fehler
in der Liste, nicht etwas, das wir nachbauen.

**Querverweise:** §10ad (Belegungs-Import, Ampel und Schwelle), §10k
(Status sofort synchronisieren), §10w (Wunschtemperatur).

---

## 10ah. Wie lange eine Übersteuerung gilt (seit 20.10.2026)

**Zwei Dauern, und das ist die ganze Regel.**

| Wer | Wie lange |
|---|---|
| **Gast** dreht am Rad | **24 Stunden** ab der Drehung |
| **Rezeption** wählt „24 Stunden“ | 24 Stunden ab dem Setzen |
| **Rezeption** wählt „Bis Check-out“ | bis zur Abreise des Gastes |

**Jedes neue Drehen beginnt die 24 Stunden neu.** Dreht ein Gast am Montag
um 18:00 und am Dienstag um 09:00, gilt sein Wert bis Mittwoch 09:00.

**Die Abreise beendet jede Übersteuerung**, auch eine, deren 24 Stunden noch
nicht um sind. Der nächste Gast bekommt das Zimmer auf den hausweiten
Einstellungen, nicht auf der Wunschtemperatur seines Vorgängers.

**Die Grenzen gelten weiter.** Eine Übersteuerung wird auf die Grenzen des
Raumtyps gekappt (Doppelzimmer und Suite 15 bis 25 °C, Bad 18 bis 25 °C) —
auch am Gerät, seit §10af.

### Was sich geändert hat

| | vorher | jetzt |
|---|---|---|
| Gast dreht am Rad | 4 Stunden | **24 Stunden** |
| Auswahl der Rezeption | 4 Stunden · bis Mitternacht · bis Check-out | **24 Stunden · bis Check-out** |

**Für lange Aufenthalte ist das eine Verkürzung, die man kennen sollte.**
Davor gab es eine Fassung, in der ein Drehrad-Wert bis zum Check-out hielt —
bei einem Zwei-Wochen-Gast also bis zu sieben Tage. Wer heute dreht, hat
seinen Wert einen Tag; danach regelt die Steuerung wieder nach Belegung und
Nachtabsenkung. Beschwert sich ein Gast, dass „es wieder umgestellt wurde“,
ist das die Erklärung — und die Rezeption kann „Bis Check-out“ setzen.

### In freien Zimmern geht es nicht

Das Formular ist dort gesperrt, und das bleibt so: eine Wunschtemperatur
ohne Gast würde beim Check-out ohnehin aufgehoben und arbeitet bis dahin
gegen die Absenkung. „Bis Check-out“ weist der Server zusätzlich ab, wenn
keine Belegung läuft (§10w nennt den Sonderfall in der Minute nach einem
Check-in).

### In der Historie

Der Reiter „Übersteuerung“ zeigt jetzt, **wie** eine Übersteuerung geendet
hat:

| Text | Bedeutung |
|---|---|
| „abgelaufen“ | die Frist war um |
| „mit der Abreise beendet“ | der Gast ist ausgezogen |
| „manuell aufgehoben“ | jemand hat sie von Hand beendet |

**Vorher stand bei jeder beendeten Übersteuerung „manuell aufgehoben“** —
also beim Normalfall die falsche Aussage. Wer den Verlauf eines Zimmers
gelesen hat, musste annehmen, das Personal habe ständig eingegriffen.

**Alte Einträge bleiben lesbar.** „4 Stunden (Mitarbeiter, alt)“ und „Bis
Mitternacht (Mitarbeiter, alt)“ tauchen in der Historie weiter auf — sie
sind nur nicht mehr wählbar. Das „alt“ ist der Hinweis darauf, dass diese
Dauer damals gegolten hat und heute nicht mehr gesetzt werden kann.

**Querverweise:** §10w (Wunschtemperatur setzen, und warum der Knopf grau
ist), §10af (die Obergrenze gilt auch am Gerät), §10t (Ventil-Hinweise),
AE-58 (Override-Modell), AE-45 (Drehrad-Erkennung).

---

## 10ai. Drei Belegungslisten pro Tag (seit 20.10.2026)

**Was sich geändert hat.** Casablanca schickt die Liste jetzt **dreimal
täglich: 08:30, 15:30, 19:30**. Der bisherige Versand um 10:38 entfällt.
Zweck: ein Zimmerwechsel an der Rezeption ist innerhalb von zwei Stunden
im System, statt erst am nächsten Morgen.

Drei Listen statt einer verändern zwei Annahmen, die vorher nie geprüft
werden mussten. Beide sind abgefangen.

### Die 08:30-Liste kommt vor den Abreisen

Abreise ist um 11:00. Führt Casablanca die Abreisenden morgens schon
nicht mehr auf, dann heißt ihr Fehlen in der 08:30-Liste **nicht**, dass
das Zimmer leer ist — der Gast frühstückt noch.

**Deshalb gilt seit dem 20.10.:** eine Belegung, deren Abreise auf den
**Listentag** fällt, wird nicht storniert. Sie endet ohnehin von selbst um
11:00. Dasselbe für eine Abreise, die schon vorbei ist.

**Der Preis, und er ist bewusst bezahlt:** eine echte **Frühabreise am
Abreisetag** wird nicht vorgezogen. Reist der Gast um 09:00 ab, heizt das
Zimmer bis 11:00 weiter. Zweieinhalb Stunden Komfortwärme gegen
zweieinhalb Stunden Absenkung bei einem anwesenden Gast — die Richtung
ist eindeutig.

**Eine Abreise an einem früheren Tag storniert weiterhin.** Dort ist der
Gast sicher weg, und das Zimmer soll nicht bis zum ursprünglich
gemeldeten Abreisetag heizen.

### Eine verspätete Liste wird abgewiesen

Mail und mailparser garantieren die Reihenfolge nicht. Trifft die
08:30-Liste **nach** der 15:30-Liste ein, würde sie den älteren Stand
erneut anwenden: Zimmer stornieren, die die neuere gerade angelegt hat,
und eine nachgezogene Abreise zurückdrehen.

Der Import vergleicht deshalb den Eingangszeitstempel mit dem der
bereits angewandten Listen **desselben Tages**. Ist die neue nicht
jünger, wird sie abgewiesen und als `OCCUPANCY_IMPORT_OUTDATED`
protokolliert — ohne etwas zu ändern.

**Gleicher Zeitstempel zählt als nicht jünger.** Das ist der Fall einer
Doppel-Zustellung derselben Liste unter neuer mailparser-Kennung; sie
läuft an der normalen Doppel-Erkennung vorbei, weil die auf Kennung
**und** Tag zusammen prüft.

### Was Sie im Protokoll sehen

**Einstellungen → API & Webhooks.** Pro Tag stehen dort jetzt **drei**
Zeilen statt einer. Normal ist:

| Spalte | Erwartung |
|---|---|
| Belegt | die Zahl der belegten Zimmer, bei jeder Liste ähnlich |
| Geschlossen | meist **0**. Eine Zahl größer 0 heißt: ein Gast ist vorzeitig abgereist, und zwar vor seinem gemeldeten Abreisetag |
| Abreise geändert | größer 0, wenn eine Verlängerung oder Verkürzung kam (§10ag) |
| Konflikte | größer 0 nur, wenn eine Belegung von Hand angelegt wurde (§10ag) |

**„Geschlossen“ wird deutlich seltener als vorher.** Das ist die
beabsichtigte Wirkung, kein Ausfall: bis zum 20.10. hätte jede
Nachmittagsliste die Abreisen des Vormittags als „geschlossen“ gezählt,
obwohl sie regulär zu Ende gegangen waren.

**Eine Zeile mit dem Ergebnis `outdated`** heißt, eine Liste kam aus der
Reihenfolge. Einmal ist das ein Mail-Stau. Täglich wäre es ein Befund für
den Versand.

### Die Ampel bleibt, hat aber eine blinde Stelle

Der Wächter fragt: **kam heute überhaupt eine Liste?** Das stimmt
weiterhin, und die Schwelle (Einstellungen → API & Webhooks) passt zum
ersten Versand um 08:30.

**Was er nicht merkt:** wenn die Listen um 15:30 und 19:30 ausfallen,
bleibt die Ampel grün — die erste des Tages war ja da. Das
Zwei-Stunden-Versprechen wäre dann gebrochen, ohne dass jemand es sieht.
Eine Überwachung auf den **Abstand** zwischen zwei Listen ist als
nächster Schritt vorgemerkt (Schwelle 3 h); bis dahin ist die Spalte
„Eingegangen“ im Protokoll die Antwort — stehen dort drei Zeiten, hat es
funktioniert.

**Der Hilfetext unter dem Schwellen-Feld nennt keine feste Uhrzeit mehr.**
Dort stand „Die Liste kommt derzeit gegen 10:38“ — mit dem
Mehrfachversand falsch, und beim nächsten Wechsel wieder. Jetzt steht dort
die **gemessene** früheste Eingangszeit der letzten sieben Tage („Die erste
Liste des Tages kam zuletzt gegen 08:30 …“), mit Zeitzonen-Kürzel.
Gezählt wird jede Liste, die eingetroffen ist — angewandt, abgewiesen oder
veraltet: eine verspätete 08:30-Liste ist angekommen und ist die früheste
des Tages, sie darf die Zahl nicht nach hinten verschieben. Kam in sieben
Tagen keine, sagt der Text das.

**Eine Eigenschaft, die man kennen sollte:** genommen wird das **Minimum**,
nicht der jüngste Wert — gesucht ist, wie früh man mit Post rechnen kann.
Ein einzelner Ausreißer nach vorn (eine Liste um 04:00) zieht die Zahl
damit für sieben Tage mit. Das ist der Preis dafür, dass ein ausgefallener
Nachmittagsversand sie **nicht** verschiebt.

**Querverweise:** §10ag (Verlängerung und Gästewechsel), §10ad
(Belegungs-Import, Ampel und Schwelle), §10k (Status sofort
synchronisieren).

---

## 10ab Teil 2. Zweite Rotation und Server-Neustart (Termin 27.10.2026, 10 Uhr)

**Anlass:** Teil 1 (20.10.) hat die sieben Werte rotiert, an denen die
Steuerung hängt. Was übrig blieb, steht hier: die Werte, die neben der
Steuerung liegen, dazu der Server-Neustart für die ausstehenden
apt-Updates.

**Dauer:** rund 60 Minuten, davon die Hälfte Wartezeit. Abbrechbar nach
jedem Block.

**Was aus Teil 1 unverändert gilt** — nicht erneut erklärt, aber
genauso Pflicht:

| | |
|---|---|
| **Die Env-Falle** | `ENV_NEU` vor **jedem** `docker compose`, auch in den Rückwegen |
| **`--no-deps`** | an jedem `force-recreate` |
| **Init-Sidecars ohne `-d`** | Exit-Code sichtbar |
| **`tmux`** | Schritt 0.0 von Teil 1, inklusive `escape-time 50` |
| **Backup zuerst** | Schritt 0.2 und 0.4 von Teil 1 |

> **Gelaufen am 04.11.2026.** C2, C3, C5 und C7 sind erledigt, **C1 ist
> ausgelassen** (Anlass entfallen, siehe dort), **C6 verschoben**, **C4
> ausgeführt und zurückgenommen** (siehe dort). **C8 ist am 07.11.
> dazugekommen** und steht mit C6 auf dem Wartungstag **11.11.2026**. C5 hat die Annahme
> widerlegt, auf die der Block gebaut war: `admin/admin` war **nicht**
> aktiv. Zwei Störungen am laufenden Betrieb, beide hier eingearbeitet —
> Protokoll und sechs Befunde in
> `docs/status/2026-11-04-rotation-teil2.md`.

### Schritt 0.3 — was auf dem Server wirklich steht

**Teil 1 hat gezeigt, warum dieser Schritt nicht übersprungen wird:** drei
von acht Annahmen waren falsch, und eine hat zwei Minuten Uplinks
gekostet. Hier dasselbe, für die Werte von Teil 2.

```bash
cd /opt/heizung-sonnblick/infra/deploy && grep -oE '^[A-Z_]+=' .env | tr -d '=' | sort | grep -E 'SMTP|TOKEN|BASIC_AUTH|STAGE|HOSTNAME'
```

Erwartet, am 20.10. in der Namensliste bestätigt:

| Name | Block |
|---|---|
| `SMTP_ENABLED`, `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM`, `SMTP_SECURITY` | C1 |
| `OCCUPANCY_IMPORT_TOKEN` | C2 |
| `HOTEL_BASIC_AUTH_HASH` | C3 |
| `STAGE`, `PUBLIC_HOSTNAME` | nur lesen, nicht ändern |

**Zwei Werte prüfen, nicht rotieren:**

```bash
cd /opt/heizung-sonnblick/infra/deploy && grep -E '^(STAGE|SMTP_ENABLED)=' .env
```

- **`STAGE`** entscheidet, welche Caddy-Datei gilt
  (`Caddyfile.${STAGE}`, `docker-compose.prod.yml:338`, Stand 02.11.2026). Davon hängt C3
  ab. Steht dort etwas anderes als `test` oder `main`, bricht der
  Caddy-Start — dann melden, nicht rotieren.
- **`SMTP_ENABLED`** entscheidet, ob C1 überhaupt etwas tut. Steht dort
  `false`, versendet der Mailer nichts (`config.py:108`, Vorgabe
  `False`), und ein neues Passwort wäre ein Wert ohne Wirkung. Dann C1
  **überspringen** und als Befund melden.

### Was in diesem Teil **nicht** vorkommt

| Wert | Warum |
|---|---|
| `CHIRPSTACK_BASIC_AUTH_HASH` | **Wird nicht benutzt.** Compose übergibt ihn an Caddy (`:330`, Stand 02.11.2026), aber in `Caddyfile.test` steht er **nur in einem Kommentar** (Zeile 5) — keine einzige `basicauth`-Regel liest ihn, und der ChirpStack-Host-Block (ab Zeile 89) hat gar keine. In `Caddyfile.main` kommt der ChirpStack-Block überhaupt nicht vor. Siehe unten. |
| `CHIRPSTACK_BASIC_AUTH_HASH` — **Entscheidung vom 21.10.** | Es bleibt bei **keiner** zusätzlichen Basic-Auth vor ChirpStack. Der Wert verschwindet aus Compose und `.env.example`, der Kommentar in `Caddyfile.test` wird korrigiert — eigener kleiner PR **nach** diesem (B-22-4). |
| `CHIRPSTACK_API_SECRET`, MQTT-Werte, DB-Passwörter, `SECRET_KEY` | Teil 1, am 20.10. erledigt. |
| `PIN_SHA` | Kein Geheimnis, sondern der Rückfallpunkt (§10u). |

**Zur ersten Zeile, weil sie eine Erwartung widerlegt.** Der Auftrag
lautete „Basic-Auth Heizung **und** ChirpStack“. Die Heizung hat eine
(C3). ChirpStack hat **keine** Basic-Auth über Caddy — die Oberfläche
schützt ihr eigenes Login-Formular, und die Basic-Station-Routen
(`/router*`) sind absichtlich offen, weil das UG65 sich über seine DevEUI
an der Bridge ausweist (Kommentar ab `Caddyfile.test:85`).

Der Kommentar in Zeile 5 behauptet trotzdem, der ChirpStack-Host sei „mit
Basic-Auth (CHIRPSTACK_BASIC_AUTH_HASH, bcrypt)" geschützt. Das ist
§5.77 in Reinform: ein Vermerk, der mehr behauptet, als die Datei hält —
und diesmal in der **sicherheitsrelevanten** Richtung. Wer ihn liest,
hält einen Host für geschützt, der es nicht ist. **B-22-4** im Backlog:
Kommentar korrigieren oder die Regel nachtragen, je nachdem, was gewollt
ist. Hier wird es **nicht** nebenbei entschieden.

---

### C1 — die SMTP-Zugangsdaten

> **Am 04.11.2026 ausgelassen, und der Anlass ist damit entfallen.** Der
> Block war dafür geschrieben, ein Passwort zu ersetzen, das auf einem
> Bildschirmfoto gelandet war. Das App-Passwort „Hotel Heizung", das der
> Server benutzt, ist am **20.09.** angelegt worden — der Screenshot ist
> vom **19.09.**, das Passwort im Betrieb gab es zu diesem Zeitpunkt noch
> nicht, und es wurde nie gezeigt. **Dieser Block steht hier als
> Anleitung für den nächsten Anlass, nicht als offene Aufgabe.** Die
> Prüfung mit `send_test_mail` bleibt richtig und ist unabhängig davon
> jederzeit brauchbar.

**Wirkung:** nur der Mailversand (Alarme aus §10l, der
Belegungs-Wächter). **Keine** Wirkung auf die Regelung. Von allen Werten
dieser Rotation der harmloseste — und der einzige, dessen Fehlschlag man
erst merkt, wenn ein Alarm ausbleibt.

**Neues Passwort beim Anbieter erzeugen**, dann:

```bash
cd /opt/heizung-sonnblick/infra/deploy
sudo nano .env        # Zeile SMTP_PASSWORD=
ENV_NEU
docker compose -f docker-compose.prod.yml up -d --force-recreate --no-deps api celery_worker celery_beat
```

**Warum `nano` und nicht `sed`:** Mail-Passwörter von Anbietern enthalten
oft Sonderzeichen, und `sed`-Ersetzungen mit `&`, `|` oder `\` schreiben
dann etwas anderes hinein, als man gemeint hat. Bei einem Wert, den man
nicht sieht, fällt das erst beim Versand auf.

**Prüfen — mit einer echten Mail über den echten Pfad:**

```bash
docker exec deploy-api-1 python -m heizung.scripts.send_test_mail
```

Ohne `--to` geht die Nachricht an die Alarm-Adresse aus den Einstellungen
(`global_config.alert_email`) — dieselbe, die ein echter Alarm nimmt. Der
Befehl zeigt vorher die wirksame SMTP-Einstellung **ohne das Passwort**,
schreibt danach die drei Versandfelder auf `global_config` (also genau
das, was die Oberfläche zeigt) und berührt **keine** Wiederholungsbremse.
Erwartung: `[OK]`, und die Mail kommt an.

> **Korrektur vom 02.11.2026, und sie gehört hierher, weil sie die
> Prüfung selbst betraf.** Hier stand ein Python-Schnipsel mit
> `send_mail(recipient=None, …)` und `r.ok` / `r.error`. Drei Fehler in
> vier Zeilen: `MailResult` hat `sent`, `reason` und `detail` und
> **kein** `ok` — der Aufruf wäre mit `AttributeError` abgebrochen;
> `recipient=None` heißt in `mailer.send_mail` ausdrücklich „kein
> Empfänger eingetragen" und löst **keine** Auflösung der Alarm-Adresse
> aus, es wäre also nie eine Mail hinausgegangen; und das Werkzeug, das
> genau diesen Handgriff kann, gab es schon.
>
> Nichts davon wäre beim Rotieren aufgefallen — der Befehl hätte einen
> Fehler geworfen, und der sieht aus wie ein SMTP-Problem. §5.79 in
> Reinform: eine Prüfanweisung ist eine Aussage über den Code, den sie
> aufruft, und sie verfällt mit ihm.

**Dazu der Zustand, den die Oberfläche zeigt** (Einstellungen → API &
Webhooks):

```bash
cd /opt/heizung-sonnblick/infra/deploy && . ./env-neu.sh && ENV_LESEN && SQL "SELECT last_mail_attempt_at, last_mail_ok_at, last_mail_error FROM global_config WHERE id = 1;"
```

`last_mail_ok_at` muss von jetzt sein und `last_mail_error` leer. Steht
dort ein Fehler, ist er die Diagnose — der Mailer wirft nicht, er meldet.

**Rückweg:**

```bash
cd /opt/heizung-sonnblick/infra/deploy
sudo nano .env        # alten Wert aus .env.bak-pre-rotation-$TS eintragen
ENV_NEU
docker compose -f docker-compose.prod.yml up -d --force-recreate --no-deps api celery_worker celery_beat
```

Der alte Wert steht in `.env.bak-pre-rotation-$TS` (Teil 1, Schritt 0.4 —
für Teil 2 ein **neues** Backup anlegen, der Zeitstempel ist ein anderer).

---

### C2 — `OCCUPANCY_IMPORT_TOKEN`, gleichzeitig mit mailparser

**Das ist der einzige Block mit einem Zeitfenster.** Der Wert lebt zur
Hälfte bei **mailparser**: er steht dort als Header `X-Webhook-Token` am
Webhook. Wird er hier geändert und dort nicht, kommt die Belegungsliste
nicht mehr an — der Endpunkt antwortet 401 und nimmt nichts entgegen
(`api/v1/integrations.py:33-48`, fail-closed).

**Fenster: nach der 08:30-Liste, fertig vor 15:30.**

Seit dem 20.10. kommen drei Listen (08:30, 15:30, 19:30 — §10ai). Die
08:30 ist durch, die nächste kommt um 15:30: dazwischen kostet ein
falsches Token nichts. Der Termin um 10:00 liegt bequem darin. **Vor
08:30 oder nach 15:30 wird dieser Block nicht angefasst** — dann fehlt
eine Liste, und das merkt man erst am Belegungsstand.

> Die frühere Vorgabe lautete „nicht vor 10:38“. Sie stammt aus der Zeit
> der **einen** Tagesliste und ist seit dem Mehrfachversand ohne Sinn.

**Reihenfolge, und sie ist nicht beliebig:**

1. **Neues Token erzeugen** (noch nichts eintragen):

   ```bash
   openssl rand -hex 32
   ```

   Den Wert sichtbar lassen — er wird an **zwei** Stellen gebraucht.

2. **Bei mailparser eintragen**: Webhook-Einstellung, Header
   `X-Webhook-Token`. **Noch nicht speichern.**

3. **Auf dem Server eintragen und wirksam machen:**

   ```bash
   cd /opt/heizung-sonnblick/infra/deploy
   sudo nano .env        # Zeile OCCUPANCY_IMPORT_TOKEN=
   ENV_NEU
   docker compose -f docker-compose.prod.yml up -d --force-recreate --no-deps api
   ```

4. **Dann** bei mailparser speichern.

**Warum in dieser Reihenfolge:** zwischen Schritt 3 und 4 ist das Fenster
zu, in dem beide Seiten verschiedene Werte haben. Umgekehrt — erst
mailparser, dann Server — wäre es genauso lang; entscheidend ist, dass es
**mitten im Fenster** liegt und nicht am Rand.

**Prüfen:** mailparser hat einen Knopf, der den Webhook erneut schickt
(„Reprocess“/„Send test“). Danach muss eine Zeile im Protokoll stehen:

```bash
cd /opt/heizung-sonnblick/infra/deploy && . ./env-neu.sh && ENV_LESEN && SQL "SELECT ts, action, new_value->>'result' AS ergebnis FROM business_audit WHERE target_type = 'occupancy_import' ORDER BY ts DESC LIMIT 3;"
```

Erwartung: eine neue Zeile. `result` darf `already_processed` oder
`outdated` sein — **beides ist Erfolg**, es heißt, das Token hat gepasst
und der Lauf ist bis zur Idempotenz-Prüfung gekommen. Ein **401** taucht
hier gar nicht auf; kommt keine Zeile dazu, stimmt das Token nicht.

Ohne mailparser-Knopf: bis 15:30 warten, dann muss die Liste da sein.
**Das ist der Grund für das Fenster** — ein falsches Token fällt so
spätestens um 15:30 auf und nicht erst am nächsten Morgen.

**Rückweg:** altes Token aus dem Backup an **beiden** Stellen
zurücktragen, `api` neu erzeugen. Ein halber Rückweg ist derselbe Fehler
wie ein halber Vorwärtsschritt.

---

### C3 — `HOTEL_BASIC_AUTH_HASH` (Basic-Auth der Heizung)

**Wirkung:** die Abfrage von Benutzername und Passwort **vor** der
Anmeldemaske. Sie liegt vor der Anwendung; ein falscher Hash sperrt
**alle** aus, auch das Personal. Die Regelung läuft weiter — sie braucht
die Oberfläche nicht.

**Zwei Fallen, beide schon im Repo vermerkt:**

**1. Der Hash enthält `$`, und die müssen in der `.env` verdoppelt
werden.** `docker-compose.prod.yml:334` sagt es (Stand 02.11.2026): „bcrypt-Hash, doppelte
`$$` in `.env` wegen Compose-Interpolation". `caddy hash-password` gibt
`$2a$14$…` aus; in die `.env` gehört `$$2a$$14$$…`.

**2. Deshalb kein `sed` und kein doppelt gequotetes Echo.** In der Shell
ist `$$` die Prozessnummer — `sed -i "s|…|…=$$2a…|"` schreibt eine Zahl
hinein. Hier wird mit `nano` gearbeitet, und der Wert wird von Hand
verdoppelt.

```bash
docker run --rm caddy:2-alpine caddy hash-password --plaintext 'DAS-NEUE-PASSWORT'
```

Ausgabe notieren, **jedes `$` verdoppeln**, dann:

```bash
cd /opt/heizung-sonnblick/infra/deploy
sudo nano .env        # Zeile HOTEL_BASIC_AUTH_HASH= , mit $$
ENV_NEU
docker compose -f docker-compose.prod.yml up -d --force-recreate --no-deps caddy
```

**Vor dem Neustart prüfen** — ohne den Wert zu zeigen:

```bash
cd /opt/heizung-sonnblick/infra/deploy && . ./env-neu.sh && PRUEF_HASH_UMGEBUNG HOTEL_BASIC_AUTH_HASH CHIRPSTACK_BASIC_AUTH_HASH
```

Erwartung: zwei Zeilen `OK:`. Die Prüfung sieht auf **zwei** Stellen, und
das ist der Unterschied zur Fassung, die am 04.11. versagt hat:

| Meldung | heißt |
|---|---|
| `OK: … nur in der .env, mit verdoppelten Dollarzeichen` | so soll es sein |
| `FEHLER: … steht in der Umgebung` | **hier anhalten.** `compose` würde diesen Wert nehmen und nicht den aus der Datei. `unset` auf den Namen, oder `ENV_NEU` — das putzt ihn mit |
| `FEHLER: … fehlt in der .env oder die Dollarzeichen sind nicht verdoppelt` | die Verdopplung fehlt, Caddy bekäme einen zerstückelten Hash |

**Warum die alte Prüfung nicht gereicht hat, und das ist die Lehre vom
04.11.:** sie war ein `grep` auf die **Datei** und bestand, während die
**Umgebung** den zerstörten Wert trug. Caddy lief danach von 06:59 bis
07:04 im Crashloop und sperrte alle aus — mit einer Datei, die die ganze
Zeit richtig war. Eine Prüfung muss auf die Stelle sehen, die der nächste
Befehl benutzt.

**Der Notausgang, wenn es doch passiert:** `unset HOTEL_BASIC_AUTH_HASH CHIRPSTACK_BASIC_AUTH_HASH`,
dann den `compose`-Aufruf wiederholen. Das ist, was am 04.11. vor Ort
geholfen hat. Seit `env-neu.sh` tut `ENV_NEU` dasselbe von allein.

**Prüfen:**

1. `https://heizung.hoteltec.at` im Browser, **privates Fenster** (das
   normale hat die alten Zugangsdaten gespeichert). Erwartung: Abfrage
   erscheint, neues Passwort wird angenommen, danach die Anmeldemaske.
2. Das **alte** Passwort muss abgewiesen werden. Wird es noch
   angenommen, hat Caddy die alte Konfiguration — dann wurde der
   Container nicht neu erzeugt.

**Die Healthchecks sind davon nicht betroffen, und das ist geprüft:**
`/health` und `/healthz` werden in `Caddyfile.test` **vor** dem
`basicauth`-Block behandelt (Zeilen 29 und 35 gegen 47) und bleiben
öffentlich. Der Docker-Healthcheck des `api`-Containers geht ohnehin
intern auf `localhost:8000/health`, gar nicht über Caddy.

**Rückweg:**

```bash
cd /opt/heizung-sonnblick/infra/deploy
sudo nano .env        # alten Hash aus dem Backup, mit $$
. ./env-neu.sh && PRUEF_HASH_UMGEBUNG HOTEL_BASIC_AUTH_HASH
ENV_NEU
docker compose -f docker-compose.prod.yml up -d --force-recreate --no-deps caddy
```

Der alte Hash steht im Backup **schon verdoppelt** — er wird
unverändert zurückkopiert, nicht erneut verdoppelt.

**Die Prüfung steht im Rückweg aus einem bestimmten Grund.** Am 04.11.
war der Rückweg **genauso kaputt wie der Weg hin**: der alte Hash wurde
auf demselben Weg zerstört wie der neue, und man sitzt dann vor einem
Caddy, der mit dem Wert nicht läuft, von dem man gerade sicher weiß, dass
er früher funktioniert hat. Das ist die Stelle, an der man anfängt, am
Backup zu zweifeln. Ein Rückweg ohne eigene Prüfung ist kein Rückweg.

---

### C4 — ~~den verwaisten Mosquitto-User `gateway-ug65` entfernen~~ **NIE AUSFÜHREN**

> # ⛔ NIE AUSFÜHREN — der User ist der Datenpfad
>
> **`gateway-ug65` ist nicht verwaist. Es ist der Benutzer, mit dem das
> UG65 seine Uplinks publiziert.** Diesen User zu entfernen heißt:
> **Totalausfall der Anlage**, kein Messwert, kein Downlink, und ein
> Gateway, das sich nicht von selbst zurückmeldet.
>
> **Belegt am 07.11.2026**, nachdem eine Firewall-Regel auf Port 1883
> die Anlage 31 Minuten stillgelegt hat:
>
> ```
> New client connected from <Hotel-IP>:21331 as auto-0FC0BE47-…
>     (p4, c1, k30, u'gateway-ug65')
> ```
>
> Und die ACL-Datei sagt es selbst:
> `#   - gateway-ug65  : Milesight UG65 (direkter MQTT-Push im ChirpStack-v4-Modus)`
>
> **Der Block bleibt hier stehen und wird nicht gelöscht**, weil sein
> Prüfbefehl weiter unten richtig war und nur nie ausgeführt wurde:
> `grep -ci "u'gateway-ug65'"` hätte die Anmeldungen gezeigt. Wer die
> Anleitung liest, soll sehen, **wo** die Kette gerissen ist — ein
> gelöschter Abschnitt lehrt nichts.
>
> Einzelheiten: `docs/status/2026-11-07-vorfall-1883-sperre.md`, §5.0a.

> **Historisch, Stand 04.11.2026 — die Begründung von damals, als falsch
> erkannt am 07.11.:** am 04.11. ausgeführt und wieder zurückgenommen. Nach dem
> Mosquitto-Neustart kam **kein Uplink** mehr; die MQTT-Clients verbanden
> sich neu, das Gateway UG65 stand aber ab 07:11:45 offline und kam erst
> nach Stromtrennung um 07:48 zurück. Der Zusammenhang zum entfernten
> User ist **nicht** erwiesen — der Neustart allein erklärt es auch —
> aber zurückgenommen wurde beides.
>
> **Die Prüfung, auf der dieser Block steht, trägt nicht.** „Sieben Tage
> keine Anmeldung" beweist bei dauerhaft verbundenen MQTT-Clients nichts:
> die Anmeldung steht einmal am Anfang im Protokoll und danach nie
> wieder. Und ein Gerät, das sich alle paar Sekunden **erfolglos**
> anmeldet, erzeugt überhaupt keine erfolgreiche Anmeldung — und braucht
> den User trotzdem. Genau so ein Klopfer ist am 04.11. aufgefallen, aus
> dem Netz des Hauses.
>
> **Vor einem zweiten Versuch: in die UG65-Oberfläche sehen**, unter
> Packet Forwarder. Trägt das Gerät das Profil aus §10a.2 noch, dann ist
> der User **nicht verwaist**, sondern wird von einem Gerät benutzt, dem
> nur das Passwort fehlt — und das Entfernen ist falsch.
>
> **Nicht** im Broker-Protokoll nach dem Benutzernamen suchen: Mosquitto
> schreibt bei einer **abgewiesenen** Anmeldung die Client-ID oder
> `<unknown>` hin, nie den Benutzernamen — der steht ausschließlich in
> der Zeile einer **erfolgreichen** Anmeldung. Ein Gerät, das immer
> scheitert, nennt seinen Benutzernamen dort also nie. Brauchbar ist die
> Client-ID zusammen mit der `New connection from …`-Zeile unmittelbar
> davor. Protokoll: `docs/status/2026-11-04-rotation-teil2.md`,
> Befunde 2, 4 und 5.

> **Korrektur vom 07.11.2026.** Der Absatz darunter ist **falsch** und
> steht nur noch als Beleg dafür, wie der Fehler entstanden ist. Das UG65
> spricht **nicht** Basic Station: die `chirpstack-gateway-bridge` hat
> seit dem 04.11. **keine** Sitzung, und Caddy zählt **2** `router`-Treffer
> in **39.607** Zeilen. Die Uplinks laufen per **MQTT auf 1883** mit dem
> User `gateway-ug65`.

**~~Befund vom 20.10.~~ (falsch):** der User steht in
`infra/mosquitto/config/passwd`, aber ~~**kein Dienst meldet sich damit
an**. Das UG65 spricht Basic Station gegen `chirpstack-gateway-bridge`,
und die Bridge nutzt den User `chirpstack` (§10ab, „B3 entfällt“).~~

**Wo der Befund vom 20.10. gerissen ist:** aus dem Fehlen von
`MQTT_GATEWAY_UG65_PASSWORD` in der Server-`.env` wurde geschlossen, das
Gerät könne sich nicht anmelden. Die `.env` und die Benutzerdatenbank des
Brokers sind aber zwei verschiedene Dinge — `/mosquitto/config/passwd`
ist gemountet und überlebt das Entfernen der Variablen.

**Erst belegen, dann entfernen.** Ein User, den niemand braucht, ist
schnell gesagt und schwer zurückgeholt.

> **Die Prüfung dieses Blocks ist am 04.11.2026 ersetzt worden, weil die
> alte nichts bewies.** Sie zählte sieben Tage Protokoll auf den
> Benutzernamen und erwartete 0. Drei Lagen ergeben dieselbe 0:
>
> 1. **Niemand benutzt den User** — die Lage, die der Block annahm.
> 2. **Jemand ist seit acht Tagen verbunden.** Ein MQTT-Client meldet sich
>    **einmal** an und bleibt dann hängen. Die Anmeldezeile fällt aus dem
>    Fenster, die Verbindung nicht.
> 3. **Jemand versucht es dauernd und scheitert.** Mosquitto schreibt den
>    Benutzernamen **nur bei einer erfolgreichen** Anmeldung hin; bei einer
>    abgewiesenen steht dort die Client-ID oder `<unknown>`. Ein Gerät, das
>    immer scheitert, nennt seinen Namen dem Protokoll nie.
>
> Lage 3 ist am 04.11. tatsächlich aufgefallen: ein Gerät aus dem Netz des
> Hauses klopft alle paar Sekunden ohne gültige Anmeldung, und zwar
> **schon vor** diesem Termin.

**Schritt 1 — wer ist gerade verbunden?** Das ist die Frage, die die alte
Prüfung stellen wollte:

```bash
cd /opt/heizung-sonnblick/infra/deploy && . ./env-neu.sh && ENV_LESEN && ENV_BRAUCHE MQTT_HEIZUNG_PASSWORD && docker compose -f docker-compose.prod.yml exec -T mosquitto mosquitto_sub -h localhost -u heizung-api -P "$MQTT_HEIZUNG_PASSWORD" -t '$SYS/broker/clients/connected' -C 1 -W 5
```

Erwartung: **4** — `chirpstack`, die Gateway-Bridge, die
ChirpStack-Integration und der `heizung-api`-Subscriber. Steht dort
**mehr**, ist ein Client verbunden, den diese Liste nicht kennt, und das
ist genau der Fall, den Lage 2 beschreibt: **abbrechen und melden.**

**Schritt 2 — den Suchbegriff am Broker kalibrieren, dann suchen.** Die
Zeile einer erfolgreichen Anmeldung nennt den Benutzernamen; in welcher
Form, sagt der Broker am besten selbst. Erst an einem User nachsehen, von
dem wir **wissen**, dass er verbunden ist:

```bash
docker compose -f /opt/heizung-sonnblick/infra/deploy/docker-compose.prod.yml logs mosquitto 2>&1 | grep -i "new client connected" | tail -5
```

Diese Ausgabe zeigt die tatsächliche Schreibweise (bei Mosquitto 2.0
etwa `… as <clientid> (p2, c1, k60, u'chirpstack')`). **Mit dieser
Schreibweise** dann nach dem fraglichen User suchen — über das **ganze**
verfügbare Protokoll, nicht über ein Fenster:

```bash
docker compose -f /opt/heizung-sonnblick/infra/deploy/docker-compose.prod.yml logs mosquitto 2>&1 | grep -ci "u'gateway-ug65'"
```

Erwartung **0**. Findet sich etwas, hat der User sich angemeldet —
**abbrechen und melden.**

**Schritt 3 — und dann das Gerät selbst ansehen.** Das ist der einzige
Schritt, der Lage 3 erreicht, und er ist eine direkte Ablesung:
UG65-Oberfläche → Application → **Packet Forwarder**. Trägt das Gerät das
Profil aus §10a.1/§10a.2 noch, dann ist der User **nicht verwaist**,
sondern wird von einem Gerät benutzt, dem nur das Passwort fehlt —
`MQTT_GATEWAY_UG65_PASSWORD` gibt es in der Server-`.env` nämlich nicht
mehr. **Dann ist das Entfernen falsch**, und die richtige Frage ist, ob
das Profil am Gerät abgeschaltet gehört.

```bash
grep -ri "gateway-ug65" /opt/heizung-sonnblick/infra/ | grep -v "config/passwd"
```

Erwartung: **nur** Kommentare oder nichts.

**Was auch alle drei Schritte nicht leisten.** Sie zeigen Benutzung, ihr
Ausbleiben zeigt keine Unbenutztheit — wer nie erfolgreich verbunden war
und das Profil inzwischen anders heißt, hinterlässt nirgends eine Spur.
Deshalb ist der Rückweg unten kein Anhang, sondern Teil des Plans, und
deshalb wird die Uplink-Zählung **vorher** gemacht.

```bash
cd /opt/heizung-sonnblick
docker run --rm -v "$PWD/infra/mosquitto/config:/conf" eclipse-mosquitto:2 mosquitto_passwd -D /conf/passwd gateway-ug65
chown --reference="infra/mosquitto/config/passwd.bak-$TS" infra/mosquitto/config/passwd
chmod --reference="infra/mosquitto/config/passwd.bak-$TS" infra/mosquitto/config/passwd
stat -c '%u:%g %a %n' infra/mosquitto/config/passwd
ENV_NEU
docker compose -f infra/deploy/docker-compose.prod.yml up -d --force-recreate --no-deps mosquitto
```

`stat` muss **`1883:1883 640`** zeigen — dieselbe Falle wie in Teil 1:
`mosquitto_passwd` läuft im Container als root, und eine `root:root`-Datei
sperrt **alle** MQTT-User aus, nicht nur den entfernten.

**Prüfen:** Uplinks zählen (wie B1/B2 in Teil 1) und

```bash
docker compose -f /opt/heizung-sonnblick/infra/deploy/docker-compose.prod.yml logs mosquitto --since 4m | grep -ci "not authorised"
```

> **Hier stand „Erwartung 0", und das war falsch.** Korrigiert am
> 04.11.2026: ein Gerät aus dem Netz des Hauses klopft alle paar Sekunden
> ohne gültige Anmeldung, **unabhängig von diesem Block**. Die Zahl ist
> also schon vorher größer als 0, und zwar in der Größenordnung von
> Dutzenden je vier Minuten.
>
> **Richtig ist ein Vergleich, nicht ein Absolutwert.** Dieselbe Zählung
> **vor** dem Neustart machen und aufschreiben; danach darf sie nicht
> **steigen**. Steigt sie, hat das Entfernen einen Client ausgesperrt, der
> den User gebraucht hat.
>
> Warum die alte Erwartung gefährlich war: sie hätte bei jedem Lauf
> „gefallen" ausgewiesen — aus einem Grund, der mit dem Block nichts zu
> tun hat. Ein Prüfkriterium, das immer fehlschlägt, wird nach dem zweiten
> Mal ignoriert, und dann merkt man den echten Fall nicht mehr.

**Und der Gateway-Status gehört dazu.** Der Neustart von `mosquitto` hat
am 04.11. die Uplinks zum Stehen gebracht, bis das Gateway stromlos
gemacht wurde. Nach diesem Neustart also den Gateway-Status in ChirpStack
ansehen und nicht annehmen, dass er von selbst zurückkommt — die
Begründung steht in `docs/status/2026-11-04-rotation-teil2.md`, Befund 2.

**Rückweg:** `passwd` aus dem Backup zurückkopieren, `stat` prüfen,
`mosquitto` neu erzeugen. Der User ist damit wieder da.

**Danach die Doku-Lücke schließen:** §10a.1 legt diesen User beim
Einrichten an. Solange das so steht, kommt er beim nächsten Neuaufbau
zurück. Gehört in denselben PR wie die Entfernung — sonst ist es ein
Handgriff, der sich selbst rückgängig macht.

---

### C5 — ChirpStack-Admin-Passwort (UI-Login)

**Das ist der Wert, der die ChirpStack-Oberfläche wirklich schützt.** Es
gibt davor **keine** Basic-Auth (siehe „Was in diesem Teil nicht
vorkommt“) — wer `https://cs-test.hoteltec.at` aufruft, sieht das
Login-Formular von ChirpStack, und nur dieses Passwort steht zwischen dem
Internet und der Geräteverwaltung.

**Wirkung bei einem Fehlschlag:** keine auf die Regelung. Downlinks laufen
über MQTT, nicht über die API (§5.28). Was ein falsches Passwort kostet,
ist der Zugang zur Oberfläche — also der Codec-Re-Paste (§10c) und das
Provisionieren (§10h).

**Der Wert liegt nicht in der `.env`.** Er steht in der
ChirpStack-Datenbank; kein Container, kein Compose-Eintrag und kein
Init-Sidecar setzt ihn. Deshalb gibt es hier auch kein `ENV_NEU` und
keinen Neustart.

#### C5.1 — zuerst prüfen, ob überhaupt ein eigenes Passwort gesetzt ist

> **Am 21.10.2026 bereits ausgeführt: `admin`/`admin` wurde abgewiesen**
> („Invalid username or password“) — es ist ein eigenes Passwort
> gesetzt, und C5.2 ist am 27.10. eine normale Rotation.
>
> Die Prüfung bleibt trotzdem stehen, und sie wird am 27.10. **wiederholt**.
> Sie kostet eine Minute, und sie beantwortet eine Frage über den Zustand
> **an diesem Tag** — ein Befund vom 21.10. gilt für den 21.10. (§5.79).
> Wer sie überspringt, weil sie einmal gut ausging, hat sie nicht gemacht.

**Privates Browserfenster**, `https://cs-test.hoteltec.at`, und der
Reihe nach versuchen:

| Benutzer | Passwort |
|---|---|
| `admin` | `admin` |

**Kommt man damit hinein, ist das ein eigener Befund und nicht Teil der
Rotation.** Dann war die Geräteverwaltung so lange mit dem Vorgabewert
erreichbar, wie der Host öffentlich ist — das gehört festgehalten
(wann wurde der Host angelegt, wer kannte ihn), bevor es überschrieben
wird. **Erst melden, dann ändern**, und zwar sofort: ein funktionierender
Vorgabewert ist nichts, womit man bis zum nächsten Termin wartet.

Geht es **nicht**, ist ein eigenes Passwort gesetzt, und C5.2 ist eine
normale Rotation.

#### C5.2 — neues Passwort setzen

**Neuen Wert erzeugen**, mindestens 24 Zeichen:

```bash
openssl rand -base64 24
```

**Vor dem Ändern in den Passwort-Manager legen.** Kein Zettel, keine
Shell-History, keine Mail an sich selbst. Der Wert ist nach dem Setzen
nicht mehr auslesbar — ChirpStack speichert ihn als Hash, und es gibt
keinen Weg zurück ausser dem nächsten Ändern.

**Ändern in der Oberfläche:** angemeldet als `admin` → Benutzer-Verwaltung
→ `admin` → Passwort ändern. **Die Beschriftungen können je
ChirpStack-Version abweichen** — was zählt, ist die Prüfung darunter,
nicht der Klickweg. Wer die Stelle nicht findet, bricht ab und meldet;
geraten wird hier nichts.

**Prüfen — in dieser Reihenfolge:**

1. **Abmelden**, dann mit dem **neuen** Passwort anmelden. Erwartung:
   geht.
2. Im **privaten** Fenster mit dem **alten** Passwort versuchen.
   Erwartung: geht **nicht**. Geht es noch, wurde nicht gespeichert —
   und man hätte es ohne diesen zweiten Schritt nicht gemerkt, weil die
   erste Prüfung in einer Sitzung läuft, die ohnehin schon angemeldet
   ist.
3. Ein Blick auf **Gateways**: „Last seen“ unter 30 Sekunden. Das
   Passwort hat mit dem Funkweg nichts zu tun, aber wenn man ohnehin
   drin ist, kostet der Blick nichts.

**Rückweg:** das alte Passwort in der Oberfläche wieder setzen — man
braucht es dafür aus dem Passwort-Manager. **Steht es dort nicht, gibt es
keinen Rückweg**, nur ein weiteres neues Passwort. Deshalb steht
„vorher in den Passwort-Manager“ oben und nicht hier.

---

### C6 — Server-Neustart (apt-Updates)

> **Am 04.11.2026 verschoben, Termin seit 07.11. der 11.11.2026.** Der
> Block war damit die einzige Aufgabe aus Teil 2, die unverändert offen
> stand. **C8 stand vom 07.11. bis zum 10.11. daneben auf demselben Tag und
> ist zurückgestellt** (siehe dort) — der 11.11. trägt damit nur Block 1
> (Sicherungen löschen) und C6. Die Begründung
> unten gilt weiter, mit einem Zusatz aus dem 04.11.: ein Kaltstart prüft
> auch, ob das Gateway nach einer serverseitigen Unterbrechung von selbst
> zurückkommt — am 04.11. tat es das **nicht** (Befund 2). Wer C6
> nachholt, sollte den Gateway-Status danach ausdrücklich ansehen und
> nicht annehmen.

**Letzter Block, nach allen Werten.** Begründung: ein Neustart prüft
beiläufig, ob alles, was in dieser Rotation geändert wurde, einen
Kaltstart übersteht. Umgekehrt — zuerst neu starten, dann rotieren —
hätte man am Ende zwei ungeprüfte Zustände.

**Vorher:**

```bash
cat /var/run/reboot-required 2>/dev/null; cat /var/run/reboot-required.pkgs 2>/dev/null
```

```bash
sudo apt-get update && sudo apt-get -y upgrade && sudo apt-get -y autoremove
```

```bash
cd /opt/heizung-sonnblick && git rev-parse --short HEAD && docker compose -f infra/deploy/docker-compose.prod.yml ps --format '{{.Service}}\t{{.Status}}'
```

**Diesen Stand abschreiben** — er ist die Vergleichsliste für danach.

**Die Deploy-Sperre vor dem Neustart lösen:**

```bash
docker compose -f /opt/heizung-sonnblick/infra/deploy/docker-compose.prod.yml exec -T redis redis-cli DEL heizung:lock:inbound_test
```

Sonst steht sie bis zum TTL-Ablauf weiter und der Deploy-Timer
überspringt seine Läufe — nach einem Neustart genau die Zeit, in der man
ihn beobachten will (§10p).

```bash
sudo reboot
```

### Prüfliste nach dem Neustart

**Erst warten.** Der Stack braucht nach einem Kaltstart ein bis zwei
Minuten, bis alle Healthchecks greifen. Wer zu früh sieht, sieht
`starting` und hält es für einen Fehler.

**1. Alle Dienste laufen — ohne Handgriff:**

```bash
docker compose -f /opt/heizung-sonnblick/infra/deploy/docker-compose.prod.yml ps --format '{{.Service}}\t{{.Status}}'
```

Erwartung: jeder Dienst `Up`, und wo ein Healthcheck definiert ist,
`healthy`. **Kein `docker compose up` von Hand** — die Container haben
`restart: always` bzw. `restart: "no"` für die Init-Sidecars, sie müssen
von selbst kommen. Wer hier nachhilft, hat die Prüfung nicht gemacht,
sondern übersprungen.

Die Init-Sidecars (`chirpstack-init`,
`chirpstack-gateway-bridge-init`) stehen danach auf `Exited (0)` — das
ist ihr Soll, kein Fehler.

**2. Frames kommen an** (etwa 50 in fünf Minuten bei rund 100 Geräten):

```bash
cd /opt/heizung-sonnblick/infra/deploy && . ./env-neu.sh && ENV_LESEN && SQL "SELECT count(*) AS frames_5min, max(time) AS juengster FROM sensor_reading WHERE time > now() - interval '5 minutes';"
```

Deutlich weniger als 50 ist ein Befund: dann läuft der Funkweg nicht
vollständig (Gateway, Bridge, Mosquitto, Subscriber — in dieser
Reihenfolge prüfen).

**3. Die Engine rechnet wieder:**

```bash
cd /opt/heizung-sonnblick/infra/deploy && . ./env-neu.sh && ENV_LESEN && SQL "SELECT max(time) AS juengste_auswertung FROM event_log;"
```

Erwartung: nicht älter als zwei Minuten. Ist der Wert alt, läuft
`celery_beat` nicht — und das ist der Fall, in dem die Steuerung
stillsteht, ohne dass ein Container rot ist (§10l).

**4. Gateway online:** ChirpStack-UI (`https://cs-test.hoteltec.at`),
Gateways → „Last seen“ unter 30 Sekunden.

**5. Deploy-Timer läuft:**

```bash
systemctl list-timers heizung-deploy-pull --no-pager; journalctl -u heizung-deploy-pull -n 10 --no-pager | tail -4
```

Erwartung: der Timer ist `active` und der jüngste Lauf `status=success`.
Steht dort ein Fehler, ist §5.7 der erste Verdacht (`safe.directory`).

**6. Die Oberfläche:** `https://heizung.hoteltec.at` im privaten Fenster
— Basic-Auth mit dem **neuen** Passwort aus C3, Anmeldung, Dashboard mit
Zahlen. Steht dort „Wert nicht verfügbar“, ist der `api`-Container nicht
bereit.

### C7 — alte Backups löschen (02.11.2026)

**Erst wenn die Prüfliste oben vollständig grün ist.** Die Backups sind
der Rückweg jedes Blocks; sie zu löschen, während noch eine Prüfung
offen ist, nimmt genau das weg, was man dann braucht.

**Was gelöscht wird, und nur das:** die `.env`- und
`passwd`-Sicherungen, die bei den Rotationen entstanden sind. Nicht die
Datenbank-Backups (§10q) und nicht der Snapshot.

**Erst zeigen, dann löschen** — zwei getrennte Befehle, weil der erste
die Liste ist, die man liest:

```bash
ls -la /opt/heizung-sonnblick/infra/deploy/.env.bak-* /opt/heizung-sonnblick/infra/mosquitto/config/passwd.bak-* 2>/dev/null
```

**Die jüngste Sicherung bleibt.** Sie ist der Rückweg für die Tage nach
der Rotation — ein Wert, der erst beim nächsten Alarm auffällt (C1), ist
drei Tage später noch zurückzuholen. Alles Ältere kann gehen:

```bash
cd /opt/heizung-sonnblick/infra/deploy && ls -t .env.bak-* 2>/dev/null | tail -n +2
cd /opt/heizung-sonnblick/infra/mosquitto/config && ls -t passwd.bak-* 2>/dev/null | tail -n +2
```

Diese zwei Befehle **zeigen**, was weg soll. Erst wenn die Liste stimmt:

```bash
cd /opt/heizung-sonnblick/infra/deploy && ls -t .env.bak-* 2>/dev/null | tail -n +2 | xargs -r shred -u
cd /opt/heizung-sonnblick/infra/mosquitto/config && ls -t passwd.bak-* 2>/dev/null | tail -n +2 | xargs -r shred -u
```

**`shred -u` und nicht `rm`:** in diesen Dateien stehen die **alten**
Geheimnisse im Klartext. Ein `rm` gibt die Blöcke frei und löscht den
Inhalt nicht — bei einem Wert, der gerade deshalb rotiert wurde, weil er
sichtbar war, ist das der falsche Abschluss.

**Prüfen:**

```bash
ls -la /opt/heizung-sonnblick/infra/deploy/.env.bak-* /opt/heizung-sonnblick/infra/mosquitto/config/passwd.bak-* 2>/dev/null | wc -l
```

Erwartung: **2** (je eine jüngste Sicherung). Steht dort 0, ist auch die
jüngste weg — das ist kein Schaden am Betrieb, aber der Rückweg fehlt,
und das gehört notiert.

**Rückweg:** keiner. Das ist der Punkt des Blocks, und deshalb steht er
zuletzt.

### C8 — die UFW-Regel für `tailscale0` entfernen (**zurückgestellt**)

> **Aufgenommen am 07.11.2026**, nach der Entscheidung, Tailscale **nicht**
> wiederzubeleben (`docs/status/2026-11-07-zugang-oeffentliche-ip.md`).
> Bewusst **nicht** am selben Tag ausgeführt: an diesem Morgen hat eine
> Firewall-Änderung die Anlage 31 Minuten stillgelegt, und zwei
> Firewall-Eingriffe an einem Tag sind einer zu viel.
>
> ### ⚠ Am 10.11.2026 zurückgestellt — die Prämisse war falsch gemessen
>
> **Der Termin 11.11. entfällt.** Die Vorprüfung für den Wartungstag hat
> ergeben: `tailscaled` **läuft**, das Interface **existiert** und trägt
> eine Adresse. Damit ist die Abbruchbedingung aus Schritt 1 eingetreten,
> und zwar bevor jemand sie ausgeführt hat.
>
> ```
> snap services tailscale  →  tailscale.tailscaled  enabled  active
> tailscale0               →  UNKNOWN  100.82.226.57/32  fd7a:115c:a1e0::3434:e239/128
> tailscale status         →  Logged out.
> ```
>
> **Was am 07.11. schiefgegangen ist:** geprüft wurde
> `systemctl is-active tailscaled`. Diese Unit **gibt es auf diesem Server
> nicht** — Tailscale ist als **Snap** installiert
> (`/snap/bin/tailscale`), der Dienst heißt
> `snap.tailscale.tailscaled.service`. Die Antwort `inactive` hieß also
> „diese Unit kenne ich nicht", nicht „der Dienst läuft nicht". Ein
> Befehl, dessen Ausgabe man falsch liest, liefert keinen Befund (§5.68)
> — und hier hat er eine ganze Begründung getragen.
>
> **Der Knoten ist abgemeldet, nicht abgelaufen.** „Logged out" ist ein
> anderer Zustand als ein verfallener Node-Key: ein `tailscale login`
> stellt den Weg in einer Minute wieder her. Genau deshalb ist die Regel
> **nicht** der tote Rest, als den dieser Block sie beschrieb, sondern
> der Rückfallpfad, wenn die öffentliche IP einmal nicht erreichbar ist.
>
> **Die Entscheidung ist am 10.11.2026 gefallen: stilllegen** — aber als
> **eigener Punkt im nächsten Wartungsfenster**, nicht am 11.11. Erst
> `snap stop --disable tailscale`, **dann** die zwei UFW-Regeln (IPv4 und
> IPv6), einzeln und mit Vorher/Nachher nach §5.0a. **Vorbedingung:** der
> Notzugang über die Hetzner-Konsole ist geprüft und das Root-Passwort
> auffindbar — Tailscale war der zweite Weg auf diese Maschine, und wer
> ihn zumacht, braucht den dritten vorher in der Hand. Ablauf in §10aw,
> Block 2.
>
> **Die Schritte unten bleiben stehen**, weil sie nach der Entscheidung
> gebraucht werden. Was **nicht** mehr stimmt, ist der Absatz „Was die
> Regel nicht ist: ein Risiko" — ohne Verkehr trifft sie nichts, das
> gilt; „ohne Interface" gilt nicht.

**Was weg soll.** `ufw status verbose` führt

```
Anywhere on tailscale0     ALLOW IN    Anywhere
```

Die Regel lässt alles auf dem Tailscale-Interface herein. Sie stand hier
mit der Begründung, `tailscaled` sei seit dem 17.10.2026 `inactive` und
das Interface existiere nicht mehr — **beides ist am 10.11.2026 widerlegt
worden**, siehe den Kasten oben.

**Warum sie trotzdem weg soll, obwohl sie nichts tut.** Genau deshalb. Eine
Regel, die nichts tut, wird beim nächsten Lesen für einen Zugangsweg
gehalten — und dann baut jemand darauf. Am 04.11. war es ein Mosquitto-User,
den eine Liste als „verwaist" führte und der der Datenpfad war (C4); am
07.11. ein Port, von dem ich annahm, von außen käme dort nichts. **Beide
Male war der Fehler nicht die Handlung, sondern der Eintrag, auf den sie
sich berief.** Ein Rest in einer Firewall-Tabelle ist genau so ein Eintrag.

**Was die Regel nicht ist:** ein Risiko. Ohne Interface gibt es keinen
Verkehr, der sie treffen könnte. Sie ist Aufräumen, kein Hotfix — deshalb
Wartungstag und nicht heute.

#### Schritt 1 — vorher belegen (§5.0a)

**SSH (heizung-test, root)** — existiert das Interface überhaupt noch?

```bash
ip -brief link show tailscale0 2>&1
snap services tailscale 2>&1
systemctl is-active snap.tailscale.tailscaled.service 2>&1
timeout 10 tailscale status 2>&1 | head -3
```

**Die Unit heißt `snap.tailscale.tailscaled.service`, nicht `tailscaled`.**
Hier stand bis zum 10.11.2026 `systemctl is-active tailscaled`, und das
war der Fehler: diese Unit existiert nicht, die Antwort lautet deshalb
immer `inactive` — unabhängig davon, ob Tailscale läuft.

Erwartet, **damit weitergemacht werden darf**:
`Device "tailscale0" does not exist.` und ein Dienst, der **nicht** läuft.
**Steht dort etwas anderes, abbrechen** — dann läuft Tailscale, und die
Regel ist ein Zugangsweg. Am 10.11.2026 war genau das der Fall.

Die Regel mit ihrer Nummer, denn gelöscht wird über die Nummer:

```bash
ufw status numbered | grep -i tailscale
```

Den Ausgangsstand abschreiben:

```bash
ufw status verbose; date -u +%Y-%m-%dT%H:%M:%SZ
```

Und den Stand der Messwerte **vor** dem Eingriff — die Zahl, gegen die
Schritt 3 vergleicht:

```bash
docker exec deploy-db-1 psql -U heizung -d heizung -t -A -c "SELECT max(time), count(*) FROM sensor_reading WHERE time > now() - interval '10 minutes';"
```

#### Schritt 2 — entfernen

```bash
ufw delete <NUMMER>
```

`<NUMMER>` ist die Zahl aus Schritt 1. **Keine zweite Regel im selben
Durchgang** — bei mehreren Änderungen sagt die Messung danach nicht mehr,
welche es war.

#### Schritt 3 — nachher innerhalb von zwei Minuten messen

```bash
docker exec deploy-db-1 psql -U heizung -d heizung -t -A -c "SELECT max(time), count(*) FROM sensor_reading WHERE time > now() - interval '10 minutes';"
```

**`max(time)` muss jünger sein als in Schritt 1**, und die Zahl in der
Größenordnung von hundert. Dazu die eigene Sitzung, die ja über dieselbe
Firewall läuft:

```bash
ufw status verbose | head -20
```

**Bleibt `max(time)` stehen oder bricht die SSH-Sitzung ab: sofort zurück.**

```bash
ufw allow in on tailscale0
```

Seit dem 07.11. gibt es dafür auch die Kachel **„Funk-Empfang"** auf dem
Dashboard und eine Mail nach 15 Minuten Stille. Sie ersetzen die Messung
nicht — eine Kachel sieht man nur, wenn man hinsieht —, aber sie sind das
Netz darunter.

#### Was danach in der Doku nachzuziehen ist

CLAUDE.md §4 nennt die Regel als Rest. Ist sie weg, gehört der Halbsatz
weg — im selben PR, sonst steht in der Doku ein Rest, der selbst ein Rest
ist (§5.77).

### Rückweg, wenn SSH nicht wiederkommt

**Nach drei Minuten ohne SSH nicht weiter warten.** Die
**Hetzner-Konsole** (Cloud Console → Server → „Console“) gibt ein Bild
der Textkonsole, auch wenn Netzwerk oder Tailscale nicht hochkommen. Dort
anmelden und nachsehen:

```bash
systemctl --failed
journalctl -b -p err --no-pager | tail -40
ip a; systemctl status tailscaled --no-pager | tail -10
```

**Die häufigste Ursache ist nicht der Server, sondern der Weg dorthin:**
`tailscaled` startet, braucht aber Netz, und die Konsole zeigt, ob das
Interface da ist. Hilft das nicht, liegt in der Hetzner-Konsole auch der
Weg zum Rettungssystem — das ist dann aber kein Rotations-Rückweg mehr,
sondern §10u mit einem Snapshot.

**Was der Neustart nicht kaputt machen kann:** die rotierten Werte. Sie
stehen in der `.env` auf der Platte, nicht im Speicher. Kommt der Server
hoch, kommen sie mit.

**Querverweise:** §10ab (Teil 1, die sieben Werte und die Env-Falle),
§10l (Dead-Man-Checks und Alarme), §10p (Deploy-Sperre), §10u (Rückfall
auf einen Stand), §10ai (die drei Belegungslisten — Fenster für C2),
§10a.1 (legt `gateway-ug65` an — **richtig so**, der User ist der
Datenpfad; die „Lücke zu C4" war keine, Korrektur 07.11.2026).

---

## 10aj. Infrarot-Pilot: Relais in Betrieb nehmen (Sprint 24, vorbereitet)

**Noch nicht ausgeführt.** Dieser Abschnitt ist die Anleitung für den
ersten 16ASPM. Nichts davon ist auf einem Server oder an einem Gerät
passiert — der Sprint hat Code und Doku gebaut, und zwar ausdrücklich
ohne ChirpStack-Änderung und ohne Downlink an ein echtes Gerät.

**Die Reihenfolge ist nicht beliebig.** Jeder Schritt setzt voraus, dass
der vorige gehalten hat, und zwei Schritte sind Pflicht-Stopps: ohne sie
darf kein Relais eine Last schalten.

### Schritt 0 — die Angaben für den Elektriker

**Aus der Hersteller-Anleitung des 16ASPM**, vom Betreiber beigebracht am
01.11.2026. Diese Seite ist die, die mit zur Dose geht.

**Klemmen:** `L` · `N` · `N` · `Lout`.

**Einbauort — und das ist die Angabe, die man leicht übersieht:**
Betriebstemperatur **0–40 °C**. Die Dose gehört deshalb **nicht direkt
neben oder über das Panel**. Ein Infrarot-Panel gibt seine Wärme nach
vorne und nach oben ab; ein Relais, das darüber sitzt, arbeitet im
Dauerbetrieb am oberen Rand seines Bereichs — und sein eigener
Überhitzungsschutz ist derselbe, der in Schritt 4 als
**selbstheilender** Fehlerfall behandelt wird. Ein Gerät, das wegen
seines Einbauorts regelmäßig auslöst, erzeugt dann eine Sperre nach der
anderen.

**LED am Gerät, beim Anmelden:**

| Muster | Bedeutung |
|---|---|
| 2 s an / 1 s aus | Start |
| 1 s an / 1 s aus | Join läuft |
| dauerhaft an | **gejoint** |
| Blinken im Viertelsekunden-Takt | **Join fehlgeschlagen** → AppKey prüfen |

Das letzte Muster ist das nützlichste: es unterscheidet „kein Empfang"
von „falscher Schlüssel", und beide sehen in der ChirpStack-Oberfläche
gleich aus, nämlich als Gerät, das nie erscheint. Wer vor dem Gerät
steht, sieht den Unterschied in vier Sekunden.

**Der AppKey wird nur in der ChirpStack-Oberfläche eingetragen** — nicht
in eine Datei, nicht in einen Chat, nicht ins Repo.

### Schritt 1 — Codec und Geräteprofil in ChirpStack

**Je Server von Hand in der Oberfläche.** Es gibt keinen automatischen
Weg; ein Repo-Codec ist **nicht** der ChirpStack-Stand (§5.22, hat beim
Vicki zwei Sprints Verifikationsarbeit gekostet).

1. ChirpStack-Oberfläche → Device profiles → **Add device profile**
   - Name: frei waehlbar — angelegt ist `Relais 16ASPM` (Betreiber,
     01.11.2026). **Nichts im Programm greift auf den Profilnamen zu:** in
     der Datenbank steht `MC-LW-16ASPM-01` als `device.model`, das ist
     unser eigenes Feld, und `provision_devices.py` arbeitet mit der
     Profil-ID. Hier stand bis dahin `MClimate 16ASPM` als waere es
     verbindlich.
   - Region: **EU868**
   - MAC version / Regional parameters: wie beim Vicki-Profil
   - **Device-supports class C: an.** Das ist der Unterschied zum Vicki.
     Ohne diesen Schalter stellt ChirpStack Downlinks in die
     Warteschlange, statt sie sofort zu senden, und der Wächter
     verlässt sich auf die sofortige Zustellung.
2. Tab **Codec** → Payload codec: `JavaScript functions`
3. Inhalt von `infra/chirpstack/codecs/mclimate-16aspm.js` **vollständig**
   einfügen. Nicht ergänzen, nicht mischen — die Datei ist in sich
   geschlossen.
4. Speichern.

**Prüfung, und sie ist nicht optional:** sobald das erste Gerät
angemeldet ist, im **Events-Tab** einen Uplink öffnen. Der
`object`-Block muss `report_type`, `relayState` und `power_W` zeigen.
Steht dort nichts, ist der Codec nicht gelaufen — bei der Goja-Engine
heißt das meist ein Syntaxfehler, und sie meldet ihn nicht an der
Oberfläche.

### Schritt 2 — Test-Relais **ohne Last** anmelden

Ein 16ASPM auf dem Tisch, **keine** angeschlossene Last. Alles Weitere
passiert an diesem Gerät, bis es sich bewährt hat.

Danach die Firmware lesen (`0x04`). **Unter Firmware 1.4 ist der Pilot
mit diesem Gerät beendet:** die Timer-Befehle `0x55`–`0x58` und der
Schaltgrund `0x54` kommen erst ab 1.4, und ohne Timer ist S1 („EIN nur
befristet") nicht erfüllbar. Ein solches Gerät darf nicht in Betrieb
genommen werden.

### Schritt 3 — PFLICHT-STOPP: was bedeutet „previous state"?

**Der Versuch, der den Wächter-Entwurf entscheidet** (AE-78 §4). Ohne
Last, am Tisch:

```
1. 0xC1 00                   Relais AUS, Ausgangszustand
2. 0x57 01 00 3C             EIN für 60 s
3. nach ~20 s: 0x57 01 00 3C erneut EIN für 60 s
4. beobachten (0xB1, Keepalive, 0x54)
```

| Beobachtung | Bedeutung | Folge |
|---|---|---|
| fällt bei **~80 s** ab | „previous state" ist der dauerhafte Zustand | `REFRESH` darf freigegeben werden |
| bleibt **EIN** | „previous state" ist der Zustand vor dem Befehl | `REFRESH` bleibt gesperrt, `EXPIRE_AND_RESEND` ist der einzige Weg |

**Ergebnis in AE-78 eintragen.** Es ist die Antwort auf eine Frage, die
die Hersteller-Doku offen lässt, und sie wird nicht noch einmal
gemessen.

`0x54` ist dabei das Beweismittel: es unterscheidet Timer-Ablauf
(`radio_timer`) von Befehl (`radio_set_or_flip`), Taster
(`manual_button`) und Schutzauslösung.

### Schritt 3a — der Taster am Gerät: holt der Wächter es zurück?

**Zweimal kurz auf den Knopf schaltet das Relais von Hand um**
(Hersteller-Anleitung, 01.11.2026). Damit gibt es einen Weg, das Relais
einzuschalten, der an der Steuerung vorbeigeht — und die Frage des
Betreibers ist die richtige: **merkt der Wächter das und schaltet es
ab?**

**Die Antwort aus dem Code lautet ja, mit zwei Bedingungen.**

`rules/relais_waechter.naechste_aktion` prüft in verbindlicher
Reihenfolge, und Regel 2 ist diese: will der Regler **AUS** und das Gerät
**meldet EIN**, geht ein `SENDE_AUS` hinaus, mit dem Grund
`aus_gewuenscht`. „Sicherheit vor Komfort, und AUS braucht keine
Bedingung" — kein Mindestlauf, keine Pause, kein Timer hält es auf. Der
Orchestrator läuft alle **60 Sekunden**.

Die zwei Bedingungen:

1. **Der Zustand muss ankommen.** Der Wächter kennt nur den **gemeldeten**
   Zustand aus `relay_reading`; der Taster am Gerät schreibt dort nichts.

   **Das Gerät meldet die Umschaltung von selbst.** Hier stand zuerst, die
   Hersteller-**Anleitung** lasse das offen — das war richtig über die
   Anleitung und falsch über unseren Stand: `0x5d` ist „manuelle
   Umschaltung am Taster", der Codec dekodiert es seit Sprint 24 mit
   `relayState` und `manualSwitch`, und `werte_aus_codec` schreibt den
   Zustand in `relay_reading`. Die Kette ist vollständig; der Wächter
   greift im nächsten Takt, also binnen einer Minute.

   Der Fehler war die Reihenfolge der Quellen: ich habe eine Lücke in der
   Anleitung gemeldet, ohne vorher im **eigenen** Codec nachzusehen — und
   dort stand die Antwort (§5.68, eine Ebene tiefer: nicht der
   Server-Zustand, sondern der eigene Code-Zustand).

   **Offen bleibt die Dauer**, nicht das Ob: ob `0x5d` binnen Sekunden
   hinausgeht oder erst mit dem nächsten Bericht. Das ist die Prüfung für
   den Tischversuch, siehe unten.
2. **Das Relais muss in Betrieb genommen sein.** `relay_service.darf_schalten`
   lässt vor gesetztem `commissioned_at` **keinen** Befehl hinaus (S3), und
   eine stehende Schutz-Sperre blockiert ebenfalls (S4). **Im
   Eingangstest, solange das Relais nur angelegt ist, bleibt ein von Hand
   eingeschaltetes Relais also eingeschaltet** — und das ist richtig so:
   ein Gerät, dessen Verhalten nach Stromrückkehr noch nicht geprüft ist,
   soll keine Befehle bekommen. Wer es aus will, drückt noch zweimal.

**Die Messung, ohne Last, am Tisch** — sie hängt an Schritt 3 an und
kostet zwei Minuten:

```
1. 0xC1 00                   Relais AUS, Ausgangszustand
2. zweimal kurz auf den Knopf
3. Uhrzeit notieren
4. Uplinks beobachten: kommt eine Zustandsmeldung, und wie schnell?
5. 0x54 lesen                Grund der letzten Aenderung
```

| Beobachtung | Bedeutung |
|---|---|
| Meldung binnen Sekunden, `0x54` → `manual_button` | der Wächter greift im nächsten Takt, also binnen einer Minute |
| Meldung erst mit dem nächsten Bericht | der Wächter greift erst dann — die Dauer in AE-78 eintragen |
| keine Meldung | der Taster ist für die Steuerung **unsichtbar**; dann gehört er in das Handbuch als Handgriff, der nur von Hand zurückgenommen wird |

**Warum das nicht erst im Betrieb auffallen darf.** Ein Relais, das von
Hand eingeschaltet wurde und das niemand zurückholt, heizt ein Panel
ohne Zeitgrenze — und genau dagegen ist S1 gebaut („EIN nur befristet").
Der Taster ist der einzige Weg, der S1 umgeht. Ob die Steuerung ihn
sieht, ist deshalb keine Nebenfrage.

### Schritt 4 — PFLICHT-STOPP: die zwei Rücklesungen

**Beide, nicht eine** (S4). **Seit Sprint 24b läuft das über die
Oberfläche:** Geräteseite des Relais → **Provisionieren**. Der Handgriff
schickt die vier Downlinks in der richtigen Reihenfolge (setzen, setzen,
lesen, lesen) und zeigt danach beide Rücklesungen als bestätigt oder
nicht bestätigt. Kein Datenbank-Zugriff mehr.

**Der Handgriff läuft im Hintergrund, und der Knopf kehrt sofort
zurück** (01.11.2026). Zwischen den **fünf** Downlinks — Version, setzen,
setzen, lesen, lesen — liegen je 15 Sekunden, weil der 16ASPM je Uplink
offenbar nur **eine** Befehlsantwort anhängt: an Relais 109 ergaben zwei
Lesebefehle fünf Sekunden hintereinander **eine** Antwort, und nach der
pausenlosen Provisionierung fehlte die Antwort auf `0x5A`.

Das sind rund **75 Sekunden**, und solange sie im Request liefen, brach
die Oberfläche nach etwa 30 ab (`signal is aborted without reason`). Das
Backend lief weiter und hat alles gesendet — **der Handgriff war
erfolgreich und sah wie ein Fehlschlag aus**, und das ist die teuerste
Sorte Rückmeldung, weil der nächste Schritt ein zweiter Versuch ist.

Seither sendet ein Hintergrund-Auftrag. Die Geräteseite zeigt
**„Provisionierung läuft …"**, sperrt den Knopf und sieht selbst nach;
ein zweiter Anstoß während eines Laufs wird mit **409** abgewiesen — zwei
Läufe gleichzeitig wären zehn Downlinks ohne Pause, also genau der
Zustand, gegen den die Pause gebaut ist.

Die Pause steht in den Settings (`relay_provision_pause_s`, Vorgabe 15);
`0` stellt das alte Verhalten her. Ohne Pause ist der Handgriff schneller
und **unvollständig** — und eine fehlende Rücklesung sieht aus wie ein
Gerät, das nicht antwortet.

**Die 15 Sekunden sind inzwischen belegt** (01.11.2026, drei
Beobachtungen an 109): bei **5 Sekunden** Abstand kam nur **eine** von
zwei Antworten, bei **15** kamen **alle fünf** der Provisionierung, bei
**20** beide von zwei. Die Antwort selbst braucht rund **14 Sekunden** —
das blockiert nichts, denn das Gerät hängt sie an den nächsten Uplink.
Die Pause hält die **Befehle** auseinander und wartet nicht auf
Antworten. Zeigt sich das an einem anderen Gerät anders, ist die Zahl die
erste Stelle, an der man dreht — nicht der Mechanismus.

**Und die Anleitung schweigt dazu.** Der Zustand nach Stromrückkehr ist
in der Hersteller-Anleitung **nicht dokumentiert** (geprüft am 01.11.2026).
Deshalb bleibt dieser Schritt Pflicht und wird nicht durch einen Blick
ins Datenblatt ersetzt: `0x5E 02` setzen, rücklesen, und in Schritt 5
die Sicherung aus und ein. Eine undokumentierte Vorgabe ist keine
Vorgabe, sondern eine Annahme (§0 S5).

Das Gerät hat zwei voneinander unabhängige
Wege, von selbst wieder EIN zu werden, und bei beiden ist die
Hersteller-Vorgabe `last_state`:

| Setzen | Rücklesen | Erwartung |
|---|---|---|
| `0x5E 02` | `0x5F` → `02` | AUS nach Stromrückkehr |
| `0x59 01` | `0x5A` → `01` | AUS nach Erholung vom Überhitzungsschutz |

**Achtung auf die Bytes:** AUS ist bei `0x5E` die **`02`**, bei `0x59`
die **`01`**. Dieselbe Bedeutung, verschiedene Werte, und `0x59` kennt
überhaupt kein „ON". Wer die Zuordnung überträgt, sendet einen
undokumentierten Wert und erfährt es nicht.

**Der zweite Weg ist der unauffälligere und deshalb der wichtigere.** Die
Doku sagt zur Erholung ausdrücklich, das Relais sei „returned to its
previous state after recovering from the protection event", und die
Erholung passiert **von selbst**. Ein Panel, das wegen Hitze abgeschaltet
hat, käme nach dem Abkühlen zurück, ohne dass jemand etwas gesendet hat.

**Ohne beide bestätigten Rücklesungen lässt sich „in Betrieb genommen"
nicht setzen.** Die Prüfung sitzt im Backend
(`services/relay_service.nimm_in_betrieb`), nicht im Formular — sie gilt
also auch für die API und für jedes Skript.

### Schritt 5 — Stromausfalltest, weiter ohne Last

`0x5E 02` ist gesetzt, Relais per Timer EIN, dann **Strom weg und
zurück**. Erwartung: das Relais ist **AUS**.

Kommt es EIN zurück, hat die Einstellung nicht gesessen, und `0x5F` hat
dann vorher etwas anderes gemeldet — in diesem Fall ist der Befund die
Abweichung zwischen Rücklesung und Verhalten, und das ist ein eigener
Pflicht-Stopp.

### Schritt 6 — Fühler-Vicki unmontiert, 24 Stunden

Eine Vicki in den Raum legen, **nicht** montieren, Rolle „nur messen"
setzen und die Kindersicherung (`0x07 01`) — danach mit `0x14` oder am
`child_lock`-Feld des nächsten Keepalives nachsehen, dass sie sitzt.

Nach 24 Stunden prüfen:

- Messwerte kommen und sind plausibel
- `health_state` bleibt `healthy`
- die bekannten Motorfehler (Geräte 027, 056, 100) stehen als
  `calibration_failed` in den Zeilen und haben den `health_state`
  **nicht** verschlechtert

Der letzte Punkt ist der, auf den es ankommt: ein Fühler, der aus dem
Zonen-Aggregat fällt, nimmt der Zone ihren Istwert, und dann schaltet
der Regler nach S5 alles ab — in einem Raum, dessen Fühler einwandfrei
**messen**.

### Schritt 6a — Fühler-Rolle setzen (Vicki 027, 056) und den Trace prüfen

**Der Handgriff, der die beiden Pilot-Zimmer in Gang bringt.** Vicki 027
liegt in „Bar" (Zone „Barbereich"), Vicki 056 in „Rezeption" (Zone
„Eingang"). Beide sind seit dem 24.10. einer Zone zugeordnet, haben aber
**keine Rolle** — und genau das war der Befund: der Layer
Geräte-Sicherheit erkannte sie als abgenommen und erzwang **10 °C** für
den ganzen Raum.

1. Geräteseite des Fühlers öffnen → **Rolle „nur messen" setzen**
   (Admin). Der Handgriff schickt die Kindersicherung gleich mit.
2. **Kindersicherung nachsehen.** Sie ist erst mit dem nächsten
   Keepalive bestätigt; bis dahin steht sie als nicht bestätigt. Wer es
   genauer braucht: `sensor_reading.child_lock` der jüngsten Zeile.
3. **Schicht-Trace des Zimmers öffnen.** Erwartung **während der
   Betriebszeit**:

   | Zimmer | Raumtyp | Soll im Trace | Grund |
   |---|---|---|---|
   | Bar | Raum intern | **21 °C** | Betrieb-Sollwert |
   | Rezeption | Raum mit Exit | **19 °C** | Betrieb-Sollwert |

   Steht dort weiter 10 °C, ist die Rolle nicht angekommen — dann führt
   der Layer Geräte-Sicherheit das Gerät noch unter `detached_devices`,
   und das ist der Prüfpunkt.

   **Außerhalb der Betriebszeit** steht dort der Absenkwert des Raumtyps
   und als Grund „Absenkung". Das ist kein Fehler, sondern der Zweck von
   Schritt 6b.

   **Berichtigung zweier Fassungen dieser Stelle.** Hier stand am
   24.10.2026 zuerst 21/19 (richtig), dann für einige Stunden 18/18 mit
   der Begründung, der hausweite Frei-Sollwert überstimme den Raumtyp
   (falsch). Die 18 kam aus meiner Test-Datenbank; in der Produktion
   trägt die hausweite Zeile für „Belegt" und „Frei" **keinen** Wert, und
   der Raumtyp gewinnt. Seit Sprint 24d gewinnt er bei einem
   Allgemeinbereich auch dann, wenn dort einer eingetragen wird.

### Schritt 6b — Betriebszeiten eintragen (Bar, Rezeption)

**Der Handgriff, der die Bereiche nachts abkühlen lässt.** Ohne ihn
heizen sie rund um die Uhr auf ihren Betrieb-Sollwert — das ist richtig
und teuer.

Je Zimmer: **Zimmerseite → Reiter Stammdaten → Betriebszeit**.

| Zimmer | von | bis |
|---|---|---|
| Rezeption | `07:00` | `22:00` |
| Bar | `15:00` | `24:00` |

`24:00` ist erlaubt und bedeutet Mitternacht. Beide Felder leer heißt
„keine Betriebszeit" — dann gilt, was Raumtyp oder Haus vorgeben.

**Prüfen, nicht glauben:** nach dem Speichern den Schicht-Trace des
Zimmers öffnen. Innerhalb der Betriebszeit steht dort der Betrieb-
Sollwert, außerhalb der Absenkwert und als Grund „Absenkung". Wer es
genau wissen will, prüft zur Grenze hin — eine Minute vor und eine nach
der Öffnung.

**Was dabei nicht passieren darf:** Die Felder erscheinen nur bei einem
Zimmer mit **nicht buchbarem** Raumtyp. Stehen sie bei einem Gästezimmer,
ist etwas anderes kaputt — dann melden, nicht ausfüllen: intern sind es
die Grenzen des Nachtfensters, und an einem Gästezimmer würde dieselbe
Eingabe die Nachtabsenkung dieses Zimmers umstellen.

**Warum beides zusammen gehört.** Die Rolle nimmt das Gerät aus der
Geräte-Sicherheit **und** aus dem Sollwert-Dispatch. Ohne sie heizt der
Pilot nie (10 °C), mit ihr bekommt das Gerät keine Sollwerte mehr — und
dann wäre ein drehbares Rad ohne Sperre eine Einladung zu einer
Verstellung, die niemand umsetzt.

### Schritt 6c — Tagesplan, wenn eine Zeit nicht reicht (21.11.2026)

**Wann statt 6b.** Die Betriebszeit ist **ein** Fenster mit **einem**
Wert. Soll ein Bereich zu verschiedenen Zeiten verschieden warm sein —
morgens zum Fruehstueck waermer als ueber den Tag —, ist das ein
**Tagesplan**: beliebig viele Fenster am Tag, je Fenster ein eigener
Sollwert, alles dazwischen Absenkung.

Je Zimmer: **Zimmerseite → Reiter Stammdaten → Tagesplan**. Eine Zeile je
Fenster (von, bis, Soll °C), darunter ein Balken fuer den ganzen Tag —
gefuellt ist Fenster, schraffiert ist Absenkung.

| von | bis | Soll | gemeint |
|---|---|---|---|
| `06:00` | `08:00` | 25 | Fruehstueck |
| `08:00` | `21:00` | 22 | Tagbetrieb |
| — | — | Absenkung des Raumtyps | 21:00 bis 06:00 |

> **Steht ein Tagesplan, wirkt die Betriebszeit dieses Zimmers NICHT.**
> Sie bleibt eingetragen und gilt wieder, sobald der Plan geloescht ist
> (leere Liste speichern). Das Betriebszeit-Formular sagt es, solange ein
> Plan steht — ohne diesen Satz stuenden dort zwei Uhrzeiten ohne
> Wirkung. **Nicht beide pflegen**: zwei Zeitplaene uebereinander waeren
> zwei Antworten auf eine Frage, und welche gewinnt, koennte niemand
> sehen.

**Die Regeln der Eingabe**, alle drei abgewiesen statt stillschweigend
zurechtgebogen:

* **Kein Fenster ueber Mitternacht.** 23:00-01:00 wird abgelehnt; dafuer
  zwei Zeilen, `23:00`-`24:00` und `00:00`-`01:00`. `24:00` ist wie bei
  der Betriebszeit erlaubt und heisst Mitternacht.
* **Keine Ueberschneidung.** Aneinander **stossen** duerfen die Fenster:
  endet eines um `08:00`, darf das naechste dort beginnen, und `08:00`
  gehoert dann zum naechsten. Geprueft wird dreifach — im Formular (beim
  Tippen), im Endpunkt (bei der Anfrage) und als `EXCLUDE`-Bedingung in
  der Datenbank (bei zwei Admins gleichzeitig).
* **Sollwert 10 bis 30 °C**, die Grenzen der Vicki. Die Kappung in
  Schicht 5 biegt ohnehin zurecht; eine Zahl zu speichern, die nie
  ankommt, waere ein Feld ohne Wirkung.

**Pruefen, nicht glauben:** nach dem Speichern den Schicht-Trace des
Zimmers oeffnen. Schicht 2 nennt dann **das Fenster** (`tagesplan_fenster:
id=… fenster=[06:00,08:00)`) und als Herkunft „Tagesplan"; in einer
Luecke steht `tagesplan_luecke` und als Grund „Absenkung". Zur Grenze hin
pruefen — eine Minute vor und eine nach `08:00`.

**Im Verlauf** zeichnet das Diagramm die Luecken des Plans als
Absenk-Band und schreibt „Absenkung nach Tagesplan" in die Unterschrift.
Steht dort weiter eine einzelne Uhrzeit, ist der Plan nicht angekommen.

**Nur Administratoren.** `PUT /api/v1/rooms/{id}/tagesplan`, mit
Audit-Eintrag `ROOM_DAY_PLAN_SET` (alter und neuer Stand, in Uhrzeiten).
Ein **Gaestezimmer** weist der Endpunkt mit 422 ab: dort bestimmt die
Belegung und das Rad an der Wand, nicht die Uhr.

### Schritt 7 — erst jetzt: Relais mit Last

Reihenfolge: Last anschließen → **Provisionieren** (die Einstellungen
überleben einen Austausch nicht zwangsläufig) → beide Rücklesungen
abwarten → **dann** „In Betrieb nehmen". Alles auf der Geräteseite,
alles nur für Admins, jeder Handgriff mit Audit-Eintrag.

Erst mit diesem Kennzeichen gehen überhaupt Schaltbefehle an das Gerät
(S3) — und der Knopf erscheint nur, wenn **beide** Rücklesungen
bestätigt sind. Die Prüfung sitzt trotzdem im Backend: ein Knopf, der
nicht erscheint, ist Bedienung, keine Sicherheit (`test_api_relays.py`,
Mutationsprobe M12).

**Nach einer Schutzauslösung** bleibt das Relais aus, bis ein Admin auf
der Geräteseite **Schutz-Sperre aufheben** drückt. Das Gerät erholt sich
selbst; ohne diesen Handgriff wäre der Vorfall nach einer Minute
unsichtbar.

### Schritt 8 — Feldtest, drei Wochen

| Kriterium | Grenze |
|---|---|
| Temperatur in der Zone | ± 0,7 K um den Sollwert |
| Schaltzyklen | höchstens 3 pro Stunde und Gerät |
| Wächter-Ausfalltest | Server anhalten → Relais fällt ab, Gerät meldet AUS |
| Erreichbarkeit | kein Gerät länger als 15 min unbemerkt offline |

Die Schaltzyklen stehen in `device.switch_cycles`; die Mindestlaufzeit
und Mindestpause von je 10 Minuten lassen rechnerisch höchstens drei
Zyklen je Stunde zu. Mehr heißt, dass eine der beiden Zeiten nicht
greift.

**Seit dem 13.11.2026 zählt die Spalte jede gemeldete Einschaltung**, also
auch eine über den Handschalter oder nach einer Stromrückkehr — vorher nur
die vom Orchestrator bestätigten. Für dieses Kriterium heißt das: ein Wert
über drei ist erst dann ein Befund über die Mindestzeiten, wenn am Gerät
niemand von Hand geschaltet hat.

**Der Wächter-Ausfalltest gehört in die Mitte des Feldtests, nicht an
sein Ende.** Er ist die einzige Prüfung, die zeigt, dass die ganze
Konstruktion ihren Zweck erfüllt — und wenn er scheitert, will man das
nicht nach drei Wochen Betrieb erfahren.

### Was in diesem Abschnitt **nicht** vorkommt

| Punkt | Warum |
|---|---|
| Sollwerte je Zone für nicht buchbare Räume | **Entschieden am 24.10.: wird nicht gebaut.** Allgemeinflächen werden je als eigenes Zimmer mit eigenem Raumtyp angelegt — so sind „Bar“ und „Rezeption“ schon umgesetzt. Die Bedingung, unter der die Frage zurückkommt, steht in AE-78 §10 |
| Übersteuerung in nicht buchbaren Räumen (S6) | späterer Sprint, zusammen mit den Mutationsproben M6 und M8 |
| Oberfläche | **gebaut (Sprint 24b).** Provisionieren, in Betrieb nehmen, zurücknehmen, Schutz-Sperre aufheben und die Fühler-Rolle laufen auf der Geräteseite — alle nur für Admins, alle mit Audit. Der SQL-Weg ist damit nicht mehr nötig, und das war wichtig: ein Datenbank-Zugang ist keine Rollenprüfung |
| Leistungstakt, Lastmanagement, Energiereports | ausdrücklich nicht im Sprint-Umfang |

**Querverweise:** AE-78 (die Architektur-Notiz mit allen belegten
Hersteller-Angaben und den offenen Punkten), §5.21 (Codec-Routing über
`bytes[0]`), §5.22 (Codec-Re-Paste je Server), §5.28 (Downlinks über
MQTT), §0 S4 (Hardware-Schutz), §10h (Pairing-Ablauf beim Vicki, als
Vorlage für Schritt 2).

## 10al. Der zweite Wächter: Abstand zur letzten Belegungsliste

**Was er beantwortet.** §10ai beschreibt den Wächter, der fragt: „kam
**heute** eine Liste?" Fallen die Listen um 15:30 und 19:30 aus, bleibt
die Ampel grün — es kam ja eine, nämlich die um 08:30. Seit Sprint 23 T3
fragt ein zweiter: „wie lange ist die letzte her?"

**Wann er anschlägt.** Innerhalb des Versandfensters (08:30 bis 19:30
Ortszeit), wenn die letzte angewandte Liste länger als **8 Stunden**
zurückliegt. Dann steht ein Eintrag `OCCUPANCY_IMPORT_GAP` im Protokoll,
und es geht eine Mail an die Alarm-Adresse — höchstens eine pro Tag,
wie beim anderen Wächter.

**Warum 8 und nicht 3** (die Zahl aus dem Sprint-Brief): die Listen
kommen um 08:30, 15:30 und 19:30. Die **regulären** Abstände sind damit
7 Stunden und 4 Stunden. Eine Schwelle von 3 hätte jeden Tag um 11:31
angeschlagen — und ein Melder, dem niemand mehr glaubt, überwacht nichts.
8 liegt eine Stunde über dem größten regulären Abstand.

**Was er fängt und was nicht:**

| Fall | Wer meldet |
|---|---|
| keine Liste den ganzen Tag | der tägliche Wächter (§10ai), ab 10:00 |
| 15:30-Liste fällt aus | **dieser** Wächter, ab 16:31 |
| 19:30-Liste fällt aus | niemand am selben Abend — das Fenster ist zu. Der tägliche Wächter meldet es am nächsten Morgen, wenn auch die 08:30-Liste fehlt |
| nachts keine Liste | niemand, und das ist richtig |

Die Lücke in der dritten Zeile ist bekannt und bewusst: sie zu schließen
hieße, je Liste eine Soll-Zeit zu führen statt eines rollenden Abstands.
Das ist der bessere Entwurf und mehr Arbeit, als dieser Task hatte.

**Verstellen.** `IMPORT_MAX_GAP_HOURS` in `.env` (leer = aus),
`IMPORT_WINDOW_START_LOCAL` / `IMPORT_WINDOW_END_LOCAL` für das Fenster.
Nach einer Änderung startet der Deploy die Dienste ohnehin neu.

**Wenn die Mail kommt:** zuerst in der Oberfläche unter Einstellungen →
Belegungs-Import nachsehen, ob eine Liste **abgelehnt** wurde (dann steht
dort der Grund). Kam gar keine, ist die Frage, ob sie verschickt wurde —
und das steht nur im Postfach.

## 10ak. Lücke im Verlauf prüfen: fehlen Messwerte oder ist es die Anzeige?

**Anlass (25.10.2026).** Im Zimmer-Verlauf der Umstellungsnacht
24./25.10. fehlte in der Bad-Zone ein Stück von etwa 00:40 bis 06:00.

**Was die Anzeige nicht kann.** Die Zeitachse rechnet in UTC und
beschriftet in Ortszeit. Die doppelt vorhandene Stunde der Rückstellung
sind damit **zwei verschiedene** Punkte auf der Achse — die Linie bleibt
dort durchgehend, nur die Beschriftung trägt zweimal „02:00". Eine
Darstellungs-Lücke kann daraus nicht entstehen. Seit Sprint 24e steht
die Zeitzone deshalb unter dem Diagramm („Zeiten in CET"), damit die
doppelte Beschriftung nicht wie ein Fehler aussieht.

**Was die wahrscheinliche Erklärung ist.** Eine Vicki, bei der sich
nichts ändert, meldet bis zu **sechs Stunden** nichts
(`HEARTBEAT_INTERVAL`). Eine Lücke von fünf Stunden ist damit normaler
Betrieb und kein Ausfall — sie fällt nur auf, wenn man hinsieht.

**Die Abfrage, die es entscheidet.** Sie zählt die Messwerte je Stunde
in Ortszeit für ein Zimmer und eine Nacht:

**SSH (Server, root):**

```bash
docker exec -i deploy-db-1 psql -U heizung -d heizung -v ON_ERROR_STOP=1 <<'SQL'
SELECT date_trunc('hour', sr.time AT TIME ZONE 'Europe/Vienna') AS stunde_ortszeit,
       hz.name                                                  AS zone,
       count(*)                                                 AS messwerte,
       count(sr.temperature)                                    AS mit_temperatur
  FROM sensor_reading sr
  JOIN device d      ON d.id = sr.device_id
  JOIN heating_zone hz ON hz.id = d.heating_zone_id
  JOIN room r        ON r.id = hz.room_id
 WHERE r.number = '208'                       -- Zimmer anpassen
   AND sr.time >= '2026-10-24 20:00:00+00'    -- Nacht anpassen
   AND sr.time <  '2026-10-25 08:00:00+00'
 GROUP BY 1, 2
 ORDER BY 1, 2;
SQL
```

**Wie das Ergebnis zu lesen ist:**

- **Stunden fehlen ganz** → das Gerät hat nichts gesendet. Bis sechs
  Stunden ist das der Heartbeat; darüber lohnt ein Blick auf
  `health_state` und den Funk.
- **`messwerte` steht da, `mit_temperatur` ist 0** → es kamen nur
  Befehlsantworten. Das ist der Befund, den Sprint 24e behoben hat: die
  Anzeige nimmt seither die jüngste Zeile **mit** Temperatur.
- **Zwei Zeilen für dieselbe Stunde** am Rückstelltag → die doppelte
  Stunde, und zwar korrekt: zwei verschiedene Augenblicke mit derselben
  Ortszeit.

**Was die Abfrage nicht beantwortet:** ob das Diagramm sie richtig
zeichnet. Dafür ist der Verlauf selbst der Prüfpunkt — mit der
Zeitzonen-Angabe darunter.

---

## 10am. Das Handbuch in der Software: wo es liegt, wie man es ändert

**Für wen:** den Betreiber, wenn ein Artikel falsch oder unvollständig ist.

Seit 25.10.2026 hat die Oberfläche einen Menüpunkt **Handbuch** (Gruppe
**Übersicht**, direkt unter „Belegungen", für alle Rollen lesbar). Darin:
23 Artikel in vier
Kategorien, eine Suche, auf jeder Seite ein „?" zum passenden Artikel, und
eine Druckansicht für den Ordner an der Rezeption.

### Die drei Adressen

| Adresse | Was dort steht |
|---|---|
| `/handbuch` | Übersicht, Suche über Titel, Überschriften, Text und Stichworte |
| `/handbuch/<name>` | ein Artikel, mit Verzeichnis und Direktlinks auf die Abschnitte |
| `/handbuch/drucken` | alle Artikel auf einer Seite; mit Strg+P drucken |

### Was auf Papier fehlt — und warum

Die aktuellen Sollwerte, Zeiten und Raumtyp-Werte stehen **nicht** im
Ausdruck. Im Bildschirm werden sie beim Öffnen aus der Datenbank gelesen;
auf Papier stünde der Stand des Ausdruckstages und sähe wie eine Zusicherung
für morgen aus. Statt der Tabelle steht dort ein Satz, wo die Werte zu finden
sind.

Gedruckt wird dagegen die **Zeichnung der Heizlogik**: die Reihenfolge der
sechs Schichten ändert sich nicht mit einem Sollwert.

### Einen Artikel ändern

Die Artikel sind Textdateien im Repo, nicht Datenbank-Einträge:

```
frontend/content/handbuch/<name>.md
```

Es gibt bewusst **keine** Bearbeitungsoberfläche. Wer das Handbuch ändert,
ändert Software-Verhalten oder beschreibt es — beides gehört in einen Pull
Request, und so wandert die Beschreibung mit der Änderung (AE-79, CLAUDE.md
§3.13).

Ein Hinweis an den Entwickler genügt also: *„Artikel X sagt Y, richtig ist
Z."* Das Datum oben im Artikel (`Stand`) zeigt, wie alt die Aussage ist —
weicht es stark vom letzten Merge ab, ist das der erste Verdacht.

Was CI prüft: jede Seite der Seitenleiste hat einen Artikel, jeder Artikel
ein Datum, jeder Verweis ein Ziel
(`backend/tests/test_handbuch_spiegel.py`). Was CI **nicht** prüfen kann:
ob der Text stimmt. Dafür steht in jedem Pull Request die Zeile
`Handbuch: angepasst / nicht nötig, weil …`.

### Welches Markdown ein Artikel versteht

Der Parser ist ein eigener, kleiner
(`frontend/src/lib/handbuch/markdown.ts`) — kein `marked`, kein `remark`,
und bewusst kein HTML aus der Datei in die Seite. Er kennt:

| Schreibweise | Ergebnis |
|---|---|
| `#` oder `##` am Zeilenanfang | Abschnitt — steht im Verzeichnis und in der Suche |
| `###` bis `######` | Zwischenüberschrift, alle auf derselben Stufe dargestellt |
| `- Punkt` / `1. Punkt` | Liste |
| <code>&#124; a &#124; b &#124;</code> mit Trennzeile | Tabelle |
| `> Satz` | Zitatblock |
| `---` allein in einer Zeile | Trennlinie |
| `**fett**`, `` `code` ``, `[Text](Ziel)` | im Fließtext |
| `{{werte}}`, `{{karte}}` | lebender Inhalt aus der Datenbank |

**Alles andere wird als Text gezeigt**, nicht weggelassen — eine Zeile,
die der Parser nicht kennt, soll sichtbar falsch aussehen und nicht
verschwinden. Eine Raute ohne Leerzeichen dahinter (`#stichwort`) ist
deshalb gewöhnlicher Text.

Bis zum 08.12.2026 war das für `####` anders: der Parser erkannte nur
`##` und `###`, verwarf die Zeile aber im Absatz-Zweig — und **hing
dabei endlos**. Eine einzige vierstufige Überschrift in einem Artikel hat
damit `next build` mit `JavaScript heap out of memory` abgebrochen. Seit
dem Fix verbraucht jeder Schleifendurchlauf mindestens eine Zeile, und
ein Verstoß dagegen wirft eine Ausnahme mit der Zeilennummer statt den
Speicher zu füllen.

### Vier Seiten sind leer, und das Handbuch sagt es

`Profile`, `Temperaturverlauf`, `Gateway` und `Saison` sind Platzhalter —
seit Sprint 9.13b. Der jeweilige Artikel benennt das und sagt, wo die Sache
heute steht:

| Leere Seite | Wo es heute steht |
|---|---|
| Profile | Nachtabsenkung unter „Temperaturen & Zeiten", Unterschiede je Raumtyp unter „Raumtypen" |
| Temperaturverlauf | Tab „Verlauf" auf der Zimmer-Detailseite |
| Gateway | Kachel „Geräte online" auf dem Dashboard, dann „Thermostate" |
| Saison | Sommermodus unter „Szenarien" |

### Zwei Begriffe, die auseinandergehalten werden

Beide Aufgaben hießen in der Planung „T3". Im Handbuch und hier stehen sie
deshalb mit Abgrenzung:

| Begriff | Was es ist | Stand |
|---|---|---|
| **Listen-Wächter** | Mail, wenn acht Stunden keine Belegungsliste kam. Schwelle: Server-Einstellung `IMPORT_MAX_GAP_HOURS`, Vorgabe 8 | im Betrieb seit 25.10.2026, §10al |
| **Relais-Test T3.0** | Messung am Relais-Pfad der Infrarot-Heizkörper | offen; es ist kein Relais montiert, §10aj |

Wer eines von beiden sucht, sucht nicht nach „T3", sondern nach dem, was es
tut.

---

## 10an. Die Gast-Sperre: zwei Formen, und welche wann

**Für wen:** die Rezeption. Ein Gast dreht am Thermostat, das Zimmer
reagiert anders als er erwartet, und er beschwert sich.

### Was die Sperre tut

Sie verwirft Drehungen am Thermostat. Die Steuerung heizt weiter nach
Plan; nur die Eingabe am Gerät wird nicht mehr übernommen. Die
Wunschtemperatur von der Rezeption geht weiterhin
(**Temperatur ändern** auf der Zimmerseite).

Nicht zu verwechseln mit dem Zimmerstatus **gesperrt** — dort nimmt die
Steuerung das Zimmer ganz heraus.

### Die zwei Formen

Seit 25.10.2026 fragt die Oberfläche beim Sperren, wie lange:

| Form | Gilt | Wann richtig |
|---|---|---|
| **Bis Check-out** | endet mit der Abreise von selbst | der Regelfall — es geht um **diesen** Gast |
| **Dauerhaft** | bleibt, bis jemand sie aufhebt | das Zimmer selbst soll kein bedienbares Rad haben |

**Nehmen Sie „Bis Check-out", wenn Sie zweifeln.** Eine dauerhafte
Sperre, die niemand zurücknimmt, trifft den nächsten Gast: er dreht, es
passiert nichts, und niemand an der Rezeption weiß, warum — die Ursache
ist eine Entscheidung von vorletzter Woche.

Ist gesperrt, steht **unter dem Knopf**, welche Form gilt. Diese Zeile
beantwortet die Frage, ob sich später jemand kümmern muss.

### Im Allgemeinbereich

Dort gibt es nur **dauerhaft**. Eine Bar hat keine Abreise; eine Sperre
„bis Check-out" würde nie enden. Die Auswahl sagt das an der Stelle, an
der man sie sucht, und der Server weist sie zusätzlich ab.

### Einen Wert setzen und gleich festhalten (ab 29.10.2026)

Der Knopf oben rechts ist der Weg für „hier soll niemand mehr drehen".
Für den häufigeren Fall — **die Rezeption stellt einen Wert ein und will,
dass er bleibt** — gibt es seit 29.10. das Häkchen im Reiter
**Übersteuerung**:

> ☐ Gast kann bis Check-out nicht ändern

Es ist aus, und es ist nur mit der Dauer **„Bis Check-out"** wählbar.
Anklicken, Wert eintragen, **Anwenden** — das setzt beides in einem
Schritt und beides endet mit der Abreise.

**Nehmen Sie dafür nicht den Knopf oben rechts.** Über ihn ist dieser
Fall nicht erreichbar, in keiner Reihenfolge:

| Was Sie versuchen | Was passiert |
|---|---|
| erst sperren, dann die Temperatur setzen | das Setzen wird abgewiesen |
| erst die Temperatur setzen, dann sperren | der Wert wird beim Sperren aufgehoben |

Beides endet mit einem Zimmer auf dem Plan statt auf Ihrem Wert. Das war
der Befund vom 26.10.2026, und das Häkchen ist die Antwort darauf.

**Sie bleiben handlungsfähig.** Während dieser Sperre können Sie die
Wunschtemperatur weiter ändern — nur das Rad im Zimmer bleibt ohne
Wirkung. Bei der **dauerhaften** Sperre ist das anders: die sperrt auch
Ihre Eingabe, und ihr Weg zurück ist der Knopf oben rechts.

**Im Allgemeinbereich gibt es das Häkchen nicht** — dieselbe Begründung
wie oben: keine Abreise, kein Ende.

### Was beim Sperren noch passiert

Laufende Wunschtemperaturen des Zimmers werden aufgehoben. Die Auswahl
nennt ihre Anzahl, **bevor** man sich entscheidet.

Das gilt für den **Knopf**. Das Häkchen im Übersteuerungs-Dialog hebt
nichts auf — es legt den Wert gerade selbst an (siehe oben).

### Prüfen, ob die Sperre wirklich gefallen ist

Nach der Abreise: Zimmerseite öffnen. Steht der Knopf auf
„Übersteuerung sperren" (nicht „gesperrt"), ist sie gefallen.

Wer es im Protokoll nachsehen will, sucht die Aktion
`ROOM_GUEST_BLOCK_LIFTED_ON_CHECKOUT` zu diesem Zimmer. Eigene Aktion und
nicht ein Eintrag ohne Benutzer: beim Suchen nach „wer hat die Sperre
aufgehoben" ist **„der Check-out"** eine andere Antwort als „niemand
weiß es".

### Was noch nicht geht

Die **Kindersicherung am Gerät** — das Rad dreht sich dann nicht mehr,
statt wirkungslos zu drehen. Das ist vorbereitet, aber **nicht in
Betrieb**: es verlangt Funkbefehle an die Thermostate und einen eigenen
Prüflauf. Bis dahin dreht sich das Rad, zeigt eine Zahl an, und die
Steuerung ignoriert sie.

---

## 10ao. Fenstererkennung im Gerät: einschalten, messen, abschalten (Sprint 23 T2)

**Für wen:** den Betreiber, in der Testwoche. Jeder Befehl hier greift
produktive Hardware an (S4).

> **Pflicht-Stop vor dem ersten Befehl.** Das Werkzeug läuft ohne
> `--ausfuehren` als **Probelauf** und sendet nichts. Der erste Lauf mit
> `--ausfuehren` ist ein Hardware-Eingriff und braucht die Freigabe des
> Betreibers — mit dem Protokoll unten, nicht nebenbei.
>
> **Für die geschlossene Woche ab 01.11.2026 gilt der Lauf weiter unten:**
> „Der kontrollierte Lauf im geschlossenen Haus". Er nennt je Schritt die
> Erwartung und den Rückweg — und einen **Schritt 0**, ohne den der
> 72-Stunden-Befund nichts beweist.

### Was heute gilt

**Die Erkennung ist aus — seit dem 07.11.2026 gemessen, nicht
erschlossen.** Die Vickis liefern sie ab Werk ausgeschaltet (§5.27), und
eingeschaltet wurde sie nie. Belegt mit `0x46` an drei Geräte: zwei
Antworten, beide `enabled = false` mit den Werksvorgaben 1,0 °C / 10 min
(`docs/status/2026-11-07-0x46-abfrage-ergebnis.md`).

Folge: `openWindow` meldet immer `false`, und **Schicht 4 der Heizlogik
reagiert heute allein auf den abgenommenen Kopf**. Wer lüftet, kühlt das
Zimmer, ohne dass die Steuerung es merkt.

Die Dashboard-Kachel „Fenster offen" zeigt seit #394 **„Erkennung
inaktiv"** statt einer 0. Hier stand „steht dauerhaft auf 0" — und genau
das war die gefährlichere Anzeige: eine 0 liest sich als „es ist kein
Fenster offen", richtig ist „niemand hat gemessen".

> ### ⚠ Die Testgeräte sind seit dem 07.11.2026 **86 und 24**
>
> Entscheidung des Betreibers. In diesem Abschnitt stand
> `--nur "105" --nur "110" --nur "306 Schlafzimmer"` — **alle drei Angaben
> sind überholt**, und jede aus einem eigenen Grund:
>
> | alt | warum weg |
> |---|---|
> | `"110"` | **schlechter Funk.** Entscheidung vom 05.11.2026 |
> | `"306 Schlafzimmer"` (Gerät 85) | **10,9 % Paketverlust** über 24 h bei -110 dBm und 1,1 dB SNR; die Nachbarn im selben Zimmer liegen bei 2,7 %. Belegt am 07.11., als genau dieses Gerät die `0x46`-Antwort verlor |
> | `"105"` | **die Zimmernummer trifft beide Geräte des Zimmers** — also auch **25** (105 Bad). Ein Bad ist wegen der Dusche der schlechteste Ort für diesen Test, und niemand hat das gewollt |
>
> **Zur dritten Zeile, der Genauigkeit zuliebe:** dass `--nur` nach
> Nummer **oder** Zone **oder** Etikett **oder** DevEUI wählt, steht seit
> dem 01.11.2026 weiter unten in diesem Abschnitt („Befund: mit den
> Nummern 105–109 …"), und dass eine Zimmernummer **alle** Thermostate
> ihres Zimmers trifft, ist dort ausdrücklich **gewollt** und deshalb
> kein Abbruchgrund. Neu ist hier nicht die Mechanik, sondern ihre Folge
> für **diesen** Test: Zimmer 105 hat zwei Geräte, und eines davon ist
> ein Bad. Das stand nirgends — der Testplan nannte eine Nummer und
> meinte ein Gerät.
>
> **Neu, und beide namentlich statt über die Zimmernummer:**
>
> ```
> --nur "306 Kinderzimmer" --nur "105 Schlafzimmer"
> ```
>
> Das sind die Geräte **86** und **24**, beide mit 2,7 % Verlust. Bäder
> sind damit ausgeschlossen, und zwar durch die Auswahl selbst und nicht
> durch eine Fußnote.
>
> **Warum nicht trotzdem 85, es ist ja das Zimmer mit dem Befund?** Weil
> ein Test dort zwei Aussagen mischt, die sich nicht mehr trennen lassen:
> *die Erkennung hat nicht ausgelöst* und *die Meldung ist verloren
> gegangen*. Bei jedem zehnten Frame ist das kein Randfall.
>
> **Die 49 Ereignisse aus Gerät 85 bleiben trotzdem der Prüfsatz** — aber
> für die **Server**-Erkennung (Schritt 2, passiv). Dort spielt der Funk
> keine Rolle: die Messwerte liegen in der Datenbank, der Verlust von
> 10,9 % hat sie bereits passiert. Einzelheiten:
> `docs/status/2026-11-07-0x46-abfrage-ergebnis.md`.

### Das Werkzeug

```
docker exec deploy-api-1 python -m heizung.scripts.fenstererkennung <befehl>
```

| Befehl | Was er tut |
|---|---|
| `setzen` | `0x45` mit Delta und Dauer, danach `0x46` zum Zurücklesen |
| `aus` | `0x45` mit `enabled=0` — der Rückweg des Abbruchkriteriums |
| `status` | nur `0x46`, fragt den Stand ab |
| `befund` | liest die Datenbank: hat sie ausgelöst, und war es unsere Absenkung? |

**Ohne `--ausfuehren` wird nichts gesendet.** Der Probelauf zeigt die
Ziele mit Firmware und den Bytes — und die **Ausnahmen mit Grund**. Das
ist der Teil, den man vor dem Lauf liest.

**Ausgenommen sind** Geräte auf „nur messen" (die Vickis 027 und 056
liegen als Fühler im Raum und bekommen bewusst keine Befehle), der
Reserve-Pool (ohne Zone, Gerät 100), ausgemusterte Geräte und Relais. Ein
Test hält das fest (`tests/test_fenstererkennung.py`) — vorher nahm das
Bulk-Skript die Fühler mit.

**Ein Tippfehler im Namen bricht ab**, statt stillschweigend nichts zu
tun. Ein leerer Lauf sieht sonst wie „alles ausgenommen" aus.

### Was `status` hinterlässt — und wo man es liest

Die Antwort auf `0x46` landet **seit dem 05.11.2026 in der Datenbank**
(Migration 0038), nicht mehr nur in einer Protokollzeile. Das ist der
Unterschied zwischen „ich habe gefragt" und „ich kann nachsehen": das
Container-Protokoll reichte am Tag des Befunds **18 Stunden** zurück,
und damit war „ist die Erkennung aktiv?" nur durch erneutes Funken
beantwortbar.

**SSH (heizung-test, root)** — der Stand je Gerät, jüngste Antwort:

```bash
cd /opt/heizung-sonnblick/infra/deploy && docker exec -i deploy-db-1 psql -U "$(grep '^POSTGRES_USER=' .env | cut -d= -f2-)" -d "$(grep '^POSTGRES_DB=' .env | cut -d= -f2-)" -P pager=off -c "SELECT DISTINCT ON (s.device_id) d.label, r.number AS zimmer, z.name AS zone, s.ow_detection_enabled AS an, s.ow_detection_delta_c AS delta_c, s.ow_detection_duration_min AS dauer_min, s.time AS bestaetigt_um FROM sensor_reading s JOIN device d ON d.id = s.device_id LEFT JOIN heating_zone z ON z.id = d.heating_zone_id LEFT JOIN room r ON r.id = z.room_id WHERE s.ow_detection_enabled IS NOT NULL ORDER BY s.device_id, s.time DESC;"
```

**Wie das zu lesen ist.** `DISTINCT ON` nimmt je Gerät die **jüngste
Zeile, die das Feld führt** — ein Keepalive ohne `0x46`-Antwort trägt es
nicht und überschreibt deshalb nichts. Ein Gerät, das **gar nicht**
erscheint, hat **nie geantwortet**; das ist nicht dasselbe wie „aus".

> **`ow_detection_enabled` ist nicht `open_window`.** Die erste Spalte
> sagt, ob die Erkennung im Gerät **eingeschaltet** ist, die zweite, ob
> **jetzt** ein Fenster offen ist. Ein Gerät mit ausgeschalteter
> Erkennung meldet `open_window = false` **immer**, ohne je gemessen zu
> haben. Wer die beiden verwechselt, liest aus lauter `false` den Befund
> „es wurde nie gelüftet" statt „die Erkennung war aus" — genau die
> Verwechslung, die am 05.11.2026 offenstand (604.694 Zeilen `false`,
> **null** Zeilen `true`, hausweit).

**Was dort noch nicht steht:** die Antwort auf `0x46` kommt bei Class A
erst mit dem nächsten Uplink des Geräts, also bis zu **zehn Minuten**
nach dem Absenden. Eine leere Ausgabe unmittelbar nach `status` heißt
„noch nicht geantwortet", nicht „antwortet nicht".

### Das Protokoll der Testwoche — fünf Schritte

**Schritt 1 — Probelauf, beide Geräte.**

```
docker exec deploy-api-1 python -m heizung.scripts.fenstererkennung setzen \
    --nur "306 Kinderzimmer" --nur "105 Schlafzimmer"
```

Lesen: stehen genau drei Ziele da? Welche Firmware? `0x45` greift erst ab
**4.2** — bei „(NULL)" oder „4.1" nicht ausführen, sondern melden.

**Schritt 2 — die Messung T2.5, genau EIN Gerät, am Vormittag.**

```
docker exec deploy-api-1 python -m heizung.scripts.fenstererkennung setzen \
    --nur "306 Kinderzimmer" --delta 0.2 --ausfuehren
```

Delta 0,2 ist der **empfindlichste** Wert und ein **Messwert, kein
Betriebswert**. Er beantwortet die Frage, gegen welchen Vorwert das Gerät
vergleicht — die Hersteller-Doku lässt das offen (Stand 22.10.2026). Er
wird mit Fehlalarmen antworten; das ist der Zweck, und er bleibt **nicht**
stehen.

Mindestens ein voller Tag Abstand zur nächsten Absenkung, sonst ist nicht
zu unterscheiden, was ausgelöst hat.

**Schritt 3 — der Betriebswert auf beide.**

```
docker exec deploy-api-1 python -m heizung.scripts.fenstererkennung setzen \
    --nur "306 Kinderzimmer" --nur "105 Schlafzimmer" --ausfuehren
```

1,0 °C und 10 Minuten. Das ist bewusst **nicht** der empfindlichste Wert:
der Vicki-Sensor sitzt am Heizkörper, und jede Absenkung, die *wir*
schicken, schließt das Ventil und kühlt ihn.

**Schritt 4 — echtes Fenster, 15 Minuten, niemand fasst das Gerät an.**

Danach:

```
docker exec deploy-api-1 python -m heizung.scripts.fenstererkennung befund --stunden 2
```

**Schritt 5 — zwei Nächte abwarten, dann der Befund.**

```
docker exec deploy-api-1 python -m heizung.scripts.fenstererkennung befund --stunden 72
```

Zwei Nächte, damit die Absenkung zweimal gemessen ist.

### Das Abbruchkriterium

**Löst die Erkennung auch nur einmal durch eine eigene Absenkung aus —
Nacht, Check-out, Fenster-Sicherheit —, wird sie auf allen Testgeräten
abgeschaltet, der Befund dokumentiert, und in derselben Woche nicht
nachjustiert.**

Der `befund` sagt es selbst: er druckt `ABBRUCHKRITIERUM GETROFFEN` und
liefert Rückgabewert 3. Dann:

```
docker exec deploy-api-1 python -m heizung.scripts.fenstererkennung aus \
    --nur "306 Kinderzimmer" --nur "105 Schlafzimmer" --ausfuehren
```

**Warum nicht nachjustieren.** Die naheliegende Reaktion wäre, das Delta
hochzudrehen, bis es ruhig ist. Das ist derselbe Zug, den §5.82 als
Fehler benennt: den Melder leiser stellen statt die Ursache zu verstehen.
Und die Ursache wäre hier bekannt und unveränderlich — der Sensor sitzt
am Heizkörper. Ein größeres Delta verschiebt nur, wie stark die Absenkung
sein muss.

**Ein einziges Auftreten genügt**, und das ist strenger als es klingt:
ein Fehlalarm heißt, dass Schicht 4 ein Zimmer auf den Sicherheitswert
zieht, während niemand ein Fenster geöffnet hat — bei einem belegten
Zimmer in der Nacht. Eine Erkennung, die das kann, ist schlechter als
keine.

**Für das Kriterium gilt die Absenkung ab 20:00.** Löst sie um 20:05 aus,
ist das ein Treffer und kein Zufall. Der `befund` rechnet in **Ortszeit**
und liest das Nachtfenster aus der Konfiguration; steht dort „RÜCKFALL,
nicht konfiguriert", ist die Angabe im Bericht nicht die des Hauses und
der Befund ist mit Vorsicht zu lesen.

### Was der Bericht nicht beantwortet

Ob zu einer Auslösung **außerhalb** der Absenkung wirklich gelüftet
wurde. Das weiß nur, wer im Zimmer war. Der Bericht nennt Zeitpunkt, Zone
und den Temperaturabfall der zehn Minuten davor — damit ist die Frage
beantwortbar, aber nicht beantwortet.

### Der kontrollierte Lauf im geschlossenen Haus (ab 01.11.2026)

**Entscheidung des Betreibers, 01.11.2026:** das Haus ist bis Donnerstag,
05.11., geschlossen. Die Erprobung läuft als **kontrollierter Test** — die
Fenster öffnet der Betreiber selbst, in 105, 110 und 306.

#### Ersetzt das die 72-Stunden-Variante? **Nein — nur ihre eine Hälfte.**

Die beiden Teile des Protokolls stellen **gegenläufige** Fragen, und nur
eine davon hängt an einem Gast:

| | Frage | Woran sie hängt |
|---|---|---|
| Schritt 4 | Erkennt das Gerät ein **wirklich offenes** Fenster? | daran, dass jemand lüftet |
| Schritt 5 (72 h) | Löst es aus, **ohne** dass gelüftet wurde — durch unsere eigene Absenkung? | an der **Uhr** |

**Schritt 4 wird durch den kontrollierten Test besser, nicht nur
ersetzt.** Im Gästebetrieb wartet man darauf, dass jemand ein Fenster
öffnet, und weiß hinterher nicht genau wann und wie lange. Hier sind
Zeitpunkt, Dauer und Zimmer bekannt und der Lauf ist wiederholbar. Was
§10ao bisher „Was der Bericht nicht beantwortet" nennt — ob zu einer
Auslösung wirklich gelüftet wurde —, ist in dieser Woche beantwortbar,
weil es nur **einen** Menschen im Haus gibt, der ein Fenster öffnet.

**Schritt 5 bleibt nötig**, denn seine Auslöser sind Nachtabsenkung,
Check-out und Fenster-Sicherheit. Keiner davon braucht einen Gast; alle
drei kommen von der Steuerung selbst. Und das Abbruchkriterium hängt
genau an ihnen.

#### Die Falle des leeren Hauses — und warum Schritt 0 Pflicht ist

**Ohne eine Belegung gibt es keine Nachtabsenkung.** Die Absenkung in
`rules/engine.py` (`layer_temporal`) greift nur bei `status == OCCUPIED`,
und der Kommentar dort sagt auch warum: *„in einem leeren Zimmer gibt es
nichts abzusenken, es ist schon auf dem Frei-Sollwert."* Ein freies
Zimmer steht rund um die Uhr auf `t_vacant`.

Folge: ein 72-Stunden-Befund in einem **leeren** Haus liefe mit hoher
Wahrscheinlichkeit grün — und zwar nicht, weil die Erkennung ruhig ist,
sondern weil das Ereignis, gegen das wir prüfen, **nie stattgefunden
hat**. Das ist ein grüner Lauf ohne Aussage (§5.55), und er wäre der
schlechtere Ausgang: er würde die Erkennung freigeben, ohne sie geprüft
zu haben.

**Deshalb beginnt der kontrollierte Lauf mit einer Test-Belegung** in
jedem der drei Zimmer. Damit hält die Engine den Belegt-Sollwert, die
Absenkung um 20:00 ist eine echte Absenkung, und der Befund beantwortet
seine Frage. Derselbe Handgriff hat in §10aq schon einmal getragen — die
Abreise wurde dort über eine gelöschte Test-Belegung geprüft.

#### Befund: mit den Nummern 105–109 wird `--nur "105"` zweideutig

**Gemeldet, nicht umgangen.** `--nur` wählt nach DevEUI **oder**
Etikett **oder** Zimmernummer **oder** „Zimmer Zone"
(`services/geraete_ziele.py`). Die drei neuen Pool-Vickis heißen nach der
Entscheidung vom 31.10.2026 **105, 106, 107** (§10as) — und `105` ist
zugleich die Nummer eines der drei Testzimmer.

**Heute noch folgenlos:** ein Pool-Gerät ohne Zone ist eine **Ausnahme**
(„Reserve-Pool") und bekommt keinen Befehl. Es taucht in Schritt 1 nur in
der Ausnahmeliste auf — eine Zeile mehr zu lesen, kein falscher Downlink.

**Scharf wird es bei der Zuordnung.** Sobald Gerät 105 aus dem Pool in
eine Zone wandert — in ein beliebiges Zimmer —, trifft `--nur "105"`
**beides**: die Thermostate von Zimmer 105 und das Gerät 105 dort, wo es
dann sitzt. Die Zahl der Ziele stimmt dann nicht mehr mit der Erwartung,
und wer sie nur abzählt, merkt es nicht.

**Gebaut am 01.11.2026** (Entscheidung des Betreibers): das Werkzeug
**bricht ab**, wenn eine Angabe auf **zwei verschiedenen Wegen** trifft,
und nennt beide Trefferlisten. Rückgabewert 2, es wird nichts gesendet —
dieselbe Familie wie der Abbruch bei einem Tippfehler.

Zwei Dinge, die **kein** Abbruch sind, und beide mit Grund:

* **Mehrere Treffer auf demselben Weg.** Eine Zimmernummer trifft alle
  Thermostate ihres Zimmers; genau dafür ist sie da. Ein Abbruch hier
  hätte §10ar unbenutzbar gemacht — dort gehen drei `0x07` an **ein**
  Zimmer.
* **Ein gleichnamiges Gerät im Reserve-Pool.** Es ist eine Ausnahme und
  bekommt keinen Befehl. Gezählt werden nur **Ziele**, und deshalb läuft
  dieser Abschnitt diese Woche ungestört, obwohl 105 bis 109 im Lager
  liegen. Scharf wird die Zweideutigkeit in dem Augenblick, in dem eines
  der Geräte einer Zone zugeordnet ist.

Die Prüfung sitzt in `services/geraete_ziele.lade_ziele`, also dort, wo
die Auswahl entsteht — damit gilt sie auch für die Gerätegrenzen (`0x08`)
und für jedes künftige Werkzeug.

#### Die Schritte

Jeder Schritt nennt die Erwartung und den Rückweg. **Gilt eine Erwartung
nicht, wird gemeldet und nicht nachjustiert** — die Begründung steht oben
unter „Das Abbruchkriterium".

---

**Schritt 0 — Test-Belegung in den drei Zimmern.** *Software-Oberfläche.*

**Zuerst die echten Buchungen prüfen.** Für 105, 110 und 306 nachsehen, ob
ab dem **05.11.** eine echte Buchung steht. Gibt es eine, endet die
Test-Belegung **davor** — und wenn das den Lauf zu kurz macht, ist das der
Befund und nicht ein Grund, die Belegung stehen zu lassen.

Dann je Zimmer eine Belegung anlegen, **Abreise spätestens Donnerstag,
05.11., 10:00** (Festlegung des Betreibers, 01.11.2026).

**Warum nicht einfach bis Freitag.** Ab dem 05.11. kommen Gäste, und eine
von Hand angelegte Belegung **hätte Vorrang vor einer echten Buchung**:
sie ist für die Engine nicht als Test erkennbar. Ein Zimmer, das laut
System noch belegt ist, nimmt der Anreise ihr Vorheizen — und im
schlechtesten Fall steht am Abend eine Abreise im System, die nie
stattgefunden hat.

Der Lauf passt in die Zeit: Schritt 2 am Vormittag des 02.11., Schritt 3
danach, Schritt 4 am 03.11., und die zwei Nächte für Schritt 5 sind die
auf den 04. und den 05.11.

*Erwartet:* die drei Zimmer stehen in der Zimmerliste auf **Belegt** und
zeigen den Belegt-Sollwert, nicht den Frei-Sollwert.

*Zusätzlich prüfen:* auf „Temperaturen & Zeiten", dass ein **Nachtfenster
konfiguriert** ist (20:00/06:00). Steht dort nichts, rechnet der `befund`
mit einem Rückfallwert und sagt das auch — dann ist das Kriterium nicht
belastbar, und der Lauf beginnt nicht.

*Rückweg:* Belegungen löschen. Das ist derselbe Übergang OCCUPIED →
VACANT wie bei einer Abreise und folgenlos.

---

**Schritt 1 — Probelauf, beide Geräte, nichts wird gesendet.** *SSH
(heizung-test, root).*

```bash
docker exec deploy-api-1 python -m heizung.scripts.fenstererkennung setzen \
    --nur "306 Kinderzimmer" --nur "105 Schlafzimmer"
```

*Erwartet:* genau **drei Ziele**, jedes mit Firmware **4.2 oder höher**,
und darunter die Ausnahmen mit Grund. Bei „(NULL)" oder „4.1" **nicht
ausführen** — `0x45` greift dort nicht — sondern melden.

*Rückweg:* keiner nötig, der Lauf sendet ohne `--ausfuehren` nichts.

---

**Schritt 2 — die Messung T2.5, genau EIN Gerät, am Vormittag.** *SSH.*

```bash
docker exec deploy-api-1 python -m heizung.scripts.fenstererkennung setzen \
    --nur "306 Kinderzimmer" --delta 0.2 --ausfuehren
```

*Erwartet:* ein Downlink, Rücklesung mit `delta = 0.2`. **Und
Fehlalarme** — das ist der Zweck: 0,2 °C ist der empfindlichste Wert und
beantwortet, gegen welchen Vorwert das Gerät vergleicht. Ein Messwert,
kein Betriebswert.

*Abstand:* mindestens ein voller Tag zur nächsten Absenkung, sonst ist
nicht zu unterscheiden, was ausgelöst hat. Im geschlossenen Haus heißt
das: **am Vormittag setzen, nicht am Abend**.

*Rückweg:* Schritt 3 überschreibt den Wert ohnehin; sofort zurück geht es
mit `aus --nur "306 Kinderzimmer" --ausfuehren`.

---

**Schritt 3 — der Betriebswert auf beide.** *SSH.*

```bash
docker exec deploy-api-1 python -m heizung.scripts.fenstererkennung setzen \
    --nur "306 Kinderzimmer" --nur "105 Schlafzimmer" --ausfuehren
```

*Erwartet:* drei Downlinks, Rücklesung je Gerät mit **1,0 °C und 10
Minuten**. Bewusst nicht der empfindlichste Wert: der Vicki-Sensor sitzt
am Heizkörper, und jede Absenkung, die *wir* schicken, schließt das Ventil
und kühlt ihn.

*Rückweg:* der Abschaltweg unten.

---

**Schritt 4 — das kontrollierte Fenster.** *Vor Ort, je Zimmer.*

Fenster öffnen, **15 Minuten**, Gerät nicht anfassen. **Zeit notieren** —
Zimmer, auf und zu. Nacheinander, nicht gleichzeitig: drei getrennte
Fenster sind drei Messungen, drei gleichzeitige sind eine.

Danach, mit mindestens einer Keepalive-Periode Abstand:

```bash
docker exec deploy-api-1 python -m heizung.scripts.fenstererkennung befund --stunden 2
```

*Erwartet:* je Zimmer **eine** Auslösung, zeitlich im geöffneten Fenster,
und auf der Zimmerseite Schicht 4 mit dem Sicherheitswert. Der Bericht
nennt den Temperaturabfall der zehn Minuten davor — er sollte zu dem
passen, was draußen war.

*Keine Auslösung* heißt nicht „kaputt": 1,0 °C in 10 Minuten ist bei
mildem Wetter viel. Dann die Dauer des Fensters notieren und melden; das
ist ein Messergebnis, kein Fehler.

*Rückweg:* Fenster zu. Schicht 4 fällt von selbst zurück, sobald das
Gerät `openWindow = false` meldet.

---

**Schritt 5 — zwei Nächte, dann der Befund.** *SSH.*

```bash
docker exec deploy-api-1 python -m heizung.scripts.fenstererkennung befund --stunden 72
```

*Erwartet:* **keine** Auslösung in den Absenkungen um 20:00 — und das ist
jetzt eine Aussage, weil Schritt 0 die Absenkung überhaupt möglich macht.
Der Bericht rechnet in **Ortszeit** und liest das Nachtfenster aus der
Konfiguration.

*Trifft das Abbruchkriterium*, druckt der Befund
`ABBRUCHKRITIERUM GETROFFEN` und liefert Rückgabewert 3. Dann abschalten,
dokumentieren, **in derselben Woche nicht nachjustieren**.

---

**Abschaltweg — gilt in jedem Schritt.** *SSH.*

```bash
docker exec deploy-api-1 python -m heizung.scripts.fenstererkennung aus \
    --nur "306 Kinderzimmer" --nur "105 Schlafzimmer" --ausfuehren
```

Danach `status` zum Rücklesen, und die drei Test-Belegungen löschen. Der
Befehl braucht keinen Deploy und keinen Eingriff an der Datenbank — er ist
derselbe Weg, den das Abbruchkriterium vorschreibt.

#### Was dieser Lauf **nicht** beantwortet

Ob die Erkennung im **Gästebetrieb** ruhig bleibt. Dort kommt ein
Verhalten dazu, das hier fehlt: jemand dreht am Rad, jemand kippt ein
Fenster für Stunden, jemand legt ein Handtuch über den Heizkörper. Der
kontrollierte Lauf beweist die **Mechanik** und das Abbruchkriterium
gegen unsere **eigenen** Absenkungen. Die erste Gästewoche bleibt die
Beobachtungszeit — nur dann mit einer Erkennung, die vorher einmal
sauber gemessen wurde.

---

## 10ap. Grenzen am Gerät setzen (Sprint 23 T1) — mit Pflicht-Stop

**Für wen:** den Betreiber. Jeder Befehl hier greift produktive Hardware
an (S4).

> **Erledigt am 29.10.2026.** Der Rollout ist durch: 101 von 101
> montierten Thermostaten melden ihre Grenzen, 0 ohne Antwort. Die
> Zahlen stehen unten unter „Abgeschlossen am 29.10.2026".
>
> **Der Abschnitt bleibt als Anleitung stehen** — er ist der Weg für
> jedes neu montierte Gerät und für einen Gerätetausch. Was unten als
> Pflicht-Stop steht, galt für den **ersten** Lauf und ist eingelöst;
> wer ein einzelnes Gerät nachzieht, braucht ihn nicht erneut.

> **Beim ersten Lauf galt (eingelöst 27.–29.10.2026):** Freigabe des
> Betreibers vor dem ersten `--ausfuehren`, erstes Gerät **107
> Schlafzimmer**, dann eine Nacht Beobachtung und die vier Prüfungen.

### Was die Grenze tut, und was nicht

`0x08` begrenzt den Bereich, in dem das **Drehrad** die Zieltemperatur
verstellen darf. Der Anlass: in 306 hat ein Gast am 21./22.10.2026
**zwölf Mal** gedreht, bis auf 29 °C, und jedes Mal hat Layer 5 den Wert
hinterher auf 25 gekappt. Das Zimmer war richtig geheizt, das Gerät zeigte
eine Zahl, die nicht galt, und der Gast drehte weiter.

**Downlinks bleiben unberührt.** Hersteller-Aussage: der Grenzbereich
greift bei Verstellung mit der Krone, Downlink-Befehle dürfen darüber
hinaus setzen. Damit kollidiert die Grenze **nicht** mit Layer 5 — ein
Frostschutz von 10 °C geht auch an ein Bad mit Untergrenze 18 durch.

**Das ist eine Aussage des Herstellers und keine Messung.** Sie steht in
Schritt 3 des Protokolls und wird dort geprüft. Fällt sie anders aus, ist
T1 zu stoppen: dann kollidiert die Gerätegrenze mit Layer 5, und das ist
eine andere Aufgabe.

### Vor dem ersten Befehl: der Codec

Der Codec in ChirpStack muss die Antwort auf `0x15` kennen, sonst bleibt
die Anzeige dauerhaft auf „nicht bestätigt". Repo-Stand ist Quelle,
ChirpStack zieht ihn **nicht** selbst (§5.22).

> **Codec einfügen.** Datei:
> `infra/chirpstack/codecs/mclimate-vicki.js`. Drei Klicks in der
> ChirpStack-Oberfläche: *Device Profiles* → Profil der Vicki →
> *Codec*-Tab, Inhalt der Datei ersetzen, **Submit**. Danach prüfen:
> *Applications* → ein aktiver Vicki → *Events*-Tab — der `object`-Block
> eines Frames muss unverändert aussehen (die Erweiterung betrifft nur
> Antworten auf `0x15`, nicht den Keepalive).

Ohne diesen Schritt läuft alles andere, nur die Bestätigung kommt nie an.

> **Live-Beleg, warum der Schritt nicht reicht, wenn der Codec nur
> „0x15 kennt" (26.10.2026).** Gerät `70b3d52dd303337d` antwortete um
> 09:44:51 (fCnt 3897) mit
>
>     15 0F 19 | 81 12 9B 7C D9 D9 11 F0 30
>
> also: Grenzen **15/25 gemeldet, `0x08` hat gewirkt** — plus einem
> angehängten Keep-alive. ChirpStack zeigte trotzdem nur
> `{command: 21}`. Grund: `decodeUplink` schickte `0x15` nicht an den
> Reply-Zweig, sondern an `decodePeriodicReport`. **Reply und Keep-alive
> waren verloren.**
>
> Behoben in Sprint 23 T1b. Nach dem Re-Paste muss im Events-Tab bei
> einer `0x15`-Antwort `temp_range_min` und `temp_range_max` im
> `object`-Block stehen — das ist die Prüfung, die der Re-Paste
> braucht.

### Das Werkzeug

```
docker exec deploy-api-1 python -m heizung.scripts.geraetegrenzen <befehl>
```

| Befehl | Was er tut |
|---|---|
| `vergleich` | liest die Datenbank: Soll gegen zuletzt Gemeldetes. **Sendet nichts.** |
| `setzen` | `0x08` mit den Soll-Grenzen der Zone, danach `0x15` |
| `abfragen` | nur `0x15` |
| `sollwert-probe` | **ein** Funk-Sollwert unter der Untergrenze an **ein** Gerät, dann der Readback — und danach zurück an die Engine |

**Ohne `--ausfuehren` wird nichts gesendet.** Der Probelauf zeigt Ziele,
Firmware, Bytes und die **Ausnahmen mit Grund**.

**Die Werte kommen aus dem Raumtyp, nicht von der Kommandozeile.** Im
Haus: Zimmer **15/25**, Bad **18/25** (Bad-Zonen folgen der Vorlage). Ein
`--min`/`--max` von Hand wäre eine zweite Wahrheit neben Layer 5.

**Ausgenommen sind** Geräte auf „nur messen" (027, 056), der
Reserve-Pool (100), ausgemusterte Geräte und Relais — dieselbe Liste wie
bei der Fenstererkennung, aus demselben Modul, mit Test.

### Das Protokoll — fünf Schritte

**Schritt 1 — Probelauf an 107.**

```
docker exec deploy-api-1 python -m heizung.scripts.geraetegrenzen setzen --nur "107 Schlafzimmer"
```

Lesen: steht **genau ein** Ziel da?

**Die Firmware ist für `0x08` unerheblich** — Korrektur vom 29.10.2026:
hier stand „Firmware 4.2 oder höher, bei (NULL) oder 4.1 nicht
ausführen". Die Hersteller-Doku führt `08` unter „All" und nennt keine
Anforderung, und Gerät **405 Schlafzimmer hat mit `firmware_version =
NULL` bestätigt**. Meine Anweisung war strenger als der Befund.

Für die **Fenstererkennung** (`0x45`, T2) bleibt FW ≥ 4.2 ein
Stop-Kriterium. Begründung und Belege im Abschluss unten.

**Schritt 2 — senden, an dieses eine Gerät.**

```
docker exec deploy-api-1 python -m heizung.scripts.geraetegrenzen setzen --nur "107 Schlafzimmer" --ausfuehren
```

Dann warten. Die Bestätigung kommt mit dem nächsten Keepalive, bis zu
einige Minuten. Danach:

```
docker exec deploy-api-1 python -m heizung.scripts.geraetegrenzen vergleich --nur "107 Schlafzimmer"
```

Steht dort `15–25 °C` und „stimmt", ist der Befehl angekommen. Dieselbe
Angabe steht in der Oberfläche auf der Geräteseite unter **Grenzen am
Gerät**.

**Schritt 3 — am Gerät prüfen, nicht am Protokoll.**

**3.1 Rad über 25 drehen versuchen.** Es muss bei 25 stehen bleiben. Geht
es höher, wirkt die Grenze nicht.

**3.2 Die Sollwert-Probe: ein Funk-Sollwert von 10 °C.**

> **Korrektur vom 26.10.2026 (Befund des Betreibers).** Hier stand
> „einen Sollwert über 25 von der Rezeption setzen". **Das ist in 107
> nicht durchführbar:** das Zimmer ist frei, und eine Übersteuerung
> verlangt einen eingecheckten Gast (AE-58). Der Schritt prüft jetzt den
> Fall, der im Betrieb ohnehin vorkommt.

**10 °C ist kein beliebiger Wert**, sondern der Frostschutz — genau er
geht per Funk an ein Zimmer mit Untergrenze 15 oder ein Bad mit 18, und
zwar im Sommerbetrieb und bei der Fenster-Sicherheit. Die Probe fragt
also den Fall, der eintreten wird.

Probelauf zuerst (sendet nichts):

```
docker exec deploy-api-1 python -m heizung.scripts.geraetegrenzen     sollwert-probe --nur "107 Schlafzimmer"
```

Dann senden:

```
docker exec deploy-api-1 python -m heizung.scripts.geraetegrenzen     sollwert-probe --nur "107 Schlafzimmer" --ausfuehren
```

Das Werkzeug sendet **einen** Sollwert, wartet auf die Antwort des
Geräts und **gibt das Zimmer danach sofort an die Engine zurück** — das
steht in seiner Ausgabe, mit dem **gesendeten Wert**. Die Rückgabe läuft
in jedem Fall, auch bei einem schlechten Ergebnis: ein Zimmer, das auf
10 °C stehen bleibt, ist der eigentliche Schaden dieses Versuchs, und
einer, den niemand sieht, weil 10 °C im Winter nach „Heizung aus"
aussieht und nicht nach „Testwert vergessen".

**Die letzte Zeile der Ausgabe sagt, worauf das Zimmer steht.** Entweder
„Stand 107 Schlafzimmer: 21 Grad, von der Engine gesendet. Nichts zu
tun." — oder **„UNGEKLÄRT"**, und dann gehört ein Blick auf die
Zimmerseite dazu (Tab Engine).

> **Warum ein Engine-Lauf allein nicht genügt** (Befund des Betreibers,
> 26.10.2026). Die Probe schickt den Sollwert **direkt**, nicht über die
> Engine. Der Hysterese-Vergleich läuft aber gegen den zuletzt **selbst
> gesendeten** Wert (Sprint 20f): die Engine sieht weiter den alten
> Sollwert, rechnet ihn neu, findet keine Änderung und **schweigt**. Das
> Zimmer bliebe auf dem Probewert, bis der Abgleich es merkt — und der
> braucht den **gemeldeten** Wert des Geräts und ist auf einmal je
> 30 Minuten gedrosselt. Im schlechtesten Fall eine Dreiviertelstunde
> auf 10 °C.
>
> Das Werkzeug setzt deshalb **vor** dem Engine-Lauf das Re-Sync-Flag
> (`resync_pending`, Sprint 15c) — denselben Mechanismus, der nach einem
> Geräte-Neustart den Drift einfängt. Der Dispatch konsumiert es einmal
> und übergeht dafür die Hysterese. Lässt sich das Flag nicht setzen
> (Redis), **läuft der Engine-Lauf gar nicht** und das Werkzeug sagt es:
> ein Lauf ohne Bypass könnte schweigen, und „zurückgegeben" wäre dann
> eine Falschaussage.

Es läuft **nur gegen genau ein Gerät**: `--nur` ist Pflicht, zwei
Treffer brechen ab.

| Gemeldeter Sollwert | Heißt | Dann |
|---|---|---|
| **10 °C** | Hersteller-Aussage bestätigt: die Grenze gilt nur für das Rad | weiter mit Schritt 4 |
| **15 °C** (die Untergrenze) | das Gerät klemmt **auch Funk-Sollwerte** an der Grenze | **stoppen und melden** |
| keine Antwort | Funk, Duty-Cycle oder Batterie — **kein** Befund über die Grenze | Probe wiederholen, wenn das Gerät wieder meldet |

**Was „15 °C" bedeuten würde.** Dann käme ein Frostschutz nicht mehr
durch, und die Gerätegrenze kollidiert mit Layer 5. Der Weg daraus ist
**vorbereitet, aber nicht ausgeführt**:

- Die Untergrenze der Raumtypen würde auf **10** gesenkt (statt 15 im
  Zimmer und 18 im Bad) und `setzen` erneut gelaufen. Die Grenze schützt
  dann nur noch oben — das Rad ginge wieder bis 10 hinunter, was weit
  weniger kostet als ein Frostschutz, der nicht ankommt.
- Eine **Endlos-Wiederholung entsteht dabei nicht**: der Engine-Abgleich
  sendet höchstens dreimal je Vorkommnis nach und hört dann auf
  (`MAX_VERSUCHE`, Sprint 20f). Ein Test hält genau dieses Szenario fest
  (`test_bei_dauerhafter_abweichung_hoert_der_abgleich_auf`).

Beides wird **erst nach Freigabe** gemacht, nicht vorsorglich.

**Schritt 4 — eine Nacht beobachten.** Danach vier Prüfungen:

| # | Prüfung | Woran |
|---|---|---|
| 1 | `0x15` liefert 15/25 | `vergleich` sagt „stimmt" |
| 2 | Rad lässt sich nicht über 25 drehen | am Gerät, nicht am Protokoll |
| 3 | **10 °C per Funk kommt an** | die Sollwert-Probe aus Schritt 3.2 |
| 4 | **Keine zusätzlichen Funkbefehle** | `vergleich` meldet „stimmt", und es wird nichts gesendet |

Prüfung 4 ist die, die man vergisst. Der Abgleich darf nicht jede
Viertelstunde funken, wenn die Grenzen passen — Batterie und Motor sind
real.

**Schritt 5 — Rollout, gestaffelt.** Gelaufen am **28.10.2026 ab
08:35**; der Befehl bleibt der Weg für neu montierte Geräte:

```
docker exec deploy-api-1 python -m heizung.scripts.geraetegrenzen setzen
docker exec deploy-api-1 python -m heizung.scripts.geraetegrenzen setzen --ausfuehren
```

Ohne `--nur` sind das alle montierten Thermostate. Geräte, deren Grenzen
schon stimmen, werden **übersprungen**; `--pause` (Vorgabe 2 s) staffelt
den Rest. Bei hundert Geräten rund drei Minuten.

### Abgeschlossen am 29.10.2026 — die Zahlen

> **T1 ist durch.** Die Grenzen stehen auf allen montierten Thermostaten,
> und zwar bestätigt vom Gerät, nicht nur gesendet.

| | |
|---|---|
| Rollout an alle | **28.10.2026, ab 08:35** |
| Zweiter Durchlauf | **5 Geräte** — 103 Schlafzimmer, 105 Bad, 208 Schlafzimmer, 308 Bad, 401 Kinderzimmer |
| `vergleich` | **29.10.2026, 07:59** |
| Ergebnis | **101 von 101 „stimmt"**, **0 ohne Antwort** |
| Ausgenommen | **027**, **056** (nur messen) und **100** (Reserve-Pool) |

101 bestätigte plus 3 ausgenommene Geräte = 104, also der vollständige
Bestand.

**Der zweite Durchlauf ist der Normalfall, nicht ein Fehler.** Fünf
Geräte hatten beim ersten Lauf noch nicht geantwortet — bei Class-A-Funk
heißt das, sie hatten in diesem Moment nichts gesendet. Das Werkzeug
überspringt beim zweiten Lauf alles, was schon stimmt, und beschickt nur
die offenen (S4).

#### Firmware NULL ist kein Hinderungsgrund für `0x08`

**Korrektur meiner eigenen Anweisung in Schritt 1.** Dort stand: „bei
„(NULL)" oder „4.1" nicht ausführen, sondern melden."

**Gerät 405 Schlafzimmer hat mit `firmware_version = NULL` bestätigt.**
Das deckt sich mit der Hersteller-Doku, die `08` in der Befehlstabelle
unter „All" führt und **keine** Firmware-Anforderung nennt — das stand
schon in AE-82, und meine Anweisung war trotzdem strenger als der Befund.

| Befehl | Firmware-Anforderung | Quelle |
|---|---|---|
| `0x08` / `0x15` (Grenzen) | **keine** | Befehlstabelle „All"; live bestätigt an 405 SZ mit NULL |
| `0x45` / `0x46` (Fenstererkennung) | **FW ≥ 4.2** | Vendor-Doku §01; das Bulk-Skript hat dafür ein Gate |

„Firmware NULL" heißt ohnehin nur, dass das Gerät auf `0x04` noch nicht
geantwortet hat — es ist eine Aussage über **unser Wissen**, nicht über
das Gerät. Für die Grenzen ist sie unerheblich; für T2 bleibt sie ein
Stop-Kriterium.

#### Offener Kleinpunkt: Fehlalarm der Sollwert-Probe

Bei der Sollwert-Probe in Schritt 3.2 kam es zu einem **Fehlalarm**
(Befund des Betreibers, 29.10.2026).

**Die Ursache ist noch nicht bestimmt**, und sie wird hier nicht
geraten — es steht als offener Punkt, damit er nicht in Erinnerung
verschwindet. Was ihn bestimmen würde:

- die **Ausgabe** der Probe (welcher der drei Zweige: „abweichend",
  „keine Antwort", oder die Rückgabe-Zeile),
- der **gemeldete Sollwert** zum Zeitpunkt der Probe
  (`sensor_reading.setpoint` des Geräts im Fenster),
- ob die Rückgabe an die Engine danach gegriffen hat (die letzte Zeile
  der Ausgabe: „Nichts zu tun" oder „UNGEKLÄRT").

**Was er nicht in Frage stellt:** das Ergebnis von T1. Die Grenzen sind
an 101 Geräten vom Gerät selbst bestätigt, und das ist eine andere
Messung als die Probe. Der Fehlalarm betrifft das **Werkzeug**, nicht die
Anlage.

**Warum er trotzdem notiert ist:** die Probe ist das Werkzeug, mit dem
eine Hersteller-Aussage am Gerät geprüft wird. Eines, das falsch Alarm
gibt, wird beim nächsten Mal nicht geglaubt — und dann ist die Prüfung
wertlos (§5.79).

### Wenn es schiefgeht

Der Rückweg ist derselbe Befehl mit der Werkseinstellung — es gibt keinen
eigenen „aus"-Befehl, weil 5/30 das Werk ist:

```
docker exec deploy-api-1 python -m heizung.scripts.geraetegrenzen abfragen --nur "107 Schlafzimmer" --ausfuehren
```

zeigt den Stand. Um die Grenze zurückzunehmen, werden die Grenzen am
**Raumtyp** auf 5/30 gestellt und `setzen` erneut gelaufen — dann schickt
das Werkzeug `0x08 05 1E`. Kein Neustart, keine Datenbankänderung.

### Was dieses Werkzeug nicht tut

**Automatisch senden.** Eine Änderung der Grenzen in der Oberfläche löst
**keinen** Downlink aus; sie wirkt am Gerät erst, wenn jemand `setzen`
laufen lässt. Das ist Absicht und der offene Rest von T1: ein `PATCH` auf
einen Raumtyp betrifft alle Zonen dieses Typs — bei „Bad" alle Bäder im
Haus, also bis zu 45 Funkbefehle aus einem Klick. Dieser Pfad gehört
hinter den Pflicht-Stop.

## 10aq. Rad-Test „Gast kann bis Check-out nicht ändern" (Sprint 23 T4-A2) — Pflicht-Stop

> ### Ergebnis: **bestanden am 31.10.2026**, Zimmer 107
>
> | # | Prüfung | Ergebnis |
> |---|---|---|
> | 1 | Setzen mit Häkchen | bestanden |
> | 2 | Drehung am Rad wird verworfen | bestanden |
> | 3 | Wert bleibt stehen | **erst im zweiten Anlauf** — siehe unten |
> | 4 | Rezeption kann weiter ändern | bestanden |
> | 5 | Abreise | bestanden |
>
> **T4-A2 ist damit vollständig abgenommen** (Betreiber, 31.10.2026).
>
> **Schritt 3 war am 30.10.2026 nicht bestanden, und das war der
> wichtigste Befund dieses Sprints.** Um 11:46 stand die Übersteuerung auf
> 23 °C bis Check-out, um 11:49 drehte der Gast auf 25 — die Drehung wurde
> korrekt abgewiesen, der Override blieb 23. **Und das Gerät meldete von
> 11:49 bis 13:49 durchgehend 25,0 °C**, Ventil 18 auf 34 %, Raum 22,5 auf
> 23,9 °C. Korrigiert hat es erst der Sechs-Stunden-Heartbeat.
>
> Behoben mit **T4-A2b** (PR #351, STATUS §2cm): das Sperr-Gate löst beim
> Abweisen einen Re-Sync aus, und der Engine-Abgleich zählt unter der
> Sperre jede Abweichung — auch innerhalb der Grenzen.
>
> **Der Wiederholungslauf am 31.10.2026 hat beides belegt:**
>
> | Zeit | Vorgang |
> |---|---|
> | 30.10., nach dem Deploy von #351 | der **Abgleich** holte 25 → 23 zurück |
> | 31.10. 08:08 | Rad in 107 auf 25 gedreht |
> | 31.10. 08:18 | Gerät meldet wieder **23,0** — ein Meldezyklus, also der **ereignisgetriebene** Weg |
>
> Damit sind beide Schichten im Betrieb geprüft: das Flag (eine Minute)
> und der Abgleich (bis 30 Minuten) als Netz darunter.
>
> **Schritt 5 im Einzelnen** (31.10.2026, ~09:26). Geprüft wurde nicht die
> Abreise um 11:00, sondern die **gelöschte Test-Belegung** — derselbe
> Übergang OCCUPIED → VACANT:
>
> | Zeit | Beobachtung |
> |---|---|
> | ~09:26 | Test-Belegung 107 gelöscht |
> | danach | 107 steht auf **Frei**, **kein Schloss**, **kein „Aktiv"** |
> | danach | Engine rechnet **18** — den Frei-Sollwert |
> | 09:28 | Gerät **020** meldet **18,0** |
>
> **Warum die gelöschte Belegung den Test vollwertig macht.**
> ``gast_sperre.loese_bei_checkout`` hängt am Statuswechsel und nicht
> daran, **warum** er eintritt: ``sync_room_status`` leitet den Status aus
> den aktiven Belegungen ab, und ohne Belegung ist das Zimmer frei. Der
> Code-Pfad ist derselbe wie bei einer Abreise um 11:00.
>
> Nicht geprüft ist damit nur, dass eine **ablaufende** ``check_out``-Zeit
> den Wechsel auslöst — das ist der Belegungsabgleich aus Sprint 15e und
> steht für sich (§10ag). Die Sperre selbst ist vollständig belegt.
>
> **Drei Zusicherungen in einer Zeile**, und das ist der Wert dieses
> Schritts: die Sperre ist gefallen (T4-A), die Spalte zeigt beides
> richtig an — nämlich nichts (PR #352) —, und das Gerät hat den
> Frei-Sollwert zwei Minuten später gemeldet.
>
> **Das Rad ließ sich bei diesem Test weiter drehen** — die Sperre wirkte
> nur im System. Das ist kein Mangel dieses Tests, sondern seine Grenze:
> den Befehl, der das Rad **am Gerät** stilllegt, baut T4-B. Geprüft wird
> er in §10ar.

> **Pflicht-Stop. Fünf Schritte, höchstens.** Alles an T4-A2 ist gegen
> Mocks und gegen eine echte Datenbank geprüft. Was **nicht** geprüft
> ist: dass ein Mensch an einem Rad an einer Wand dreht und das Zimmer
> trotzdem auf dem eingestellten Wert bleibt. Das kann nur der Betreiber,
> und es ist die einzige Prüfung, die diese Funktion wirklich bestätigt.

**Es geht kein Downlink von diesem Test aus.** Die Sperre verwirft eine
Drehung — sie schickt dem Gerät nichts. Der einzige Funkverkehr ist der,
den der Abgleich ohnehin erzeugt, um den Sollwert der Rezeption
wiederherzustellen. Deshalb braucht dieser Test **kein** freies
Testgerät und keine Vorab-Freigabe für einen Befehl.

### Was gebraucht wird

Ein **belegtes** Zimmer mit einem montierten, online erreichbaren
Thermostat, an dem jemand drehen kann. Keine Sonderbedingung sonst.

| | |
|---|---|
| Zimmer | ein belegtes, nach Wahl des Betreibers |
| Dauer | etwa 15 Minuten, davon 10 Minuten Warten |
| Risiko | keines, das über eine normale Wunschtemperatur hinausgeht |

### Die fünf Schritte

**1. Setzen mit Häkchen.** Zimmerseite öffnen, Reiter
**Übersteuerung**, Dauer **„Bis Check-out"**, Temperatur **23 °C**,
Häkchen **„Gast kann bis Check-out nicht ändern"** anklicken,
**Anwenden**.

Erwartet: die Karte zeigt 23 °C, und oben im Reiter steht
„Gast kann bis Check-out nicht ändern".

**2. Am Rad drehen.** Im Zimmer das Thermostat auf einen deutlich
anderen Wert drehen — **28 °C** oder den Anschlag. Die Zahl am Gerät
ändert sich; das ist richtig und sagt noch nichts.

**3. Zehn Minuten warten, dann nachsehen.** Zimmerseite neu laden.

Erwartet: die Wunschtemperatur steht **unverändert auf 23 °C**, und in
der **Historie** ist keine neue Zeile mit der Quelle „Thermostat"
entstanden. Das Gerät meldet nach dem nächsten Abgleich wieder 23.

**Wenn stattdessen eine neue Zeile „Thermostat 28 °C" steht: stoppen und
melden.** Dann greift die Sperre nicht, und das ist der Befund, den
dieser Test sucht.

**4. Prüfen, dass die Rezeption weiter kann.** Im Reiter
**Übersteuerung** die Temperatur auf **21 °C** ändern, Dauer wieder
**„Bis Check-out"**, **ohne** das Häkchen (die Sperre steht schon).

Erwartet: geht durch, die Karte zeigt 21 °C, und die Sperre steht
weiterhin. **Wird das abgewiesen: melden** — dann sperrt die Sperre zu
viel.

**5. Abreise.** Entweder die echte Abreise abwarten oder in der
Belegung den Check-out auf jetzt stellen und die Zimmerseite nach
spätestens einer Stunde neu laden (der Abgleich läuft stündlich).

Erwartet: der Knopf oben rechts steht wieder auf
**„Übersteuerung sperren"** (nicht „gesperrt"), und in der Historie ist
die Zeile mit 21 °C auf **„mit der Abreise beendet"** gewechselt.
**Beides zusammen** ist die Zusicherung; eines allein genügt nicht.

### Die Prüftabelle

| # | Prüfung | Erwartet |
|---|---|---|
| 1 | Setzen mit Häkchen | 23 °C steht, Banner nennt die Sperre |
| 2 | Drehung am Rad | wird verworfen — keine neue Zeile „Thermostat" |
| 3 | Wert nach 10 Minuten | unverändert 23 °C |
| 4 | Rezeption ändert auf 21 °C | geht durch, Sperre bleibt |
| 5 | Abreise | Sperre gefallen **und** Zeile beendet |

### Was danach im Protokoll steht

Wer es nachlesen will, sucht zu diesem Zimmer:

| Aktion | Heißt |
|---|---|
| `MANUAL_OVERRIDE_SET` mit `gast_sperre_bis_checkout: true` | Schritt 1 — Wert und Sperre in einem |
| `ROOM_OVERRIDE_BLOCK_TOGGLED` mit `via: "uebersteuerung"` | dieselbe Handlung, von der Seite der Sperre gesehen. **Ohne** `revoked_overrides_count` — hier wurde bewusst nichts aufgehoben |
| `ROOM_GUEST_BLOCK_LIFTED_ON_CHECKOUT` | Schritt 5 — die Sperre ist mit der Abreise gefallen |

Die verworfene Drehung aus Schritt 2 steht **nicht** im
Geschäftsprotokoll, sondern im Engine-Protokoll des Zimmers als
`MANUAL_OVERRIDE_BLOCKED` mit dem Grund
`device_blocked_room_blocked`. Sie ist kein Geschäftsvorfall — niemand
hat etwas entschieden, es wurde etwas nicht übernommen.

---

## 10ar. Erster `0x07` an ein echtes Gerät: Rad sperren und freigeben (Sprint 23 T4-B) — Pflicht-Stop

> ### Ergebnis: **vollständig bestanden**, Zimmer 107, drei Geräte (020/021/022)
>
> | # | Prüfung | Ergebnis |
> |---|---|---|
> | 1–6 | Ausgangsstand bis Drehung am Rad | bestanden am **31.10.2026** |
> | 7 | Eine Nacht | bestanden |
> | 8 | Aufheben | bestanden am **01.11.2026** |
>
> **Schritte 1–6** (31.10.2026): 10:16 Ortszeit gingen **drei** `0x07`
> hinaus — einer je Thermostat, wie angekündigt. 10:34 stand „Rad
> gesperrt · bestätigt", und das Rad im Zimmer ließ sich nicht mehr
> verstellen.
>
> Um **10:23** hatte dazwischen „das Gerät meldet es als frei" gestanden —
> ein **zu frühes Urteil**, kein Fehlschlag. Der Grund ist Class A: die
> Meldung um 10:23 trägt noch den Zustand von vorher und öffnet erst das
> Fenster, in dem das Gerät den Befehl abholt. Behoben in PR #356
> (STATUS §2cq); Zeile **3a** der Prüftabelle hält es jetzt fest.
>
> **Schritt 7** (Nacht 31.10. auf 01.11.): die Sperre hat gehalten, alle
> drei Geräte weiter „Rad gesperrt · bestätigt". Das Log über 24 Stunden
> zeigte **genau die drei Befehle vom 31.10. 09:16 UTC** (= 10:16
> Ortszeit) und **keine Nachsendung**.
>
> **Schritt 8** (01.11.2026): **06:09 UTC** Sperre aufgehoben, drei
> Befehle mit `gewollt=False` hinaus; **07:35 UTC** meldeten alle drei
> „Rad frei", und das Rad im Zimmer war wieder drehbar.
>
> **Damit sind beide Richtungen am Gerät geprüft** — das war der Zweck
> dieses Pflicht-Stops. Ein Sperren, das sich nicht zurücknehmen lässt,
> wäre schlimmer als keines.
>
> **Ein Befund zum Befehl in Schritt 7** (Betreiber, 01.11.2026):
> `--since 20h` war zu knapp — der Befehl lag **20,8 Stunden** zurück und
> wäre aus dem Fenster gefallen. Steht seither auf **24h**, Begründung
> bei Schritt 7.

> **Pflicht-Stop, und diesmal geht ein Befehl hinaus.** §10aq hat
> ausdrücklich keinen Downlink erzeugt — die Sperre verwarf eine Drehung
> und schickte dem Gerät nichts. Genau das war der Befund: im
> `0x28`-Frame von Zimmer 107 am 30.10.2026 stand `childLock: false`, die
> Sperre stand nur im System. T4-B legt das Rad **am Gerät** still.
>
> Dieser Test schickt den ersten `0x07` des Hauses. Er läuft **nur nach
> ausdrücklicher Freigabe** und **nur an ein Zimmer**.

> ### Kein Merge zwischen Schritt 2 und Schritt 7
>
> **Aufgehoben am 01.11.2026**, nachdem Schritt 8 durch war. Der Grund
> darunter bleibt stehen — er gilt bei jedem Wiederholungslauf dieses
> Abschnitts erneut.
>
> **Festlegung des Betreibers, 31.10.2026** — und sie hat einen
> technischen Grund, der leicht untergeht.
>
> Ein Merge nach `develop` ist ein Deploy auf heizung-test (§0.3): der
> Timer zieht alle fünf Minuten und rekreiert `api`, `web`,
> `celery_worker` und `celery_beat`. **Mit dem Container sind dessen Logs
> weg** — `docker logs --since` beginnt nach einem Neustart bei null
> (§5.17).
>
> Genau darauf stützen sich zwei Schritte:
>
> | Schritt | braucht |
> |---|---|
> | 4 | `docker logs deploy-api-1 --since 3m` → die Zeile `kindersicherung gesendet` |
> | 7 | `docker logs deploy-api-1 --since 24h` → **wie viele** `0x07` in der Nacht liefen |
>
> Schritt 7 ist der empfindliche. Er prüft eine Aussage über die **ganze
> Nacht** — „es ist kein weiterer Befehl gelaufen" —, und ein Neustart um
> drei Uhr macht sie unbeweisbar. Nicht falsch: **unbeweisbar**, und das
> ist beim ersten Funkbefehl des Hauses dasselbe wie ein Fehlschlag.
>
> Der Downlink selbst überlebt einen Neustart (er liegt in der
> ChirpStack-Queue), und die Bestätigung des Geräts steht in
> `sensor_reading` und damit in der Datenbank. **Verloren geht nur der
> Beweis** — und der ist hier der Zweck.
>
> Praktisch: offene PRs **vor** Schritt 2 mergen oder **nach** Schritt 8.
> Das Merge-Fenster 10–12 Uhr (§0.1) fällt genau in die Beobachtungszeit,
> wenn der Test am Vormittag beginnt — dann ist der nächste Merge der des
> Folgetags.

### Wie viele Befehle wirklich hinausgehen

**Zwei je Thermostat:** einer beim Sperren (`0x07 01`), einer beim
Aufheben (`0x07 00`). Kein dritter — es gibt keine Wiederholung und keine
Nachfrage (`0x14`) hinterher, weil das Gerät den Zustand ohnehin in
**jedem** Keepalive über das 0x80-Bit meldet.

**Aber: der Befehl geht an alle Thermostate des Zimmers, nicht an eine
Zone.** Die Gast-Sperre ist eine Eigenschaft des **Zimmers**; hat 107
neben dem Schlafzimmer eine Bad-Zone mit eigenem Thermostat, bekommen
beide ihren Befehl. Das ist richtig — ein Rad, das frei bleibt, wäre eine
halbe Sperre —, aber es ist beim Zählen zu wissen.

**Vorher zählen** (die Zahl in der letzten Spalte ist die Zahl der
Downlinks je Richtung):

**SSH (heizung-test, root):**

```bash
docker exec deploy-db-1 psql -U heizung -d heizung -c "SELECT r.number, hz.name AS zone, d.dev_eui, d.measure_only, d.retired_at FROM device d JOIN heating_zone hz ON d.heating_zone_id = hz.id JOIN room r ON hz.room_id = r.id WHERE r.number = '107' ORDER BY hz.name;"
```

Erwartet: mindestens eine Zeile, `measure_only = f`, `retired_at` leer.
Eine Zeile mit `measure_only = t` bekommt **nichts** — ihr Rad ist schon
aus der Rolle gesperrt, und das Aufheben der Gast-Sperre darf es nicht
freigeben.

### Voraussetzungen

| | |
|---|---|
| Zimmer | **107**, ab 11:00 frei und **ohne** Sperre |
| Gerät | montiert, online, Batterie nicht „niedrig" |
| Dauer | 20 Minuten am ersten Tag, 5 Minuten am nächsten Morgen, dazwischen eine Nacht |
| Freigabe | liegt vor (Betreiber, 31.10.2026) |

**Warum die dauerhafte Sperre und nicht „bis Check-out":** 107 ist frei.
Eine Sperre „bis Check-out" würde dort nie enden, und die Oberfläche
weist sie zu Recht ab. Die dauerhafte Sperre ist die, die man von Hand
wieder aufhebt — und genau das ist Schritt 7.

### Die Schritte

**1. Ausgangsstand festhalten.**

*Oberfläche:* Geräteseite von 107 Schlafzimmer öffnen.

Erwartet: **„Rad frei"** mit dem Vermerk **„bestätigt"**. Steht dort
„ausstehend", hat das Gerät noch nie einen Sperr-Zustand gemeldet —
dann vor dem Test eine Keepalive-Periode (10 Minuten) abwarten und neu
laden.

**2. Dauerhafte Sperre setzen.**

*Oberfläche:* Zimmerseite 107 → Knopf oben rechts
**„Übersteuerung sperren"** → Form **„Dauerhaft"** → bestätigen.

Erwartet: der Knopf steht auf „gesperrt", und unter ihm steht die Form
**„dauerhaft"**. In der Zimmerübersicht trägt die Zeile 107 jetzt das
Schloss.

**3. Sofort nachsehen: der Befehl ist unterwegs.**

*Oberfläche:* Geräteseite 107 Schlafzimmer neu laden.

Erwartet: **„Rad gesperrt"** mit **„ausstehend"**. Das ist der richtige
Zwischenstand und **kein** Fehler: die jüngste Meldung ist die vom
Keepalive **davor** und sagt „frei" — sie ist keine Antwort auf einen
Befehl, der nach ihr abgeschickt wurde.

**Steht dort sofort „fehlgeschlagen": stoppen und melden.** Dann ist der
Zeitvergleich kaputt, und der Melder wäre im Normalfall rot.

**4. Prüfen, dass der Befehl das Gateway erreicht hat.**

*SSH (heizung-test, root):*

```bash
docker logs deploy-chirpstack-1 --since 3m 2>&1 | grep -iE "command|enqueu"
```

Erwartet: `Command received` **und** `Device queue-item enqueued` für die
DevEUI aus der Tabelle oben. Nur `Processing command error` heißt
Payload-Fehler (§5.13) — dann stoppen und melden.

*SSH (heizung-test, root)* — was das System selbst protokolliert hat:

```bash
docker logs deploy-api-1 --since 3m 2>&1 | grep -i kindersicherung
```

Erwartet: eine Zeile `kindersicherung gesendet dev_eui=… gewollt=True`
je Thermostat des Zimmers.

**5. Zwei Keepalive-Perioden warten, dann das Urteil.**

*Oberfläche:* nach **etwa 20 Minuten** die Geräteseite neu laden.

Erwartet: **„Rad gesperrt · bestätigt"**. Das Gerät hat das 0x80-Bit
gemeldet, und damit ist der Befehl angekommen **und** wirksam.

> **Zwei Perioden, nicht eine — und das ist Class A, keine Trägheit**
> (Befund des Betreibers aus dem Lauf vom 31.10.2026).
>
> Ein Vicki **empfängt nur im Fenster nach einem eigenen Uplink**. Die
> erste Meldung nach dem Befehl trägt deshalb noch den Zustand von
> **vorher** — sie öffnet das Fenster, in dem das Gerät den Befehl
> abholt. Erst die zweite berichtet das Ergebnis:
>
> | Zeit | Vorgang |
> |---|---|
> | 10:16 | drei `0x07` in die Warteschlange |
> | 10:23 | Keepalive meldet **„frei"**, holt danach den Befehl ab |
> | 10:34 | Keepalive meldet **„gesperrt"** |
>
> **Die Anzeige sagte um 10:23 „das Gerät meldet es als frei"** — ein
> roter Befund, elf Minuten vor der Bestätigung. Das war ein Fehler im
> Urteil und ist behoben: gezählt werden jetzt die Meldungen seit dem
> Befehl, und gültig ist erst die zweite. Bis dahin steht
> **„ausstehend"**, und das ist richtig.

**Vor der zweiten Meldung steht „ausstehend".** Das ist der Normalfall und
kein Grund zur Sorge; die Anzeige sagt es auch so („Bestätigung kommt mit
dem nächsten Keepalive").

**Steht nach zwei Meldungen „fehlgeschlagen": melden.** Der Frame ist
angekommen (Schritt 4), aber die Einstellung sitzt nicht — das ist ein
Hardware-Befund und kein Programmfehler.

**6. Am Rad drehen — jetzt muss es sich sperren lassen.**

*Vor Ort:* im Zimmer am Thermostat drehen.

Erwartet: **das Rad reagiert nicht** bzw. die Anzeige des Geräts nimmt
die Drehung nicht an. Das ist der Unterschied zu §10aq: dort ließ sich
drehen und die Drehung wurde nachträglich verworfen; hier geht sie gar
nicht mehr.

Reagiert das Rad trotzdem: **kein Abbruch**, aber melden. Die Steuerung
ist dann unverändert in Ordnung (T4-A2b holt den Sollwert zurück), nur
die Sperre am Gerät greift nicht.

**7. Eine Nacht beobachten.**

Nichts tun. Am nächsten Morgen:

*Oberfläche:* Geräteseite 107 Schlafzimmer.

Erwartet: weiter **„Rad gesperrt · bestätigt"**. Die Sperre soll einen
Nachtzyklus samt Absenkung überleben, ohne dass jemand nachhilft.

*SSH (heizung-test, root)* — es darf **kein** weiterer `0x07` gelaufen
sein:

```bash
docker logs deploy-api-1 --since 24h 2>&1 | grep -ci kindersicherung
```

Erwartet: dieselbe Zahl wie am Vortag (ein Eintrag je Thermostat). Eine
höhere Zahl heißt, dass etwas wiederholt sendet — melden.

**Warum 24 und nicht 20 Stunden.** Hier stand `--since 20h`. Am
01.11.2026 lag der Befehl aus Schritt 2 **20,8 Stunden** zurück — er wäre
aus dem Fenster gefallen, und das Ergebnis hätte wie „kein Befehl
gelaufen" ausgesehen, obwohl es „nicht weit genug zurückgesehen" hieß
(Befund des Betreibers). Zwischen Schritt 2 am Vormittag und Schritt 7 am
nächsten Morgen liegen regelmäßig mehr als 20 Stunden.

**Die Zeiten im Log sind UTC, die Oberfläche zeigt Ortszeit** (§5.79). Im
Lauf vom 31.10.2026 war derselbe Befehl `09:16 UTC` und in der Oberfläche
`10:16`.

**8. Sperre aufheben und das Rad zurückgeben.**

*Oberfläche:* Zimmerseite 107 → Knopf oben rechts → **aufheben**.

Erwartet: Geräteseite zeigt **„Rad frei · ausstehend"**, nach einer
Keepalive-Periode **„Rad frei · bestätigt"**, und das Rad im Zimmer lässt
sich wieder drehen.

Damit sind **beide** Richtungen geprüft, und das ist der Punkt: ein
Sperren, das sich nicht zurücknehmen lässt, wäre schlimmer als keines.

### Die Prüftabelle

| # | Prüfung | Erwartet |
|---|---|---|
| 1 | Ausgangsstand | „Rad frei · bestätigt" |
| 2 | Dauerhafte Sperre setzen | Knopf „gesperrt", Form „dauerhaft", Schloss in der Liste |
| 3 | Sofort danach | „Rad gesperrt · **ausstehend**" |
| 3a | Nach der **ersten** Meldung | weiter „ausstehend" — sie öffnet nur das Empfangsfenster |
| 4 | Gateway | `Command received` + `queue-item enqueued`, eine api-Logzeile je Thermostat |
| 5 | Nach **zwei** Meldungen (ca. 20 min) | „Rad gesperrt · **bestätigt**"; davor „ausstehend" |
| 6 | Drehung am Rad | wird am Gerät nicht angenommen |
| 7 | Nach einer Nacht | unverändert „bestätigt", **kein** weiterer `0x07` (Log `--since 24h`) |
| 8 | Aufheben | „Rad frei · bestätigt", Rad wieder drehbar |

### Abbruch und Rückweg

**Abbrechen bei:** `Processing command error` in Schritt 4,
„fehlgeschlagen" vor der zweiten Meldung, oder mehr `0x07`-Zeilen als
Thermostate.

**Der Rückweg ist Schritt 8** — die Sperre aufheben. Er gibt das Rad frei
und braucht keinen Deploy und keinen Eingriff an der Datenbank. Geht auch
das nicht, bleibt der Befehl von Hand:

*SSH (heizung-test, root):*

```bash
docker exec deploy-api-1 python -c "import asyncio; from heizung.services.downlink_adapter import set_child_lock; print(asyncio.run(set_child_lock('<DEVEUI>', False)))"
```

Dieser Befehl geht **am System vorbei**: er gibt das Rad frei, die
Datenbank weiß nichts davon, und die Geräteseite zeigt danach
„fehlgeschlagen" (gewollt gesperrt, gemeldet frei). Das ist richtig so —
der Widerspruch soll sichtbar sein. Er verschwindet, sobald die Sperre
auch im System aufgehoben ist.

### Was danach im Protokoll steht

| Aktion | Heißt |
|---|---|
| `ROOM_OVERRIDE_BLOCK_TOGGLED` mit `kindersicherung: [{gewollt: true, gesendet: true}]` | Schritt 2 — Sperre gesetzt **und** Befehl hinaus |
| dieselbe Aktion mit `gewollt: false` | Schritt 8 — Rad zurückgegeben |
| `kindersicherung: []` | nichts gesendet. Heißt „nichts zu tun" (nur Fühler im Zimmer, oder nur die Form gewechselt) — **nicht** „nichts versucht" |
| `gesendet: false` mit `fehler` | der Funkbefehl ist gescheitert. **Die Sperre gilt trotzdem** — sie wirkt im System, auch ohne Gerät |

**Querverweise:** §10aq (der Rad-Test davor, ohne Downlink), §10an (die
zwei Formen der Sperre), §10e (Downlink-Versuche von Hand), §5.13
(ChirpStack verlangt `devEui` im Payload), STATUS §2co.

---

## 10as. Neue Hardware anlegen: 3 Vicki in den Pool, 2 Relais (Lieferung 31.10.2026)

Für die Nachlieferung vom 31.10.2026. Baut auf §10h (Pool) und §10aj
(Relais) auf und nennt nur, was **anders** ist: fünf Geräte von Hand statt
104 aus einer Liste.

**Jeder Schritt ist gekennzeichnet:** *ChirpStack-Oberfläche*,
*SSH (Server)*, *Software-Oberfläche* oder *Vor Ort*.

### Was geliefert wurde

| Nummer | Art | DevEUI | Seriennummer |
|---|---|---|---|
| **105** | Vicki | `70b3d52dd30329c6` | `V6TF410485L19W` |
| **106** | Vicki | `70b3d52dd30329b7` | `CKPW410470CJHU` |
| **107** | Vicki | `70b3d52dd30329ba` | `1VFG410473HP15` |
| **108** | Relais A | `70b3d52ddd001f23` | `FCN1865403KA7L` |
| **109** | Relais B | `70b3d52ddd001e69` | `JD4M865217RV4U` |

**Die Nummern sind fortlaufend und vom Betreiber festgelegt**
(31.10.2026). Sie gelten als Name in ChirpStack **und** als Etikett in der
Heizungs-Datenbank — eine Nummer, zwei Systeme, damit ein Gerät auf beiden
Seiten gleich heisst.

**Relais A ist 108, Relais B ist 109.** Die Buchstaben bleiben in diesem
Abschnitt stehen, weil der Testplan des Betreibers sie benutzt („T3.0 an
Relais A"); der Name des Geraets ist die Zahl.

> **Die Nummer 107 ist auch eine Zimmernummer**, und in diesem RUNBOOK
> steht 107 an vielen Stellen als *Zimmer* — in Paragraph 10aq und 10ar
> durchgehend. **Geraet 107 ist ein Vicki im Lager**, Zimmer 107 ist ein
> Gaestezimmer, und in Zimmer 107 haengt Geraet **020**. Wo es eng wird,
> hilft die DevEUI: eine Zimmernummer hat keine.

JoinEUI für alle Vicki: `70b3d52dd3000000`, Profil **„Heizung"**.

**Kein drittes Relais.** T3.0 läuft **ohne Last an Relais A**; erst nach
bestandenem Test kommen beide mit Last. Relais B bekommt vor dem Einbau
dieselben Rücklesungen.

### Der AppKey verlässt den Laptop nicht

Er wird **nur** in der ChirpStack-Oberfläche eingetippt. Er gehört nicht
in eine CSV, nicht auf den Server, nicht in dieses Repo und nicht in einen
Chat.

**Das ist seit dem 31.10.2026 auch technisch so**, und vorher war es
umgekehrt: `pair_devices import` verlangte den AppKey in der CSV. Die
Forderung war ein Überrest aus der 104er-Lieferung, bei der **dieselbe**
Datei das Provisionierungs-Skript gefüttert hat. Der Import speichert den
AppKey nirgends — er hat ein Geheimnis auf den Server getragen, das dort
niemand verbraucht. Die Pflicht ist entfallen; die Spalte ist weiter
erlaubt und wird ignoriert.

**Deshalb braucht §10h.0.3 hier keine zwei CSV-Varianten.** Eine Datei
ohne Spalte F genügt für alles.

---

### Schritt 1 — Prüfen, dass 105–109 frei sind

> **Das ist eine Prüfung, kein Vorschlag, und sie ist das Gate.** Die
> Nummern sind vergeben (Tabelle oben). Ist eine davon belegt, **nicht
> ausweichen** — melden. Eine Nummer doppelt zu belegen hiesse, zwei
> Geräte mit demselben Namen in zwei Systemen zu führen; eine Nummer
> stillschweigend zu überspringen hiesse, dass die Liste des Betreibers
> und der Bestand auseinanderlaufen.

*SSH (Server)* — die Etiketten der Heizungs-Datenbank:

```bash
docker exec deploy-api-1 python -c "
import asyncio
from sqlalchemy import select
from heizung.db import SessionLocal
from heizung.models.device import Device
async def main():
    async with SessionLocal() as s:
        rows = (await s.execute(select(Device.label).order_by(Device.label))).scalars().all()
        print('Etiketten:', [r for r in rows if r])
asyncio.run(main())
"
```

**Erwartung:** Etiketten `001`–`104` (bzw. `Vicki-001` bei den vier
Testgeräten) — und **keines** von `105` bis `109`.

*ChirpStack-Oberfläche* — dieselbe Frage auf der anderen Seite:
Applications → **Heizung** → Devices, Suchfeld `10` eingeben und die
Namensspalte lesen.

**Erwartung:** kein Gerät mit dem Namen `105`, `106`, `107`, `108` oder
`109`.

**Abbruchkriterium:** erscheint eine dieser Nummern auf einer der beiden
Seiten, **hier anhalten und melden**. Zwei Fälle sind denkbar und beide
brauchen eine Entscheidung, nicht einen Handgriff:

| Lage | Heisst |
|---|---|
| Nummer in ChirpStack, nicht in der Datenbank | ein Gerät, das angemeldet aber nie importiert wurde — oder ein Rest aus einem abgebrochenen Lauf |
| Nummer in der Datenbank | ein Gerät trägt sie schon; welches, sagt die Abfrage oben |

### Schritt 2 — ChirpStack: fünf Geräte anlegen

*ChirpStack-Oberfläche.* Applications → **Heizung** → Devices → **Add
device**, fünfmal.

| Feld | Vicki | Relais |
|---|---|---|
| Name | `105`, `106`, `107` | `108` (A), `109` (B) |
| Device EUI | aus der Tabelle | aus der Tabelle |
| Join EUI | `70b3d52dd3000000` | *(Aufkleber des Geräts)* |
| Device profile | **Heizung** | **MClimate 16ASPM** (Schritt 5) |

Danach je Gerät Tab **Keys (OTAA)** → **Application key** eintippen →
speichern. **Der AppKey wird hier eingetippt und nirgends sonst.**

> **Die Relais erst nach Schritt 5 anlegen** — ohne das Class-C-Profil
> gibt es kein Profil zum Auswählen.

### Schritt 3 — Heizungs-DB: die drei Vicki als Pool-Geräte

*SSH (Server).* Eine CSV **ohne** AppKey, drei Zeilen, kein Zimmer und
keine Zone (das ist die Pool-Konvention aus §10h):

```bash
cat > /tmp/nachlieferung.csv <<'CSV'
dev_eui,app_eui,serial_number,hardware_nummer
70b3d52dd30329c6,70b3d52dd3000000,V6TF410485L19W,105
70b3d52dd30329b7,70b3d52dd3000000,CKPW410470CJHU,106
70b3d52dd30329ba,70b3d52dd3000000,1VFG410473HP15,107
CSV
docker cp /tmp/nachlieferung.csv deploy-api-1:/tmp/nachlieferung.csv
```

> Container-Namen nicht hart annehmen (§10h.0.4):
> `docker ps --format '{{.Names}}' | grep api`.
>
> **Nach einem Deploy ist die Kopie im Container weg.** Der Timer läuft
> alle fünf Minuten; dann `docker cp` wiederholen (§10h.3).

*SSH (Server)* — prüfen, **Probelauf**, anlegen:

```bash
docker exec deploy-api-1 python -m heizung.scripts.pair_devices \
  validate /tmp/nachlieferung.csv

docker exec deploy-api-1 python -m heizung.scripts.pair_devices \
  import /tmp/nachlieferung.csv --dry-run

docker exec deploy-api-1 python -m heizung.scripts.pair_devices \
  import /tmp/nachlieferung.csv --user-email <ihre-admin-adresse>
```

**Erwartung:** `[OK] 3 CSV-Rows validiert`, dann im Probelauf
`[DRY-RUN] DB-Aenderungen zurueckgerollt`, dann
`Resultat: 3 angelegt, 0 ergaenzt, 0 unveraendert, 0 Konflikte, 0 Fehler.`

`--user-email` muss ein **aktives Konto mit der Rolle `admin`** sein,
sonst bricht der Aufruf **vor** dem ersten Schreibvorgang ab und sagt,
warum (§10h.0.2). Die Adresse steht danach als Urheber im Audit.

**Grenzen am Gerät (T1) kommen hier nicht.** Sie gehören zur Zuordnung an
eine Zone — ein Pool-Gerät im Lager hat keine Zone und keinen Raumtyp,
dessen Grenzen gelten würden (§10ap).

### Schritt 4 — Heizungs-DB: die zwei Relais

*SSH (Server).* Derselbe Weg, mit `--kind relay`:

```bash
cat > /tmp/relais.csv <<'CSV'
dev_eui,serial_number,hardware_nummer
70b3d52ddd001f23,FCN1865403KA7L,108
70b3d52ddd001e69,JD4M865217RV4U,109
CSV
docker cp /tmp/relais.csv deploy-api-1:/tmp/relais.csv

docker exec deploy-api-1 python -m heizung.scripts.pair_devices \
  import /tmp/relais.csv --kind relay --dry-run

docker exec deploy-api-1 python -m heizung.scripts.pair_devices \
  import /tmp/relais.csv --kind relay --user-email <ihre-admin-adresse>
```

**`--kind relay` gibt es seit dem 31.10.2026.** Vorher führte kein
dokumentierter Weg zu einer Relais-Zeile: der Import setzte „Thermostat"
fest, das Formular in der Oberfläche kennt nur Thermostat und Sensor, und
§10aj springt von „in ChirpStack anmelden" zu „Provisionieren" — und setzt
die Zeile voraus.

**„Nicht in Betrieb" ist der Ausgangszustand und kein eigener Schritt.**
`commissioned_at` bleibt leer, und ohne diesen Wert gehen **keine**
Schaltbefehle an das Gerät (S3). In Betrieb nimmt es erst §10aj Schritt 5,
nach beiden Rücklesungen.

*SSH (Server)* — **aufräumen, beide Kopien:**

```bash
rm -f /tmp/nachlieferung.csv /tmp/relais.csv
docker exec deploy-api-1 rm -f /tmp/nachlieferung.csv /tmp/relais.csv
```

Die Dateien enthalten keine AppKeys — Seriennummern sind kein Geheimnis.
Weg sind sie trotzdem besser: eine Datei, die liegen bleibt, wird beim
nächsten Mal für aktuell gehalten.

*Software-Oberfläche* — nachsehen:

Geräte → die fünf neuen stehen als `105` bis `109` in der Liste, **ohne
Zone**, Status „noch nie gemeldet". Unter der Nummer steht der
**Gerätetyp**: bei `105`–`107` *Thermostat*, bei `108` und `109`
*Relais*. Dieselbe Angabe trägt die Geräteseite neben Hersteller und
Modell.

Der Typ steht dort seit dem 31.10.2026. Vorher sah ein Relais in dieser
Liste aus wie jedes andere Gerät — und wer bei einem Relais nach einer
Ventilstellung sucht, sucht etwas, das es nie geben wird.

### Schritt 5 — ChirpStack: Class-C-Profil und Relais-Codec

*ChirpStack-Oberfläche.* **Vollständig nach §10aj Schritt 1** — hier nur
die Punkte, bei denen es schiefgeht:

- **„Device supports class C" muss an sein.** Das ist der Unterschied zum
  Vicki. Ohne den Schalter stellt ChirpStack Downlinks in die
  Warteschlange, statt sie sofort zu senden, und der Wächter verlässt sich
  auf die sofortige Zustellung.
- Codec: Inhalt von `infra/chirpstack/codecs/mclimate-16aspm.js`
  **vollständig** einfügen, nicht ergänzen und nicht mischen.
- **Prüfung, und sie ist nicht optional:** sobald das erste Relais
  gejoint hat, im **Events-Tab** einen Uplink öffnen. Der `object`-Block
  muss `report_type`, `relayState` und `power_W` zeigen. Steht dort
  nichts, ist der Codec nicht gelaufen — die Goja-Engine meldet einen
  Syntaxfehler nicht an der Oberfläche (§5.22).

### Schritt 6 — Vicki-Eingangstest: Join und Firmware

*Vor Ort.* Batterien in **einen** Vicki einlegen. Das Gerät joint
innerhalb weniger Minuten.

*Software-Oberfläche.* Geräte → das Gerät → **zuletzt gemeldet** muss
einen Zeitstempel tragen.

*SSH (Server)* — Firmware lesen, derselbe Weg wie im Batch-Eingangstest
(§10h.4):

```bash
docker exec deploy-api-1 python -m heizung.scripts.pair_devices \
  test <dev_eui> --user-email <ihre-admin-adresse>
```

**Erwartung: Firmware `4.4`.** Eine andere Zahl ist kein Abbruch, aber
sie gehört notiert — die Fenstererkennung (`0x45`) braucht ≥ 4.2, und die
Grenzen am Gerät (`0x08`, T1) sind gegen 4.4 geprüft.

*Vor Ort.* **Batterien wieder heraus.** Ein Pool-Gerät im Lager soll nicht
senden: es kostet Batterie, erzeugt Messwerte ohne Zone und taucht in der
Geräte-Sicherheit als unmontiert auf.

Dann das nächste Gerät. **Eines nach dem anderen** — drei gleichzeitig
joinende Vickis sind drei Zeitstempel, die niemand auseinanderhält.

### Schritt 7 — Relais: nur anlegen, nicht in Betrieb nehmen

**Hier endet diese Liste.** Strom und Elektriker folgen; alles Weitere
steht in §10aj:

| Was | Wo | Status |
|---|---|---|
| T3.0 „previous state" an **Relais A ohne Last** | §10aj Schritt 3 | **Pflicht-Stop** |
| beide Rücklesungen, dann in Betrieb | §10aj Schritt 4+5 | **Pflicht-Stop** |
| Relais B: dieselben Rücklesungen vor dem Einbau | §10aj Schritt 4 | nach A |

**Kein Schaltbefehl bis dahin** — und das hängt nicht an der Disziplin,
sondern an `commissioned_at` (S3).

### Die Prüftabelle

| # | Prüfung | Erwartet |
|---|---|---|
| 1 | 105–109 frei | in **beiden** Systemen, sonst anhalten und melden |
| 2 | ChirpStack | fünf Geräte, AppKey je Gerät eingetippt |
| 3 | Vicki-Import | `3 angelegt, 0 Konflikte`, Probelauf davor |
| 4 | Relais-Import | `2 angelegt`, Art **Relais**, ohne Zone |
| 4 | CSV weg | auf dem Server **und** im Container |
| 5 | Codec | `report_type`, `relayState`, `power_W` im Events-Tab |
| 6 | je Vicki | Zeitstempel da, Firmware notiert, Batterien raus |
| 7 | Relais | `commissioned_at` leer — kein Schaltbefehl möglich |

### Was danach im Protokoll steht

| Aktion | Heißt |
|---|---|
| `DEVICE_PAIRED` × 5 | die fünf Zeilen, mit Ihrer Adresse als Urheber |
| `DEVICE_INBOUND_TEST` × 3 | Schritt 6, je Vicki |

**Querverweise:** §10h.0.2 (Rollen und `--user-email`), §10h.0.4
(Container-Namen), §10h.3 (Pool-Import im Original), §10h.4
(Eingangstest), §10aj (Relais von vorn), §10ap (Grenzen am Gerät, bei der
Zuordnung), §5.22 (Codec ist Handarbeit je Server), STATUS §2cp.

---

## 10at. Relais 109 ohne Last in Gang bringen (01.11.2026) — mit Pflicht-Stops

**Für wen:** den Betreiber, am Tisch. **Kein Panel angeschlossen**, bis
jeder Schritt hier grün ist. Jeder Befehl zuerst als **Probelauf**, dann
mit Ihrer Freigabe.

> ### Was schon belegt ist
>
> Relais **109** (`70b3d52ddd001e69`) hat am 01.11.2026 um **07:35:18
> UTC** seinen ersten Uplink geschickt — fPort 2, fCnt 1, SF12, ohne Last,
> Relais von Hand eingeschaltet. Aus dem Frame selbst, nach der
> Codec-Korrektur vollständig dekodiert:
>
> | Antwort | Wert | Bedeutung |
> |---|---|---|
> | `0x04` | HW **2.1**, FW **1.5** | **≥ 1.4 → die Timer-Befehle gibt es** |
> | `0x12` | 10 min | Keepalive-Periode, Werkswert |
> | `0x19` | 600 s | Join-Wiederholung, Werkswert |
> | `0x1B` | unbestätigt | Uplink-Art, Werkswert |
> | `0x1D` | 2 / 24 h | Funk-Wachhund, beide Werkswerte |
> | `0xA4` | **EU868** | passt zum angelegten Profil |
> | `0x01` | 228 V, 0 W, 0 mA, 0 kWh, **EIN** | Keepalive |
>
> **Null bei Leistung, Strom und Energie ist kein Defekt.** Ströme unter
> 100 mA misst das Gerät nicht (Hersteller-Doku); ohne Last steht dort
> null. Dass die **Spannung** mit 228 V dasteht, ist der Nachweis, dass
> gemessen wird.
>
> **Firmware 1.5 ist damit bestätigt** — die Bedingung aus §10aj Schritt 2
> („unter 1.4 ist der Pilot mit diesem Gerät beendet") ist erfüllt.

> ### Und eine Korrektur: `1d 02` ist **nicht** der Zustand nach Stromrückkehr
>
> `1d 02 18` ist die Antwort auf **`0x1D`**, den **Funk-Wachhund**: Byte 1
> = 2 (bestätigte Uplinks ohne ACK, plus 7 Minuten), Byte 2 = 0x18 = 24
> Stunden für unbestätigte. Beides Werkswerte, beides hat mit dem Relais
> nichts zu tun.
>
> **Der Zustand nach Stromrückkehr steht im ersten Frame gar nicht.** Er
> wird mit **`0x5F`** gelesen und mit **`0x5E`** gesetzt. `0x5E 02` bleibt
> also ein echtes Setzen und nicht bloß ein Rücklesen — und Schritt 3
> unten bleibt Pflicht. Der Unterschied ist kein Formalismus: in der
> Hersteller-Anleitung ist der Zustand nach Stromrückkehr **nicht
> dokumentiert** (§10aj Schritt 4), wir wissen ihn also erst, wenn das
> Gerät ihn gemeldet hat.

> ### Ergebnis bis Schritt 5: **bestanden am 01.11.2026**
>
> | Schritt | Prüfung | Ergebnis |
> |---|---|---|
> | 1 | Codec einfügen | bestanden — Frame vollständig dekodiert, keine Fehlermeldung |
> | 2 | beide Zustände lesen | `0x5F` → `off`, `0x5A` → `last_state` (**vor** dem Setzen) |
> | 3 | Rücklesungen setzen | bestanden — `0x5A` kam um 10:28:28 mit `off`, beide bestätigt |
> | 4 | **T3.0** | bestanden, Bedeutung **(b)**: Klick AUS nach 80 s, Wiederholung ~11:05. `REFRESH` darf freigegeben werden (AE-78 §4) |
> | 5 | Stromausfalltest | bestanden — Sicherung ~10:31, Rejoin 10:31:48, Boot-Frame 10:34:39 mit `relayState OFF` |
>
> **Der Stromausfalltest ist der stärkste der fünf**, weil er die
> Einstellung nicht zurückliest, sondern ihre **Wirkung** prüft: das
> Gerät war stromlos und kam AUS zurück. Eine Rücklesung sagt, was im
> Gerät steht; dieser Versuch sagt, was es tut (§5.76).
>
> **Drei Befunde aus dem Lauf sind in #362 und #363 behoben** — die
> Rücklesung wurde nicht vermerkt, die zweite Antwort blieb aus, leere
> Uplinks waren ein Fehler im Log. Einzelheiten in STATUS §2ct und §2cu.

### Schritt 1 — Codec einfügen und nachsehen

*ChirpStack-Oberfläche.* Device profiles → Ihr 16ASPM-Profil → Tab
**Codec** → Payload codec `JavaScript functions` → Inhalt von
`infra/chirpstack/codecs/mclimate-16aspm.js` **vollständig** hinein.
Nicht ergänzen, nicht mischen.

*Erwartet:* beim nächsten Keepalive (höchstens 10 Minuten) zeigt der
`object`-Block im **Events-Tab** `relayState`, `power_W`, `acVoltage_V`
und `report_type`. Steht dort nichts, ist der Codec nicht gelaufen — bei
der Goja-Engine heißt das meist ein Syntaxfehler, und sie meldet ihn
nicht in der Oberfläche (§5.22).

*Zusätzlich:* auf der Geräteseite von 109 steht danach die **Firmware
1.5**. Sie kam vorher nicht an — der Relais-Zweig des Subscribers hat die
`0x04`-Antwort verworfen, behoben am 01.11.2026.

*Rückweg:* keiner nötig. Ein Codec sendet nichts.

### Schritt 2 — die beiden Zustände **lesen**, bevor etwas gesetzt wird

*SSH (heizung-test, root).* **Das ist der Probelauf für Schritt 3:** zwei
Lesebefehle, die nichts verändern.

> **Mindestens 15 Sekunden zwischen den beiden.** Genau hier ist der
> Befund vom 01.11.2026 entstanden: um 09:44:50 und 09:44:55 abgeschickt,
> kam **eine** Antwort. Das Gerät hängt je Uplink offenbar nur eine
> Befehlsantwort an. Zwei Befehle in fünf Sekunden sehen deshalb aus wie
> ein Gerät, das nicht antwortet.

```bash
docker exec deploy-api-1 python -c "import asyncio; from heizung.services.relay_adapter import frage_zustand_nach_stromrueckkehr as f; print(asyncio.run(f('70b3d52ddd001e69')))"
```

```bash
docker exec deploy-api-1 python -c "import asyncio; from heizung.services.relay_adapter import frage_zustand_nach_ueberhitzung as f; print(asyncio.run(f('70b3d52ddd001e69')))"
```

*Erwartet:* zwei Antworten im Events-Tab, `0x5F` und `0x5A`. **Achtung
auf die Bytes:** AUS ist bei `0x5E`/`0x5F` die **`02`**, bei
`0x59`/`0x5A` die **`01`**. Dieselbe Bedeutung, verschiedene Werte, und
`0x59` kennt überhaupt kein „ON" — wer die Zuordnung überträgt, sendet
einen undokumentierten Wert und erfährt es nicht.

*Rückweg:* keiner. Lesebefehle.

### Schritt 3 — PFLICHT-STOP: die beiden Rücklesungen setzen

*Software-Oberfläche.* Geräteseite von 109 → **Provisionieren**. Der
Knopf kehrt **sofort** zurück; gesendet wird im Hintergrund: fünf
Downlinks (Version, setzen, setzen, lesen, lesen) mit je **15 Sekunden
Pause**, zusammen rund **75 Sekunden**.

Die Seite zeigt währenddessen **„Provisionierung läuft …"** und sieht
selbst nach. **Nicht zweimal drücken** — ein zweiter Anstoß wird
abgewiesen, und zwar mit Grund: zwei Läufe gleichzeitig wären zehn
Downlinks ohne Pause. Danach zeigt die Geräteseite beide Rücklesungen als
bestätigt oder nicht bestätigt.

*Erwartet:* `0x5F` → `02` und `0x5A` → `01`, **beide bestätigt**. Ohne
beide lässt sich „in Betrieb genommen" nicht setzen; die Prüfung sitzt im
Backend (`relay_service.nimm_in_betrieb`), nicht im Formular.

> #### Erster Lauf am 01.11.2026: drei Befunde, alle behoben
>
> **1. Die Rücklesung kam an und wurde nicht vermerkt.** Um 09:48:11
> meldete 109 `5f 02` plus Keepalive — `stateAfterPowerReturn = "off"`,
> also **bestanden**. Die Geräteseite zeigte weiter „nicht bestätigt".
> Der Grund: `relay_service.vermerke_ruecklesung` hatte **keinen
> Aufrufer**. Die Funktion war da, war getestet, und zwischen ihr und dem
> Uplink lag nichts (§5.87 — in derselben Woche der dritte Fall dieser
> Art an diesem Gerätepfad).
>
> **Kein Zeitvergleich gegen die Provisionierungszeit**, und das ist eine
> Entscheidung mit Grund: nur `off` setzt den Vermerk, und `off` kann das
> Gerät erst melden, **nachdem** der Befehl gesessen hat; `last_state`
> löscht ihn. Eine veraltete Antwort kann ihn also nur löschen, und das
> ist die sichere Richtung. Das ist der Unterschied zur Kindersicherung,
> wo die Zeit sehr wohl zählt — dort ist das Gerät **Class A** und die
> erste Meldung nach dem Befehl trägt noch den alten Zustand (§10ar).
>
> **2. Die zweite Rücklesung blieb aus** — siehe die Pause oben. Schon um
> 09:44:50/55 ergaben zwei Lesebefehle nur eine Antwort (`5a 00` um
> 09:45:03, also `last_state`: der Werkswert, **vor** dem Setzen).
>
> **3. Leere Uplinks auf fPort 0** (09:47:57, 09:48:04) erzeugten
> `UPLINK_CODEC ERROR`. fPort 0 ist die MAC-Ebene von LoRaWAN, dort steht
> nie eine Nutzlast. Der Codec gibt jetzt einen leeren Datenblock **ohne
> Fehler** zurück: ein Fehler, der im Normalbetrieb erscheint, nimmt den
> echten Fehlern die Aufmerksamkeit (§5.79).
>
> **Nach dem Deploy:** Codec neu einfügen (die Fassung mit dem leeren
> Payload), dann **Provisionieren einmal wiederholen**. Erwartet sind
> danach **beide** Rücklesungen bestätigt. Bleibt `0x5A` wieder aus, ist
> die Pause zu kurz — dann melden, nicht an der Zahl drehen, bevor die
> zweite Beobachtung da ist.

*Rückweg:* keiner nötig — die Einstellung wirkt erst bei der nächsten
Stromrückkehr bzw. Erholung, und beide sind in dieser Richtung die
sichere Seite.

### Schritt 4 — PFLICHT-STOP: T3.0, was bedeutet „previous state"?

*SSH, ohne Last.* Der Versuch, der den Wächter-Entwurf entscheidet
(AE-78 §4). Vollständig in §10aj Schritt 3; hier die Kurzform für 109:

```
1. 0xC1 00                   Relais AUS, Ausgangszustand
2. 0x57 01 00 3C             EIN für 60 s
3. nach ~20 s: 0x57 01 00 3C erneut EIN für 60 s
4. beobachten (0xB1, Keepalive, 0x54)
```

*Erwartet:* eine von **zwei** Beobachtungen, und beide sind ein
Ergebnis — fällt es bei ~80 s ab, darf `REFRESH` freigegeben werden;
bleibt es EIN, bleibt `REFRESH` gesperrt und `EXPIRE_AND_RESEND` ist der
einzige Weg. **Ergebnis in AE-78 eintragen**, es wird nicht zweimal
gemessen.

*Rückweg:* `0xC1 00`.

### Schritt 4a — der Taster am Gerät

*Vor Ort.* **Zweimal kurz** auf den Knopf. Siehe §10aj Schritt 3a: das
Gerät meldet die Umschaltung mit `0x5d` von selbst, die Frage ist nur,
**wie schnell**. Zeit notieren, danach `0x54` lesen.

*SSH (heizung-test, root)* — der Grund der letzten Änderung:

```bash
docker exec deploy-api-1 python -c "import asyncio; from heizung.services.relay_adapter import frage_schaltgrund as f; print(asyncio.run(f('70b3d52ddd001e69')))"
```

Und, wenn Sie den Zustand direkt sehen wollen, mit **mindestens 15
Sekunden Abstand** zum vorigen Befehl:

```bash
docker exec deploy-api-1 python -c "import asyncio; from heizung.services.relay_adapter import frage_zustand as f; print(asyncio.run(f('70b3d52ddd001e69')))"
```

**Diese zwei Befehle standen bisher nirgends**, obwohl der Schritt sie
verlangt („danach `0x54` lesen"). Gefunden beim Durchsuchen des
Relais-Pfads nach Funktionen ohne Aufrufer (01.11.2026): sie haben einen,
nämlich den Menschen — nur wusste er nicht, wie.

*Erwartet:* eine Zustandsmeldung mit `relayState` und, in der
`0x54`-Antwort, `manual_button`.

*Rückweg:* noch einmal zweimal kurz drücken. Solange 109 **nicht** in
Betrieb genommen ist, schaltet die Steuerung es nicht ab — das ist
Absicht (S3).

### Schritt 5 — Stromausfalltest, weiter ohne Last

*Vor Ort.* `0x5E 02` ist gesetzt (Schritt 3), Relais per Timer EIN, dann
**Sicherung aus und wieder ein**.

*Erwartet:* das Relais ist **AUS**.

Kommt es EIN zurück, hat die Einstellung nicht gesessen, und `0x5F` hat
vorher etwas anderes gemeldet — dann ist der Befund die **Abweichung
zwischen Rücklesung und Verhalten**, und das ist ein eigener Pflicht-Stop.

*Rückweg:* `0xC1 00`.

### Schritt 6 — zuordnen, in Betrieb nehmen, Taster, dann Panel

**T3.0 ist bestanden** (01.11.2026, Bedeutung **(b)**, AE-78 §4). Damit
ist 109 geprüft: Firmware 1.5, Stromrückkehr AUS — und zwar an einem
**echten** Stromausfall belegt —, Überhitzungs-Erholung AUS, Timer-Ablauf
gemessen. Ab hier geht es um den Betrieb.

#### a) Zuordnen — Rezeption / Eingang

*Software-Oberfläche.* **Zimmerseite „Rezeption" → Reiter „Geräte" →
Knopf „Gerät zuordnen"** → 109 wählen, Zone **Eingang**.

Die Liste zeigt dort nur Geräte **ohne Zone**; ein zugeordnetes Gerät
taucht nicht auf. Der zweite Weg wäre der Pairing-Assistent unter
`/devices/pair` (Gerät → Zimmer → Heizzone → Etikett) — der ist für die
Montage von vielen gedacht, für ein einzelnes Gerät ist der Reiter
kürzer.

*Erwartet:* 109 steht im Reiter „Geräte" der Rezeption mit Zone
„Eingang", und auf der Geräteseite steht die Zone.

**Noch schaltet nichts.** `commissioned_at` ist leer, und ohne diesen
Wert lässt `relay_service.darf_schalten` keinen Befehl hinaus (S3). Die
Zuordnung allein ist also gefahrlos — das ist die Reihenfolge und kein
Zufall.

*Rückweg:* im selben Reiter trennen (Knopf „Gerät von Heizzone trennen").

#### b) In Betrieb nehmen

*Software-Oberfläche.* Geräteseite 109 → **In Betrieb nehmen**.

*Erwartet:* es gelingt. Das Firmware-Tor sieht **1.5**, beide
Rücklesungen sind bestätigt. Danach zeigt die Karte `darf schalten: ja`.

Scheitert es mit **„Firmware unbekannt – Provisionieren wiederholen"**,
ist die Version nicht in der Datenbank — dann einmal **Provisionieren**
(läuft im Hintergrund, rund 75 Sekunden) und erneut versuchen.

*Rückweg:* **Zurücknehmen** auf derselben Seite. Wichtig und leicht zu
übersehen: das Zurücknehmen **schaltet das Relais nicht aus**; ein
laufender Timer läuft ab. Wer sofort AUS will, nimmt den Taster oder den
Befehl von Hand.

#### c) Der Taster — und ob der Wächter ihn zurückholt

**Vorher prüfen, was der Regler will.** Der Wächter schickt AUS nur,
wenn der Zweipunktregler der Zone **AUS will**. Ist die Rezeption gerade
unter ihrem Sollwert, will er EIN — dann bleibt das von Hand
eingeschaltete Relais an, und der Versuch beweist nichts. Auf der
Zonenkarte steht Soll und Ist; liegt das Ist **über** dem Soll (oder im
Totband), ist der Augenblick richtig.

*Vor Ort.* **Zweimal kurz** auf den Knopf → das Relais klickt EIN.
Uhrzeit notieren.

*Erwartet, in dieser Reihenfolge:*

| Wann | Wo | Was |
|---|---|---|
| binnen Sekunden | Geräteseite 109 | **„Letzte Änderung durch: `manual_button`"** und Zustand EIN |
| binnen ~60 s | Geräteseite 109 | Zustand **AUS**, und **„Letzte Änderung durch: `radio_set_or_flip`"** |

**Die zwei Gründe nacheinander sind der Beweis.** `manual_button` heißt
„jemand hat gedrückt", `radio_set_or_flip` heißt „ein Befehl hat
geschaltet". Nur der Wechsel von einem zum anderen zeigt, dass die
Steuerung den Handgriff gesehen **und** beantwortet hat; der Zustand AUS
allein könnte auch ein abgelaufener Timer sein (`radio_timer`).

**Dass das Gerät den Tastendruck von selbst meldet, steht im Codec**
(`0x5d`) und ist seit dem 01.11.2026 auch in `relay_reading` als Grund
gespeichert — vorher stand dort „ging an" ohne Grund.

Bleibt es EIN, obwohl der Regler AUS wollte: melden. Dann sieht der
Wächter den Zustand nicht, und das ist ein Befund, kein Handgriff.

*Rückweg:* noch einmal zweimal drücken.

#### d) Panel anschließen, Funktionstest mit Last

**Erst jetzt.** *Vor Ort, Elektriker* — Klemmen `L`, `N`, `N`, `Lout`,
und die Dose **nicht** neben oder über dem Panel (Betriebstemperatur
0–40 °C, §10aj Schritt 0).

*Erwartet beim ersten Einschalten:*

| Größe | Erwartung | woran man es sieht |
|---|---|---|
| Leistung | rund **1600 W** | Geräteseite, „Leistung" |
| Spannung | 225–235 V | dieselbe Karte |
| Strom | rund 7000 mA | dieselbe Karte |
| Gehäusetemperatur | **unter 40 °C** | Geräteseite; ohne Last stabil 35–37 °C |

**Die Temperatur ist die Größe, die man im Auge behält**, und zwar nicht
nur beim ersten Einschalten: ohne Last liegt 109 bei 35–37 °C, also schon
im oberen Drittel des zulässigen Bereichs. Was eine Last daraus macht,
ist die eigentliche Frage. Die Oberfläche warnt ab dem Wert aus den
Settings (`relay_gehaeusetemperatur_alarm`, Vorgabe 40).

**Seit dem 18.11.2026 kommt dazu eine Mail** — aber ab einer **anderen,
höheren Schwelle**: `RELAY_GEHAEUSETEMPERATUR_MAIL`, Vorgabe **50**, und
erst wenn **drei** Meldungen in Folge dort liegen (bei Zehn-Minuten-Takt
also nach mindestens zwanzig Minuten). Entwarnt wird unter **45**.

**Die beiden Zahlen nicht verwechseln:** 40 färbt die Karte, 50 schickt
die Mail. Der Grund steht in den Messwerten — Relais „109 Panel" meldete
am 18.11. **45** gegen **37** bei „108" unter nahezu gleicher Last, und
44–45 ist bei ihm der Normalbetrieb. Eine Mail ab 40 wäre damit täglich
eine Mail gewesen. Die Ursache des Unterschieds liegt in Einbaulage und
Klemme (der Hersteller verlangt senkrechten Einbau zur Kühlung), nicht
in der Software.

**Löst der Schutz aus, kommt seit dem 21.11.2026 eine eigene Mail** —
einmal je Auslösung, mit Schutzart, Zeitpunkt und der jüngsten
Gehäusetemperatur. Sie sagt ausdrücklich, dass die Sperre steht, bis
jemand sie aufhebt. Die Reihenfolge der Handgriffe steht in der Mail und
unten in Schritt d: **erst die Ursache, dann die Sperre** — wer zuerst
entsperrt, schickt den Regler in dieselbe Lage zurück.

Einzelheiten zu beiden:
`docs/status/2026-11-18-gehaeusetemperatur-melder.md`.

Löst der Überhitzungsschutz aus, **sperrt das System das Relais** und nur
ein Admin hebt die Sperre auf (S4). Das ist Absicht: das Gerät erholt
sich von selbst, und ohne Sperre wäre der Vorfall nach einer Minute
unsichtbar.

*Rückweg:* Sicherung aus. Und auf der Geräteseite **Zurücknehmen**, damit
der Regler nicht weiter schaltet — in dieser Reihenfolge, sonst schaltet
er in eine stromlose Last.

#### Dieselbe Liste für 108 (Bar)

| Schritt | 109 | 108 |
|---|---|---|
| Zuordnen | Rezeption / Eingang | **Bar / Barbereich** |
| T3.0 | bestanden, gilt für den **Typ** | **entfällt** — einmal gemessen |
| Rücklesungen | bestätigt | **je Gerät neu** (§10aj Schritt 4) |
| Stromausfalltest | bestanden | **je Gerät neu**, ohne Last |
| Firmware | 1.5 | prüfen, **≥ 1.4** |

**T3.0 wird nicht wiederholt** — gemessen wurde eine Eigenschaft der
Firmware, nicht des einzelnen Geräts. **Die Rücklesungen schon**: sie
sind eine Einstellung **im** Gerät, und 108 hat sie noch nie bekommen.
Dasselbe gilt für den Stromausfalltest; er prüft, ob die Einstellung an
diesem Stück Hardware sitzt.

### Erst danach: Panel anschließen

**Nicht vorher**, und das ist keine Vorsicht aus Prinzip: alle fünf
Schritte prüfen Eigenschaften, die über ein 1600-W-Panel entscheiden —
ob ein Timer abläuft, ob das Gerät nach einem Stromausfall von selbst
wieder einschaltet, ob ein Taster die Steuerung umgeht. Jede dieser
Fragen ist am Tisch in Minuten beantwortet und an der Wand in Stunden.

**Für 108 gilt dieselbe Liste**, mindestens aber Schritt 1 bis 3: T3.0
wird einmal gemessen (am Gerät auf dem Tisch), die **Rücklesungen** aber
je Gerät — sie sind eine Einstellung im Gerät und keine Eigenschaft des
Typs.

## 10au. Funkqualität am Endplatz auswerten (Relais 109, ab 02.11.2026)

**Wofür.** 109 steht seit **Montag, 02.11.2026, etwa 07:05** am Endplatz
in der Dose am Eingang — nur Zuleitung, kein Panel, zurückgenommen. Nach
12 bis 24 Stunden entscheidet die Messung, ob das Relais-Profil ein
eigenes ADR-Plugin bekommt.

> **Nachtrag 13.11.2026.** Die Entscheidung ist gefallen, und das Ziel ist
> **DR1**, nicht DR3 wie hier ursprünglich geplant: ChirpStacks
> Standard-Algorithmus hat 108 am 12.11. selbst auf DR3 gezogen, und dort
> verlor es 16 % seiner Meldungen. Die Tabelle in Schritt 3 unten ist
> entsprechend nachgezogen. Ausrollen: §10av.

**Warum erst jetzt.** Die Messung vom 01.11. (rund 30 % Verlust, RSSI
−106 bis −113 dBm) entstand, als das Relais noch nicht in der Dose saß.
Eine Datenrate gegen eine provisorische Position zu wählen heißt, gegen
die falsche Zahl zu optimieren.

> **Gelaufen am 03.11.2026, und hier steht das Ergebnis.** 109 am
> Endplatz: **137 von 140 Meldungen, 2,1 % Verlust, keine Rücksetzung des
> Zählers**; die Vickis im selben Fenster 0 bis 1,4 %, darunter zwei bei
> RSSI −115/−116 dBm mit 0 % und 0,7 %. **Entscheidung des Betreibers: das
> ADR-Plugin wird nicht ausgerollt** und bleibt vorbereitet (§10av).
> Begründung, Hypothese zum 01.11. und die Anlässe, bei denen neu zu
> messen ist: AE-78 §15, `docs/status/2026-11-03-funkauswertung.md`.
>
> Die Anleitung bleibt stehen — sie gilt wieder, wenn 109 mit Panel an
> seinen endgültigen Platz kommt oder ein zweites Relais weiter weg sitzt.

### Schritt 1 — Verlust aus den Zähler-Lücken

**SSH (heizung-test, root):**

```bash
docker exec deploy-api-1 python -m heizung.scripts.funkqualitaet \
    --geraet 109 --seit "2026-11-02 07:05"
```

`--seit` ist **Ortszeit**. Das Werkzeug liest nur; es hat keinen
`--ausführen`-Schalter, weil es nichts sendet.

> **`--bis` setzt das Ende des Fensters** (ab 30.11.2026, ebenfalls
> Ortszeit). Ohne Angabe ist das Ende „jetzt"; mit Angabe liegt das
> Fenster in der Vergangenheit. Das braucht man, sobald eine Zahl einen
> **Eingriff** belegen soll — ein Lauf über beide Zustände mischt sie in
> eine Zahl, die dann nichts mehr belegt:
>
> ```bash
> docker exec deploy-api-1 python -m heizung.scripts.funkqualitaet >     --seit "2026-11-28 07:50" --bis "2026-11-30 07:50"
> docker exec deploy-api-1 python -m heizung.scripts.funkqualitaet >     --bis "2026-11-30 07:50" --stunden 48
> ```
>
> Die Regel ist eine Zeile: **das Ende ist `--bis` oder jetzt, der Anfang
> ist `--seit` oder das Ende minus `--stunden`.** Der genannte Zeitpunkt
> gehört **nicht mehr** dazu, damit zwei aneinanderstoßende Fenster keine
> Meldung doppelt zählen. Ein verdrehtes Fenster bricht mit
> Rückgabewert 2 ab, statt eine leere Tabelle zu drucken — null Zeilen
> sähen aus wie „kein Funk im ganzen Haus".
>
> Einen Zweitnamen `--von` gibt es nicht: `--seit` **ist** der Anfang
> (§0 S6). Einzelheiten: `docs/status/2026-11-30-funkqualitaet-fenster.md`.

*Erwartet:* eine Zeile mit `empf.`, `erw.`, `verl.`, `Verlust`,
`Neust.`, erster und letzter Meldung. Zum Vergleich daneben die Vickis:

```bash
docker exec deploy-api-1 python -m heizung.scripts.funkqualitaet \
    --seit "2026-11-02 07:05"
```

**Der Vergleich ist die eigentliche Aussage.** Ein Verlust von 10 % am
Relais heißt wenig, wenn die Vickis im selben Zeitraum 8 % haben — dann
ist es das Haus und nicht die Dose.

*Was die Zahlen heißen:*

| Spalte | Bedeutung |
|---|---|
| `empf.` | angekommene Meldungen (Doppelte einmal) |
| `erw.` | gesendete Meldungen, aus der Spanne der Zähler |
| `Verlust` | `verl. / erw.`, eine Stelle |
| `Neust.` | Rücksetzungen des Zählers. **Kein Verlust** |
| `—` im Verlust | unter zwei Meldungen im Fenster. **Nicht 0 %** |

Dieselbe Zahl steht auf der **Geräteseite** in der Kachel
„Paketverlust", dort für die letzten 24 Stunden.

### Schritt 2 — RSSI, SNR und die Datenrate aus ChirpStack

> **Geändert am 16.11.2026: RSSI und SNR stehen jetzt auch für Relais bei
> uns.** `relay_reading` hat die Spalten seit Migration 0041, der
> Subscriber füllt sie aus dem `rxInfo`-Block, `funkqualitaet` liest sie,
> und die Geräteseite zeigt sie in der Zeile „Funk (Empfang)". Hier stand
> bis dahin, wir speicherten sie nicht — das war richtig und ist es nicht
> mehr.
>
> **Für Relais erst ab dem 16.11.** Ein Fenster, das weiter zurückreicht,
> zeigt in Schritt 1 Striche. Das ist keine Störung, sondern die Wahrheit
> über die Daten.
>
> **Der Anlass war eine Frage, die niemand beantworten konnte.** An
> diesem Tag hat ADR das Relais 108 auf DR5 hochgezogen — vier
> `LinkADRReq acknowledged` bei Reserve 20 und voller Sendeleistung. Ob
> der Link zu schwach ist oder die Pakete kollidieren, entscheidet, ob
> DR1 überhaupt hilft. Die Messung dazu: über 48 Stunden verloren beide
> Relais rund 6 %, in sechs Stunden verlor 108 **25,8 %** und 109 **0 %**
> — der Verlust kommt in Schüben. Ohne RSSI und SNR ist nicht zu sagen,
> ob das Reichweite war.

**Die Datenrate speichern wir für kein Gerät.** Sie steht nur in
ChirpStacks Geräte-Sitzung; der Weg dorthin liest ein internes,
undokumentiertes Feld und war als #423 entworfen — bewusst geparkt. Für
sie bleibt der Blick in die Oberfläche:

*Oberfläche ChirpStack:* **Applications → heizung → Devices → 109 →
Reiter mit den Metriken.** Dort stehen je Stunde:

| Diagramm | was ablesen |
|---|---|
| Received / Errors | Zahl der Uplinks je Stunde, Einbrüche sichtbar |
| RSSI | der Mittelwert je Stunde, Bereich über das Fenster |
| SNR | dito |
| **DR** | Verteilung der Datenraten. **Die Zahl für die Entscheidung** |

**Was in DR zu sehen sein muss:** steht dort durchgehend `5` (also SF7),
obwohl RSSI unter −110 dBm liegt, ist das der strukturelle Befund —
ChirpStacks Standard-Algorithmus **senkt die Datenrate nie**, er erhöht
sie nur. Dann hilft kein Nachjustieren am Gerät, sondern nur ein eigener
Algorithmus für das Profil — **wenn** der Verlust einen Eingriff verlangt.
Am 03.11. tat er es nicht: SF7 festzuhängen ist unschön und war hier
folgenlos.

### Schritt 3 — die Entscheidung

| Befund | Weg |
|---|---|
| Verlust **unter 5 %** | nichts tun. Die Dose ist gut genug — **unabhängig vom Pegel** |
| Verlust **5 bis 15 %** | ADR-Plugin im Wartungsfenster, **DR2** ohne `nbTrans` |
| Verlust **über 15 %** | ADR-Plugin mit **DR1** **und** `nbTrans 2`; zusätzlich prüfen, ob die Dose anders liegen kann |
| Vickis haben denselben Verlust | kein Relais-Problem. Gateway und Standort prüfen, nicht das Profil |

**Die Datenraten in dieser Tabelle sind am 13.11.2026 um eine Stufe
gesenkt worden.** Sie standen auf DR3 für beide Zeilen, und DR3 ist genau
die Rate, auf der 108 am 12.11. 16 % verloren hat — eine Vorgabe, die den
gemessenen Schaden als Abhilfe empfiehlt. Der Grund für den Fehler ist
derselbe wie beim Algorithmus: die Zahlen stammten von 109 **ohne Panel**
in der Dose, nicht von einem Relais unter Last.

**Der Verlust entscheidet, der Pegel erklärt — korrigiert am 03.11.2026.**
Hier stand in Zeile 1 zusätzlich „und RSSI besser als −105 dBm", als
zweite Bedingung. Die Messung widerlegt sie mit dem eigenen Haus: 099 und
095 stehen bei −115 bis −116 dBm und verlieren 0 % und 0,7 %. Für 109
gibt es die Zahl außerdem gar nicht — `relay_reading` führt sie nicht
(Schritt 2) —, und damit hätte die Tabelle für die tatsächliche Lage
**keine** Zeile getroffen: zu gut für Zeile 2 und 3, Zeile 1 nicht
belegbar. RSSI und SNR bleiben in Schritt 2, aber als **Erklärung** eines
gemessenen Verlusts und nicht als Vorhersage (AE-78 §15).

**Das Plugin wird nicht zwischendurch ausgerollt.** Es ist eine Datei auf
dem Server plus eine Zeile in `chirpstack.toml` plus ein Neustart von
ChirpStack — das gehört in das Rotationsfenster am Mittwoch und nicht in
einen laufenden Betriebstag.

### Die Notfall-Option, die nicht ausgeführt wird

Es gibt einen Weg **ohne** Server-Eingriff, und er steht hier als
Rückfall, nicht als Plan: zwei Gerätebefehle, die der Betreiber selbst
über ChirpStack → 109 → Queue einträgt, **beide fPort 1, unconfirmed**,
**in dieser Reihenfolge**:

| # | Hex | Bedeutung | Rücklesung |
|---|---|---|---|
| 1 | `1C 00 18` | Wachhund für **bestätigte** Uplinks **aus** | `1D` → erwartet `1D 00 18` |
| 2 | `11 01` | Uplinks **bestätigt** — das Gerät wiederholt ohne ACK | `1B` → erwartet `1B 01` |

**Schritt 1 ist nicht optional, und er muss zuerst kommen.** Der Wachhund
in Byte 1 zählt bestätigte Uplinks ohne ACK und führt danach einen
**Neustart des Geräts** aus; Werkswert `02`, also nach zwei
unbestätigten Uplinks plus sieben Minuten. Bei 30 % Verlust stellt man
damit ein Gerät ein, das sich regelmäßig selbst neu startet.

**Die Datenrate ändert dieser Weg nicht** — DR5 bleibt. Er behebt den
Verlust durch Wiederholung, nicht durch einen besseren Link, und er
verdoppelt bis verdreifacht die Sendezeit des Geräts. Beide
Einstellungen überstehen Neustart und Rejoin (Geräte-Einstellungen,
keine Session-Parameter), aber **keinen** Werksreset.

**Kein Befehl ohne Freigabe des Betreibers.**

### Was hier nicht steht, weil es nicht existiert

**Es gibt keinen 16ASPM-Befehl für ADR, Datenrate, Spreizfaktor oder
Sendeleistung.** Die Hersteller-Seite „network-related settings"
dokumentiert vier Befehle: `0x10`/`0x19` (Join-Wiederholung),
`0x1C`/`0x1D` (Funk-Wachhund), `0x11`/`0x1B` (Uplink-Art) und `0xA4`
(Region, nur lesbar). Und ChirpStacks Warteschlange nimmt
Anwendungs-Nutzlasten — `LinkADRReq` ist ein MAC-Befehl, den der Server
selbst schickt; er lässt sich dort nicht eintippen.

**Querverweise:** §10at (109 ohne Last in Gang bringen), AE-78 §14 (der
Wächter funkt nicht mehr jede Minute), `docs/status/2026-11-02-paketverlust.md`.

## 10av. Funk am Rand in Ordnung bringen: Reserve auf 20 dB, Relais auf DR1 (Rollout Mo 16.11.2026 nachmittags)

> **Die Reserve steht seit dem 30.11.2026 auf 30, nicht auf 20.** Der
> Rollout dafuer ist §10bl. Alles unten beschreibt den Handgriff vom
> **16.11.2026** und ist als Protokoll zu lesen, nicht als aktueller
> Stand: die Prüfbefehle erwarten `20.0`, und der Rückweg weiter unten
> setzt `10.0` — das ist der Wert von **vor** dem 16.11., nicht der von
> heute. Wer heute zurückmuss, nimmt §10bl Schritt 6 (§5.77).

> **Der Plugin-Teil ist zurückgezogen. Stand 15.11.2026, 09:00.**
>
> Beim Rollout am 15.11. hat ChirpStack 4.17 die Plugin-Datei beim Start
> geladen und abgebrochen:
>
> ```
> Setting up ADR plugin file_path=/etc/chirpstack/adr-plugins/relais-feste-datenrate.js
> Error: Get id function: JS error: Error converting from js 'undefined' into type 'function'
> ```
>
> Der Dienst lief daraufhin in Schleife. **Von 08:53 bis 09:00 hat die
> Anlage nichts verarbeitet** — keine Uplinks, keine Downlinks. Die
> Notreparatur steht in §10bb; der `adr_plugins`-Eintrag ist seither aus
> `chirpstack.toml` heraus.
>
> **Prüfbefehl, dass er draußen ist** — SSH (Server):
>
> ```bash
> docker run --rm -v deploy_chirpstack_config_rendered:/vol:ro alpine:3.20 grep -c '^[[:space:]]*adr_plugins' /vol/chirpstack.toml
> ```
>
> *Erwartet:* **0**.
>
> **Das Muster `^[[:space:]]*adr_plugins` ist nicht Zierde.** Der
> Abschnitt in `chirpstack.toml` **erklärt** den Verzicht und nennt dabei
> `adr_plugins` mehrfach im Kommentar. Ein `grep -c adr_plugins` zählt
> diese Zeilen mit und meldet eine Zahl größer null, obwohl die
> Konfiguration richtig ist — ein Melder, der bei gesundem Zustand rot
> zeigt, wird nach dem zweiten Mal ignoriert (§5.79). Gezählt werden
> deshalb nur Zeilen, die mit dem Schlüssel **beginnen**.
>
> **Und: kein Zeilenfenster.** `sed -n '36,46p'` auf diese Datei zeigt das
> `[api]`-Geheimnis mit, sobald sich die Zeilennummern verschieben — genau
> das ist am 15.11. passiert (§5.89).
>
> **Was von dieser Liste gilt:** alles zur **Reserve**
> (`installation_margin = 20.0`) — Schritt 0, 1, 2, 4, 4a, 4b, 5b, 6.
> Sie ist eine Zahl in der Regionsdatei, lädt keinen Code und war an dem
> Ausfall nicht beteiligt.
>
> **Was nicht gilt:** Schritt 3 (Profil zuweisen), 5a und 5c — alles, was
> das Plugin betrifft. **Schritt 3 nicht ausführen.** Ein Geräteprofil,
> das auf ein nicht geladenes Plugin zeigt, läuft bei jedem Uplink des
> Relais in einen Fehler.
>
> **Folge, die bleibt:** 108 hängt auf DR3, und der Standard-Algorithmus
> senkt die Datenrate **nie** von selbst. Die 16 Prozent Verlust an 108
> bleiben bis zum zweiten Versuch. Das ist die bewusste Wahl — 16 Prozent
> Verlust an einem Relais gegen einen Dienst, der nicht startet.
>
> **Vor dem zweiten Versuch** ist zu klären, in welcher Form ChirpStack
> 4.17 `id()` erwartet, und zwar **am Quelltext von ChirpStack**, nicht
> an der Doku. Dazu gehört ein Test, der die Datei so lädt wie ChirpStack
> — die 54 bestehenden Tests laden sie unter **Node** und waren grün,
> während der Dienst nicht startete (§5.55).

> **Nachtrag 17.11.2026: die Form ist geklärt, und das Plugin kommt
> trotzdem vorerst nicht.** Der Test gegen `chirpstack/chirpstack:4.17.0`
> liegt fertig (PR #425, 4/4 grün, **nicht gemergt**). Den Ausschlag gibt
> eine Messung vom 16.11.: nach einer Stromtrennung an 108 um 08:39 läuft
> das Relais auf **DR0** (SF12) — eine Stufe **robuster** als die DR1,
> die das Plugin festnageln würde.
>
> ```
> Verlust 108 seit dem Rejoin:            16 Frames, 0 fehlend  ->  0,0 %
> Verlust 108 die sechs Stunden davor:                              25,8 %
> SNR je Frame: -8,5 dB   RSSI: -105 dBm   (Datenrate DR0)
> 109 Panel zum Vergleich: SNR +4,6 dB, RSSI -99 dBm, DR5
> ```
>
> Dreizehn Dezibel Unterschied im selben Haus: **der Link von 108 ist zu
> schwach, die Pakete kollidieren nicht.** Und ADR klettert nicht zurück
> — bei DR0 bräuchte es für eine Stufe nach oben ein SNR von **+3 dB**,
> gemessen sind −8,5. Die Reserve von 20 dB hält es unten.
>
> ### Die Regel, wenn 108 wieder stumm wird
>
> **1. Stromkreis aus und wieder ein.** Das Relais joint neu und landet
> dabei auf **DR0**. Es startet **AUS** — das Stromrückkehr-Verhalten ist
> rückgelesen und am 16.11. im Betrieb beobachtet; der Regler schaltet es
> innerhalb einer Minute wieder ein, sofern die Zone heizen will.
>
> **2. Prüfen, dass es gegriffen hat** — der Frame-Zähler beginnt neu:
>
> ```bash
> docker exec deploy-db-1 psql -U heizung -d heizung -c "SELECT (time AT TIME ZONE 'Europe/Vienna')::timestamp(0) AS zeit, fcnt, relay_on, power_w FROM relay_reading WHERE device_id = 109 ORDER BY time DESC LIMIT 5;"
> ```
>
> *Erwartet:* ein kleiner `fcnt` (1, 2, 3 …) statt eines dreistelligen.
> **Geräte-Id 109 trägt das Etikett „108".**
>
> **3. Tritt das öfter als EINMAL IM MONAT auf, wird das Plugin
> aktiviert.** Dann ist der Handgriff kein Einzelfall mehr, sondern
> Wartungsaufwand. Dafür gilt: **`ZIEL_DR = 0`, nicht 1.** Das Gerät hält
> DR0 nachweislich fehlerfrei, und DR1 wäre 2,5 dB weniger Reserve für
> einen Duty-Cycle-Vorteil, den bei 0,25 % niemand braucht.
>
> Das ist ein **eigener PR** mit der Duty-Cycle-Rechnung im Dateikopf,
> und er gehört in einen Wartungstermin — nicht ins Merge-Fenster.

> **Das Kriterium aus §10au ist erfüllt.** Es lautete „Verlust über 5 % am
> Relais **und** deutlich niedriger bei den Vickis". Gemessen am
> 12.11.2026:
>
> | Gerät | Ort | DR | Verlust |
> |---|---|---|---|
> | **108** | Rezeption, Panel | 3 | **16,0 %** (4 von 25) |
> | 056 Eingang | Rezeption, derselbe Raum | 5 | 3,6 % |
> | 027 Bar | Bar | 5 | 0,0 % |

**Zwei Maßnahmen, zwei Ursachen.** ChirpStacks Standard-Algorithmus hat
an verschiedenen Geräten verschieden geschadet, und jede Hälfte braucht
ihr eigenes Mittel:

| Ursache | Gerät | Mittel |
|---|---|---|
| Sendeleistung weggenommen | **die Vickis**, 90 von 109 auf ca. 2 dBm | `installation_margin = 20.0` in `region_eu868.toml` — **eine Zahl, hausweit** |
| Datenrate hochgezogen | **108** auf DR3 | ADR-Plugin `relais-feste-datenrate.js` am Profil „Relais 16ASPM" |

**Warum für die Vickis kein Plugin.** Es war eines gebaut (feste
Leistung, Datenrate adaptiv) und ist wieder entfallen. Die Reserve löst
dasselbe mit einer Zahl: kein Sonderprofil, kein Umhängen, keine
Abweichungs-Liste, keine Codec-Falle (§5.22). Ein Mechanismus weniger
(§0 S6).

**Warum für das Relais keine Zahl.** Der Algorithmus **senkt die
Datenrate nie** — nur eine Klammer greift, wenn `dr > max_dr`. 108 ist
auf DR3 eingeklemmt und kommt von selbst nicht zurück, egal wie die
Reserve steht.

### Was die Reserve ist, und was 20 dB bedeuten

Aus `chirpstack/src/adr/default.rs`:

```rust
let snr_max = self.get_max_snr(req);
let snr_margin = snr_max - req.required_snr_for_dr - req.installation_margin;
let n_step = (snr_margin / 3.0) as isize;
```

`n_step > 0` erhöht die Datenrate, und wenn die am Anschlag ist, **senkt
es die Sendeleistung**. Im Gleichgewicht gilt deshalb

> `snr_max ≈ required_snr_for_dr + installation_margin`

Bei DR5 (SF7, `required_snr_for_dr = −7,5`) heißt das:

| Reserve | Ziel-SNR | Folge für unsere 103 Vickis |
|---|---|---|
| **10 dB** (bis 16.11.) | +2,5 dB | 86 Geräte hätten noch Spielraum nach unten, 0 bekämen Leistung zurück |
| 15 dB | +7,5 dB | 66 noch Spielraum, 15 zurück — **für 056 zu knapp** (es liegt bei +8,2) |
| **20 dB** | **+12,5 dB** | **0** Spielraum, 70 bleiben, **33 bekommen zurück**. Keines verliert etwas |

### Die Rückkehr der Leistung ist langsam — und das hat einen Grund im Code

```rust
if n_step < 0 && self.get_history_count(req) != self.required_history_count() {
    return Ok(resp);
}
```

`required_history_count()` ist **20**, und `get_history_count` zählt nur
Einträge mit **demselben** `tx_power_index` (so steht es als Kommentar im
Code). Eine Erhöhung der Leistung ist also erst möglich, wenn **20
Meldungen mit unveränderter Stufe** vorliegen — bei Zehn-Minuten-Takt
alle **3 h 20 min**.

**Nach unten gibt es diese Bremse nicht.** Positive Schritte laufen ohne
Sperre, einer je Entscheidung — gemessen an 056 am 13.11.: Index 1, 2, 3,
4, 5 in 70 Minuten.

**Nach oben kommt dafür alles auf einmal.** Die Anpassung ist rekursiv
und wendet **alle** Schritte in **einer** Entscheidung an. Gerechnet auf
die Messwerte vom 13.11.:

| Einstellzeit | Geräte |
|---|---|
| 0 (bewegt sich nicht) | **70** |
| 3 h 20 min (eine Entscheidung) | 18 |
| 6 h 40 min | 14 |
| 10 h 00 min | 1 (Gerät 021, Index 6 → 1) |

**Das Haus ist also nach rund zehn Stunden eingestellt**, nicht nach
Tagen — und 70 Geräte rühren sich gar nicht, weil ihr Link auch mit 2 dBm
genug Reserve hat.

**Für 056 heißt das: eine Entscheidung, 3 h 20 min.** Wie viele Stufen
dabei zurückkommen, hängt davon ab, welche SNR-Werte in seiner History
stehen — heute sind es Frames von Index 1 bis 5 durcheinander, und
gerechnet ergibt das **eine** Stufe. Mit einer eingeschwungenen History
auf Index 5 wären es **fünf Stufen auf einmal**, also sofort Index 0.
Beides ist dieselbe eine Entscheidung; nur die Schrittzahl steht nicht
fest.

**Deshalb steht Schritt 4 in dieser Liste.** Der Batteriewechsel macht
aus „irgendwann heute Abend" ein „jetzt".

### Schritt 1 — der PR

Drei Dinge, ein PR:

**a)** `infra/chirpstack/configuration/region_eu868.toml`:

```toml
installation_margin = 20.0
```

**b)** `infra/chirpstack/configuration/chirpstack.toml`, Abschnitt
`[network]`:

```toml
adr_plugins = [
  "/etc/chirpstack/adr-plugins/relais-feste-datenrate.js",
]
```

**c)** `infra/deploy/docker-compose.prod.yml`, im Init-Sidecar
`chirpstack-init`, hinter die `envsubst`-Zeilen:

```sh
cp -r /template/adr-plugins /output/
```

**Diese dritte Zeile ist der Punkt, an dem es sonst scheitert.** Der
Sidecar rendert nur die beiden TOML-Dateien in das Volume, das ChirpStack
als `/etc/chirpstack` sieht. Ohne das `cp` steht der Pfad in der
Konfiguration und die Datei ist im Container nicht da — und ChirpStack
sagt dazu **nichts Aussagekräftiges**. Zwei Tests halten das fest, ein
dritter nagelt die Reserve auf 20 fest.

*Erwartet:* CI grün, PR gemergt, Deploy auf heizung-test gelaufen.

### Schritt 2 — ChirpStack neu starten und nachsehen, dass er läuft

**SSH (heizung-test, root):**

```bash
docker compose -f /opt/heizung-sonnblick/infra/deploy/docker-compose.prod.yml up -d chirpstack-init chirpstack
```

```bash
docker compose -f /opt/heizung-sonnblick/infra/deploy/docker-compose.prod.yml ps chirpstack
```

Das `-f` ist nicht optional (§5.0, §5.78).

*Erwartet:* `running`. Steht dort `restarting`, ist das Plugin oder ein
Pfad falsch — **Rückweg sofort**, siehe unten.

```bash
docker compose -f /opt/heizung-sonnblick/infra/deploy/docker-compose.prod.yml exec chirpstack ls -la /etc/chirpstack/adr-plugins/
```

```bash
docker compose -f /opt/heizung-sonnblick/infra/deploy/docker-compose.prod.yml exec chirpstack grep installation_margin /etc/chirpstack/region_eu868.toml
```

*Erwartet:* die Plugin-Datei liegt da, und die Reserve steht auf 20.0.

**Mosquitto wird dabei nicht angefasst.** `up -d chirpstack-init
chirpstack` nennt zwei Dienste; Compose startet nur diese und ihre
`depends_on`-Kette, und Mosquitto steht nicht darin. Das Gateway hängt am
Mosquitto und bleibt unberührt — anders als beim Server-Neustart am
04.11., bei dem genau das das Problem war. **Zu prüfen bleibt es
trotzdem**, Schritt 6.

### Schritt 3 — Relais-Profil zuweisen

*Oberfläche ChirpStack:* **Device profiles → „Relais 16ASPM" → ADR
algorithm.** Dort muss jetzt **„Relais 16ASPM: feste Datenrate DR1, zwei
Wiederholungen"** in der Auswahl stehen.

**Steht es nicht in der Liste, hat ChirpStack die Datei nicht geladen.**
Das ist der einzige verlässliche Hinweis; eine Fehlermeldung gibt es
nicht. Dann zurück zu Schritt 1c.

Auswählen, speichern. Das Profil gilt für **108 und 109** zugleich — das
Plugin hängt am Profil, nicht am Gerät. **Die Vickis bleiben auf „Default
ADR algorithm"**; für sie wirkt die Reserve aus Schritt 1a.

### Schritt 4 — Batterie an 056 kurz heraus

**Zweck: die Wartezeit abkürzen.** Ohne diesen Handgriff kommt die
Leistung erst mit der nächsten Entscheidung, also nach 3 h 20 min. Ein
Neu-Beitritt setzt sie **sofort** auf Index 0.

**Zellen heraus, fünf Sekunden warten, wieder hinein.**

*Gefahrlos, weil 056 und 027 `measure_only` und **nicht montiert** sind* —
kein Ventil, keine Referenzfahrt, nur ein Fühler, der neu startet. **An
einem montierten Vicki ist ein Batteriewechsel etwas anderes.**

Dann prüfen, dass der Beitritt stattgefunden hat und die Leistung
**nicht wieder nach unten** geht:

```bash
docker logs deploy-chirpstack-1 --since 20m 2>&1 | grep -iE "join_request|join_accept" | grep d3033273
```

```bash
docker logs deploy-chirpstack-1 --since 40m 2>&1 | grep "LinkADRReq acknowledged" | grep d3033273
```

*Erwartet:* ein Beitritt, und danach **kein** `LinkADRReq` mit
`tx_power_index` größer als 0. Kommt doch einer mit 1 oder mehr, wirkt
die Reserve nicht — dann steht sie nicht auf 20 (Schritt 2 wiederholen)
oder ChirpStack hat die Regionsdatei nicht neu gelesen.

**Beleg, dass ein Beitritt mit voller Leistung startet** — dreimal im
Protokoll, jeweils `tx_power_index=0` nach dem Join:

```
01.11. 09:42  dd001e69  tx_power_index=0  dr=3   (vorher Index 3)
01.11. 10:52  dd001e69  tx_power_index=0  dr=3   (vorher Index 3)
11.11. 07:06  d30333fb  tx_power_index=0  dr=3   (Join um 07:01)
```

**Und ein Nebeneffekt, der gewollt ist: das Gerät bleibt auf DR3.** Ein
Beitritt beginnt bei DR3, und mit der Reserve von 20 dB erhöht ADR die
Datenrate nicht mehr (`n_step ≤ 0` für alle unsere Geräte). Ein Vicki
nach einem Batteriewechsel sendet also auf SF9 statt SF7: 267 ms statt 82
ms je Uplink, bei 144 Uplinks am Tag 38 s Sendezeit, also 0,044 %
Auslastung. **Das ist Absicht** — robuster und ohne Belang für die
Grenze. Wer die Datenrate zurück will, hebt sie von Hand im Gerät oder
senkt die Reserve.

### Schritt 5 — Wirkung prüfen, nicht Mechanik (§5.76)

**Relais, innerhalb von etwa 30 Minuten:**

```bash
docker logs deploy-chirpstack-1 --since 40m 2>&1 | grep -E "LinkADRReq acknowledged.*dd001(f23|e69)"
```

*Erwartet:* `dr=1 nb_trans=2 tx_power_index=0` für **beide** Relais.

**Das Gateway, weil es am 04.11. das Problem war:**

```bash
docker exec deploy-db-1 psql -U heizung -d heizung -c "SELECT date_trunc('hour', time) AT TIME ZONE 'Europe/Vienna' AS stunde, count(*) AS messwerte, count(DISTINCT device_id) AS geraete FROM sensor_reading WHERE time > now() - interval '3 hours' GROUP BY 1 ORDER BY 1;"
```

*Erwartet:* unverändert rund 600 Messwerte je Stunde von rund 102
Geräten. Bricht die Zahl ein, ist das Gateway betroffen — dann §10ay
(Stromtrennung am UG65).

**Nach zwei Stunden der Verlustvergleich am Relais:**

```bash
docker exec deploy-db-1 psql -U heizung -d heizung -f /tmp/testtage-108.sql
```

*Erwartet:* der Verlust von 108 fällt deutlich unter 16 %. Fällt er
**nicht**, ist der Link nicht das Problem — dann liegt es an der Dose, am
Panel oder am Haus, und das Plugin gehört zurückgenommen, weil es dann
nur Sendezeit kostet.

### Schritt 6 — Wirkungskontrolle nach 48 Stunden

Zwei Zahlen, und beide brauchen den Vorher-Wert. **Vor dem Rollout
notieren**, danach vergleichen.

**a) Verteilung der Leistungsstufen über alle Geräte.** `tx_power_index`
steht nicht in unserer Datenbank — er lebt in ChirpStacks
Geräte-Sitzung. Lesbar ist er über den jeweils letzten `LinkADRReq`:

```bash
docker logs deploy-chirpstack-1 2>&1 | grep "LinkADRReq acknowledged" | sed -e 's/\x1b\[[0-9;]*m//g' -e 's/^.*dev_eui=//' | awk '{last[$1]=$2} END {for (e in last) print last[e]}' | sort | uniq -c | sort -k2
```

*Erwartet vorher:* rund 90 Geräte auf `tx_power_index=7`.
*Erwartet nach 48 h:* kein Gerät mehr mit einer Stufe, die ADR weiter
senken würde; rund ein Drittel auf einer kleineren Stufe als vorher.

> **⚠ Diese Abfrage antwortet nur für etwa die Hälfte der Geräte.**
> Gemessen am 16.11.2026:
>
> ```
> Geraete im ADR-Protokoll: 55
> Geraete in unserer DB:    109
> davon mit Messwert in 24h: 103
> ```
>
> **Warum.** ADR schreibt `LinkADRReq acknowledged` nur, wenn es etwas
> **ändert**. Ein Gerät, dessen Stufe seit Tagen passt, steht nicht im
> Protokoll — und ein Gerät, das nie eine Anpassung brauchte, nie.
> Hinzu kommt: das Protokoll beginnt bei der letzten Neuerstellung des
> chirpstack-Behälters (15.11., 07:59 UTC), nicht beim Rollout.
>
> **Was das für den Vergleich heißt.** Der Vorher-Wert „rund 90 Geräte
> auf Stufe 7" stammt aus einem Protokoll, das viel länger lief. Die
> Nachher-Zahl aus einem kürzeren. „Ein Drittel ist auf eine kleinere
> Stufe gegangen" und „die Hälfte der Geräte steht nicht im Protokoll"
> sehen in dieser Ausgabe **gleich** aus. Diese Abfrage ist deshalb eine
> Momentaufnahme, **kein** Vorher-Nachher.
>
> **Belastbar ist Schritt 6b**, der Paketverlust: er liest unsere eigene
> Datenbank, deckt alle 103 meldenden Geräte und hat für beide Zeiträume
> dieselbe Grundlage. Wenn 6a und 6b auseinandergehen, gilt 6b.
>
> `tx_power_index` in unsere Datenbank zu holen war als #423 entworfen
> und ist **bewusst geparkt**: der Weg liest ein internes,
> undokumentiertes Feld der ChirpStack-Gerätesitzung und bricht
> potentiell mit jedem Update. Für die Wirkungskontrolle genügen 6b plus
> diese Momentaufnahme.

**b) Paketverlust hausweit, vorher gegen nachher.**

```bash
docker exec deploy-db-1 psql -U heizung -d heizung -c "WITH f AS (SELECT sr.device_id, sr.fcnt, sr.time, lag(sr.fcnt) OVER (PARTITION BY sr.device_id ORDER BY sr.time) AS vorher FROM sensor_reading sr WHERE sr.time > now() - interval '48 hours') SELECT count(DISTINCT device_id) AS geraete, count(*) AS angekommen, coalesce(sum(CASE WHEN vorher IS NOT NULL AND fcnt > vorher THEN fcnt - vorher - 1 ELSE 0 END), 0) AS fehlend, round(100.0 * coalesce(sum(CASE WHEN vorher IS NOT NULL AND fcnt > vorher THEN fcnt - vorher - 1 ELSE 0 END), 0) / nullif(count(*), 0), 2) AS verlust_proz FROM f;"
```

Und die Geräte mit dem größten Verlust, um die Randlagen zu sehen:

```bash
docker exec deploy-db-1 psql -U heizung -d heizung -c "WITH f AS (SELECT sr.device_id, sr.fcnt, sr.time, lag(sr.fcnt) OVER (PARTITION BY sr.device_id ORDER BY sr.time) AS vorher FROM sensor_reading sr WHERE sr.time > now() - interval '48 hours') SELECT d.label, count(*) AS angekommen, sum(CASE WHEN f.vorher IS NOT NULL AND f.fcnt > f.vorher THEN f.fcnt - f.vorher - 1 ELSE 0 END) AS fehlend, round(100.0 * sum(CASE WHEN f.vorher IS NOT NULL AND f.fcnt > f.vorher THEN f.fcnt - f.vorher - 1 ELSE 0 END) / count(*), 1) AS verlust_proz FROM f JOIN device d ON d.id = f.device_id GROUP BY d.label HAVING sum(CASE WHEN f.vorher IS NOT NULL AND f.fcnt > f.vorher THEN f.fcnt - f.vorher - 1 ELSE 0 END) > 0 ORDER BY 4 DESC LIMIT 15;"
```

**PowerShell-Varianten** (lokal, `srv`-Funktion siehe §4): denselben
Befehl in einfache Anführungszeichen setzen, `srv '…'`.

**Was die Zahlen nicht sagen.** Der hausweite Verlust lag in der Nacht
vom 12. auf den 13.11. bei rund 1 %, und darin steckten 93 % von 056. Ein
Mittelwert über hundert Geräte verdeckt den Rand — deshalb die zweite
Abfrage, und deshalb bleibt der Blick auf 056, 085, 041, 069 und 005.

### Rückweg

**Für das Relais, ohne Neustart:** im Geräteprofil den ADR-Algorithmus
zurück auf **„Default ADR algorithm"**. Die Datenrate zieht der
Standard-Algorithmus dann wieder hoch.

**Für die Reserve:** `installation_margin` zurück auf `10.0`, Deploy,
ChirpStack neu starten. **Das wirkt nicht sofort** — ADR nimmt die
Leistung dann über Stunden wieder weg, eine Stufe je Entscheidung, und
der alte Zustand ist nach etwa einem Tag zurück.

**Der vollständige:** Revert des PR, Deploy abwarten, Neustart.

**Wenn ChirpStack nach dem Deploy nicht startet**, ist der schnelle Weg
nicht verfügbar — dann zählt nur der Revert. Deshalb steht Schritt 2 vor
Schritt 3 und nicht danach.

### Querverweise

§10au (die Messung, von der das abhängt), §10at (Relais ohne Last),
§10ay (Gateway stromlos), §5.22 (Codec-Deploy ist nicht automatisch),
§5.76 (Wirkung statt Mechanik), §5.78 (`docker compose` ohne `-f`),
AE-78 §14/§15, `docs/status/2026-11-02-adr-plugin.md`,
`docs/status/2026-11-13-adr-reserve-und-relais-dr1.md`.


## 10aw. Wartungstage: die Lauflisten (04.11. und 11.11.2026)

Zwei Tage, zwei Listen. Der **11.11.** steht zuerst, weil er noch
ansteht; der **04.11.** darunter, weil sein Ergebnis die Vorgeschichte
des 11.11. ist — insbesondere der Mosquitto-Neustart, der das Gateway
hat hängen lassen.

### Wartungstag 11.11.2026 — die Laufliste

**Drei Blöcke, in dieser Reihenfolge, mit einer Prüfung nach jedem.** Die
Befehle selbst stehen in §10ab (C6, C7) und bei C8 unten; hier steht die
**Reihenfolge**, die Zeiten und die Abbruchregeln.

> **Ein Befund vom 10.11.2026, 06:40, und er streicht einen Block:**
> **C8 entfällt.** `tailscaled` läuft — als **Snap**, nicht als
> apt-Dienst, und deshalb hat die Prüfung vom 07.11. ihn nicht gesehen.
> Einzelheiten unten bei C8.

#### Vorprüfungen, gelaufen am 10.11.2026 um 06:40 (nur lesend)

| Frage | Befund |
|---|---|
| Kommen alle Container nach dem Reboot von selbst hoch? | **Ja, die elf Dienste.** Alle tragen `restart: always`. Die **zwei Init-Behälter** (`chirpstack-init`, `chirpstack-gateway-bridge-init`) tragen `restart: "no"` und bleiben liegen — **so gewollt**, sie sind Einmal-Läufer, und ihr Ergebnis liegt in den Named Volumes `chirpstack_config_rendered` / `gateway_bridge_config_rendered`. `depends_on` wird beim Hochfahren durch den Docker-Dienst **nicht** ausgewertet, ChirpStack und Bridge starten also trotzdem |
| Startet Docker selbst? | `systemctl is-enabled docker` → **enabled** |
| Kommen die Timer zurück? | `heizung-deploy-pull.timer` **enabled**, `heizung-backup.timer` **enabled**. Der Pull-Timer ruft ohnehin alle fünf Minuten `docker compose up -d` — spätestens damit sind auch die Init-Behälter wieder gelaufen |
| Muss Tailscale ausgelassen werden? | **Nichts zu tun, und nichts auszulassen.** Der Snap-Dienst ist `enabled` und kommt zurück, der Knoten ist aber **abgemeldet** (`tailscale status` → „Logged out"). Er baut von sich aus keine Verbindung auf |
| Steht ein Reboot überhaupt an? | **Ja.** `/var/run/reboot-required` existiert, genannt sind `linux-image-6.8.0-147-generic` und `linux-base`. **58 Pakete** zu aktualisieren, 2 neu |
| Grundlast für das Messfenster | **102 Meldungen von 102 Geräten in zehn Minuten** (10.11., 06:41). Also **eine Meldung je Gerät je zehn Minuten** — das ist der Maßstab für „kommt wieder was an" |

#### Block 1 — die Sicherungen vom 04.11. löschen

**Ein Pfad in der Vorgabe war leicht daneben**, deshalb hier die
geprüften:

```bash
ls -la /opt/heizung-sonnblick/infra/deploy/.env.bak-pre-rotation-20261104T054309Z \
       /opt/heizung-sonnblick/infra/mosquitto/config/passwd.bak-20261104T054309Z
```

Die `passwd`-Sicherung liegt in `infra/mosquitto/**config**/`, nicht in
`infra/mosquitto/`. Beide Dateien sind vorhanden.

**Erst ansehen, dann löschen.** Die `.env`-Sicherung trägt als
Änderungsdatum den **20.10.**, nicht den 04.11. — das ist kein Fehler,
sondern eine Kopie mit erhaltener Zeit (`cp -p`): der Inhalt ist die
`.env`, wie sie **vor** der Rotation vom 04.11. galt.

```bash
rm /opt/heizung-sonnblick/infra/deploy/.env.bak-pre-rotation-20261104T054309Z
rm /opt/heizung-sonnblick/infra/mosquitto/config/passwd.bak-20261104T054309Z
```

**Prüfung danach:** beide `ls` melden „No such file or directory", und —
wichtiger — der Betrieb läuft unverändert:

```bash
docker compose -f /opt/heizung-sonnblick/infra/deploy/docker-compose.prod.yml ps
```

Das `-f` ist nicht optional (§5.78). Mosquitto muss `healthy` sein; die
gelöschte `passwd.bak` ist eine Kopie, die laufende Datei heißt `passwd`
und bleibt.

**Abbruchregel:** Melden `ls` die Dateien nicht, ist **nichts** zu
löschen — dann hat sie jemand schon entfernt, und ein `rm` auf einen
geratenen Pfad ist der Anfang eines anderen Vorfalls.

#### Block 2 — C8 (UFW-Regel `tailscale0`): **nicht ausführen**

**Die Abbruchbedingung, die am 07.11. in C8 geschrieben wurde, ist
eingetreten:** „abbrechen, wenn die Schnittstelle existiert". Sie
existiert.

```
tailscale0       UNKNOWN        100.82.226.57/32 fd7a:115c:a1e0::3434:e239/128
snap services tailscale  →  tailscale.tailscaled  enabled  active
tailscale status         →  Logged out.
```

**Was am 07.11. falsch gemessen wurde.** Geprüft wurde
`systemctl is-active tailscaled` — und diese Unit **gibt es nicht**, weil
Tailscale hier als Snap installiert ist (`/snap/bin/tailscale`). Die
Antwort `inactive` bedeutete also „diese Unit kenne ich nicht", nicht
„der Dienst läuft nicht". Der Dienst heißt
`snap.tailscale.tailscaled.service` und ist **enabled und active**.
Damit ist auch der Eintrag in CLAUDE.md §4 („seit 17.10. `inactive`,
Node-Key abgelaufen") in zwei Punkten falsch: der Dienst läuft, und der
Knoten ist **abgemeldet** — was etwas anderes ist als ein abgelaufener
Schlüssel (§5.68: eine Ausgabe, die man falsch liest, ist kein Befund).

**Warum die Regel damit bleibt.** Sie ist heute wirkungslos, weil kein
Partner verbunden ist — aber sie ist nicht *tot*: ein
`tailscale login` auf diesem Server stellt den Weg in einer Minute
wieder her, und das ist der Rückfallpfad, wenn die öffentliche IP einmal
nicht erreichbar ist. Eine Regel zu entfernen, deren Weg man im Notfall
noch braucht, spart nichts und kostet im schlechtesten Moment.

**Die Entscheidung ist am 10.11.2026 gefallen: stilllegen.** Beides war
vertretbar, der heutige Zustand ist das Schlechteste von beidem — ein
laufender Dienst ohne Sitzung und eine Firewall-Regel, deren Grund
niemand mehr kennt.

**Aber nicht morgen.** Es ist ein eigener Punkt für das **nächste**
Wartungsfenster, als **einzelne** Änderung mit Vorher/Nachher-Messung
nach §5.0a — und zwar in dieser Reihenfolge:

```bash
# 1. Dienst aus, und zwar so, dass er nach einem Reboot nicht zurückkommt
snap stop --disable tailscale

# 2. erst danach die Regel, denn ohne Dienst gibt es die Schnittstelle nicht mehr
ufw status numbered | grep -i tailscale     # Nummern lesen
ufw delete <NUMMER>                         # IPv4 und IPv6 sind zwei Regeln
```

**Die Reihenfolge ist nicht beliebig.** Erst der Dienst, dann die Regel:
eine Regel auf eine Schnittstelle, die es noch gibt, ist der
Zugangsweg — und den entfernt man nicht, solange er offen ist. Umgekehrt
wäre zwischen den beiden Schritten ein Zeitfenster, in dem Tailscale
läuft und die Firewall ihn nicht mehr durchlässt; das ist kein Schaden,
aber eine unnötige Zwischenlage.

**Vorbedingung, und sie ist der eigentliche Punkt:** der Notzugang muss
vorher **geprüft** sein — die Hetzner-Konsole, Kasten unter der H1, mit
dem Root-Passwort im Passwortspeicher. Tailscale war bisher der zweite
Weg auf diese Maschine. Wer ihn zumacht, muss den dritten in der Hand
haben, **bevor** er zumacht (§0 S5: letzter bekannter guter Stand schlägt
jede Annahme).

#### Block 3 — C6: apt-Updates und Reboot, mit dem Gateway in Reichweite

**Warum das der einzige Block mit Zeitplan ist.** Ein Reboot startet
**Mosquitto** neu. Am 04.11. hat genau das das Gateway hängen lassen: ab
dem Mosquitto-Neustart in C4 kam **kein Uplink** mehr, bis um 07:48
jemand das UG65 stromlos gemacht hat. Das ist deshalb **kein Störfall,
den man einplant — es ist ein Schritt, den man vorbereitet.**

**Betreiber steht beim Gateway.** Das Dashboard auf dem Telefon, Kachel
**Funk-Empfang**: sie nennt „*n* Meldungen in 10 min". Normal sind
**rund 100**.

**Startzeit: Mittwoch 11.11.2026, ca. 10:00.** Nicht zwischen 08:15 und
08:45 — in dieses Fenster fällt der Belegungs-Import, und ein Neustart
mitten darin erzeugt einen Befund, der nichts mit dem Reboot zu tun hat.
10:00 liegt außerdem im Merge-Fenster, es ist also jemand am Rechner.

| Zeit | Handgriff | Prüfung, bevor es weitergeht |
|---|---|---|
| **T−10** (ca. 09:50) | **Erster Schritt, vor allem anderen:** Grundwert ablesen **und Screenshot der Kachel Funk-Empfang machen**. Die Zahl aufschreiben | Zahl ist ~100 und Stufe **online**. Ist sie das jetzt schon nicht, wird **nicht** neu gestartet — dann liegt etwas anderes vor. **Ohne Screenshot kein Reboot:** danach ist der Vorher-Wert nicht mehr zu beschaffen, und ein Vergleich ohne Ausgangswert ist keiner (§5.0a) |
| **T−5** | Zum Gateway gehen. Steckdose erreichbar? | Betreiber ist am UG65 |
| **T0** | `apt-get update && apt-get dist-upgrade -y` — **ohne** Reboot | Läuft durch, 58 Pakete, Erfahrungswert 3–6 min. Bei Rückfragen zu Konfigurationsdateien: **„keep the local version"** |
| **T+6** | `docker compose -f …/docker-compose.prod.yml ps` | Alle elf Dienste noch `Up`. Der Reboot kommt erst, wenn das stimmt |
| **T+7** | `reboot` | SSH bricht ab. Das ist das erwartete Verhalten |
| **T+8…T+10** | Warten. Neustart dauert 1–2 min | SSH geht wieder: `ssh -i … root@157.90.17.150 uptime` |
| **T+10** | `docker compose -f … ps` | Elf Dienste `Up`, `api` / `web` / `celery_*` / `db` / `redis` / `mosquitto` **healthy**. Die zwei Init-Behälter stehen auf `Exited (0)` — **richtig so** |
| **T+11** | `curl -sf -o /dev/null -w "%{http_code}" https://heizung.hoteltec.at/` | `200` |
| **T+11 … T+21** | **Zehn Minuten warten und die Kachel ansehen.** Nicht früher urteilen | Das ist der Kern: jedes Gerät meldet **einmal je zehn Minuten**. Nach zehn Minuten muss die Zahl wieder bei ~100 stehen |

**Die erste Entscheidung fällt schon bei T+10** (Festlegung des
Betreibers, 10.11.) — und sie unterscheidet zwei Lagen, die sich sehr
verschieden anfühlen:

* **Null Meldungen** (die Kachel zählt `0`, und auch die jüngste Meldung
  bleibt die von vor dem Reboot) → **sofort** 30 s stromlos am UG65,
  **nicht** bis T+21 warten. Null ist eindeutig: bei 102 Geräten und
  einer Meldung je Gerät je zehn Minuten müsste nach zehn Minuten
  **irgendetwas** angekommen sein. Nichts heißt: das Gateway hängt, genau
  wie am 04.11. Weitere elf Minuten Warten fügen dem keine Erkenntnis
  hinzu, kosten aber elf Minuten ohne Regelung.
* **Einzelne Meldungen, aber unter 20** → **bis T+21 warten**, dann gilt
  die Entscheidung unten. Hier ist das Gateway nachweislich am Netz; was
  fehlt, kann schlicht der Nachlauf sein, weil die Geräte ihre
  Zehn-Minuten-Fenster nicht synchron haben.

**Die Entscheidung bei T+21** (nur nötig, wenn T+10 „einzelne, aber unter
20" ergab):

* Zahl **≥ 80** → das Gateway hat den Neustart überlebt. **Fertig, kein
  Stromlos.** Messfenster ist schon gelaufen.
* Zahl **unter 20** → der Fall vom 04.11. Weiter mit dem Stromlos unten.
* Zahl **dazwischen** → nicht raten. Noch **zehn Minuten** warten und
  erneut ablesen; steigt sie nicht über 80, wie „unter 20" behandeln.

**Stromlos am UG65 — bei null Meldungen ab T+10, sonst ab T+21:**

1. Stecker ziehen, **30 Sekunden** warten, wieder einstecken.
2. Hochlauf des UG65: **2–3 Minuten**, bis es sich am Netz meldet.
3. **Messfenster beginnt erst mit der Rückkehr**, nicht mit dem
   Einstecken: ab der **ersten** eingetroffenen Meldung zehn Minuten
   zählen, dann muss die Kachel wieder ~100 zeigen.

**Warum überhaupt abwarten statt gleich stromlos.** Weil sonst niemand
weiß, ob das Gateway den Neustart von selbst überstanden hätte — und
genau diese Frage ist nach dem 04.11. offen. Ein Stromlos ohne jedes
Abwarten macht aus einem Befund eine Gewohnheit.

**Warum die zehn Minuten bei null trotzdem reichen.** Die Frage ist mit
null Meldungen schon beantwortet: das Gateway hat den Neustart **nicht**
von selbst überstanden. Länger zu warten prüft nichts mehr, es verlängert
nur die Zeit ohne Regelung.

**Wenn auch nach dem Stromlos nichts kommt**, ist es nicht das Gateway:
dann Port 1883 prüfen (§5.0a — die Sperre schaltet die Anlage ab) und
die abgewiesenen Anmeldungen im Mosquitto-Protokoll lesen:

```bash
docker logs deploy-mosquitto-1 --tail 50 | grep -iE "denied|refused|gateway-ug65"
```

#### Was nach dem Wartungstag offen bleibt

* **C7-Rest:** erledigt, sobald Block 1 gelaufen ist.
* **C8 → neuer Punkt C9, nächstes Wartungsfenster:** Tailscale
  stilllegen (`snap stop --disable tailscale`), **danach** die zwei
  UFW-Regeln entfernen. Einzelne Änderung, §5.0a, und **erst nachdem**
  der Notzugang über die Hetzner-Konsole geprüft ist (Passwort im
  Passwortspeicher). Entscheidung des Betreibers vom 10.11.2026.
* **C1** (Stilllegung `heizung-main`): unverändert offen, nicht Teil
  dieses Tages.

### Rotation Teil 2 — die Laufliste für den 04.11.2026

**Was das hier ist.** Die Blöcke stehen in §10ab Teil 2 mit allen
Befehlen und Begründungen; sie werden hier **nicht wiederholt** — zwei
Fassungen desselben Befehls sind eine Fehlerquelle und keine Hilfe
(§5.53). Diese Seite ist die **Reihenfolge**, die Zeitfenster, die
Abbruchregeln und das, was sich seit dem geplanten Termin vom 27.10.
geändert hat.

> **Gelaufen am 04.11.2026, und hier steht das Ergebnis.** Vier Blöcke
> erledigt (C2, C3, C5, C7), **C1 ausgelassen**, **C6 verschoben**, **C4
> ausgeführt und wieder zurückgenommen**. Zwei Blöcke haben den Betrieb
> gestört: C3 hat Caddy von 06:59 bis 07:04 in einen Crashloop geschickt
> (die `.env` war richtig, die **Umgebung** zerstört — siehe die
> Korrektur in §10ab C3), und nach dem Mosquitto-Neustart in C4 kam bis
> 07:48 **kein Uplink** mehr, bis das Gateway stromlos gemacht wurde.
> **C1 entfällt dauerhaft:** das Gmail-App-Passwort ist am 20.09.
> angelegt worden, der Screenshot, der den Anlass gab, ist vom 19.09. —
> das Passwort im Betrieb ist jünger als der Anlass. **C4 nicht
> wiederholen**, bevor der Benutzername in den abgewiesenen
> Mosquitto-Anmeldungen gelesen ist; die Prüfung „sieben Tage keine
> Anmeldung" trägt nicht (§10ab C4). Sechs Befunde und das vollständige
> Protokoll: `docs/status/2026-11-04-rotation-teil2.md`.

### Nachgeprüft am 02.11.2026 gegen `develop`

Ein Audit gilt für den Stand, den es gesehen hat (§5.79). Geprüft wurde
jede Aussage von §10ab Teil 2, die auf Code oder Konfiguration zeigt:

| Geprüft | Befund |
|---|---|
| `SMTP_*`-Namen in `config.Settings` | unverändert (`smtp_enabled`, `_host`, `_port`, `_user`, `_password`, `_from`, `_security`) |
| `OCCUPANCY_IMPORT_TOKEN` | unverändert |
| `HOTEL_BASIC_AUTH_HASH`, `STAGE` | unverändert, Compose-Zeilen 333 und 338 |
| **C1-Prüfung** | **war falsch** — korrigiert, siehe unten |
| Zeilennummern in Compose | leicht verschoben (330/333/338 statt 338/339/340), in §10ab nachgezogen |
| `gateway-ug65` (C4) | bleibt — **es ist der Datenpfad** (Korrektur 07.11.2026, §10ab C4: nie entfernen) |
| `CHIRPSTACK_BASIC_AUTH_HASH` | **weiter in Compose (`:330`) und `.env.example` (`:52`)**, und der irreführende Kommentar in `Caddyfile.test:5` steht auch noch. B-22-4 ist **nicht** erledigt — unverändert **kein** Teil dieser Rotation |
| genau **eine** `basicauth`-Regel in `Caddyfile.test` (`:47`) | bestätigt: der ChirpStack-Host hat keine, C5 ist der einzige Schutz davor |

**Die eine Korrektur, und sie ist die wichtigste Zeile dieser Seite.**
Die Prüfung in C1 rief `send_mail(recipient=None, …)` und las `r.ok`.
`MailResult` hat kein `ok` (sondern `sent`, `reason`, `detail`), und
`recipient=None` heißt im Mailer „kein Empfänger eingetragen" — es wäre
nie eine Mail hinausgegangen, und der `AttributeError` hätte wie ein
SMTP-Problem gewirkt. C1 prüft jetzt mit
`python -m heizung.scripts.send_test_mail`, dem Werkzeug, das es für
genau diesen Handgriff schon gab.

### Reihenfolge und Zeitfenster

| | Block | Fenster | Dauer |
|---|---|---|---|
| **0** | Schritt 0.0 bis 0.6 aus §10ab **Teil 1** (tmux, Stand, Backup, Deploy-Sperre, Helfer `SQL`/`ENV_NEU`, Ausgangsmessung) | vorher | 10 min |
| **0.3** | Namensliste und die zwei Werte `STAGE` / `SMTP_ENABLED` (§10ab Teil 2) | vorher | 5 min |
| **C1** | SMTP-Passwort | jederzeit | 10 min |
| **C2** | `OCCUPANCY_IMPORT_TOKEN` | **nach 08:30, fertig vor 15:30** | 10 min |
| **C3** | `HOTEL_BASIC_AUTH_HASH` | jederzeit | 10 min |
| **C4** | `gateway-ug65` entfernen | jederzeit | 10 min |
| **C5** | ChirpStack-Admin (C5.1 **zuerst**, dann C5.2) | jederzeit | 10 min |
| **C6** | apt-Updates und Neustart, danach die Prüfliste | **zuletzt** | 20 min |
| **C7** | alte Backups löschen | **nach** grüner Prüfliste | 5 min |
| ~~**C8**~~ → **C9** | Tailscale stilllegen **und** die UFW-Regeln entfernen — **nicht** am 11.11., sondern im **nächsten** Wartungsfenster. Zurückgestellt am 10.11.2026: `tailscaled` läuft (Snap), die Abbruchbedingung war eingetreten | **einzeln**, §5.0a, und erst nach geprüftem Notzugang | 15 min |

**Das einzige echte Zeitfenster ist C2** (§10ai: drei Listen um 08:30,
15:30, 19:30). Vormittags ist es bequem offen. Alles andere hat keinen
Zeitbezug — **außer C6**, das zuletzt kommt, weil ein Neustart beiläufig
prüft, ob die rotierten Werte einen Kaltstart überstehen.

### Das ADR-Plugin ist nicht Teil dieses Termins

**Entscheidung des Betreibers vom 03.11.2026, nach der Messung aus
§10au:** das Plugin wird **nicht** ausgerollt. Es bleibt vorbereitet und
unverändert in §10av — die Datei liegt im Repo, die zwei Zeilen, die sie
aktiv machen würden, sind weiter nicht gesetzt.

**Der Grund steht in der Zahl.** 109 am Endplatz, 02.11. 07:05 bis
03.11.: **137 von 140 Meldungen, 2,1 % Verlust, keine Rücksetzung des
Zählers**. Die Vickis im selben Fenster 0 bis 1,4 %. Ein Plugin, das die
Datenrate senkt und jeden Uplink doppelt sendet, hätte hier nichts zu
beheben — und es kostet einen Neustart von ChirpStack, an dem rund
hundert Vickis hängen.

**Warum das hier steht, obwohl nie ein Block dafür geplant war.** Diese
Laufliste hatte keinen Plugin-Schritt; der Einbau hing an §10av und an
der Messung, nicht an dieser Rotation. Wer am Morgen des 04.11. nach dem
Plugin sucht — es stand am 02.11. als „Mittwoch, falls die Messung es
verlangt" im Raum —, findet hier die Antwort statt eine Lücke.

### Vier Regeln, in jedem Schritt

1. **`ENV_NEU` vor jedem `docker compose`** — auch in den Rückwegen.
   Begründung in §10ab Teil 1, „Die Env-Falle": ohne den Helfer nimmt
   Compose die Shell-Umgebung und erzeugt Container mit **alten**
   Werten, ohne etwas zu melden. Dazu `--no-deps` an jedem
   `force-recreate`.
2. **Je Schritt eine Prüfung und ein Rückweg**, und beide stehen in
   §10ab Teil 2 beim Block. Wer einen Block ohne seine Prüfung
   verlässt, hat ihn nicht gemacht.
3. **Keine Werte auf dem Bildschirm.** Kein `cat .env`, kein `echo` des
   neuen Werts, kein `grep` mit sichtbarem Wert — die Prüfungen in §10ab
   sind so geschrieben, dass sie **Eigenschaften** zeigen (ein `grep -c`
   auf die `$$`-Verdopplung, ein Zähler, ein Zeitstempel) und nicht
   Inhalte. Der Anlass ist der Screenshot vom 19.09.2026, der diese
   ganze Rotation ausgelöst hat. Neue Werte gehen in den
   Passwort-Manager, nicht in die Shell-History.
4. **Kein `do-release-upgrade`.** C6 macht `apt-get update`,
   `apt-get -y upgrade`, `apt-get -y autoremove` — Pakete der
   **laufenden** Ubuntu-Fassung. Ein Distributions-Upgrade ist ein
   anderer Vorgang mit anderem Risiko (Python-Fassung, Docker,
   systemd-Units) und gehört nicht in einen Rotations-Termin. Auch
   nicht `full-upgrade`/`dist-upgrade`: das darf Pakete **entfernen**,
   um Abhängigkeiten aufzulösen, und was es entfernt, sieht man erst
   danach.

### Abbrechen ist erlaubt, und zwar blockweise

Nach **jedem** Block ist ein sauberer Halt möglich: die Werte sind
unabhängig voneinander, und jeder Block hat seinen Rückweg. Was **nicht**
geht, ist C2 halb — Token auf dem Server, aber nicht bei mailparser. Der
Block hat deshalb eine feste Reihenfolge (erzeugen, bei mailparser
eintragen, Server, bei mailparser speichern), und sie ist dort begründet.

**Wenn etwas unklar ist: abbrechen und melden.** Für C5.2 steht es
ausdrücklich im Block („wer die Stelle nicht findet, bricht ab und
meldet"), und es gilt für alle: ein halber Rückweg ist derselbe Fehler
wie ein halber Vorwärtsschritt.

### Was nach der Rotation offen bleibt

| | |
|---|---|
| **B-22-4** | Der Kommentar in `Caddyfile.test:5` behauptet eine Basic-Auth vor ChirpStack, die es nicht gibt — §5.77 in der sicherheitsrelevanten Richtung. Dazu `CHIRPSTACK_BASIC_AUTH_HASH` in Compose und `.env.example`, ohne Leser. Eigener kleiner PR, **nicht** nebenbei im Termin |
| **§10a.1** | legt `gateway-ug65` beim Einrichten an. Solange das so steht, kommt der User beim nächsten Neuaufbau zurück — gehört in denselben PR wie C4 |

**Querverweise:** §10ab (Teil 1 und Teil 2 — die Blöcke selbst), §10ai
(die drei Belegungslisten), §10p (Deploy-Sperre), §10q (DB-Backups, von
C7 **nicht** berührt), §10u (Rückfall auf einen Stand), §10av (das
ADR-Plugin — vorbereitet, nach der Messung vom 03.11. nicht ausgerollt),
§5.79 (ein Audit gilt für den Stand, den es gesehen hat).

## 10ax. Boost abnehmen (Oberfläche, nach dem Deploy)

> **Bestanden am 03.11.2026, 07:1x bis 07:30, durch den Betreiber.** Die
> Anleitung bleibt stehen — sie gilt wieder nach jedem Deploy, der an
> Boost, Nachtfenster oder Übersteuerung etwas ändert.
>
> | Geprüft | Befund |
> |---|---|
> | freies Zimmer 52, Boost gesetzt | Soll **23** |
> | Thermostat 002 | meldet `targetTemperature` **23** um **07:19** |
> | Engine-Schicht | **„Boost (Mitarbeiter)" bis 20:00** |
> | Beenden | zurück auf **15** |
> | Übersteuerung gesperrt | Knopf **grau** |
> | Bar (Allgemeinbereich) | Boost **grau mit Grund** |
> | Rolle Mitarbeiter | wie vorgesehen |
>
> **Der Weg vom Klick bis zum Gerät ist damit belegt**, und zwar an der
> Stelle, an der er bisher nur geplant war: nicht die Oberfläche hat 23
> angezeigt, sondern das Thermostat hat 23 gemeldet.
>
> **Ein Befund aus der Abnahme ist in einem eigenen PR behoben:** der Kopf
> der Engine-Seite nannte bei laufendem Boost „Grund: Frei-Sollwert ·
> Sollwert aus: hausweit". Er las den Grund aus der **Basis-Schicht**
> statt aus der Schicht, die den Wert gesetzt hat. Der Wert daneben war
> richtig, die Begründung gehörte zu einer anderen Zeile.

**Reine Oberflächen-Prüfung, kein SSH, keine Hardware.** Dauer rund 15
Minuten. Jeder Schritt nennt, was zu sehen sein muss — und was es heißt,
wenn dort etwas anderes steht.

**Vorher:** der Deploy muss durch sein. Der Boost braucht Migration
`0036` (Spalte und Quelle) **und** `0037` (der hausweite Wert 23,0).

```bash
cd /opt/heizung-sonnblick/infra/deploy && . ./env-neu.sh && ENV_LESEN && SQL "SELECT version_num FROM alembic_version;"
```

*Erwartet:* `0037_boost_temperatur` oder später. Steht dort `0036_boost`,
ist der Wert noch nicht gesetzt, und **jeder** Boost wird mit
„Boost-Temperatur nicht eingestellt" abgewiesen — dann ist nicht der
Boost kaputt, sondern die Migration nicht gelaufen.

### Schritt 1 — ein belegtes Zimmer, der gute Fall

*Software-Oberfläche, als **Administrator**.* **Zimmer** → ein belegtes
Zimmer → Knopf **„Temperatur"**.

| Was | Erwartung |
|---|---|
| Der Knopf | heißt **„Temperatur"**, ist drückbar |
| Oben im Fenster | die Zeile **Boost** mit dem Knopf **„Boost bis HH:MM"** |
| Die Uhrzeit | der **Nachtbeginn** des Zimmers, aus Einstellungen → Temperaturen und Zeiten. Liegt die Gegenwart **im** Nachtfenster, steht dort das **Nachtende** |
| Darunter | die gewohnte Temperatur-Eingabe je Heizzone |

**Die Uhrzeit ist die eigentliche Prüfung.** Steht dort eine Zeit 24
Stunden in der Zukunft, rechnet der Boost mit der falschen Regel; steht
„Boost" ohne Zeit, kommt kein Ende aus dem Nachtfenster.

*Jetzt drücken.* *Erwartet:* unter der Zeile steht **„Boost läuft bis
HH:MM"**, der Knopf ist für den Augenblick gesperrt.

*Fenster schließen.* *Erwartet in der Spalte „Übersteuerung"* der Zeile:
ein **Flammen-Zeichen** und **„Boost bis HH:MM"** — nicht „Aktiv".

*Rückweg:* **„Temperatur"** erneut öffnen und in der Temperatur-Eingabe
unten **„Übersteuerung aufheben"**. Ein Boost ist eine Übersteuerung; er
wird genauso aufgehoben.

### Schritt 2 — ein freies Zimmer

*Dasselbe in einem Zimmer ohne Belegung.*

*Erwartet:* der Knopf **„Temperatur"** ist **drückbar**, der Boost geht,
die **Temperatur-Eingabe unten weist ab** („nur bei belegten Zimmern").

**Das ist der Unterschied, um den es bei dieser Funktion geht**
(Festlegung vom 31.10.: eine Regel für belegt und frei). Ist der Knopf
hier grau, fehlt dem Zimmer das Nachtfenster — der Grund steht am
Mauszeiger.

### Schritt 3 — zweimal boosten

*Im selben Zimmer den Boost noch einmal drücken.*

*Erwartet:* es geht, und die Spalte zeigt danach dieselbe Endzeit. Ein
laufender Boost schließt den nächsten **nicht** aus; sonst wäre der Knopf
nach dem ersten Druck bis zur Nacht tot.

### Schritt 4 — die Abweisungen, eine nach der anderen

Jede zeigt den Grund **am Mauszeiger** über dem Knopf und, wo der Knopf
drückbar bleibt, in der Boost-Zeile im Fenster.

| Lage | Wo | Erwartung |
|---|---|---|
| **laufende Übersteuerung** (Wert setzen, Fenster schließen, wieder öffnen) | Boost-Zeile | Knopf **grau**, Satz: „Übersteuerung aktiv (23 °C bis HH:MM) – Wert dort ändern". Der Knopf „Temperatur" bleibt **drückbar** |
| **dauerhaft gesperrt** (Zimmerseite → Kopfzeile → sperren) | Knopf „Temperatur" | **grau**, „Dauerhaft gesperrt" |
| **Allgemeinbereich** (Bar, Rezeption, Spa) | Boost-Zeile | Knopf **grau**, „Allgemeinbereich – Übersteuerung über Zimmerseite". „Temperatur" bleibt **drückbar** — ein Bereich wird dort weiter übersteuert |
| **Sommermodus** (Szenarien → Sommermodus ein) | Knopf „Temperatur" | **grau**, „Sommermodus aktiv". **Danach wieder ausschalten** |

**Die Sperre schlägt die laufende Übersteuerung.** Ein gesperrtes Zimmer,
in dem eine Übersteuerung läuft, muss „Dauerhaft gesperrt" melden — nicht
„Wert dort ändern". Der zweite Satz schickte die Rezeption an eine
Stelle, an der sie nichts ändern kann.

### Schritt 5 — beide Rollen

*Abmelden, als **Mitarbeiter** anmelden.*

*Erwartet:* derselbe Weg, dieselben Knöpfe, dieselben Gründe. Der Boost
ist `require_mitarbeiter` wie jede Übersteuerung — die Rezeption soll ihn
drücken können.

*Und die Gegenprobe:* ein Benutzer **ohne** diese Rolle sieht den Knopf
„Temperatur" gar nicht. Steht er da, ist die Rechteprüfung in der
Oberfläche falsch; abgewiesen würde die Anfrage trotzdem (403).

### Schritt 6 — das Protokoll

*Software-Oberfläche.* **Zimmerseite → Historie** (oder Einstellungen →
Protokoll).

*Erwartet* je Boost eine Zeile **„Rezeption (Boost)"** mit Wert, Endzeit
und dem Benutzer, der gedrückt hat. Steht dort „Rezeption (24 h)", ist
die Quelle falsch gespeichert — dann trägt jede Zeile in Historie und
Audit eine Dauer, die nicht stimmt.

### Was in dieser Abnahme **nicht** geprüft wird

| | |
|---|---|
| **Die Wirkung am Heizkörper** | Der Boost setzt einen Sollwert; ob der Raum warm wird, ist die Engine und die Hardware. Das prüft §10ao / der Betrieb |
| **Die Kappung** | Ein Boost wird wie jede Übersteuerung in Layer 5 an den Zonen-Grenzen gekappt. Wer das prüfen will, setzt die Grenzen tiefer als 23 und sieht im Engine-Trace nach |
| **Der Boost-Wert selbst** | Er steht unter Einstellungen → Temperaturen & Zeiten → Globale Temperaturen als vierte Zeile „Boost" (18–25 °C). Diese Abnahme prüft den **Boost**, nicht die Einstellung; wer sie prüfen will, ändert den Wert dort und sieht, dass der nächste Boost ihn nimmt |

**Querverweise:** AE-83 (die Entscheidungen und ihre Begründung),
`docs/status/2026-11-02-boost.md`, `docs/status/2026-11-02-boost-wert.md`
(die Korrektur am Wert), §10ao (Fenstererkennung — der andere
Oberflächen-Durchgang dieser Woche).

---

## 10ay. Nach einem Neustart von Mosquitto, Caddy oder der Bridge: das Gateway prüfen (ab 04.11.2026)

**Was das hier ist.** Eine Regel, die nach dem 04.11.2026 entstanden ist,
und die Begründung dazu. Sie gilt für **jeden** Neustart dieser drei
Dienste — in einer Rotation, bei einem Deploy, beim Suchen eines Fehlers.

> **Korrigiert am 04.11.2026, nachdem die Containerzeiten gelesen waren.**
> Die erste Fassung dieses Abschnitts hielt den Neustart der Bridge für die
> mögliche Behebung und wollte das an `RestartCount` entscheiden. Das war
> falsch: Bridge und ChirpStack liefen an diesem Morgen **ab 07:39:59
> frisch**, und das Gateway blieb trotzdem weg, bis um **07:48** der
> Stecker gezogen wurde. **Die Behebung ist bis auf Weiteres die
> Stromtrennung am Gateway.** Alles darunter ist entsprechend geändert.

**Was passiert ist** — Ortszeit, der Server rechnet in UTC (+1 h):

| Zeit | was |
|---|---|
| 06:59–07:04 | Caddy-Crashloop (§10ab C3) |
| 07:11:45 | letzter Statistiksatz des Gateways |
| 07:12 | `mosquitto` neu erzeugt (§10ab C4), danach **kein Uplink mehr** |
| 07:39:59 | `chirpstack` **und** `chirpstack-gateway-bridge` laufen frisch |
| 07:48 | **Stromtrennung am Gateway** — danach kommt es zurück |

Zwischen 07:40 und 07:48 lief also eine **frische** Bridge, und das
Gateway war nicht da. Acht Minuten sind kein Beweis, dass es nie von
selbst gekommen wäre — sie sind der Beweis, dass es **nicht in der Zeit
kommt, die im Betrieb zur Verfügung steht**. 36 Minuten ohne Messwerte
sind das Ergebnis.

**Der Satz, der die Regel trägt:** das Gateway verbindet sich nach einer
serverseitigen Unterbrechung **nicht von selbst neu**, und dass alle
MQTT-Clients im Protokoll wieder auftauchen, sagt darüber **nichts**. Die
Clients sind nicht das Gateway.

> **Die Folge für die Planung, und sie ist die unbequeme:** wer
> `mosquitto`, `caddy` oder die Bridge neu startet, muss damit rechnen,
> **am Gateway stehen zu müssen**. Diese drei Dienste werden deshalb nicht
> neu gestartet, solange niemand ans Gerät kommt — nicht aus der Ferne,
> nicht abends, nicht während einer Anreise. Das Gateway hängt im
> Technikraum; wer das aus dem Urlaub tut, hat die Anlage bis zur Rückkehr
> ohne Messwerte.

### Die Regel

**1. Vor dem Neustart zwei Dinge aufschreiben: die Uplink-Zahl und die
Containerzeiten.**

```bash
cd /opt/heizung-sonnblick/infra/deploy && . ./env-neu.sh && ENV_LESEN && SQL "SELECT count(*) FILTER (WHERE time > now() - interval '5 minutes') AS frames_5min, max(time) AS juengster FROM sensor_reading;"
```

```bash
docker inspect -f '{{.Name}} gestartet={{.State.StartedAt}} Neustarts={{.RestartCount}}' $(docker compose -f /opt/heizung-sonnblick/infra/deploy/docker-compose.prod.yml ps -q chirpstack-gateway-bridge mosquitto chirpstack api)
```

> **Warum die Zeiten vorher gelesen werden — die Lehre aus dem 04.11.:**
> Schritt 2 unten erzeugt die Container **neu**. Damit stehen `gestartet`
> und `Neustarts` auf dem Neustart von Schritt 2 — und die Frage, ob die
> Bridge beim Mosquitto-Neustart **von sich aus** mitgegangen ist, lässt
> sich danach **nicht mehr beantworten**. Genau das ist am 04.11.
> passiert: die Zahlen wurden erst nach der Behebung gelesen und zeigten
> den Rettungsversuch, nicht den Vorfall. Der Handgriff, der hilft,
> löscht die Spur — also wird sie vorher gesichert.

**2. Nach einem Neustart von `mosquitto`: die drei Dienste, die daran
hängen, ebenfalls neu erzeugen** — in dieser Reihenfolge:

```bash
cd /opt/heizung-sonnblick/infra/deploy && . ./env-neu.sh && ENV_NEU && docker compose -f docker-compose.prod.yml up -d --force-recreate --no-deps chirpstack chirpstack-gateway-bridge api
```

Begründung: alle drei halten eine MQTT-Verbindung, und eine halb
wiederhergestellte Verbindung ist schwerer zu erkennen als eine, die neu
aufgebaut wurde. **`--no-deps`** steht da, damit nicht die halbe Anlage
mitgeht.

**Dieser Schritt holt das Gateway nicht zurück.** Er ist Hygiene auf der
Serverseite, damit nach der Stromtrennung eine saubere Gegenstelle
bereitsteht — nicht die Behebung. Am 04.11. war er um 07:39:59 getan und
hat acht Minuten lang nichts geändert.

**3. Den Gateway-Status in ChirpStack ansehen** — und zwar als erste
Frage, nicht als letzte: ChirpStack-UI → Tenants → Hotel Sonnblick →
Gateways. Das UG65 muss **online** sein und „Last seen" unter 30 Sekunden
tragen.

> **Warum 30 Sekunden und nicht „kürzlich":** die Bridge schickt
> Gateway-Statistik alle 30 Sekunden (`stats_interval` in
> `infra/chirpstack-gateway-bridge/chirpstack-gateway-bridge.toml`). Ein
> „Last seen" von zwei Minuten ist deshalb kein Ausreißer, sondern ein
> **Befund**.

**4. Die Uplinks erneut zählen** — derselbe Befehl wie Schritt 1.
Erwartung: `juengster` ist jünger als der Neustart, und `frames_5min`
nähert sich dem Wert von vorher.

**Und beim Warten mitlesen, ob das Gateway überhaupt klopft:**

```bash
docker logs deploy-mosquitto-1 --since 5m 2>&1 | grep -c "u'gateway-ug65'"
```

> **Korrigiert am 17.11.2026. Hier stand bis dahin ein `tail -f` auf das
> Caddy-Protokoll mit `grep router`** — der **Basic-Station**-Weg. Das
> UG65 spricht **kein** Basic Station; es publiziert per **MQTT auf
> 1883** und meldet sich bei Mosquitto als Benutzer `gateway-ug65` an.
> Das steht seit dem 07.11.2026 an drei anderen Stellen im RUNBOOK
> (C4, §10az, die Tabelle in §12) — **nur dieser Abschnitt wurde nicht
> nachgezogen.**
>
> Die alte Zeile war nicht bloß wirkungslos, sie war **irreführend**: sie
> zeigt bei gesundem Gateway dauerhaft nichts, und der Text darunter
> sagte, genau das heiße „das Gerät versucht es nicht". Wer ihr folgte,
> zog den Stecker, ohne dass etwas kaputt war. Am 16.11.2026 habe ich
> daraus zweimal eine falsche Prüfung in eine Laufliste geschrieben.

**Die Zahl ist nur nach einer Unterbrechung aussagekräftig.** Im
Normalbetrieb steht dort **0**, und das ist gesund: die MQTT-Sitzung wird
**einmal** aufgebaut und bleibt. Gemessen am 16.11.2026 — die letzte
Verbindung stammte vom **10.11.**, sechs Tage durchgehend. Eine 0 im
laufenden Betrieb als Störung zu lesen wäre der Melder, dem nach dem
zweiten Mal niemand mehr glaubt (§5.79).

**Wann sie größer als 0 sein MUSS:** immer dann, wenn `mosquitto` neu
**erstellt** oder neu **gestartet** wurde — ein Neustart des Servers, ein
`up -d` mit geänderter mosquitto-Zeile, ein Docker-Upgrade. Dann bricht
die Sitzung des Gateways ab, und es muss sich neu anmelden.

**Die zweite Prüfung, und sie ist die belastbarere** — sie misst das Ende
der Kette statt eine Anmeldung:

```bash
docker exec deploy-db-1 psql -U heizung -d heizung -c "SELECT count(*) AS messwerte, count(DISTINCT device_id) AS geraete, max(time) AT TIME ZONE 'Europe/Vienna' AS juengste FROM sensor_reading WHERE time > now() - interval '3 minutes';"
```

**Schritt 5 (Stromtrennung) ist fällig, wenn nach zwei bis drei Minuten
BEIDES leer bleibt** — keine Neuanmeldung **und** keine Messwerte. Kommt
eines von beiden, ist der Weg in Ordnung und Warten richtig.

**Wer alle Clients sehen will:**

```bash
docker logs deploy-mosquitto-1 --since 30m 2>&1 | grep -oE "u'[^']+'" | sort | uniq -c
```

Erwartet nach einem Neustart: `gateway-ug65`, `chirpstack-integration`,
`chirpstack-gw-eu868`, `heizung-api*`.

**5. Die Behebung: das Gateway stromlos machen.** Stecker ziehen, zehn
Sekunden warten, wieder einstecken. Danach dauert es einige Minuten.
**Das ist am 04.11. das Einzige gewesen, was geholfen hat** — kein
serverseitiger Handgriff hat das Gateway zurückgeholt.

> **Nie den Antennenstecker lösen, solange das Gateway Strom hat.** Ein
> Sender, der in einen offenen Stecker sendet, bekommt seine Leistung
> reflektiert zurück, und das kann die Endstufe beschädigen. Das Gateway
> sendet Downlinks, sobald ein Gerät ein Empfangsfenster öffnet — der
> Moment lässt sich nicht abwarten und nicht vorhersehen. Also: **erst
> stromlos, dann am Stecker.**

### 6. Nach der Stromtrennung: die Funkqualität prüfen (ab 05.11.2026)

**Die Stromtrennung ist die Behebung — aber sie hat einen Preis, den am
04.11. niemand gemessen hat.** Das Gateway kam zurück, und zwar
**schlechter**:

| Zeitraum (Ortszeit) | SNR | RSSI | Uplinks/h | Geräte |
|---|---|---|---|---|
| bis 04.11. **06:00** | 8,6–9,0 | **−96** | ~605 | 103–104 |
| 04.11. **07:00** (Ausfallstunde) | 7,8 | −97 | 227 | 103 |
| ab 04.11. **08:00** | **6,0–6,9** | **−99/−100** | ~580 | 99–103 |

Rund **4 dB schlechter im RSSI, 2,3 dB im SNR**, hausweit, und es hielt
an. **38 von 103 Geräten** verloren über 3 dB, verteilt über alle
Etagen — das sind nicht hundert Geräte gleichzeitig, das ist der
Empfänger.

Die Geräte mit der geringsten Reserve fielen dabei aus dem Netz. Gerät
**021 (Zimmer 107 Kinderzimmer)** war vorher gesund (SNR +6,3, 144
Uplinks am Tag) und meldete danach **6 Uplinks am Tag** bei SNR −9,7;
sein RSSI fiel von −105 auf **−114**, also auf den Rauschboden.

**Der Befund ist erst am 05.11. aufgefallen, und zwar zufällig** — bei
der Suche nach einem vermuteten Funkloch in den Zimmern 107/109/110. Es
war keines: die Zimmernachbarn derselben Räume waren in Ordnung. Genau
deshalb gibt es diese Prüfung.

**Die Prüfung — SSH (heizung-test, root).** Dieselbe Stunde heute gegen
gestern, hausweit. Der Vergleich mit dem **Vortag** ist bewusst gewählt
und nicht ein gleitendes Mehrtagesmittel: ein Mittel, das die Störung
schon enthält, verdünnt sich selbst und schweigt nach zwei Tagen.

```bash
cd /opt/heizung-sonnblick/infra/deploy && docker exec -i deploy-db-1 psql -U "$(grep '^POSTGRES_USER=' .env | cut -d= -f2-)" -d "$(grep '^POSTGRES_DB=' .env | cut -d= -f2-)" -P pager=off -c "SELECT to_char(h.std,'HH24:00') AS stunde, round(h.snr::numeric,1) AS snr_heute, round(g.snr::numeric,1) AS snr_gestern, round((h.snr-g.snr)::numeric,1) AS delta_snr, round(h.rssi::numeric,0) AS rssi_heute, round(g.rssi::numeric,0) AS rssi_gestern, h.up AS up_heute, g.up AS up_gestern FROM (SELECT date_trunc('hour', time AT TIME ZONE 'Europe/Vienna') AS std, avg(snr_db) AS snr, avg(rssi_dbm) AS rssi, count(*) AS up FROM sensor_reading WHERE time > now() - interval '12 hours' AND snr_db IS NOT NULL GROUP BY 1) h LEFT JOIN (SELECT date_trunc('hour', time AT TIME ZONE 'Europe/Vienna') + interval '1 day' AS std, avg(snr_db) AS snr, avg(rssi_dbm) AS rssi, count(*) AS up FROM sensor_reading WHERE time > now() - interval '36 hours' AND time < now() - interval '12 hours' AND snr_db IS NOT NULL GROUP BY 1) g USING (std) ORDER BY h.std;"
```

**Der Schwellwert:**

| `delta_snr` | heißt |
|---|---|
| **−2,0 dB oder schlechter**, über mehrere Stunden | **Befund.** Am 04.11. waren es −2,0 bis −2,4 dB in jeder Stunde |
| −1,0 bis −2,0 dB | beobachten, am nächsten Tag erneut |
| besser als −1,0 dB | im Rahmen |

**Eine einzelne Stunde zählt nicht.** Die Ausfallstunde selbst und die
Stunden danach sind aus anderen Gründen verzerrt (weniger Uplinks,
andere Geräte). Erst drei aufeinanderfolgende Stunden unter −2 dB sind
ein Befund.

**Und was dann?** Der Verdacht geht zuerst an die **Antenne**, nicht an
die Geräte: Stecker nicht ganz fest, Antenne verdreht oder verbogen. Ein
Gerätetausch in einem schwachen Zimmer bringt nichts, wenn der Empfänger
4 dB verloren hat. **Erst stromlos machen, dann am Stecker** (siehe
oben).

**Die Einzelgeräte dazu**, wenn der hausweite Wert einen Befund zeigt —
drei Stunden je Fenster, weil ein schwaches Gerät pro Stunde zu wenige
Meldungen hat:

```bash
cd /opt/heizung-sonnblick/infra/deploy && docker exec -i deploy-db-1 psql -U "$(grep '^POSTGRES_USER=' .env | cut -d= -f2-)" -d "$(grep '^POSTGRES_DB=' .env | cut -d= -f2-)" -P pager=off -c "SELECT d.label, r.number||' '||z.name AS ort, to_char(time_bucket('3 hours', s.time) AT TIME ZONE 'Europe/Vienna','DD.MM. HH24:00') AS fenster, count(*) AS uplinks, round(avg(s.snr_db)::numeric,1) AS snr, round(avg(s.rssi_dbm)::numeric,0) AS rssi FROM sensor_reading s JOIN device d ON d.id=s.device_id JOIN heating_zone z ON z.id=d.heating_zone_id JOIN room r ON r.id=z.room_id WHERE s.time > now() - interval '27 hours' AND s.snr_db IS NOT NULL GROUP BY 1,2,time_bucket('3 hours', s.time) HAVING avg(s.snr_db) < 0 ORDER BY 1, time_bucket('3 hours', s.time);"
```

Er zeigt nur Fenster mit **negativem SNR** — die Geräte, die tatsächlich
an der Grenze sind, statt aller 107.

### 7. Geplanter Neustart des UG65 — Schritt für Schritt

Für den Fall, dass der Neustart **absichtlich** erfolgt: um zu prüfen, ob
sich die Funkqualität davon erholt. Am 04.11. war er eine Notmaßnahme und
hat 4 dB gekostet; dieselbe Maßnahme kann sie auch zurückbringen, wenn
die Ursache eine Kalibrierung beim harten Neustart war.

> **Vorher lesen: nie den Antennenstecker lösen, solange das Gateway
> Strom hat** (oben). Und: der Neustart nimmt das ganze Haus für einige
> Minuten vom Netz — **nicht** während einer Anreise, eines Montagegangs
> oder eines Eingangstests.

> ### Die Bedingung an das Messfenster: kein Deploy darin
>
> **Von Schritt 1 bis Schritt 4 darf kein Merge nach `develop` laufen**,
> und auch kein Deploy von Hand. Jeder Merge startet `api`, `web`,
> `celery_worker` und `celery_beat` neu (§0.3), und **der
> MQTT-Subscriber läuft im `api`-Container** — ein Deploy hinterlässt
> also eine Lücke im Meldungsstrom.
>
> **Warum das die Messung zerstört und nicht nur stört:** Schritt 1 und
> Schritt 4 vergleichen Mittelwerte über 30 Minuten. Fällt eine
> Ingest-Lücke in eines der beiden Fenster, fehlen dort Meldungen —
> und zwar nicht gleichmäßig, sondern bevorzugt von den Geräten, die
> gerade gesendet hätten. Der Vergleich beantwortet dann nicht mehr
> „hat der Neustart geholfen", sondern „welches Fenster hatte die
> Lücke". Eine Zahl, die zwei Fragen gleichzeitig beantwortet,
> beantwortet keine.
>
> **Es gibt bewusst keine Uhrzeit dazu.** Der Merge-Fenster-Regel aus
> §0.3 ist damit nichts hinzugefügt und nichts weggenommen: die
> Bedingung ist **„kein Deploy im Messfenster"**, nicht „morgens" oder
> „nach den Merges". Wer die Prüfung vor die Merges legt, hat dasselbe
> erreicht wie jemand, der danach lange genug wartet — und eine
> Uhrzeit im RUNBOOK wäre in vier Wochen falsch (§5.77).
>
> **Praktisch heißt das:** entweder die Prüfung **vor** dem
> Merge-Fenster, oder nach dem letzten Deploy so lange warten, bis der
> Meldungsstrom nachweislich wieder normal läuft (der Befehl aus
> Schritt 3) — und **dann** den Vorher-Wert nehmen, nicht davor.

**Schritt 1 — den Vorher-Wert notieren.** SSH (heizung-test, root):

```bash
cd /opt/heizung-sonnblick/infra/deploy && docker exec -i deploy-db-1 psql -U "$(grep '^POSTGRES_USER=' .env | cut -d= -f2-)" -d "$(grep '^POSTGRES_DB=' .env | cut -d= -f2-)" -P pager=off -c "SELECT round(avg(snr_db)::numeric,1) AS snr_30min, round(avg(rssi_dbm)::numeric,0) AS rssi_30min, count(*) AS meldungen, count(DISTINCT device_id) AS geraete FROM sensor_reading WHERE time > now() - interval '30 minutes' AND snr_db IS NOT NULL;"
```

**Aufschreiben, nicht merken.** Nach dem Neustart ist der Vergleichswert
nicht mehr abfragbar, ohne den gestörten Zeitraum mitzunehmen — und ein
erinnerter Wert ist kein Befund (§5.68). Unter 30 Meldungen ist die Zahl
nicht belastbar; dann noch warten.

**Schritt 2 — Stecker ziehen, 30 Sekunden warten, einstecken.** Dreißig
und nicht zehn Sekunden: bei einer vermuteten Kalibrierungsfrage soll das
Modul sicher spannungsfrei gewesen sein.

**Schritt 3 — nach 5 Minuten: kommt überhaupt etwas an?**

```bash
cd /opt/heizung-sonnblick/infra/deploy && docker exec -i deploy-db-1 psql -U "$(grep '^POSTGRES_USER=' .env | cut -d= -f2-)" -d "$(grep '^POSTGRES_DB=' .env | cut -d= -f2-)" -P pager=off -c "SELECT count(*) AS meldungen_5min, count(DISTINCT device_id) AS geraete, max(time) AS letzte FROM sensor_reading WHERE time > now() - interval '5 minutes';"
```

Alternativ in ChirpStack unter *Gateways* → der UG65 → **Last seen** (muss
unter 30 Sekunden liegen, siehe Schritt 3 oben).

| Ergebnis | dann |
|---|---|
| Meldungen da, mehrere Geräte | weiter mit Schritt 4 |
| **nichts** | **noch einmal** ziehen und einstecken. Das ist der Fall vom 04.11.: der erste Versuch holte es nicht zurück |
| nach dem zweiten Versuch nichts | §10ay von vorn, Schritt 1–4 — das ist kein Funk-, sondern ein Verbindungsproblem |

**Schritt 4 — vergleichen, aber mit dem richtigen Fenster.**

> **Das Fenster muss vollständig *nach* der Rückkehr liegen** — nicht
> nach dem Steckerzug. Dreißig Minuten genügen; sie beginnen aber erst,
> wenn wieder Meldungen kommen (Schritt 3), und nicht vorher.
>
> **Warum das der ganze Punkt ist** (Befund 06.11.2026, siehe unten). Ein
> gleitendes „letzte 30 Minuten" straddelt nach dem Neustart den
> Übergang: um 08:13 lag darin die Zeit von 07:43 bis 08:13, also
> überwiegend der **alte**, schlechte Zustand. Der Mittelwert stieg
> danach von Stichprobe zu Stichprobe — **nicht weil sich das Gateway
> langsam erholte, sondern weil das Fenster sich langsam leerte.** Wer
> das als Erholungskurve liest, wartet Stunden auf eine Antwort, die nach
> zwanzig Minuten vorliegt.

**SSH (heizung-test, root)** — Fenster mit **festem Beginn**, hier
Rückkehr um 08:00; die Uhrzeit anpassen:

```bash
cd /opt/heizung-sonnblick/infra/deploy && docker exec -i deploy-db-1 psql -U "$(grep '^POSTGRES_USER=' .env | cut -d= -f2-)" -d "$(grep '^POSTGRES_DB=' .env | cut -d= -f2-)" -P pager=off -c "SELECT to_char(time_bucket('10 minutes', time) AT TIME ZONE 'Europe/Vienna','HH24:MI') AS fenster, count(*) AS uplinks, count(DISTINCT device_id) AS geraete, round(avg(snr_db)::numeric,1) AS snr, round(avg(rssi_dbm)::numeric,0) AS rssi FROM sensor_reading WHERE time >= date_trunc('day', now()) + interval '7 hours' AND snr_db IS NOT NULL GROUP BY time_bucket('10 minutes', time) ORDER BY 1;"
```

**Zehn-Minuten-Fenster statt eines Mittelwerts**, und zwar aus demselben
Grund: so ist der **Sprung** sichtbar, und man sieht sofort, welche
Fenster noch den alten Zustand enthalten. Rund 100 Meldungen je Fenster
sind belastbar.

**Zielwerte: SNR ≥ 8,5 und RSSI ≥ −97.** Das ist der Stand, den das Haus
bis zum 04.11. 06:00 hatte.

**Schritt 5 — auswerten.**

| Vergleich zum Vorher-Wert | Deutung | Folge |
|---|---|---|
| **besser**, Zielwerte erreicht | behoben. Was es war, bleibt offen — siehe unten | Status-Eintrag, damit beim nächsten Mal nicht wieder geraten wird |
| **besser, aber unter den Zielwerten** | teilweise | kein zweiter Versuch am selben Tag. Erst 24 h beobachten |
| **gleich oder schlechter**, über mehrere aufeinanderfolgende Fenster | der Neustart war es nicht | nicht wiederholen. Der Funkteil ist dann eine Hardware-Frage |

### Was am 06.11.2026 geschehen ist — der Fall ist gelaufen

**Ein geplanter Neustart mit 30 Sekunden stromlos hat den Funkverlust
vom 04.11. behoben.** Gemessen in Zehn-Minuten-Fenstern:

| Fenster (Ortszeit) | SNR | RSSI |
|---|---|---|
| 07:00–07:59 | 6,0–6,7 | −100 / −101 |
| **08:00** | **8,7** | **−96** |
| 08:10–08:50 | 9,4 · 9,1 · 9,2 · 9,2 · 8,9 | **−95** |
| 09:00–13:00 (Stundenmittel) | 9,0–9,2 | −95 |

Der Stand vor dem Vorfall war 8,6–9,0 bei −96. **Vollständig erholt**,
und die drei ausgefallenen Geräte senden wieder im Takt: 021 (Zimmer 107
Kinderzimmer) hatte 6 Meldungen am Tag, jetzt wieder 18 in drei Stunden
— also 144 am Tag wie vorher.

**Es war ein Sprung, keine Kurve.** Die Erholung ist zwischen 07:50 und
08:10 vollständig eingetreten; die Stundenmittel von 09:00 bis 13:00
liegen flach bei 9,1. Eine scheinbar langsame Erholung über Stunden war
eine **Eigenschaft der Messung**, nicht des Geräts (Kasten in Schritt 4).

> **Der Mechanismus bleibt ungeklärt, und er wird hier nicht erfunden.**
> Dass dreißig Sekunden stromlos den Verlust behoben haben, den eine
> Stromtrennung zwei Tage vorher verursacht hat, ist **beobachtet** und
> nicht erklärt. „Kalibrierung des Funkmoduls" ist eine plausible
> Geschichte und kein Befund — sie steht deshalb als Vermutung und nicht
> als Ursache. Wer sie belegen will, braucht Milesight oder einen
> zweiten Fall.

**Was daraus für den nächsten Vorfall folgt:** nach einem harten
Stromverlust am Gateway die Funkqualität prüfen (Schritt 6), und bei
einem Befund **einen geplanten Neustart versuchen, bevor man das Gerät
für defekt hält.** Beim ersten Mal hat es geholfen.

### Die Frage, die für Milesight bleibt

Der **Funkteil hat sich erledigt** — Stand 06.11.2026. Offen ist eine
andere, und sie ist die ältere: **warum verbindet sich das UG65 nach
einem Neustart des LNS nicht von selbst wieder?**

Am 04.11. kam es 36 Minuten nicht zurück, obwohl Bridge und ChirpStack
ab 07:39:59 frisch liefen (siehe oben). Serverseitig gibt es keinen
Schalter: `ping_interval` und `read_timeout` der Bridge regeln, wie
schnell die **Bridge** eine tote Sitzung aufräumt; ob das **Gateway** neu
verbindet, entscheidet dessen eigene Implementierung.

> **Korrektur vom 07.11.2026 — der Betriebsmodus ist ein anderer.** Hier
> stand „Basic Station gegen ChirpStack". Falsch: das UG65 läuft im
> **ChirpStack-v4-Modus mit direktem MQTT-Push auf Port 1883**,
> angemeldet als `gateway-ug65`. Basic Station ist eingerichtet und
> **unbenutzt** — die Bridge hat seit dem 04.11. keine Sitzung, Caddy
> zählt 2 `router`-Treffer in 39.607 Zeilen. Belegt durch den Ausfall vom
> 07.11.: Port 1883 gesperrt → **0** Uplinks
> (`docs/status/2026-11-07-vorfall-1883-sperre.md`).
>
> **Damit wird der Vorfall vom 04.11. erst schlüssig:** ein Neustart von
> `mosquitto` trennt die **MQTT-Sitzung** des Gateways, und die frische
> Bridge konnte nicht helfen, weil sie am Datenpfad nicht beteiligt ist.

**Was in die Anfrage gehört:** Modell und Firmware, der Betriebsmodus
(**ChirpStack-v4 mit direktem MQTT-Push**, nicht Basic Station), der
Ablauf vom 04.11. mit Zeiten, und die konkrete Frage — **ob das Gerät
nach einem Verbindungsabbruch zum MQTT-Broker von selbst neu verbindet,
in welchem Intervall, und ob das einstellbar ist.** Dazu, was es tut,
wenn der Broker die Verbindung schließt (Neustart) gegenüber dem Fall,
dass Pakete verworfen werden (Firewall) — am 07.11. hat es sich nach
Freigabe **von selbst** zurückgemeldet, am 04.11. nach einem
Broker-Neustart **nicht**. Das ist der Unterschied, auf den es ankommt.

**Nicht** fragen, was es „sein könnte": die Frage ist beantwortbar, wenn
man sie eng stellt.

### Was die Zahlen beantworten, und was nicht

**Beantwortet: eine frische Bridge genügt nicht.** Container, die um
07:39:59 neu erzeugt wurden, hatten acht Minuten Zeit; das Gateway kam
erst mit dem Stecker. Die Hypothese der ersten Fassung — „die Bridge geht
mit, also muss das Gateway neu verbinden, also ist ihr Neustart die
Behebung" — ist damit **erledigt**. Der zweite Teil der Kette stimmt
nicht: das Gateway *müsste* neu verbinden, es *tut* es nicht.

**Nicht mehr beantwortbar: ob die Bridge um 07:12 von sich aus
mitgegangen ist.** Das `--force-recreate` um 07:39:59 hat neue Container
erzeugt und damit `gestartet` und `Neustarts` zurückgesetzt. Die Frage
bleibt offen und ist beim nächsten Vorfall mit Schritt 1 zu beantworten —
sie ist nicht mehr dringend, weil die Behebung ohnehin nicht dort liegt.

**Offen und beim Gerät** (und seit 07.11.2026 betrifft es den
**MQTT**-Reconnect, nicht Basic Station — siehe Korrektur oben): ob der
Reconnect am UG65
einstellbar ist. `ping_interval` und `read_timeout` der Bridge regeln,
wie schnell die **Bridge** eine tote Sitzung bemerkt und aufräumt; ob das
**Gateway** neu verbindet, entscheidet dessen eigene Implementierung.
Serverseitig gibt es **keinen** Schalter, der das Gateway zurückholt —
die Frage gehört an die UG65-Oberfläche. Der Mitlese-Befehl in Schritt 4
grenzt sie ein: klopft das Gerät gar nicht, ist es seine Seite.

**Was hier ausdrücklich nicht behauptet wird.** Dass der entfernte
Mosquitto-User (§10ab C4) mit dem Ausfall zu tun hatte, ist **nicht**
erwiesen; der Neustart allein erklärt ihn ebenso gut. Dass der
Caddy-Crashloop die Ursache war, ist **widerlegt** — er lief 06:59–07:04,
das Gateway meldete sich danach noch bis 07:11:45 und hat ihn überlebt.
Und ein einzelner Vorfall sagt nicht, ob das Gateway **immer** so
reagiert; die Regel ist deshalb eine Prüfung und keine Diagnose.

**Querverweise:** `docs/status/2026-11-04-gateway-reconnect.md` (Befund 2,
das Protokoll des Vorfalls), §10ab C4 (der Block, in dessen Rahmen es
passiert ist), §10ab C3 (der Caddy-Crashloop desselben Morgens),
§10a.2 (die UG65-Oberfläche), §5.76 in `CLAUDE.md` (Wirkung überwachen
statt Mechanik — Schritt 4 zählt Uplinks, nicht Verbindungen).


## 10az. Platte voll: alte Images aufräumen (durchgeführt 14.11.2026)

**Der Befund, 13.11.2026.** Bei der Vorarbeit zum Relais-Verlauf war die
Platte zu **94 %** voll — 4,5 GB frei von 75 GB, am nächsten Morgen 4,1
GB. Nicht aufgefallen ist es jemandem; gefunden wurde es beim Nachsehen
nach etwas anderem.

**Die Ursache sind die Deploy-Images, nicht die Messdaten:**

| | 13.11. vorher |
|---|---|
| Images gesamt | **206 Stück, 48,74 GB** |
| davon `heizung-api` | **121** |
| davon `heizung-web` | **121** |
| in Benutzung | **2** |
| Volumes (die Datenbanken) | 12,3 GB, darin `event_log` 11 GB |
| frei | **4,1 GB** |

Jeder Merge erzeugt ein Image-Paar — H-6 gibt jedem Commit seinen eigenen
Tag, und `build-images.yml` vergibt je Image **zwei** Tags (Quell- und
Merge-SHA, §5.4). Bei rund 200 MB marginal je Image kostet ein Merge
etwa **400 MB**. Mit 4,1 GB frei waren das noch **rund zehn Merges**.

**Was bei 100 % passiert:** Postgres nimmt keine Schreibvorgänge mehr an.
Dann gibt es keine Messwerte, keine Engine-Auswertung und keine
Relais-Bestätigungen — mitten in der Heizperiode.

### Das Ergebnis vom 14.11.2026, 07:30

| | vorher | nachher |
|---|---|---|
| Platte | 95 %, **4,1 GB** frei | **64 %, 27 GB** frei |
| Images | 206, 48,74 GB | **98, 24,83 GB** |
| `heizung-*`-Tags | 242 | **29** (auf 14 Image-IDs) |
| Container | alle Up | alle Up auf `develop-dd6408f` |
| Messwerte in 5 min | — | 50 von 50 Geräten |

**Gelöscht wurden 213 Tags**, die Sicherheitsprobe war leer, kein
Container hat etwas gemerkt.

**Die Erwartung lag zu hoch.** Vorhergesagt waren 35 bis 45 GB, geworden
sind es **27 GB**. Der Grund sind geteilte Schichten: `docker system df`
nennt die „reclaimable"-Größe, indem es gemeinsame Schichten mehrfach
zählt. Wer die Zahl als Vorhersage nimmt, rechnet zu gut — **die
einzige verlässliche Zahl ist `df` danach.**

### Die Befehle, in dieser Reihenfolge

**1. Vorher festhalten.**

```bash
df -h /
```

```bash
docker system df
```

**2. Probelauf: die Liste erzeugen und zählen.**

```bash
docker images --filter=reference='ghcr.io/rexei123/heizung-*' --format '{{.Repository}}:{{.Tag}}|{{.CreatedAt}}' | awk -F'|' -v g="$(date -d '7 days ago' +%F)" 'substr($2,1,10) < g {print $1}' | sort > /root/images-weg.txt; wc -l < /root/images-weg.txt
```

**3. Die Sicherheitsprobe — sie ist nicht optional.**

```bash
docker ps --format '{{.Image}}' | sort -u > /root/images-laufend.txt; grep -F -x -f /root/images-laufend.txt /root/images-weg.txt; echo "(leere Ausgabe = kein laufendes Image in der Liste)"
```

*Erwartet: leer.* Steht dort etwas, **nicht weitermachen** — dann ist die
Datumsgrenze falsch gerechnet oder ein Container läuft auf einem alten
Image.

**4. Was behalten wird, zum Ansehen.**

```bash
docker images --filter=reference='ghcr.io/rexei123/heizung-*' --format '{{.Repository}}:{{.Tag}}  {{.CreatedAt}}' | awk -v g="$(date -d '7 days ago' +%F)" '$2 >= g' | sort
```

**5. Löschen — genau diese Liste.**

```bash
xargs -r -n 20 -a /root/images-weg.txt docker rmi
```

**6. Nachher prüfen.**

```bash
df -h /
```

```bash
docker system df
```

```bash
docker compose -f /opt/heizung-sonnblick/infra/deploy/docker-compose.prod.yml ps
```

```bash
docker exec deploy-db-1 psql -U heizung -d heizung -c "SELECT count(*) AS messwerte_5min, count(DISTINCT device_id) AS geraete FROM sensor_reading WHERE time > now() - interval '5 minutes';"
```

Der letzte Befehl ist die eigentliche Prüfung (§5.76): `ps` sagt, dass
Container laufen, dieser sagt, dass **Daten ankommen**. Erwartet sind
rund 50 Messwerte von rund 50 Geräten.

### Warum kein `prune`

`docker image prune -a` räumt **alles** ab, was kein Container benutzt —
auch `caddy`, `redis`, `timescaledb`, die ChirpStack-Bilder. Die kommen
aus fremden Registries, und sie wiederzuholen braucht Netz zu einem
Zeitpunkt, den niemand wählt.

Und **kein `-f`**: ohne `-f` verweigert `docker rmi` jedes Image, das ein
Container benutzt, auch ein gestoppter. Diese Verweigerung ist die
zweite Sicherung hinter der Probe aus Schritt 3.

### Was den Rückfallweg betrifft

§10u rollt über `PIN_SHA` auf einen alten Image-Tag zurück. **Wer alte
Images löscht, löscht Rückfallziele.** Am 14.11. war `PIN_SHA` in der
`.env` **leer**, es war also keines angepinnt.

**Vor dem nächsten Aufräumen zu prüfen:**

```bash
grep '^PIN_SHA=' /opt/heizung-sonnblick/infra/deploy/.env
```

Steht dort ein Commit, muss dessen Image-Paar **aus der Liste heraus** —
auch wenn es älter als sieben Tage ist.

**Entschärft, aber nicht aufgehoben:** die Images liegen weiter im GHCR,
ein Rückfall zieht sie per `docker pull`. Das setzt Netz voraus, und ein
Rückfall ist genau der Moment, in dem das Netz vielleicht das Problem
ist. Deshalb sieben Tage lokal behalten und nicht nur den laufenden Tag.

### Was danach noch offen ist

**Es bleiben 23,88 GB „reclaimable" (96 % der Images).** Die 29
verbliebenen `heizung-*`-Tags liegen auf 14 Image-IDs, von denen **zwei**
laufen — eine engere Grenze als sieben Tage würde also noch einmal
ähnlich viel freigeben. Sieben Tage sind der Preis für den Rückfallweg;
dass dieselbe Menge in einer Woche wieder dasteht, ist genau der Grund
für die Automatisierung.

**`event_log` wächst mit rund 4,8 GB im Monat** (300 000 Zeilen am Tag
seit dem 02.10., als mit §5.23 alle Schichten anfingen, immer zu
schreiben). Die 27 GB sind damit in etwa fünf Monaten aufgebraucht, auch
ohne einen einzigen Merge. Eine Timescale-Verdichtung ist verfügbar
(`timescaledb.license = timescale`, 2.26.3) und steht als Vorschlag.

**Querverweise:** §10u (Rückfall über `PIN_SHA`), §5.4 (zwei Tags je
Image), §5.78 (`docker compose` ohne `-f`), §5.76 (Wirkung statt
Mechanik), `docs/status/2026-11-14-platte-images.md`.


## 10bb. ChirpStack startet in Schleife: das Plugin aus der gerenderten Konfiguration nehmen

**Fehlerbild.** `docker compose … ps chirpstack` zeigt `Restarting`, und
das Log endet auf:

```
Setting up ADR plugin file_path=/etc/chirpstack/adr-plugins/<datei>.js
Error: Get id function: JS error: Error converting from js 'undefined' into type 'function'
```

**Was dann steht:** alles. Keine Uplinks, keine Downlinks, kein
Regler-Eingriff — ChirpStack ist der einzige Weg zwischen Gateway und
Anwendung. Am 15.11.2026 waren das sieben Minuten (08:53–09:00).

**Warum der schnelle Weg über das Geräteprofil hier nicht geht:** die
Oberfläche ist während der Schleife nicht erreichbar. Deshalb steht in
§10av der Neustart (Schritt 2) **vor** der Zuweisung (Schritt 3).

### Die vier Befehle

Das Volume heißt `deploy_chirpstack_config_rendered` (Projektname
`deploy`), und ChirpStack mountet es **nur lesend**. Der Eingriff geht
deshalb über einen Wegwerf-Container.

**SSH (Server) — 1. Eintrag leeren, mit Sicherungskopie:**

```bash
docker run --rm -v deploy_chirpstack_config_rendered:/vol alpine:3.20 sh -c "cp /vol/chirpstack.toml /vol/chirpstack.toml.vor-notfix && sed -i '/adr-plugins/d' /vol/chirpstack.toml && grep -c '^[[:space:]]*adr_plugins' /vol/chirpstack.toml"
```

*Erwartet:* `0`.

**Kein Zeilenfenster zur Kontrolle** (`sed -n '36,46p'` o. ä.). Diese
Datei enthält das `[api]`-Geheimnis, und ein Fenster verschiebt sich,
sobald man eine Zeile löscht — genau dann, wenn man es benutzt (§5.89).

**SSH (Server) — 2. nur ChirpStack neu erstellen:**

```bash
docker compose -f /opt/heizung-sonnblick/infra/deploy/docker-compose.prod.yml up -d --force-recreate --no-deps chirpstack
```

`--no-deps` ist **nicht optional**: ohne es läuft `chirpstack-init`
mit, rendert die TOML neu und bringt den Eintrag sofort zurück. Und
Mosquitto bleibt unberührt — daran hängt das Gateway.

**SSH (Server) — 3. läuft er?**

```bash
docker compose -f /opt/heizung-sonnblick/infra/deploy/docker-compose.prod.yml ps chirpstack && docker logs deploy-chirpstack-1 --tail 15 2>&1 | grep -iE "starting|listening|error|adr"
```

*Erwartet:* `Up`, Startzeilen, **kein** `Setting up ADR plugin`.

**SSH (Server) — 4. Wirkung, nicht Mechanik (§5.76), nach drei Minuten:**

```bash
docker exec deploy-db-1 psql -U heizung -d heizung -c "SELECT count(*) AS messwerte, count(DISTINCT device_id) AS geraete, max(time) AT TIME ZONE 'Europe/Vienna' AS juengste FROM sensor_reading WHERE time > now() - interval '5 minutes';"
```

*Erwartet:* 40–55 Messwerte von ebenso vielen Geräten. **`Up` allein ist
kein Beleg** — der Dienst kann laufen und trotzdem nichts verarbeiten.

### Die Reparatur hält nicht von selbst

`deploy-pull.sh` ruft in Phase 3 bei **jedem** Timer-Lauf (alle fünf
Minuten) `docker compose up -d` über alle Dienste. `chirpstack-init` ist
ein einmaliger Sidecar mit `restart: "no"`; Compose startet ihn dabei
erneut, er rendert die TOML neu und bringt den Eintrag zurück.
`chirpstack` selbst wird nicht neu erstellt (unveränderte
Compose-Konfiguration) und läuft mit der Konfiguration weiter, die es beim
Start gelesen hat.

**Die Reparatur hält also in der Wirkung, während die Datei wieder falsch
ist.** Der nächste Neustart aus beliebigem Grund fährt wieder in die
Schleife. Der Eintrag gehört deshalb **im Repo** entfernt (das war #415)
— die Notreparatur kauft die Zeit dafür, nicht mehr.

**Wenn 108 stumm wird, ist die Antwort nicht das Plugin**, sondern ein
Stromstoß am Relais — die Regel samt Schwelle („öfter als einmal im
Monat") steht im Nachtrag vom 17.11. in §10av.

**Querverweise:** §10av (die Laufliste, aus der der Ausfall kam), §5.55
(54 grüne Tests in der falschen Umgebung), §5.89 (Konfiguration mit
Geheimnissen gezielt prüfen), §5.78 (`docker compose` ohne `-f`),
`docs/status/2026-11-15-adr-plugin-zurueckgezogen.md`.


## 10bc. Relais-Timer nachsetzen statt ablaufen lassen (Strategie `refresh`)

**Wofür.** Ein Relais wird nie dauerhaft EIN gesetzt — EIN geht
ausschließlich über den Timer `0x57`, und der läuft von selbst ab (S1).
Mit der Vorgabe `expire_and_resend` läuft er **30 Minuten**, danach geht
das Panel aus, meldet den Wechsel und wird neu gesetzt.

**Was das kostet, gemessen am 14./15.11.2026 an 108 und 109:** jede
EIN-Phase war 30 Minuten lang, keine einzige länger — in 41 Phasen. Die
Pause danach dauerte 10 bis 20 Minuten, und keine davon hat der Regler
gewollt: an der Rezeption war der Raum die ganze Zeit 2 bis 3 K zu kalt
und der Regler meldete jede Minute `regler: ein`. Der Einschaltanteil lag
damit bei **60 bis 67 Prozent**, und ein 1,5-kW-Panel liefert dann
effektiv 0,9 kW.

Mit `refresh` wird der Timer nachgesetzt, solange geheizt werden soll:
Laufzeit **900 s**, nachgesetzt alle **300 s**. Das Panel geht nicht mehr
zwischendurch aus.

**Die Freigabe hängt an einer Messung, nicht an einer Meinung.** T3.0 vom
01.11.2026 hat am Gerät ergeben, dass ein zweites `0x57` während eines
laufenden Timers den Timer **ersetzt** und „previous state" dabei AUS
bleibt (Bedeutung **(b)**, §10aw Schritt 4, AE-78 §4). Wäre es anders
ausgegangen, bliebe `refresh` gesperrt.

### Umschalten

**SSH (heizung-test, root)** — für 108:

```bash
docker exec deploy-api-1 curl -sS -X PATCH http://localhost:8000/api/v1/devices/109/relay/watchdog-strategy -H 'Content-Type: application/json' -d '{"strategie":"refresh"}'
```

*Erwartet:* `"strategie":"refresh"`, `"timer_sekunden":900`.

Für 109 Panel dasselbe mit `devices/110`. **Die Geräte-Ids sind 109 (=
Etikett „108") und 110 (= Etikett „109 Panel")** — die Etiketten tragen
die Hausnummern, die Ids nicht.

Der Aufruf braucht eine Admin-Anmeldung; ohne Cookie antwortet er 401.
Der Weg über die Oberfläche ist der kürzere, sobald die Geräteseite einen
Schalter dafür hat — heute hat sie keinen.

**Kein Downlink in diesem Aufruf.** Die Umschaltung wirkt beim nächsten
Durchlauf des Orchestrators, also innerhalb einer Minute.

### Wirkung prüfen, nicht Mechanik

Nach zwanzig Minuten, **SSH (Server)**:

```bash
docker logs deploy-celery_worker-1 --since 20m 2>&1 | grep -c "relais ein dev_eui=70b3d52ddd001f23"
```

*Erwartet:* **4**, also eines alle fünf Minuten — nicht 20 und nicht 0.
Bei 0 heizt die Zone gerade nicht (dann ist nichts nachzusetzen); bei
deutlich mehr als 4 greift der Abstand nicht, und das gehört gemeldet.

Und der eigentliche Nachweis, nach zwei Stunden:

```bash
docker exec deploy-db-1 psql -U heizung -d heizung -c "WITH rr AS (SELECT rr.device_id, d.label, rr.time, rr.relay_on, lead(rr.time) OVER (PARTITION BY rr.device_id ORDER BY rr.time) AS bis FROM relay_reading rr JOIN device d ON d.id = rr.device_id WHERE rr.time > now() - interval '2 hours' AND rr.relay_on IS NOT NULL) SELECT label, round(100.0 * sum(CASE WHEN relay_on THEN EXTRACT(EPOCH FROM (bis-time)) ELSE 0 END) / nullif(sum(EXTRACT(EPOCH FROM (bis-time))),0)) AS ein_proz FROM rr WHERE bis IS NOT NULL GROUP BY label ORDER BY label;"
```

*Erwartet:* der Einschaltanteil steigt über die 67 Prozent, die
`expire_and_resend` als Obergrenze hatte — bei durchgehendem Heizwunsch
Richtung 100.

### Funklast

Ein `0x57` sind 4 Byte Nutzlast, mit LoRaWAN-Rahmen 17 Byte auf Luft. Bei
RX2 (DR0, SF12, 125 kHz) kostet das **1,32 s**. Zwölf je Stunde sind
**15,8 s** je Relais, bei zwei Relais **31,7 s**. Das Band um
869,525 MHz ist dasjenige mit der höheren Erlaubnis; die Zahl ist in
jedem Fall unter einem Prozent. Ein Test nagelt die zwölf fest
(`test_die_funklast_je_stunde_bleibt_bei_zwoelf`) — ändert sich die Zahl,
ist das eine Entscheidung und keine Nebenwirkung.

### Verlorene Nachsetzung

Ein `0x57` wird unbestätigt gesendet, und das Gerät meldet keinen
Zustandswechsel — es war ja schon EIN. Der Wächter erfährt also **nicht**,
ob die Nachsetzung angekommen ist, und er muss es auch nicht: bei 900 s
Laufzeit und 300 s Abstand gehen **drei** Nachsetzungen hinaus, bevor der
Timer ablaufen könnte. Zwei dürfen verloren gehen. Gehen drei in Folge
verloren, geht das Panel aus, meldet es, und der normale Weg setzt es neu
— also derselbe Rückfall wie bei `expire_and_resend`, nur selten.

### Rückweg

```bash
docker exec deploy-api-1 curl -sS -X PATCH http://localhost:8000/api/v1/devices/109/relay/watchdog-strategy -H 'Content-Type: application/json' -d '{"strategie":"expire_and_resend"}'
```

Wirkt beim nächsten Durchlauf. Der laufende Timer läuft noch bis zu 15
Minuten weiter und wird dann nicht mehr nachgesetzt — es gibt also keinen
Moment ohne Schutz.

**Querverweise:** §10aw Schritt 4 (T3.0, die Messung, an der die Freigabe
hängt), AE-78 §4, §5.76 (Wirkung statt Mechanik), §0 S1 (nie dauerhaft
EIN), `docs/status/2026-11-15-relais-timer-nachsetzen.md`.


## 10bd. Einschaltdauer und Ist/Soll je Relais-Zone ansehen

> **Seit dem 17.11.2026 stehen diese Zahlen auch in der Oberfläche**, auf
> der Seite des Relais: Einschaltdauer, Einschaltanteil, Ist und Soll,
> Energie, eine Zeile je Tag, CSV, Fenster 24 h / 7 Tage / 30 Tage.
> **Für den Alltag ist das der Weg** — kein SSH, und die Tageszeilen sind
> in Ortszeit gebündelt.
>
> Das Werkzeug unten bleibt, und es rechnet **nicht** anders: beide lesen
> `services/relais_verlauf`, es gibt also nur eine Rechnung (§5.53). Es
> hat zwei Dinge, die die Ansicht nicht hat — **alle** Relais-Zonen in
> einem Durchlauf und die Auswertung „Stunden mit Heizwunsch" samt
> Schluss-Tabelle unten. Für die Panel-Frage ist es weiter das richtige
> Werkzeug.

**Wofür.** Die Frage „hält ein Panel die 23 Grad in der Rezeption". Sie
braucht zwei Zahlen **nebeneinander**: wie lange das Panel läuft, und wie
weit das Ist unter dem Soll bleibt.

**SSH (Server):**

```bash
docker exec deploy-api-1 python -m heizung.scripts.relais_auswertung --stunden 24
```

Weitere Formen: `--stunden 72`, oder `--seit "2026-11-16 10:00"` in
**Ortszeit**.

**PowerShell (lokal)**, mit der `srv`-Funktion aus §4:

```bash
srv 'docker exec deploy-api-1 python -m heizung.scripts.relais_auswertung --stunden 48'
```

**Es wird nichts gesendet und nichts geschrieben.**

### Wie die Ausgabe zu lesen ist

| Einschaltanteil in den Stunden mit Heizwunsch | Ist unter Soll? | Schluss |
|---|---|---|
| nahe 100 % | ja | **das Panel ist zu schwach** |
| nahe 100 % | nein | reicht |
| unter ~80 % | ja | **die Steuerung bremst noch** — Frage nicht reif |

Die dritte Zeile war die Lage am 14./15.11.2026: 60 bis 67 Prozent, weil
der Timer nach 30 Minuten ablief und die Mindestpause weitere zehn
Minuten hielt. **Eine Messung in diesem Zustand schreibt dem Gerät zu,
was in der Steuerung liegt.**

Nur Stunden mit Heizwunsch zählen. In einer warmen Stunde ist ein
niedriger Anteil richtig.

### Was die Zahlen nicht sagen

* **Auflösung zehn Minuten.** Das Relais meldet in diesem Takt; die
  Phasengrenzen liegen bis zu zehn Minuten neben der Wirklichkeit, die
  Dauern stimmen im Mittel.
* **Ein Strich ist keine Null.** Ein Fenster ohne Meldung erscheint als
  `—`. Eine 0 wäre eine Behauptung über ein Gerät, von dem wir nichts
  gehört haben.
* **Das Ist ist das Zonen-Aggregat**, einschließlich der Fühler auf „nur
  messen" — in Rezeption und Bar je ein Vicki (056 bzw. 027).

**Querverweise:** §10bc (Timer nachsetzen — die Änderung, deren Wirkung
hier gemessen wird), §10au (`funkqualitaet`, dasselbe Muster),
`docs/status/2026-11-15-relais-auswertung.md`,
`docs/status/2026-11-17-relais-verlauf.md` (die Ansicht, und warum die
Rechnung nur einmal existiert).


## 10be. Grenzen für die zwei Protokolle einrichten (Teil von C6, Mi 18.11.2026)

> **Diese Liste hängt an C6** — dem Wartungsschritt „apt-Updates und
> Reboot, mit dem Gateway in Reichweite", §10aw Block 3, verschoben auf
> **Mittwoch 18.11.2026**. Sie ist kein eigener Termin: die Schritte 1 und
> 2 gehören **vor** den Neustart, Schritt 3 **ist** der Neustart, und die
> Schritte 4 bis 6 kommen danach, wenn die Prüfliste von C6 grün ist.
>
> **Warum nicht nebenbei.** Was die Grenze wirksam macht, ist eine
> Neuerstellung von Containern, und ein Neustart des Docker-Dienstes
> startet **alle** Container neu. Beides gehört in das Fenster, in dem der
> Betreiber beim Gateway steht und den Vorher-Wert der Kachel
> **Funk-Empfang** notiert hat — C6 bringt diese Vorbereitung schon mit,
> ein separater Termin müsste sie wiederholen.
>
> **Freigabe des Betreibers, 16.11.2026:** einverstanden; Installation in
> C6 vor dem Neustart; für chirpstack **reicht die globale Vorgabe** aus
> der `daemon.json` — kein `logging:`-Block in der Compose-Datei.

**Einordnung in C6** (Zeiten aus §10aw Block 3):

| C6-Zeitpunkt | Schritt hier |
|---|---|
| vor T−10, noch ohne Eile | **1** Dateien einrichten, **2** `daemon.json` prüfen |
| T+7 (`reboot`) | **3** — der Dienst liest die Datei beim Start, nichts extra zu tun |
| nach T+21, Kachel wieder bei ~100 | **4** Acks wegsichern, **5** chirpstack neu erstellen, **6** nachsehen |

**Bricht C6 ab** — Gateway hängt, Prüfliste nicht grün —, dann enden die
Schritte hier bei Nummer 3. Die `logrotate`-Regel wirkt trotzdem (sie
braucht Docker nicht), und die Log-Grenze wartet auf den nächsten Anlass.
Nichts davon ist zeitkritisch: die Platte steht bei 66 %.

**Anlass.** Zwei Protokolle wuchsen ohne Grenze: `/var/log/heizung-deploy.log`
(94,7 MB seit dem 20.04.2026, keine logrotate-Regel) und das
Container-Protokoll von `deploy-chirpstack-1` (**79,3 MB/Tag**,
`LogConfig.Config` war `map[]`). Bei 25 GB frei ist die Platte in rund
**320 Tagen** voll — Folge: §10az, Postgres nimmt keine Schreibvorgänge mehr
an. Die Rechnung zu allen Zahlen steht in `infra/deploy/docker/README.md`.

**Die Falle, die diese Liste ernst nimmt.** §10av Schritt 6a liest
`tx_power_index` je Gerät aus dem letzten `LinkADRReq acknowledged` in
`docker logs deploy-chirpstack-1`. Dieser Wert steht in **keiner** Datenbank
von uns, und ADR protokolliert nur bei Änderung. Zwei Dinge folgen daraus:

1. Die Grenze muss groß sein — `max-size 100m`, `max-file 16` halten
   garantiert **1572 MB**, bei gemessenen 79,3 MB/Tag also **19,8 Tage**.
2. **Eine Neuerstellung des Containers legt ein leeres Protokoll an.** Das
   gilt mit und ohne Grenze. Schritt 4 unten sichert deshalb die Acks weg,
   *bevor* chirpstack neu erstellt wird. Wer das überspringt, hat Schritt 6a
   stumm — der Befehl läuft weiter durch und meldet nur weniger Geräte.

### Schritt 1 — Dateien einrichten (keine Nebenwirkung, vor dem Neustart)

Nach dem Merge liegen beide Dateien am Server im Checkout. Prüfen und
einrichten:

```bash
cd /opt/heizung-sonnblick && git log -1 --oneline
bash infra/deploy/install-log-limits.sh
```

*Erwartet:* vier Zeilen `[install-log-limits]`, darunter
„logrotate --debug: Regel ist lesbar." und der Hinweiskasten am Ende.

Das Skript kopiert nur. Es startet **nichts** neu, es erstellt **keinen**
Container neu, und es ruft weder `docker` noch `systemctl` auf — das ist in
`backend/tests/test_log_limits.py` mit Attrappen geprüft, nicht nur
beabsichtigt. Liegt am Server schon eine `/etc/docker/daemon.json` mit
anderem Inhalt, bricht es ab und zeigt den Unterschied, statt sie zu
überschreiben.

**Ab hier wirkt die logrotate-Regel von selbst**, mit dem nächsten
`logrotate.timer` (täglich 00:00). Dafür ist kein weiterer Schritt nötig.
Die erste Rotation nimmt die heutigen 94,7 MB als Generation 1 mit; sie
fällt nach acht Wochen heraus.

### Schritt 2 — die daemon.json prüfen, bevor der Dienst sie liest

**Eine fehlerhafte `/etc/docker/daemon.json` hindert `dockerd` am Starten**,
und gemerkt wird das erst beim nächsten Neustart — also zum schlechtesten
Zeitpunkt.

```bash
dockerd --validate --config-file=/etc/docker/daemon.json
```

*Erwartet:* `configuration OK`. Meldet es etwas anderes: Datei entfernen
(`rm /etc/docker/daemon.json`) und melden. Ohne die Datei ist alles wie
vorher.

### Schritt 3 — der Neustart aus C6 liest die Datei (kein eigener Handgriff)

Die Vorgabe wird beim **Start** des Dienstes gelesen. Ein
`systemctl reload docker` ist dafür nicht verlässlich — die per SIGHUP
übernommene Optionsliste ist eng und versionsabhängig.

> **`systemctl restart docker` nicht von Hand.** Das startet **alle**
> Container neu, Mosquitto eingeschlossen — also genau den Griff, den C6
> vorbereitet (Betreiber beim Gateway, Vorher-Wert notiert, Stromlos-Plan
> in der Hand). Der `reboot` in C6 bei T+7 erledigt es ohnehin; ein
> zusätzlicher Docker-Neustart wäre eine zweite Gateway-Gefahr für
> dieselbe Wirkung.

Nach dem Neustart, als Teil der C6-Prüfliste bei T+10:

```bash
docker info --format '{{.LoggingDriver}}'
```

*Erwartet:* `json-file`. Die Vorgaben selbst (`max-size`, `max-file`,
`compress`) zeigt `docker info` nicht — sie werden in Schritt 6 je Container
geprüft, und dort zählen sie auch.

**Was der Neustart NICHT tut:** er erstellt keine Container neu. Ein neu
**gestarteter** Container behält seine alte Log-Vorgabe. Die Grenze greift
erst mit Schritt 5.

### Schritt 4 — vor einer Neuerstellung von chirpstack: die Acks wegsichern

**Pflicht, und zwar vor Schritt 5.** Erst ab hier, also nach T+21 mit
grüner Kachel — vorher ist die Lage nicht ruhig genug, um sie noch
anzufassen.

```bash
docker logs deploy-chirpstack-1 2>&1 | grep "LinkADRReq acknowledged" \
  > /var/log/heizung-adr-acks-$(date +%F).log
wc -l /var/log/heizung-adr-acks-$(date +%F).log
```

*Erwartet:* mindestens **183** Zeilen (Stand 16.11.2026, 05:45 UTC — das
Protokoll läuft seit der Notreparatur §10bb vom 15.11., 07:59 UTC). Weniger
heißt: der Container wurde seither neu erstellt, und die Vorgeschichte ist
schon weg.

Die Datei fällt unter die neue logrotate-Regel **nicht** (die gilt nur für
`heizung-deploy.log`) und bleibt liegen, bis jemand sie wegräumt. Das ist
hier gewollt: sie ist der einzige Beleg für die Leistungsstufen vor der
Neuerstellung.

### Schritt 5 — chirpstack neu erstellen (nach grüner C6-Prüfliste)

`-f` ist nicht optional (§5.78).

```bash
cd /opt/heizung-sonnblick/infra/deploy
docker compose -f docker-compose.prod.yml up -d --force-recreate chirpstack
```

**Eine Zeile, und zwar diese.** chirpstack schreibt **79,3 MB/Tag** —
96 % des ganzen Problems. Danach hat der Dienst, der die Platte füllt,
seinen Deckel, und das Fenster für §10av Schritt 6a steht bei 19,8 Tagen.

Nach der Neuerstellung meldet sich chirpstack neu bei Mosquitto an. Die
Kachel **Funk-Empfang** noch einmal ansehen (zehn Minuten), bevor der
Termin als beendet gilt — es ist derselbe Datenpfad, nur ein anderes
Glied.

**Was ausdrücklich NICHT in dieser Liste steht, und warum:**

| Dienst | Rate | Entscheidung |
|---|---|---|
| `mosquitto` | 1,74 MB/Tag | **nicht jetzt.** Jede Neuerstellung ist eine eigene Gateway-Gefahr (§10ay; am 04.11. hing das UG65 nach einem Mosquitto-Neustart). Bei dieser Rate dauert es **drei Jahre** bis zur ersten Rotation — der Deckel ist dort kein Gewinn, der eine zweite Gefahr im selben Termin wert wäre |
| `chirpstack-gateway-bridge` | 0,0003 MB/Tag | **nicht jetzt**, gleicher Datenpfad, 7 KB in 27 Tagen |
| `caddy`, `db`, `redis`, `chirpstack-postgres` | zusammen 1,4 MB/Tag | **nicht jetzt.** Vier Neuerstellungen für zusammen 0,5 GB im Jahr; sie bekommen die Vorgabe, wenn sie das nächste Mal aus einem anderen Grund neu erstellt werden |
| `api`, `web`, `celery_worker`, `celery_beat` | selbstbegrenzend | **nicht nötig.** H-6 gibt jedem Commit einen eigenen Image-Tag, **jeder Merge** erstellt diese vier neu — sie bekommen die Vorgabe beim nächsten Merge von selbst |

Wer die sechs Infrastruktur-Container doch im selben Termin erledigen
will: dieselbe Zeile mit `caddy db redis chirpstack-postgres`, dann
`mosquitto chirpstack-gateway-bridge` **zuletzt** und danach §10ay — in
dieser Reihenfolge, damit der riskanteste Griff auf einen bereits
verifizierten Stand trifft.

### Schritt 6 — nachsehen, dass die Grenze steht

```bash
for c in $(docker ps --format '{{.Names}}'); do
  printf '%-34s %s\n' "$c" "$(docker inspect "$c" --format '{{.HostConfig.LogConfig.Config}}')"
done
```

*Erwartet:* `map[compress:true max-file:16 max-size:100m]` bei
`deploy-chirpstack-1`. Bei den übrigen zehn steht weiter `map[]`, und das
ist nach Schritt 5 **richtig so** — sie wurden nicht neu erstellt.

`map[]` **bei chirpstack** heißt dagegen: die Neuerstellung hat nicht
gegriffen, oder der Dienst hatte die Datei noch nicht gelesen (Schritt 3
— dann fehlt der Neustart, und `docker info --format '{{.LoggingDriver}}'`
hilft nicht weiter, weil es die Opts nicht zeigt).

Und die Gegenprobe, dass Schritt 6a aus §10av weiter antwortet:

```bash
docker logs deploy-chirpstack-1 2>&1 | grep -c "LinkADRReq acknowledged"
```

*Erwartet direkt nach der Neuerstellung:* **0 bis wenige** — das Protokoll
ist neu. Der Vorher-Stand steht in der Datei aus Schritt 4. Nach rund einem
Tag sind es wieder etwa 200, nach 14 Tagen deckt das Fenster alle Geräte ab.

### Was offen bleibt

**Das Protokoll bleibt die Quelle für §10av Schritt 6a, und das ist eine
Entscheidung, kein Versehen.** Der Weg, `tx_power_index` in unsere
Datenbank zu holen, ist gebaut und am 16.11.2026 **geparkt** worden
(PR #423, Entwurf): er liest ein internes, undokumentiertes Feld der
ChirpStack-Geräte­sitzung über eine eigene DB-Rolle und bricht potentiell
mit jedem ChirpStack-Update — gemessen am Nutzen zu viel, weil für die
48-Stunden-Kontrolle der **Paketverlust** (§10av Schritt 6b) die
eigentliche Wirkungsmessung ist und eine einmalige Momentaufnahme der
Sendestufen genügt.

Daraus folgt für diese Liste: **die Grenze hier ist die Zusicherung, von
der Schritt 6a abhängt.** Sie darf nicht kleiner werden, ohne dass die
Rechnung in `infra/deploy/docker/README.md` neu aufgemacht wird —
`backend/tests/test_log_limits.py` hält sie fest.

Die zweite Grenze bleibt ebenfalls: eine Neuerstellung des Containers
legt ein leeres Protokoll an. Wer chirpstack neu erstellt, sichert vorher
die Acks (Schritt 4).

**Querverweise:** §10aw Block 3 (C6 — der Termin, an dem diese Liste
hängt), §10av (Schritt 6a, die Quelle, die hier geschützt wird), §10ay
(nach Mosquitto, Caddy oder Bridge: Gateway prüfen), §10az (Platte voll —
was bei 100 % passiert), §10bb (Notreparatur vom 15.11., seit der das
chirpstack-Protokoll läuft), §5.78 (`docker compose` ohne `-f`),
`infra/deploy/docker/README.md` (die Rechnung),
`docs/status/2026-11-16-log-grenzen.md`.


## 10bh. `event_log` verdichten (Sicherung zuerst)

**Wofür.** `event_log` wächst um rund **4,8 GB im Monat** (gemessen
14.11.2026). Am 13.11. war die Platte zu 94 % belegt, und gefunden wurde
das beim Nachsehen nach etwas anderem. Bei 100 % nimmt Postgres keine
Schreibvorgänge mehr an — keine Messwerte, keine Engine-Auswertung, keine
Relais-Bestätigungen.

**Verdichten, nicht löschen.** TimescaleDB legt alte Chunks spaltenweise
ab. **Keine Zeile geht verloren**, Abfragen lesen weiter. Alte Zeilen
wegzuwerfen wäre der andere Weg und ein S3-Verstoß: der Engine-Trace ist
das Protokoll jeder Sollwert-Entscheidung, und ein Protokoll mit Löchern
beantwortet „warum war das Zimmer kalt" nicht mehr.

**Was es bringt.** In der Vorprüfung vom 27.11.2026 (eigene Datenbank,
dasselbe Image, 6 Mio. Zeilen in der Form des Betriebs): **148 MB je
Chunk vorher, 2,6 MB nachher — Faktor 57**. Das ist eine Messung an
nachgebauten Daten; der Trockenlauf unten nennt den Faktor, den **diese**
Datenbank erreicht hat, sobald der erste echte Lauf gelaufen ist.

**Dieser Befehl läuft nicht von selbst** — er tut nur, was dasteht, und
nur, wenn jemand ihn tippt. **Daneben gibt es seit dem 01.12.2026 eine
Policy** (§10bm, Migration `0043`): sie nimmt die Chunks, die neu jenseits
der Grenze landen, einmal täglich um 03:00. Dieser Abschnitt bleibt der Weg
für den Rückstand, für den Rückweg und für jeden Fall, in dem jetzt Platz
gebraucht wird.

### Schritt 1 — nachsehen, ohne etwas zu ändern

**SSH (Server, root):**

```
docker exec deploy-api-1 python -m heizung.scripts.event_log_verdichten
```

Der Trockenlauf ist der Standard — **ohne** `--ausfuehren` wird nichts
angefasst. Er nennt: Anzahl der Chunks jenseits der Grenze, wie viele
davon schon verdichtet sind, den Platz der offenen und den bisher
erreichten Faktor.

Steht dort „Nichts zu tun", ist der Schritt fertig.

### Schritt 2 — Sicherung

Die Verdichtung schreibt die Chunks neu. Vorher gehört eine Sicherung
dazu — nicht weil der Vorgang als unsicher gilt, sondern weil er die
Tabelle anfasst, in der das Protokoll der Steuerung steht.

**SSH (Server, root):**

**Derselbe Befehl wie in §10ab** (Secrets-Rotation, Schritt 0.2) — zwei
Formen derselben Sicherung wären zwei Wahrheiten darüber, was „gesichert"
heißt:

```bash
/opt/heizung-sonnblick/infra/deploy/backup.sh && ls -lt /var/backups/heizung | head -3
```

**Prüfung:** die jüngste Datei muss von heute sein und größer als 0 Byte.
Ist sie es nicht, **hier abbrechen** und §10l (Dead-Man-Checks)
nachgehen — nicht verdichten.

### Schritt 3 — der echte Lauf

**SSH (Server, root):**

```
docker exec deploy-api-1 python -m heizung.scripts.event_log_verdichten --ausfuehren
```

Das Werkzeug verdichtet Chunk für Chunk und schreibt je Chunk die Größe
vorher und nachher. Jeder Chunk ist eine eigene Transaktion: bricht einer
ab, bleiben die vorherigen verdichtet, und ein zweiter Aufruf macht
weiter.

**Prüfung** — der Platz und die Zeilen:

```
df -h / | tail -1
docker exec deploy-db-1 psql -U heizung -d heizung -c "SELECT count(*) FROM event_log;"
```

Die Zeilenzahl muss **dieselbe** sein wie vorher. Sie ist die eigentliche
Abnahme: Verdichten ohne Verlust.

Und die Oberfläche: eine Zimmer-Detailseite öffnen, Reiter
**Entscheidung** — der Engine-Trace muss die Einträge der vergangenen
Tage weiter zeigen.

### Schritt 4 — der Rückweg

Wenn etwas nicht stimmt:

```
docker exec deploy-api-1 python -m heizung.scripts.event_log_verdichten --zuruecknehmen
```

**Der Rückweg braucht den Platz zurück.** Ausgepackt belegt die Tabelle
wieder ihre volle Größe; vorher `df -h /` ansehen. Genau deshalb gehört
dieser Schritt in ein Fenster, in dem jemand am Rechner sitzt.

### Was dieser Handgriff nicht löst

**Er wiederholte sich nicht von selbst — bis zum 01.12.2026.** Nach dem
Lauf wächst `event_log` weiter, und in einigen Wochen stehen neue Chunks
jenseits der Grenze. Hier stand, die dauerhafte Antwort wäre eine
Verdichtungs-Policy und „eine eigene Entscheidung und ein eigener PR".
Die Entscheidung ist gefallen: Migration `0043` legt sie an, **§10bm**
beschreibt sie. Was dieser Handgriff weiter löst, ist der Rückstand und
der Rückweg — beides kann eine Policy nicht.

**Ein gelöschtes Zimmer nimmt seinen Trace trotzdem mit.** Verdichtung
schützt ihn nicht; die Vorprüfung vom 27.11.2026 hat gezeigt, dass
`ON DELETE CASCADE` auch durch verdichtete Chunks durchläuft. Seit dem
27.11.2026 hält eine Audit-Zeile (`ROOM_DELETED`) fest, wie viele Zeilen
je Tabelle dabei verloren gehen. Ob ein Zimmer mit Trace überhaupt
löschbar bleiben soll, ist offen.

## 10bg. Festgenagelte Images bewusst nachziehen (quartalsweise)

**Wofür.** Die fremden Images in `docker-compose.prod.yml` hängen seit
16.11.2026 an Tag **plus** Digest. Das macht den Stand
wiederherstellbar — und es friert ihn ein. Ohne diesen Abschnitt ist der
eingefrorene Stand in einem Jahr kein Entschluss mehr, sondern ein
Versehen, das niemandem auffällt.

**Anlass, zwei:**

1. **Einmal je Quartal** — Januar, April, Juli, Oktober, im
   Wartungstermin.
2. **Ein CVE, der zählt**: eine Lücke in `postgres`, `caddy`, `redis`,
   `mosquitto` oder `chirpstack`, die aus dem Netz erreichbar ist. Dann
   nicht auf das Quartal warten.

**Was dieser Handgriff kostet, und warum er nicht ins Merge-Fenster
gehört.** Ein Merge dieser Datei ändert die Zeilen von `db`, `redis`,
`mosquitto`, `chirpstack-postgres`, `chirpstack`,
`chirpstack-gateway-bridge`, `caddy` und den zwei Init-Behältern. Der
Timer zieht `origin/develop` alle fünf Minuten und ruft
`docker compose up -d` — **jeder Dienst mit geänderter Zeile wird
innerhalb von fünf Minuten neu erstellt**, auch `mosquitto` und die
Bridge. Das ist der Weg, auf dem am 04.11. das Gateway abgerissen ist
(§10ay). Dieser PR gehört deshalb in einen Wartungstermin mit dem
Betreiber **am Gateway**, nicht in das Fenster 10–12.

### Schritt 1 — ablesen, was gerade läuft

**SSH (Server):**

```bash
for i in timescale/timescaledb:latest-pg16 redis:7-alpine eclipse-mosquitto:2 postgres:16-alpine alpine:3.20 chirpstack/chirpstack-gateway-bridge:4 chirpstack/chirpstack:4 caddy:2-alpine; do printf '%s\n  ' "$i"; docker image inspect "$i" --format '{{index .RepoDigests 0}}  {{index .Config.Labels "org.opencontainers.image.version"}}'; done
```

*Erwartet:* je Zeile ein `name@sha256:…` und, wo das Image ein Label
trägt, die Klartext-Version.

> **Achtung, der Digest-Typ.** Der Server läuft mit dem
> containerd-Image-Store (`docker info` → `Storage Driver: overlayfs`,
> `driver-type: io.containerd.snapshotter.v1`). Dort ist `.Id`
> **derselbe Wert** wie `.RepoDigests` — nämlich der Manifest-Digest.
> Auf einem Host mit `overlay2` ist `.Id` dagegen der Config-Digest und
> **nicht ziehbar**. Deshalb immer `.RepoDigests` lesen, nie `.Id`,
> auch wenn beide gleich aussehen (§5.91).

Die Klartext-Version steht nicht in jedem Image. Wo das Label fehlt,
kommt sie aus dem laufenden Dienst:

```bash
docker exec deploy-db-1 psql -U heizung -d heizung -tAc "SELECT 'postgres '||current_setting('server_version')||', timescaledb '||extversion FROM pg_extension WHERE extname='timescaledb';"
docker exec deploy-redis-1 redis-server --version
docker logs deploy-mosquitto-1 2>&1 | grep -oiE 'mosquitto version [0-9.]+' | head -1
docker exec deploy-caddy-1 caddy version
docker exec deploy-chirpstack-1 chirpstack --version
```

**Die Bridge nennt ihre Version nicht.** `chirpstack-gateway-bridge`
protokolliert beim Start `version=` leer und kennt kein
`--version`-Flag. Ihre Version steht nur im Image-Label
(`org.opencontainers.image.version`), aus Schritt 1.

### Schritt 2 — entscheiden, nicht nur nachziehen

Für jedes Image die Frage: **gibt es einen Grund?** Ein neuer
Patch-Stand ist kein Grund. Gründe sind ein CVE, ein Fehler, den wir
haben, oder eine Funktion, die wir brauchen.

**Was ausdrücklich nicht nachgezogen wird, ohne eigenen Plan:**

| Image | warum nicht nebenbei |
|---|---|
| `chirpstack/chirpstack:4` | 4.18 kann das ADR-Plugin-Format geändert haben (§10bb, der Ausfall vom 15.11.). Eigener PR, eigener Termin. |
| `timescale/timescaledb:latest-pg16` | ein Hauptversionssprung von PostgreSQL braucht `pg_upgrade`, nicht einen neuen Digest. Prüfen, dass `pg16` im Tag bleibt. |
| `eclipse-mosquitto:2` | jede Neuerstellung ist eine Gateway-Gefahr (§10ay). |

### Schritt 3 — den PR bauen

Je geänderte Zeile **beides** anfassen: den Digest und die
Kommentarzeile mit der Klartext-Version darüber. Der Test
`backend/tests/test_infrastruktur_images_festgenagelt.py` fällt, wenn der
Kommentar fehlt oder der Digest die Form verliert — er prüft die **Form**,
nicht die Werte, und kann einen falschen Digest deshalb nicht erkennen.

Das Datum in der Kommentarzeile mitführen: `(festgenagelt TT.MM.JJJJ, …)`.
Daran sieht man beim nächsten Quartal, was alt ist.

### Schritt 4 — ausrollen, im Wartungstermin

1. Betreiber **am Gateway**, Vorher-Wert der Kachel Funk-Empfang
   ablesen **und Screenshot**.
2. PR mergen. Der Timer erstellt die betroffenen Dienste innerhalb von
   fünf Minuten neu.
3. **Prüfliste §10ay** abarbeiten — Gateway, Bridge, Mosquitto, dann
   zehn Minuten die Kachel ansehen.
4. Messwerte, der eigentliche Nachweis:

```bash
docker exec deploy-db-1 psql -U heizung -d heizung -c "SELECT count(*) AS messwerte, count(DISTINCT device_id) AS geraete, max(time) AT TIME ZONE 'Europe/Vienna' AS juengste FROM sensor_reading WHERE time > now() - interval '5 minutes';"
```

*Erwartet:* 40–55 Messwerte von ebenso vielen Geräten, jüngste unter zwei
Minuten alt.

**STOPP, wenn** ein Dienst nicht hochkommt: der Rückweg ist der Digest,
der vorher dort stand — er steht in der Vorgängerversion der Datei im
`git log`, und das Image liegt noch lokal. `git revert` des Merges, der
Timer stellt innerhalb von fünf Minuten zurück. **Das ist der Grund für
diesen ganzen Abschnitt:** ohne Digest wäre der Rückweg „irgendetwas
unter dem Tag", mit Digest ist er eindeutig.

**Querverweise:** §10ay (Prüfliste nach einer Neuerstellung, 04.11.),
§10bb (ChirpStack 4.17 und das Plugin — warum ein Sprung auf 4.18 kein
Nebenbei ist), §10be (die Log-Grenzen, die beim Neuerstellen mitkommen),
H-6 und `test_deploy_pull_pinning.py` (unsere eigenen Images, je Commit),
§5.91 (`.Id` ist nicht immer der Manifest-Digest),
`docs/status/2026-11-16-image-digests.md`.
## 10bk. Ein Zimmer löschen, das Verlaufsdaten hat

> **Der Endpunkt weist das seit dem 27.11.2026 ab**, mit 409 und
> `ROOM_HAS_HISTORY`. Das ist Absicht und keine Störung: am Zimmer hängen
> der Engine-Trace, die Belegungen und die Übersteuerungen, und ein
> `DELETE` nimmt sie mit — lautlos, für alle vergangenen Tage.
>
> **Die Meldung nennt die Zahlen.** Steht dort „12 Verlaufszeilen der
> Steuerung", ist die Entscheidung leicht. Steht dort „14 212", ist sie
> es nicht, und genau deshalb stehen sie da.

**Wann dieser Handgriff richtig ist:** ein Zimmer wurde versehentlich
angelegt, hat ein paar Stunden mitgelaufen und soll weg. **Wann er falsch
ist:** ein Zimmer, das umgebaut, umbenannt oder zusammengelegt wird — dann
bleibt das Zimmer und seine Zuordnung ändert sich. Ein gelöschter Verlauf
kommt nicht zurück.

### 0. Zuerst sichern

```bash
cd /opt/heizung-sonnblick && bash infra/deploy/backup.sh
```

**Ohne diesen Schritt nicht weiter.** Das ist derselbe Boden wie bei der
Verdichtung (§10bh Schritt 0) und aus demselben Grund: der einzige
Rückweg aus diesem Handgriff ist die Sicherung.

### 1. Nachsehen, was daran hängt

Die Zimmer-Kennung steht in der URL der Zimmer-Detailseite. Dann:

```bash
docker exec deploy-db-1 psql -U heizung -d heizung -c "SELECT (SELECT number FROM room WHERE id = 42) AS zimmer, (SELECT count(*) FROM event_log WHERE room_id = 42) AS verlaufszeilen, (SELECT count(*) FROM occupancy WHERE room_id = 42) AS belegungen, (SELECT count(*) FROM manual_override WHERE room_id = 42) AS uebersteuerungen;"
```

**Die `42` steht in diesem Befehl viermal** und muss viermal ersetzt
werden. Das ist bewusst keine Variable: ein `$ZIMMER`, das in einer
Zeile falsch gesetzt ist, löscht ein anderes Zimmer als das gemeinte.

*Erwartet:* dieselben Zahlen, die die Oberfläche in der Fehlermeldung
genannt hat. Weichen sie ab, ist die Kennung falsch — **nicht
weitermachen**.

### 2. Die Belegungen sichern, falls es welche gibt

Belegungen sind Abrechnungsgrundlage. Steht in Schritt 1 eine Zahl
größer null, gehört sie vorher aus dem Haus:

```bash
docker exec deploy-db-1 psql -U heizung -d heizung -c "\copy (SELECT * FROM occupancy WHERE room_id = 42) TO STDOUT WITH CSV HEADER" > /root/belegungen-zimmer-42.csv && wc -l /root/belegungen-zimmer-42.csv
```

*Erwartet:* Zeilenzahl = Belegungen + 1 (Kopfzeile).

### 3. Den Verlauf löschen

```bash
docker exec deploy-db-1 psql -U heizung -d heizung -c "BEGIN; DELETE FROM manual_override WHERE room_id = 42; DELETE FROM occupancy WHERE room_id = 42; DELETE FROM event_log WHERE room_id = 42; COMMIT;"
```

**In einer Transaktion**, damit nicht die Hälfte verschwindet, wenn die
Verbindung abbricht. Die Reihenfolge ist die der Abhängigkeiten: der
Trace verweist auf Übersteuerungen, nicht umgekehrt.

**`event_log` ist eine Hypertable.** Ein `DELETE` darauf läuft über die
Chunks und kann bei vielen Zeilen Minuten dauern. Er läuft auch durch
**verdichtete** Chunks (gemessen am 27.11.2026) — die Verdichtung
schützt den Trace nicht, sie macht ihn nur kleiner.

### 4. Jetzt das Zimmer löschen

In der Oberfläche, auf der Zimmer-Detailseite. Der Endpunkt lässt es nun
zu, und er schreibt dabei die Audit-Zeile `ROOM_DELETED` mit den
Zeilenzahlen der **Einrichtung**, die mitgeht (Zonen, Regelsätze,
Tagesplan-Fenster).

**Bleibt es bei 409**, hat Schritt 3 nicht alles erfasst. Dann Schritt 1
erneut: die Meldung nennt, welche der drei Tabellen noch Zeilen hat.

### 5. Prüfung

```bash
docker exec deploy-db-1 psql -U heizung -d heizung -c "SELECT count(*) AS zimmer_noch_da FROM room WHERE id = 42;"
```

*Erwartet:* **0**. Und die Audit-Zeile:

```bash
docker exec deploy-db-1 psql -U heizung -d heizung -c "SELECT (ts AT TIME ZONE 'Europe/Vienna')::timestamp(0) AS zeit, old_value FROM business_audit WHERE action = 'ROOM_DELETED' ORDER BY ts DESC LIMIT 1;"
```

Sie überlebt das Zimmer — `business_audit` hängt nicht an `room`.

### Rückweg

**Es gibt keinen, außer der Sicherung aus Schritt 0.** Deshalb steht sie
an Position null und nicht weiter unten. Ein zurückgespielter Dump setzt
die ganze Datenbank auf den Stand vor dem Handgriff zurück, also auch
alles, was seither geschrieben wurde — bei einer Steuerung, die jede
Minute schreibt, ist das kein kleiner Schritt. §10ab nennt das Verfahren.

**Querverweise:** §10bh (`event_log` verdichten — dieselbe Tabelle,
anderes Ziel), §10ab (Sicherung und Rückspielen),
`docs/status/2026-11-27-zimmer-loeschen-sperren.md` (warum die Sperre im
Endpunkt sitzt und nicht als `ON DELETE RESTRICT` im Schema), §0 S3
(Auditierbarkeit), AE-77 (additive Migrationen).

## 10bi. Ein Wartungsfenster: Docker-Update, Tailscale stilllegen, `event_log` verdichten

**Was das ist.** Die Laufliste **eines** Termins, in der Reihenfolge, in
der sie abgearbeitet wird. Drei Handgriffe, die bisher einzeln notiert
waren und jeder für sich einen Container-Neustart oder einen Zugangsweg
berühren. Zusammen in einem Fenster, weil der teure Teil nicht der
Handgriff ist, sondern die **Gateway-Prüfung danach** — und die gilt für
alle drei zugleich.

**Port 1883 ist nicht enthalten.** Hier stand, die Sperre von außen
brauche die externe IT (#385) — das gilt seit dem 01.12.2026 nicht mehr:
sie geht auf dieser Maschine, in der Kette `DOCKER-USER`, und steht in
**§10bn**. In diesem Termin wird daran trotzdem nichts gedreht: eine
Änderung am Datenweg des Gateways gehört nicht in einen Termin, in dem
schon drei andere Handgriffe laufen (§5.1).

> **Zu den Befehlen, die auch anderswo stehen.** Diese Liste wiederholt
> Befehle aus §10ay (Gateway-Prüfung), §10ab (Sicherung), §10aw Block 2
> (Tailscale) und §10bh (Verdichtung). Das ist eine bewusste Doppelung:
> eine Laufliste, die bei jedem Schritt „siehe §10ay" sagt, ist um 10 Uhr
> mit einem Gateway in der Hand nicht benutzbar. **Der Preis ist, dass
> eine Änderung dort auch hier nachzuziehen ist** — jeder Schritt nennt
> deshalb seine Quelle.

**Dauer:** rund 90 Minuten, davon 40 Minuten Warten. Fenster werktags
10–12 Uhr (§0.3 Merge-Fenster, dieselbe Begründung: die Zimmer sind am
leersten, und es bleibt ein Arbeitstag für einen Fix).

**Wer dabei sein muss:** jemand am Rechner **und** jemand, der im Notfall
an das UG65 kommt (Schritt 1d).

---

### Schritt 0 — Vorbereitung. Ohne diese fünf Antworten fängt der Termin nicht an

**0a. Läuft ein Montage- oder Eingangstest?** (§0.3, Pflicht-Frage)

```bash
docker exec deploy-redis-1 redis-cli --scan --pattern 'deploy:lock*'
```

*ERWARTET:* leer. *STOPP, wenn* ein Schlüssel steht → der Termin wird
verschoben; ein Eingangstest stirbt beim Container-Neustart mitten in der
Bestätigungskette (§0.3, S4).

**0b. Ist der Notzugang geprüft?** Das ist die harte Vorbedingung für
Schritt 2: **Tailscale war der zweite Weg auf diese Maschine.** Wer ihn
zumacht, braucht den dritten vorher in der Hand.

* Hetzner-Konsole erreichbar (`https://console.hetzner.cloud` → Projekt →
  Server → **Console**), und
* das **Root-Passwort** liegt im Passwortspeicher.

```bash
passwd -S root
systemctl is-enabled getty@tty1
```

*ERWARTET:* `root P …` (Passwort gesetzt) und `enabled`. *STOPP, wenn*
eines fehlt → **Schritt 2 entfällt**, Schritt 1 und 3 laufen trotzdem.
Die technische Seite allein genügt nicht: ohne das Passwort im Speicher
ist die Konsole im Notfall wertlos.

**0c. Die Sicherung.** Derselbe Befehl wie §10ab Schritt 0.2:

```bash
/opt/heizung-sonnblick/infra/deploy/backup.sh && ls -lt /var/backups/heizung | head -3
```

*ERWARTET:* die jüngste Datei ist von heute und größer als 0 Byte.
*STOPP, wenn* nicht → §10l (Dead-Man-Checks) nachgehen, **nicht**
weitermachen. Schritt 3 schreibt die Chunks von `event_log` neu.

**0d. Der Ausgangsstand, gegen den später verglichen wird.**

```bash
date -u +%Y-%m-%dT%H:%M:%SZ
docker compose -f /opt/heizung-sonnblick/infra/deploy/docker-compose.prod.yml ps --format '{{.Service}}={{.Status}}'
docker exec deploy-db-1 psql -U heizung -d heizung -t -A -c "SELECT count(*), count(DISTINCT device_id), max(time) FROM sensor_reading WHERE time > now() - interval '10 minutes';"
df -h / | tail -1
ufw status numbered
```

*ERWARTET:* elf Dienste `Up`; zweistellige Gerätezahl; die Platte unter
der Warnschwelle. **Diese Ausgabe aufschreiben** — sie ist der Vergleich
für jede Prüfung danach (§5.0a).

**0e. Den Deploy-Timer anhalten — und nach jedem Neustart erneut.**

```bash
systemctl stop heizung-deploy-pull.timer && systemctl is-active heizung-deploy-pull.timer
```

*ERWARTET:* `inactive`.

**Warum.** Der Timer zieht alle fünf Minuten `origin/develop` und ruft
danach `docker compose up -d`. Feuert er mitten im Termin, steht ein
zweiter Container-Neustart in derselben Messung — und den Lauf aus
Schritt 3 bricht er ab.

**Das ist am 01.12.2026 passiert.** Der Timer war angehalten, der Termin
enthielt aber einen Server-Neustart, und die Unit ist `enabled`: nach dem
Hochfahren lief sie wieder. Um 07:21 hat sie alle Container neu erstellt
und die Verdichtung bei Chunk `_hyper_2_218` abgebrochen. Verloren ging
dabei nichts — jeder Chunk ist eine eigene Transaktion —, aber der Lauf
war unfertig, und der Grund war nicht zu sehen, sondern zu erraten.

**Regel:** Wird in diesem Fenster neu gestartet, gehört 0e **unmittelbar
nach dem Neustart noch einmal** ausgeführt. `systemctl stop` hält eine
Unit bis zum Neustart an, nicht darüber hinaus; `disable` wäre das
Gegenteil und bliebe hängen. Deshalb anhalten, wiederholen, und vor
Schritt 3 **prüfen** statt sich erinnern.

**Ein angehaltener Timer meldet sich nicht.** Schritt 4 startet ihn
wieder, und zwar als **ersten** Befehl — ein ausgefallener Deploy
schweigt wochenlang (§5.7).

---

### Schritt 1 — Docker-Update

**Warum eigener Termin.** `docker-ce` und `containerd.io` starten beim
Einspielen ihren Dienst neu und damit **alle Container inklusive
Mosquitto** — also die Gateway-Gefahr aus §10ay. Am 16.11.2026 wurden die
sechs Pakete deshalb zurückgehalten; heute ist der Termin, an dem sie
nachgezogen werden.

**1a. Nachsehen, was gehalten wird und was anstünde**

```bash
apt-mark showhold
apt-get update -qq && apt list --upgradable 2>/dev/null | grep -iE 'docker|containerd' || echo '(keine Docker-Pakete im Update)'
apt list --upgradable 2>/dev/null | grep -ci security
```

*ERWARTET:* genau die sechs Namen `docker-ce`, `docker-ce-cli`,
`docker-ce-rootless-extras`, `containerd.io`, `docker-buildx-plugin`,
`docker-compose-plugin`; dazu die Zeilen, die anstehen.

*STOPP, wenn* `apt-mark showhold` **leer** ist → dann ist das Halten
schon aufgehoben und Docker womöglich bei einem früheren
`dist-upgrade` mitgelaufen. Dann ist dieser Schritt erledigt; weiter mit
der Prüfung 1c, um den Stand zu belegen.

**1b. Halten aufheben und nur die Docker-Pakete einspielen**

```bash
apt-mark unhold docker-ce docker-ce-cli docker-ce-rootless-extras containerd.io docker-buildx-plugin docker-compose-plugin
```

*ERWARTET:* sechs Zeilen `… wurde von »Halten« gelöst.`

```bash
DEBIAN_FRONTEND=noninteractive apt-get -y -o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold install docker-ce docker-ce-cli docker-ce-rootless-extras containerd.io docker-buildx-plugin docker-compose-plugin
```

**`install` und nicht `dist-upgrade`:** heute soll genau das eine Thema
durchgehen. Die zwei `Dpkg::Options` behalten vorhandene
Konfigurationsdateien und nehmen die Paket-Vorgabe nur dort, wo nichts
von Hand geändert wurde — ohne sie bleibt `apt` an einer Dialogbox
stehen, während jemand am Gateway wartet.

```bash
find /etc -name '*.dpkg-dist' -newermt '-1 hour' 2>/dev/null | head
```

*ERWARTET:* leer oder eine Handvoll Pfade — **heute nichts tun**, nur
aufschreiben.

**1c. Prüfung: sind die Container wieder da?**

*Wartezeit:* **drei Minuten.**

```bash
docker version --format '{{.Server.Version}}'
docker info --format '{{.LoggingDriver}}'
docker compose -f /opt/heizung-sonnblick/infra/deploy/docker-compose.prod.yml ps --format '{{.Service}}={{.Status}}'
```

*ERWARTET:* die neue Server-Version, `json-file`, und **elf Dienste
`Up`** — diesmal mit **kurzen** Laufzeiten, denn der Docker-Dienst ist
neu gestartet. Genau umgekehrt wie am 16.11., wo unveränderte Laufzeiten
der Beleg waren, dass Docker *nicht* angefasst wurde.

*STOPP, wenn* ein Dienst nicht hochkommt → **Rückweg 1** unten.

**1d. Die zwei Gateway-Prüfungen. Nicht Caddy.**

> **Das UG65 spricht kein Basic Station.** Es publiziert per **MQTT auf
> 1883** und meldet sich bei Mosquitto als `gateway-ug65` an. Ein `grep`
> im Caddy-Protokoll beantwortet die Frage **nicht** — das stand bis zum
> 17.11.2026 falsch in §10ay und ist dort korrigiert.

**Erste Prüfung — hat sich das Gateway neu verbunden?**

```bash
docker logs deploy-mosquitto-1 --since 5m 2>&1 | grep -c "u'gateway-ug65'"
```

*ERWARTET:* **mindestens 1.** Der Neustart hat die MQTT-Sitzung beendet,
das Gateway muss sich neu anmelden.

> **Wortgleich mit §10ay** — auch ohne `|| true`. `grep -c` endet bei
> **null** Treffern mit Rückgabewert 1; das ist hier **kein Fehler**,
> sondern die Antwort „keine Neuanmeldung". Zwei Formen desselben Befehls
> wären zwei Wahrheiten darüber, was geprüft wird.

**Zweite Prüfung — kommen Messwerte?** Das misst das **Ende** der Kette.

```bash
docker exec deploy-db-1 psql -U heizung -d heizung -c "SELECT count(*) AS messwerte, count(DISTINCT device_id) AS geraete, max(time) AT TIME ZONE 'Europe/Vienna' AS juengste FROM sensor_reading WHERE time > now() - interval '3 minutes';"
```

*ERWARTET:* zweistellige Gerätezahl, `juengste` unter zwei Minuten.

**Kommt eines von beidem, ist der Weg in Ordnung** — weiter mit Schritt 2.

*Bleibt **beides** leer:* **zehn Minuten warten** und beide Befehle noch
einmal. Erst wenn **nach diesen zehn Minuten weiterhin beides leer ist**,
wird das UG65 **vom Strom getrennt** (Netzteil ziehen, 10 Sekunden
warten, wieder stecken) und die zwei Prüfungen nach drei Minuten erneut
gefahren. Das ist der einzige Anlass für die Stromtrennung; eine von
beiden Zahlen genügt, um sie zu lassen.

**Rückweg 1** (Container kommen nicht hoch):

```bash
docker compose -f /opt/heizung-sonnblick/infra/deploy/docker-compose.prod.yml up -d
docker compose -f /opt/heizung-sonnblick/infra/deploy/docker-compose.prod.yml ps --format '{{.Service}}={{.Status}}'
```

Hilft das nicht, die Docker-Version zurückdrehen — die vorige steht in
der Ausgabe von 1a:

```bash
apt-get -y install docker-ce=<VORIGE> docker-ce-cli=<VORIGE> containerd.io=<VORIGE>
apt-mark hold docker-ce docker-ce-cli docker-ce-rootless-extras containerd.io docker-buildx-plugin docker-compose-plugin
```

Danach **wieder 1c und 1d**. Ein Rückweg ohne Prüfung ist kein Rückweg.

---

### Schritt 2 — Tailscale stilllegen

**Nur wenn 0b grün war.** Ohne geprüften Notzugang entfällt dieser
Schritt — es gibt dann keinen zweiten Weg auf die Maschine.

**Was weg soll und warum.** Der Knoten ist seit dem 07.11.2026
**abgemeldet**; über `root@heizung-test` kommt niemand mehr hin, der
Zugang läuft über die öffentliche IP. Der Dienst **läuft** aber weiter
(als Snap), das Interface `tailscale0` existiert, und in der Firewall
steht eine Regel, die alles darauf hereinlässt.

Die Regel ist kein Risiko, solange kein Verkehr darauf kommt. Sie ist
etwas anderes: **ein Eintrag, der beim nächsten Lesen für einen
Zugangsweg gehalten wird.** Am 04.11. war es ein Mosquitto-Benutzer, den
eine Liste als verwaist führte und der der Datenpfad war; am 07.11. ein
Port, von dem jemand annahm, von außen käme dort nichts. Beide Male war
der Fehler nicht die Handlung, sondern der Eintrag, auf den sie sich
berief.

**2a. Vorher belegen** (§5.0a, §10aw Block 2)

```bash
ip -brief link show tailscale0 2>&1
snap services tailscale 2>&1
systemctl is-active snap.tailscale.tailscaled.service 2>&1
timeout 10 tailscale status 2>&1 | head -3
ufw status numbered | grep -i tailscale
```

*ERWARTET* (Stand 10.11.2026): das Interface **existiert**, der Dienst
ist `enabled`/`active`, `tailscale status` sagt **„Logged out"**, und die
Firewall führt eine Regel auf `tailscale0`.

> **Die Unit heißt `snap.tailscale.tailscaled.service`, nicht
> `tailscaled`.** `systemctl is-active tailscaled` antwortet immer
> `inactive`, weil es diese Unit nicht gibt — daraus entstand am
> 07.11.2026 die falsche Aussage, Tailscale sei abgeschaltet (§5.68).

*STOPP, wenn* `tailscale status` **angemeldet** meldet → dann ist
Tailscale ein lebender Zugangsweg, und das Stilllegen ist eine andere
Entscheidung. Schritt 2 abbrechen, Ausgabe aufschreiben.

**2b. Firewall-Regel entfernen**

```bash
ufw delete <NUMMER>
```

`<NUMMER>` ist die Zahl aus 2a. **Nur diese eine Regel**, und danach
sofort:

```bash
ufw status verbose
```

*ERWARTET:* 22, 80 und 443 unverändert offen, die `tailscale0`-Zeile
weg. *STOPP, wenn* eine andere Regel fehlt → **Rückweg 2** unten, und
zwar vor jedem weiteren Befehl.

> **Port 1883 steht hier bewusst nicht in der Erwartung** (Korrektur vom
> 01.12.2026). Er ist ein **veröffentlichter Container-Port**; ufw hängt
> an INPUT und entscheidet ihn nicht. Hier stand „ohne 1883 steht die
> Anlage", und das hat die ufw-Zeile zum Datenweg des Gateways gemacht,
> der sie nie war — belegt am 07.11.2026, als eine Regel in
> `DOCKER-USER` die Anlage stilllegte, während ufw unverändert
> „ALLOW IN Anywhere" sagte. Wer wissen will, wer auf 1883 darf, fragt
> **§10bn** (`mqtt-firewall.sh zeigen`), nicht `ufw status`.

**2c. Snap entfernen**

```bash
snap remove --purge tailscale
```

*ERWARTET:* `tailscale removed`.

**2d. Prüfung: Dienst weg, Interface weg, Anlage unberührt**

```bash
snap list | grep -i tailscale || echo '(kein Snap tailscale)'
systemctl is-active snap.tailscale.tailscaled.service 2>&1
ip -brief link show tailscale0 2>&1
ss -lntup | grep -i tailscale || echo '(kein Tailscale-Port offen)'
```

*ERWARTET:* kein Snap, `inactive` **oder** „Unit … not loaded",
`Device "tailscale0" does not exist.`, kein offener Port.

Und die Anlage — dieselbe Zahl wie in 0d:

```bash
docker exec deploy-db-1 psql -U heizung -d heizung -c "SELECT count(*) AS messwerte, count(DISTINCT device_id) AS geraete, max(time) AT TIME ZONE 'Europe/Vienna' AS juengste FROM sensor_reading WHERE time > now() - interval '3 minutes';"
ssh -o BatchMode=yes -o ConnectTimeout=5 root@157.90.17.150 'echo zugang-ok'
```

Der zweite Befehl läuft **vom Arbeitsrechner**, nicht auf dem Server: er
belegt, dass der Weg über die öffentliche IP noch steht. *STOPP, wenn* er
scheitert → Hetzner-Konsole aus 0b benutzen und **Rückweg 2**.

**Rückweg 2** (Zugang oder Anlage gestört):

```bash
ufw allow in on tailscale0
snap install tailscale
tailscale login
```

Die Firewall-Regel zuerst — sie ist der billige Teil. Das Snap
wiederherzustellen braucht eine Anmeldung und damit jemanden mit dem
Tailscale-Konto; das ist der Grund, warum 0b die Hetzner-Konsole als
dritten Weg verlangt und nicht Tailscale als zweiten.

---

### Schritt 3 — `event_log` verdichten (echter Lauf)

**Voraussetzung:** die Sicherung aus 0c ist frisch, und das Werkzeug ist
auf dem Server (kommt mit dem PR „event_log verdichten"; ohne ihn
antwortet der Befehl `No module named …` und der Schritt entfällt).

Die ausführliche Begründung samt Rückweg steht in **§10bh**.

> **§10bh kommt mit demselben PR wie das Werkzeug.** Steht der Abschnitt
> noch nicht in dieser Datei, ist der PR „event_log verdichten" noch nicht
> gemergt — dann entfällt Schritt 3, und die Reihenfolge des Termins ist
> 0, 1, 2, 4. Ein Verweis auf einen Abschnitt, den es noch nicht gibt, hat
> am 15.11.2026 schon einmal Zeit gekostet; deshalb steht er hier mit
> seiner Bedingung.

**Vorweg, jedes Mal:** steht der Deploy-Timer still?

```bash
systemctl is-active heizung-deploy-pull.timer
```

*ERWARTET:* `inactive`. *STOPP, wenn* `active` → 0e wiederholen, **dann**
weiter. Diese drei Sekunden sind der Unterschied zwischen einem fertigen
und einem abgebrochenen Lauf (01.12.2026, siehe 0e).

Hier die Reihenfolge:

**3a. Trockenlauf — zählt, ändert nichts**

```bash
docker exec deploy-api-1 python -m heizung.scripts.event_log_verdichten
```

*ERWARTET:* Anzahl der Chunks jenseits von 14 Tagen, ihr Platz, und
„Faktor dieser Datenbank: unbekannt" beim ersten Mal. *Steht dort
„Nichts zu tun"*, ist Schritt 3 fertig.

**3b. Der echte Lauf**

```bash
docker exec deploy-api-1 python -m heizung.scripts.event_log_verdichten --ausfuehren
```

**3c. Prüfung: Platz frei, Zeilen vollständig**

```bash
df -h / | tail -1
docker exec deploy-db-1 psql -U heizung -d heizung -c "SELECT count(*) FROM event_log;"
```

*ERWARTET:* mehr freier Platz als in 0d — und **dieselbe Zeilenzahl**.
Die Zeilenzahl ist die eigentliche Abnahme: verdichten ohne Verlust. Wer
sie vorher nicht aufgeschrieben hat, kann sie hinterher nicht prüfen —
deshalb steht sie in 0d nicht, sondern hier als Aufgabe für 3a:

```bash
docker exec deploy-db-1 psql -U heizung -d heizung -t -A -c "SELECT count(*) FROM event_log;"
```

**vor** 3b laufen lassen und aufschreiben.

Dazu die Oberfläche: eine Zimmer-Detailseite öffnen, Reiter
**Entscheidung** — der Trace der vergangenen Tage muss weiter da sein.

**Rückweg 3:**

```bash
df -h / | tail -1
docker exec deploy-api-1 python -m heizung.scripts.event_log_verdichten --zuruecknehmen
```

**Der Platz muss vorher da sein** — ausgepackt belegt die Tabelle wieder
ihre volle Größe. Deshalb `df` zuerst.

---

### Schritt 4 — gemeinsamer Abschluss

```bash
systemctl start heizung-deploy-pull.timer
docker compose -f /opt/heizung-sonnblick/infra/deploy/docker-compose.prod.yml ps --format '{{.Service}}={{.Status}}'
docker exec deploy-db-1 psql -U heizung -d heizung -c "SELECT count(*) AS messwerte, count(DISTINCT device_id) AS geraete, max(time) AT TIME ZONE 'Europe/Vienna' AS juengste FROM sensor_reading WHERE time > now() - interval '5 minutes';"
ufw status verbose
df -h / | tail -1
systemctl list-timers --no-pager | grep heizung
```

*ERWARTET:* elf Dienste `Up`; 40–55 Messwerte in fünf Minuten,
`juengste` unter zwei Minuten; 22/80/443 offen (zu 1883 siehe §10bn —
ufw entscheidet ihn nicht); mehr Platz als in 0d; die Timer
`heizung-deploy-pull` und `heizung-backup` mit einer nächsten
Fälligkeit.

**Der erste Befehl ist der wichtigste.** Bleibt der Deploy-Timer aus
(0e), hängt der Server auf dem Stand von heute und sagt es niemandem
(§5.7). Die letzte Zeile der Prüfung ist der Wachposten dagegen.

Dazu **zehn Minuten die Kachel Funk-Empfang** auf dem Dashboard ansehen.
Steht sie schlechter als vor dem Termin, ist der Verdacht **zuerst beim
Gateway** (§10ay Schritt 6) — nicht bei den Geräten.

**Aufschreiben**, was gelaufen ist und was nicht: welche Docker-Version
jetzt steht, ob Schritt 2 gelaufen oder entfallen ist, und welcher Faktor
bei der Verdichtung herauskam. Der nächste Termin liest das.

**Was dieser Termin nicht erledigt:** Port 1883 von außen — der Weg
dafür steht seit dem 01.12.2026 in **§10bn** und braucht keine externe
IT mehr, aber er ist ein eigener Handgriff mit eigener Prüfung. Die
Verdichtungs-Policy, die hier als offene Entscheidung stand, ist seit
dem 01.12.2026 da — **§10bm**.

**Querverweise:** §0.3 (Pflicht-Frage und Merge-Fenster), §10ab
(Sicherung, Schritt 0.2), §10ay (Gateway-Prüfung nach einem Neustart),
§10aw Block 2 (Tailscale, Ausgangsbefund vom 10.11.), §10bh
(Verdichtung), §10bm (die Policy, die Schritt 3 für die Zukunft
übernimmt), §10l (Dead-Man-Checks), §5.68 (`is-active tailscaled` — die
Antwort auf eine Unit, die es nicht gibt), §5.78 (`docker compose` ohne
`-f`), `docs/status/2026-11-16-grosser-durchgang.md` (der Termin, an dem
die sechs Pakete zurückgehalten wurden),
`docs/status/2026-12-01-wartungsfenster.md` (der Termin, an dem diese
Liste abgearbeitet wurde — samt dem Fehler in 0e).

## 10bj. Datenrate hausweit begrenzen (`max_dr = 2`) — Rollout und Kontrolle

**Was das ändert.** `infra/chirpstack/configuration/region_eu868.toml`
setzt `max_dr` von 5 auf **2**. ChirpStack senkt daraufhin jedes Gerät,
das über DR2 liegt, **aktiv** per `LinkADRReq` ab — beim nächsten
eigenen Uplink, bei sechs Meldungen je Stunde also binnen zehn Minuten.
Kein Handgriff am Gerät, kein Batteriewechsel, kein Funkbefehl von
unserer Seite.

**Warum.** Der Standard-Algorithmus senkt eine Datenrate von sich aus
**nie** (`chirpstack/src/adr/default.rs`: bei negativen Schritten erhöht
er nur die Sendeleistung). Diese eine Klammer ist der einzige Weg nach
unten:

```
// Lower the DR only if it exceeds the max. allowed DR.
if req.dr > max_dr { resp.dr = max_dr; }
```

Der Anlass ist der Lauf vom 27.11.2026: rund zwölf Geräte mit 4,8 bis
25 % Verlust, SNR-Minima um −10 bis −13 dB. Die Schwelle für DR5 (SF7)
liegt bei **−7,5 dB**, die für DR2 (SF10) bei **−15 dB** — das sind 7,5
dB mehr Funkbudget. Begründung der Zahl, Sendezeit-Rechnung und die
Quellenstellen stehen im Kopf der Regionsdatei und in
`docs/status/2026-11-27-datenrate-begrenzen.md`.

**Dauer:** zwei Minuten Rollout, danach zehn Minuten zusehen. Die
Kontrolle nach 24 Stunden ist ein eigener Handgriff.

> **Nicht im Merge-Fenster nebenbei.** Das ist eine Funk-Änderung für
> **alle** Geräte gleichzeitig. Sie gehört an den Anfang eines
> Zeitfensters, in dem jemand zehn Minuten hinsieht — nicht an sein
> Ende.

### 0. Vorbedingung

**0.1** Der PR ist gemergt und der Pull ist durch:

```bash
cd /opt/heizung-sonnblick && git log --oneline -1 && git rev-parse --short HEAD
```

**0.2** Rückfallpunkt notieren (derselbe Befehl, Ausgabe aufschreiben).

**0.3** Die Datei im Repo trägt die neue Zahl:

```bash
grep -n '^[[:space:]]*max_dr' /opt/heizung-sonnblick/infra/chirpstack/configuration/region_eu868.toml
```

*Erwartet:* genau eine Zeile, `max_dr = 2`.

### 1. Konfiguration neu rendern (Sidecar, im Vordergrund)

```bash
cd /opt/heizung-sonnblick/infra/deploy && docker compose -f docker-compose.prod.yml up --force-recreate --no-deps chirpstack-init
```

**Der Sidecar muss mit `exit 0` enden.** Steht in seiner Ausgabe ein
Fehler, ist die gerenderte Konfiguration falsch — dann **nicht**
weitergehen (§5.78-Familie: der nächste Schritt würde den Fehler
festschreiben).

### 2. ChirpStack neu starten

```bash
cd /opt/heizung-sonnblick/infra/deploy && docker compose -f docker-compose.prod.yml up -d --force-recreate --no-deps chirpstack
```

**Die zwei `up`-Aufrufe sind nicht austauschbar.** Die Konfiguration
liegt in einem Named Volume und wird vom Sidecar mit `envsubst`
gerendert; ohne den Sidecar-Lauf liest ChirpStack die **alte** Fassung,
und der fehlende Effekt sieht aus wie ein falscher Wert.

### 3. Prüfung: steht die Zahl im gerenderten Volume

```bash
docker run --rm -v deploy_chirpstack_config_rendered:/vol:ro alpine:3.20 grep -c '^[[:space:]]*max_dr' /vol/region_eu868.toml
```

*Erwartet:* **1**. Steht dort 0, hat der Sidecar nicht gerendert — eine
Runde warten, nicht nachhelfen.

Und der Wert selbst:

```bash
docker run --rm -v deploy_chirpstack_config_rendered:/vol:ro alpine:3.20 grep '^[[:space:]]*max_dr' /vol/region_eu868.toml
```

*Erwartet:* `max_dr = 2`.

> **Kein Zeilenfenster auf diese Datei.** `sed -n '40,60p'` oder `cat`
> auf `region_eu868.toml` zeigt den Block `[regions.gateway.backend.mqtt]`
> mit, und darin stehen **MQTT-Benutzer und -Passwort** im Klartext —
> der Sidecar hat sie beim Rendern eingesetzt. Gezielt greppen, nie
> blättern (§5.89).

> **Das Muster `^[[:space:]]*max_dr` ist nicht Zierde.** Der Kopf der
> Datei erklärt die Entscheidung und nennt `max_dr` dabei mehrfach im
> Kommentar. Ein `grep -c max_dr` zählt die Kommentarzeilen mit (§5.88).

### 4. Kontrolle: läuft der Dienst, und greift die Grenze

**4.1 Keine Neustart-Schleife** — der wichtigste Blick, und zwar
**zweimal mit einer Minute Abstand**:

```bash
docker ps --filter name=deploy-chirpstack-1 --format '{{.Status}}'
```

*Erwartet:* `Up …`, und die Laufzeit wächst. Zählt sie wieder bei
Sekunden an, startet der Dienst in Schleife — dann sofort Schritt 6.

**4.2 Die Regionen wurden gelesen:**

```bash
docker logs deploy-chirpstack-1 --since 5m 2>&1 | grep -c 'Setting up regions'
```

*Erwartet:* **1**. Dazu darf **keine** Zeile mit `TOML parse error`
oder `invalid type` auftauchen:

```bash
docker logs deploy-chirpstack-1 --since 5m 2>&1 | grep -c -iE 'TOML parse error|invalid type'
```

*Erwartet:* **0**.

**4.3 Die Absenkung läuft** — nach zehn bis fünfzehn Minuten:

```bash
docker logs deploy-chirpstack-1 --since 15m 2>&1 | grep -c -i 'LinkADRReq'
```

*Erwartet:* zweistellig. Jedes Gerät über DR2 bekommt eine Anweisung,
und die Bestätigung erscheint als `LinkADRReq acknowledged`.

**4.4 Die Datenrate der Problemgeräte** — in der ChirpStack-Oberfläche:
Application → Gerät → **Events**, `txInfo` der jüngsten Meldung. Für
004, 001, 007, 027, 021, 026, 046, 056, 028, 002, 025 und das Panel 109
muss dort **DR2** oder weniger stehen.

Als Befehl, wenn die Oberfläche nicht erreichbar ist:

```bash
docker exec deploy-chirpstack-1 chirpstack -c /etc/chirpstack print-ds --dev-eui 70b3d52ddd00xxxx | grep -E '"(dr|txPowerIndex|nbTrans)"'
```

> **Niemals ohne das `grep`.** `print-ds` gibt die ganze
> Geräte-Sitzung aus, und darin stehen die **Sitzungsschlüssel**
> (`appSKey`, `nwkSEncKey`, `fNwkSIntKey`) im Klartext. Der Filter ist
> hier kein Komfort, sondern die Bedingung, unter der der Befehl
> überhaupt gelaufen werden darf.

Die DevEUI zum Etikett holt man aus unserer Datenbank:

```bash
docker exec deploy-db-1 psql -U heizung -d heizung -t -c "SELECT label, dev_eui FROM device WHERE label IN ('001','004','027','046','056') ORDER BY label;"
```

**4.5 Bleibt ein Gerät auf DR5**, ist die erste Frage nicht die Grenze,
sondern das **ADR-Bit**: die Klammer greift nur, wenn `adr` in der
Anfrage gesetzt ist, und das Bit setzt das **Gerät**. In den Events
steht es als `"adr": true` im Uplink. Ist es `false`, entscheidet das
Gerät selbst über seine Datenrate, und diese Grenze erreicht es nicht.

**4.6 Nach 24 Stunden** — die Wirkung, nicht die Mechanik (§5.76):

```bash
docker exec deploy-api-1 python -m heizung.scripts.funkqualitaet --stunden 24
```

*Erwartet:* die Verlustspalte der zwölf Problemgeräte deutlich unter
ihren Ausgangswerten (004 von 25 %, 001 von 22 %). Der Vergleichswert
ist der Lauf vom 27.11.2026 im Statuseintrag.

**Dass die Sendezeit steigt, ist eingerechnet und kein Befund:** je
Gerät 0,062 % statt 0,009 % (erlaubt sind 1 %), hausweit 2,2 %
Kanalbelegung auf drei Kanälen. Was sinken sollte, ist `nbTrans` — ADR
fordert Wiederholungen ab 5 % Verlust, und die fallen mit dem Verlust
weg.

### 5. Was dieser Handgriff nicht erledigt

**Das Relais 108.** Es läuft seit der Stromtrennung am 16.11.2026 auf
DR0 und ist damit **robuster** als die neue Grenze. Die Grenze schützt
es künftig davor, wieder auf DR5 gezogen zu werden — mehr nicht. Die
offene Frage „ADR-Plugin mit `ZIEL_DR = 0`?" steht unverändert in §10av,
Nachtrag vom 17.11.2026.

**Eine Grenze je Gerät.** ChirpStack kennt `max_dr` nur in der Region.
Wer ein einzelnes Gerät anders behandeln will, braucht ein ADR-Plugin.

**Die Datenrate steht nicht in unserer Datenbank.** `sensor_reading`
führt `rssi_dbm` und `snr_db`, aber kein DR-Feld. Ein Verlauf der
Datenrate ist deshalb nur in ChirpStack sichtbar, und nur so lange
dessen Events reichen.

### 6. Rückweg

**Der Rückweg ist ein Revert-PR, kein Handgriff am Server.** Die
Konfiguration wird aus dem Repo gerendert, und `deploy-pull.sh` macht
`git reset --hard` — eine Änderung von Hand in
`/opt/heizung-sonnblick` ist beim nächsten Pull wieder weg (§5.76, die
Backup-Kette).

```
1. Revert-PR auf develop (eine Zeile: max_dr = 2 -> 5)
2. Merge, Pull abwarten (bis 5 min)
3. Schritt 1 und 2 von oben erneut
4. Schritt 4.1 und 4.2 erneut
```

**Und er wirkt nicht symmetrisch.** Die Grenze zu senken ist sofort und
für alle wirksam; sie zu heben ist es **nicht**. Nach oben klettert ein
Gerät nur, wenn sein bestes SNR der letzten 20 Meldungen über
`required_snr_for_dr + installation_margin` liegt — bei Reserve 30 dB
(seit 30.11.2026, §10bl) sind das +15 dB, mit dem Drei-dB-Schritt des
Algorithmus genau +18 dB. Vor dem 30.11. waren es +5 dB. Ein Revert stellt also
den Zustand von vorher **nicht** wieder her, sondern erlaubt ihn nur
wieder. Wer schnell zurück muss, sollte das wissen, bevor er es braucht.

**Querverweise:** §10bl (die Sendeleistung — die Grenze hier hat sie
weggenommen, und das ist dort behoben; `max_dr = 2` bleibt), §10av
(Reserve 20 dB und das ADR-Plugin — dieselbe Familie, derselbe Anlass),
§10bb (ChirpStack in der Neustart-Schleife:
der Notgriff, wenn Schritt 4.1 fehlschlägt), §10bi (Wartungsfenster),
§5.76 (Wirkung statt Mechanik — Schritt 4.6), §5.88 (`grep -c` ohne
Anker), §5.89 (kein Zeilenfenster auf Konfigdateien),
`infra/chirpstack/tests/test_datenrate_begrenzen.py` (die Zusicherungen
im echten Abbild), `docs/status/2026-11-27-datenrate-begrenzen.md`.

## 10bl. Sendeleistung freigeben (`installation_margin = 30`) — Rollout und Kontrolle

**Was das ändert.** `infra/chirpstack/configuration/region_eu868.toml`
setzt `installation_margin` von **20** auf **30**. `max_dr` bleibt bei
**2**. ChirpStack hebt daraufhin die Sendeleistung der Geräte, denen es
sie seit dem 28.11.2026 weggenommen hat, wieder auf Stufe 0 — per
`LinkADRReq`, beim nächsten eigenen Uplink. Kein Handgriff am Gerät,
kein Funkbefehl von unserer Seite.

**Warum.** Die Grenze `max_dr = 2` vom 28.11. hat die Problemgeräte in
Ordnung gebracht und dabei die vorher guten verdorben — 091 von 0,7 auf
15 %, 095 von 0 auf 12 %, 044 von 0 auf 11 %, Relais 108 von 3,5 auf
12,3 %. Gemessen am 30.11.: 010, 044 und 095 standen auf
`tx_power_index 7` (14 dB unter voller Leistung), 091 auf 6, bei einem
um 10 bis 15 dB gefallenen RSSI-Median. Die Problemgeräte 001, 004 und
108 standen unverändert auf 0.

Das ist der Algorithmus und kein Nebeneffekt: steht ein Gerät auf
`dr == max_dr`, wird **jeder positive Schritt zur Leistungsabsenkung**
(`chirpstack/src/adr/default.rs` 4.17.0, Zeile 29–38), mehrstufig in
einem Durchlauf. Zurück geht es nur über negative Schritte, und die
verlangen zuvor 20 empfangene Meldungen auf derselben Stufe (Zeile 181).
Gesenkt wird sofort, gehoben nach Stunden — und weil `get_max_snr` nur
die **angekommenen** Meldungen liest, bemerkt ADR den Verlust nicht, den
es selbst erzeugt. Von sich aus kommt die Leistung nie zurück.

**Die Zahl.** Kein positiver Schritt bei DR2 heißt
`installation_margin > snr_max + 12`. Das höchste gemessene `snr_max`
verlangt am 30.11. eine Reserve von **27**; 30 deckt `snr_max` bis unter
+18 dB und lässt drei dB Luft. Herleitung, Messwerte und Abfragen:
`docs/status/2026-11-30-sendeleistung-reserve.md`, Zusicherungen in
`infra/chirpstack/tests/test_sendeleistung_reserve.py`.

**Dauer:** zwei Minuten Rollout, danach eine halbe Stunde zusehen. Die
Kontrolle nach 48 Stunden ist ein eigener Handgriff.

> **Was dieser Handgriff nicht behebt.** Die Geräte senden seit dem
> 28.11. mit 371 ms statt 57 ms Sendezeit — die Kanalbelegung ist von
> 0,34 auf 2,24 % gestiegen (4,49 % bei `nbTrans` 2). Bleibt nach dem
> Rollout bei **allen** Geräten gleichmäßig ein Rest Verlust stehen, ist
> das die Sendezeit und nicht die Leistung; dagegen hilft nur DR3 statt
> DR2 (dann fallen 046 und 056 heraus) oder weniger Meldungen je Stunde.
> Die Reserve gibt die Leistung zurück, sie macht die Meldungen nicht
> kürzer.

> **Nicht im Merge-Fenster nebenbei.** Das ist eine Funk-Änderung für
> **alle** Geräte gleichzeitig. Sie gehört an den Anfang eines
> Zeitfensters, in dem jemand eine halbe Stunde hinsieht — nicht an
> sein Ende.

### 0. Vorbedingung

**0.1** Der PR ist gemergt und der Pull ist durch — SSH (Server, root):

```bash
cd /opt/heizung-sonnblick && git log --oneline -1 && git rev-parse --short HEAD
```

**0.2** Rückfallpunkt notieren (derselbe Befehl, Ausgabe aufschreiben).

**0.3** Die Datei im Repo trägt beide Zahlen:

```bash
grep -n '^[[:space:]]*\(installation_margin\|max_dr\)' /opt/heizung-sonnblick/infra/chirpstack/configuration/region_eu868.toml
```

*Erwartet:* genau zwei Zeilen, `installation_margin = 30.0` und
`max_dr = 2`. **Steht `max_dr` nicht mehr auf 2, hier abbrechen** — die
Reserve allein zieht die Geräte innerhalb von Stunden wieder auf DR5
hoch, und der Verlust der Problemgeräte kommt mit.

### 1. Konfiguration neu rendern (Sidecar, im Vordergrund)

SSH (Server, root):

```bash
cd /opt/heizung-sonnblick/infra/deploy && docker compose -f docker-compose.prod.yml up --force-recreate --no-deps chirpstack-init
```

**Der Sidecar muss mit `exit 0` enden.** Steht in seiner Ausgabe ein
Fehler, ist die gerenderte Konfiguration falsch — dann **nicht**
weitergehen.

### 2. ChirpStack neu starten

SSH (Server, root):

```bash
cd /opt/heizung-sonnblick/infra/deploy && docker compose -f docker-compose.prod.yml up -d --force-recreate --no-deps chirpstack
```

**Die zwei `up`-Aufrufe sind nicht austauschbar** — Begründung in §10bj
Schritt 2: ohne den Sidecar-Lauf liest ChirpStack die alte Fassung aus
dem Named Volume, und der fehlende Effekt sieht aus wie ein falscher
Wert.

**Mosquitto wird dabei nicht angefasst.** Das Gateway hängt daran und
bleibt unberührt.

### 3. Prüfung: stehen die Zahlen im gerenderten Volume

SSH (Server, root):

```bash
docker run --rm -v deploy_chirpstack_config_rendered:/vol:ro alpine:3.20 grep '^[[:space:]]*installation_margin' /vol/region_eu868.toml
```

*Erwartet:* `installation_margin = 30.0`.

```bash
docker run --rm -v deploy_chirpstack_config_rendered:/vol:ro alpine:3.20 grep '^[[:space:]]*max_dr' /vol/region_eu868.toml
```

*Erwartet:* `max_dr = 2`.

> **Kein Zeilenfenster auf diese Datei.** `sed -n '40,60p'` oder `cat`
> auf `region_eu868.toml` zeigt den Block
> `[regions.gateway.backend.mqtt]` mit, und darin stehen **MQTT-Benutzer
> und -Passwort** im Klartext — der Sidecar hat sie beim Rendern
> eingesetzt. Gezielt greppen, nie blättern (§5.89).

> **Der Anker `^[[:space:]]*` ist nicht Zierde.** Der Kopf der Datei
> erklärt die Entscheidung und nennt beide Schlüssel dabei mehrfach im
> Kommentar. Ein `grep` ohne Anker liefert den halben Kommentar und ein
> `grep -c` eine Zahl, die nichts bedeutet (§5.88).

### 4. Kontrolle

**4.1 Keine Neustart-Schleife** — der wichtigste Blick, **zweimal mit
einer Minute Abstand**:

```bash
docker ps --filter name=deploy-chirpstack-1 --format '{{.Status}}'
```

*Erwartet:* `Up …`, und die Laufzeit wächst. Zählt sie wieder bei
Sekunden an, startet der Dienst in Schleife — dann sofort Schritt 6.

**4.2 Die Regionen wurden gelesen, ohne Beanstandung:**

```bash
docker logs deploy-chirpstack-1 --since 5m 2>&1 | grep -c 'Setting up regions'
```

*Erwartet:* **1**.

```bash
docker logs deploy-chirpstack-1 --since 5m 2>&1 | grep -c -iE 'TOML parse error|invalid type'
```

*Erwartet:* **0**.

**4.3 Nach 30 Minuten: steht die Leistung aller Geräte auf Stufe 0.**
Das ist die Prüfung, auf die es ankommt — eine Zeile, die aus unserer
Datenbank die DevEUI zum Etikett holt und das ChirpStack-Protokoll
danach filtert:

```bash
docker exec deploy-db-1 psql -U heizung -d heizung -tAc "SELECT lower(dev_eui)||' '||label FROM device WHERE label IN ('001','004','010','044','091','095','108') AND retired_at IS NULL" > /tmp/m && docker logs deploy-chirpstack-1 2>&1 | sed 's/\x1b\[[0-9;]*m//g' | grep 'LinkADRReq acknowledged' | awk 'NR==FNR{lab[$1]=$2;next}{e="";p="";d="";for(i=1;i<=NF;i++){if($i~/^dev_eui=/)e=substr($i,9);else if($i~/^tx_power_index=/)p=substr($i,16);else if($i~/^dr=/)d=substr($i,4)}if(e in lab)last[lab[e]]=lab[e]" tx_power_index="p" dr="d" zuletzt "$1}END{for(k in last)print last[k]}' /tmp/m - | sort
```

*Erwartet:* je Gerät eine Zeile, `tx_power_index=0` und `dr=2`.

**Diesmal antwortet die Zeile für alle Geräte**, anders als der
allgemeine Vorbehalt in §10av Schritt 6a: ADR protokolliert nur bei
**Änderung**, und dieser Rollout ist für jedes gedämpfte Gerät eine. Für
001, 004 und 108 kann die Zeile fehlen — sie standen schon auf 0, dort
ändert sich nichts. **Fehlt eine Zeile für 010, 044, 091 oder 095, ist
das ein Befund** und keine Lücke im Protokoll.

> **Keine Geheimnisse in dieser Ausgabe.** Gefiltert wird auf eine
> Protokollzeile, die nur DevEUI, Leistungsstufe, Datenrate und
> Zeitpunkt trägt. Für `print-ds` gilt weiter, was in §10bj Schritt 4.4
> steht: **niemals ohne `grep`**, die Ausgabe enthält die
> Sitzungsschlüssel im Klartext.

> **Das Protokoll ist jung.** `docker logs` beginnt beim Start des
> Behälters — der Behälter ist in Schritt 2 neu angelegt worden. Deshalb
> steht hier nichts aus der Zeit vor dem Rollout, und deshalb ist diese
> Zeile eine Kontrolle **danach** und kein Vorher-Nachher.

**4.4 Nach 48 Stunden: die Wirkung, nicht die Mechanik** (§5.76). Ein
Lauf über 48 Stunden mischt sonst beide Zustände; gebraucht werden zwei
Fenster:

```bash
docker exec deploy-api-1 python -m heizung.scripts.funkqualitaet --seit "2026-11-28 07:50" --bis "<Rollout-Zeitpunkt>"
docker exec deploy-api-1 python -m heizung.scripts.funkqualitaet --seit "<Rollout-Zeitpunkt>"
```

*Erwartet:* im **zweiten** Lauf die Verlustspalte von 010, 044, 091 und
095 wieder unter 1 %, und die der Problemgeräte (001, 004, 027, Panel
109) **nicht schlechter** als im ersten. Der zweite Teil ist der
eigentliche Prüfstein: er zeigt, ob die zurückgegebene Leistung die
Datenraten-Grenze untergräbt.

**`--bis` gibt es seit dem PR „funkqualitaet: Fenster mit Ende"
(30.11.2026).** Ist er nicht gemergt, liefert dieselbe Rechnung diese
Abfrage — SSH (Server, root), ein Fenster vor und eines nach dem
Umstellzeitpunkt, Ortszeit:

```bash
docker exec deploy-db-1 psql -U heizung -d heizung -c "WITH r AS ( SELECT device_id, time, fcnt, CASE WHEN fcnt < lag(fcnt) OVER (PARTITION BY device_id ORDER BY time) THEN 1 ELSE 0 END AS neu, CASE WHEN time < '2026-11-30 07:50+01' THEN 'vorher' ELSE 'nachher' END AS fenster FROM (SELECT device_id, time, fcnt FROM sensor_reading WHERE time >= '2026-11-28 07:50+01' AND time < '2026-12-02 07:50+01' AND fcnt IS NOT NULL UNION ALL SELECT device_id, time, fcnt FROM relay_reading WHERE time >= '2026-11-28 07:50+01' AND time < '2026-12-02 07:50+01' AND fcnt IS NOT NULL) q ), s AS ( SELECT device_id, fenster, fcnt, sum(neu) OVER (PARTITION BY device_id, fenster ORDER BY time) AS reihe FROM r ), g AS ( SELECT device_id, fenster, reihe, count(DISTINCT fcnt) AS empfangen, max(fcnt)-min(fcnt)+1 AS erwartet FROM s GROUP BY 1,2,3 ), p AS ( SELECT device_id, fenster, sum(empfangen) AS empfangen, sum(erwartet) AS erwartet FROM g GROUP BY 1,2 ) SELECT d.label, max(CASE WHEN fenster='vorher' THEN round(100.0*(erwartet-empfangen)/nullif(erwartet,0),1) END) AS vorher_proz, max(CASE WHEN fenster='nachher' THEN round(100.0*(erwartet-empfangen)/nullif(erwartet,0),1) END) AS nachher_proz FROM p JOIN device d ON d.id = p.device_id GROUP BY d.label ORDER BY 3 DESC NULLS LAST;"
```

**Die Grenzen dieser Abfrage, damit niemand die Zahlen überliest:** eine
Lücke, die über den Umstellzeitpunkt hinwegreicht, zählt in keinem der
beiden Fenster — jedes rechnet nur zwischen seiner ersten und letzten
eigenen Nummer. Bei 48-Stunden-Fenstern ist das eine Meldung je Gerät.
Und der Nenner sind die **erwarteten** Frames, wie in
`services/paketverlust.py`; die Abfrage in §10av Schritt 6b teilt durch
die empfangenen und liefert deshalb größere Zahlen. Zwei Nenner, zwei
Wahrheiten — wer vergleicht, vergleicht innerhalb einer Abfrage.

**4.5 Und der Blick, der die Gegenrichtung ausschließt:** der RSSI-Median
der gedämpften Geräte muss zurück sein. Steigt er nicht, hat die Reserve
nicht gewirkt, und die Ursache lag nicht bei der Leistung:

```bash
docker exec deploy-api-1 python -m heizung.scripts.funkqualitaet --geraet 091 --stunden 6
```

*Erwartet:* RSSI-Median rund 10 bis 15 dB über dem Wert vom 29./30.11.

**4.6 Die Datenrate selbst — seit dem 01.12.2026 in derselben Tabelle**
(Migration `0044`, Spalte `DR letzt/min/max`). Derselbe Befehl, ein
Fenster, das nach dem Einbau beginnt:

```bash
docker exec deploy-api-1 python -m heizung.scripts.funkqualitaet --seit "2026-12-01 10:00"
```

*Erwartet:* die Geräte stehen auf **DR2**, die entfernten eventuell
darunter. Ein Strich heißt „diese Zeilen sind älter als der Einbau", nicht
DR0.

**Warum das vorher nicht nachsehbar war und warum es zählt:** Schritt 5
unten sagt, die Datenrate bleibe bei DR2 — das war eine **Absicht**, die
niemand prüfen konnte. `max_dr = 2` begrenzt sie nach **oben**; nach unten
ist sie frei, und ein Gerät auf DR0 sendet für dieselbe Nutzlast rund
dreimal so lange. Das ist Luftzeit, Batterie und Kollisionsrisiko. Wer
nach einem Eingriff an der Reserve nur den Verlust ansieht, sieht die
Hälfte.

**Die Datenrate.** Sie bleibt bei DR2, und das ist die Absicht: über die
Datenrate entscheidet `max_dr`, über die Leistung die Reserve. Mit 30
passt sich von den drei Größen nur noch `nbTrans` an.

**Eine Reserve je Gerät.** ChirpStack kennt `installation_margin` nur in
der Region. Wer ein einzelnes Gerät anders behandeln will, braucht ein
ADR-Plugin — und das ist am 15.11.2026 einmal schiefgegangen (§10av,
Kasten oben).

**Die Batterie.** Volle Sendeleistung kostet mehr als Stufe 7 — rund
0,2 mAh am Tag gegen über 2000 mAh im Paar. Der Ventilmotor kostet
mehr. Das ist eine Abwägung und kein Nebeneffekt, den jemand übersehen
hat.

### 6. Rückweg

**Der Rückweg ist ein Revert-PR, kein Handgriff am Server.** Die
Konfiguration wird aus dem Repo gerendert, und `deploy-pull.sh` macht
`git reset --hard` — eine Änderung von Hand in `/opt/heizung-sonnblick`
ist beim nächsten Pull wieder weg.

```
1. Revert-PR auf develop (eine Zeile: installation_margin 30.0 -> 20.0)
2. Merge, Pull abwarten (bis 5 min)
3. Schritt 1 und 2 von oben erneut
4. Schritt 4.1 und 4.2 erneut
```

**Und er wirkt nicht symmetrisch.** Die Reserve zu erhöhen gibt die
Leistung binnen eines Uplinks zurück — die Vorgeschichte der Geräte ist
voll, seit dem 28.11. hat sich an ihrer Stufe nichts mehr geändert, also
greift der negative Zweig sofort und mehrstufig. Sie zu senken nimmt die
Leistung **über Stunden** wieder weg, eine Entscheidung je Uplink, und
der alte Zustand ist nach etwa einem Tag zurück. Wer schnell zurück
muss, sollte das wissen, bevor er es braucht.

**Querverweise:** §10bj (die Datenraten-Grenze — derselbe Anlass, dieselbe
Mechanik, und `max_dr = 2` bleibt), §10av (Reserve 10 → 20 am 16.11.2026
und das zurückgezogene Plugin), §10bb (ChirpStack in der
Neustart-Schleife: der Notgriff, wenn Schritt 4.1 fehlschlägt), §5.76
(Wirkung statt Mechanik — Schritt 4.4), §5.88 (`grep -c` ohne Anker),
§5.89 (kein Zeilenfenster auf Konfigdateien),
`infra/chirpstack/tests/test_sendeleistung_reserve.py` (die Zusicherungen
im echten Abbild), `docs/status/2026-11-30-sendeleistung-reserve.md`.


## 10bm. `event_log` dauerhaft verdichten (die Policy aus Migration `0043`)

**Was das ist.** Seit dem 01.12.2026 verdichtet TimescaleDB die alten
Chunks von `event_log` selbst. Migration `0043` setzt die
Verdichtungs-Eigenschaften der Hypertable und legt einen Auftrag an:
geprüft wird **täglich**, fällig ist, was **vor mehr als 14 Tagen**
endete. Das Chunk-Intervall ist sieben Tage — je Woche wird also genau
ein Chunk fällig, und an sechs von sieben Tagen findet der Auftrag
nichts.

**Was sie nicht ersetzt.** §10bh bleibt der Weg für den Rückstand, für
den Rückweg (`--zuruecknehmen`) und für den Fall, dass **jetzt** Platz
gebraucht wird. Eine Policy arbeitet in der Nacht, nicht auf Zuruf.

**Beim Einspielen wird nichts verdichtet.** `add_compression_policy`
schreibt eine Zeile in den Auftragskatalog, nicht mehr. Der erste Start
liegt in der **nächsten Nacht um 03:00 Ortszeit**, gerechnet ab dem
Zeitpunkt der Migration. `backend/tests/test_event_log_policy.py` hält
das an einer eigenen Hypertable fest: nach den Anweisungen der Migration
steht der Auftrag, und kein Chunk ist verdichtet.

**Warum der erste Lauf in der Nacht liegt.** Er ist der einzige, der mehr
als einen Chunk anfassen kann — nämlich wenn beim Einspielen noch ein
Rückstand offen ist. Am 01.12.2026 war genau das der Fall: der Lauf von
Hand brach bei Chunk `_hyper_2_218` ab (§10bi, 0e).

### Prüfung nach dem Deploy

**SSH (Server, root):**

```bash
docker exec deploy-db-1 psql -U heizung -d heizung -c "SELECT job_id, scheduled, schedule_interval, config->>'compress_after' AS nach, next_start AT TIME ZONE 'Europe/Vienna' AS naechster_lauf FROM timescaledb_information.jobs WHERE proc_name = 'policy_compression';"
```

*ERWARTET:* **eine** Zeile, `scheduled = t`, `1 day`, `14 days`, nächster
Lauf heute oder morgen um 03:00.

### Am Tag darauf: hat er gelaufen, und hat es gewirkt?

```bash
docker exec deploy-db-1 psql -U heizung -d heizung -c "SELECT job_id, last_run_status, last_run_duration, total_runs, total_failures FROM timescaledb_information.job_stats WHERE job_id = (SELECT job_id FROM timescaledb_information.jobs WHERE proc_name = 'policy_compression');"
docker exec deploy-api-1 python -m heizung.scripts.event_log_verdichten
df -h / | tail -1
```

*ERWARTET:* `last_run_status = Success`, `total_failures = 0`, und der
Trockenlauf sagt „Nichts zu tun" — oder nennt den Rest, den der Auftrag
noch vor sich hat.

**Die Wirkung ist der Platz, nicht der Status** (§5.76). Bleibt `df` über
Wochen gleich, während `event_log` wächst, hat der Auftrag nichts
getan — ganz gleich, was im Katalog steht.

### Anhalten, ohne ihn zu löschen

Für ein Wartungsfenster oder einen Rückweg:

```bash
docker exec deploy-db-1 psql -U heizung -d heizung -c "SELECT alter_job((SELECT job_id FROM timescaledb_information.jobs WHERE proc_name = 'policy_compression'), scheduled => false);"
```

Wieder an mit `scheduled => true`. **Ein angehaltener Auftrag meldet sich
nicht** — dieselbe Falle wie der Deploy-Timer in §10bi 0e, und dieselbe
Gegenprobe: der Platz.

### Ganz weg

```bash
docker exec deploy-db-1 psql -U heizung -d heizung -c "SELECT remove_compression_policy('event_log', if_exists => true);"
```

Das ist auch, was der `downgrade` der Migration tut. Er **schaltet die
Verdichtung nicht ab**: das verlangte, vorher jeden verdichteten Chunk
auszupacken — zehn Gigabyte, die wieder Platz brauchen, und damit ein
Wartungsfenster. Ein `downgrade` darf keines brauchen. Die verdichteten
Chunks bleiben lesbar; auspacken von Hand steht in §10bh.

**Eine Warnung für spätere Änderungen.** `ALTER TABLE … SET
(timescaledb.compress_segmentby = …)` nimmt auch **andere** Werte an,
wenn schon verdichtete Chunks liegen — ohne Fehler und ohne Warnung
(gemessen am 01.12.2026, TimescaleDB 2.26.3). Danach hat die Tabelle zwei
Formen, je nachdem wer zuletzt geschrieben hat. Die Werte stehen deshalb
an zwei Stellen — Migration `0043` und `scripts/event_log_verdichten` —
und ein Test hält sie gegeneinander.

**Querverweise:** §10bh (der Handgriff von Hand, Sicherung und Rückweg),
§10bi (das Fenster, in dem der Rückstand abgearbeitet wurde, und der
Fehler in 0e), §10l (Dead-Man-Checks), §5.76 (Wirkung statt Mechanik —
warum der Platz zählt und nicht der Status), §5.7 (ein stiller Ausfall,
der wochenlang schweigt), §5.94 (die Zahl, die niemand geprüft hat),
`docs/status/2026-12-01-wartungsfenster.md`.


## 10bn. Port 1883 nur für die Hotel-IP (`DOCKER-USER`)

**Stand 01.12.2026: gebaut, nicht angewendet.** Die Dateien liegen im
Repo, auf dem Server ist **keine** Regel gesetzt. Dieser Abschnitt ist
die Anleitung für den Termin, in dem das gemeinsam gemacht wird.

**Was es ändert.** Auf Port 1883 darf von außen nur noch die
**Hotel-IP**. Alles andere wird verworfen, bevor es den Broker erreicht.
Die Anmeldung mit Benutzer und Passwort bleibt davor — die Sperre
ersetzt sie nicht, sie nimmt ihr nur die Arbeit mit allem, was nicht aus
dem Hotel kommt.

### Der Befund, auf dem das steht (01.12.2026)

| Frage | Antwort, gemessen |
|---|---|
| Läuft der Broker mit Auth? | `mosquitto.prod.conf` ist geladen: `allow_anonymous false`, `password_file`. Ein Test ohne Passwort endet mit **„not authorised"** |
| Von welcher IP kommt das Gateway? | aus der Verbindungszeile im Mosquitto-Log abgelesen — **die Adresse steht nicht in diesem Repo**, sondern auf dem Server in `/etc/default/mqtt-firewall` |
| Ist die IP stabil? | **1078 SSH-Anmeldungen** über Wochen, **alle** von dieser IP |
| Ist sie zugesagt? | **Ja — die externe IT hat am 01.12.2026 bestätigt, dass die Hotel-IP eine feste Provider-IP ist** |
| Steht schon etwas in `DOCKER-USER`? | **Nein**, die Kette ist leer |

**Die Bestätigung der externen IT ist der Grund, warum diese Sperre
vertretbar ist** — und sie ist kein Versprechen für immer. Eine feste IP
heißt *selten*, nicht *nie*: ein Leitungswechsel, ein Tausch des
Anschlusses oder eine Umstellung beim Provider ändert sie, und niemand
kündigt das der Heizung an. Was dann passiert und was dann zu tun ist,
steht unten unter „Wenn die Hotel-IP wechselt".

### Warum `DOCKER-USER` und nicht ufw — und wie man das sieht

Port 1883 ist ein **veröffentlichter Container-Port**. Verkehr von außen
wird in `nat/PREROUTING` auf die Adresse des Containers umgeschrieben und
läuft danach durch **FORWARD** — also durch `DOCKER-USER`. Die
ufw-Regeln hängen an **INPUT** und sehen diesen Verkehr nie.

**Belegt, nicht hergeleitet:** am 07.11.2026 hat **eine** Regel in
`DOCKER-USER` (`-i eth0 -p tcp --dport 1883 -j DROP`) die Anlage
**31 Minuten** ohne Messwerte stehen lassen — während die ufw-Regel
unverändert `ALLOW IN Anywhere` sagte
(`docs/status/2026-11-07-vorfall-1883-sperre.md`). Hätte ufw diesen Port
entschieden, hätte die Regel nichts bewirkt.

**Die Gegenprobe im laufenden Betrieb**, nach dem Anwenden:

```bash
/opt/heizung-sonnblick/infra/deploy/mqtt-firewall.sh zeigen
```

*ERWARTET:* der Paketzähler der **Hotel-Regel** in `DOCKER-USER` läuft
hoch (das Gateway sendet alle zehn Minuten), der Zähler einer ufw-Regel
auf 1883 bleibt stehen. Zwei Zähler, eine Aussage: hier wird entschieden,
dort nicht.

### Was gebaut ist

| Datei | Zweck |
|---|---|
| `infra/deploy/mqtt-firewall.sh` | Anwenden, Prüfen, Zeigen, Rückweg |
| `infra/deploy/mqtt-firewall.default.example` | Vorlage für `/etc/default/mqtt-firewall` — die **eine** Stelle mit der IP |
| `infra/deploy/systemd/heizung-mqtt-firewall.service` | setzt die Regeln bei jedem Start des Docker-Daemons |
| `infra/deploy/systemd/install-mqtt-firewall.sh` | einmalige Einrichtung, **setzt selbst keine Regel** |
| `backend/tests/test_mqtt_firewall.py` | elf Zusicherungen gegen das echte Skript, mit Attrappen statt `iptables` |

**Warum systemd und nicht `/etc/ufw/after.rules`.** Drei Gründe, und der
erste ist der, der im Betrieb zählt:

1. **Ein Docker-Neustart ist der häufige Fall, nicht der Neustart der
   Maschine.** Das Docker-Update aus §10bi Schritt 2 startet den Daemon
   neu; `after.rules` wird dabei **nicht** ausgeführt (ufw lädt es beim
   Hochfahren und bei `ufw reload`). Die Unit hängt über `PartOf` und
   `WantedBy=docker.service` am Daemon und läuft bei **jedem** seiner
   Starts.
2. **Die Kette gehört Docker.** `DOCKER-USER` existiert erst, wenn der
   Daemon sie angelegt hat. `After=docker.service` ist die einzige
   Formulierung, die das garantiert.
3. **Blast-Radius.** Ein Syntaxfehler in `after.rules` lässt den ganzen
   ufw-Ladevorgang scheitern — also auch 22, 80 und 443. Ein
   fehlgeschlagenes `ExecStart` betrifft nur diese eine Unit und steht in
   `systemctl status`.

**Was das offen lässt, und es bleibt offen:** zwischen dem Start des
Daemons und dem Lauf der Unit liegen einige Sekunden, in denen 1883 für
alle offen ist. Das ist die **sichere** Seite dieser Abwägung: die
Gegenvariante (eine Dauer-Sperre in `after.rules`, Ausnahme per Unit)
hätte in demselben Fenster das **Gateway** ausgesperrt — und das ist
genau der Zustand vom 07.11.

### Einmalige Einrichtung

**SSH (Server, root):**

```bash
/opt/heizung-sonnblick/infra/deploy/systemd/install-mqtt-firewall.sh
```

Legt die Unit ab, schaltet sie ein (**ohne** zu starten) und erzeugt
`/etc/default/mqtt-firewall` aus der Vorlage — mit dem **Platzhalter**
`203.0.113.1`. Danach die echte IP eintragen:

```bash
grep HOTEL_IP /etc/default/mqtt-firewall
```

*ERWARTET:* `HOTEL_IP=` mit der **bestätigten Hotel-IP**. Steht dort noch der Platzhalter `203.0.113.1`, ist die
Zeile zu ändern — das Skript weigert sich gegen eine **fehlende**
Adresse, nicht gegen eine **falsche**. Die richtige steht im
Mosquitto-Log:

```bash
docker logs deploy-mosquitto-1 2>&1 | grep "u'gateway-ug65'" | tail -3
```

### Anwenden — mit der Prüfung daneben (§5.0a)

Die bequeme Form, für den Fall, dass niemand zwei Minuten danebensitzen
kann. Sie setzt die Regeln, wartet zwei Minuten, prüft und nimmt bei
Stille **selbst** zurück:

```bash
/opt/heizung-sonnblick/infra/deploy/mqtt-firewall.sh anwenden waechter
```

Die Form für den Termin, in dem jemand zusieht:

```bash
systemctl start heizung-mqtt-firewall
/opt/heizung-sonnblick/infra/deploy/mqtt-firewall.sh pruefen
```

*ERWARTET* von `pruefen`:

* **Messwerte der letzten zwei Minuten: rund 20.** Das ist die
  Zusicherung, auf die es ankommt — sie beweist den ganzen Weg: Gateway →
  Mosquitto → ChirpStack → API → Datenbank, und damit auch, dass die
  **Verbindungen zwischen den Containern** unberührt sind.
* Die Zahl der Anmeldungen (`u'gateway-ug65'`) darf **0** sein. Eine
  stehende MQTT-Sitzung erzeugt keine Logzeile; 0 heißt hier „nicht neu
  verbunden", nicht „nicht da" (§5.0a, die Falle vom 07.11.).

**Keine Messwerte → sofort zurück, ohne weitere Diagnose.** Die Ursache
sucht man mit laufender Anlage.

### Der Rückweg — es gibt zwei, und sie sind nicht dasselbe

| Befehl | wirkt | hält |
|---|---|---|
| `mqtt-firewall.sh zuruecknehmen` | sofort | **bis zum nächsten Docker-Neustart** |
| `systemctl stop heizung-mqtt-firewall` | sofort | bis jemand die Unit wieder startet |

**Das ist die Falle dieses Abschnitts.** Der erste Befehl ist der für die
Zwei-Minuten-Prüfung: schnell, ohne Nebenwirkung. Er wird aber vom
nächsten Start des Docker-Daemons **überholt** — die Unit setzt die
Regeln wieder, und niemand sagt es. Wer den Port länger offen braucht
(und der häufigste Grund dafür steht im nächsten Absatz), nimmt den
zweiten.

### Wenn die Hotel-IP wechselt — die Lehre vom 07.11.2026

**Dann sperrt diese Regel das Gateway aus.** Nicht als Fehlfunktion,
sondern genau wie gebaut: eine andere Quell-IP ist nicht die Hotel-IP.

**Das Symptom, in dieser Reihenfolge:**

| nach | was man sieht | Schwelle |
|---|---|---|
| 5 min | Kachel **Funk-Empfang** wird **gelb** („verzögert") | `funkempfang_gruen_max_min` |
| 15 min | dieselbe Kachel wird **rot** („keine Meldungen") | `funkempfang_gelb_max_min` |
| **180 min** | erst jetzt die **Mail** | `totalausfall_min` |

Die Werte sind die Vorgaben aus `config.Settings`; die `.env` auf dem
Server kann sie verstellen. Wer sich darauf verlässt, liest sie dort
nach, statt diese Tabelle für den Befund zu nehmen (§5.68).

**Die Kachel ist die Frühwarnung, nicht das Postfach.** Zwischen rot und
der Mail liegen fast drei Stunden — am 07.11. hat der ganze Ausfall 44
Minuten gedauert und **keine** Mail ausgelöst. Wer eine Regel auf 1883
anfasst, sieht danach auf diese Kachel und nicht in sein Postfach.

**Der Handgriff, in dieser Reihenfolge:**

```bash
systemctl stop heizung-mqtt-firewall
```

Das ist der haltbare Rückweg, und er steht hier als **erster** Schritt:
die Anlage läuft wieder, bevor jemand die neue IP sucht.

```bash
docker logs deploy-mosquitto-1 --since 10m 2>&1 | grep "u'gateway-ug65'" | tail -3
```

*ERWARTET:* eine Verbindungszeile mit der **neuen** IP (`New client
connected from <IP>:…`). Sie erscheint, sobald das Gateway wieder
durchkommt — deshalb erst nach dem Rückweg.

```bash
sed -i 's/^HOTEL_IP=.*/HOTEL_IP=<NEUE IP>/' /etc/default/mqtt-firewall
grep HOTEL_IP /etc/default/mqtt-firewall
systemctl start heizung-mqtt-firewall
/opt/heizung-sonnblick/infra/deploy/mqtt-firewall.sh pruefen
```

**Eine Stelle, eine Zeile.** Die IP steht nur in dieser Datei — nicht in
der Unit, nicht im Skript, nicht in einer ufw-Regel. Das ist der Grund,
warum die ufw-Regel auf 1883 **weg** soll und nicht auf die Hotel-IP
umgeschrieben wird: zwei Stellen mit derselben Adresse laufen beim ersten
Wechsel auseinander, und dann sagt eine Firewall A und die andere B
(§5.53).

### Der Test „von fremder IP" — und warum er über den Zähler geht

Von außen gegen die Sperre zu testen, geht nicht: wir haben keine zweite
öffentliche IP. Und ein `nc` vom Server selbst ist **kein** Test — lokal
erzeugter Verkehr läuft nicht durch FORWARD und sieht eine Regel in
`DOCKER-USER` nie. **Der Beleg ist der Zähler der DROP-Regel:**

```bash
/opt/heizung-sonnblick/infra/deploy/mqtt-firewall.sh zeigen
```

*ERWARTET* nach ein paar Minuten: die **RETURN**-Regel (Hotel) zählt
Pakete — das ist die Abnahme, denn sie beweist, dass hier entschieden
wird. Die **DROP**-Regel zählt, was sonst noch anklopft. **Diese zweite
Zahl ist kein Teil der Abnahme:** bleibt sie null, heißt das nur, dass
gerade niemand geklopft hat, nicht dass die Regel nicht greift.

Wer die Quellen sehen will, hängt für die Dauer der Messung eine
Protokollregel davor:

```bash
iptables -I DOCKER-USER 1 -i eth0 -p tcp --dport 1883 ! -s "$(grep '^HOTEL_IP=' /etc/default/mqtt-firewall | cut -d= -f2-)" -j LOG --log-prefix "mqtt-drop " -m comment --comment "mqtt-hotel-log"
journalctl -k --since '10 min ago' | grep mqtt-drop
```

Und danach wieder weg — die Regel trägt dasselbe Kennzeichen, also nimmt
sie `mqtt-firewall.sh zuruecknehmen` mit.

### Die ufw-Regel auf 1883 — weg, und warum

**SSH (Server, root):**

```bash
ufw status numbered | grep 1883
ufw delete <NUMMER>
ufw status verbose
```

Die Nummer **unmittelbar vorher** lesen, nie aus einem älteren Ausdruck
(dieselbe Falle wie in §10bi 2b).

**Warum weg und nicht nur der Kommentar korrigiert.** Der Kommentar an
der Regel sagte „anonymous", und das ist seit Sprint 6.6.4 falsch: der
Broker läuft mit `allow_anonymous false` und `password_file`. Ihn zu
korrigieren wäre aber die kleinere Hälfte:

* Die Regel sagt `ALLOW IN Anywhere`. **Nach dieser Umstellung ist das
  die Gegenaussage zur Wirklichkeit** — erlaubt ist eine IP. Ein
  Eintrag, der das Gegenteil der geltenden Regel behauptet, ist genau
  das, was am 04.11. (ein „verwaister" Broker-Benutzer, der der Datenweg
  war) und am 07.11. (ein Port, von dem ich annahm, dort käme nichts) die
  Fehler ausgelöst hat: **nicht die Handlung war falsch, sondern der
  Eintrag, auf den sie sich berief.** §10aw zieht daraus für die
  `tailscale0`-Regel denselben Schluss.
* Sie entscheidet diesen Verkehr nicht (oben belegt), kostet also keine
  Erreichbarkeit beim Entfernen.
* Sie fällt beim Entfernen **zu** und nicht auf: würde Mosquitto je auf
  den Host gebunden (`network_mode: host`, oder nur noch über
  `docker-proxy`), dann wäre ufw plötzlich zuständig — und die
  Vorgabe-Sperre würde den Port schließen. Das ist in zwei Minuten
  sichtbar (§5.0a) und die richtige Richtung für einen Zweifelsfall.

**Was danach in `ufw status` fehlt**, und das ist der Preis: 1883 steht
dort nicht mehr. Wer dort nachsieht, darf daraus **nicht** „geschlossen"
lesen. Deshalb nennt `mqtt-firewall.sh zeigen` beide Ebenen in einer
Ausgabe — die Regeln, die entscheiden, und die Feststellung, dass ufw es
nicht tut.

### Was diese Sperre nicht ist

* **Kein Ersatz für die Anmeldung.** `allow_anonymous false` und die
  Passwortdatei bleiben der eigentliche Schutz. Die Sperre nimmt die
  Angriffsfläche weg, nicht die Tür.
* **Kein Schutz gegen das Hotelnetz selbst.** Wer im Hotel-WLAN sitzt,
  kommt an den Port — und trifft dort die Anmeldung.
* **Kein Ersatz für #385.** Dieser PR **ersetzt** #385 inhaltlich: dort
  sollte Mosquitto auf `127.0.0.1` gebunden werden, und genau dieser
  Vorschlag hat am 07.11. die Anlage abgeschaltet, weil das Gateway über
  diesen Port publiziert. Die Bindung bleibt, die Quelle wird begrenzt.
  #385 kann nach dem Merge geschlossen werden — das ist eine
  Entscheidung des Betreibers, keine dieses Abschnitts.
* **Keine Hetzner-Cloud-Firewall.** Die Sperre sitzt auf der Maschine.
  Wer sie eine Ebene höher will, braucht die Cloud-Firewall — dann aber
  bitte nicht zusätzlich, sondern statt dessen (§5.53, zwei Stellen mit
  derselben Adresse).

**Querverweise:** §5.0a (vorher belegen, nachher messen — die Regel, aus
der dieser Abschnitt entstanden ist), §10ay (Gateway-Prüfung, der Weg des
UG65), §10aw (dieselbe Lehre an der `tailscale0`-Regel), §10bi (das
Wartungsfenster, in dem 1883 ausdrücklich **nicht** angefasst wird),
§5.53 (eine Wahrheit an einer Stelle), §5.68 (Befund statt Behauptung),
`docs/status/2026-11-07-vorfall-1883-sperre.md`,
`docs/status/2026-12-01-port-1883-hotel-ip.md`.

## 10bo. Wetterdaten: woher sie kommen, was bei Ausfall passiert

**Stand 05.12.2026.** Seit dem 05.12.2026 zeichnet die Anlage Wetter auf
— Messwerte alle zehn Minuten, eine Prognose alle drei Stunden. Die
Grundlage für den späteren wettergeführten Algorithmus (Spezifikation E),
und heute schon die Grundlage des Reiters „Analyse".

### Die Quelle

**GeoSphere Austria Data Hub**, `https://dataset.api.hub.geosphere.at`.
Schlüssellos, CC BY 4.0, kommerzielle Nutzung erlaubt. Die Nennung
„Datenquelle: GeoSphere Austria - https://data.hub.geosphere.at" steht
**sichtbar** im Unterreiter „Wetter und Energie"; sie ist Lizenzpflicht
und kein Höflichkeitstext. Der Satz steht als `QUELLENANGABE` in
`services/geosphere.py` an einer Stelle.

Zwei Ressourcen:

| Was | Ressource | Takt |
|---|---|---|
| Messwerte einer TAWES-Station | `station/historical/tawes-v1-10min` | 10 min |
| Prognose am Hotelstandort | `timeseries/forecast/nwp-v2-1h-1km` | 3 h |

Die **v1**-Endpunkte sind abgeschaltet; wer eine alte URL findet, hat
eine historische Fundstelle vor sich.

### Welche Station — und warum zwei

Gemessen am 05.12.2026 gegen die API, nicht aus einer Karte abgelesen:

| Station | Nummer | Entfernung | TL/RF/FF/SO | GLOW (Globalstrahlung) |
|---|---|---|---|---|
| **ZELL AM SEE** | `11144` | ~3 km | ja | **in jedem Zeitfenster `null`** |
| **MITTERSILL** | `11073` | ~20 km | ja | ja (gemessen: 8 und 31 W/m²) |

Die nächstgelegene Station ist damit die **Hauptstation** (Temperatur,
Feuchte, Wind, Sonnenscheindauer), die Globalstrahlung kommt von der
**zweiten**. Beide stehen in den Einstellungen
(`WETTER_STATION_ID`, `WETTER_STRAHLUNG_STATION_ID`), und die Zeilen
tragen die Stationsnummer im Primärschlüssel — zwei Stationen schreiben
sich damit nicht gegenseitig zu.

**Die Prognose wird auf einen Gitterpunkt gerundet.** Das 1-km-Raster
liegt am 05.12.2026 rund 300 m vom Hotel entfernt; die Antwort nennt den
Punkt selbst in `features[0].geometry.coordinates`. Das ist die Auflösung
und kein Fehler — die Oberfläche nennt deshalb den Standort und nicht die
Koordinate.

**Das Risiko, benannt:** die Station steht nicht am Haus. Für den Reiter
„Analyse" ist das in Ordnung (Tagesmittel über ein Tal ändern sich über
drei Kilometer wenig); für eine Steuerung später ist der **Prognosepunkt**
die bessere Quelle, weil er am Hotelstandort gerechnet wird.

### Was bei Ausfall passiert — und was nicht

**Die Heizung hängt an keinem dieser Werte.** Sie regelt gegen Messwerte
aus dem Haus, und das bleibt so, bis der Algorithmus kommt (Spezifikation
E). Fällt die Wetterquelle aus:

* Der Task schreibt eine Protokollzeile (`wetter_messwerte_ausfall` bzw.
  `wetter_prognose_ausfall`) und endet ohne Fehler.
* **Kein Alarm, keine Mail.** Ein Melder für eine Datenquelle, die heute
  nichts steuert, wäre ein Melder, den niemand braucht und den nach drei
  Wochen jeder übergeht (§5.79).
* Der nächste Lauf holt dieselbe Spanne erneut. Jeder Lauf fragt die
  letzten `WETTER_RUECKBLICK_H` Stunden (Vorgabe 6) ab, und der `UPSERT`
  füllt Lücken je Spalte mit `COALESCE` — **eine Lücke heilt damit von
  selbst**, solange die Quelle innerhalb dieses Fensters zurückkommt.
* Eine Station, die schweigt, hält die zweite nicht auf: die Stationen
  werden einzeln abgefragt und einzeln gefangen.

**Was dafür überwacht wird, ist die Wirkung** (§5.76): wie viele Tage
Wetter vorliegen, steht im Reiter „Analyse" im Kasten oben. Bleibt die
Zahl stehen, sieht man es dort — und nicht an einem grünen Task-Status.
Unter `WETTER_MIN_TAGE` (Vorgabe 14) zeigt die Seite „sammelt Daten", und
die wetterabhängigen Auffälligkeiten (Regel 6 und 20) urteilen nicht.

### Nachsehen, ob Wetter ankommt

**SSH (Server, root):**

```bash
docker compose -f /opt/heizung-sonnblick/infra/deploy/docker-compose.prod.yml \
  exec -T db psql -U heizung -d heizung -c \
  "SELECT station_id, count(*) AS messwerte,
          count(global_radiation_wm2) AS mit_strahlung,
          max(time) AS letzte
     FROM weather_observation GROUP BY 1 ORDER BY 1;"
```

Erwartet: zwei Zeilen; `letzte` nicht älter als etwa 20 Minuten (zwei
Takte); `mit_strahlung` **nur** bei der Strahlungsstation von null
verschieden — bei `11144` ist 0 der richtige Wert und kein Befund.

Die Prognose:

```bash
docker compose -f /opt/heizung-sonnblick/infra/deploy/docker-compose.prod.yml \
  exec -T db psql -U heizung -d heizung -c \
  "SELECT ref_time, count(*) AS stunden, min(valid_time), max(valid_time)
     FROM weather_forecast GROUP BY 1 ORDER BY 1 DESC LIMIT 3;"
```

Erwartet: der jüngste Lauf nicht älter als etwa 3,5 Stunden, 50 bis 61
Stunden je Lauf. **Ein Lauf wird nie nachgebessert** (`DO NOTHING`): was
er sagte, bleibt, was er sagte — nur so ist später zu messen, wie gut er
war.

Die Tasks im Protokoll:

```bash
docker logs deploy-celery_worker-1 --tail 200 2>&1 | grep -E "wetter_(messwerte|prognose)"
```

### Heizgradtage: HGT 20/12, österreichische Definition

Ein **Heiztag** ist ein Tag mit Außen-Tagesmittel **unter 12 °C**; die
Heizgradtage eines solchen Tages sind **20 °C minus Tagesmittel**,
Einheit Kelvintage (Kd). An milden Tagen null.

Die Zahlen stehen als `HEIZGRENZE_C` und `RAUMTEMPERATUR_NORM_C` in den
Einstellungen, nicht im Code verstreut.

**Quellen** (geprüft am 05.12.2026):

* **ÖNORM B 8135** definiert HGT 20/12 für Österreich (die Norm selbst
  ist kostenpflichtig; die Definition ist in der Fachliteratur und in
  Hochschularbeiten wiedergegeben).
* **Energiebericht der Stadt Wien**, Abschnitt Klimabedingungen:
  `https://wien.gv.at/spezial/energiebericht/einflussfaktoren-auf-energiegrossen/klimabedingungen/`
  — nennt Heizgradtage mit Heizgrenze 12 °C und Raumtemperatur 20 °C.
* **energiesparhaus.at**, Fachbegriff „HGT":
  `https://energiesparhaus.at/fachbegriffe/hgt.htm`.
* **Land Niederösterreich** veröffentlicht HGT-20/12-Reihen je Bezirk.

**Nicht verwendet: VDI 2067.** Die deutsche Richtlinie rechnet mit
Heizgrenze **15 °C** und liefert deshalb andere Zahlen. Wer die 12 für
einen Tippfehler hält und sie „korrigiert", rechnet eine andere Größe und
vergleicht sie dann mit österreichischen Reihen. Ein Test hält die 12
fest (`test_hausanalyse.py::test_heizgradtage_nach_oesterreichischer_definition`).

**Was nicht belegbar war:** die Seite von Statistik Austria zu
Heizgradtagen antwortete am 05.12.2026 mit **404**. Sie steht deshalb
nicht in der Liste — eine Quelle, die niemand öffnen kann, ist kein
Beleg (§5.68).

### Was hier nicht steht

**Kein Rückweg-Befehl**, weil es nichts abzuschalten gibt, das etwas
steuert: wer die Aufzeichnung stoppen will, nimmt die beiden
Beat-Einträge aus `celery_app.py` — und verliert damit nur die Analyse,
nicht die Heizung. **Keine Funkbefehle**: dieser Abschnitt berührt kein
Gerät.

**Querverweise:** §5.76 (Wirkung überwachen statt Mechanik — der Grund
gegen einen Wetter-Alarm), §5.79 (ein Melder, dem niemand glaubt), §5.53
(eine Wahrheit an einer Stelle — die Zeitzone steht in Migration `0045`
**und** in `rules.constants`, ein Test hält sie gegeneinander), §5.68
(Befund statt Behauptung — die Stationswahl ist gemessen, nicht
abgeleitet), §5.74 (Kalendertag-Strings nie durch `new Date()`),
`docs/specs/2026-12-05-analyse-tipps.md` (die Spezifikation),
`docs/status/2026-12-05-analyse-wetter.md`.

## 10bp. Die Abreise beendet die Übersteuerung (Schalter, Vorgabe an)

**Stand 10.12.2026: Vorgabe im Code auf `true`.** Bis zum 10.12. stand
sie auf `false` und dieser Abschnitt war die Anleitung zum Einschalten.
Der Befund liegt vor (unten), der Schalter ist an, und **auf dem Server
ist nichts zu tun** — die Vorgabe wirkt mit dem Ausrollen.

**Warum zusammen mit dem S1-Fix und nicht vorher.** Solange die Engine
keine Sollwerte sendet, ändert dieser Schalter nichts: er beendet die
Übersteuerung, und danach müsste ein Befehl hinausgehen. Eingeschaltet
und die Engine stumm wäre eine Änderung ohne Wirkung — und bei der
nächsten Durchsicht ein Schalter, von dem jemand annimmt, er sei
geprüft (§5.77).

**Was in der `.env` steht, gilt weiter und schlägt die Vorgabe.** Steht
auf dem Server `ABREISE_BEENDET_UEBERSTEUERUNG=false`, ist der Schalter
dort **aus**, auch nach diesem Ausrollen. Der erste Griff ist deshalb
`grep ABREISE /opt/heizung-sonnblick/infra/deploy/.env` — kommt nichts
zurück, gilt die Vorgabe `true`.

### Was er ändert

Ohne den Schalter endet eine Gast-Übersteuerung mit der Abreise **nur,
wenn danach nichts gebucht ist**. Liegt für das Zimmer eine weitere
Buchung vor — auch die Anreise desselben Tages um 14:00 —, wechselt das
Zimmer um 11:00 nicht auf „frei", sondern auf „reserviert", und die
Übersteuerung bleibt bis zum Ende ihrer eigenen 24 Stunden stehen. Die
Engine wendet sie an, ohne nach dem Status zu fragen: freies Zimmer auf
dem Wunschwert des abgereisten Gastes, Ventil offen.

Mit dem Schalter greifen beide Abreise-Haken auch beim Wechsel von
„belegt" auf „reserviert" — die Übersteuerungen werden widerrufen, und
eine Gast-Sperre, die „bis Check-out" gesetzt war, endet.

Der Befund mit allen Fundstellen steht in
`docs/status/2026-12-09-anreise-abreise-untersuchung.md`.

### Der Befund, auf dem das Einschalten beruht

Dass der Code es zulässt, war bewiesen; dass es im Haus passiert ist,
sagt nur die Datenbank (§5.68). Gemessen am 09./10.12.2026:

* **Zimmer 310** — Gast dreht am 03.12. auf 25 °C, Abreise am 04.12.,
  der Widerruf greift ordentlich. Das **Gerät** steht bis zum 10.12. auf
  25,0 °C, auch im freien Zimmer. Der Widerruf allein reicht also nicht,
  es muss auch gesendet werden — daher der S1-Fix im selben Zug.
* **Ventilstunden in freien Zimmern nach der Abreise, sieben Tage:**
  889 Stunden ohne Übersteuerung gegen 52 mit einer. Die Übersteuerung
  ist damit **nicht** die Hauptursache — aber sie ist der Teil, der sich
  mit einem Schalter beheben lässt.

Die Abfrage, die diese Zahlen liefert, läuft weiter unverändert und ist
der Weg, sie später nachzurechnen:

```bash
docker exec -i deploy-db-1 psql -U heizung -d heizung -v ON_ERROR_STOP=1 -f - \
  < /opt/heizung-sonnblick/docs/sql/2026-12-09-anreise-abreise-befund.sql
```

Die Datei setzt in ihrer ersten Zeile `default_transaction_read_only =
on`: ein Schreibbefehl darin würde abgewiesen, nicht ausgeführt.

*ERWARTET für den belegten Fall:* in Block 2 eine Zeile mit
`source = device_manual`, `widerrufen_ort` leer und einer Zahl in
`stunden_nach_der_abreise`. Diese Zahl ist die Zeit, die das Zimmer nach
der Abreise auf dem Wunschwert des Vorgasts stand.

*Steht dort nichts*, ist diese Ursache ausgeschlossen, und der Schalter
hilft nicht — dann sagt Block 5, ob das Gerät den Sollwert nicht
übernommen hat (`bestaetigt_ort` leer) oder die Hysterese zurückgehalten
hat (Spalte `hysterese`).

### Einschalten — entfällt

Die Vorgabe im Code ist `true`; mit dem Ausrollen des S1-Fix ist der
Schalter an. Es ist **kein** Eintrag in der `.env` nötig und kein
Neustart von Hand — das Ausrollen rekreiert `api`, `celery_worker` und
`celery_beat` ohnehin (§0.3).

Nur falls auf dem Server eine Zeile steht, die ihn **aus**schaltet:

**SSH (Server, root):**

```bash
grep ABREISE /opt/heizung-sonnblick/infra/deploy/.env
```

*ERWARTET:* **nichts**, Status 1 — dann gilt die Vorgabe `true`. Steht
dort `...=false`, ist der Schalter aus; die Zeile ist dann mit dem
`sed`-Befehl aus dem Abschnitt *Der Rückweg* zu entfernen (derselbe
Befehl, umgekehrte Absicht), gefolgt vom `up -d` von dort.

### Prüfen, dass er wirkt

Der Schalter ist eine Einstellung der Anwendung; sie steht in der
Umgebung der Container:

```bash
docker exec deploy-api-1 printenv ABREISE_BEENDET_UEBERSTEUERUNG
```

*ERWARTET:* **nichts**, Status 1. Das ist seit dem 10.12.2026 der
Normalfall und bedeutet „der Schalter ist an“ — die Vorgabe steht im
Code, nicht in der Umgebung. `printenv` kann sie nicht zeigen.

**Was er stattdessen beweist:** steht dort `false`, ist der Schalter
**aus**, und die Umgebung schlägt die Vorgabe. Das ist der einzige Fall,
in dem dieser Befehl etwas sagt (§5.11: ein ausgeführter Befehl ist
kein Nachweis — hier ist eine leere Antwort keiner).

**Die Wirkung** zeigt sich erst bei der nächsten Abreise mit
Folgebuchung. Sie ist nicht am Schalter abzulesen, sondern an der
widerrufenen Zeile:

```bash
docker exec -i deploy-db-1 psql -U heizung -d heizung -c \
"SELECT r.number, m.source, m.revoked_at AT TIME ZONE 'Europe/Vienna' AS widerrufen_ort, m.revoked_reason
   FROM manual_override m JOIN room r ON r.id = m.room_id
  WHERE m.revoked_reason = 'auto_revoke_on_checkout'
    AND m.revoked_at > now() - interval '2 days'
  ORDER BY m.revoked_at DESC LIMIT 20;"
```

*ERWARTET nach dem ersten Abreisetag:* Zeilen mit `widerrufen_ort` um
11:00 Ortszeit. Vor dem Einschalten stehen dort **nur** Zimmer, die in
ein leeres Haus abgereist sind — der Vergleich der beiden Listen ist der
Nachweis, nicht die Zahl allein.

**Und die Kennzahl, die sinken muss.** Die widerrufene Zeile belegt, dass
der Haken greift; sie sagt nicht, dass es im Haus wärmer oder kälter
wird. Dafür steht der Unterreiter **Analyse → Auffälligkeiten**, und
zwei Karten dort sind die Wirkung dieses Schalters:

| Karte | Stand 09.12.2026, vor dem Schalter |
|---|---|
| „Heizt nach der Abreise weiter" (`nach_abreise_warm`) | **31 Zimmer** |
| „Frei, aber Ventil offen" (`frei_ventil_offen`) | **23 Zimmer** |

*ERWARTET:* Die Zimmerzahl beider Karten geht zurück — nicht auf null.
Was bleibt, hat eine andere Ursache: ein Gerät, das den Sollwert nicht
übernimmt, oder ein zu warm eingestellter Frei-Sollwert (Block 5 der
Abfrage trennt das).

**Der Stand von vorher gehört aufgeschrieben, bevor der Schalter kommt.**
Die beiden Karten zeigen den heutigen Stand, nicht den von letzter
Woche; ohne notierte Ausgangszahl ist hinterher nicht zu sagen, ob der
Rückgang vom Schalter kommt oder vom Wetter. Die Zahlen oben sind die
Messung des Betreibers vom 09.12.2026 — wer später einschaltet, nimmt
eine eigene (§5.76: die Wirkung überwachen, nicht die Mechanik).

Die Kachel **„Aktive Übersteuerungen"** auf dem Dashboard sinkt
ebenfalls, und zwar sofort nach dem ersten Abreisetag. Sie ist der
schnellere, aber schwächere Melder: sie zählt auch Übersteuerungen in
belegten Zimmern, die hier nichts zu suchen haben.

**Was dabei *nicht* passiert:** der Widerruf sendet nichts von sich aus.
Er ändert den Sollwert der nächsten Engine-Bewertung, und die entscheidet
über einen Downlink wie immer — mit Hysterese, Entprellen und Bestätigung
(§0 S4). Wer unmittelbar nach dem Einschalten eine Welle von Downlinks
erwartet, erwartet das Falsche; sie kommen über die nächste Stunde
verteilt, je Gerät einmal.

### Der Rückweg

**Seit dem 10.12.2026 geht der Rückweg über die `.env`**, nicht mehr
über das Löschen einer Zeile: die Vorgabe im Code ist `true`, also muss
ein `false` dort **hinein**, um ihn auszuschalten.

```bash
printf 'ABREISE_BEENDET_UEBERSTEUERUNG=false\n' >> /opt/heizung-sonnblick/infra/deploy/.env
docker compose -f /opt/heizung-sonnblick/infra/deploy/docker-compose.prod.yml up -d api celery_worker celery_beat
docker exec deploy-api-1 printenv ABREISE_BEENDET_UEBERSTEUERUNG
```

*ERWARTET:* der letzte Befehl gibt `false` zurück. Damit verhält sich
das System buchstäblich wie vor dem Einschalten — das ist als Test
abgesichert (`test_abreise_schalter.py`, Abschnitt 2).

Und zurück zum eingeschalteten Zustand (die Zeile wieder heraus):

```bash
sed -i '/^ABREISE_BEENDET_UEBERSTEUERUNG=/d' /opt/heizung-sonnblick/infra/deploy/.env
docker compose -f /opt/heizung-sonnblick/infra/deploy/docker-compose.prod.yml up -d api celery_worker celery_beat
```

Das `-f` ist in beiden Richtungen nicht optional (§5.78).

**Was der Rückweg nicht zurücknimmt:** bereits widerrufene
Übersteuerungen bleiben widerrufen. Eine Übersteuerung ist der Wunsch
eines Gastes, der gegangen ist; sie wiederherzustellen wäre kein
Rückfall, sondern eine neue Entscheidung. Wer den Wert zurück will,
setzt ihn als neue Übersteuerung an der Rezeption.

### Querverweise

§0.3 (die Frage vor jedem Eingriff), §5.11 (ein ausgeführter Befehl ist
kein Nachweis), §5.68 (Behauptung gegen Befund — der Grund, warum die
Abfrage vor dem Schalter steht), §5.78 (`docker compose` ohne `-f`),
§10u (der Rückfallpunkt, falls mehr als dieser Schalter zurück muss).

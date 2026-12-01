#!/bin/bash
# Port 1883 nur fuer die Hotel-IP (01.12.2026). Vollstaendige Anleitung,
# Begruendung und Rueckweg: RUNBOOK Paragraph 10bn.
#
# ASCII-only, mit Absicht (CLAUDE.md Paragraph 5.3): dieses Skript wird
# unter Umstaenden aus PowerShell heraus auf den Server kopiert, und ein
# Bash-Skript mit BOM oder Umlauten bricht dort mit "/bin/bash: not found".
#
#   mqtt-firewall.sh anwenden              Regeln setzen
#   mqtt-firewall.sh anwenden waechter     setzen, 2 min warten, pruefen,
#                                          bei Stille selbst zuruecknehmen
#   mqtt-firewall.sh pruefen               laeuft der Datenweg? (Paragraph 5.0a)
#   mqtt-firewall.sh zeigen                Regeln, Zaehler, ufw, Listener
#   mqtt-firewall.sh zuruecknehmen         EIN Befehl zurueck
#
# WARUM DOCKER-USER UND NICHT ufw:
# Der Port ist ein **veroeffentlichter Container-Port**. Verkehr von
# aussen wird in `nat/PREROUTING` auf die Container-Adresse umgeschrieben
# und laeuft danach durch FORWARD -- also durch `DOCKER-USER`, nicht durch
# INPUT. Die ufw-Regeln haengen an INPUT und entscheiden diesen Verkehr
# deshalb nicht. Belegt am 07.11.2026: genau eine Regel in `DOCKER-USER`
# (`-i eth0 -p tcp --dport 1883 -j DROP`) hat die Anlage 31 Minuten
# stillgelegt, waehrend die ufw-Regel unveraendert "ALLOW IN Anywhere"
# sagte (`docs/status/2026-11-07-vorfall-1883-sperre.md`). Die Gegenprobe
# liefert `zeigen`: der Zaehler der Hotel-Regel laeuft hoch, der der
# ufw-Regel auf 1883 bleibt stehen.

set -euo pipefail

#: Kennzeichen an jeder eigenen Regel. Damit sind sie zu finden und --
#: wichtiger -- einzeln zu loeschen, ohne fremde Regeln in `DOCKER-USER`
#: anzufassen.
MARKE="mqtt-hotel"

#: Der Port. Als Variable, damit er nicht sechsmal im Text steht.
PORT=1883

#: Die EINE Stelle, an der die Hotel-IP steht. Im Repo liegt
#: `mqtt-firewall.default.example` mit einem Platzhalter; der echte Wert
#: steht auf dem Server.
KONFIG="${MQTT_FIREWALL_KONFIG:-/etc/default/mqtt-firewall}"

#: Fuer die Tests austauschbar. Im Betrieb die echten Programme.
IPTABLES="${IPTABLES:-iptables}"
IP6TABLES="${IP6TABLES:-ip6tables}"
DOCKER="${DOCKER:-docker}"

#: Das Verzeichnis mit `.env` und der Compose-Datei (fuer `pruefen`).
DEPLOY_DIR="${DEPLOY_DIR:-$(cd "$(dirname "$0")" && pwd)}"

#: Wartezeit des Waechters. Zwei Minuten, weil in dieser Zeit normal rund
#: zwanzig Meldungen ankommen -- die Begruendung steht in Paragraph 5.0a,
#: und sie ist auch die Grenze, bis zu der der Puffer des UG65 die Luecke
#: nach einem Rueckweg noch gedeckt hat.
WARTEN_S="${WARTEN_S:-120}"

meldung() { printf '%s\n' "$*"; }
fehler() { printf 'FEHLER: %s\n' "$*" >&2; exit 1; }

lade_konfig() {
  if [ -r "$KONFIG" ]; then
    # shellcheck disable=SC1090
    . "$KONFIG"
  fi
  HOTEL_IP="${HOTEL_IP:-}"
  WAN_IF="${WAN_IF:-}"

  if [ -z "$HOTEL_IP" ]; then
    fehler "HOTEL_IP ist nicht gesetzt. Erwartet in $KONFIG -- Vorlage:
  infra/deploy/mqtt-firewall.default.example
Die IP, mit der sich das Gateway anmeldet, steht im Mosquitto-Log:
  docker logs deploy-mosquitto-1 2>&1 | grep \"u'gateway-ug65'\" | tail -3"
  fi

  # Eine Adresse mit Tippfehler sperrt das Gateway aus und ist der
  # teuerste Fehler dieses Skripts. Deshalb wird sie geprueft, bevor
  # irgendeine Regel gesetzt wird -- und zwar auf die Form, nicht auf
  # Erreichbarkeit: ein Ping sagt nichts darueber, ob das Gateway von
  # dort kommt.
  if ! printf '%s' "$HOTEL_IP" | grep -Eq '^([0-9]{1,3}\.){3}[0-9]{1,3}$'; then
    fehler "HOTEL_IP='$HOTEL_IP' ist keine IPv4-Adresse."
  fi

  if [ -z "$WAN_IF" ]; then
    WAN_IF="$(ip -4 route show default 2>/dev/null | awk '{print $5; exit}' || true)"
  fi
  [ -n "$WAN_IF" ] || fehler "Kein Interface fuer die Standardroute gefunden. WAN_IF in $KONFIG setzen."
}

kette_da() {
  "$1" -S DOCKER-USER >/dev/null 2>&1
}

# Loescht die eigenen Regeln -- und nur die. Rueckwaerts ueber die
# Zeilennummern, weil jede Loeschung die folgenden verschiebt (dieselbe
# Falle wie bei `ufw delete`, RUNBOOK Paragraph 10bi 2b).
loesche_marke() {
  local bin="$1" nummer
  kette_da "$bin" || return 0
  while :; do
    nummer="$("$bin" -L DOCKER-USER -n --line-numbers 2>/dev/null \
      | awk -v marke="$MARKE" '$0 ~ marke {print $1; exit}' || true)"
    [ -n "$nummer" ] || break
    "$bin" -D DOCKER-USER "$nummer"
  done
}

anwenden() {
  lade_konfig
  kette_da "$IPTABLES" || fehler "Die Kette DOCKER-USER gibt es nicht. Laeuft Docker?"

  loesche_marke "$IPTABLES"

  # Die Reihenfolge ist die ganze Logik: erlauben vor sperren. Eingefuegt
  # wird deshalb **rueckwaerts** -- `-I ... 1` schiebt jede neue Regel vor
  # die vorige.
  #
  # `-j RETURN` und nicht `-j ACCEPT`: RETURN gibt das Paket an FORWARD
  # zurueck, wo Dockers eigene Ketten es wie bisher behandeln. ACCEPT
  # wuerde FORWARD beenden und damit eine Entscheidung treffen, die
  # Docker gehoert. Wir erlauben hier nichts Neues, wir nehmen nur die
  # Sperre nicht.
  "$IPTABLES" -I DOCKER-USER 1 -i "$WAN_IF" -p tcp --dport "$PORT" \
    -m comment --comment "$MARKE" -j DROP
  "$IPTABLES" -I DOCKER-USER 1 -i "$WAN_IF" -p tcp --dport "$PORT" -s "$HOTEL_IP" \
    -m comment --comment "$MARKE" -j RETURN

  # IPv6: nur sperren, keine Ausnahme. Das Gateway kommt ueber IPv4
  # (belegt am 07.11.2026 an der Verbindungszeile mit IPv4-Adresse), ein
  # Loch fuer IPv6 haette also keinen Nutzer. Fehlt die Kette, verwaltet
  # dieser Docker kein ip6tables -- dann gibt es auch keine
  # IPv6-Veroeffentlichung, und es ist nichts zu sperren.
  if kette_da "$IP6TABLES"; then
    loesche_marke "$IP6TABLES"
    "$IP6TABLES" -I DOCKER-USER 1 -i "$WAN_IF" -p tcp --dport "$PORT" \
      -m comment --comment "$MARKE" -j DROP
  else
    meldung "Hinweis: ip6tables kennt keine Kette DOCKER-USER -- dieser Docker"
    meldung "         verwaltet kein IPv6, es ist nichts zu sperren. Gegenprobe:"
    meldung "         ss -ltn | grep :$PORT"
  fi

  meldung ""
  meldung "Gesetzt. Nur $HOTEL_IP darf von aussen auf $PORT (Interface $WAN_IF)."
  meldung ""
  zeige_regeln
  meldung ""
  meldung "JETZT, innerhalb von zwei Minuten (Paragraph 5.0a):"
  meldung "  $0 pruefen"
  meldung "Bleiben die Meldungen aus -- sofort und ohne weitere Diagnose:"
  meldung "  $0 zuruecknehmen"
}

zuruecknehmen() {
  loesche_marke "$IPTABLES"
  loesche_marke "$IP6TABLES"
  meldung "Zurueckgenommen. Port $PORT ist von aussen wieder fuer alle offen."
  meldung "Das ist der Zustand von vor dem 01.12.2026 -- kein Notbetrieb,"
  meldung "sondern der Stand, mit dem die Anlage seit Sprint 6 laeuft."
}

zeige_regeln() {
  meldung "--- iptables DOCKER-USER (eigene Regeln, mit Zaehlern) ---"
  "$IPTABLES" -L DOCKER-USER -n -v --line-numbers 2>/dev/null \
    | awk -v marke="$MARKE" 'NR<=2 || $0 ~ marke' || meldung "(keine Kette DOCKER-USER)"
  if kette_da "$IP6TABLES"; then
    meldung "--- ip6tables DOCKER-USER ---"
    "$IP6TABLES" -L DOCKER-USER -n -v --line-numbers 2>/dev/null \
      | awk -v marke="$MARKE" 'NR<=2 || $0 ~ marke'
  fi
}

zeigen() {
  zeige_regeln
  meldung ""
  meldung "--- ufw: entscheidet diesen Port NICHT (Paragraph 10bn) ---"
  if command -v ufw >/dev/null 2>&1; then
    if ufw status 2>/dev/null | grep -E "(^|[^0-9])$PORT([^0-9]|$)"; then
      meldung "^ Diese Zeile entscheidet den Port NICHT: ufw haengt an INPUT, der"
      meldung "  veroeffentlichte Container-Port laeuft durch FORWARD. Sie soll"
      meldung "  weg -- Begruendung und Befehl in Paragraph 10bn."
    else
      meldung "($PORT steht nicht in ufw. Richtig so -- ufw entscheidet ihn nicht."
      meldung " Das heisst NICHT, dass der Port geschlossen ist: wer darf, steht"
      meldung " oben in DOCKER-USER.)"
    fi
  else
    meldung "(ufw nicht installiert)"
  fi
  meldung ""
  meldung "--- wer horcht auf $PORT ---"
  ss -ltnp 2>/dev/null | grep ":$PORT" || meldung "(kein Listener gefunden)"
}

pruefen() {
  local anmeldungen messwerte status=0

  meldung "--- Anmeldungen des Gateways in den letzten 5 Minuten ---"
  anmeldungen="$($DOCKER logs deploy-mosquitto-1 --since 5m 2>&1 \
    | grep -c "u'gateway-ug65'" || true)"
  meldung "u'gateway-ug65' im Mosquitto-Log: $anmeldungen"
  meldung "(0 ist hier KEIN Befund: eine stehende Sitzung erzeugt keine"
  meldung " Logzeile. Entscheidend ist die Zahl darunter.)"

  meldung ""
  meldung "--- Messwerte der letzten 2 Minuten ---"
  messwerte="$(cd "$DEPLOY_DIR" && $DOCKER exec -i deploy-db-1 psql \
    -U "$(grep '^POSTGRES_USER=' .env | cut -d= -f2-)" \
    -d "$(grep '^POSTGRES_DB=' .env | cut -d= -f2-)" \
    -P pager=off -tAc \
    "SELECT count(*) FROM sensor_reading WHERE time > now() - interval '2 minutes';" \
    2>/dev/null | tr -d '[:space:]' || true)"
  meldung "Meldungen: ${messwerte:-?} (erwartet: rund 20)"

  meldung ""
  if [ "${messwerte:-0}" = "0" ] || [ -z "${messwerte:-}" ]; then
    meldung "KEINE MESSWERTE. Sofort zurueck, ohne weitere Diagnose:"
    meldung "  $0 zuruecknehmen"
    status=2
  else
    meldung "Der Datenweg laeuft."
  fi
  meldung ""
  zeige_regeln
  return $status
}

waechter() {
  anwenden
  meldung ""
  meldung "Waechter: ${WARTEN_S}s warten, dann pruefen. Bei Stille nehme ich"
  meldung "die Regeln selbst zurueck -- die Anlage hat Vorrang vor der Sperre."
  sleep "$WARTEN_S"
  if pruefen; then
    meldung ""
    meldung "Waechter: in Ordnung, die Regeln bleiben."
  else
    meldung ""
    meldung "Waechter: keine Messwerte -- nehme zurueck."
    zuruecknehmen
    meldung "Zurueckgenommen. Ursache mit laufender Anlage suchen (Paragraph 5.0a)."
    return 2
  fi
}

case "${1:-}" in
  anwenden)
    if [ "${2:-}" = "waechter" ]; then waechter; else anwenden; fi
    ;;
  zuruecknehmen) zuruecknehmen ;;
  zeigen) zeigen ;;
  pruefen) pruefen ;;
  *)
    meldung "Aufruf: $0 {anwenden [waechter]|pruefen|zeigen|zuruecknehmen}"
    exit 64
    ;;
esac

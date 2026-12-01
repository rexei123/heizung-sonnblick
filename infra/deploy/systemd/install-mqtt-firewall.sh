#!/bin/bash
# Installiert die 1883-Sperre als systemd-Unit (01.12.2026).
# Einmal ausfuehren, nachdem /opt/heizung-sonnblick ausgecheckt ist.
# Analog zu install-backup-timer.sh.
#
# **Dieses Skript setzt keine Regel.** Es legt die Unit ab, schaltet sie
# ein (`enable`, ohne `--now`) und hoert auf. Die erste Anwendung ist ein
# Handgriff mit einer Pruefung binnen zwei Minuten daneben -- RUNBOOK
# Paragraph 10bn, Paragraph 5.0a. Ein Installationsskript, das im selben
# Lauf den Datenweg des Gateways einschraenkt, waere genau der Griff, der
# am 07.11.2026 31 Minuten gekostet hat.

set -euo pipefail

SRC_DIR="$(cd "$(dirname "$0")" && pwd)"
KONFIG=/etc/default/mqtt-firewall

cp "$SRC_DIR/heizung-mqtt-firewall.service" /etc/systemd/system/
chmod +x /opt/heizung-sonnblick/infra/deploy/mqtt-firewall.sh

if [ ! -e "$KONFIG" ]; then
  cp "$SRC_DIR/../mqtt-firewall.default.example" "$KONFIG"
  chmod 600 "$KONFIG"
  echo "WARNUNG: $KONFIG neu angelegt und enthaelt den PLATZHALTER"
  echo "         203.0.113.1. Vor dem ersten Anwenden die echte Hotel-IP"
  echo "         eintragen -- das Skript weigert sich nicht gegen einen"
  echo "         falschen Wert, nur gegen einen fehlenden."
else
  echo "$KONFIG ist vorhanden und wird nicht angefasst."
fi

systemctl daemon-reload
systemctl enable heizung-mqtt-firewall.service

echo
echo "Unit installiert und eingeschaltet, aber NICHT gestartet."
echo "Aktuell gesetzte Regeln (sollte leer sein):"
/opt/heizung-sonnblick/infra/deploy/mqtt-firewall.sh zeigen || true
echo
echo "Naechster Schritt -- mit der Pruefung daneben (Paragraph 10bn):"
echo "  grep HOTEL_IP $KONFIG"
echo "  systemctl start heizung-mqtt-firewall    # oder: mqtt-firewall.sh anwenden waechter"
echo "  /opt/heizung-sonnblick/infra/deploy/mqtt-firewall.sh pruefen"
echo
echo "Rueckweg, sofort:   mqtt-firewall.sh zuruecknehmen"
echo "Rueckweg, haltbar:  systemctl stop heizung-mqtt-firewall"

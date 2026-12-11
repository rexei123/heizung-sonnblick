# 11.12.2026 — Ventil dauerhaft offen: vier Geräte, und es ist nicht die Steuerung

**Stand:** Befund. Kein Funkbefehl gesendet, keine Server-Änderung.
**Anlass:** Zusatzauftrag des Betreibers vom 11.12.2026 zu PR #469, Punkt 8
aus dem S1-Auftrag vom 10.12.2026.

## Die Lage, wie sie der Betreiber gemessen hat

Vier Geräte melden seit mindestens sieben Tagen ein Ventil von
durchgehend 100 % (min = max = 100), während der Istwert 4 bis 15 K
über dem Sollwert liegt:

| Zimmer | Etikett | Zone |
|---|---|---|
| 215 | 065 | Kinderzimmer |
| 306 | 080 | Kinderzimmer |
| 404 | 098 | Schlafzimmer |
| 103 | 015 | Bad |

Für 103 liegen die Rohwerte vor: `motor_position` 0, `motor_range` 492,
beide konstant, Kalibrierung in Ordnung. Nach der Codec-Rechnung
(`infra/chirpstack/codecs/mclimate-vicki.js:199-203`) ist
`Ventil = (1 - position/range) * 100`; `position = 0` heißt **ganz
offen**. Ein konstanter Wert heißt: der Motor hat sich in diesem
Zeitraum nicht bewegt.

Im Zielwert-Modus (`01`) ist das unmöglich. Dort regelt das Gerät
selbst gegen seinen eigenen gemeldeten Sollwert, und der liegt deutlich
unter dem Istwert.

## Die Ursache ist nicht diese Software — und das ist belegbar, nicht geschätzt

Ein Vicki steht im Handmodus (`00`), wenn ihm das jemand per `0x0D00`
gesagt hat **oder** wenn es seine Werkseinstellung ist. Die
Hersteller-Doku (`docs/vendor/mclimate-vicki/02-operational-modes.md`)
nennt Handmodus als **Werkseinstellung bis Firmware 3.4** und
Zielwert-Modus ab 3.5.

Gesagt haben kann es diese Software nicht:

* **Genau eine Stelle im ganzen Repo** veröffentlicht auf
  `application/{app}/device/{eui}/command/down`:
  `backend/src/heizung/services/downlink_adapter.py`. Geprüft am
  11.12.2026 über alle `.py`, `.sh` und `.js` in `backend/`, `scripts/`,
  `infra/` und `chirpstack-tools/`; der zweite Treffer ist
  `config.py` (dort steht das Topic-Muster als Einstellung).
* Die **vollständige** Befehlsliste dieses Moduls ist
  `0x51` (Sollwert, Zeile 52), `0x04` (Firmware, 53), `0x45`/`0x46`
  (Fenstererkennung, 54/55), `0x08`/`0x15` (Temperaturgrenzen, 274/275),
  `0x07`/`0x14` (Kindersicherung, 354/355).
* `send_raw_downlink` kann beliebige Bytes senden, und seine Aufrufer
  sind abzählbar: die typisierten Hüllen oben und
  `services/relay_adapter.py`. Letzteres sendet an **Relais**, nicht an
  Thermostate.
* Der Codec kann die Bytes auch nicht bauen: `encodeDownlink` in
  `infra/chirpstack/codecs/mclimate-vicki.js` kennt kein `0x0D`,
  `0x2D`, `0x31`, `0x4E`, `0x4F` oder `0x03`.

**`0x0D`, `0x2D`, `0x31`, `0x4E`, `0x4F` und `0x03` sind an keinen Vicki
gegangen, weil dieses System sie nicht senden kann.** Das ist eine
Aussage über den Code, und der Code liegt vor — anders als eine Aussage
über den Server, die einen Diagnose-Output bräuchte (§5.68).

Bleibt die Werkseinstellung. Die Probe dafür ist die Firmware: stehen
genau diese vier Geräte auf 3.4 oder darunter und die übrigen darüber,
ist die Sache erklärt. Stehen alle auf derselben Firmware, ist sie es
**nicht**, und dann bleibt als Erklärung ein mechanischer Grund
(Ventilstößel klemmt, Adapter sitzt nicht) — denn ein Motor, der sich
bei konstantem `motor_range` nicht bewegt, ohne dass das Gerät
Kalibrierungsfehler meldet, ist in beiden Fällen kein Softwarebefund.
Block E der Abfrage stellt genau diese Frage.

## Der Boost ist es nicht — aber er hat seit dem 28.11. nicht aufgehört

Der Auftrag fragt nach den Downlinks des Boosts bei Start und Ende.
Antwort mit Fundstelle:

**Der Boost sendet gar nichts.** `POST .../boost`
(`backend/src/heizung/api/v1/overrides.py:378-430`) schreibt **eine
Zeile** `manual_override` und sonst nichts — kein Downlink, weder
direkt noch über den Adapter. Der Sollwert geht beim nächsten
Engine-Tick hinaus (spätestens 60 s), wie jeder andere auch.

**Das Ende ist kein Ereignis, sondern ein Ablauf.** Es gibt keinen
Downlink „Boost aus". Läuft `expires_at` ab, sieht Layer 3 die
Übersteuerung beim nächsten Tick nicht mehr, die Engine rechnet den
normalen Sollwert und sendet ihn. `cleanup_expired_overrides`
(`backend/src/heizung/tasks/override_cleanup_tasks.py`) setzt täglich
nur `revoked_at` fürs Audit; gesteuert wird daran nichts.

**Und damit zur Frage, ob das Ende über den sperrenden Pfad lief: ja.**
`engine_tasks.py:1228-1240` umgeht das Entprellen genau für drei
Fälle — Boost-**Start**, Re-Sync nach Neustart, Abgleich. Das
Boost-**Ende** ist keiner davon; es ist eine gewöhnliche
Sollwert-Änderung und ging durch das Entprellen.

> **Jedes Boost-Ende zwischen dem 28.11. und dem 10.12.2026 wurde nicht
> zugestellt.** Das Zimmer blieb auf dem Boost-Wert, bis jemand von Hand
> eingriff. Das ist dieselbe Ursache wie der Hauptbefund und kein
> zweiter Fehler: der Weg zurück lief durch die Sperre.

**Kein zusätzlicher Fix in #469.** Der S1-Fix behebt genau diesen Weg;
nach dem Ausrollen kommt das Boost-Ende spätestens ein Fenster (60 s)
nach Ablauf heraus. Das Ende zusätzlich am Entprellen vorbeizuführen
wäre ein vierter Sonderpfad für eine Verzögerung von einer Minute, und
§0 S6 verlangt dafür eine Begründung, die es hier nicht gibt. Der neue
Wächter „Engine sendet nicht" aus #469 deckt den Fall mit ab: ein
Zimmer, das nach einem Boost auf dem falschen Wert steht, weicht vom
Engine-Soll ab und wird gemeldet.

## Was die Datenbank über Downlinks nicht weiß

Der Auftrag fragt nach „jeder control_command bzw. ChirpStack-Downlink
mit Zeit, Quelle, Befehls-Byte und Payload in Hex". Befehls-Byte und
Payload stehen in **keiner Tabelle dieser Datenbank**:

* `control_command` hat `id, issued_at, device_id, target_setpoint,
  reason, rule_context, sent_to_gateway_at, acknowledged_at` — einen
  Sollwert in Grad, kein Byte. Geschrieben wird sie an einer Stelle
  (`engine_tasks.py:1284`) und nur für Sollwerte.
* Die Payload entsteht erst in `downlink_adapter.send_setpoint` und
  wird nirgends abgelegt.
* Die Downlink-Historie führt **ChirpStack** in seiner eigenen
  Datenbank (Dienst `chirpstack-postgres`).

Die Abfrage liefert deshalb, was da ist: jeden Sollwert-Befehl der vier
Geräte mit Zeit, Quelle, Quittung und dem `0x51`-Byte, **nachgerechnet**
aus dem gespeicherten Grad-Wert — nicht ausgelesen. Dass die Rechnung
stimmt, steht im Code (`_build_setpoint_payload`) und ist seit Sprint
9.2 unverändert; dass sie eine Herleitung ist und keine Aufzeichnung,
steht im Kopf der Datei.

## Vorschlag zur Behebung — NICHT gesendet, wartet auf Freigabe

Erst lesen, dann stellen. Die Reihenfolge ist nicht Vorsicht, sondern
notwendig: `0x0D01` auf ein Gerät, das schon im Zielwert-Modus steht,
würde nichts erklären, und die vier würden weiter nicht regeln.

**Schritt 1 — Modus auslesen (vier Downlinks, keine Wirkung am Ventil):**

| Zimmer/Etikett | DevEUI | Payload | fPort | Was es tut |
|---|---|---|---|---|
| 215/065 | aus Block D | `18` | 1 | fragt den Betriebsmodus ab |
| 306/080 | aus Block D | `18` | 1 | dito |
| 404/098 | aus Block D | `18` | 1 | dito |
| 103/015 | `70b3d52dd30347ca` | `18` | 1 | dito |

Die Antwort `0x18{XX}` kommt mit dem nächsten Keepalive. **Sie landet
nicht in der Datenbank** — der Codec dekodiert sie nicht, und
`sensor_reading` hat keine Spalte dafür. Zu lesen ist sie im
Events-Tab des Geräts in der ChirpStack-Oberfläche.

**Schritt 2 — nur bei Antwort `1800`, und nur dann:**

| Payload | fPort | Was es tut |
|---|---|---|
| `0D01` | 1 | stellt auf Zielwert-Modus, das Gerät regelt wieder selbst |

Danach einen Sollwert nachschieben (`0x51`), damit das Gerät einen
Zielwert hat, auf den es regeln kann — der Re-Sync-Pfad
(`services/resync_flag`) tut das von selbst, wenn das Gerät neu startet,
aber ein Moduswechsel ist kein Neustart.

**`0x4F` ist in diesem Vorschlag absichtlich nicht enthalten.** Der
Auftrag nennt es als Alternative („`0x4F` mit Bereich 0–100 %"). Es
würde die Ventilöffnung von Hand setzen — also den Handmodus
**benutzen** statt ihn zu verlassen. Dann steuert der Server die
Motorstellung, dauerhaft, für jedes dieser Geräte, und die Steuerung
hätte eine zweite Betriebsart, die niemand überwacht und die dieses
Repo nicht senden kann, ohne dafür gebaut zu werden. Das ist der
teuerste Weg zum Ziel. `0x0D01` ist eine Zeile und stellt den Zustand
her, den alle anderen 65 Thermostate ohnehin haben.

**Was gegen „einfach senden" spricht, auch nach Freigabe:** steht die
Firmware dieser vier unter 3.5 (Block E), ist der Handmodus ihre
Werkseinstellung — dann kippt sie **jeder Batteriewechsel** zurück, und
der Moduswechsel ist eine Handlung, die sich wiederholt, bis sie jemand
in die Provisionierung einbaut. Das gehört dann in einen eigenen
Vorgang, nicht in #469.

## Die Abfrage

`docs/sql/2026-12-11-downlink-historie-vier-geraete.sql` — nur lesen,
`SET default_transaction_read_only = on` in der ersten Zeile, ASCII-only.
Geprüft am 11.12.2026 gegen ein echtes Postgres mit dem Schema auf
`head`: alle fünf Blöcke laufen durch.

| Block | Frage |
|---|---|
| A | jeder Sollwert-Befehl der vier Geräte, mit Zeit, Quelle, Payload, Quittung |
| B | Befehle je Gerät und Quelle — war jemand von Hand dran? |
| C | Motor-Rohwerte je Gerät und Tag — bewegt sich der Motor jemals? |
| D | Firmware, Inbetriebnahme, Montage-Bestätigung der vier |
| E | Firmware **aller** Thermostate — die eigentliche Probe |

## Offen, und zwar beim Betreiber

1. Die Abfrage laufen lassen. Block E entscheidet zwischen
   Werkseinstellung und Mechanik.
2. Freigabe für Schritt 1 (`0x18`, vier Downlinks). Ohne sie geht hier
   nichts hinaus.

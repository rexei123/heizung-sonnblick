"""Downlink-Adapter — sendet Vicki-Befehle via Mosquitto an ChirpStack.

Sprint 9.2 (2026-05-03): MQTT-Pfad fuer Setpoint (cmd 0x51) etabliert.
Sprint 9.11x.b (2026-05-10, AE-48): Hybrid-Helper-Architektur
    - ``send_raw_downlink``: generischer Low-Level (alle Commands)
    - ``send_setpoint``: 0x51-Wrapper (bestehender Vertrag, ruft intern
      ``send_raw_downlink``)
    - ``query_firmware_version``: 0x04 (FW-Get, asynchrone Antwort)
    - ``set_open_window_detection``: 0x45 (FW>=4.2, 0.1 °C-Resolution)
    - ``get_open_window_detection``: 0x46

ChirpStack v4 nimmt Downlinks ueber MQTT entgegen, Topic-Pattern:
    application/{ApplicationID}/device/{DevEUI}/command/down

Payload-Format (JSON):
    {
        "devEui": "<lowercase-hex>",
        "data": "<base64>",
        "fPort": 1,
        "confirmed": false
    }

ChirpStack v4 verlangt ``devEui`` im Payload (muss mit Topic-DevEUI
uebereinstimmen). Ohne dieses Feld verwirft ChirpStack den Downlink
mit ``Processing command error: Payload dev_eui does not match topic
dev_eui`` (Sprint 9.6 Live-Test-Fix, CLAUDE.md §5.13).

Spike 2026-05-02: 21°C-Setpoint kommt am Vicki-Drehring an, Vicki
bestaetigt mit fPort-2 0x52-Reply.
"""

from __future__ import annotations

import base64
import json
import logging
from decimal import ROUND_HALF_UP, Decimal

import aiomqtt

from heizung.config import get_settings
from heizung.rules.constants import FROST_PROTECTION_C

logger = logging.getLogger(__name__)

# Vicki Hardware-Limit: Setpoint nur in 1.0-Schritten. Engine quantisiert
# auf int. Adapter validiert nochmal — wer hier mit float ankommt, hat
# einen Engine-Bug.
MIN_SETPOINT_C: int = int(FROST_PROTECTION_C)
MAX_SETPOINT_C: int = 30

VICKI_SETPOINT_COMMAND: int = 0x51
VICKI_FW_QUERY_COMMAND: int = 0x04
VICKI_OW_SET_COMMAND: int = 0x45
VICKI_OW_GET_COMMAND: int = 0x46

# 0x45-Encoding (Vendor-Doku docs/vendor/mclimate-vicki/01-open-window-detection.md):
# Byte 1 = enable/disable, Byte 2 = duration_min/5, Byte 3 = delta_c*10.
# duration_min muss durch 5 teilbar sein (5..1275 = 255*5), delta_c liegt
# zwischen 0.1 und 6.4 °C in 0.1-Schritten (0x01..0x40, da Byte = delta*10).
OW_DURATION_MIN_MIN: int = 5
OW_DURATION_MIN_MAX: int = 1275
OW_DURATION_STEP_MIN: int = 5
OW_DELTA_MIN_C: Decimal = Decimal("0.1")
OW_DELTA_MAX_C: Decimal = Decimal("6.4")


class DownlinkError(Exception):
    """Wird gehoben wenn Downlink semantisch falsch ist (out of range etc.)."""


def _encode_setpoint_payload(setpoint_c: int) -> bytes:
    """0x51 + 16-bit BE Setpoint*10 — Spike 2026-05-02 validiertes Format."""
    if not isinstance(setpoint_c, int):
        raise DownlinkError(f"setpoint muss int sein, ist {type(setpoint_c).__name__}")
    if setpoint_c < MIN_SETPOINT_C or setpoint_c > MAX_SETPOINT_C:
        raise DownlinkError(f"setpoint {setpoint_c} ausserhalb [{MIN_SETPOINT_C},{MAX_SETPOINT_C}]")
    raw = setpoint_c * 10
    return bytes([VICKI_SETPOINT_COMMAND, (raw >> 8) & 0xFF, raw & 0xFF])


def setpoint_bytes(setpoint_c: int) -> bytes:
    """Die Bytes des ``0x51``-Befehls, ohne zu senden.

    Oeffentlich aus demselben Grund wie ``ow_set_bytes`` und
    ``temp_range_bytes``: die Sollwert-Probe laeuft als Probelauf und
    nennt die Nutzlast, damit man vor einem Hardware-Eingriff sieht, was
    hinausgeht.
    """
    return _encode_setpoint_payload(setpoint_c)


def _encode_ow_set_payload(
    enabled: bool,
    duration_min: int,
    delta_c: Decimal,
) -> bytes:
    """0x45 + enable + duration_min/5 + delta_c*10 (FW>=4.2, 0.1 °C-Resolution).

    Range-Validation gegen Vendor-Spec: duration_min muss in
    {5, 10, ..., 1275} liegen, delta_c in [0.1, 6.4] °C in 0.1-Schritten.
    """
    if not isinstance(delta_c, Decimal):
        raise DownlinkError(f"delta_c muss Decimal sein, ist {type(delta_c).__name__}")
    if (
        duration_min < OW_DURATION_MIN_MIN
        or duration_min > OW_DURATION_MIN_MAX
        or duration_min % OW_DURATION_STEP_MIN != 0
    ):
        raise DownlinkError(
            f"duration_min muss in {{{OW_DURATION_MIN_MIN}, "
            f"{OW_DURATION_MIN_MIN + OW_DURATION_STEP_MIN}, ..., "
            f"{OW_DURATION_MIN_MAX}}} liegen, ist {duration_min}"
        )
    if delta_c < OW_DELTA_MIN_C or delta_c > OW_DELTA_MAX_C:
        raise DownlinkError(f"delta_c {delta_c} ausserhalb [{OW_DELTA_MIN_C}, {OW_DELTA_MAX_C}] °C")

    enabled_byte = 0x01 if enabled else 0x00
    duration_byte = duration_min // OW_DURATION_STEP_MIN
    delta_byte = int(delta_c.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP) * 10)
    return bytes([VICKI_OW_SET_COMMAND, enabled_byte, duration_byte, delta_byte])


def build_downlink_message(setpoint_c: int, dev_eui: str) -> str:
    """Bauen das ChirpStack-JSON. Public, damit Tests es ohne MQTT pruefen koennen.

    Sprint 9.11x.b: Bleibt als Setpoint-spezifischer Builder erhalten
    (0x51-Pfad). Generische Variante via ``_build_downlink_message_raw``.
    """
    payload_bytes = _encode_setpoint_payload(setpoint_c)
    return _build_downlink_message_raw(dev_eui, payload_bytes, fport=1, confirmed=False)


def _build_downlink_message_raw(
    dev_eui: str,
    payload_bytes: bytes,
    *,
    fport: int = 1,
    confirmed: bool = False,
) -> str:
    """Generischer JSON-Builder fuer beliebige Downlink-Bytes.

    ChirpStack v4 verlangt ``devEui`` im Payload (lowercase, muss mit
    Topic-DevEUI matchen). Sonst wird der Downlink verworfen
    (CLAUDE.md §5.13).
    """
    payload_b64 = base64.b64encode(payload_bytes).decode("ascii")
    return json.dumps(
        {
            "devEui": dev_eui.lower(),
            "data": payload_b64,
            "fPort": fport,
            "confirmed": confirmed,
        }
    )


def build_downlink_topic(dev_eui: str) -> str:
    """Topic-String fuer einen Downlink. Public fuer Tests."""
    settings = get_settings()
    # ChirpStack-Konvention: DevEUI lowercase im Topic.
    return settings.downlink_topic_template.format(
        app_id=settings.chirpstack_app_id,
        dev_eui=dev_eui.lower(),
    )


async def send_raw_downlink(
    dev_eui: str,
    payload_bytes: bytes,
    *,
    fport: int = 1,
    confirmed: bool = False,
) -> str:
    """Generischer MQTT-Publish auf ChirpStack-Downlink-Topic (AE-48).

    Eine Single-Source-of-Truth fuer den MQTT-Pfad. Wrapper (Setpoint,
    FW-Query, OW-Set/Get) bauen ihre Bytes und delegieren hierher —
    so wird MQTT-Mechanik nur einmal getestet.

    :return: Topic, auf den publiziert wurde (fuer Audit-Log).
    :raises aiomqtt.MqttError: bei MQTT-Verbindungs-/Publish-Fehler.
    """
    settings = get_settings()
    topic = build_downlink_topic(dev_eui)
    payload = _build_downlink_message_raw(dev_eui, payload_bytes, fport=fport, confirmed=confirmed)

    async with aiomqtt.Client(
        hostname=settings.mqtt_host,
        port=settings.mqtt_port,
        username=settings.mqtt_user,
        password=settings.mqtt_password,
        identifier=f"{settings.mqtt_client_id}-downlink",
    ) as client:
        await client.publish(topic, payload=payload, qos=1)

    logger.info(
        "downlink gesendet dev_eui=%s cmd=0x%02X topic=%s",
        dev_eui.lower(),
        payload_bytes[0] if payload_bytes else 0,
        topic,
    )
    return topic


async def query_firmware_version(dev_eui: str) -> str:
    """Sendet 0x04 — Vicki antwortet asynchron im naechsten Uplink mit
    Bytes ``0x04 {HW_major} {HW_minor} {FW_major} {FW_minor}`` (Vendor-
    Doku §04-commands-cheat-sheet). Codec emittiert dann
    ``firmware_version: "{FW_major}.{FW_minor}"``, MQTT-Subscriber
    schreibt das in ``device.firmware_version``.

    Kein confirmed-Flag — Antwort kommt als Uplink, nicht als ACK.
    """
    return await send_raw_downlink(dev_eui, bytes([VICKI_FW_QUERY_COMMAND]))


def ow_set_bytes(enabled: bool, duration_min: int, delta_c: Decimal) -> bytes:
    """Die Bytes des ``0x45``-Befehls, ohne zu senden.

    Oeffentlich, weil ein Werkzeug sie **vor** dem Senden zeigen will:
    ``scripts/fenstererkennung`` laeuft als Probelauf und nennt die
    Nutzlast, damit man vor einem Hardware-Eingriff sieht, was hinausgeht.
    Ein ungueltiger Wert scheitert damit am Werkzeug und nicht am Geraet.
    """
    return _encode_ow_set_payload(enabled, duration_min, delta_c)


async def set_open_window_detection(
    dev_eui: str,
    enabled: bool,
    duration_min: int,
    delta_c: Decimal,
) -> str:
    """Sendet 0x45 — aktiviert/deaktiviert Vicki-Open-Window-Algorithmus
    (FW>=4.2, 0.1 °C-Resolution-Variante, Vendor-Doku §01).

    :param enabled: True = OW-Detection an, False = aus.
    :param duration_min: Dauer der Ventil-Schliessung bei Erkennung
                         (5..1275 Min in 5-Min-Schritten).
    :param delta_c: Temperatur-Delta-Schwelle (0.1..6.4 °C). MUSS Decimal
                    sein — Float wird abgelehnt (CLAUDE.md §6).
    :raises DownlinkError: bei out-of-range duration_min oder delta_c.
    """
    payload_bytes = _encode_ow_set_payload(enabled, duration_min, delta_c)
    return await send_raw_downlink(dev_eui, payload_bytes)


async def get_open_window_detection(dev_eui: str) -> str:
    """Sendet 0x46 — Vicki antwortet asynchron mit dem aktuellen
    OW-Setting in Bytes ``0x46 {enabled} {duration_byte} {delta_byte}``
    (Vendor-Doku §04). MQTT-Subscriber loggt die Werte als strukturierten
    JSON-Eintrag (S6: Logger statt event_log-DB-Insert)."""
    return await send_raw_downlink(dev_eui, bytes([VICKI_OW_GET_COMMAND]))


# --- Temperaturgrenzen am Geraet (Sprint 23 T1, B-22-1) --------------------
#
# ``0x08`` setzt den Bereich, in dem das **Drehrad** die Zieltemperatur
# verstellen darf; ``0x15`` fragt ihn ab. Beide Grenzen sind ganze Grad
# Celsius **ohne** Offset und **ohne** Skalierung — anders als beim
# Sollwert (``0x51``), der mit zehn multipliziert wird.
#
# Quelle: docs.mclimate.eu, Vicki-Protokoll, „Limit target temperature
# range", abgerufen 21.10.2026. Belege der Doku: ``0x081018`` = 16/24 °C,
# Antwort ``0x15051E`` = 5/30 °C (die Werkseinstellung).
#
# **Die Grenze gilt nur fuer das Rad.** Downlink-Sollwerte duerfen
# darueber hinaus setzen (Hersteller-Aussage auf derselben Seite). Deshalb
# kollidiert sie nicht mit Layer 5: ein Frostschutz von 10 °C geht auch an
# ein Bad mit Untergrenze 18 durch. Das ist eine Aussage des Herstellers
# und keine Messung — sie wird am Geraet geprueft, bevor der Rollout
# laeuft (Pflicht-Stop, RUNBOOK §10ap).
VICKI_TEMP_RANGE_SET_COMMAND: int = 0x08
VICKI_TEMP_RANGE_GET_COMMAND: int = 0x15

#: Die Spanne, die das Geraet annimmt. Werkseinstellung ist 5/30; ein
#: Wert darueber oder darunter wird abgewiesen, statt ihn stillschweigend
#: zu beschneiden — wer 35 schickt, hat sich vertippt und soll es
#: erfahren.
TEMP_RANGE_MIN_C: int = 5
TEMP_RANGE_MAX_C: int = 30


def temp_range_bytes(min_c: int, max_c: int) -> bytes:
    """Die Bytes des ``0x08``-Befehls, ohne zu senden.

    Oeffentlich aus demselben Grund wie ``ow_set_bytes``: das Werkzeug
    laeuft als Probelauf und zeigt die Nutzlast, damit man vor einem
    Hardware-Eingriff sieht, was hinausgeht.
    """
    return _encode_temp_range_payload(min_c, max_c)


def _encode_temp_range_payload(min_c: int, max_c: int) -> bytes:
    """``0x08`` + untere + obere Grenze, je ganze °C.

    Keine Skalierung, kein Offset — das ist der Unterschied zum Sollwert,
    und er ist die Stelle, an der eine Verwechslung teuer waere: mit
    Faktor zehn waere aus 15/25 ein Wert von 150/250 geworden, und das
    Geraet haette ihn abgeschnitten oder verworfen, ohne es zu sagen.
    """
    if not isinstance(min_c, int) or not isinstance(max_c, int):
        raise DownlinkError(
            f"Grenzen muessen int sein, sind {type(min_c).__name__}/{type(max_c).__name__}"
        )
    if min_c < TEMP_RANGE_MIN_C or max_c > TEMP_RANGE_MAX_C:
        raise DownlinkError(
            f"Grenzen {min_c}/{max_c} ausserhalb [{TEMP_RANGE_MIN_C}, {TEMP_RANGE_MAX_C}] °C"
        )
    if min_c >= max_c:
        raise DownlinkError(f"untere Grenze {min_c} muss unter der oberen {max_c} liegen")
    return bytes([VICKI_TEMP_RANGE_SET_COMMAND, min_c, max_c])


async def set_temperature_range(dev_eui: str, min_c: int, max_c: int) -> str:
    """Sendet ``0x08`` — begrenzt den Bereich des Drehrads.

    :param min_c: untere Grenze in ganzen °C (>= 5).
    :param max_c: obere Grenze in ganzen °C (<= 30), ueber ``min_c``.
    :raises DownlinkError: bei Werten ausserhalb der Spanne oder
        vertauschten Grenzen.
    """
    return await send_raw_downlink(dev_eui, _encode_temp_range_payload(min_c, max_c))


async def get_temperature_range(dev_eui: str) -> str:
    """Sendet ``0x15`` — fragt die Grenzen am Geraet ab.

    Das Geraet antwortet asynchron mit ``0x15 <untere> <obere>``; der
    Codec legt sie als ``temp_range_min`` / ``temp_range_max`` in den
    ``object``-Block, der Subscriber schreibt sie nach
    ``sensor_reading``. Erst **diese** Antwort sagt, was am Geraet steht —
    was wir gesendet haben, steht in ``control_command`` und ist eine
    Absicht, keine Zusicherung.
    """
    return await send_raw_downlink(dev_eui, bytes([VICKI_TEMP_RANGE_GET_COMMAND]))


# --- Kindersicherung (Sprint 24, Paket E / S7) -----------------------------
#
# Hersteller-Doku, Abschnitt „Child lock", abgerufen 23.10.2026:
# ``0x07 01`` sperrt das Drehrad, ``0x07 00`` gibt es frei; ``0x14``
# liest den Zustand, und das Geraet meldet ihn ausserdem im Keepalive
# ueber das 0x80-Bit („A 0x80 flag in the keep-alive means the rotary
# encoder is disabled").
#
# **Warum ein Fuehler-Geraet sie braucht.** Eine unmontierte Vicki liegt
# im Raum und hat ein drehbares Rad. Ohne Sperre verstellt der erste
# Gast, der sie findet, einen Sollwert, den niemand umsetzt — das Geraet
# bekommt keine Downlinks mehr (S7), also bleibt die Drehung ohne
# Wirkung und erzeugt nur Verwirrung an der Anzeige des Geraets. Die
# Sperre ist deshalb Teil der Provisionierung, nicht eine Option.
VICKI_CHILD_LOCK_SET = 0x07
VICKI_CHILD_LOCK_GET = 0x14


async def set_child_lock(dev_eui: str, enabled: bool) -> str:
    """Sendet ``0x07`` — Drehrad sperren oder freigeben.

    ``confirmed=True``: das ist ein Provisionierungs-Schritt, und ein
    verlorener Frame wuerde eine Sperre vortaeuschen, die nicht sitzt.
    Die Bestaetigung des Stacks sagt, dass der Frame ankam — ob die
    Einstellung sitzt, sagt erst das 0x80-Bit im naechsten Keepalive
    (``sensor_reading.child_lock``). S7 verlangt beides.
    """
    payload = bytes([VICKI_CHILD_LOCK_SET, 0x01 if enabled else 0x00])
    return await send_raw_downlink(dev_eui, payload, confirmed=True)


async def get_child_lock(dev_eui: str) -> str:
    """Sendet ``0x14`` — Vicki antwortet mit dem naechsten Keepalive."""
    return await send_raw_downlink(dev_eui, bytes([VICKI_CHILD_LOCK_GET]))


# --- Betriebsmodus (11.12.2026, Befund „Ventil dauerhaft offen") ----------
#
# Hersteller-Doku ``docs/vendor/mclimate-vicki/02-operational-modes.md``
# (abgerufen 09.05.2026):
#
#   ``00`` Handbetrieb     -- der Server gibt die Motorstellung vor.
#                             **Werkseinstellung bis Firmware 3.4.**
#   ``01`` Zielwert        -- der Server gibt die Zieltemperatur, das
#                             Geraet regelt selbst. Werkseinstellung ab 3.5.
#   ``02`` Zielwert mit externem Fuehler.
#
#   Setzen: ``0x0D{XX}``.  Lesen: ``0x18`` -> Antwort ``0x18{XX}``.
#
# **Warum es diese zwei Befehle ueberhaupt gibt, und nur diese zwei.**
# Am 11.12.2026 melden vier Thermostate ein Ventil von durchgehend 100 %,
# waehrend ihr Istwert 4 bis 15 K ueber ihrem Sollwert liegt; bei einem
# ist belegt, dass die Motorstellung konstant 0 ist. Im Zielwert-Modus
# ist das unmoeglich. Dieses Repo hat den Modus nie gesetzt -- die
# vollstaendige Befehlsliste dieses Moduls kennt kein ``0x0D`` --, also
# steht er auf der Werkseinstellung, und die ist unter Firmware 3.5 der
# Handbetrieb.
#
# ``0x4F`` (Ventiloeffnung von Hand setzen) ist bewusst **nicht** hier.
# Es wuerde den Handbetrieb **benutzen** statt ihn zu verlassen: der
# Server muesste die Motorstellung dauerhaft fuehren, fuer jedes
# betroffene Geraet, und die Anlage haette eine zweite Betriebsart, die
# kein Melder ueberwacht. ``0x0D01`` stellt stattdessen den Zustand her,
# den die uebrigen Thermostate ohnehin haben (Paragraph 0 S6).
VICKI_MODE_GET_COMMAND: int = 0x18
VICKI_MODE_SET_COMMAND: int = 0x0D

#: Die drei Modi der Hersteller-Doku. Als Menge und nicht als
#: Zahlenbereich: ``03`` ist nicht „etwas dazwischen", sondern
#: undokumentiert, und ein undokumentierter Modus an einem Ventil in
#: einem belegten Zimmer ist kein Experiment, das dieses Modul anbietet.
VICKI_MODI: frozenset[int] = frozenset({0x00, 0x01, 0x02})

#: Der Modus, in dem ein Thermostat dieser Anlage laufen soll.
#:
#: **Ohne ``VICKI_``-Praefix, und das ist Absicht.** Der Praefix ist in
#: diesem Modul den **Befehlsbytes** vorbehalten: der Waechter-Test
#: ``test_jeder_befehl_den_wir_senden_hat_ein_zuhause``
#: (``infra/chirpstack/tests/``) zaehlt die gesendeten Befehle ueber
#: genau dieses Muster und verlangt fuer jeden eine bekannte
#: Antwort-Zuordnung. Dieser Wert ist aber kein Befehl, sondern die
#: **Nutzlast** von ``0x0D`` -- er stand kurzzeitig als
#: ``VICKI_MODUS_ZIELWERT`` hier und hat den Waechter zu Recht rot
#: gemacht (15.12.2026, CI zu PR #470).
MODUS_ZIELWERT: int = 0x01


def mode_set_bytes(modus: int) -> bytes:
    """Die Bytes des ``0x0D``-Befehls, ohne zu senden.

    Oeffentlich aus demselben Grund wie ``ow_set_bytes``: ein Plan oder
    ein Probelauf soll die Nutzlast **vor** dem Hardware-Eingriff nennen
    koennen. Ein ungueltiger Wert scheitert damit an dieser Funktion und
    nicht am Geraet.

    :raises ValueError: bei einem Modus, den die Hersteller-Doku nicht
        nennt.
    """
    if modus not in VICKI_MODI:
        raise ValueError(
            f"Betriebsmodus 0x{modus:02X} ist nicht dokumentiert; "
            f"erlaubt sind {sorted(f'0x{m:02X}' for m in VICKI_MODI)}"
        )
    return bytes([VICKI_MODE_SET_COMMAND, modus])


async def get_operational_mode(dev_eui: str) -> str:
    """Sendet ``0x18`` -- fragt den Betriebsmodus ab.

    **Ohne Wirkung am Ventil.** Der Befehl liest; das Geraet antwortet
    asynchron mit ``0x18{XX}``, angehaengt an einen seiner naechsten
    Uplinks (Class A, also wenn es selbst sendet).

    Nicht ``confirmed``: die Antwort kommt als Uplink, nicht als
    Bestaetigung des Stacks -- dieselbe Begruendung wie bei
    ``query_firmware_version``.

    **Wo die Antwort landet.** Der Codec dekodiert sie seit dem
    11.12.2026 zu ``operational_mode``; unabhaengig davon steht der
    Rohframe in ``sensor_reading.raw_payload``, und das zweite Byte ist
    der Modus. Der Rohweg ist der verlaesslichere: er braucht kein
    Einfuegen des Codecs in die ChirpStack-Oberflaeche (Paragraph 5.22).
    """
    return await send_raw_downlink(dev_eui, bytes([VICKI_MODE_GET_COMMAND]))


async def set_operational_mode(dev_eui: str, modus: int) -> str:
    """Sendet ``0x0D{XX}`` -- stellt den Betriebsmodus.

    ``confirmed=True``: derselbe Grund wie bei der Kindersicherung. Ein
    verlorener Frame wuerde einen Moduswechsel vortaeuschen, der nicht
    sitzt, und das Geraet regelte weiter nicht. Die Bestaetigung des
    Stacks sagt, dass der Frame ankam; ob der Modus sitzt, sagt erst ein
    erneutes ``0x18``. Beides ist noetig (Paragraph 0 S7).

    **Dieser Befehl aendert, wie das Geraet heizt.** Er ist hier, damit
    ein freigegebener Eingriff nicht als handgeschriebene Rohnutzlast
    laufen muss -- nicht, damit er beilaeufig gerufen wird. Es gibt
    keinen Endpunkt und keinen Task, der ihn aufruft.
    """
    return await send_raw_downlink(dev_eui, mode_set_bytes(modus), confirmed=True)


async def send_setpoint(dev_eui: str, setpoint_c: int) -> str:
    """Publiziert einen Setpoint-Downlink (0x51).

    Sprint 9.11x.b: refactored auf ``send_raw_downlink``. Verhalten
    identisch zu Sprint 9.2 — bestehender 0x51-Test bleibt gruen.

    :param dev_eui: 16-Hex DevEUI des Vicki-TRV.
    :param setpoint_c: ganzzahliger Soll-Setpoint in degC, Bereich
                       [FROST_PROTECTION_C, MAX_SETPOINT_C].
    :return: Topic, auf den publiziert wurde (fuer Audit-Log).
    :raises DownlinkError: bei ungueltigem Setpoint.
    :raises aiomqtt.MqttError: bei MQTT-Verbindungs-/Publish-Fehler.
    """
    payload_bytes = _encode_setpoint_payload(setpoint_c)
    return await send_raw_downlink(dev_eui, payload_bytes)

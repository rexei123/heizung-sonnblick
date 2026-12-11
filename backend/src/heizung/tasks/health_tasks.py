"""Sprint 11 T5 — Periodische Health-State-Berechnung (AE-53).

Celery-Beat triggert ``compute_health_state`` alle 5 min. Pro Device:
1. Basis-State aus ``last_uplink_age`` (MAX(sensor_reading.time)):
   - ``<= 2h`` healthy / ``2-24h`` degraded / ``> 24h`` silent / kein
     Reading => silent
2. Outlier-Check vs. Zone-Median (nur wenn Basis healthy UND Zone hat
   >= 2 weitere healthy-Devices mit frischem Reading): bei
   ``|device_temp - zone_median| > 7.0`` => suspicious.
3. Implausible-Counter aus Redis (Schwelle 10) => silent (Stufe-3-
   Trigger). Redis-Offline => Counter als 0 behandelt (defensive S5).

Pro Zone wird der Health-State aus den Device-States abgeleitet
(no_device / silent / degraded / healthy).

Beim Uebergang ``previous != silent`` -> ``new == silent`` wird ein
Eintrag in ``silent_transitions`` gesammelt (Mail-Stub-Input fuer T6).

Idempotenz: Wert-Vergleich vor Write (SQLAlchemy-Attribut-Tracking
schreibt kein UPDATE bei Identitaet). Selbe Konvention wie T4
``_mark_room_health_degraded``.

Source of Truth fuer Device-/Zone-Health: dieser Task. Engine-Tasks
duerfen Zonen nach Crash auf ``degraded`` setzen (T4 AE-54), aber nicht
auf ``healthy`` — der Rueckweg laeuft hier.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from statistics import median
from typing import Any

import redis
from sqlalchemy import select

from heizung.celery_app import app
from heizung.config import get_settings
from heizung.models import Device, HeatingZone, RelayReading, Room, SensorReading
from heizung.models.enums import DeviceKind
from heizung.models.global_config import GlobalConfig
from heizung.services import mail_status, redis_client, zonen_episode
from heizung.services.business_audit_service import record_business_action
from heizung.services.health_alerts import handle_silent_transitions
from heizung.tasks.engine_tasks import _task_session

logger = logging.getLogger(__name__)

# AE-53 Schwellen — Decimal/timedelta, keine Float-Vergleiche.
#
# Sprint 20e (T6): die beiden Altersschwellen stehen in den Settings
# (``health_healthy_max_age_h`` / ``health_degraded_max_age_h``, Muster
# AE-73) und nicht mehr hier. ``DEGRADED_MAX_AGE`` ist dabei von 24 h auf
# 3 h gewandert — der Funkstille-Alarm haengt an dieser Grenze.
OUTLIER_THRESHOLD_C: Decimal = Decimal("7.0")
IMPLAUSIBLE_THRESHOLD = 10
READING_FRESHNESS = timedelta(minutes=30)


#: Audit-Marke fuer eine Geraete-Mail, die wegen einer laufenden
#: Zonen-Episode unterblieb (27.11.2026). ``target_type`` ist die
#: **Zone**, nicht das Geraet: der Vorgang ist die Zone, und die Zeile
#: steht damit neben den ``RELAIS_ZONE_*``-Marken derselben Episode.
AUDIT_GERAETEMAIL_UNTERDRUECKT = "GERAETEMAIL_UNTERDRUECKT_ZONE_STUMM"


@app.task(name="heizung.tasks.health_tasks.compute_health_state")
def compute_health_state() -> dict[str, Any]:
    """Celery-Task-Wrapper. Beat-Schedule 5 min in celery_app.py."""
    return asyncio.run(_compute_health_state_async())


async def _read_implausible_counter(dev_eui: str) -> int:
    """Liest ``implausible:{dev_eui}``-Counter aus Redis via to_thread.

    Defensive: Redis-Offline => 0 zurueckgeben, kein Override. Counter-
    Verlust akzeptiert (S6), nicht-kritischer Audit.
    """

    def _sync_get() -> int:
        client = redis_client.get_redis_client()
        # **Hier stand bis zum 11.12.2026 ein ``cast(bytes | None, ...)``
        # mit anschliessendem ``.decode("utf-8")``.** Das war richtig,
        # solange der Client nicht entschluesselte — und es waere mit dem
        # neuen Vertrag ein ``AttributeError`` geworden, weil ``str`` kein
        # ``decode`` hat. Eine Zusicherung an mypy, die zur Laufzeit
        # bricht: genau die Sorte Zeile, die den Vorfall vom 10.12.2026
        # verborgen hat. Der gemeinsame Umwandler sagt nichts zu, sondern
        # sieht hin.
        return redis_client.zu_int(client.get(f"implausible:{dev_eui}"))

    try:
        return await asyncio.to_thread(_sync_get)
    except redis.RedisError:
        return 0


@dataclass(frozen=True, slots=True)
class HealthSchwellen:
    """Die beiden Altersgrenzen als ein Wert.

    Zusammen und nicht als zwei Argumente, aus demselben Grund wie bei
    ``BatterySchwellen`` (AE-73): zwei Grenzen, die eine Reihenfolge
    zueinander haben, sollen nicht einzeln ersetzbar sein. Zwei getrennte
    Parameter liessen sich halb uebergeben, und genau daraus entsteht eine
    Bewertung, in der die eine Grenze aus den Settings und die andere aus
    einem Default kommt.

    Die Ordnung prueft der Settings-Validator beim Start
    (``config._health_schwellen_sind_geordnet``), an der einen Stelle, an
    der die Werte von aussen kommen. Eine zweite Pruefung hier waere eine
    zweite Wahrheit darueber, was gueltig ist.
    """

    healthy_max_age: timedelta
    degraded_max_age: timedelta


def health_schwellen() -> HealthSchwellen:
    """Die konfigurierten Altersgrenzen aus den Settings (T6).

    Einmal pro Lauf aufrufen, nicht pro Geraet.
    """
    settings = get_settings()
    return HealthSchwellen(
        healthy_max_age=timedelta(hours=settings.health_healthy_max_age_h),
        degraded_max_age=timedelta(hours=settings.health_degraded_max_age_h),
    )


def _basis_state_from_age(
    latest_time: datetime | None, now: datetime, schwellen: HealthSchwellen
) -> str:
    """Reines AE-53-Basis-State-Mapping. Kein I/O.

    ``schwellen`` ist **Pflicht-Argument ohne Default** (Muster AE-73): ein
    Default waere eine zweite Wahrheit ueber die Grenzen, und er wuerde
    einen vergessenen Parameter zu einer stillen Fehlbewertung machen statt
    zu einem Fehler.
    """
    if latest_time is None:
        return "silent"
    age = now - latest_time
    if age <= schwellen.healthy_max_age:
        return "healthy"
    if age <= schwellen.degraded_max_age:
        return "degraded"
    return "silent"


def _outlier_check(
    device_id: int,
    zone_peer_ids: list[int],
    target_state: dict[int, str],
    latest_reading: dict[int, tuple[datetime, Decimal | None]],
    now: datetime,
) -> bool:
    """True, wenn das Device als Outlier gegen den Zone-Median erkennbar ist.

    Nur anwendbar, wenn (a) das Device frisches Reading (<= 30 min) mit
    Temperatur hat, (b) >= 2 weitere healthy-Peers in der Zone ebenfalls
    frische Readings haben, (c) |my_temp - median(peer_temps)| > 7.0.
    """
    my = latest_reading.get(device_id)
    if my is None or my[1] is None or (now - my[0]) > READING_FRESHNESS:
        return False

    peer_temps: list[Decimal] = []
    for peer_id in zone_peer_ids:
        if peer_id == device_id:
            continue
        if target_state.get(peer_id) != "healthy":
            continue
        peer = latest_reading.get(peer_id)
        if peer is None or peer[1] is None:
            continue
        if (now - peer[0]) > READING_FRESHNESS:
            continue
        peer_temps.append(peer[1])

    if len(peer_temps) < 2:
        return False

    zone_median: Decimal = median(peer_temps)
    return abs(my[1] - zone_median) > OUTLIER_THRESHOLD_C


def _derive_zone_state(zone_device_ids: list[int], target_state: dict[int, str]) -> str:
    """Zone-State-Ableitung aus Device-States.

    Brief-Regeln (AE-53):
    - 0 Devices -> ``no_device``
    - Alle ``silent`` -> ``silent``
    - Mind. 1 ``degraded``/``suspicious`` -> ``degraded``
    - Alle ``healthy`` -> ``healthy``

    Strategie-Chat-Erweiterung 2026-05-18 (Brief-Sanktion vor T5-Code):
    - Mischung silent+healthy ohne degraded/suspicious -> ``degraded``
      (partiell offline = nicht voll funktionsfaehig). Im Brief nicht
      explizit aufgefuehrt, aber konsistent mit der ``mind. 1 degraded``-
      Regel: Zone ist nicht voll healthy, also nicht ``healthy``.
    """
    if not zone_device_ids:
        return "no_device"
    states = {target_state.get(d_id) for d_id in zone_device_ids}
    if states == {"silent"}:
        return "silent"
    if "degraded" in states or "suspicious" in states:
        return "degraded"
    if states == {"healthy"}:
        return "healthy"
    return "degraded"


async def _compute_health_state_async() -> dict[str, Any]:
    """Periodische Health-State-Berechnung (AE-53).

    Importierbar als Pure-Function fuer T6 (Mail-Stub konsumiert
    ``silent_transitions``-Liste aus dem Return-Dict).
    """
    silent_transitions: list[dict[str, Any]] = []
    now = datetime.now(tz=UTC)

    async with _task_session() as session:
        # Lifecycle-Filter (§5.58). Fehlte bis 12.10.2026, und die Luecke
        # wurde an einem konkreten Fall scharf: fuer die Koepfe 027, 100 und
        # 056, die zur Reparatur ins Lager gehen, waere die Batterie-Entnahme
        # als Funkstille-Alarm angekommen — Stilllegen haette daran nichts
        # geaendert, weil dieser Lauf retired Geraete mitgerechnet hat.
        #
        # Ein stillgelegtes Geraet behaelt damit den ``health_state``, den es
        # beim Stilllegen hatte. Das ist richtig: ein Zustand, der nicht mehr
        # gemessen wird, soll nicht weiterlaufen.
        devices = list(
            (await session.execute(select(Device).where(Device.retired_at.is_(None))))
            .scalars()
            .all()
        )
        zones = list((await session.execute(select(HeatingZone))).scalars().all())
        rooms = list((await session.execute(select(Room))).scalars().all())

        # Lookup-Maps fuer die Health-Alert-Payload-Anreicherung (T3): Namen
        # via device -> heating_zone -> room. In-Memory, kein extra Roundtrip.
        zone_by_id = {z.id: z for z in zones}
        room_by_id = {r.id: r for r in rooms}

        # Pro Device: juengstes (time, temperature) — eine Query pro
        # Device gegen ix_sensor_reading_device_time, kein N+1-Schmerz
        # bei <500 Devices und 5-min-Kadenz.
        latest_reading: dict[int, tuple[datetime, Decimal | None]] = {}
        for d in devices:
            # Sprint 24b (Paket 4): ein Relais schreibt in
            # ``relay_reading``, nicht in ``sensor_reading``.
            #
            # **Ein Mangel, der mit Sprint 24 entstanden ist.** Diese
            # Schleife fragte ausschliesslich ``sensor_reading`` ab. Fuer
            # ein Relais gibt es dort **keine** Zeile, also war
            # ``latest_time is None`` und ``_basis_state_from_age``
            # lieferte ``silent`` — dauerhaft, ganz gleich wie
            # zuverlaessig das Geraet funkt. Eine Zone mit einem Relais
            # waere damit fuer immer ``silent``, eine gemischte Zone fuer
            # immer ``degraded``, und beides haette die Ampel des
            # Hoteliers dauerhaft rot gehalten.
            #
            # Das ist §5.79 in der unangenehmen Richtung: nicht ein
            # Melder, der schweigt, sondern einer, der immer schreit —
            # und dem deshalb niemand mehr glaubt.
            #
            # ``temperature`` bleibt fuer ein Relais ``None``: es misst
            # die Raumtemperatur nicht. Die Gehaeusetemperatur ist etwas
            # anderes und gehoert nicht in die Ausreisser-Pruefung gegen
            # den Zonen-Median.
            if d.kind == DeviceKind.RELAY:
                relais_zeit = (
                    await session.execute(
                        select(RelayReading.time)
                        .where(RelayReading.device_id == d.id)
                        .order_by(RelayReading.time.desc())
                        .limit(1)
                    )
                ).scalar()
                if relais_zeit is not None:
                    latest_reading[d.id] = (relais_zeit, None)
                continue

            row = (
                await session.execute(
                    select(SensorReading.time, SensorReading.temperature)
                    .where(SensorReading.device_id == d.id)
                    .order_by(SensorReading.time.desc())
                    .limit(1)
                )
            ).first()
            if row is not None:
                latest_reading[d.id] = (row[0], row[1])

        # Zone-Mapping fuer Peer-Lookup bei Outlier-Check.
        zone_device_ids: dict[int, list[int]] = {}
        for d in devices:
            if d.heating_zone_id is not None:
                zone_device_ids.setdefault(d.heating_zone_id, []).append(d.id)

        # Phase 1: Basis-State pro Device.
        #
        # Sprint 20e (T6): die Schwellen einmal fuer den ganzen Lauf, nicht
        # je Geraet. Sonst waere ein Lauf moeglich, der die Grenzen
        # mittendrin wechselt — und bei 104 Geraeten 104 Aufrufe fuer einen
        # Wert, der sich im Lauf nicht aendert.
        schwellen = health_schwellen()
        target_state: dict[int, str] = {}
        for d in devices:
            latest = latest_reading.get(d.id)
            target_state[d.id] = _basis_state_from_age(
                latest[0] if latest else None, now, schwellen
            )

        # Phase 2: Outlier-Check — nur Devices, die jetzt healthy sind.
        for d in devices:
            if target_state.get(d.id) != "healthy":
                continue
            if d.heating_zone_id is None:
                continue
            peers = zone_device_ids.get(d.heating_zone_id, [])
            if _outlier_check(d.id, peers, target_state, latest_reading, now):
                target_state[d.id] = "suspicious"

        # Phase 3: Implausible-Counter — nur Devices, die nicht schon silent
        # sind. Counter wird einmal gelesen + gecacht (auch fuer Phase 4
        # Reason-Heuristik).
        counter_cache: dict[str, int] = {}
        for d in devices:
            if target_state.get(d.id) == "silent":
                continue
            counter = await _read_implausible_counter(d.dev_eui)
            counter_cache[d.dev_eui] = counter
            if counter >= IMPLAUSIBLE_THRESHOLD:
                target_state[d.id] = "silent"

        # Phase 4: Apply Device-States + silent_transitions sammeln.
        for d in devices:
            new_state = target_state[d.id]
            previous = d.health_state
            if previous != "silent" and new_state == "silent":
                # Reason-Heuristik: counter_cache wird in Phase 3 nur fuer
                # nicht-silent-Devices befuellt. Wenn ein Device in Phase 1
                # bereits silent ist (offline > 24h, kein Reading), bleibt
                # counter_cache.get(dev_eui, 0) == 0 -> Reason "offline_24h".
                # Wenn Phase 3 die Schwelle 10 erreicht hat (counter >= 10),
                # liegt der Wert im Cache und Reason ist
                # "implausible_readings_24h". Die Verzweigung ist exakt,
                # weil counter_cache nur in Phase 3 geschrieben wird und
                # die Phase-1-silent-Devices garantiert nicht durchlaufen.
                counter = counter_cache.get(d.dev_eui, 0)
                reason = (
                    "implausible_readings_24h"
                    if counter >= IMPLAUSIBLE_THRESHOLD
                    else "offline_24h"
                )
                # T3: Namen via device -> zone -> room aufloesen (innerhalb
                # der Session — Phase 6 emittiert nach Session-Close).
                zone = zone_by_id.get(d.heating_zone_id) if d.heating_zone_id is not None else None
                room = room_by_id.get(zone.room_id) if zone is not None else None
                latest = latest_reading.get(d.id)
                silent_transitions.append(
                    {
                        "device_id": d.id,
                        "dev_eui": d.dev_eui,
                        # Entscheidet ueber den Mailversand, nicht ueber den
                        # Logeintrag: ein Pool-Geraet darf still werden und
                        # sichtbar sein, aber niemanden wecken
                        # (``health_alerts.handle_silent_transitions``).
                        "heating_zone_id": d.heating_zone_id,
                        "reason": reason,
                        "device_name": d.label,
                        "zone_name": zone.name if zone is not None else None,
                        "room_name": room.number if room is not None else None,
                        "triggered_at": now,
                        "last_uplink_at": latest[0] if latest is not None else None,
                        "implausible_count_24h": counter_cache.get(d.dev_eui),
                    }
                )
            if previous != new_state:
                d.health_state = new_state

        # Phase 5: Zone-States ableiten + idempotent schreiben.
        for z in zones:
            dev_ids = zone_device_ids.get(z.id, [])
            new_zone_state = _derive_zone_state(dev_ids, target_state)
            if z.health_state != new_zone_state:
                z.health_state = new_zone_state

        # Alarm-Adresse holen, solange die Session offen ist. Phase 6 laeuft
        # ausserhalb des Blocks (siehe dort), und ``emit_health_alert`` ist
        # synchron — es soll keine Session bekommen, nur den fertigen Wert.
        gc = await session.get(GlobalConfig, 1)
        alert_recipient = gc.alert_email if gc is not None else None

        # Zonen mit laufender Episode „Relais-Zone stumm". Ihre Geraete
        # stehen samt letztem Kontakt schon in der Zonen-Mail; eine
        # zweite Nachricht darueber weckt nur noch einmal (27.11.2026,
        # siehe ``services/zonen_episode``). Gelesen wird es hier, weil
        # Phase 6 ausserhalb der Session laeuft.
        stumme_zonen = await zonen_episode.offene_zonen(session)

        await session.commit()

    # Phase 6: Logger je Uebergang, danach EINE Sammelmail fuer Stufe 2.
    #
    # Reihenfolge NACH commit() ist wichtig: nur persistierter State loest
    # einen Alarm aus. Bei einem transienten DB-Fehler waere die Session
    # bereits zurueckgerollt, und es ginge ein Alarm zu einem Zustand raus,
    # den es nie gab.
    #
    # Sprint 18 (T2): der Versand ist aggregiert. Faellt das Gateway aus,
    # kippen alle Geraete im selben Tick auf silent — 104 Einzelmails waeren
    # unlesbar, und die eigentliche Information ("alle auf einmal") ginge
    # darin unter. Einzelheiten in services/health_alerts.
    ergebnis = handle_silent_transitions(
        silent_transitions, recipient=alert_recipient, stumme_zonen=stumme_zonen
    )
    if ergebnis.gemeldet:
        logger.info("health_alert_sammelmail", extra={"geraete": ergebnis.gemeldet})

    # Phase 7 (T4): Versuch festhalten, damit ein stiller Fehlschlag sichtbar
    # wird. Eigene, kurze Session — die obige ist geschlossen, und das
    # Protokollieren soll den Alarmpfad nicht an eine laengere Transaktion
    # binden. Nur wenn wirklich versendet wurde: "nichts zu melden" ist kein
    # Versandergebnis und darf die Anzeige nicht ueberschreiben.
    if ergebnis.result is not None or ergebnis.unterdrueckt:
        async with _task_session() as session:
            if ergebnis.result is not None:
                await mail_status.record_attempt(session, ergebnis.result)
            # **Eine unterdrueckte Mail muss nachlesbar sein.** Sonst ist
            # dieser Filter genau der stille Melder, gegen den er gebaut
            # ist: niemand koennte spaeter zeigen, dass die Meldung
            # unterblieb, weil die Zonen-Mail sie schon enthielt
            # (Paragraph 0 S3, Paragraph 5.79). Eine Zeile je Zone, nicht
            # je Geraet — der Vorgang ist die Zone.
            for zone_id in sorted({int(u["heating_zone_id"]) for u in ergebnis.unterdrueckt}):
                betroffen = [u for u in ergebnis.unterdrueckt if u["heating_zone_id"] == zone_id]
                await record_business_action(
                    session,
                    user_id=None,
                    action=AUDIT_GERAETEMAIL_UNTERDRUECKT,
                    target_type="heating_zone",
                    target_id=zone_id,
                    old_value=None,
                    new_value={
                        "grund": "zonen_episode_laeuft",
                        "geraete": [
                            {
                                "dev_eui": u["dev_eui"],
                                "etikett": u.get("device_name"),
                                "zimmer": u.get("room_name"),
                                "letzte_meldung": (
                                    u["last_uplink_at"].isoformat()
                                    if u.get("last_uplink_at") is not None
                                    else None
                                ),
                            }
                            for u in betroffen
                        ],
                    },
                )
            await session.commit()

    return {
        "devices_processed": len(devices),
        "zones_processed": len(zones),
        "silent_transitions": silent_transitions,
        # Was wegen einer laufenden Zonen-Episode nicht gemailt wurde.
        # Im Rueckgabewert, weil der Task-Logeintrag ihn sonst nicht
        # nennen koennte und „keine Mail" dann nach „nichts passiert"
        # aussieht.
        "unterdrueckt": [u["dev_eui"] for u in ergebnis.unterdrueckt],
    }

"""Die Datenrate je Uplink: lesen, speichern, anzeigen (01.12.2026).

**Der Anlass.** Am 28.11.2026 wurde die Datenrate hausweit auf ``max_dr
= 2`` begrenzt (RUNBOOK Paragraph 10bj), am 30.11. die Sendeleistung
freigegeben (Paragraph 10bl). Beide Eingriffe wirken auf die Datenrate,
und ob sie gewirkt haben, liess sich bis heute nur in ChirpStacks
Metrik-Reiter ansehen -- Gerät für Gerät, ohne Fenster und ohne
Vergleich.

**Die 0 ist der ganze Punkt dieser Datei.** protojson laesst Felder mit
Default-Wert weg, ``"dr": 0`` steht also nicht im JSON -- dieselbe
Luecke, die bei ``snr`` seit dem 07.10.2026 belegt ist
(``test_snr_null_luecke``). Nur ist sie hier **wahrscheinlicher**: DR0
ist die Datenrate, die ein weit entferntes Geraet nach der Freigabe der
Sendeleistung bekommt, und damit kein Randfall, sondern der Zweck der
Messung. Ein ``None`` an dieser Stelle hiesse „keine Messung" und waere
die eine Zahl, die der Vergleich nicht verkraftet.

**Und die Grenze dazu**, denn sie ist der wichtigere Teil: ohne
``rxInfo`` ist es kein Funk-Ereignis. Dort waere eine 0 eine Behauptung
(„langsam und weitreichend") ueber etwas, das niemand gemessen hat
(Paragraph 5.68).

Die Tests ohne Datenbank laufen immer, die drei mit Datenbank nur mit
``TEST_DATABASE_URL`` -- und sie sind die wichtigeren: sie sehen in die
**Tabelle** und in die **Ausgabe**, nicht in eine Funktion
(Paragraph 5.87).
"""

from __future__ import annotations

import os
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest
import pytest_asyncio
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from heizung.models.enums import DeviceKind
from heizung.models.relay_reading import RelayReading
from heizung.models.sensor_reading import SensorReading
from heizung.scripts.funkqualitaet import _empfangsdaten
from heizung.services.mqtt_subscriber import (
    ChirpStackUplink,
    _datenrate,
    _map_to_reading,
)

TEST_DB_URL = os.environ.get("TEST_DATABASE_URL")
nur_mit_db = pytest.mark.skipif(
    not TEST_DB_URL, reason="TEST_DATABASE_URL nicht gesetzt - DB-Tests brauchen Postgres"
)

#: Alles, was diese Datei anlegt, traegt dieses Praefix (Paragraph 5.39).
PREFIX = "dr"

#: Ein fester Zeitpunkt. Die Fenster unten rechnen gegen ihn, nicht gegen
#: die Uhr -- der Pfad liest keine (Paragraph 5.59).
BASIS = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)


def _uplink(*, dr: int | None, mit_rxinfo: bool = True) -> ChirpStackUplink:
    """Ein Periodic-Report, wie ChirpStack ihn ueber MQTT schickt.

    ``dr=None`` laesst das Feld **weg** -- genau die Form, in der ein
    Frame mit DR0 ankommt.
    """
    daten: dict[str, Any] = {
        "deviceInfo": {"devEui": "70b3d52dd3033393"},
        "fCnt": 110,
        "fPort": 2,
        "time": "2026-12-01T09:00:00Z",
        "object": {"report_type": "periodic", "temperature": 21.4, "target_temperature": 21},
    }
    if dr is not None:
        daten["dr"] = dr
    if mit_rxinfo:
        daten["rxInfo"] = [{"rssi": -95, "snr": -4.0}]
    return ChirpStackUplink.model_validate(daten)


# ---------------------------------------------------------------------------
# 1. Die Luecke und ihre Grenze -- ohne Datenbank
# ---------------------------------------------------------------------------


def test_fehlende_datenrate_bei_vorhandenem_rxinfo_ist_dr_null() -> None:
    """Block da, Feld weg -> **DR0**, nicht NULL.

    Das ist die Form, in der ChirpStack einen Frame mit der niedrigsten
    Datenrate liefert, und nach der Freigabe der Sendeleistung vom
    30.11.2026 der haeufige Fall bei den entfernten Geraeten.
    """
    assert _datenrate(_uplink(dr=None)) == 0


def test_ohne_rxinfo_bleibt_die_datenrate_leer() -> None:
    """**Die Grenze des Schlusses.**

    Ohne Empfangsdaten ist es kein Funk-Ereignis. Eine 0 waere dort
    keine Luecke, sondern eine Aussage -- und zwar eine ueber die
    Reichweite des Geraets.
    """
    assert _datenrate(_uplink(dr=None, mit_rxinfo=False)) is None


def test_ausdrueckliche_null_bleibt_null() -> None:
    """Steht die 0 doch im JSON, aendert sich nichts.

    Relevant, falls ein spaeterer ChirpStack-Stand ``EmitUnpopulated``
    setzt: dann kommt derselbe Wert auf dem anderen Weg, und das Ergebnis
    muss dasselbe sein.
    """
    assert _datenrate(_uplink(dr=0)) == 0


@pytest.mark.parametrize("wert", [1, 2, 3, 4, 5])
def test_die_uebrigen_datenraten_kommen_unveraendert_durch(wert: int) -> None:
    """Gegenprobe gegen eine Regel, die mehr tut als sie soll."""
    assert _datenrate(_uplink(dr=wert)) == wert


def test_das_mapping_schreibt_die_datenrate_in_die_zeile() -> None:
    """Der Pfad, der die Spalte fuellt -- nicht nur die Hilfsfunktion.

    Ohne diesen Test waere ein Fix gruen, der die Funktion richtig macht
    und sie an der Aufrufstelle nicht benutzt (Paragraph 5.87).
    """
    werte = _map_to_reading(_uplink(dr=2), device_id=7)

    assert werte["dr"] == 2


def test_das_mapping_schliesst_die_luecke_auch_hier() -> None:
    """Dieselbe 0 auf dem Weg in die Spalte."""
    assert _map_to_reading(_uplink(dr=None), device_id=7)["dr"] == 0
    assert _map_to_reading(_uplink(dr=None, mit_rxinfo=False), device_id=7)["dr"] is None


# ---------------------------------------------------------------------------
# 2. In der Tabelle und in der Ausgabe -- mit Datenbank
# ---------------------------------------------------------------------------


@pytest_asyncio.fixture
async def db_session() -> AsyncIterator[AsyncSession]:
    """Session mit **echtem** Aufraeumen, nicht nur mit ``rollback()``.

    ``_persist_uplink`` committet intern; ein ``rollback()`` am Ende
    raeumt dann nichts weg, und die Zeilen fallen einem fremden Test in
    die hausweiten Zahlen (Paragraph 5.39, gemessen am 16.11.2026 in
    ``test_relais_signal``).
    """
    engine = create_async_engine(TEST_DB_URL or "", poolclass=None)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with maker() as session:
            try:
                yield session
            finally:
                await session.rollback()
        async with maker() as auf:
            for anweisung in (
                "DELETE FROM relay_reading WHERE device_id IN "
                "(SELECT id FROM device WHERE label LIKE :etikett)",
                "DELETE FROM sensor_reading WHERE device_id IN "
                "(SELECT id FROM device WHERE label LIKE :etikett)",
                "DELETE FROM device WHERE label LIKE :etikett",
            ):
                await auf.execute(text(anweisung), {"etikett": f"{PREFIX}-%"})
            await auf.execute(
                text(
                    "DELETE FROM heating_zone WHERE room_id IN "
                    "(SELECT id FROM room WHERE number LIKE :muster)"
                ),
                {"muster": f"{PREFIX}-%"},
            )
            await auf.execute(
                text("DELETE FROM room WHERE number LIKE :muster"), {"muster": f"{PREFIX}-%"}
            )
            await auf.execute(
                text("DELETE FROM room_type WHERE name LIKE :muster"),
                {"muster": f"{PREFIX}-rt-%"},
            )
            await auf.commit()
    finally:
        await engine.dispose()


async def _geraet(session: AsyncSession, art: DeviceKind) -> tuple[int, str]:
    """Ein Geraet mit Raum und Zone. Gibt (device_id, dev_eui) zurueck."""
    from heizung.models.device import Device
    from heizung.models.enums import DeviceVendor, HeatingZoneKind
    from heizung.models.heating_zone import HeatingZone
    from heizung.models.room import Room
    from heizung.models.room_type import RoomType

    kurz = uuid.uuid4().hex[:8]
    rt = RoomType(name=f"{PREFIX}-rt-{kurz}", is_bookable=False)
    session.add(rt)
    await session.flush()
    room = Room(number=f"{PREFIX}-{kurz}", room_type_id=rt.id)
    session.add(room)
    await session.flush()
    zone = HeatingZone(room_id=room.id, kind=HeatingZoneKind.BEDROOM, name="zone")
    session.add(zone)
    await session.flush()

    relais = art == DeviceKind.RELAY
    dev_eui = f"{'5165' if relais else '70b3'}{uuid.uuid4().hex[:12]}"
    dev = Device(
        dev_eui=dev_eui,
        kind=art,
        vendor=DeviceVendor.MCLIMATE,
        model="16ASPM" if relais else "Vicki",
        label=f"{PREFIX}-{'Panel' if relais else 'Vicki'}-{kurz}",
        heating_zone_id=zone.id,
        health_state="healthy",
        power_return_verified_at=BASIS - timedelta(hours=1) if relais else None,
        overheating_recovery_verified_at=BASIS - timedelta(hours=1) if relais else None,
        commissioned_at=BASIS - timedelta(minutes=30),
    )
    session.add(dev)
    await session.flush()
    return dev.id, dev_eui


async def _durch_den_subscriber(
    session: AsyncSession, monkeypatch: pytest.MonkeyPatch, nutzlast: dict[str, Any]
) -> None:
    """Schickt ein Ereignis durch ``_persist_uplink`` auf dieser Session."""
    from heizung.services import mqtt_subscriber as sub

    class _Kontext:
        async def __aenter__(self) -> AsyncSession:
            return session

        async def __aexit__(self, *args: object) -> None:
            return None

    monkeypatch.setattr(sub, "SessionLocal", lambda: _Kontext())
    await sub._persist_uplink(ChirpStackUplink.model_validate(nutzlast))


@nur_mit_db
async def test_der_subscriber_schreibt_die_datenrate_fuer_ein_thermostat(
    db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """**Der Verdrahtungstest fuer den Thermostat-Pfad.**

    Nicht die Funktion, sondern die Spalte: dreimal hat in diesem
    Geraetepfad eine fertige Funktion ohne Aufrufer gestanden
    (Paragraph 5.87).
    """
    device_id, dev_eui = await _geraet(db_session, DeviceKind.THERMOSTAT)
    await _durch_den_subscriber(
        db_session,
        monkeypatch,
        {
            "deviceInfo": {"devEui": dev_eui},
            "fCnt": 7,
            "fPort": 2,
            "dr": 2,
            "time": "2026-12-01T09:00:00Z",
            "object": {"report_type": "periodic", "temperature": 21.4, "target_temperature": 21},
            "rxInfo": [{"rssi": -95, "snr": -4.0}],
        },
    )

    zeile = (
        await db_session.execute(
            select(SensorReading)
            .where(SensorReading.device_id == device_id)
            .order_by(SensorReading.time.desc())
            .limit(1)
        )
    ).scalar_one()
    assert zeile.dr == 2, "der Subscriber reicht die Datenrate nicht durch"
    # Und der bestehende Pfad ist unberuehrt.
    assert zeile.rssi_dbm == -95
    assert zeile.snr_db == Decimal("-4.0")


@nur_mit_db
async def test_der_subscriber_schreibt_die_datenrate_fuer_ein_relais(
    db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Dasselbe durch den **Relais**-Zweig, samt der 0-Luecke.

    Das Ereignis traegt ``rxInfo`` und **kein** ``dr`` — in der Tabelle
    muss danach eine 0 stehen und nicht NULL. Der Relais-Zweig ruft
    denselben Helfer wie der Thermostat-Pfad; dieser Test ist der Beleg,
    dass er ihn auch benutzt (Paragraph 5.53).
    """
    device_id, dev_eui = await _geraet(db_session, DeviceKind.RELAY)
    await _durch_den_subscriber(
        db_session,
        monkeypatch,
        {
            "deviceInfo": {"devEui": dev_eui},
            "fCnt": 11,
            "fPort": 1,
            "time": "2026-12-01T09:00:00Z",
            "object": {"relayState": "ON", "power_W": 1540},
            "rxInfo": [{"rssi": -112, "snr": -3.5}],
        },
    )

    zeile = (
        await db_session.execute(
            select(RelayReading)
            .where(RelayReading.device_id == device_id)
            .order_by(RelayReading.time.desc())
            .limit(1)
        )
    ).scalar_one()
    assert zeile.dr == 0, "die 0-Luecke ist im Relais-Zweig nicht geschlossen"
    assert zeile.relay_on is True, "der bestehende Pfad ist angefasst"


@nur_mit_db
async def test_funkqualitaet_nennt_juengste_datenrate_und_spanne(
    db_session: AsyncSession,
) -> None:
    """Was die Entscheidung braucht: **womit sendet es jetzt** und wie weit war es.

    Kein Median: zwischen DR0 und DR2 waere er DR1 — eine Datenrate, mit
    der das Geraet nie gesendet hat.
    """
    device_id, _ = await _geraet(db_session, DeviceKind.THERMOSTAT)
    for minute, dr in ((0, 5), (10, 2), (20, 0), (30, 2)):
        db_session.add(
            SensorReading(
                time=BASIS + timedelta(minutes=minute),
                device_id=device_id,
                fcnt=minute,
                dr=dr,
                rssi_dbm=-95,
                snr_db=Decimal("-4.0"),
            )
        )
    await db_session.flush()

    empfang = await _empfangsdaten(
        db_session,
        device_id,
        BASIS - timedelta(minutes=1),
        BASIS + timedelta(minutes=31),
        art=DeviceKind.THERMOSTAT,
    )

    assert empfang.dr_letzte == 2, "die juengste Meldung im Fenster zaehlt"
    assert (empfang.dr_min, empfang.dr_max) == (0, 5)
    # Die Empfangsdaten daneben bleiben, was sie waren.
    assert (empfang.rssi_min, empfang.rssi_median) == (-95, -95)


@nur_mit_db
async def test_ohne_datenrate_steht_kein_wert(db_session: AsyncSession) -> None:
    """Zeilen von vor dem Einbau tragen **keinen** Wert, nicht eine Null.

    DR0 heisst „langsam und weitreichend". Eine Null fuer eine Zeile, die
    nie eine Datenrate getragen hat, waere eine erfundene Messung
    (Paragraph 5.68) — und sie wuerde den Vergleich vor und nach dem
    Eingriff verfaelschen, fuer den dieses Feld gebaut ist.
    """
    device_id, _ = await _geraet(db_session, DeviceKind.THERMOSTAT)
    db_session.add(
        SensorReading(time=BASIS, device_id=device_id, fcnt=1, rssi_dbm=-90),
    )
    await db_session.flush()

    empfang = await _empfangsdaten(
        db_session,
        device_id,
        BASIS - timedelta(minutes=1),
        BASIS + timedelta(minutes=1),
        art=DeviceKind.THERMOSTAT,
    )

    assert empfang.dr_letzte is None
    assert empfang.dr_min is None
    assert empfang.dr_max is None

"""S1 vom 10.12.2026 durch den **echten** Dispatch (Zimmer 104, zwei Zonen).

``test_s1_entprellen_sperrt_dauerhaft.py`` belegt die Ursache am Dienst.
Diese Datei belegt sie dort, wo sie gewirkt hat: im Pfad, den der Betrieb
geht — mit zwei Zonen je Zimmer, mehreren Auswertungen pro Minute, einem
Teil davon ereignisgetrieben, und einem Redis-Doppelgaenger, der wie der
echte Client in ``bytes`` antwortet.

**Warum beides und nicht nur eines.** Der Dienst-Test ist schnell und
laeuft ueberall; er beweist den Schluessel-Fehler. Er beweist nicht, dass
der Dispatch das Urteil auch verwendet — und am 28.11. hat der Dispatch
alles richtig gemacht, nur mit einer Antwort, die immer „sammeln" lautete.
Eine Suite, die nur den Dienst prueft, waere beim naechsten Fehler
zwischen Dienst und Aufrufer wieder gruen (Paragraph 5.87).

**Zwei Zonen je Zimmer sind kein Detail.** Der Trace von 104 zeigt
Geraet 22 in Zone 211 und Geraet 23 in Zone 212, beide bei jedem Tick
``entprellt``. Der Merker haengt am ``dev_eui``, nicht an der Zone — teilten
sich zwei Zonen einen Merker, bekaeme nur die erste je einen Befehl, und
das waere ein zweiter Fehler mit demselben Symptom.

**Eine Uhr, und sie wird gestellt.** Das Entprellen rechnet mit
``time.time``; eine Abfolge ueber drei Minuten laesst sich nicht
abwarten. Gestellt wird dieselbe Uhr, aus der auch der Doppelgaenger
seine Lebensdauer rechnet -- nicht zwei (Paragraph 5.59).
"""

from __future__ import annotations

import os
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from decimal import Decimal

import pytest
import pytest_asyncio
import redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from heizung.config import get_settings
from heizung.models.control_command import ControlCommand
from heizung.models.device import Device
from heizung.models.enums import (
    CommandReason,
    DeviceKind,
    DeviceVendor,
    HeatingZoneKind,
)
from heizung.models.heating_zone import HeatingZone
from heizung.models.room import Room
from heizung.models.room_type import RoomType
from heizung.services import entprellen, redis_client
from heizung.tasks.engine_tasks import _dispatch_downlinks_per_zone

from .conftest import purge_test_data_by_prefix

TEST_DB_URL = os.environ.get("TEST_DATABASE_URL")
SKIP_REASON = "TEST_DATABASE_URL nicht gesetzt - DB-Tests brauchen Postgres"

# schema_constraint: Room.number = VARCHAR(20), Device.dev_eui = VARCHAR(16).
PREFIX = "ts1"
DEV_EUI_PATTERN = "ds1%"

FENSTER_S = 60

#: Die Abfolge aus dem Trace vom 05.12.2026, Sekunden ab 20:00:00:
#: 20:00:59 (Takt), 20:01:01 (**Ereignis**, zwei Sekunden spaeter),
#: 20:02:59 (Takt), 20:03:53 (Takt).
ABFOLGE_S = (59, 61, 179, 233)


class Uhr:
    def __init__(self, start: int = 1_765_000_000) -> None:
        self.jetzt = float(start)
        self.start = float(start)

    def __call__(self) -> float:
        return self.jetzt

    def auf(self, sekunden: int) -> None:
        self.jetzt = self.start + sekunden


class FakeRedis:
    """Antwortet in ``bytes``, wie ``redis.from_url`` ohne ``decode_responses``.

    Kennt ausser den Hashes des Entprellens auch die Zeichenketten der
    Nachbarn im selben Dispatch: ``resync_flag`` holt sein Flag mit
    ``getdel``, ``engine_abgleich`` zaehlt mit ``incr`` und sperrt mit
    ``set(nx=...)``. Ein Doppelgaenger, der nur die eigenen Aufrufe kennt,
    bricht dort ab, wo der Nachbar beginnt.
    """

    def __init__(self, uhr: Uhr, *, kaputt: bool = False) -> None:
        self.uhr = uhr
        self.kaputt = kaputt
        self.hashes: dict[bytes, dict[bytes, bytes]] = {}
        self.ablauf: dict[bytes, float] = {}
        self.flach: dict[str, str] = {}

    @staticmethod
    def _b(wert: object) -> bytes:
        return wert if isinstance(wert, bytes) else str(wert).encode()

    def _pruefe(self) -> None:
        if self.kaputt:
            raise redis.RedisError("Doppelgaenger: Redis nicht erreichbar")

    def _aufraeumen(self) -> None:
        for k in [k for k, bis in self.ablauf.items() if bis <= self.uhr.jetzt]:
            self.hashes.pop(k, None)
            self.ablauf.pop(k, None)

    # --- Hashes: das Entprellen -----------------------------------------
    def hgetall(self, key: str) -> dict[bytes, bytes]:
        self._pruefe()
        self._aufraeumen()
        return dict(self.hashes.get(self._b(key), {}))

    def hset(self, key: str, *, mapping: dict[str, str]) -> int:
        self._pruefe()
        self._aufraeumen()
        ziel = self.hashes.setdefault(self._b(key), {})
        for feld, wert in mapping.items():
            ziel[self._b(feld)] = self._b(wert)
        return len(mapping)

    def expire(self, key: str, sekunden: int) -> bool:
        self._pruefe()
        if self._b(key) in self.hashes:
            self.ablauf[self._b(key)] = self.uhr.jetzt + sekunden
        return True

    def delete(self, key: str) -> int:
        self._pruefe()
        da = self._b(key) in self.hashes
        self.hashes.pop(self._b(key), None)
        self.ablauf.pop(self._b(key), None)
        return int(da or self.flach.pop(key, None) is not None)

    # --- Zeichenketten: die Nachbarn ------------------------------------
    def set(self, key: str, value: str, *, nx: bool = False, ex: int | None = None) -> bool | None:  # noqa: ARG002
        self._pruefe()
        if nx and key in self.flach:
            return None
        self.flach[key] = value
        return True

    def get(self, key: str) -> str | None:
        self._pruefe()
        return self.flach.get(key)

    def getdel(self, key: str) -> str | None:
        self._pruefe()
        return self.flach.pop(key, None)

    def incr(self, key: str) -> int:
        self._pruefe()
        neu = int(self.flach.get(key, "0")) + 1
        self.flach[key] = str(neu)
        return neu


@pytest.fixture
def uhr(monkeypatch: pytest.MonkeyPatch) -> Uhr:
    u = Uhr()
    monkeypatch.setattr(entprellen.time, "time", u)
    return u


@pytest.fixture
def fake_redis(uhr: Uhr, monkeypatch: pytest.MonkeyPatch) -> FakeRedis:
    f = FakeRedis(uhr)
    monkeypatch.setattr(redis_client, "get_redis_client", lambda: f)
    return f


@pytest.fixture
def fenster_an(monkeypatch: pytest.MonkeyPatch) -> None:
    """Schaltet das Fenster an — die Suite laeuft mit ``SOLLWERT_ENTPRELL_S=0``."""
    monkeypatch.setenv("SOLLWERT_ENTPRELL_S", str(FENSTER_S))
    get_settings.cache_clear()
    assert get_settings().sollwert_entprell_s == FENSTER_S


@pytest_asyncio.fixture
async def db_session() -> AsyncIterator[AsyncSession]:
    if not TEST_DB_URL:
        pytest.skip(SKIP_REASON)
    engine = create_async_engine(TEST_DB_URL)
    sessionmaker = async_sessionmaker(engine, expire_on_commit=False)
    async with sessionmaker() as session:
        await purge_test_data_by_prefix(session, PREFIX, dev_eui_pattern=DEV_EUI_PATTERN)
        try:
            yield session
        finally:
            await session.rollback()
            await purge_test_data_by_prefix(session, PREFIX, dev_eui_pattern=DEV_EUI_PATTERN)
    await engine.dispose()


SendeMock = Callable[[str, int], Awaitable[str]]


@pytest.fixture
def gesendet(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, int]]:
    liste: list[tuple[str, int]] = []

    async def _mock(dev_eui: str, setpoint_c: int) -> str:
        liste.append((dev_eui, setpoint_c))
        return f"application/x/device/{dev_eui}/command/down"

    monkeypatch.setattr("heizung.tasks.engine_tasks.send_setpoint", _mock)
    return liste


async def _zimmer_104(session: AsyncSession) -> tuple[Room, list[Device]]:
    """Zimmer mit **zwei** Zonen und je einem Vicki — die Form von 104."""
    short = uuid.uuid4().hex[:4]
    rt = RoomType(name=f"{PREFIX}-rt-{short}", default_t_occupied=Decimal("21.0"))
    session.add(rt)
    await session.flush()
    room = Room(number=f"{PREFIX}-{short}", room_type_id=rt.id)
    session.add(room)
    await session.flush()
    geraete: list[Device] = []
    for name, art in (("Schlafzimmer", HeatingZoneKind.BEDROOM), ("Bad", HeatingZoneKind.BATHROOM)):
        zone = HeatingZone(room_id=room.id, kind=art, name=name)
        session.add(zone)
        await session.flush()
        dev = Device(
            dev_eui=f"ds1{uuid.uuid4().hex[:13]}",
            kind=DeviceKind.THERMOSTAT,
            vendor=DeviceVendor.MCLIMATE,
            model="vicki",
            label=f"{PREFIX}-v-{name[:3]}-{short}",
            heating_zone_id=zone.id,
            health_state="healthy",
        )
        session.add(dev)
        await session.flush()
        geraete.append(dev)
    return room, geraete


async def _tick(session: AsyncSession, room: Room, *, soll: int = 19) -> list[dict]:
    per_dev, _ = await _dispatch_downlinks_per_zone(
        session=session,
        room_id=room.id,
        target_setpoint_c=soll,
        base_reason=CommandReason.NIGHT_SETBACK,
        eval_id=uuid.uuid4(),
    )
    return per_dev


@pytest.mark.asyncio
async def test_die_echte_abfolge_sendet_je_geraet_genau_einmal(
    db_session: AsyncSession,
    gesendet: list[tuple[str, int]],
    fake_redis: FakeRedis,
    uhr: Uhr,
    fenster_an: None,
) -> None:
    """**Die Reproduktion durch den Dispatch.** Rot auf dem Stand vom 10.12.2026.

    Vier Auswertungen in 174 Sekunden, zwei davon in derselben Minute,
    zwei Zonen je Zimmer, Fenster 60 Sekunden. Jedes der beiden Geraete
    muss genau einen Befehl bekommen — nicht keinen (das war der Vorfall)
    und nicht vier (das waere der Grund, aus dem das Entprellen gebaut
    wurde).
    """
    room, geraete = await _zimmer_104(db_session)

    urteile: list[list[dict]] = []
    for versatz in ABFOLGE_S:
        uhr.auf(versatz)
        urteile.append(await _tick(db_session, room))

    gruende = [z["hysteresis_reason"] for runde in urteile for z in runde]
    assert len(gesendet) == 2, (
        f"Erwartet je Geraet ein Befehl, gesendet: {gesendet}. Gruende: {gruende}"
    )
    assert {eui for eui, _ in gesendet} == {d.dev_eui for d in geraete}
    assert all(wert == 19 for _, wert in gesendet)

    # Und je Geraet genau **eine** Befehlszeile. Zwei Zeilen fuer einen
    # Downlink waeren die Sorte Spur, die spaeter als Beleg gelesen wird.
    for dev in geraete:
        zeilen = (
            await db_session.execute(
                select(ControlCommand).where(ControlCommand.device_id == dev.id)
            )
        ).all()
        assert len(zeilen) == 1, f"{dev.dev_eui}: {len(zeilen)} Befehlszeilen"


@pytest.mark.asyncio
async def test_die_beiden_zonen_teilen_sich_keinen_merker(
    db_session: AsyncSession,
    gesendet: list[tuple[str, int]],
    fake_redis: FakeRedis,
    uhr: Uhr,
    fenster_an: None,
) -> None:
    """Der Merker haengt am Geraet, nicht an der Zone.

    Teilten sich zwei Zonen einen, bekaeme nur die erste je einen
    Befehl — derselbe Effekt wie beim Vorfall, andere Ursache. Nach dem
    ersten Tick muessen **zwei** Merker stehen.
    """
    room, geraete = await _zimmer_104(db_session)
    uhr.auf(0)
    await _tick(db_session, room)

    assert gesendet == []
    assert len(fake_redis.hashes) == 2, (
        f"Erwartet ein Merker je Geraet, vorhanden: {list(fake_redis.hashes)}"
    )
    for dev in geraete:
        assert any(dev.dev_eui.encode() in k for k in fake_redis.hashes)


@pytest.mark.asyncio
async def test_der_letzte_wunsch_im_fenster_geht_hinaus(
    db_session: AsyncSession,
    gesendet: list[tuple[str, int]],
    fake_redis: FakeRedis,
    uhr: Uhr,
    fenster_an: None,
) -> None:
    """Aendert sich der Wunsch im Fenster, geht der **letzte** hinaus.

    Das ist der Zweck des Entprellens: aus „19, dann 21 in neunzig
    Sekunden" wird ein Befehl mit 21, nicht zwei Befehle.
    """
    room, _ = await _zimmer_104(db_session)
    uhr.auf(0)
    await _tick(db_session, room, soll=19)
    uhr.auf(30)
    await _tick(db_session, room, soll=21)
    assert gesendet == [], "im Fenster darf nichts hinausgehen"

    uhr.auf(90)
    await _tick(db_session, room, soll=21)

    assert len(gesendet) == 2
    assert all(wert == 21 for _, wert in gesendet), gesendet

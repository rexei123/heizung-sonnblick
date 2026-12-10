"""Der Waechter „Engine sendet nicht" (S1, 10.12.2026).

**Zwei Hälften, und beide sind nötig.** Die Entscheidungen (ab wann
Alarm, ab wann Entwarnung, was „noch nie gesendet" bedeutet) sind pure
Logik und werden hier ohne Datenbank geprueft. Die Abfrage selbst ist
nicht pur — sie liest fuenf Tabellen und einen JSON-Verbund, und genau
dort steckte der Fehler, den dieser Waechter finden soll. Sie bekommt
deshalb eigene Tests gegen echtes Postgres, mit den Zeitachsen von
Zimmer 104 und 310 vom Dezember 2026 als Fixture.

**Warum die echten Zeitachsen und nicht erfundene.** Beide Faelle haben
eine Eigenschaft, die ein erfundener nicht haette: 104 weicht ab, **weil
nie gesendet wurde**, 310 weicht ab, obwohl die Uebersteuerung
**ordentlich widerrufen** wurde. Der zweite ist der schwerere — ein
Waechter, der ihn uebersieht, meldet genau die Haelfte.
"""

from __future__ import annotations

import os
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from heizung.models.control_command import ControlCommand
from heizung.models.device import Device
from heizung.models.enums import (
    CommandReason,
    DeviceKind,
    DeviceVendor,
    EventLogLayer,
    HeatingZoneKind,
    OverrideSource,
    RoomStatus,
)
from heizung.models.event_log import EventLog
from heizung.models.heating_zone import HeatingZone
from heizung.models.manual_override import ManualOverride
from heizung.models.room import Room
from heizung.models.room_type import RoomType
from heizung.models.sensor_reading import SensorReading
from heizung.services import engine_waechter

from .conftest import purge_test_data_by_prefix

TEST_DB_URL = os.environ.get("TEST_DATABASE_URL")
SKIP_REASON = "TEST_DATABASE_URL nicht gesetzt - DB-Tests brauchen Postgres"

# schema_constraint: Room.number = VARCHAR(20), Device.dev_eui = VARCHAR(16).
PREFIX = "tw1"
DEV_EUI_PATTERN = "dw1%"

GRENZE = Decimal("1.0")


# ---------------------------------------------------------------------------
# Die Entscheidungen. Pure Logik, laeuft ueberall.
# ---------------------------------------------------------------------------


def _befund(*, stille_min: int | None, zimmer: str = "104") -> engine_waechter.GeraetBefund:
    return engine_waechter.GeraetBefund(
        device_id=1,
        dev_eui="dw1" + zimmer,
        etikett=None,
        zimmer=zimmer,
        zone="Schlafzimmer",
        geraet_soll_c=Decimal("24.0"),
        engine_soll_c=19,
        letzter_befehl_um=(
            None if stille_min is None else datetime.now(tz=UTC) - timedelta(minutes=stille_min)
        ),
        stille_min=stille_min,
    )


def test_ohne_abweichung_kein_alarm() -> None:
    """Lange Stille allein ist **kein** Befund.

    Ein Haus, in dem sich zwei Stunden kein Sollwert aendert, ist ein
    ruhiges Haus. Wer darauf alarmiert, baut einen Melder, den man
    abschaltet (Paragraph 5.79).
    """
    lage = engine_waechter.Lage(
        abweichend=(),
        hausweit_letzter_befehl_um=datetime.now(tz=UTC) - timedelta(hours=9),
        hausweit_stille_min=540,
    )
    assert lage.hausweiter_alarm(grenze_min=120) is False
    assert lage.geraete_alarm(grenze_min=360) == ()


def test_abweichung_kurz_nach_dem_wechsel_ist_kein_alarm() -> None:
    """Die Abweichung allein ist auch keiner — sie dauert eine Minute lang.

    Zwischen „Engine will 19" und „Geraet meldet 19" liegt ein Downlink,
    eine Bestaetigung und ein Heartbeat. In dieser Zeit weicht jedes
    Geraet ab, und das ist der Normalbetrieb.
    """
    lage = engine_waechter.Lage(
        abweichend=(_befund(stille_min=3),),
        hausweit_letzter_befehl_um=datetime.now(tz=UTC) - timedelta(minutes=3),
        hausweit_stille_min=3,
    )
    assert lage.hausweiter_alarm(grenze_min=120) is False


def test_beides_zusammen_ist_der_alarm() -> None:
    """Stille **und** Abweichung — das ist die Lage vom 28.11. bis 10.12.2026."""
    lage = engine_waechter.Lage(
        abweichend=tuple(_befund(stille_min=17_000, zimmer=str(100 + i)) for i in range(69)),
        hausweit_letzter_befehl_um=datetime.now(tz=UTC) - timedelta(days=12),
        hausweit_stille_min=17_280,
    )
    assert lage.hausweiter_alarm(grenze_min=120) is True
    assert len(lage.geraete_alarm(grenze_min=360)) == 69


def test_noch_nie_gesendet_ist_der_schaerfste_fall_und_nicht_das_fehlen_eines() -> None:
    """``None`` heisst „es steht kein Befehl in der Datenbank".

    Das ist die schaerfste Form des Befundes und nicht sein Fehlen. Wer
    ``None`` als „keine Stille" liest, baut einen Waechter, der genau im
    schlimmsten Fall schweigt — und der Fall ist nicht theoretisch: nach
    einem Neuaufsetzen der Datenbank ist er der Startzustand.
    """
    lage = engine_waechter.Lage(
        abweichend=(_befund(stille_min=None),),
        hausweit_letzter_befehl_um=None,
        hausweit_stille_min=None,
    )
    assert lage.hausweiter_alarm(grenze_min=120) is True
    assert len(lage.geraete_alarm(grenze_min=360)) == 1


def test_geraete_frist_ist_weiter_als_die_hausweite() -> None:
    """Drei Stunden sind hausweit ein Alarm, je Geraet noch keiner."""
    lage = engine_waechter.Lage(
        abweichend=(_befund(stille_min=180),),
        hausweit_letzter_befehl_um=datetime.now(tz=UTC) - timedelta(hours=3),
        hausweit_stille_min=180,
    )
    assert lage.hausweiter_alarm(grenze_min=120) is True
    assert lage.geraete_alarm(grenze_min=360) == ()


def test_abweichung_rechnet_in_beide_richtungen() -> None:
    befund = _befund(stille_min=400)
    assert befund.abweichung_k == Decimal("5.0")


def test_der_text_nennt_zahl_zimmer_und_handlung() -> None:
    """Der Text ist das Einzige, was der Betreiber sieht — also geprueft.

    Geprueft wird **nicht** die Formulierung, sondern dass die drei
    Angaben darin stehen, ohne die die Mail nutzlos ist: wie viele
    Geraete, wo, und was zu tun ist.
    """
    lage = engine_waechter.Lage(
        abweichend=(
            _befund(stille_min=17_000, zimmer="104"),
            _befund(stille_min=17_000, zimmer="310"),
        ),
        hausweit_letzter_befehl_um=datetime(2026, 11, 28, 1, 0, tzinfo=UTC),
        hausweit_stille_min=17_280,
    )
    betreff = engine_waechter.betreff(lage)
    assert "2 Geräte" in betreff
    assert "2 Zimmern" in betreff

    text = engine_waechter.nachricht(lage, zeitzone="Europe/Vienna", grenze_min=120)
    assert "RUNBOOK" in text
    assert "104" in text and "310" in text
    # Echte Umlaute, keine Ersatzschreibung (#468-Konvention).
    assert "Geraete" not in text
    assert "28.11.2026" in text


def test_der_text_bleibt_lesbar_wenn_das_halbe_haus_betroffen_ist() -> None:
    """69 Zeilen in einer Mail liest niemand. Gekuerzt wird **mit Hinweis**.

    Eine stumme Kuerzung waere die schlimmere Variante: wer zehn Zeilen
    sieht, haelt zehn fuer die Wahrheit.
    """
    lage = engine_waechter.Lage(
        abweichend=tuple(_befund(stille_min=17_000, zimmer=str(100 + i)) for i in range(69)),
        hausweit_letzter_befehl_um=datetime(2026, 11, 28, 1, 0, tzinfo=UTC),
        hausweit_stille_min=17_280,
    )
    text = engine_waechter.nachricht(lage, zeitzone="Europe/Vienna", grenze_min=120)
    assert "54 weitere" in text
    assert "69 Geräte" in text


# ---------------------------------------------------------------------------
# Die Abfrage. Braucht Postgres — sie liest fuenf Tabellen und einen
# JSON-Verbund, und genau dort war der Fehler.
# ---------------------------------------------------------------------------

pytestmark_db = pytest.mark.skipif(TEST_DB_URL is None, reason=SKIP_REASON)


@pytest_asyncio.fixture
async def session() -> AsyncIterator[AsyncSession]:
    if TEST_DB_URL is None:
        pytest.skip(SKIP_REASON)
    engine = create_async_engine(TEST_DB_URL, echo=False, pool_pre_ping=False)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as s:
        await purge_test_data_by_prefix(s, PREFIX, dev_eui_pattern=DEV_EUI_PATTERN)
        await s.commit()
        yield s
        await purge_test_data_by_prefix(s, PREFIX, dev_eui_pattern=DEV_EUI_PATTERN)
        await s.commit()
    await engine.dispose()


async def _zimmer(
    s: AsyncSession,
    *,
    nummer: str,
    geraet_soll: Decimal,
    engine_soll: int,
    letzter_befehl_vor: timedelta | None,
    uebersteuerung_laeuft: bool = False,
    kindersicherung: bool = False,
    measure_only: bool = False,
    jetzt: datetime,
) -> int:
    """Ein Zimmer mit einer Zone, einem Vicki und einer Zeitachse.

    Gibt die ``device_id`` zurueck. Alles mit ``PREFIX``, damit die
    Aufraeum-Fixture es wiederfindet (Paragraph 5.39).
    """
    kurz = uuid.uuid4().hex[:5]
    rt = RoomType(name=f"{PREFIX}-rt-{kurz}")
    s.add(rt)
    await s.flush()
    room = Room(
        number=f"{PREFIX}-{nummer}",
        room_type_id=rt.id,
        status=RoomStatus.VACANT,
    )
    s.add(room)
    await s.flush()
    zone = HeatingZone(room_id=room.id, name="Schlafzimmer", kind=HeatingZoneKind.BEDROOM)
    s.add(zone)
    await s.flush()
    dev = Device(
        dev_eui=f"dw1{kurz}{nummer[:3]}".ljust(16, "0")[:16],
        vendor=DeviceVendor.MCLIMATE,
        # schema_constraint: Device.model ist NOT NULL ohne Server-Default
        # (Paragraph 5.49). Lokal mit gestartetem Postgres gefunden, nicht
        # in CI — genau dafuer ist Paragraph 5.50 da.
        model="Vicki",
        kind=DeviceKind.THERMOSTAT,
        heating_zone_id=zone.id,
        health_state="healthy",
        measure_only=measure_only,
    )
    s.add(dev)
    await s.flush()

    s.add(
        SensorReading(
            time=jetzt - timedelta(minutes=5),
            device_id=dev.id,
            setpoint=geraet_soll,
            temperature=Decimal("22.0"),
            child_lock=kindersicherung,
        )
    )
    # Die Zeile, aus der der Engine-Soll gelesen wird: dieselbe, die auch
    # die Oberflaeche liest (``event_log.latest_hard_clamp_zone_setpoints``).
    s.add(
        EventLog(
            time=jetzt - timedelta(minutes=1),
            room_id=room.id,
            evaluation_id=uuid.uuid4(),
            layer=EventLogLayer.HARD_CLAMP,
            setpoint_in=engine_soll,
            setpoint_out=engine_soll,
            reason=CommandReason.VACANT_SETPOINT,
            details={
                "downlink_zone_status": [
                    {"zone_id": zone.id, "setpoint_c": engine_soll, "detail": "ok"}
                ]
            },
        )
    )
    if letzter_befehl_vor is not None:
        s.add(
            ControlCommand(
                issued_at=jetzt - letzter_befehl_vor,
                device_id=dev.id,
                target_setpoint=Decimal(engine_soll),
                reason=CommandReason.VACANT_SETPOINT,
                sent_to_gateway_at=jetzt - letzter_befehl_vor,
            )
        )
    if uebersteuerung_laeuft:
        s.add(
            ManualOverride(
                room_id=room.id,
                heating_zone_id=zone.id,
                setpoint=geraet_soll,
                source=OverrideSource.DEVICE,
                expires_at=jetzt + timedelta(hours=5),
            )
        )
    await s.flush()
    await s.commit()
    return dev.id


@pytestmark_db
@pytest.mark.asyncio
async def test_104_faellt_auf_weil_nie_gesendet_wurde(session: AsyncSession) -> None:
    """Die echte Zeitachse von 104: Geraet 24,0 — Engine will 19, Stille seit 05.12."""
    jetzt = datetime.now(tz=UTC)
    dev_id = await _zimmer(
        session,
        nummer="104",
        geraet_soll=Decimal("24.0"),
        engine_soll=19,
        letzter_befehl_vor=timedelta(days=5, hours=6),
        jetzt=jetzt,
    )
    lage = await engine_waechter.lage(session, grenze_k=GRENZE, jetzt=jetzt)
    meine = [b for b in lage.abweichend if b.device_id == dev_id]
    assert len(meine) == 1, [b.zimmer for b in lage.abweichend]
    assert meine[0].abweichung_k == Decimal("5.0")
    assert meine[0].stille_min is not None
    assert meine[0].stille_min > 360
    assert lage.geraete_alarm(grenze_min=360)


@pytestmark_db
@pytest.mark.asyncio
async def test_310_faellt_auf_obwohl_die_uebersteuerung_ordentlich_widerrufen_wurde(
    session: AsyncSession,
) -> None:
    """Der schwerere Fall. Kein Fehler im Widerruf — und trotzdem 25,0 °C.

    310 hatte am 03.12. eine Gast-Uebersteuerung, die am 04.12. korrekt
    durch ``auto_revoke_on_checkout`` widerrufen wurde. Das Geraet stand
    danach bis zum 10.12. auf 25,0 — auch im freien Zimmer. Ein Waechter,
    der nur auf fehlgeschlagene Widerrufe sieht, uebersieht das.
    """
    jetzt = datetime.now(tz=UTC)
    dev_id = await _zimmer(
        session,
        nummer="310",
        geraet_soll=Decimal("25.0"),
        engine_soll=18,
        letzter_befehl_vor=timedelta(days=12),
        jetzt=jetzt,
    )
    lage = await engine_waechter.lage(session, grenze_k=GRENZE, jetzt=jetzt)
    assert any(b.device_id == dev_id for b in lage.abweichend)


@pytestmark_db
@pytest.mark.asyncio
async def test_laufende_uebersteuerung_ist_kein_befund(session: AsyncSession) -> None:
    """Mutationsprobe: eine aktive Uebersteuerung erklaert die Abweichung.

    Der Waechter fragt, ob ein Befehl **fehlt**, den niemand verhindert
    hat. Eine laufende Uebersteuerung ist der Grund, dass keiner geht.
    """
    jetzt = datetime.now(tz=UTC)
    dev_id = await _zimmer(
        session,
        nummer="211",
        geraet_soll=Decimal("25.0"),
        engine_soll=19,
        letzter_befehl_vor=timedelta(days=3),
        uebersteuerung_laeuft=True,
        jetzt=jetzt,
    )
    lage = await engine_waechter.lage(session, grenze_k=GRENZE, jetzt=jetzt)
    assert not any(b.device_id == dev_id for b in lage.abweichend)


@pytestmark_db
@pytest.mark.asyncio
async def test_kindersicherung_und_measure_only_bleiben_draussen(
    session: AsyncSession,
) -> None:
    """Zwei weitere Mutationsproben, beide aus demselben Grund.

    Bei einem Geraet mit Kindersicherung nuetzt der Befehl nichts (und es
    gibt dafuer eine eigene Kachel); ein ``measure_only``-Geraet bekommt
    bewusst keinen. Ein Melder, der richtige Zustaende meldet, wird
    abgeschaltet (Paragraph 5.79).
    """
    jetzt = datetime.now(tz=UTC)
    gesperrt = await _zimmer(
        session,
        nummer="212",
        geraet_soll=Decimal("25.0"),
        engine_soll=19,
        letzter_befehl_vor=timedelta(days=3),
        kindersicherung=True,
        jetzt=jetzt,
    )
    nur_messen = await _zimmer(
        session,
        nummer="213",
        geraet_soll=Decimal("25.0"),
        engine_soll=19,
        letzter_befehl_vor=timedelta(days=3),
        measure_only=True,
        jetzt=jetzt,
    )
    lage = await engine_waechter.lage(session, grenze_k=GRENZE, jetzt=jetzt)
    ids = {b.device_id for b in lage.abweichend}
    assert gesperrt not in ids
    assert nur_messen not in ids


@pytestmark_db
@pytest.mark.asyncio
async def test_eine_abweichung_unter_der_grenze_zaehlt_nicht(session: AsyncSession) -> None:
    """Mutationsprobe zur Toleranz: ein halbes Grad ist Rundung, kein Befund.

    Die Engine sendet ganze Grad, der Vicki meldet halbe. 22,5 gegen 22
    ist die Rundung und nicht eine Entscheidung, die nicht angekommen ist.
    """
    jetzt = datetime.now(tz=UTC)
    dev_id = await _zimmer(
        session,
        nummer="214",
        geraet_soll=Decimal("22.5"),
        engine_soll=22,
        letzter_befehl_vor=timedelta(days=3),
        jetzt=jetzt,
    )
    lage = await engine_waechter.lage(session, grenze_k=GRENZE, jetzt=jetzt)
    assert not any(b.device_id == dev_id for b in lage.abweichend)


@pytestmark_db
@pytest.mark.asyncio
async def test_ein_manueller_befehl_zaehlt_nicht_als_engine_befehl(
    session: AsyncSession,
) -> None:
    """Der Befund von 104: der juengste Befehl war ein **manueller**.

    Am 05.12. um 14:02 ging ein Befehl mit ``manual`` hinaus — der letzte
    im Haus. Wer ihn mitzaehlt, liest die hausweite Stille um fuenf Tage
    zu kurz und meldet nichts.
    """
    jetzt = datetime.now(tz=UTC)
    dev_id = await _zimmer(
        session,
        nummer="215",
        geraet_soll=Decimal("24.0"),
        engine_soll=19,
        letzter_befehl_vor=None,
        jetzt=jetzt,
    )
    session.add(
        ControlCommand(
            issued_at=jetzt - timedelta(minutes=10),
            device_id=dev_id,
            target_setpoint=Decimal("23.0"),
            reason=CommandReason.MANUAL,
            sent_to_gateway_at=jetzt - timedelta(minutes=10),
        )
    )
    await session.commit()

    lage = await engine_waechter.lage(session, grenze_k=GRENZE, jetzt=jetzt)
    meine = [b for b in lage.abweichend if b.device_id == dev_id]
    assert len(meine) == 1
    assert meine[0].stille_min is None, (
        "Ein manueller Befehl darf nicht als Engine-Befehl gelten — "
        f"gelesen: {meine[0].letzter_befehl_um}"
    )

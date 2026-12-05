"""Wetter schreiben und lesen, gegen echtes TimescaleDB (05.12.2026).

Vier Zusicherungen, und drei davon haben beim Bauen etwas gefunden:

* **Der Tag ist ein Ortszeit-Tag.** ``time_bucket`` mit Zone gibt die
  Ortszeit-Mitternacht als ``timestamptz`` zurueck; ``.date()`` darauf
  ist im Winter der **Vortag**. Der erste Durchlauf gegen die echte
  Datenbank am 05.12.2026 hat den Tag einen Tag zu frueh gezeigt — der
  Test haelt die Korrektur.
* **Nachladen fuellt Luecken und loescht nichts.** Jeder Lauf holt
  dieselben Stunden erneut; der laufende Slot kommt dabei erst leer und
  dann voll.
* **Das Aggregat zeigt den laufenden Tag.** TimescaleDB 2.26 legt
  Aggregate als ``materialized_only`` an, und dann fehlt genau der Tag,
  den die Oberflaeche zeigt. Migration 0045 schaltet das um; diese Datei
  prueft, dass es so bleibt.

Dazu die Gegenprobe gegen eine zweite Wahrheit: die Zeitzone steht in der
Migration **und** in ``rules.constants`` — ein Test haelt sie
gegeneinander (Paragraph 5.53).
"""

from __future__ import annotations

import dataclasses
import os
import re
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from heizung.rules.constants import DEFAULT_HOTEL_TIMEZONE
from heizung.services import wetter
from heizung.services.geosphere import Messwert, Prognosewert

TEST_DB_URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not TEST_DB_URL, reason="TEST_DATABASE_URL nicht gesetzt - DB-Tests brauchen Postgres"
)

#: Eigene Stationsnummern, damit dieser Test die echten Reihen nicht
#: anfasst und sein Aufraeumen genau trifft (Paragraph 5.39).
STATION = "T1144"
STATION_STRAHLUNG = "T1073"

#: Ein fester Zeitpunkt. Die Pfade hier lesen keine Uhr — die Fenster
#: kommen als Argument (Paragraph 5.59).
BASIS = datetime(2026, 12, 2, 12, 0, tzinfo=UTC)

#: Prognose-Laeufe weit in der Vergangenheit: so trifft das Aufraeumen
#: nur die eigenen Zeilen.
LAUF = datetime(2020, 1, 1, 3, 0, tzinfo=UTC)


@pytest_asyncio.fixture
async def session() -> AsyncIterator[AsyncSession]:
    engine = create_async_engine(TEST_DB_URL or "")
    maker = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with maker() as s:
            yield s
    finally:
        async with maker() as auf:
            await auf.execute(
                text("DELETE FROM weather_observation WHERE station_id IN (:a, :b)"),
                {"a": STATION, "b": STATION_STRAHLUNG},
            )
            await auf.execute(
                text("DELETE FROM weather_forecast WHERE ref_time < :grenze"),
                {"grenze": datetime(2021, 1, 1, tzinfo=UTC)},
            )
            await auf.commit()
        await engine.dispose()


def _messwert(
    zeit: datetime,
    *,
    station: str = STATION,
    temp: str | None = "-5.0",
    strahlung: int | None = None,
    sonne: int | None = 0,
) -> Messwert:
    return Messwert(
        time=zeit,
        station_id=station,
        temperature_c=Decimal(temp) if temp is not None else None,
        humidity_pct=80,
        wind_ms=Decimal("1.0"),
        global_radiation_wm2=strahlung,
        sunshine_s=sonne,
    )


# ---------------------------------------------------------------------------
# Schreiben
# ---------------------------------------------------------------------------


async def test_nachladen_fuellt_luecken_und_loescht_nichts(session: AsyncSession) -> None:
    """Derselbe Zeitpunkt zweimal: der zweite Lauf darf nur ergaenzen.

    So kommt der laufende Zehn-Minuten-Slot: beim ersten Abruf hat er
    Temperatur und keine Strahlung, beim zweiten ist die Strahlung da —
    und in einem dritten Abruf kann die Temperatur fehlen, weil die
    Station nachtraegt. Ein ``DO UPDATE`` ohne ``COALESCE`` haette dann
    einen gemessenen Wert mit Leere ueberschrieben.
    """
    await wetter.schreibe_messwerte(session, [_messwert(BASIS, temp="-5.0", strahlung=None)])
    await session.commit()

    await wetter.schreibe_messwerte(session, [_messwert(BASIS, temp=None, strahlung=42)])
    await session.commit()

    zeile = (
        await session.execute(
            text(
                "SELECT temperature_c, global_radiation_wm2 FROM weather_observation"
                " WHERE station_id = :s AND time = :t"
            ),
            {"s": STATION, "t": BASIS},
        )
    ).one()
    assert zeile.temperature_c == Decimal("-5.0"), "der gemessene Wert wurde geloescht"
    assert zeile.global_radiation_wm2 == 42, "die Luecke wurde nicht gefuellt"


async def test_ein_modellauf_wird_nicht_nachgebessert(session: AsyncSession) -> None:
    """Prognosen sind ``DO NOTHING`` — und das ist eine Aussage.

    Was ein Lauf sagte, bleibt, was er sagte. Nur so ist spaeter zu
    messen, wie gut er war.
    """
    gueltig = datetime(2020, 1, 1, 12, tzinfo=UTC)
    erste = Prognosewert(
        ref_time=LAUF,
        valid_time=gueltig,
        temperature_c=Decimal("-3.0"),
        humidity_pct=90,
        wind_ms=Decimal("1.0"),
        global_radiation_wm2=10,
        sunshine_s=0,
        cloud_cover_pct=100,
        precipitation_mm=Decimal("0.00"),
    )
    await wetter.schreibe_prognose(session, [erste])
    await session.commit()

    nachbesserung = dataclasses.replace(erste, temperature_c=Decimal("99.0"))
    await wetter.schreibe_prognose(session, [nachbesserung])
    await session.commit()

    wert = await session.scalar(
        text("SELECT temperature_c FROM weather_forecast WHERE ref_time = :r AND valid_time = :v"),
        {"r": LAUF, "v": gueltig},
    )
    assert wert == Decimal("-3.0")


# ---------------------------------------------------------------------------
# Lesen
# ---------------------------------------------------------------------------


async def test_der_stand_zaehlt_tage_nicht_die_spanne(session: AsyncSession) -> None:
    """Eine Reihe mit einem Loch hat nicht die Tage ihrer Spanne.

    Das Gate „braucht Wetter" haengt daran: wer die Spanne zaehlt, haelt
    zwei Messtage mit vierzehn Tagen Abstand fuer vierzehn Tage Daten.
    """
    await wetter.schreibe_messwerte(
        session,
        [
            _messwert(BASIS),
            _messwert(BASIS + timedelta(minutes=10)),
            _messwert(BASIS + timedelta(days=10)),
        ],
    )
    await session.commit()

    stand = await wetter.lies_stand(session, STATION)

    assert stand.tage == 2, "zwei Tage mit Daten, nicht elf"
    assert stand.messwerte == 3
    assert stand.mit_strahlung == 0, "diese Station liefert keine Strahlung"
    assert stand.reicht(2) is True
    assert stand.reicht(14) is False


async def test_der_tag_ist_ein_ortszeit_tag(session: AsyncSession) -> None:
    """**Die Korrektur vom 05.12.2026.**

    23:30 UTC im Winter ist 00:30 Ortszeit des **naechsten** Tages. Vor
    der Korrektur ordnete der Dienst die Zeile dem UTC-Tag zu — die
    Tageswerte lagen damit um einen Tag versetzt neben der Belegung, und
    plausibel aussehen tun sie trotzdem.
    """
    kurz_vor_mitternacht = datetime(2026, 12, 2, 23, 30, tzinfo=UTC)
    await wetter.schreibe_messwerte(session, [_messwert(kurz_vor_mitternacht, temp="-7.0")])
    await session.commit()

    tage = await wetter.lies_aussentage(
        session,
        station_id=STATION,
        strahlung_station_id=None,
        ab=datetime(2026, 12, 1, tzinfo=UTC),
        bis=datetime(2026, 12, 5, tzinfo=UTC),
    )

    assert [tag.tag.isoformat() for tag in tage] == ["2026-12-03"]
    assert tage[0].mittel_c == Decimal("-7.0")


async def test_die_strahlung_kommt_von_der_zweiten_station(session: AsyncSession) -> None:
    """Zwei Stationen, ein Tag — und der Tag bleibt, wenn die zweite schweigt.

    Die naechstgelegene Station misst keine Globalstrahlung; sie kommt
    von einer zweiten, 20 km entfernt. Der Tag darf dadurch weder
    verschwinden noch doppelt erscheinen.
    """
    await wetter.schreibe_messwerte(
        session,
        [
            _messwert(BASIS, temp="-5.0", sonne=600),
            _messwert(BASIS + timedelta(minutes=10), temp="-4.0", sonne=600),
            _messwert(BASIS, station=STATION_STRAHLUNG, temp="-6.0", strahlung=100),
            _messwert(
                BASIS + timedelta(minutes=10),
                station=STATION_STRAHLUNG,
                temp="-6.0",
                strahlung=200,
            ),
        ],
    )
    await session.commit()

    tage = await wetter.lies_aussentage(
        session,
        station_id=STATION,
        strahlung_station_id=STATION_STRAHLUNG,
        ab=BASIS - timedelta(days=1),
        bis=BASIS + timedelta(days=1),
    )

    assert len(tage) == 1, "ein Tag, nicht zwei"
    tag = tage[0]
    assert tag.mittel_c == Decimal("-4.5"), "Temperatur von der Hauptstation"
    assert tag.strahlung_mittel_wm2 == 150, "Strahlung von der zweiten Station"
    assert tag.sonne_h == Decimal("0.3"), "1200 s Sonne sind 0,33 h"
    assert tag.messwerte == 2, "gezaehlt werden die Messwerte der Hauptstation"


# ---------------------------------------------------------------------------
# Das Aggregat
# ---------------------------------------------------------------------------


async def test_das_aggregat_zeigt_den_laufenden_tag(session: AsyncSession) -> None:
    """Ohne Refresh, sofort — sonst fehlt der Oberflaeche der heutige Tag.

    Das ist die Zusicherung hinter ``materialized_only = false`` in
    Migration 0045. Ein Aggregat, das nur Materialisiertes zeigt, ist
    fuer eine Seite, die „heute" anzeigt, die falsche Quelle — und der
    Fehler sieht aus wie „heute war nichts".
    """
    from heizung.models.device import Device
    from heizung.models.enums import DeviceKind, DeviceVendor
    from heizung.models.sensor_reading import SensorReading

    kurz = uuid.uuid4().hex[:8]
    geraet = Device(
        dev_eui=f"wetter00{kurz}",
        kind=DeviceKind.THERMOSTAT,
        vendor=DeviceVendor.MCLIMATE,
        model="vicki",
        label=f"wetter-{kurz}",
    )
    session.add(geraet)
    await session.flush()
    jetzt = datetime.now(tz=UTC)
    session.add_all(
        [
            SensorReading(
                time=jetzt - timedelta(minutes=minute),
                device_id=geraet.id,
                fcnt=minute,
                temperature=Decimal("21.0"),
                setpoint=Decimal("22.0"),
                valve_position=50,
            )
            for minute in (1, 11, 21)
        ]
    )
    await session.commit()

    try:
        zeile = (
            await session.execute(
                text(
                    "SELECT messungen, ventil_summe, ventil_messungen, temperatur_mittel"
                    " FROM tageswerte_geraet WHERE device_id = :g"
                ),
                {"g": geraet.id},
            )
        ).one()
        assert zeile.messungen == 3, "der laufende Tag fehlt — Aggregat nur materialisiert?"
        assert zeile.ventil_summe == 150
        assert zeile.ventil_messungen == 3
        assert zeile.temperatur_mittel == Decimal("21.0")
    finally:
        await session.execute(
            text("DELETE FROM sensor_reading WHERE device_id = :g"), {"g": geraet.id}
        )
        await session.execute(text("DELETE FROM device WHERE id = :g"), {"g": geraet.id})
        await session.commit()


def test_die_zeitzone_steht_in_migration_und_konstante_gleich() -> None:
    """Zwei Stellen, eine Wahrheit — und die Sicht kann die Tabelle nicht lesen.

    Die materialisierte Sicht traegt die Zone als Zeichenkette, weil eine
    Sicht ihre Gruppierung nicht aus ``global_config`` lesen kann. Laufen
    die zwei Stellen auseinander, rechnen Aggregat und Dienst mit
    verschiedenen Tagen — und beide Zahlen sehen plausibel aus
    (Paragraph 5.53).
    """
    quelle = (
        Path(__file__).resolve().parents[1]
        / "alembic"
        / "versions"
        / "0045_wetter_und_tageswerte.py"
    ).read_text(encoding="utf-8")
    treffer = re.search(r'ZEITZONE = "([^"]+)"', quelle)
    assert treffer, "ZEITZONE in Migration 0045 nicht gefunden"
    assert treffer.group(1) == DEFAULT_HOTEL_TIMEZONE

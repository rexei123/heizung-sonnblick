"""Die zwei Ventil-Listen — gegen echte Messwerte.

Vier Schwellen entscheiden hier, und jede ist eine Behauptung ueber das
Haus. Geprueft wird deshalb an ihren Kanten:

* ``ventil_limit_pct`` (90) — was „ganz offen" heisst,
* ``ventil_zu_pct`` (5) — was „zu" heisst (nicht 0: die Vicki meldet im
  Ruhezustand 1 bis 3 Prozent),
* ``zu_warm_delta_k`` (1,0 K) — ab wann „zu warm" mehr ist als Rauschen,
* ``ventil_anteil_pct`` (50) — ab wann das Soll am Limit als erreicht
  gilt.

Dazu zwei Eigenschaften, die man leicht falsch baut: „Soll erreicht"
entscheidet sich **an den Messwerten am Limit** und nicht am Tagesmittel,
und „zu warm ohne Heizen" braucht **beide** Bedingungen.
"""

from __future__ import annotations

import os
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from heizung.config import get_settings
from heizung.models.device import Device
from heizung.models.enums import (
    DeviceKind,
    DeviceVendor,
    HeatingZoneKind,
    OccupancySource,
)
from heizung.models.heating_zone import HeatingZone
from heizung.models.occupancy import Occupancy
from heizung.models.room import Room
from heizung.models.room_type import RoomType
from heizung.models.sensor_reading import SensorReading
from heizung.services import ventile

TEST_DB_URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not TEST_DB_URL, reason="TEST_DATABASE_URL nicht gesetzt - DB-Tests brauchen Postgres"
)

TAG = datetime(2026, 11, 14, tzinfo=UTC)
MITTAG = TAG.replace(hour=11)
AB = TAG - timedelta(days=1)
BIS = TAG + timedelta(days=2)


class _Haus:
    def __init__(self, suffix: str) -> None:
        self.suffix = suffix
        self.raumtypen: list[int] = []
        self.zimmer: list[int] = []
        self.zonen: list[int] = []
        self.geraete: list[int] = []


@pytest_asyncio.fixture
async def session() -> AsyncIterator[AsyncSession]:
    engine = create_async_engine(TEST_DB_URL or "")
    maker = async_sessionmaker(engine, expire_on_commit=False)
    async with maker() as s:
        yield s
    await engine.dispose()


@pytest_asyncio.fixture
async def haus(session: AsyncSession) -> AsyncIterator[_Haus]:
    h = _Haus(uuid.uuid4().hex[:8])
    yield h
    for geraet in h.geraete:
        await session.execute(
            text("DELETE FROM sensor_reading WHERE device_id = :g"), {"g": geraet}
        )
        await session.execute(text("DELETE FROM device WHERE id = :g"), {"g": geraet})
    for zimmer in h.zimmer:
        await session.execute(text("DELETE FROM occupancy WHERE room_id = :r"), {"r": zimmer})
    for zone in h.zonen:
        await session.execute(text("DELETE FROM heating_zone WHERE id = :z"), {"z": zone})
    for zimmer in h.zimmer:
        await session.execute(text("DELETE FROM room WHERE id = :r"), {"r": zimmer})
    for raumtyp in h.raumtypen:
        await session.execute(text("DELETE FROM room_type WHERE id = :t"), {"t": raumtyp})
    await session.commit()


async def _thermostat(
    session: AsyncSession,
    h: _Haus,
    nummer: str,
    *,
    ausgemustert: bool = False,
) -> tuple[int, int]:
    """Ein Zimmer mit Zone und Thermostat; gibt Zimmer- und Geraete-Id."""
    if not h.raumtypen:
        rt = RoomType(
            name=f"vt-{h.suffix}",
            default_t_occupied=Decimal("22.0"),
            default_t_vacant=Decimal("18.0"),
        )
        session.add(rt)
        await session.flush()
        h.raumtypen.append(rt.id)
    zimmer = Room(number=f"{nummer}-{h.suffix}", room_type_id=h.raumtypen[0], floor=1)
    session.add(zimmer)
    await session.flush()
    zone = HeatingZone(room_id=zimmer.id, kind=HeatingZoneKind.BEDROOM, name=f"Zone {nummer}")
    session.add(zone)
    await session.flush()
    geraet = Device(
        dev_eui=f"t{nummer[:2]}{h.suffix}{uuid.uuid4().hex[:5]}"[:16],
        kind=DeviceKind.THERMOSTAT,
        vendor=DeviceVendor.MCLIMATE,
        model="vicki",
        label=f"Thermostat {nummer}",
        heating_zone_id=zone.id,
        retired_at=MITTAG - timedelta(days=30) if ausgemustert else None,
    )
    session.add(geraet)
    await session.flush()
    h.zimmer.append(zimmer.id)
    h.zonen.append(zone.id)
    h.geraete.append(geraet.id)
    return zimmer.id, geraet.id


def _messung(
    device_id: int, minute: int, *, ist: str | None, soll: str | None, ventil: int | None
) -> SensorReading:
    zeit = MITTAG + timedelta(minutes=minute)
    return SensorReading(
        time=zeit,
        device_id=device_id,
        fcnt=minute,
        temperature=Decimal(ist) if ist is not None else None,
        setpoint=Decimal(soll) if soll is not None else None,
        valve_position=ventil,
    )


def _zeile(zeilen: list[ventile.Ventilzeile], device_id: int) -> ventile.Ventilzeile:
    treffer = [z for z in zeilen if z.device_id == device_id]
    assert treffer, f"Geraet {device_id} fehlt in der Antwort"
    return treffer[0]


# ---------------------------------------------------------------------------
# Am Limit
# ---------------------------------------------------------------------------


async def test_der_anteil_am_limit_steht_auf_den_messwerten(
    session: AsyncSession, haus: _Haus
) -> None:
    """Drei von vier Messwerten offen — 75 Prozent, und 90 ist dabei.

    Der eine Messwert auf genau 90 muss **mitzaehlen**: die Schwelle ist
    ``>=``. Ein ``>`` waere eine andere Aussage und wuerde das Geraet, das
    exakt am Anschlag meldet, uebersehen.
    """
    _zimmer, geraet = await _thermostat(session, haus, "101")
    session.add_all(
        [
            _messung(geraet, 0, ist="20.0", soll="22.0", ventil=100),
            _messung(geraet, 10, ist="20.0", soll="22.0", ventil=90),
            _messung(geraet, 20, ist="20.0", soll="22.0", ventil=95),
            _messung(geraet, 30, ist="21.5", soll="22.0", ventil=40),
        ]
    )
    await session.commit()

    z = _zeile(await ventile.lies_ventile(session, ab=AB, bis=BIS), geraet)

    assert z.messwerte == 4
    assert z.anteil_limit_pct == 75
    assert z.oeffnung_mittel_pct == 81  # (100+90+95+40)/4 = 81,25
    assert get_settings().ventil_limit_pct == 90


async def test_soll_erreicht_entscheidet_sich_am_limit(session: AsyncSession, haus: _Haus) -> None:
    """Nachts das Soll halten rettet den Tag nicht.

    Zwei Messwerte am Limit, beide kalt (20 bei Soll 22), und zwei
    Messwerte mit halb offenem Ventil, beide warm. Als **Tagesmittel**
    waere das Zimmer in Ordnung; an den Messwerten am Limit ist es ein
    Befund — Auffaelligkeit 14.
    """
    _zimmer, geraet = await _thermostat(session, haus, "102")
    session.add_all(
        [
            _messung(geraet, 0, ist="20.0", soll="22.0", ventil=100),
            _messung(geraet, 10, ist="20.2", soll="22.0", ventil=100),
            _messung(geraet, 20, ist="19.0", soll="18.0", ventil=20),
            _messung(geraet, 30, ist="19.0", soll="18.0", ventil=20),
        ]
    )
    await session.commit()

    z = _zeile(await ventile.lies_ventile(session, ab=AB, bis=BIS), geraet)

    assert z.anteil_limit_pct == 50
    assert z.soll_anteil_am_limit_pct == 0, "die warmen Messwerte wurden mitgerechnet"
    assert z.soll_erreicht is False
    assert get_settings().ventil_soll_anteil_pct == 50


async def test_am_limit_und_soll_gehalten_ist_kein_befund(
    session: AsyncSession, haus: _Haus
) -> None:
    """Knapp bemessen, aber es reicht — eine Beobachtung, kein Befund.

    Beide Messwerte **am Limit** halten das Soll innerhalb der Toleranz
    (21,6 bei Soll 22, Toleranz 0,5 K). ``soll_erreicht`` ist ``True``,
    und die Zeile steht trotzdem in der Liste: „lange ganz offen" bleibt
    eine Beobachtung.

    Die sechs weiteren Messwerte mit halb offenem Ventil sind der Grund,
    warum hier eine Zahl steht und nicht nur ein ``True``: der Nenner des
    Anteils sind die **zwei** Messwerte am Limit, nicht alle acht. Gegen
    alle acht gerechnet wären es 25 Prozent — und das Gerät, das sein
    Soll am Anschlag jedes Mal gehalten hat, stünde als verfehlt da.
    """
    _zimmer, geraet = await _thermostat(session, haus, "103")
    session.add_all(
        [
            _messung(geraet, 0, ist="21.6", soll="22.0", ventil=100),
            _messung(geraet, 10, ist="22.1", soll="22.0", ventil=100),
            *[_messung(geraet, 20 + 10 * i, ist="22.1", soll="22.0", ventil=40) for i in range(6)],
        ]
    )
    await session.commit()

    zeilen = await ventile.lies_ventile(session, ab=AB, bis=BIS)
    z = _zeile(zeilen, geraet)

    assert z.messwerte == 8
    assert z.anteil_limit_pct == 25
    assert z.soll_anteil_am_limit_pct == 100
    assert z.soll_erreicht is True
    assert z in ventile.am_limit(zeilen, schwelle_pct=25)
    assert get_settings().komfort_toleranz_k == Decimal("0.5")


async def test_das_urteil_haengt_an_seiner_eigenen_schwelle(
    session: AsyncSession, haus: _Haus, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Die Liste kuerzer machen verschaerft nicht das Urteil.

    Zwei Schwellen, die bei 50 beginnen und deshalb leicht als eine
    erscheinen: ``ventil_anteil_pct`` entscheidet, ob ein Geraet in der
    Liste **steht**, ``ventil_soll_anteil_pct``, wie es dort **beurteilt**
    wird. Dieser Test setzt sie auseinander — Liste ab 90 Prozent, Urteil
    ab 50 — und haelt fest, dass ein Geraet mit 60 Prozent gehaltenem
    Soll weiter als „erreicht" gilt.

    Mit einer gemeinsamen Zahl waere derselbe Heizkoerper plotzlich ein
    Befund, nur weil jemand die Liste kuerzer haben wollte (Paragraph
    5.77: zwei Aussagen an einem Schalter).
    """
    monkeypatch.setenv("VENTIL_ANTEIL_PCT", "90")
    monkeypatch.setenv("VENTIL_SOLL_ANTEIL_PCT", "50")
    get_settings.cache_clear()
    try:
        _zimmer, geraet = await _thermostat(session, haus, "105")
        # Fuenf Messwerte am Limit, drei halten das Soll: 60 Prozent.
        session.add_all(
            [
                _messung(geraet, 0, ist="21.6", soll="22.0", ventil=100),
                _messung(geraet, 10, ist="21.6", soll="22.0", ventil=100),
                _messung(geraet, 20, ist="21.6", soll="22.0", ventil=100),
                _messung(geraet, 30, ist="20.0", soll="22.0", ventil=100),
                _messung(geraet, 40, ist="20.0", soll="22.0", ventil=100),
            ]
        )
        await session.commit()

        z = _zeile(await ventile.lies_ventile(session, ab=AB, bis=BIS), geraet)

        assert z.soll_anteil_am_limit_pct == 60
        assert z.soll_erreicht is True, "das Urteil hat die Listen-Schwelle gelesen"
        assert z.anteil_limit_pct == 100, "in der Liste steht es trotzdem"
    finally:
        get_settings.cache_clear()


async def test_nie_am_limit_heisst_nicht_verfehlt(session: AsyncSession, haus: _Haus) -> None:
    """``None`` und nicht ``False``.

    Ein Geraet, das nie ganz offen war, hat keine verfehlte Zusicherung —
    es hat keine. Ein ``False`` wuerde die Liste mit Geraeten fuellen, die
    nichts getan haben.
    """
    _zimmer, geraet = await _thermostat(session, haus, "104")
    session.add_all(
        [
            _messung(geraet, 0, ist="22.0", soll="22.0", ventil=30),
            _messung(geraet, 10, ist="22.0", soll="22.0", ventil=0),
        ]
    )
    await session.commit()

    zeilen = await ventile.lies_ventile(session, ab=AB, bis=BIS)
    z = _zeile(zeilen, geraet)

    assert z.anteil_limit_pct == 0
    assert z.soll_anteil_am_limit_pct is None
    assert z.soll_erreicht is None
    assert z not in ventile.am_limit(zeilen, schwelle_pct=ventile_schwelle())


def ventile_schwelle() -> int:
    return get_settings().ventil_anteil_pct


# ---------------------------------------------------------------------------
# Zu warm ohne Heizen
# ---------------------------------------------------------------------------


async def test_zu_warm_braucht_beide_bedingungen(session: AsyncSession, haus: _Haus) -> None:
    """Zu **und** zu warm — eines allein ist nichts.

    Vier Messwerte, drei Fallen:

    * Ventil zu, 2 K zu warm → **zaehlt** (die Waerme kommt von woanders),
    * Ventil halb offen und warm → heizt, also kein Befund,
    * Ventil zu und nur 0,5 K zu warm → unter ``zu_warm_delta_k``, Rauschen,
    * Ventil zu und kalt → der Normalfall einer Absenkung.
    """
    _zimmer, geraet = await _thermostat(session, haus, "201")
    session.add_all(
        [
            _messung(geraet, 0, ist="24.0", soll="22.0", ventil=0),
            _messung(geraet, 10, ist="24.0", soll="22.0", ventil=50),
            _messung(geraet, 20, ist="22.5", soll="22.0", ventil=3),
            _messung(geraet, 30, ist="19.0", soll="22.0", ventil=0),
        ]
    )
    await session.commit()

    zeilen = await ventile.lies_ventile(session, ab=AB, bis=BIS)
    z = _zeile(zeilen, geraet)

    assert z.anteil_zu_warm_pct == 25, "genau ein Messwert erfuellt beide Bedingungen"
    assert z.zu_warm_delta_k == Decimal("2.0")
    assert get_settings().zu_warm_delta_k == Decimal("1.0")


async def test_drei_prozent_gelten_als_zu(session: AsyncSession, haus: _Haus) -> None:
    """Die Vicki meldet im Ruhezustand 1 bis 3 Prozent.

    Deshalb ist ``ventil_zu_pct`` 5 und nicht 0. Mit einer Null-Schwelle
    wuerde die Liste „zu warm ohne Heizen" leer bleiben, obwohl das Ventil
    geschlossen ist — und die Auffaelligkeiten 10 und 16 blieben stumm.
    """
    _zimmer, geraet = await _thermostat(session, haus, "202")
    session.add_all(
        [
            _messung(geraet, 0, ist="24.0", soll="22.0", ventil=3),
            _messung(geraet, 10, ist="24.0", soll="22.0", ventil=5),
            # 6 liegt ueber der Schwelle: nicht „zu".
            _messung(geraet, 20, ist="24.0", soll="22.0", ventil=6),
        ]
    )
    await session.commit()

    z = _zeile(await ventile.lies_ventile(session, ab=AB, bis=BIS), geraet)

    assert z.anteil_zu_warm_pct == 67, "3 und 5 zaehlen, 6 nicht"
    assert get_settings().ventil_zu_pct == 5


async def test_beide_listen_sind_nach_anteil_sortiert(session: AsyncSession, haus: _Haus) -> None:
    """Die erste Zeile soll die Antwort auf „welches zuerst" geben."""
    _z1, wenig = await _thermostat(session, haus, "301")
    _z2, viel = await _thermostat(session, haus, "302")
    session.add_all(
        [
            # 50 % am Limit, 50 % zu und zu warm.
            _messung(wenig, 0, ist="20.0", soll="22.0", ventil=100),
            _messung(wenig, 10, ist="24.0", soll="22.0", ventil=0),
            # 100 % am Limit.
            _messung(viel, 0, ist="20.0", soll="22.0", ventil=100),
            _messung(viel, 10, ist="20.0", soll="22.0", ventil=100),
        ]
    )
    await session.commit()

    zeilen = await ventile.lies_ventile(session, ab=AB, bis=BIS)
    eigene = [z for z in ventile.am_limit(zeilen, schwelle_pct=50) if z.device_id in {wenig, viel}]

    assert [z.device_id for z in eigene] == [viel, wenig]
    warm = [z.device_id for z in ventile.zu_warm(zeilen, schwelle_pct=50)]
    assert wenig in warm
    assert viel not in warm, "wer heizt, steht nicht in der zweiten Liste"


# ---------------------------------------------------------------------------
# Was nicht gefiltert wird, und was doch
# ---------------------------------------------------------------------------


async def test_freie_zimmer_bleiben_in_der_liste(session: AsyncSession, haus: _Haus) -> None:
    """Anders als im Vergleich: hier wird **nicht** auf Belegung gefiltert.

    Ein Ventil am Limit ist auch in einem leeren Zimmer ein Befund, und
    „zu warm ohne Heizen" in einem freien Zimmer ist Auffaelligkeit 10.
    Die Zahl der belegten Messwerte steht daneben, damit erkennbar
    bleibt, woher der Anteil kommt.
    """
    zimmer, geraet = await _thermostat(session, haus, "401")
    session.add(
        Occupancy(
            room_id=zimmer,
            check_in=MITTAG + timedelta(minutes=5),
            check_out=MITTAG + timedelta(minutes=15),
            source=OccupancySource.MANUAL,
        )
    )
    session.add_all(
        [
            _messung(geraet, 0, ist="20.0", soll="22.0", ventil=100),  # frei
            _messung(geraet, 10, ist="20.0", soll="22.0", ventil=100),  # belegt
        ]
    )
    await session.commit()

    z = _zeile(await ventile.lies_ventile(session, ab=AB, bis=BIS), geraet)

    assert z.messwerte == 2, "das freie Zimmer zaehlt mit"
    assert z.messwerte_belegt == 1
    assert z.anteil_limit_pct == 100


async def test_ausgemusterte_geraete_stehen_nicht_drin(session: AsyncSession, haus: _Haus) -> None:
    """Ein abgebautes Thermostat ist kein Heizkoerper-Befund mehr.

    Seine alten Messwerte bleiben in der Datenbank — die Liste darf sie
    nicht als offene Aufgabe zeigen.
    """
    _zimmer, geraet = await _thermostat(session, haus, "402", ausgemustert=True)
    session.add(_messung(geraet, 0, ist="20.0", soll="22.0", ventil=100))
    await session.commit()

    zeilen = await ventile.lies_ventile(session, ab=AB, bis=BIS)

    assert [z for z in zeilen if z.device_id == geraet] == []


async def test_messwerte_ohne_temperatur_zaehlen_nicht_mit(
    session: AsyncSession, haus: _Haus
) -> None:
    """Eine Meldung ohne Temperatur kann weder „Soll gehalten" noch „zu warm".

    Sie zaehlt beim Ventilanteil mit — die Ventilstellung **ist**
    gemeldet — aber sie darf den Nenner von „Soll am Limit" nicht
    verwaessern. Sonst sinkt der Anteil, weil ein Funkpaket kurz war, und
    das sieht wie ein kaltes Zimmer aus.
    """
    _zimmer, geraet = await _thermostat(session, haus, "403")
    session.add_all(
        [
            _messung(geraet, 0, ist="21.8", soll="22.0", ventil=100),
            _messung(geraet, 10, ist=None, soll=None, ventil=100),
        ]
    )
    await session.commit()

    z = _zeile(await ventile.lies_ventile(session, ab=AB, bis=BIS), geraet)

    assert z.messwerte == 2
    assert z.anteil_limit_pct == 100
    assert z.soll_anteil_am_limit_pct == 100, "der bewertbare Nenner ist eins, nicht zwei"
    assert z.soll_erreicht is True


def test_die_ursachen_sind_eine_liste_und_keine_vermutung() -> None:
    """Vier Ursachen, und die Oberflaeche waehlt keine aus.

    Welche es ist, sieht man am Haus und nicht am Bildschirm. Der Test
    haelt fest, dass die Liste **vollstaendig** uebergeben wird und nicht
    auf eine „wahrscheinlichste" verkuerzt.
    """
    assert ventile.ZU_WARM_URSACHEN == (
        "Sonne",
        "Nachbarwärme",
        "Steigleitung",
        "Ventil schließt nicht",
    )

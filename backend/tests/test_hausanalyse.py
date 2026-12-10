"""Tageswerte des Hauses, HGT und Energiesignatur — gegen echte Daten.

Die Zahlen dieses Reiters sind alle **Anteile und Summen ueber
Messwerte**, und solche Zahlen sehen auch dann plausibel aus, wenn der
Nenner falsch ist. Jede Zusicherung hier ist deshalb auf einen Wert
gelegt, der von Hand nachzurechnen ist:

* drei Messwerte mit Ventil 50 Prozent und Zehn-Minuten-Takt sind
  ``3 x 50 x 10/60 = 25,0`` Ventilstunden-Prozent — nicht 150 und nicht
  1,5,
* zwei von drei Messwerten innerhalb der Toleranz sind 67 Prozent,
* ein freies Zimmer unter der Komforttemperatur zaehlt, ein belegtes
  nicht,
* und der Tag, in den ein Messwert fallen soll, ist der **Ortszeit**-Tag
  (derselbe Fallstrick wie in ``test_wetter``).

Die Belegung wird **je Messwert** geprueft, nicht je Tag: ein Zimmer mit
Anreise um 14:00 ist am selben Tag erst frei und dann belegt. Der Test
legt die Belegung deshalb mitten in den Tag und erwartet, dass die
Messwerte davor als „frei" und die danach als „belegt" gezaehlt werden.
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

from heizung.models.device import Device
from heizung.models.enums import DeviceKind, DeviceVendor, HeatingZoneKind, OccupancySource
from heizung.models.heating_zone import HeatingZone
from heizung.models.occupancy import Occupancy
from heizung.models.room import Room
from heizung.models.room_type import RoomType
from heizung.models.sensor_reading import SensorReading
from heizung.services import hausanalyse, wetter
from heizung.services.geosphere import Messwert

TEST_DB_URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not TEST_DB_URL, reason="TEST_DATABASE_URL nicht gesetzt - DB-Tests brauchen Postgres"
)

#: Ein Tag in der Vergangenheit, weit weg von der Fenstergrenze. Absolut
#: und ohne eingefrorene Uhr ist hier zulaessig, weil keine Grenze dieses
#: Moduls gegen „jetzt" rechnet — die Fenster kommen als Argument
#: (Paragraph 5.59, zweiter Nachtrag).
TAG = datetime(2026, 11, 20, tzinfo=UTC)
#: 12:00 Ortszeit an diesem Tag (Winter, UTC+1).
MITTAG = TAG.replace(hour=11)
AB = TAG - timedelta(days=1)
BIS = TAG + timedelta(days=2)

STATION = "T9144"


@pytest_asyncio.fixture
async def session() -> AsyncIterator[AsyncSession]:
    engine = create_async_engine(TEST_DB_URL or "")
    maker = async_sessionmaker(engine, expire_on_commit=False)
    async with maker() as s:
        yield s
    async with maker() as auf:
        await auf.execute(
            text("DELETE FROM weather_observation WHERE station_id = :s"), {"s": STATION}
        )
        await auf.commit()
    await engine.dispose()


@pytest_asyncio.fixture
async def haus(session: AsyncSession) -> AsyncIterator[dict[str, int]]:
    """Ein Zimmer, ein Thermostat, eine Belegung ab Mittag.

    schema_constraint: room.number max 20, device.dev_eui max 16,
    room_type.name max 100 (Paragraph 5.49).
    """
    kurz = uuid.uuid4().hex[:8]
    raumtyp = RoomType(
        name=f"ha-rt-{kurz}",
        default_t_occupied=Decimal("22.0"),
        default_t_vacant=Decimal("18.0"),
    )
    session.add(raumtyp)
    await session.flush()
    zimmer = Room(number=f"ha-{kurz}", room_type_id=raumtyp.id, floor=1)
    session.add(zimmer)
    await session.flush()
    zone = HeatingZone(room_id=zimmer.id, kind=HeatingZoneKind.BEDROOM, name="Hauptzone")
    session.add(zone)
    await session.flush()
    geraet = Device(
        dev_eui=f"haus0000{kurz}",
        kind=DeviceKind.THERMOSTAT,
        vendor=DeviceVendor.MCLIMATE,
        model="vicki",
        label=f"ha-{kurz}",
        heating_zone_id=zone.id,
    )
    session.add(geraet)
    await session.flush()
    session.add(
        Occupancy(
            room_id=zimmer.id,
            check_in=MITTAG,
            check_out=MITTAG + timedelta(days=1),
            source=OccupancySource.MANUAL,
        )
    )
    await session.commit()

    yield {"room": zimmer.id, "zone": zone.id, "device": geraet.id, "room_type": raumtyp.id}

    await session.execute(text("DELETE FROM sensor_reading WHERE device_id = :g"), {"g": geraet.id})
    await session.execute(text("DELETE FROM occupancy WHERE room_id = :r"), {"r": zimmer.id})
    await session.execute(text("DELETE FROM device WHERE id = :g"), {"g": geraet.id})
    await session.execute(text("DELETE FROM heating_zone WHERE id = :z"), {"z": zone.id})
    await session.execute(text("DELETE FROM room WHERE id = :r"), {"r": zimmer.id})
    await session.execute(text("DELETE FROM room_type WHERE id = :t"), {"t": raumtyp.id})
    await session.commit()


def _messung(device_id: int, zeit: datetime, *, ist: str, soll: str, ventil: int) -> SensorReading:
    return SensorReading(
        time=zeit,
        device_id=device_id,
        fcnt=int(zeit.timestamp()) % 60000,
        temperature=Decimal(ist),
        setpoint=Decimal(soll),
        valve_position=ventil,
    )


# ---------------------------------------------------------------------------
# Tageswerte
# ---------------------------------------------------------------------------


async def test_der_index_ist_ventilprozent_mal_dauer(
    session: AsyncSession, haus: dict[str, int]
) -> None:
    """Drei Messwerte mit Ventil 50 sind 25,0 Ventilstunden-Prozent.

    Die Rechnung ist ``50 % x 3 x 10 min = 1500 Prozentminuten = 25,0
    Prozentstunden``. Faellt der Takt heraus, steht hier 150; wird die
    Summe statt des Takts gewichtet, 1500.
    """
    session.add_all(
        [
            _messung(
                haus["device"], MITTAG + timedelta(minutes=m), ist="21.0", soll="22.0", ventil=50
            )
            for m in (0, 10, 20)
        ]
    )
    await session.commit()

    tage = await hausanalyse.lies_haustage(session, ab=AB, bis=BIS)
    tag = _tag(tage, TAG.date())

    assert tag.heizbedarf_index == Decimal("25.0")
    assert tag.messwerte == 3
    assert tag.innen_mittel_c == Decimal("21.0")


async def test_die_komfortquote_zaehlt_nur_belegte_messwerte(
    session: AsyncSession, haus: dict[str, int]
) -> None:
    """Zwei von drei belegten Messwerten halten das Soll — 67 Prozent.

    Der vierte Messwert liegt **vor** der Anreise. Er ist der Wachposten
    gegen „Belegung je Tag": wer den Tagesstatus nimmt, zaehlt ihn mit
    und bekommt 50 Prozent.
    """
    session.add_all(
        [
            # Vor der Anreise: frei, darf die Komfortquote nicht beruehren.
            _messung(
                haus["device"], MITTAG - timedelta(hours=2), ist="17.0", soll="18.0", ventil=0
            ),
            # Belegt: 21,5 liegt in der Toleranz (22,0 - 0,5), 21,0 nicht.
            _messung(
                haus["device"], MITTAG + timedelta(minutes=10), ist="22.0", soll="22.0", ventil=40
            ),
            _messung(
                haus["device"], MITTAG + timedelta(minutes=20), ist="21.5", soll="22.0", ventil=60
            ),
            _messung(
                haus["device"], MITTAG + timedelta(minutes=30), ist="21.0", soll="22.0", ventil=90
            ),
        ]
    )
    await session.commit()

    tag = _tag(await hausanalyse.lies_haustage(session, ab=AB, bis=BIS), TAG.date())

    assert tag.komfortquote_pct == 67, "zwei von drei belegten Messwerten"


async def test_absenkstunden_zaehlen_nur_freie_zimmer(
    session: AsyncSession, haus: dict[str, int]
) -> None:
    """Freie Messwerte unter der Komforttemperatur, in Stunden.

    Zwei Messwerte vor der Anreise mit Soll 18 unter Komfort 22 sind
    ``2 x 10 min = 0,3 h``. Der belegte Messwert mit demselben Soll zaehlt
    nicht — und der freie mit Soll 22 auch nicht, denn abgesenkt ist, was
    **unter** der Komforttemperatur steht.
    """
    session.add_all(
        [
            _messung(
                haus["device"], MITTAG - timedelta(hours=3), ist="18.2", soll="18.0", ventil=0
            ),
            _messung(
                haus["device"],
                MITTAG - timedelta(hours=3, minutes=-10),
                ist="18.1",
                soll="18.0",
                ventil=0,
            ),
            _messung(
                haus["device"], MITTAG - timedelta(hours=2), ist="21.0", soll="22.0", ventil=80
            ),
            _messung(
                haus["device"], MITTAG + timedelta(hours=1), ist="18.0", soll="18.0", ventil=0
            ),
        ]
    )
    await session.commit()

    tag = _tag(await hausanalyse.lies_haustage(session, ab=AB, bis=BIS), TAG.date())

    assert tag.absenkstunden_h == Decimal("0.3"), "zwei freie Messwerte, zehn Minuten Takt"


async def test_die_belegungsquote_kennt_den_belegten_tag(
    session: AsyncSession, haus: dict[str, int]
) -> None:
    """Der Anreisetag und der Folgetag sind belegt, der Vortag nicht.

    Die Belegung laeuft von Mittag bis Mittag des Folgetags; beide Tage
    gelten damit als belegt. Der Vortag hat eine Quote von 0 und ist
    **vorhanden** — eine fehlende Zeile waere ein Loch im Diagramm.
    """
    tage = {t.tag: t for t in await hausanalyse.lies_haustage(session, ab=AB, bis=BIS)}

    vortag = tage[(TAG - timedelta(days=1)).date()]
    anreise = tage[TAG.date()]
    folgetag = tage[(TAG + timedelta(days=1)).date()]

    assert vortag.zimmer_belegt == 0
    assert vortag.belegungsquote_pct == 0
    assert anreise.zimmer_belegt == 1
    assert folgetag.zimmer_belegt == 1
    assert anreise.zimmer_gesamt >= 1
    assert anreise.belegungsquote_pct == round(100 * 1 / anreise.zimmer_gesamt)


async def test_das_aussenwetter_kommt_aus_derselben_quelle(
    session: AsyncSession, haus: dict[str, int]
) -> None:
    """Die Aussentemperatur der Tageszeile ist der Wert aus ``wetter``.

    Zwei Dienste, eine Zahl: die Tageszeile rechnet das Mittel **nicht**
    selbst, sondern nimmt ``lies_aussentage``. Rechnete sie selbst,
    stuenden im Reiter „Haus" und im Reiter „Wetter und Energie" zwei
    Aussentemperaturen fuer denselben Tag (Paragraph 5.53).
    """
    from heizung.config import get_settings

    settings = get_settings()
    station = settings.wetter_station_id
    await wetter.schreibe_messwerte(
        session,
        [
            Messwert(
                time=MITTAG + timedelta(minutes=m),
                station_id=station,
                temperature_c=Decimal(wert),
                humidity_pct=80,
                wind_ms=Decimal("1.0"),
                global_radiation_wm2=None,
                sunshine_s=0,
            )
            for m, wert in ((0, "-6.0"), (10, "-4.0"))
        ],
    )
    await session.commit()
    try:
        tag = _tag(await hausanalyse.lies_haustage(session, ab=AB, bis=BIS), TAG.date())
        assert tag.aussen_mittel_c == Decimal("-5.0")
    finally:
        await session.execute(
            text("DELETE FROM weather_observation WHERE station_id = :s AND time >= :ab"),
            {"s": station, "ab": AB},
        )
        await session.commit()


# ---------------------------------------------------------------------------
# Heizgradtage und Energiesignatur
# ---------------------------------------------------------------------------


def test_heizgradtage_nach_oesterreichischer_definition() -> None:
    """HGT 20/12: Heizgrenze 12 Grad, Norm-Raumtemperatur 20 Grad.

    Die deutsche VDI 2067 rechnet mit 15 Grad Heizgrenze; wer diese
    Zusicherung „korrigiert", rechnet eine andere Groesse und vergleicht
    sie dann mit oesterreichischen Reihen (RUNBOOK Paragraph 10bo).
    """
    assert hausanalyse.heizgradtag(Decimal("12.0")) == Decimal("0.0"), "12 Grad ist kein Heiztag"
    assert hausanalyse.heizgradtag(Decimal("11.9")) == Decimal("8.1")
    assert hausanalyse.heizgradtag(Decimal("-5.0")) == Decimal("25.0")
    assert hausanalyse.heizgradtag(Decimal("14.0")) == Decimal("0.0"), "kein 15-Grad-Grenzwert"


def test_kein_wetter_ist_nicht_null_heizgradtage() -> None:
    """``None`` und ``0`` sind verschiedene Aussagen.

    Eine Luecke in der Wetterreihe als milden Tag zu zaehlen gibt der
    Energiesignatur einen Punkt bei HGT 0, der dort nicht hingehoert —
    und der zieht die Gerade flacher, also genau in die Richtung, die
    „wir heizen zu viel" aussehen laesst.
    """
    assert hausanalyse.heizgradtag(None) is None


def test_die_signatur_braucht_genug_tage() -> None:
    """Unter ``wetter_min_tage`` gibt es keine Gerade, sondern ``None``."""
    tage = [
        hausanalyse.Haustag(
            tag=(TAG + timedelta(days=i)).date(),
            innen_mittel_c=Decimal("21.0"),
            aussen_mittel_c=Decimal("0.0"),
            zimmer_gesamt=1,
            zimmer_belegt=1,
            belegungsquote_pct=100,
            heizbedarf_index=Decimal("100.0"),
            ventil_mittel_pct=None,
            komfortquote_pct=100,
            absenkstunden_h=Decimal("0.0"),
            panel_kwh=None,
            messwerte=10,
        )
        for i in range(5)
    ]
    assert hausanalyse.energiesignatur(tage) is None


def test_die_signatur_findet_den_ausreisser() -> None:
    """Eine Gerade durch zwanzig Tage, und ein Tag liegt darueber.

    Die Tage folgen genau ``Index = 10 x HGT``; einer traegt das
    Doppelte. Er muss als Ausreisser markiert sein, die anderen nicht —
    sonst ist die Schwelle wirkungslos oder die Gerade falsch gelegt.
    """
    tage = []
    for i in range(20):
        aussen = Decimal(5 - i)  # 5 .. -14 Grad, alle unter der Heizgrenze
        hgt = Decimal(20) - aussen
        index = hgt * Decimal(10)
        if i == 7:
            index = index * Decimal(2)
        tage.append(
            hausanalyse.Haustag(
                tag=(TAG + timedelta(days=i)).date(),
                innen_mittel_c=Decimal("21.0"),
                aussen_mittel_c=aussen,
                zimmer_gesamt=1,
                zimmer_belegt=1,
                belegungsquote_pct=100,
                heizbedarf_index=index,
                ventil_mittel_pct=None,
                komfortquote_pct=100,
                absenkstunden_h=Decimal("0.0"),
                panel_kwh=None,
                messwerte=10,
            )
        )

    signatur = hausanalyse.energiesignatur(tage)

    assert signatur is not None
    assert signatur.tage == 20
    ausreisser = [p for p in signatur.punkte if p.ausreisser]
    assert [p.tag for p in ausreisser] == [(TAG + timedelta(days=7)).date()]
    assert ausreisser[0].abweichung_pct is not None
    assert ausreisser[0].abweichung_pct > Decimal("20.0")


def test_ohne_heiztage_gibt_es_keine_gerade() -> None:
    """Zwanzig milde Tage haben alle HGT 0 — durch sie geht keine Gerade.

    Ohne diese Pruefung waere der Nenner der kleinsten Quadrate null.
    Das ist der Sommerfall, und er kommt jedes Jahr.
    """
    tage = [
        hausanalyse.Haustag(
            tag=(TAG + timedelta(days=i)).date(),
            innen_mittel_c=Decimal("23.0"),
            aussen_mittel_c=Decimal("18.0"),
            zimmer_gesamt=1,
            zimmer_belegt=1,
            belegungsquote_pct=100,
            heizbedarf_index=Decimal("5.0"),
            ventil_mittel_pct=None,
            komfortquote_pct=100,
            absenkstunden_h=Decimal("0.0"),
            panel_kwh=None,
            messwerte=10,
        )
        for i in range(20)
    ]
    assert hausanalyse.energiesignatur(tage) is None


def test_die_einheit_heisst_nicht_kwh() -> None:
    """Der Index ist ein Vergleichswert, keine Energie (Spezifikation)."""
    assert "kWh" not in hausanalyse.INDEX_EINHEIT
    assert hausanalyse.INDEX_EINHEIT == "Ventilstunden-%"


# ---------------------------------------------------------------------------
# Das Innen-Mittel: erst je Zimmer, dann ueber die Zimmer
# ---------------------------------------------------------------------------

#: Ein eigener Tag fuer den Zwei-Zimmer-Fall. Nicht ``TAG``: dort misst
#: die Vorrichtung ``haus`` mit, und das Hausmittel kennt keinen Filter
#: auf „meine Geraete" — es ist das Mittel des ganzen Hauses. Zwei
#: Vorrichtungen am selben Tag wuerden sich also gegenseitig in die
#: Rechnung schreiben (Paragraph 5.39).
TAG_ZWEI = datetime(2026, 11, 10, tzinfo=UTC)
MITTAG_ZWEI = TAG_ZWEI.replace(hour=11)
AB_ZWEI = TAG_ZWEI - timedelta(days=1)
BIS_ZWEI = TAG_ZWEI + timedelta(days=2)


@pytest_asyncio.fixture
async def zwei_zimmer(session: AsyncSession) -> AsyncIterator[dict[str, int]]:
    """Zwei Zimmer, drei Thermostate: eines hat zwei, eines hat eines.

    Genau diese Ungleichheit ist der Fall, um den es geht — ein Zimmer mit
    zwei Fuehlern bringt doppelt so viele Messwerte mit.

    schema_constraint: room.number max 20, device.dev_eui max 16,
    room_type.name max 100 (Paragraph 5.49).
    """
    kurz = uuid.uuid4().hex[:8]
    raumtyp = RoomType(
        name=f"hz-rt-{kurz}",
        default_t_occupied=Decimal("22.0"),
        default_t_vacant=Decimal("18.0"),
    )
    session.add(raumtyp)
    await session.flush()

    kennungen: dict[str, int] = {"room_type": raumtyp.id}
    zimmer_ids: list[int] = []
    zonen_ids: list[int] = []
    geraete_ids: list[int] = []
    for nr, fuehler in ((1, 2), (2, 1)):
        zimmer = Room(number=f"hz{nr}-{kurz}", room_type_id=raumtyp.id, floor=nr)
        session.add(zimmer)
        await session.flush()
        zimmer_ids.append(zimmer.id)
        zone = HeatingZone(room_id=zimmer.id, kind=HeatingZoneKind.BEDROOM, name="Hauptzone")
        session.add(zone)
        await session.flush()
        zonen_ids.append(zone.id)
        for i in range(fuehler):
            geraet = Device(
                dev_eui=f"hz{nr}{i}0000{kurz}",
                kind=DeviceKind.THERMOSTAT,
                vendor=DeviceVendor.MCLIMATE,
                model="vicki",
                label=f"hz{nr}{i}-{kurz}",
                heating_zone_id=zone.id,
            )
            session.add(geraet)
            await session.flush()
            geraete_ids.append(geraet.id)
            kennungen[f"zimmer{nr}_geraet{i}"] = geraet.id
    kennungen["zimmer1"] = zimmer_ids[0]
    kennungen["zimmer2"] = zimmer_ids[1]
    await session.commit()

    yield kennungen

    for geraet_id in geraete_ids:
        await session.execute(
            text("DELETE FROM sensor_reading WHERE device_id = :g"), {"g": geraet_id}
        )
        await session.execute(text("DELETE FROM device WHERE id = :g"), {"g": geraet_id})
    for zone_id in zonen_ids:
        await session.execute(text("DELETE FROM heating_zone WHERE id = :z"), {"z": zone_id})
    for zimmer_id in zimmer_ids:
        await session.execute(text("DELETE FROM room WHERE id = :r"), {"r": zimmer_id})
    await session.execute(text("DELETE FROM room_type WHERE id = :t"), {"t": raumtyp.id})
    await session.commit()


async def test_das_hausmittel_zaehlt_zimmer_und_nicht_thermostate(
    session: AsyncSession, zwei_zimmer: dict[str, int]
) -> None:
    """Erst je Zimmer, dann ueber die Zimmer — mit drei verschiedenen Zahlen.

    Zimmer 1 hat zwei Thermostate: der erste meldet dreimal 24,0 Grad,
    der zweite einmal 20,0 Grad. Das Zimmermittel ist damit
    ``(3 x 24 + 1 x 20) / 4 = 23,0`` — **innerhalb** eines Zimmers wird
    weiter nach Messwerten gewogen, damit ein halb ausgefallener Fuehler
    nicht so schwer zaehlt wie ein vollstaendiger. Zimmer 2 hat einen
    Thermostat mit einem Messwert von 19,0 Grad.

    Richtig ist ``(23,0 + 19,0) / 2 = 21,0``. Die Zahl ist mit Absicht von
    beiden falschen Rechnungen verschieden:

    * ueber alle fuenf Messwerte gewogen — die Formel bis zum 06.12.2026 —
      waeren es ``(72 + 20 + 19) / 5 = 22,2``;
    * ueber die drei Geraetemittel ungewogen ``((24 + 20) / 2 + 19) / 2 =
      20,5``, also die Gewichtung auf der falschen Ebene weggelassen.

    Ein Test mit gleich vielen Messwerten je Geraet koennte die zweite
    Verwechslung nicht sehen (Paragraph 5.59, dieselbe Probe).
    """
    session.add_all(
        [
            _messung(
                zwei_zimmer["zimmer1_geraet0"],
                MITTAG_ZWEI + timedelta(minutes=m),
                ist="24.0",
                soll="22.0",
                ventil=50,
            )
            for m in (0, 10, 20)
        ]
        + [
            _messung(
                zwei_zimmer["zimmer1_geraet1"],
                MITTAG_ZWEI,
                ist="20.0",
                soll="22.0",
                ventil=50,
            ),
            _messung(
                zwei_zimmer["zimmer2_geraet0"],
                MITTAG_ZWEI,
                ist="19.0",
                soll="22.0",
                ventil=50,
            ),
        ]
    )
    await session.commit()

    tage = await hausanalyse.lies_haustage(session, ab=AB_ZWEI, bis=BIS_ZWEI)
    tag = _tag(tage, TAG_ZWEI.date())

    assert tag.innen_mittel_c == Decimal("21.0")
    #: Die Zahl der Messwerte bleibt die Zahl der Messwerte — die
    #: Korrektur betrifft das Mittel, nicht die Zaehlung.
    assert tag.messwerte == 5


async def test_ein_geraet_ohne_zimmer_bleibt_aus_dem_hausmittel(
    session: AsyncSession, zwei_zimmer: dict[str, int]
) -> None:
    """Ein Thermostat im Vorrat hat kein Zimmer und damit keine Stimme.

    Das ist die gewollte Nebenwirkung der Zwei-Stufen-Rechnung: wer kein
    Zimmer hat, kommt in keiner Zimmer-Stufe vor. Vorher ging seine
    Schubladen-Temperatur ins Hausmittel ein.

    Der **Heizbedarf-Index** zaehlt ihn weiter mit: die Korrektur sollte
    das Mittel richtigstellen und nicht gleichzeitig die Energiesignatur
    verschieben (Paragraph 5.1).
    """
    kurz = uuid.uuid4().hex[:8]
    vorrat = Device(
        dev_eui=f"hzv00000{kurz}",
        kind=DeviceKind.THERMOSTAT,
        vendor=DeviceVendor.MCLIMATE,
        model="vicki",
        label=f"hzv-{kurz}",
        heating_zone_id=None,
    )
    session.add(vorrat)
    await session.flush()
    session.add_all(
        [
            _messung(
                zwei_zimmer["zimmer1_geraet0"], MITTAG_ZWEI, ist="22.0", soll="22.0", ventil=50
            ),
            _messung(
                zwei_zimmer["zimmer2_geraet0"], MITTAG_ZWEI, ist="20.0", soll="22.0", ventil=50
            ),
            _messung(vorrat.id, MITTAG_ZWEI, ist="5.0", soll="22.0", ventil=50),
        ]
    )
    await session.commit()
    try:
        tage = await hausanalyse.lies_haustage(session, ab=AB_ZWEI, bis=BIS_ZWEI)
        tag = _tag(tage, TAG_ZWEI.date())

        assert tag.innen_mittel_c == Decimal("21.0")
        assert tag.messwerte == 3
    finally:
        await session.execute(
            text("DELETE FROM sensor_reading WHERE device_id = :g"), {"g": vorrat.id}
        )
        await session.execute(text("DELETE FROM device WHERE id = :g"), {"g": vorrat.id})
        await session.commit()


# ---------------------------------------------------------------------------
# Hauptzahl: mittlere Ventiloeffnung (08.12.2026)
# ---------------------------------------------------------------------------

#: Die Ventilstellungen der folgenden zwei Tests, so gelegt, dass die
#: richtige Rechnung ein anderes Ergebnis hat als jede der beiden
#: naheliegenden falschen. Zimmer 1 hat zwei Thermostate (dreimal 60,
#: einmal 20), Zimmer 2 einen (einmal 10).
_VENTILE = (
    ("zimmer1_geraet0", 60, 3),
    ("zimmer1_geraet1", 20, 1),
    ("zimmer2_geraet0", 10, 1),
)


def _ventilmessungen(zwei_zimmer: dict[str, int]) -> list[SensorReading]:
    return [
        _messung(
            zwei_zimmer[schluessel],
            MITTAG_ZWEI + timedelta(minutes=10 * i),
            ist="21.0",
            soll="22.0",
            ventil=ventil,
        )
        for schluessel, ventil, anzahl in _VENTILE
        for i in range(anzahl)
    ]


async def test_die_ventiloeffnung_zaehlt_zimmer_und_nicht_thermostate(
    session: AsyncSession, zwei_zimmer: dict[str, int]
) -> None:
    """Die Hauptzahl ist zweistufig — mit drei verschiedenen Zahlen.

    Zimmer 1: dreimal 60 Prozent und einmal 20 Prozent, also
    ``(3 x 60 + 1 x 20) / 4 = 50`` Prozent. Zimmer 2: einmal 10 Prozent.
    Richtig ist ``(50 + 10) / 2 = 30,0``.

    Die Zahl ist mit Absicht von beiden falschen Rechnungen verschieden:

    * flach ueber alle fuenf Messwerte waeren es ``(180 + 20 + 10) / 5 =
      42,0`` — das ist die Zahl, die aus der Rohsumme folgt;
    * ungewogen ueber die drei Geraetemittel ``((60 + 20) / 2 + 10) / 2 =
      25,0``, also die Gewichtung auf der falschen Ebene weggelassen.

    Dieselbe Probe wie beim Innen-Mittel, und aus demselben Grund: die
    Grundmenge sind die Zimmer. Wie viele Ventile in einem Zimmer haengen,
    ist eine Eigenschaft der Montage.
    """
    session.add_all(_ventilmessungen(zwei_zimmer))
    await session.commit()

    tage = await hausanalyse.lies_haustage(session, ab=AB_ZWEI, bis=BIS_ZWEI)
    tag = _tag(tage, TAG_ZWEI.date())

    assert tag.ventil_mittel_pct == Decimal("30.0")
    #: Die Rohzahl bleibt unveraendert die Summe: ``210 x 10/60 = 35,0``.
    #: Sie wandert in die CSV, nicht aus dem Datensatz.
    assert tag.heizbedarf_index == Decimal("35.0")


async def test_die_rohzahl_rechnet_sich_in_die_hauptzahl_um(
    session: AsyncSession, zwei_zimmer: dict[str, int]
) -> None:
    """Der Weg von 464177 zu einer Zahl mit Bezug, im Kleinen.

    Der Betreiber sah am 08.12.2026 ``464177 Ventilstunden-%`` in der
    Kachel. Die Zahl ist eine Summe ueber Geraete **und** Zeit; geteilt
    durch die gemessenen Thermostatstunden ergibt sie das **flache**
    Mittel ueber alle Messwerte — hier ``35,0 / (5 x 10/60) = 42,0``
    Prozent.

    Die Hauptzahl ist die zweistufige (30,0, siehe Test davor) und nicht
    diese: 42,0 waegt die Zimmer nach der Zahl ihrer Thermostate. Der
    Test haelt beide Zahlen fest, damit die Bruecke nachrechenbar bleibt
    und der Unterschied nicht als Rundungsfehler durchgeht.
    """
    session.add_all(_ventilmessungen(zwei_zimmer))
    await session.commit()

    heiz = await hausanalyse.lies_heizbedarf(session, ab=AB_ZWEI, bis=BIS_ZWEI)

    assert heiz.ventil_mittel_pct == Decimal("30.0")
    assert heiz.ventilstunden_pct == Decimal("35.0")
    assert heiz.ventil_messwerte == 5
    assert heiz.zimmer_mit_daten == 2
    assert heiz.thermostate == 3
    takt_h = Decimal(10) / Decimal(60)
    flach = heiz.ventilstunden_pct / (Decimal(heiz.ventil_messwerte) * takt_h)
    assert flach.quantize(Decimal("0.1")) == Decimal("42.0")
    #: Der gerundete Nenner steht in der Antwort; er ist die Bruecke, die
    #: in der Meldung vorgerechnet wird.
    assert heiz.gemessene_thermostatstunden == Decimal("0.8")
    #: Das Fenster, nicht „jetzt": die Grenzen kommen als Argument.
    assert heiz.von == AB_ZWEI.date()
    assert heiz.bis == (BIS_ZWEI - timedelta(days=1)).date()


async def test_ein_fenster_ohne_zeilen_ist_leer_und_nicht_null(
    session: AsyncSession, zwei_zimmer: dict[str, int]
) -> None:
    """Ohne Messwerte ``None`` und nicht 0,0.

    0,0 Prozent waere die Aussage „alle Ventile waren geschlossen", und
    die stimmt bei Funkausfall nicht (dieselbe Haltung wie bei
    ``panel_kwh``). Die Zaehler sind 0 — das ist eine Zaehlung und keine
    Messung.
    """
    leer_ab = TAG_ZWEI - timedelta(days=40)
    heiz = await hausanalyse.lies_heizbedarf(session, ab=leer_ab, bis=leer_ab + timedelta(days=1))

    assert heiz.ventil_mittel_pct is None
    assert heiz.zimmer_mit_daten == 0
    assert heiz.thermostate == 0


def _tag(tage: list[hausanalyse.Haustag], gesucht: object) -> hausanalyse.Haustag:
    treffer = [t for t in tage if t.tag == gesucht]
    assert treffer, f"Tag {gesucht} fehlt in {[t.tag for t in tage]}"
    return treffer[0]

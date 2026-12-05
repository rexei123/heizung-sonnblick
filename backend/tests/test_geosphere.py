"""Der GeoSphere-Adapter gegen die Antworten, die die API wirklich gibt (05.12.2026).

**Die Nutzlasten hier sind gemessen, nicht erfunden.** Sie stammen aus
zwei Abrufen am 05.12.2026 gegen
``dataset.api.hub.geosphere.at`` — Station 11144 (Zell am See),
Station 11073 (Mittersill) und der Prognosepunkt bei Kaprun. Die Zahlen
sind gekuerzt, die **Form** ist unveraendert: wo die Zeitpunkte stehen,
wo die Werte haengen, und welche Groesse ``null`` liefert.

**Der wichtigste Fall ist die Globalstrahlung.** Die naechstgelegene
Station (3 km) liefert fuer ``GLOW`` ausschliesslich ``null``; die
Strahlung kommt deshalb von einer zweiten Station (20 km). Ein Adapter,
der daraus eine 0 macht, wuerde eine Nacht und einen bewoelkten Mittag
gleich aussehen lassen — und die Energiesignatur stillschweigend
verfaelschen (Paragraph 5.68).

Kein Netz: die HTTP-Schicht laeuft gegen ``httpx.MockTransport``.
"""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import httpx
import pytest

from heizung.services import geosphere

# ---------------------------------------------------------------------------
# Gemessene Nutzlasten
# ---------------------------------------------------------------------------

#: Station 11144, 06:00 bis 06:20 UTC. ``GLOW`` ist durchgehend ``null``
#: — so liefert diese Station es, jeden Tag.
STATION_11144: dict[str, Any] = {
    "media_type": "application/json",
    "type": "FeatureCollection",
    "version": "v1",
    "timestamps": [
        "2026-12-05T06:00+00:00",
        "2026-12-05T06:10+00:00",
        "2026-12-05T06:20+00:00",
    ],
    "features": [
        {
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [12.786388888888888, 47.29]},
            "properties": {
                "station": "11144",
                "parameters": {
                    "TL": {"name": "Lufttemperatur", "unit": "°C", "data": [-11.4, -11.5, -11.6]},
                    "RF": {"name": "Relative Feuchte", "unit": "%", "data": [89.0, 89.0, 90.0]},
                    "FF": {"name": "Windgeschwindigkeit", "unit": "m/s", "data": [1.4, 2.0, 1.8]},
                    "GLOW": {
                        "name": "Globalstrahlung [W/m²]",
                        "unit": "W/m²",
                        "data": [None, None, None],
                    },
                    "SO": {"name": "Sonnenscheindauer", "unit": "sec", "data": [0.0, 0.0, 600.0]},
                },
            },
        }
    ],
    "datapoints": 15,
}

#: Station 11073: dieselbe Form, aber mit Strahlung — und mit einem
#: leeren ersten Slot. Genau so kam sie am 05.12.2026: der laufende
#: Zehn-Minuten-Wert ist in **allen** Groessen ``null``.
STATION_11073: dict[str, Any] = {
    "timestamps": [
        "2026-12-05T06:00+00:00",
        "2026-12-05T06:10+00:00",
    ],
    "features": [
        {
            "properties": {
                "station": "11073",
                "parameters": {
                    "TL": {"unit": "°C", "data": [None, -10.4]},
                    "RF": {"unit": "%", "data": [None, 89.0]},
                    "FF": {"unit": "m/s", "data": [None, 0.7]},
                    "GLOW": {"unit": "W/m²", "data": [None, 8.0]},
                    "SO": {"unit": "sec", "data": [None, 0.0]},
                },
            }
        }
    ],
}

#: Der Prognosepunkt. ``reference_time`` oben, Stundenschritte, Wind in
#: zwei Komponenten.
PROGNOSE: dict[str, Any] = {
    "reference_time": "2026-12-05T03:00+00:00",
    "type": "FeatureCollection",
    "timestamps": [
        "2026-12-05T08:00+00:00",
        "2026-12-05T09:00+00:00",
    ],
    "features": [
        {
            "geometry": {
                "type": "Point",
                "coordinates": [12.753699999999785, 47.268000000000164],
            },
            "properties": {
                "parameters": {
                    "2t": {"unit": "degree Celsius", "data": [-4.1, -2.7]},
                    "2r": {"unit": "%", "data": [93.98, 93.25]},
                    "10u": {"unit": "m s-1", "data": [0.1, -0.4]},
                    "10v": {"unit": "m s-1", "data": [0.5, 0.2]},
                    "ssrd": {"unit": "W m-2", "data": [45.2, 90.5]},
                    "sund": {"unit": "s", "data": [0.0, 492.8]},
                    "tcc": {"unit": "%", "data": [2.0, 3.5]},
                    "tp": {"unit": "kg m-2", "data": [0.0, 0.1]},
                },
            },
        }
    ],
    "datapoints": 16,
}


def _antwort_auf(nutzlast: dict[str, Any], *, status: int = 200) -> Any:
    """Ein ``MockTransport``-Handler, der immer dieselbe Antwort gibt."""

    def handler(_anfrage: httpx.Request) -> httpx.Response:
        return httpx.Response(status, json=nutzlast)

    return handler


@pytest.fixture
def mit_antwort(monkeypatch: pytest.MonkeyPatch) -> Any:
    """Haengt ``httpx.MockTransport`` in den Adapter, ohne ihn zu aendern.

    Der Adapter baut seinen Client selbst (eine Verbindung je Abruf, kein
    geteilter Zustand). Der Test ersetzt deshalb die Klasse durch eine,
    die denselben Client mit einem Transport baut — produktiver Code
    bekommt davon keinen Test-Schalter (Paragraph 5.20: kein Pfad im
    Produktivcode, der nur fuer Tests da ist).
    """
    original = httpx.AsyncClient

    def setze(nutzlast: dict[str, Any], *, status: int = 200) -> list[httpx.Request]:
        gesehen: list[httpx.Request] = []

        def handler(anfrage: httpx.Request) -> httpx.Response:
            gesehen.append(anfrage)
            return httpx.Response(status, json=nutzlast)

        transport = httpx.MockTransport(handler)
        monkeypatch.setattr(
            geosphere.httpx,
            "AsyncClient",
            lambda **kw: original(transport=transport, **kw),
        )
        return gesehen

    return setze


# ---------------------------------------------------------------------------
# Messwerte
# ---------------------------------------------------------------------------


async def test_die_naechste_station_liefert_keine_strahlung(mit_antwort: Any) -> None:
    """``GLOW`` ist ``None`` und nicht 0 — der Befund, der die zweite Station begruendet.

    Eine 0 hiesse „gemessen, und es war dunkel". Die Station misst nicht,
    und das ist etwas anderes.
    """
    mit_antwort(STATION_11144)

    werte = await geosphere.lies_messwerte(
        "11144", datetime(2026, 12, 5, 6, tzinfo=UTC), datetime(2026, 12, 5, 6, 20, tzinfo=UTC)
    )

    assert len(werte) == 3
    assert all(wert.global_radiation_wm2 is None for wert in werte)
    assert werte[0].temperature_c == Decimal("-11.4")
    assert werte[0].humidity_pct == 89
    assert werte[0].wind_ms == Decimal("1.4")
    assert werte[2].sunshine_s == 600
    assert werte[0].station_id == "11144"


async def test_der_laufende_slot_wird_nicht_geschrieben(mit_antwort: Any) -> None:
    """Eine Zeile, in der **alle** Groessen fehlen, ist keine Messung.

    So kommt der Zehn-Minuten-Slot, der noch laeuft. Wer ihn schreibt,
    hat eine Zeile mit fuenf ``NULL`` in der Zeitreihe — und der
    ``UPSERT`` des Dienstes fuellt sie beim naechsten Lauf nach. Der
    Adapter laesst sie trotzdem weg: eine Zeile ohne einen einzigen Wert
    ist nichts, worueber die Datenbank Buch fuehren muss.
    """
    mit_antwort(STATION_11073)

    werte = await geosphere.lies_messwerte(
        "11073", datetime(2026, 12, 5, 6, tzinfo=UTC), datetime(2026, 12, 5, 6, 10, tzinfo=UTC)
    )

    assert len(werte) == 1, "der leere 06:00-Slot haette wegfallen muessen"
    assert werte[0].time == datetime(2026, 12, 5, 6, 10, tzinfo=UTC)
    assert werte[0].global_radiation_wm2 == 8, "diese Station liefert Strahlung"


async def test_eine_fehlende_groesse_bricht_nichts(mit_antwort: Any) -> None:
    """Fehlt der Schluessel ganz, ist die Groesse ``None`` — keine Ausnahme.

    Die API laesst heute keinen Schluessel weg. Dass sie es nie tut, ist
    eine Annahme ueber einen fremden Dienst, und die traegt dieser
    Adapter nicht (Paragraph 0 S5).
    """
    ohne_wind = {
        "timestamps": ["2026-12-05T06:00+00:00"],
        "features": [{"properties": {"parameters": {"TL": {"data": [-5.0]}}}}],
    }
    mit_antwort(ohne_wind)

    werte = await geosphere.lies_messwerte(
        "11144", datetime(2026, 12, 5, 6, tzinfo=UTC), datetime(2026, 12, 5, 6, 10, tzinfo=UTC)
    )

    assert len(werte) == 1
    assert werte[0].temperature_c == Decimal("-5.0")
    assert werte[0].wind_ms is None
    assert werte[0].sunshine_s is None


async def test_die_abfrage_nennt_station_zeitraum_und_groessen(mit_antwort: Any) -> None:
    """Was der Adapter wirklich anfragt — nicht was sein Docstring sagt.

    Ohne diese Zusicherung koennte der Zeitraum fehlen, und die API
    antwortet dann mit ihrem eigenen Vorgabefenster: der Lauf waere
    gruen, die Luecke blieb (Paragraph 5.55).
    """
    gesehen = mit_antwort(STATION_11144)

    await geosphere.lies_messwerte(
        "11144", datetime(2026, 12, 5, 6, tzinfo=UTC), datetime(2026, 12, 5, 12, tzinfo=UTC)
    )

    assert len(gesehen) == 1
    anfrage = gesehen[0]
    assert "station/historical/tawes-v1-10min" in str(anfrage.url)
    assert anfrage.url.params["station_ids"] == "11144"
    assert anfrage.url.params["start"] == "2026-12-05T06:00"
    assert anfrage.url.params["end"] == "2026-12-05T12:00"
    for code in geosphere.STATION_PARAMETER:
        assert code in anfrage.url.params["parameters"]


# ---------------------------------------------------------------------------
# Prognose
# ---------------------------------------------------------------------------


async def test_der_wind_wird_aus_zwei_komponenten_gerechnet(mit_antwort: Any) -> None:
    """Das Modell gibt Ost und Nord, die Oberflaeche zeigt einen Betrag.

    Gerechnet wird einmal, hier. Wer ``10u`` allein anzeigt, nennt bei
    Nordwind 0 m/s.
    """
    mit_antwort(PROGNOSE)

    werte = await geosphere.lies_prognose(Decimal("47.27"), Decimal("12.757"))

    assert len(werte) == 2
    # sqrt(0.1^2 + 0.5^2) = 0.5099 -> 0.5
    assert werte[0].wind_ms == Decimal("0.5")
    # sqrt(0.4^2 + 0.2^2) = 0.4472 -> 0.4; das Vorzeichen von -0.4 darf
    # nicht durchschlagen.
    assert werte[1].wind_ms == Decimal("0.4")


async def test_die_prognose_traegt_ihren_modellauf(mit_antwort: Any) -> None:
    """``ref_time`` kommt aus der Antwort, nicht aus der Uhr des Servers."""
    mit_antwort(PROGNOSE)

    werte = await geosphere.lies_prognose(Decimal("47.27"), Decimal("12.757"))

    assert all(wert.ref_time == datetime(2026, 12, 5, 3, tzinfo=UTC) for wert in werte)
    assert werte[0].valid_time == datetime(2026, 12, 5, 8, tzinfo=UTC)
    assert werte[0].temperature_c == Decimal("-4.1")
    assert werte[0].humidity_pct == 94, "93.98 wird kaufmaennisch gerundet"
    assert werte[0].global_radiation_wm2 == 45
    assert werte[1].sunshine_s == 493
    assert werte[1].precipitation_mm == Decimal("0.10")


async def test_ohne_modellauf_wird_nichts_zurueckgegeben(mit_antwort: Any) -> None:
    """Eine Prognosezeile ohne Lauf ist nicht zuzuordnen — und damit wertlos.

    Lieber ein Fehler im Protokoll als Zeilen, die spaeter die Frage
    „was wussten wir wann" falsch beantworten.
    """
    ohne_lauf = {key: wert for key, wert in PROGNOSE.items() if key != "reference_time"}
    mit_antwort(ohne_lauf)

    with pytest.raises(geosphere.GeoSphereError, match="reference_time"):
        await geosphere.lies_prognose(Decimal("47.27"), Decimal("12.757"))


# ---------------------------------------------------------------------------
# Ausfall
# ---------------------------------------------------------------------------


async def test_ein_fehlerstatus_wird_eine_ausnahme(mit_antwort: Any) -> None:
    """HTTP 503 ist ein Ausfall und wird als solcher gemeldet.

    **Nicht** als leere Liste: der Aufrufer koennte sie nicht von „keine
    Daten im Zeitraum" unterscheiden, und der Task wuerde einen Ausfall
    als Erfolg protokollieren (Paragraph 5.68).
    """
    mit_antwort({"detail": "down"}, status=503)

    with pytest.raises(geosphere.GeoSphereError, match="503"):
        await geosphere.lies_messwerte(
            "11144", datetime(2026, 12, 5, 6, tzinfo=UTC), datetime(2026, 12, 5, 7, tzinfo=UTC)
        )


async def test_eine_unlesbare_antwort_wird_eine_ausnahme(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Kein JSON ist derselbe Fall wie kein Dienst."""
    original = httpx.AsyncClient
    transport = httpx.MockTransport(lambda _a: httpx.Response(200, text="<html>Wartung</html>"))
    monkeypatch.setattr(
        geosphere.httpx, "AsyncClient", lambda **kw: original(transport=transport, **kw)
    )

    with pytest.raises(geosphere.GeoSphereError):
        await geosphere.lies_prognose(Decimal("47.27"), Decimal("12.757"))


def test_die_quellenangabe_steht_an_einer_stelle() -> None:
    """Die Pflicht-Angabe der Lizenz, und sie wird nicht zweimal getippt.

    CC BY 4.0 verlangt die Namensnennung. Sie steht hier als Konstante;
    die Oberflaeche liest sie aus der API-Antwort des Reiters, statt sie
    in einer TSX-Datei zu wiederholen (Paragraph 5.53).
    """
    assert "GeoSphere Austria" in geosphere.QUELLENANGABE
    assert "data.hub.geosphere.at" in geosphere.QUELLENANGABE

r"""Adapter fuer den GeoSphere Austria Data Hub (05.12.2026).

Zwei Abfragen, ein Antwortformat:

* **Messwerte** einer TAWES-Station, Zehn-Minuten-Takt
  (``/station/historical/tawes-v1-10min``),
* **Prognose** am Hotelstandort, Stundenschritte aus dem 1-km-Modell
  (``/timeseries/forecast/nwp-v2-1h-1km``).

Schluessellos, CC BY 4.0, kommerziell erlaubt. Die Quellenangabe steht
als ``QUELLENANGABE`` hier und wird von der Oberflaeche angezeigt — nicht
dort getippt, damit sie an einer Stelle steht (Paragraph 5.53).

Das Antwortformat, gemessen am 05.12.2026
-----------------------------------------

Beide Endpunkte antworten gleich gebaut, und das ist der Grund, warum
hier **ein** Parser steht:

* ``timestamps`` — eine Liste von Zeitpunkten, oben im Dokument.
* ``features[0].properties.parameters.<CODE>.data`` — je Groesse eine
  Liste, **indexgleich** mit ``timestamps``.
* ``features[0].properties.parameters.<CODE>.unit`` — die Einheit als
  Text.
* Fehlende Werte sind ``null`` **in** der Liste; kein Schluessel fehlt.
* Bei der Prognose steht der Modellauf oben als ``reference_time``.

Die Codes und Einheiten, ebenfalls gemessen:

===========  =====================  ==========  ======================
Station      Groesse                Einheit     Prognose
===========  =====================  ==========  ======================
``TL``       Lufttemperatur         °C          ``2t`` (degree Celsius)
``RF``       relative Feuchte       %           ``2r`` (%)
``FF``       Windgeschwindigkeit    m/s         ``10u``/``10v`` (m s-1)
``GLOW``     Globalstrahlung        W/m²        ``ssrd`` (W m-2)
``SO``       Sonnenscheindauer      s           ``sund`` (s)
===========  =====================  ==========  ======================

**Der Wind kommt in der Prognose als zwei Komponenten.** Das Modell
liefert ``10u`` (Ost) und ``10v`` (Nord); gerechnet wird der Betrag, und
zwar **hier** und nicht in der Oberflaeche — eine Groesse, eine Stelle.

**Die Prognose wird auf einen Gitterpunkt gerundet.** Die Antwort nennt
ihn in ``features[0].geometry.coordinates`` ([lon, lat]); am 05.12.2026
lag er rund 300 m vom angefragten Punkt. Das ist die Auflösung des
1-km-Rasters und kein Fehler — die Oberflaeche nennt deshalb den
Standort, nicht die Koordinate.

Was dieser Adapter nicht tut
----------------------------

* **Er wiederholt nicht.** Ein Fehlschlag ist ein Fehlschlag; der
  aufrufende Task laeuft alle zehn Minuten wieder, und der naechste Lauf
  holt die Luecke mit (``wetter_rueckblick_h``). Eine Wiederholungs-
  Schleife im Adapter wuerde denselben Dienst in derselben Minute zweimal
  fragen und nichts gewinnen.
* **Er schreibt nicht.** Lesen und Schreiben sind getrennt
  (``services/wetter``), damit ein Test den Parser ohne Datenbank
  pruefen kann.
* **Er wirft, statt zu schweigen.** Ein Ausfall der Wetterquelle darf die
  Heizung nicht beruehren — das entscheidet der Task, der faengt und
  loggt, nicht der Adapter. Ein Adapter, der ``[]`` zurueckgibt, wenn die
  Quelle down ist, sieht fuer den Aufrufer aus wie „keine Daten
  vorhanden" (Paragraph 5.68).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

import httpx
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)

#: Die Quellenangabe, wie sie sichtbar sein muss (Spezifikation A).
QUELLENANGABE = "Datenquelle: GeoSphere Austria - https://data.hub.geosphere.at"

BASIS_URL = "https://dataset.api.hub.geosphere.at/v1"
STATION_RESSOURCE = "station/historical/tawes-v1-10min"
PROGNOSE_RESSOURCE = "timeseries/forecast/nwp-v2-1h-1km"

#: Die fuenf Groessen der Spezifikation, in der Schreibweise der API.
STATION_PARAMETER = ("TL", "RF", "FF", "GLOW", "SO")
PROGNOSE_PARAMETER = ("2t", "2r", "10u", "10v", "ssrd", "sund", "tcc", "tp")

#: Zeitlimit je Abfrage. Zehn Sekunden: die gemessenen Antworten waren
#: unter einer Sekunde, und ein Wetterdienst, der zehn Sekunden braucht,
#: ist fuer diesen Takt ausgefallen.
ZEITLIMIT_S = 10.0


class GeoSphereError(RuntimeError):
    """Die Quelle war nicht erreichbar oder hat nicht geantwortet wie erwartet."""


# ---------------------------------------------------------------------------
# Das Antwortformat
# ---------------------------------------------------------------------------


class _Groesse(BaseModel):
    """Eine Messgroesse mit ihrer Reihe. ``data`` ist indexgleich mit ``timestamps``."""

    name: str | None = None
    unit: str | None = None
    data: list[float | None] = Field(default_factory=list)


class _Eigenschaften(BaseModel):
    station: str | None = None
    parameters: dict[str, _Groesse] = Field(default_factory=dict)


class _Merkmal(BaseModel):
    properties: _Eigenschaften = Field(default_factory=_Eigenschaften)
    geometry: dict[str, object] = Field(default_factory=dict)


class _Antwort(BaseModel):
    """Der gemeinsame Teil beider Antworten.

    ``extra`` bleibt erlaubt (Vorgabe von Pydantic): die API traegt
    ``media_type``, ``datapoints`` und weiteres, und ein strenges Modell
    waere bei der naechsten Erweiterung der API rot, ohne dass etwas
    fehlt (Paragraph 0 S5).
    """

    timestamps: list[datetime] = Field(default_factory=list)
    features: list[_Merkmal] = Field(default_factory=list)
    reference_time: datetime | None = None

    def reihe(self, code: str) -> list[float | None]:
        """Die Reihe einer Groesse, auf die Laenge von ``timestamps`` gebracht.

        Eine fehlende Groesse ist kein Fehler, sondern eine Station ohne
        diesen Fuehler — dann sind alle Werte ``None``. Eine **kuerzere**
        Reihe waere ein Formatbruch; sie wird aufgefuellt, damit der
        Index nicht verrutscht.
        """
        if not self.features:
            return [None] * len(self.timestamps)
        werte = self.features[0].properties.parameters.get(code)
        reihe = list(werte.data) if werte else []
        if len(reihe) < len(self.timestamps):
            reihe += [None] * (len(self.timestamps) - len(reihe))
        return reihe[: len(self.timestamps)]


# ---------------------------------------------------------------------------
# Was der Adapter nach draussen gibt
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Messwert:
    """Ein Zehn-Minuten-Messwert einer Station, fertig fuer die Tabelle."""

    time: datetime
    station_id: str
    temperature_c: Decimal | None
    humidity_pct: int | None
    wind_ms: Decimal | None
    global_radiation_wm2: int | None
    sunshine_s: int | None

    @property
    def leer(self) -> bool:
        """Ob diese Zeile nichts traegt.

        Der laufende Zehn-Minuten-Slot kommt mit ``null`` in **allen**
        Groessen; so eine Zeile zu schreiben hiesse, eine Messung zu
        behaupten, die noch nicht fertig ist.
        """
        return all(
            wert is None
            for wert in (
                self.temperature_c,
                self.humidity_pct,
                self.wind_ms,
                self.global_radiation_wm2,
                self.sunshine_s,
            )
        )


@dataclass(frozen=True, slots=True)
class Prognosewert:
    """Eine Prognosestunde eines Modellaufs."""

    ref_time: datetime
    valid_time: datetime
    temperature_c: Decimal | None
    humidity_pct: int | None
    wind_ms: Decimal | None
    global_radiation_wm2: int | None
    sunshine_s: int | None
    cloud_cover_pct: int | None
    precipitation_mm: Decimal | None


# ---------------------------------------------------------------------------
# Umrechnung
# ---------------------------------------------------------------------------


def _dezimal(wert: float | None, stellen: str) -> Decimal | None:
    """Float aus JSON zu ``Decimal`` mit fester Stellenzahl.

    Ueber ``str`` und nicht ueber ``Decimal(float)``: letzteres traegt
    den Binaerfehler des Floats in die Spalte
    (``Decimal(0.1)`` ist nicht ``0.1``).
    """
    if wert is None:
        return None
    return Decimal(str(wert)).quantize(Decimal(stellen))


def _ganz(wert: float | None) -> int | None:
    """Float zu Integer, kaufmaennisch gerundet.

    Feuchte, Strahlung, Bedeckung und Sonnenscheindauer sind in der
    Spalte ganzzahlig: ein halbes Prozent Feuchte ist keine Aussage, die
    diese Anlage braucht.
    """
    if wert is None:
        return None
    return int(Decimal(str(wert)).to_integral_value(rounding="ROUND_HALF_UP"))


def _wind_betrag(u: float | None, v: float | None) -> Decimal | None:
    """Der Betrag aus den zwei Windkomponenten der Prognose.

    Fehlt eine Komponente, gibt es keinen Betrag — und nicht die andere
    Komponente als Ersatz.
    """
    if u is None or v is None:
        return None
    betrag = (Decimal(str(u)) ** 2 + Decimal(str(v)) ** 2).sqrt()
    return betrag.quantize(Decimal("0.1"))


# ---------------------------------------------------------------------------
# Die zwei Abfragen
# ---------------------------------------------------------------------------


async def _hole(pfad: str, parameter: dict[str, str]) -> _Antwort:
    url = f"{BASIS_URL}/{pfad}"
    try:
        async with httpx.AsyncClient(timeout=ZEITLIMIT_S) as client:
            antwort = await client.get(url, params=parameter)
    except httpx.HTTPError as exc:  # Netz, DNS, Zeitlimit
        raise GeoSphereError(f"{url}: {type(exc).__name__}: {exc}") from exc
    if antwort.status_code != httpx.codes.OK:
        raise GeoSphereError(f"{url}: HTTP {antwort.status_code}")
    try:
        return _Antwort.model_validate(antwort.json())
    except ValueError as exc:
        raise GeoSphereError(f"{url}: Antwort nicht lesbar: {exc}") from exc


def _als_iso_minute(wert: datetime) -> str:
    """Der Zeitpunkt in der Schreibweise, die die API nimmt.

    Ohne Sekunden und ohne Zonen-Suffix: die gemessenen Aufrufe benutzen
    ``2026-12-05T06:00``, und die API liest sie als UTC.
    """
    return wert.strftime("%Y-%m-%dT%H:%M")


async def lies_messwerte(station_id: str, ab: datetime, bis: datetime) -> list[Messwert]:
    """Die Zehn-Minuten-Messwerte einer Station zwischen ``ab`` und ``bis``.

    Beide Grenzen sind **UTC** — die API rechnet so, und die Spalte
    ``time`` ist ``timestamptz``. Leere Zeilen (alle fuenf Groessen
    ``null``) kommen nicht zurueck; der laufende Slot ist so eine.
    """
    antwort = await _hole(
        STATION_RESSOURCE,
        {
            "parameters": ",".join(STATION_PARAMETER),
            "station_ids": station_id,
            "start": _als_iso_minute(ab),
            "end": _als_iso_minute(bis),
            "output_format": "geojson",
        },
    )
    tl, rf, ff = antwort.reihe("TL"), antwort.reihe("RF"), antwort.reihe("FF")
    glow, so = antwort.reihe("GLOW"), antwort.reihe("SO")

    werte = [
        Messwert(
            time=zeit,
            station_id=station_id,
            temperature_c=_dezimal(tl[i], "0.1"),
            humidity_pct=_ganz(rf[i]),
            wind_ms=_dezimal(ff[i], "0.1"),
            global_radiation_wm2=_ganz(glow[i]),
            sunshine_s=_ganz(so[i]),
        )
        for i, zeit in enumerate(antwort.timestamps)
    ]
    return [wert for wert in werte if not wert.leer]


async def lies_prognose(lat: Decimal, lon: Decimal) -> list[Prognosewert]:
    """Die Stundenprognose des jueengsten Modellaufs am Punkt (lat, lon).

    Der Modellauf steht in der Antwort (``reference_time``) und wird
    **nicht** geraten: ohne ihn ist eine Prognosezeile nicht zuzuordnen,
    und dann ist sie wertlos — deshalb wirft diese Funktion, wenn er
    fehlt.
    """
    antwort = await _hole(
        PROGNOSE_RESSOURCE,
        {
            "parameters": ",".join(PROGNOSE_PARAMETER),
            "lat_lon": f"{lat},{lon}",
            "output_format": "geojson",
        },
    )
    if antwort.reference_time is None:
        raise GeoSphereError(f"{PROGNOSE_RESSOURCE}: Antwort ohne reference_time")

    t2, r2 = antwort.reihe("2t"), antwort.reihe("2r")
    u10, v10 = antwort.reihe("10u"), antwort.reihe("10v")
    ssrd, sund = antwort.reihe("ssrd"), antwort.reihe("sund")
    tcc, tp = antwort.reihe("tcc"), antwort.reihe("tp")

    return [
        Prognosewert(
            ref_time=antwort.reference_time,
            valid_time=zeit,
            temperature_c=_dezimal(t2[i], "0.1"),
            humidity_pct=_ganz(r2[i]),
            wind_ms=_wind_betrag(u10[i], v10[i]),
            global_radiation_wm2=_ganz(ssrd[i]),
            sunshine_s=_ganz(sund[i]),
            cloud_cover_pct=_ganz(tcc[i]),
            # ``tp`` kommt als kg/m², und das ist zahlenmaessig Millimeter.
            precipitation_mm=_dezimal(tp[i], "0.01"),
        )
        for i, zeit in enumerate(antwort.timestamps)
    ]

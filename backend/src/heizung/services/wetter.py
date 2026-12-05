"""Wetter schreiben, lesen und beurteilen (05.12.2026).

Der Adapter (``services/geosphere``) liest, dieser Dienst schreibt und
beantwortet die Fragen, die die Oberflaeche und die Regeln stellen.

Zwei Schreibregeln, und sie sind nicht dieselbe
-----------------------------------------------

**Messwerte: Luecken fuellen, nie ueberschreiben.** Jeder Lauf holt die
letzten Stunden erneut (``wetter_rueckblick_h``), und der laufende
Zehn-Minuten-Slot kommt beim ersten Mal unvollstaendig. Der ``UPSERT``
nimmt deshalb je Spalte ``COALESCE(neu, alt)``: ein gemessener Wert wird
von einem spaeteren ``NULL`` **nicht** geloescht. Ein einfaches
``DO NOTHING`` haette den halben Slot fuer immer festgeschrieben, ein
``DO UPDATE`` ohne ``COALESCE`` haette ihn mit Leere ueberschrieben.

**Prognosen: nichts anfassen.** Ein Modellauf ist mit seiner
``ref_time`` abgeschlossen; was er sagte, bleibt, was er sagte. Hier ist
``DO NOTHING`` richtig — und zwar als Aussage, nicht als Bequemlichkeit:
die spaetere Frage „was wussten wir um 06:00 ueber 18:00" verlangt, dass
niemand die Antwort nachbessert.

Der Tag ist ein Ortszeit-Tag
----------------------------

Tagesmittel, Heizgradtage und die Tageswerte des Hauses rechnen gegen
``time_bucket('1 day', time, <Zone>)`` mit der Zone aus
``rules.constants.DEFAULT_HOTEL_TIMEZONE``. Dieselbe Zone steht in
Migration ``0045`` fest in der materialisierten Sicht — eine Sicht kann
ihre Gruppierung nicht aus einer Tabelle lesen. Dass die zwei Stellen
uebereinstimmen, haelt ein Test fest
(``test_wetter_tageswerte``).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from heizung.models.weather import WeatherForecast, WeatherObservation
from heizung.rules.constants import DEFAULT_HOTEL_TIMEZONE
from heizung.services.geosphere import Messwert, Prognosewert

logger = logging.getLogger(__name__)

#: Die Spalten, die beim Nachladen mit ``COALESCE`` gefuellt werden.
_MESSWERT_SPALTEN = (
    "temperature_c",
    "humidity_pct",
    "wind_ms",
    "global_radiation_wm2",
    "sunshine_s",
)


@dataclass(frozen=True, slots=True)
class WetterStand:
    """Was von den Wetterdaten vorliegt — die Grundlage des Wetter-Gates.

    ``tage`` ist die Zahl der **Ortszeit-Tage** mit mindestens einem
    Messwert, nicht die Spanne zwischen erstem und letztem: eine Reihe
    mit einem Loch von zehn Tagen hat nicht zehn Tage Daten.
    """

    tage: int
    erste: datetime | None
    letzte: datetime | None
    messwerte: int
    mit_strahlung: int

    def reicht(self, min_tage: int) -> bool:
        """Ob die Regeln mit „braucht Wetter" urteilen duerfen."""
        return self.tage >= min_tage


async def schreibe_messwerte(session: AsyncSession, werte: list[Messwert]) -> int:
    """Schreibt Messwerte und fuellt dabei Luecken. Committet **nicht**.

    Rueckgabe ist die Zahl der uebergebenen Zeilen, nicht die der
    geaenderten: Postgres meldet bei ``ON CONFLICT`` beides zusammen, und
    eine Zahl, die „neu" und „nachgefuellt" vermischt, waere keine
    Aussage. Wer wissen will, was ankam, liest ``WetterStand``.
    """
    if not werte:
        return 0
    stmt = pg_insert(WeatherObservation).values(
        [
            {
                "time": wert.time,
                "station_id": wert.station_id,
                "temperature_c": wert.temperature_c,
                "humidity_pct": wert.humidity_pct,
                "wind_ms": wert.wind_ms,
                "global_radiation_wm2": wert.global_radiation_wm2,
                "sunshine_s": wert.sunshine_s,
            }
            for wert in werte
        ]
    )
    stmt = stmt.on_conflict_do_update(
        index_elements=["time", "station_id"],
        set_={
            spalte: text(f"COALESCE(EXCLUDED.{spalte}, weather_observation.{spalte})")
            for spalte in _MESSWERT_SPALTEN
        },
    )
    await session.execute(stmt)
    return len(werte)


async def schreibe_prognose(session: AsyncSession, werte: list[Prognosewert]) -> int:
    """Schreibt die Prognosezeilen eines Modellaufs. Committet **nicht**."""
    if not werte:
        return 0
    stmt = pg_insert(WeatherForecast).values(
        [
            {
                "ref_time": wert.ref_time,
                "valid_time": wert.valid_time,
                "temperature_c": wert.temperature_c,
                "humidity_pct": wert.humidity_pct,
                "wind_ms": wert.wind_ms,
                "global_radiation_wm2": wert.global_radiation_wm2,
                "sunshine_s": wert.sunshine_s,
                "cloud_cover_pct": wert.cloud_cover_pct,
                "precipitation_mm": wert.precipitation_mm,
            }
            for wert in werte
        ]
    )
    await session.execute(stmt.on_conflict_do_nothing(index_elements=["ref_time", "valid_time"]))
    return len(werte)


async def lies_stand(session: AsyncSession, station_id: str) -> WetterStand:
    """Wie viel Wetter vorliegt, fuer das Gate und fuer die Oberflaeche."""
    zeile = (
        await session.execute(
            text(f"""
            SELECT count(DISTINCT time_bucket('1 day', time, '{DEFAULT_HOTEL_TIMEZONE}')) AS tage,
                   min(time) AS erste,
                   max(time) AS letzte,
                   count(*) AS messwerte,
                   count(global_radiation_wm2) AS mit_strahlung
            FROM weather_observation
            WHERE station_id = :station
            """),  # noqa: S608 — die Zone ist eine Modulkonstante, keine Eingabe
            {"station": station_id},
        )
    ).one()
    return WetterStand(
        tage=int(zeile.tage or 0),
        erste=zeile.erste,
        letzte=zeile.letzte,
        messwerte=int(zeile.messwerte or 0),
        mit_strahlung=int(zeile.mit_strahlung or 0),
    )


@dataclass(frozen=True, slots=True)
class Aussentag:
    """Ein Ortszeit-Tag Aussenwetter, verdichtet."""

    tag: date
    mittel_c: Decimal | None
    min_c: Decimal | None
    max_c: Decimal | None
    sonne_h: Decimal | None
    strahlung_mittel_wm2: int | None
    messwerte: int


async def lies_aussentage(
    session: AsyncSession,
    *,
    station_id: str,
    strahlung_station_id: str | None,
    ab: datetime,
    bis: datetime,
) -> list[Aussentag]:
    """Tageswerte des Aussenwetters zwischen ``ab`` (inklusiv) und ``bis``.

    **Zwei Stationen, ein Tag.** Temperatur, Sonnenschein und die Zahl
    der Messwerte kommen von der Hauptstation; die Globalstrahlung von
    der Strahlungsstation, weil die Hauptstation sie nicht misst. Der
    ``LEFT JOIN`` haelt den Tag auch dann, wenn die zweite Station
    geschwiegen hat — ein Tag ohne Strahlung ist ein Tag, kein fehlender
    Tag.

    Das Ende ist **nicht** Teil des Fensters (``time < bis``), damit zwei
    aneinanderstossende Fenster keinen Messwert doppelt zaehlen —
    dieselbe Grenze wie in ``scripts/funkqualitaet``.
    """
    zeilen = (
        await session.execute(
            text(f"""
            WITH haupt AS (
                SELECT time_bucket('1 day', time, '{DEFAULT_HOTEL_TIMEZONE}') AS tag,
                       avg(temperature_c) AS mittel,
                       min(temperature_c) AS tief,
                       max(temperature_c) AS hoch,
                       sum(sunshine_s) AS sonne_s,
                       count(*) AS messwerte
                FROM weather_observation
                WHERE station_id = :station AND time >= :ab AND time < :bis
                GROUP BY 1
            ), strahlung AS (
                SELECT time_bucket('1 day', time, '{DEFAULT_HOTEL_TIMEZONE}') AS tag,
                       avg(global_radiation_wm2) AS mittel
                FROM weather_observation
                WHERE station_id = :strahlung AND time >= :ab AND time < :bis
                  AND global_radiation_wm2 IS NOT NULL
                GROUP BY 1
            )
            SELECT h.tag, h.mittel, h.tief, h.hoch, h.sonne_s, h.messwerte, s.mittel AS strahlung
            FROM haupt h
            LEFT JOIN strahlung s ON s.tag = h.tag
            ORDER BY h.tag
            """),  # noqa: S608 — Zone aus der Modulkonstante
            {
                "station": station_id,
                "strahlung": strahlung_station_id or station_id,
                "ab": ab,
                "bis": bis,
            },
        )
    ).all()

    zone = ZoneInfo(DEFAULT_HOTEL_TIMEZONE)
    return [
        Aussentag(
            # **Erst in die Ortszeit, dann der Tag.** ``time_bucket`` mit
            # Zone gibt die Ortszeit-Mitternacht als ``timestamptz``
            # zurueck; asyncpg liefert sie als UTC-Zeitpunkt, und
            # ``.date()`` darauf ist im Winter der **Vortag**
            # (2026-12-05T00:00+01:00 ist 2026-12-04T23:00Z). Gemessen am
            # 05.12.2026 beim ersten Durchlauf gegen die echte Datenbank:
            # der Tag stand einen Tag zu frueh. Dieselbe Familie wie
            # Paragraph 5.74, nur eine Ebene tiefer.
            tag=zeile.tag.astimezone(zone).date(),
            mittel_c=_q1(zeile.mittel),
            min_c=_q1(zeile.tief),
            max_c=_q1(zeile.hoch),
            sonne_h=(
                (Decimal(int(zeile.sonne_s)) / Decimal(3600)).quantize(Decimal("0.1"))
                if zeile.sonne_s is not None
                else None
            ),
            strahlung_mittel_wm2=(
                int(Decimal(zeile.strahlung).to_integral_value(rounding="ROUND_HALF_UP"))
                if zeile.strahlung is not None
                else None
            ),
            messwerte=int(zeile.messwerte or 0),
        )
        for zeile in zeilen
    ]


def _q1(wert: Decimal | float | None) -> Decimal | None:
    """Eine Dezimalstelle, oder nichts."""
    if wert is None:
        return None
    return Decimal(str(wert)).quantize(Decimal("0.1"))

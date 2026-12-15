r"""Zwei Ventil-Listen: „Am Limit" und „Zu warm ohne Heizen" (05.12.2026).

Unterreiter 4 des Reiters „Analyse". Zwei Listen, zwei verschiedene
Fragen — und beide beantwortet **eine** Abfrage, weil beide dieselbe
Zeile lesen und sich nur im Filter unterscheiden.

Am Limit
--------

Das Ventil steht lange ganz offen. Dann gibt es zwei Faelle, und die
Liste trennt sie:

* **Soll erreicht** — der Heizkoerper ist knapp bemessen, aber es reicht.
  Kein Handlungsbedarf, nur eine Beobachtung.
* **Soll verfehlt** — jetzt ist es ein Befund: entlueften, Heizkoerper
  oder Vorlauf pruefen. Das ist Auffaelligkeit 14.

„Soll erreicht" entscheidet sich **an den Messwerten am Limit**, nicht am
Tagesmittel: ein Zimmer, das nachts abgesenkt sein Soll haelt und
tagsueber am Limit scheitert, soll hier als „verfehlt" stehen. Gemessen
wird der Anteil der Messwerte am Limit, die das Soll halten
(``komfort_toleranz_k`` nach unten); ab ``ventil_soll_anteil_pct`` gilt
es als erreicht.

Zu warm ohne Heizen
-------------------

Das Ventil ist zu **und** das Zimmer ist trotzdem waermer als sein Soll
plus ``zu_warm_delta_k``. Die Waerme kommt von irgendwo anders, und wo
genau, steht nicht in den Daten. Die Liste nennt deshalb die Ursachen,
die in Frage kommen — Sonne, Nachbarwaerme, Steigleitung, ein Ventil, das
nicht schliesst —, und **raet nicht**. Welche davon es ist, sieht man am
Haus und nicht am Bildschirm.

Je Geraet, nicht je Zone
------------------------

Beide Listen fragen nach einem **Heizkoerper**: entlueften, Platzierung,
ein Ventil, das klemmt. Eine Zone mit zwei Thermostaten hat zwei
Heizkoerper, und ein Zonenmittel wuerde den einen mit dem anderen
verdecken — genau der Fall, den Auffaelligkeit 17 meint („zwei
Thermostate gegeneinander"). Zimmer und Zone stehen in jeder Zeile, damit
die Zuordnung sichtbar bleibt.

Schwellen
---------

Alle fuenf in ``config.py``: ``ventil_limit_pct`` (90),
``ventil_zu_pct`` (5), ``zu_warm_delta_k`` (1,0 K),
``ventil_anteil_pct`` (50) und ``ventil_soll_anteil_pct`` (50).
Dieselben Zahlen entscheiden spaeter die Auffaelligkeiten 14 und 16 —
eine zweite Schwelle fuer dieselbe Aussage waere eine Liste, die etwas
anderes zeigt als die Meldung dazu (Paragraph 5.53).

Die letzten zwei beginnen beim selben Wert und sind trotzdem getrennt:
die eine entscheidet, ob ein Geraet in der Liste **steht**, die andere,
wie es dort **beurteilt** wird. Wer die Liste kuerzer haben will, soll
nicht nebenbei das Urteil verschaerfen.

Was hier **nicht** gefiltert wird
---------------------------------

**Die Belegung.** Anders als im Vergleich: ein Ventil, das am Limit
steht, ist auch in einem leeren Zimmer ein Befund — und „zu warm ohne
Heizen" in einem freien Zimmer ist Auffaelligkeit 10. Die Zahl der
belegten Messwerte steht in der Zeile, damit erkennbar bleibt, woher der
Anteil kommt.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from heizung.config import get_settings
from heizung.services.ventilwerte import ventilwert_gueltig

logger = logging.getLogger(__name__)

#: Die Ursachen fuer „zu warm ohne Heizen", in der Reihenfolge der
#: Spezifikation. Eine Liste und **keine** Vermutung: welche es ist,
#: entscheidet niemand aus diesen Daten (Modulkopf).
ZU_WARM_URSACHEN = (
    "Sonne",
    "Nachbarwärme",
    "Steigleitung",
    "Ventil schließt nicht",
)


@dataclass(frozen=True, slots=True)
class Ventilzeile:
    """Ein Thermostat im Fenster."""

    device_id: int
    dev_eui: str
    etikett: str
    room_id: int
    zimmer: str
    zone_id: int
    zone: str
    messwerte: int
    #: Wie viele der Messwerte aus belegter Zeit stammen. Siehe Modulkopf:
    #: gefiltert wird darauf **nicht**, aber die Zahl gehoert daneben.
    messwerte_belegt: int
    #: Mittlere Ventiloeffnung in Prozent, ueber alle Messwerte.
    oeffnung_mittel_pct: int | None
    #: Zeitanteil am Limit (``>= ventil_limit_pct``), in Prozent.
    anteil_limit_pct: int | None
    #: Zeitanteil zu (``<= ventil_zu_pct``) **und** zu warm, in Prozent.
    anteil_zu_warm_pct: int | None
    #: Anteil der Messwerte **am Limit**, die das Soll halten. ``None``,
    #: wenn das Geraet nie am Limit war.
    soll_anteil_am_limit_pct: int | None
    #: Ob das Soll am Limit als erreicht gilt. ``None`` heisst „war nie am
    #: Limit" — nicht „verfehlt".
    soll_erreicht: bool | None
    #: Mittlere Abweichung Ist minus Soll in den „zu warm"-Messwerten.
    zu_warm_delta_k: Decimal | None


#: Die Gueltigkeits-Bedingung fuer den Alias ``sr``, einmal ausgerechnet.
gueltig = ventilwert_gueltig("sr")

_SQL = text(f"""
    WITH zeilen AS (
        SELECT d.id AS device_id,
               d.dev_eui,
               d.label,
               r.id AS room_id,
               r.number AS zimmer,
               hz.id AS zone_id,
               hz.name AS zone,
               sr.temperature,
               sr.setpoint,
               sr.valve_position,
               EXISTS (
                   SELECT 1 FROM occupancy o
                   WHERE o.room_id = r.id
                     AND o.is_active
                     AND o.cancelled_at IS NULL
                     AND sr.time >= o.check_in
                     AND sr.time < o.check_out
               ) AS belegt
        FROM sensor_reading sr
        JOIN device d ON d.id = sr.device_id
        JOIN heating_zone hz ON hz.id = d.heating_zone_id
        JOIN room r ON r.id = hz.room_id
        WHERE sr.time >= :ab AND sr.time < :bis
          AND d.kind = 'thermostat'
          AND d.retired_at IS NULL
          AND sr.valve_position IS NOT NULL
          -- 15.12.2026: und der Wert muss **gelten**. Ein Thermostat ohne
          -- Rueckplatte meldet weiter eine Ventilstellung, meistens 0 =
          -- „ganz offen"; ohne diese Zeile stuenden sieben abgefallene
          -- Geraete vom Hauscheck 15.12. ganz oben in „Am Limit".
          -- Begruendung und die Falle mit ``NULL``: ``services/ventilwerte.py``.
          AND {gueltig}
    )
    SELECT device_id,
           max(dev_eui) AS dev_eui,
           max(label) AS label,
           max(room_id) AS room_id,
           max(zimmer) AS zimmer,
           max(zone_id) AS zone_id,
           max(zone) AS zone,
           count(*) AS messwerte,
           count(*) FILTER (WHERE belegt) AS messwerte_belegt,
           avg(valve_position) AS oeffnung_mittel,
           count(*) FILTER (WHERE valve_position >= :limit) AS am_limit,
           -- Am Limit **und** Soll gehalten: der Nenner ist ``am_limit``,
           -- nicht die Gesamtzahl. Ein Geraet, das selten am Limit ist,
           -- soll dort keinen guten Anteil bekommen, nur weil es die
           -- uebrige Zeit warm war.
           count(*) FILTER (
               WHERE valve_position >= :limit
                 AND temperature IS NOT NULL AND setpoint IS NOT NULL
                 AND temperature >= setpoint - :toleranz
           ) AS am_limit_soll,
           count(*) FILTER (
               WHERE valve_position >= :limit
                 AND temperature IS NOT NULL AND setpoint IS NOT NULL
           ) AS am_limit_bewertbar,
           count(*) FILTER (
               WHERE valve_position <= :zu
                 AND temperature IS NOT NULL AND setpoint IS NOT NULL
                 AND temperature >= setpoint + :delta
           ) AS zu_warm,
           avg(temperature - setpoint) FILTER (
               WHERE valve_position <= :zu
                 AND temperature IS NOT NULL AND setpoint IS NOT NULL
                 AND temperature >= setpoint + :delta
           ) AS zu_warm_delta
    FROM zeilen
    GROUP BY device_id
""")


async def lies_ventile(session: AsyncSession, *, ab: datetime, bis: datetime) -> list[Ventilzeile]:
    """Alle Thermostate mit Messwerten im Fenster, beide Anteile gerechnet.

    **Eine Abfrage und keine zwei Listen.** Die Trennung in „Am Limit" und
    „Zu warm ohne Heizen" ist eine Frage des Filters, nicht der Daten; wer
    sie in zwei Abfragen trennt, laeuft zweimal durch ``sensor_reading``
    und kann die beiden Durchlaeufe auseinanderlaufen lassen. Sortiert und
    gefiltert wird in der Anzeige — die Spezifikation verlangt
    „sortierbar".
    """
    settings = get_settings()
    zeilen = (
        await session.execute(
            _SQL,
            {
                "ab": ab,
                "bis": bis,
                "limit": settings.ventil_limit_pct,
                "zu": settings.ventil_zu_pct,
                "delta": settings.zu_warm_delta_k,
                "toleranz": settings.komfort_toleranz_k,
            },
        )
    ).all()

    schwelle = settings.ventil_soll_anteil_pct
    ergebnis: list[Ventilzeile] = []
    for z in zeilen:
        messwerte = int(z.messwerte or 0)
        am_limit = int(z.am_limit or 0)
        bewertbar = int(z.am_limit_bewertbar or 0)
        soll_anteil = round(100 * int(z.am_limit_soll or 0) / bewertbar) if bewertbar else None
        ergebnis.append(
            Ventilzeile(
                device_id=int(z.device_id),
                dev_eui=str(z.dev_eui),
                etikett=str(z.label or z.dev_eui),
                room_id=int(z.room_id),
                zimmer=str(z.zimmer),
                zone_id=int(z.zone_id),
                zone=str(z.zone or f"Zone {z.zone_id}"),
                messwerte=messwerte,
                messwerte_belegt=int(z.messwerte_belegt or 0),
                oeffnung_mittel_pct=(
                    round(float(z.oeffnung_mittel)) if z.oeffnung_mittel is not None else None
                ),
                anteil_limit_pct=(round(100 * am_limit / messwerte) if messwerte else None),
                anteil_zu_warm_pct=(
                    round(100 * int(z.zu_warm or 0) / messwerte) if messwerte else None
                ),
                soll_anteil_am_limit_pct=soll_anteil,
                # ``None`` und nicht ``False``: „war nie am Limit" ist
                # keine verfehlte Zusicherung. Ein ``False`` wuerde die
                # Liste mit Geraeten fuellen, die nichts getan haben.
                soll_erreicht=(soll_anteil >= schwelle if soll_anteil is not None else None),
                zu_warm_delta_k=(
                    Decimal(str(z.zu_warm_delta)).quantize(Decimal("0.1"))
                    if z.zu_warm_delta is not None
                    else None
                ),
            )
        )
    return ergebnis


def am_limit(zeilen: list[Ventilzeile], *, schwelle_pct: int) -> list[Ventilzeile]:
    """Die Liste „Am Limit", nach Anteil absteigend.

    Vorsortiert nach dem Anteil und nicht nach Zimmernummer: die
    Spezifikation verlangt sortierbar, und die erste Sicht soll die
    Antwort auf „welches zuerst" geben.
    """
    treffer = [z for z in zeilen if (z.anteil_limit_pct or 0) >= schwelle_pct]
    return sorted(treffer, key=lambda z: (-(z.anteil_limit_pct or 0), z.zimmer))


def zu_warm(zeilen: list[Ventilzeile], *, schwelle_pct: int) -> list[Ventilzeile]:
    """Die Liste „Zu warm ohne Heizen", nach Anteil absteigend."""
    treffer = [z for z in zeilen if (z.anteil_zu_warm_pct or 0) >= schwelle_pct]
    return sorted(treffer, key=lambda z: (-(z.anteil_zu_warm_pct or 0), z.zimmer))

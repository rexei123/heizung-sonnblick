r"""Wann ein Ventilwert **gilt** — und wann er unbekannt ist (15.12.2026).

Die Vicki meldet in jeder Messung eine Ventilstellung. Sie meldet sie
auch dann, wenn der Motor gar nichts bewegt hat: das Geraet haengt
nicht mehr an der Rueckplatte, es ist nie eingemessen worden, oder der
Motor laeuft ins Leere. Die Zahl steht dann trotzdem in der Meldung,
und sie ist nicht falsch — sie ist **ohne Gegenstand**. Ein Ventil, von
dem das Thermostat abgefallen ist, ist weder offen noch zu.

Bis zum 15.12.2026 sind solche Werte in jede Auswertung eingegangen. Am
Hauscheck vom selben Tag standen zehn Geraete mit genau diesen Befunden
(sieben ohne Rueckplatte, drei mit leerlaufendem Motor), und ihre
Ventilstellungen haben in der Analyse mitgezaehlt: im Heizbedarf-Index
als echte Oeffnung, in den Ventil-Listen als Befund, im Vergleich als
Gruppenmittel. Sieben davon melden ``motor_position = 0`` — in der
Rechnung des Codecs „ganz offen". Ein Haus, das zu sieben Hundertsteln
aus abgefallenen Thermostaten besteht, sieht damit heizbeduerftiger
aus, als es ist.

Die drei Bedingungen
--------------------

Ein Ventilwert gilt als **unbekannt**, wenn die Meldung, aus der er
stammt, eines davon sagt:

* ``attached_backplate = false`` — keine Rueckplatte.
* ``motor_range = 0`` — nie eingemessen; der Codec liefert dann ohnehin
  ``valve_openness = 0``, also „zu", ohne dass das etwas heisst.
* ``low_motor_consumption = true`` — der Motor hat sich bewegt, ohne
  gegen etwas zu druecken.

Es sind dieselben drei Befunde, die die Geraete-Seite seit dem
15.12.2026 als Pille zeigt (``services/geraete_fehler.py``). Hier
entscheiden sie nicht ueber eine Anzeige, sondern darueber, ob eine
Zahl in eine Rechnung eingeht — und deshalb steht die Bedingung an
**einer** Stelle und nicht an vier (Paragraph 5.53).

``NULL`` ist kein Befund
------------------------

Das ist die wichtigste Zeile dieses Moduls. ``motor_range IS NULL``
heisst „nicht gemeldet", nicht „null". Die Spalte gibt es erst seit
Migration ``0048`` (15.12.2026), und der Backfill reicht sieben Tage
zurueck; jede aeltere Zeile hat dort ``NULL``. Wer ``NULL`` als
ungueltig behandelt, loescht die gesamte Historie aus der Analyse —
ein Zeitraum von 30 Tagen waere dann zu zwei Dritteln leer, und das
saehe aus wie ein Datenausfall.

Dasselbe gilt fuer ``attached_backplate``: ``NULL`` heisst „das Feld
stand nicht in der Nutzlast", nicht „keine Rueckplatte" (S5 — der
letzte bekannte gute Stand schlaegt jede Annahme).

Deshalb ``IS DISTINCT FROM`` und ``IS NOT TRUE`` statt ``!=`` und
``NOT``: in SQL ist ``NULL != 0`` nicht wahr, sondern ``NULL``, und
eine ``WHERE``-Bedingung, die ``NULL`` ergibt, filtert die Zeile weg.
Mit ``!=`` haette dieses Modul also genau den Schaden angerichtet, den
es verhindern soll — lautlos.

Was hier **nicht** gefiltert wird
---------------------------------

``calibration_failed``. Das Bit sagt, dass ein Einmess-Versuch
gescheitert ist, nicht, dass der aktuelle Wert ohne Gegenstand waere —
ein Geraet kann nach einem gescheiterten Versuch mit dem alten, noch
gueltigen Bereich weiterregeln. ``motor_range = 0`` ist die Bedingung,
die den Fall wirklich trifft, und sie steht oben.

Und **nicht** der Montage-Zustand aus der Geraete-Seite
(``mounted_confirmed_at``, ``nicht_montiert``). Der beurteilt ein
Geraet ueber 24 Stunden; hier geht es um die einzelne Meldung. Ein
Geraet, das heute Morgen wieder an der Rueckplatte haengt, hat ab der
ersten Meldung mit Rueckplatte wieder gueltige Werte — auch wenn die
Pille auf der Geraete-Seite noch rot ist, weil deren Fenster weiter
zurueckreicht.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

#: Die Bedingung als SQL-Fragment, gedacht fuer ein ``AND`` in einer
#: ``WHERE``-Klausel. Der Praefix ist der Alias der ``sensor_reading``-Zeile
#: im jeweiligen Aufruf; er wird eingesetzt, weil die vier Abfragen
#: verschiedene Aliase benutzen (``sr``, ``z``, keinen).
#:
#: **Als Vorlage und nicht als fertige Zeichenkette**, damit die drei
#: Bedingungen an einer Stelle stehen. Wer sie kopiert, kopiert sie
#: irgendwann unvollstaendig.
VENTILWERT_GUELTIG_VORLAGE = (
    "{p}attached_backplate IS DISTINCT FROM false"
    " AND {p}motor_range IS DISTINCT FROM 0"
    " AND {p}low_motor_consumption IS NOT TRUE"
)


def ventilwert_gueltig(alias: str = "") -> str:
    """Die Bedingung fuer einen Tabellen-Alias.

    ``ventilwert_gueltig("sr")`` ergibt ``sr.attached_backplate IS
    DISTINCT FROM false AND ...``; ohne Alias die spaltenblanke Form fuer
    eine Abfrage, die ohnehin nur eine Tabelle kennt (das Aggregat in
    Migration ``0049``).
    """
    return VENTILWERT_GUELTIG_VORLAGE.format(p=f"{alias}." if alias else "")


#: Die Gegenprobe: wie viele Thermostate im Fenster **ueberhaupt** Meldungen
#: hatten, und bei wie vielen davon keine einzige einen gueltigen
#: Ventilwert trug.
#:
#: **Geraete und nicht Messwerte.** Die Oberflaeche sagt „N Geraete ohne
#: gueltige Ventilwerte im Zeitraum", und das ist die Zahl, die der
#: Betreiber abzaehlen kann: sie entspricht einer Liste von Zimmern, die er
#: abgehen kann. Ein Anteil verworfener Messwerte waere praeziser und
#: niemandem nuetzlich.
#:
#: Gezaehlt wird „**kein** gueltiger Wert im ganzen Fenster". Ein Geraet,
#: das gestern abgefallen ist und heute wieder haengt, steht hier nicht —
#: seine Werte von gestern sind trotzdem ausgeschlossen. Die Zahl sagt
#: also „diese Geraete tragen zur Ventil-Auswertung gar nichts bei", nicht
#: „diese Geraete hatten Stoerungen".
_OHNE_GUELTIGE_SQL = text(f"""
    WITH je_geraet AS (
        SELECT sr.device_id,
               count(*) FILTER (
                   WHERE sr.valve_position IS NOT NULL
                     AND {ventilwert_gueltig("sr")}
               ) AS gueltige
        FROM sensor_reading sr
        JOIN device d ON d.id = sr.device_id
        WHERE sr.time >= :ab AND sr.time < :bis
          AND d.kind = 'thermostat'
          AND d.retired_at IS NULL
          AND d.heating_zone_id IS NOT NULL
        GROUP BY 1
    )
    SELECT count(*) FILTER (WHERE gueltige = 0) AS ohne,
           count(*) AS gesamt
    FROM je_geraet
""")  # noqa: S608 — die Bedingung kommt aus einer Modulkonstante, nicht von aussen


async def zaehle_ohne_gueltige_ventilwerte(
    session: AsyncSession, *, ab: datetime, bis: datetime
) -> int:
    """Wie viele Thermostate im Fenster keinen einzigen gueltigen Wert haben.

    ``0`` heisst „alle Geraete tragen bei" **und** „es gibt keine Geraete" —
    beides ist in der Oberflaeche dasselbe: kein Hinweis.
    """
    zeile = (await session.execute(_OHNE_GUELTIGE_SQL, {"ab": ab, "bis": bis})).one()
    return int(zeile.ohne or 0)

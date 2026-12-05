"""Gast-Uebersteuerungen mit ihrer Richtung (05.12.2026).

Eine Drehung am Thermostat ist nur dann eine Aussage, wenn man weiss,
**wogegen** sie ging: der Gast dreht gegen den Sollwert, den die
Steuerung in diesem Augenblick gesetzt hatte. Dieser Sollwert steht im
``event_log`` — die juengste ``HARD_CLAMP``-Zeile vor der Drehung.

Warum das ein eigener Dienst ist
--------------------------------

Zwei Teile brauchen dieselbe Zuordnung: der Unterreiter „Vergleich"
zaehlt sie je Gruppe, die Auffaelligkeiten 1 bis 6 zaehlen sie je Gruppe,
je Zimmer, je Tageszeit und gegen das Wetter. Zweimal dieselbe
``LATERAL``-Abfrage waere zwei Wahrheiten ueber dieselbe Frage
(Paragraph 5.53) — und die zweite laeuft beim ersten Nachjustieren von
der ersten weg.

Gezaehlt wird in Python und nicht in SQL. Die Zahl der Gast-Drehungen in
sieben oder dreissig Tagen liegt in diesem Haus bei Dutzenden; eine
Gruppierung im Arbeitsspeicher kostet nichts und erlaubt es, dieselben
Zeilen nach Gruppe, Zimmer, Tageszeit und Aussentemperatur zu befragen,
ohne sie viermal zu holen.

Was **nicht** hier steht
------------------------

Die Tageszeit. Ob eine Drehung in die Nachtabsenkung fiel, haengt am
Nachtfenster des Zimmers (``rule_config``, Kette Zimmer > Raumtyp >
hausweit) und damit an einer Aufloesung, die der Aufrufer schon hat. Der
Dienst liefert den Zeitpunkt; die Zuordnung macht, wer die Kette kennt.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

#: Die Quellen, die ein **Gast** erzeugt — der Drehring am Thermostat.
#:
#: ``frontend_*`` ist die Rezeption: unser eigener Eingriff, und damit
#: kein Hinweis darauf, dass ein Zimmer zu kalt ist. Die Spezifikation
#: sagt „nur Gast-Uebersteuerungen (Quelle Thermostat)".
GAST_QUELLEN = ("device", "device_manual")


@dataclass(frozen=True, slots=True)
class Drehung:
    """Eine Gast-Uebersteuerung samt dem Sollwert, der damals galt."""

    room_id: int
    #: Zeitpunkt in UTC. Die Ortszeit rechnet der Aufrufer.
    zeitpunkt: datetime
    #: Was der Gast gewaehlt hat.
    soll_neu: Decimal
    #: Was die Steuerung in diesem Augenblick gesetzt hatte. ``None``
    #: heisst „nicht auffindbar" — dann ist die Richtung unbekannt, und
    #: sie wird **nicht** geraten.
    soll_damals: Decimal | None

    @property
    def hoch(self) -> bool:
        """Gegen den damaligen Sollwert nach oben gedreht."""
        return self.soll_damals is not None and self.soll_neu > self.soll_damals

    @property
    def runter(self) -> bool:
        return self.soll_damals is not None and self.soll_neu < self.soll_damals

    @property
    def ohne_richtung(self) -> bool:
        """Kein damaliger Sollwert auffindbar.

        Eigener Zustand und nicht „weder hoch noch runter": eine Drehung
        auf **denselben** Wert gibt es nicht (die Oberflaeche und das
        Geraet schicken nur Aenderungen), und ein Gleichstand waere
        ohnehin keine Aussage.
        """
        return self.soll_damals is None


_SQL = text("""
    SELECT mo.room_id,
           mo.created_at,
           mo.setpoint,
           vorher.setpoint_out AS damals
    FROM manual_override mo
    LEFT JOIN LATERAL (
        SELECT el.setpoint_out
        FROM event_log el
        WHERE el.room_id = mo.room_id
          AND el.layer = 'hard_clamp'
          AND el.setpoint_out IS NOT NULL
          AND el.time <= mo.created_at
        ORDER BY el.time DESC
        LIMIT 1
    ) AS vorher ON true
    WHERE mo.created_at >= :ab AND mo.created_at < :bis
      AND mo.source = ANY(:quellen)
    ORDER BY mo.created_at
""")


async def lies_drehungen(session: AsyncSession, *, ab: datetime, bis: datetime) -> list[Drehung]:
    """Alle Gast-Drehungen im Fenster, mit dem damaligen Sollwert.

    ``LEFT JOIN LATERAL`` und nicht ``JOIN``: ohne Trace-Zeile bleibt die
    Drehung in der Liste und traegt ``soll_damals = None``. Sie
    wegzulassen waere die bequeme Variante und wuerde die Summe der
    Richtungen kleiner machen als die Zahl der Drehungen — niemand
    koennte sehen, dass etwas fehlt.

    Das Ende ist **nicht** Teil des Fensters (``< bis``), wie ueberall in
    diesem Repo.
    """
    zeilen = (
        await session.execute(_SQL, {"ab": ab, "bis": bis, "quellen": list(GAST_QUELLEN)})
    ).all()
    return [
        Drehung(
            room_id=int(z.room_id),
            zeitpunkt=z.created_at,
            soll_neu=Decimal(str(z.setpoint)),
            soll_damals=Decimal(str(z.damals)) if z.damals is not None else None,
        )
        for z in zeilen
    ]


__all__ = ["GAST_QUELLEN", "Drehung", "lies_drehungen"]

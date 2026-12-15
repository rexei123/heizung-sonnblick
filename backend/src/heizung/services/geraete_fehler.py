"""Hardware-Fehler eines Thermostats aus dem 24-h-Fenster (15.12.2026).

**Der Anlass.** Seit PR #469 am 11.12.2026 regeln die Motoren wieder --
und dabei loesen sich Vickis von der Rueckplatte, weil der Motor sie beim
Schliessen abdrueckt. Der Hauscheck vom 15.12.2026, 06:54 zaehlt zehn
betroffene Geraete:

* **ohne Rueckplatte**, 36 von 36 Meldungen in sechs Stunden,
  ``motor_range`` 0: 201/038, 210 Bad/057, 210 Schlafzimmer/104, 301/067,
  308 Bad/085, 308 Schlafzimmer/084, 406 Bad/103.
* **Motor laeuft ins Leere** (``lowMotorConsumption`` in fast jeder
  Meldung, ``motor_position`` dauerhaft 0 = ganz offen): 103 Bad/015,
  104 Bad/017, 215 Kinderzimmer/065.

Die Geraete-Ansicht zeigte davon **eines** (065, "Ventil schliesst
nicht"). Die anderen neun standen als gruenes "Montiert" mit dem Zusatz
"Taster meldet aktuell nicht" -- also als Funkproblem, nicht als
Hardware-Schaden. Ein Geraet, das seit sechs Stunden ohne Rueckplatte
meldet, meldet nicht "aktuell nicht": es meldet zuverlaessig, und es
meldet einen Befund.

**Warum ein eigenes Modul neben ``valve_health``.** Zwei Gruende, und
der zweite ist der wichtigere:

1. **Zwei Fenster.** ``valve_health`` urteilt ueber **zwei** Stunden
   (``valve_window_h``), diese Regeln ueber **24**. Beides in eine
   Abfrage zu legen hiesse, zwei Uhren in einen Test zu nehmen
   (Paragraph 5.59) -- und die Zwei-Stunden-Regeln sind richtig, wie sie
   sind: ein zu warmes Zimmer soll nach zwei Stunden auffallen, eine
   abgefallene Rueckplatte erst nach einem Tag.
2. **Zwei Fragen.** ``valve_health`` fragt "stimmt die Temperatur im
   Zimmer nicht", also nach der **Wirkung**. Hier wird nach dem
   **Geraet** gefragt: sitzt es, ist es eingemessen, faehrt der Motor
   gegen etwas. Ein Geraet ohne Rueckplatte ist ein Befund, auch wenn
   das Zimmer zufaellig die richtige Temperatur hat.

**Die Aufteilung in diesem Modul: Abfrage sammelt, Funktion urteilt.**
``_sammle`` holt die Tatsachen in **einer** Aggregat-Abfrage fuer alle
Geraete des Requests; ``beurteile`` entscheidet darauf, ohne Datenbank.
Das ist nicht Kosmetik: jede der fuenf Regeln bekommt damit eine
Mutationsprobe ohne Postgres, und die Zeitachse eines Falles ("23 Stunden
ohne Rueckplatte") steht als Zahl im Test statt als eingefuegte Zeile.

**Was NICHT in dieses Modul gehoert: Rohbytes.** Die Motorwerte kommen
seit Migration 0048 als Spalten (``motor_position``, ``motor_range``,
``low_motor_consumption``); der Codec rechnet sie seit Sprint 6.8. Eine
zweite Byte-Arithmetik auf ``raw_payload`` waere dieselbe Rechnung an
einer zweiten Stelle, ohne Test gegen die erste (Paragraph 5.53). Die
Diagnose-Abfragen in ``docs/sql/`` duerfen das -- Produktivcode nicht.

**Was eine Messmeldung ist.** Nur ein periodischer Frame traegt die
Motorwerte; eine Befehlsantwort traegt sie nicht. Unterschieden wird
deshalb an ``motor_range IS NOT NULL`` und nicht am Befehls-Byte: das
Byte steht nur in ``raw_payload``, und die Spalte sagt dasselbe. Zeilen
von **vor** Migration 0048 fallen damit ebenfalls heraus, und das ist
richtig -- sie tragen die Werte nicht, also kann niemand sie beurteilen.
Das Nachfuell-Skript holt sie bei Bedarf aus ``raw_payload``.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Literal

from sqlalchemy import and_, case, func, select
from sqlalchemy.dialects.postgresql import aggregate_order_by
from sqlalchemy.ext.asyncio import AsyncSession

from heizung.config import get_settings
from heizung.models.device import Device
from heizung.models.enums import DeviceKind
from heizung.models.sensor_reading import SensorReading

logger = logging.getLogger(__name__)

#: Die Fehler, die dieses Modul kennt. Ein Geraet kann **mehrere**
#: gleichzeitig tragen -- das ist der Normalfall und nicht die Ausnahme:
#: sieben der zehn Geraete vom 15.12.2026 sind gleichzeitig ohne
#: Rueckplatte **und** nicht eingemessen, weil ein Vicki ohne Rueckplatte
#: nichts hat, wogegen er einmessen koennte.
#:
#: Deshalb gibt dieses Modul eine **Liste** zurueck und keinen Zustand.
#: Ein einzelner Zustand haette eine Vorrangregel gebraucht, und die
#: haette dem Hausmeister die Haelfte des Befundes verschwiegen.
GeraeteFehler = Literal[
    "nicht_montiert",
    "motor_laeuft_leer",
    "nicht_eingemessen",
    "ventil_oeffnet_nicht",
    "ventil_schliesst_nicht",
]

#: Mindestzahl an Messmeldungen im Fenster, unter der nicht geurteilt
#: wird. Eine Vicki meldet etwa alle zehn Minuten, ein 24-h-Fenster haelt
#: also rund 144 Messwerte; sechs ist dieselbe Untergrenze wie in
#: ``valve_health`` und aus demselben Grund gewaehlt.
#:
#: **Ohne sie waere "in allen Messmeldungen" bei einer einzigen Meldung
#: erfuellt.** Das ist formal richtig und fachlich unsinnig -- und es
#: traefe ausgerechnet ein Geraet, das gerade erst wieder funkt.
MIN_MESSUNGEN = 6

#: Anteil der Meldungen mit ``low_motor_consumption``, ab dem der Motor
#: als leerlaufend gilt. Aus dem Auftrag vom 15.12.2026: "> 50 %".
#:
#: Warum nicht "in jeder Meldung": ein Motor, der gegen nichts faehrt,
#: meldet den Leerlauf **fast** immer, aber nicht immer -- in der Meldung
#: unmittelbar nach einer Fahrt kann das Bit fehlen. Eine Und-Bedingung
#: ueber alle Meldungen haette genau die drei Geraete verloren, derentwegen
#: diese Regel entsteht.
LEERLAUF_ANTEIL_MIN_PCT = 50


@dataclass(frozen=True, slots=True)
class Fehlerbefund:
    """Die Fehler eines Geraets samt den Zahlen, die sie begruenden.

    ``fehler`` ist leer, wenn nichts zutrifft -- das ist "in Ordnung" und
    nicht "unbekannt". Fuer "unbekannt" steht ``messungen <
    MIN_MESSUNGEN``: dann ist die Liste ebenfalls leer, aber aus einem
    anderen Grund, und die Oberflaeche muss den Unterschied sagen
    koennen. Ein Geraet ohne Messwerte ist nicht gesund, es ist
    unbeurteilt.

    Die uebrigen Felder sind die **gemessenen** Zahlen hinter dem Urteil,
    nicht die Schwellen: wer einen roten Hinweis sieht, will wissen, wie
    weit die Lage von der Grenze weg ist. Eine Schwelle daneben zu
    schreiben waere eine zweite Wahrheit (Paragraph 5.77) -- sie steht in
    der Konfiguration und ist pro Haus verstellbar.
    """

    messungen: int
    fehler: tuple[GeraeteFehler, ...] = ()
    #: Stunden seit der letzten Meldung **mit** Rueckplatte. ``None``,
    #: wenn das Geraet das Feld nicht fuehrt oder im Fenster nie ohne
    #: Rueckplatte gemeldet hat.
    ohne_rueckplatte_h: Decimal | None = None
    #: Anteil der Meldungen mit Leerlauf, in Prozent.
    leerlauf_pct: int | None = None
    #: Motorstellung und -bereich, wie zuletzt gemeldet.
    motor_position: int | None = None
    motor_range: int | None = None
    #: Mittelwerte im Fenster -- die Zahlen hinter Regel 4 und 5.
    ist_mittel_c: Decimal | None = None
    soll_mittel_c: Decimal | None = None

    @property
    def hat_fehler(self) -> bool:
        return bool(self.fehler)


#: Ein Geraet ohne jede Messmeldung im Fenster. Kein Fehler, aber auch
#: kein Freispruch.
UNBEURTEILT = Fehlerbefund(messungen=0)


@dataclass(frozen=True, slots=True)
class FehlerSchwellen:
    """Die Grenzen als ein Wert, einmal je Bewertung gelesen.

    Pflicht-Argument bei ``beurteile`` und bewusst ohne Vorgabe: ein
    Default waere eine zweite Wahrheit neben der Konfiguration und liefe
    beim ersten Nachjustieren still auseinander (dieselbe Entscheidung
    wie bei ``battery_stage_from_volts``, AE-73).
    """

    montage_fehlt_h: int
    motor_fenster_h: int
    ventil_kalt_k: Decimal
    ventil_warm_k: Decimal
    fenster_h: int = field(init=False)

    def __post_init__(self) -> None:
        # Das Fenster der Abfrage ist das **groessere** der beiden: eine
        # Abfrage, zwei Regeln. Heute sind beide 24, und genau deshalb
        # steht hier ein ``max`` und keine Annahme darueber.
        object.__setattr__(self, "fenster_h", max(self.montage_fehlt_h, self.motor_fenster_h))


def fehler_schwellen() -> FehlerSchwellen:
    """Die Grenzen aus der Konfiguration. Einmal je Bewertung, nicht je Geraet."""
    settings = get_settings()
    return FehlerSchwellen(
        montage_fehlt_h=settings.montage_fehlt_h,
        motor_fenster_h=settings.motor_fenster_h,
        ventil_kalt_k=settings.ventil_kalt_k,
        # Dieselbe Grenze wie Regel 3c in ``valve_health`` sie hatte --
        # keine zweite Zahl fuer dieselbe Aussage (Paragraph 5.53).
        ventil_warm_k=settings.valve_not_closing_delta_k,
    )


@dataclass(frozen=True, slots=True)
class Messlage:
    """Was die Abfrage je Geraet gefunden hat. Reine Tatsachen, kein Urteil.

    Der Schnitt zwischen Sammeln und Urteilen liegt hier, und er ist der
    Grund, warum jede Regel eine Mutationsprobe ohne Postgres bekommt.
    """

    messungen: int
    #: ``None`` = das Geraet fuehrt das Feld nicht (alte Firmware). Dann
    #: wird ueber die Montage **nicht** geurteilt -- NULL heisst unklar,
    #: nicht abgefallen (S5).
    meldet_rueckplatte: bool
    letzte_mit_rueckplatte: datetime | None
    leerlauf_meldungen: int
    #: ``True``, wenn **jede** Messmeldung ``motor_range = 0`` trug.
    range_immer_null: bool
    position_min: int | None
    position_max: int | None
    range_zuletzt: int | None
    position_zuletzt: int | None
    ist_mittel: Decimal | None
    soll_mittel: Decimal | None


def beurteile(lage: Messlage, schwellen: FehlerSchwellen, *, jetzt: datetime) -> Fehlerbefund:
    """Die fuenf Regeln. Keine Datenbank, keine Uhr ausser ``jetzt``.

    Reihenfolge ist **keine** Vorrangregel: alle zutreffenden Fehler
    stehen in der Liste. Die Reihenfolge ist die der Diagnose -- erst
    sitzt das Geraet, dann ist es eingemessen, dann faehrt der Motor
    gegen etwas, dann stimmt die Richtung. Wer die Liste von oben liest,
    liest sie in der Reihenfolge, in der er am Heizkoerper vorgeht.
    """
    if lage.messungen < MIN_MESSUNGEN:
        return Fehlerbefund(messungen=lage.messungen)

    fehler: list[GeraeteFehler] = []
    ohne_rueckplatte_h: Decimal | None = None

    # Regel 1 -- nicht montiert.
    #
    # Gefragt ist nach der letzten Meldung **mit** Rueckplatte, nicht nach
    # einer Mehrheit: eine einzige Meldung mit Rueckplatte beendet den
    # Fehler, und das ist Absicht. Wer das Geraet wieder aufsteckt, soll
    # den roten Hinweis verschwinden sehen und nicht 24 Stunden warten.
    #
    # ``meldet_rueckplatte`` ist die Bedingung davor: ein Geraet, das das
    # Feld gar nicht fuehrt, meldet NULL, und NULL ist "unklar", nicht
    # "abgefallen". Ohne diese Pruefung traege jedes Geraet mit alter
    # Firmware einen roten Hinweis (S5).
    if lage.meldet_rueckplatte:
        if lage.letzte_mit_rueckplatte is None:
            # Im ganzen Fenster keine einzige Meldung mit Rueckplatte --
            # also laenger als das Fenster, und das Fenster ist bereits
            # die Schwelle.
            fehler.append("nicht_montiert")
            ohne_rueckplatte_h = Decimal(schwellen.fenster_h)
        else:
            stunden = Decimal((jetzt - lage.letzte_mit_rueckplatte).total_seconds()) / Decimal(3600)
            ohne_rueckplatte_h = stunden.quantize(Decimal("0.1"))
            if stunden > schwellen.montage_fehlt_h:
                fehler.append("nicht_montiert")

    # Regel 3 -- nicht eingemessen. Steht vor Regel 2, weil ein nicht
    # eingemessenes Geraet den Leerlauf fast immer mitmeldet: die
    # Reihenfolge der Liste ist die der Diagnose.
    if lage.range_immer_null:
        fehler.append("nicht_eingemessen")

    # Regel 2 -- Motor laeuft ins Leere.
    leerlauf_pct = round(100 * lage.leerlauf_meldungen / lage.messungen)
    if leerlauf_pct > LEERLAUF_ANTEIL_MIN_PCT:
        fehler.append("motor_laeuft_leer")

    # Regel 4 und 5 -- die Richtung stimmt nicht.
    #
    # Beide setzen voraus, dass sich die Motorstellung im ganzen Fenster
    # **nicht** geaendert hat. Ein Motor, der faehrt, ist kein Fall fuer
    # diese Regeln, auch wenn die Temperatur nicht passt -- dann ist es
    # eine Frage der Regelung und nicht der Hardware, und dafuer gibt es
    # ``valve_health``.
    #
    # Ohne gueltigen Bereich wird hier nicht geurteilt: bei
    # ``motor_range = 0`` ist jede Aussage ueber "ganz zu" oder "ganz
    # offen" leer, und Regel 3 hat den Fall bereits benannt.
    steht = (
        lage.position_min is not None
        and lage.position_max is not None
        and lage.position_min == lage.position_max
    )
    kennt_bereich = lage.range_zuletzt is not None and lage.range_zuletzt > 0
    hat_temperaturen = lage.ist_mittel is not None and lage.soll_mittel is not None

    if steht and kennt_bereich and hat_temperaturen:
        assert lage.position_min is not None  # noqa: S101 -- durch ``steht`` gesichert
        assert lage.range_zuletzt is not None  # noqa: S101 -- durch ``kennt_bereich``
        assert lage.ist_mittel is not None  # noqa: S101 -- durch ``hat_temperaturen``
        assert lage.soll_mittel is not None  # noqa: S101 -- durch ``hat_temperaturen``

        # Regel 4 -- Ventil oeffnet nicht: der Motor steht auf dem Anschlag
        # "ganz zu" (Stellung = Bereich), und das Zimmer ist zu kalt.
        if (
            lage.position_min >= lage.range_zuletzt
            and lage.ist_mittel < lage.soll_mittel - schwellen.ventil_kalt_k
        ):
            fehler.append("ventil_oeffnet_nicht")

        # Regel 5 -- Ventil schliesst nicht: der Motor steht auf 0, also
        # ganz offen, und das Zimmer ist zu warm.
        if lage.position_min == 0 and lage.ist_mittel > lage.soll_mittel + schwellen.ventil_warm_k:
            fehler.append("ventil_schliesst_nicht")

    return Fehlerbefund(
        messungen=lage.messungen,
        fehler=tuple(fehler),
        ohne_rueckplatte_h=ohne_rueckplatte_h,
        leerlauf_pct=leerlauf_pct,
        motor_position=lage.position_zuletzt,
        motor_range=lage.range_zuletzt,
        ist_mittel_c=lage.ist_mittel,
        soll_mittel_c=lage.soll_mittel,
    )


def wird_geprueft(geraet: Device) -> bool:
    """Ob ein Geraet diese Pruefungen ueberhaupt bekommt (Auftrag Punkt 7).

    Ausgenommen sind dieselben Geraete, die auch keine Funkbefehle
    bekommen -- und aus demselben Grund:

    * **nur messen**: liegt als Fuehler im Raum, hat keinen Heizkoerper.
      "Nicht montiert" waere dort kein Fehler, sondern die Rolle.
    * **Reserve-Pool** (ohne Zone): liegt im Lager, ebenso.
    * **Relais**: hat keinen Motor und keine Rueckplatte.
    * **ausgemustert**: ist nicht mehr da.

    Die Liste steht hier und nicht in ``geraete_ziele``: dort geht es um
    die Frage, wer **Befehle** bekommt, hier um die, wer **beurteilt**
    wird. Die Mengen sind heute gleich und die Fragen nicht -- ein
    ausgemustertes Geraet auf dem Tisch koennte man beurteilen wollen,
    befehligen nicht.
    """
    return (
        geraet.retired_at is None
        and geraet.kind == DeviceKind.THERMOSTAT
        and geraet.measure_only is not True
        and geraet.heating_zone_id is not None
    )


async def _sammle(
    session: AsyncSession,
    device_ids: Sequence[int],
    *,
    seit: datetime,
) -> dict[int, Messlage]:
    """Eine Aggregat-Abfrage fuer alle Geraete. Kein Urteil, nur Zahlen.

    **Warum eine und nicht eine je Geraet.** Die Geraeteliste rendert 104
    Zeilen; eine Abfrage je Zeile waeren 104 Rundreisen ueber ein
    24-h-Fenster. Dieselbe Entscheidung wie bei ``battery_verdicts``
    (AE-72) und aus demselben Grund (Auftrag Punkt 9: die Seite darf nicht
    langsamer werden).

    ``motor_range IS NOT NULL`` als Filter fuer "Messmeldung": nur ein
    periodischer Frame traegt die Motorwerte. Das ist zugleich die
    Abgrenzung gegen Zeilen von vor Migration 0048.
    """
    ids = list(device_ids)
    if not ids:
        return {}

    ist_messung = SensorReading.motor_range.is_not(None)

    stmt = (
        select(
            SensorReading.device_id,
            func.count().label("messungen"),
            # Fuehrt das Geraet das Rueckplatten-Feld ueberhaupt? ``bool_or``
            # ueber "ist nicht NULL": eine einzige Meldung mit dem Feld
            # genuegt, um ueber die Montage urteilen zu duerfen.
            func.bool_or(SensorReading.attached_backplate.is_not(None)).label("meldet_platte"),
            func.max(case((SensorReading.attached_backplate.is_(True), SensorReading.time))).label(
                "letzte_mit_platte"
            ),
            func.count().filter(SensorReading.low_motor_consumption.is_(True)).label("leerlauf"),
            # ``bool_and`` ueber "Bereich ist 0". NULL kann hier nicht
            # vorkommen -- der Filter oben schliesst es aus --, also ist
            # das Ergebnis immer True oder False und nie "keine Aussage".
            func.bool_and(SensorReading.motor_range == 0).label("range_immer_null"),
            func.min(SensorReading.motor_position).label("pos_min"),
            func.max(SensorReading.motor_position).label("pos_max"),
            func.avg(SensorReading.temperature).label("ist_mittel"),
            func.avg(SensorReading.setpoint).label("soll_mittel"),
            # Die zuletzt gemeldeten Werte, fuer die Diagnose-Zahlen.
            #
            # ``(array_agg(x ORDER BY time DESC))[1]`` ist "der juengste
            # Wert" als Aggregat -- im selben Durchgang wie alles andere,
            # ohne zweite Abfrage und ohne Fensterfunktion, die eine
            # eigene Gruppierung braeuchte. Die Sortierung steht **im**
            # Aggregat und nicht am Ende der Abfrage: dort waere sie
            # wirkungslos, weil ``GROUP BY`` die Zeilen laengst
            # zusammengefasst hat.
            func.array_agg(
                aggregate_order_by(SensorReading.motor_range, SensorReading.time.desc())
            )[1].label("range_zuletzt"),
            func.array_agg(
                aggregate_order_by(SensorReading.motor_position, SensorReading.time.desc())
            )[1].label("pos_zuletzt"),
        )
        .where(SensorReading.device_id.in_(ids))
        .where(SensorReading.time >= seit)
        .where(ist_messung)
        .group_by(SensorReading.device_id)
    )

    ergebnis: dict[int, Messlage] = {}
    for row in (await session.execute(stmt)).all():
        ergebnis[int(row.device_id)] = Messlage(
            messungen=int(row.messungen),
            meldet_rueckplatte=row.meldet_platte is True,
            letzte_mit_rueckplatte=row.letzte_mit_platte,
            leerlauf_meldungen=int(row.leerlauf),
            range_immer_null=row.range_immer_null is True,
            position_min=row.pos_min,
            position_max=row.pos_max,
            range_zuletzt=row.range_zuletzt,
            position_zuletzt=row.pos_zuletzt,
            ist_mittel=row.ist_mittel,
            soll_mittel=row.soll_mittel,
        )
    return ergebnis


async def fehler_befunde(
    session: AsyncSession,
    device_ids: Sequence[int],
    *,
    now: datetime | None = None,
) -> dict[int, Fehlerbefund]:
    """Die Fehler je Geraet, fuer alle uebergebenen IDs.

    Ein Eintrag **je uebergebener ID**, auch wenn das Geraet keine
    Messmeldung hat (dann ``UNBEURTEILT``). Damit kann kein fehlender
    Schluessel beim Aufrufer still zu "in Ordnung" werden -- dieselbe
    Entscheidung wie bei ``battery_verdicts`` und ``valve_verdicts``.

    Die Auswahl, **welche** Geraete geprueft werden, trifft der Aufrufer
    ueber ``wird_geprueft``. Dieses Modul urteilt ueber die IDs, die es
    bekommt: eine Pruefung "ist das ueberhaupt ein Thermostat" mitten in
    der Aggregat-Abfrage waere ein Join fuer eine Frage, die der Aufrufer
    ohnehin beantworten muss.

    Args:
        session: Aktive Session. Nur lesend, kein Commit (Paragraph 5.61).
        device_ids: Die zu bewertenden Geraete. Leer -> keine Abfrage.
        now: Fenster-Ende. Vorgabe ``datetime.now(UTC)``.
    """
    ids = list(device_ids)
    if not ids:
        return {}

    jetzt = now or datetime.now(tz=UTC)
    schwellen = fehler_schwellen()
    seit = jetzt - timedelta(hours=schwellen.fenster_h)

    lagen = await _sammle(session, ids, seit=seit)
    return {
        device_id: (
            beurteile(lagen[device_id], schwellen, jetzt=jetzt)
            if device_id in lagen
            else UNBEURTEILT
        )
        for device_id in ids
    }


async def fehler_anzahl(session: AsyncSession, *, now: datetime | None = None) -> int:
    """Wie viele gepruefte Geraete mindestens einen Fehler tragen (Kachel).

    Eigene Funktion und nicht ``len(fehler_befunde(...))``, weil die
    Kachel keine Geraeteliste braucht -- aber **dieselbe** Bewertung
    benutzt, nicht eine zweite Abfrage mit eigener Logik. Die Kachel und
    die Liste muessen dieselbe Zahl zeigen, und zwei Abfragen mit
    denselben Regeln waeren zwei Wahrheiten (Paragraph 5.53).
    """
    geraete = (
        await session.execute(
            select(Device).where(
                and_(
                    Device.retired_at.is_(None),
                    Device.kind == DeviceKind.THERMOSTAT,
                    Device.measure_only.is_not(True),
                    Device.heating_zone_id.is_not(None),
                )
            )
        )
    ).scalars()

    ids = [g.id for g in geraete]
    if not ids:
        return 0
    befunde = await fehler_befunde(session, ids, now=now)
    return sum(1 for b in befunde.values() if b.hat_fehler)

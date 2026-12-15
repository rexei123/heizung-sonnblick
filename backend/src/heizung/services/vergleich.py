r"""Vergleich nach Etage, Himmelsrichtung und Raumtyp (05.12.2026).

Unterreiter 3 des Reiters „Analyse". Die Frage ist nicht „welches Zimmer
ist das kaelteste", sondern **welche Gruppe faellt aus der Reihe** — eine
Etage, eine Himmelsrichtung, ein Raumtyp.

Nur unter gleichen Bedingungen
------------------------------

Die Spezifikation verlangt es ausdruecklich, und es sind zwei
Bedingungen:

* **Belegt mit belegt.** Gezaehlt werden nur Messwerte aus Zimmern, die
  **zum Zeitpunkt der Messung** belegt waren. Ein leeres Zimmer steht auf
  18 Grad, und eine Gruppe mit mehr Leerstand sieht sonst sparsam aus —
  sie war nur unbewohnt. Geprueft wird je Messwert und nicht je Tag: ein
  Zimmer mit Anreise um 14:00 ist am selben Tag erst frei und dann
  belegt.
* **Aehnliche Aussentemperatur.** Das ist hier dadurch erfuellt, dass
  **alle** Gruppen dasselbe Zeitfenster bekommen: dieselben Tage,
  dasselbe Wetter. Eine Gruppe kann sich kein milderes Fenster aussuchen.
  Was bleibt, ist die Lage am Haus — und genau die soll der Vergleich
  zeigen.

Der Heizbedarf wird **je Zimmer** ausgewiesen
---------------------------------------------

Eine Etage mit zwanzig Zimmern hat einen hoeheren Summen-Index als eine
mit acht, und das sagt nichts. Ausgewiesen wird deshalb der Index
**geteilt durch die Zahl der Zimmer mit Daten**. Die Summe steht nicht in
der Antwort: sie wuerde gelesen und verglichen, und zwar falsch.

Die Himmelsrichtungen werden auf vier zusammengelegt
----------------------------------------------------

Die Datenbank kennt acht (``Orientation``), die Spezifikation fragt nach
N/O/S/W. Zusammengelegt wird **im Uhrzeigersinn**: zu jeder
Haupt­richtung kommt die naechste Zwischenrichtung.

===========  ==================
Gruppe       Orientierungen
===========  ==================
``N``        N, NE
``O``        E, SE
``S``        S, SW
``W``        W, NW
===========  ==================

Das ist eine **Konvention** und keine Herleitung; sie steht hier
ausgeschrieben, damit die Gruppen reproduzierbar sind. Die Alternative
— alle acht zeigen — ist verworfen, weil die Gruppen dann halb so gross
sind und bei acht Gruppen jede zweite unter der Mindestzahl der
Spezifikation liegt (fuenf Zimmer oder 20 Prozent).

Die Richtung einer Uebersteuerung
---------------------------------

„Hoch" und „runter" sind **relativ zum damaligen Sollwert**, nicht zu
einer festen Zahl. Der damalige Sollwert ist der, den die Steuerung
zuletzt vor der Uebersteuerung befohlen hat — die jüngste
``HARD_CLAMP``-Zeile des Zimmers im ``event_log`` **vor**
``created_at``.

**Nur Gast-Uebersteuerungen** (``source`` ``device`` oder
``device_manual``). Was die Rezeption setzt, ist eine Entscheidung des
Hauses und kein Hinweis auf ein zu kaltes Zimmer.

Fehlt die Zeile — Zimmer neu, Engine-Lauf aelter als die Historie —, hat
die Uebersteuerung **keine Richtung** und zaehlt in ``ohne_richtung``.
Sie auf „hoch" zu raten waere eine Zahl, die aussieht wie eine Messung.

**Die Zuordnung selbst steht in ``services/uebersteuerungen``**, seit die
Auffaelligkeiten 1 bis 6 dieselbe Frage stellen. Zwei ``LATERAL``-
Abfragen auf denselben Sachverhalt waeren zwei Wahrheiten, und die
zweite laeuft beim ersten Nachjustieren von der ersten weg
(Paragraph 5.53). Gezaehlt wird hier, zugeordnet wird dort.
"""

from __future__ import annotations

import enum
import logging
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from heizung.config import get_settings
from heizung.models.enums import Orientation
from heizung.services import uebersteuerungen
from heizung.services.ventilwerte import ventilwert_gueltig

logger = logging.getLogger(__name__)


class Gruppierung(enum.StrEnum):
    """Nach was verglichen wird."""

    ETAGE = "etage"
    HIMMELSRICHTUNG = "himmelsrichtung"
    RAUMTYP = "raumtyp"


#: Acht Orientierungen auf vier Gruppen, im Uhrzeigersinn (Modulkopf).
HIMMELSRICHTUNG_GRUPPE: dict[Orientation, str] = {
    Orientation.NORTH: "N",
    Orientation.NORTH_EAST: "N",
    Orientation.EAST: "O",
    Orientation.SOUTH_EAST: "O",
    Orientation.SOUTH: "S",
    Orientation.SOUTH_WEST: "S",
    Orientation.WEST: "W",
    Orientation.NORTH_WEST: "W",
}

#: Die Reihenfolge der Gruppen in der Anzeige — nicht alphabetisch,
#: sondern die Himmelsrichtung herum.
HIMMELSRICHTUNG_REIHE = ("N", "O", "S", "W")

#: Die Quellen, die als **Gast**-Uebersteuerung gelten (Modulkopf).
#: Derselbe Wert wie in ``services/uebersteuerungen`` — und derselbe
#: Gegenstand, deshalb ein Verweis und keine zweite Liste.
GAST_QUELLEN = uebersteuerungen.GAST_QUELLEN


@dataclass(frozen=True, slots=True)
class Vergleichsgruppe:
    """Eine Gruppe im Vergleich."""

    schluessel: str
    bezeichnung: str
    zimmer: int
    #: Zimmer, von denen in diesem Fenster belegte Messwerte vorliegen.
    #: Der Nenner des Heizbedarfs — und der Hinweis darauf, wie viel
    #: hinter der Zeile steht.
    zimmer_mit_daten: int
    innen_mittel_c: Decimal | None
    #: Ventilstunden-Prozent **je Zimmer mit Daten**, nie als Summe
    #: (Modulkopf). Und nie kWh. Bleibt in der Antwort; die Oberflaeche
    #: zeigt seit dem 08.12.2026 ``ventil_mittel_pct``.
    heizbedarf_index_je_zimmer: Decimal | None
    #: **Die Hauptzahl der Gruppe**: mittlere Ventiloeffnung in Prozent,
    #: zweistufig wie ``innen_mittel_c`` — erst je Zimmer, dann ueber die
    #: Zimmer der Gruppe. Im Gegensatz zu ``heizbedarf_index_je_zimmer``
    #: haengt sie nicht an der Fensterlaenge: 26,6 % sind in sieben wie in
    #: dreissig Tagen dasselbe, 464177 Ventilstunden-% nicht.
    ventil_mittel_pct: Decimal | None
    #: Zimmer mit Ventil-Messwerten. Kann kleiner sein als
    #: ``zimmer_mit_daten`` — ein Thermostat kann Temperatur melden und
    #: die Ventilstellung nicht. Nenner von ``ventil_mittel_pct`` und
    #: Gewicht beim Falten der Himmelsrichtungen.
    zimmer_mit_ventil: int
    #: Anteil der belegten Messwerte, die das Soll halten.
    komfortquote_pct: int | None
    uebersteuerungen_hoch: int
    uebersteuerungen_runter: int
    #: Uebersteuerungen, zu denen kein damaliger Sollwert zu finden war.
    ohne_richtung: int
    messwerte: int


# ---------------------------------------------------------------------------
# Abfragen
# ---------------------------------------------------------------------------

#: Die Gruppenspalte je Gruppierung. Steht als Zuordnung und nicht als
#: f-String im SQL: so kann keine Eingabe in die Abfrage geraten.
_GRUPPENSPALTE = {
    Gruppierung.ETAGE: "r.floor::text",
    Gruppierung.HIMMELSRICHTUNG: "r.orientation::text",
    Gruppierung.RAUMTYP: "rt.name",
}

_WERTE_SQL = """
    WITH zeilen AS (
        SELECT {gruppe} AS gruppe,
               r.id AS room_id,
               sr.temperature,
               sr.setpoint,
               -- 15.12.2026: ein Ventilwert **ohne Gegenstand** wird hier
               -- zu ``NULL`` und nicht weiter unten weggefiltert. Damit
               -- erbt ihn jede Stufe darunter richtig: ``ventil_je_zimmer``
               -- filtert ohnehin ``IS NOT NULL``, und ``sum()`` uebergeht
               -- ``NULL`` von selbst. Zwei Verbraucher, eine Entscheidung
               -- — wer die Bedingung stattdessen zweimal hinschreibt,
               -- vergisst sie beim naechsten dritten Verbraucher.
               --
               -- **Die Temperatur bleibt unangetastet.** Ein Thermostat
               -- ohne Rueckplatte misst weiter richtig; nur seine
               -- Ventilstellung sagt nichts. Die Bedingung in die
               -- ``WHERE``-Klausel zu haengen, haette auch die Innen-
               -- temperatur des Zimmers aus dem Vergleich genommen.
               CASE WHEN {gueltig} THEN sr.valve_position END AS valve_position
        FROM sensor_reading sr
        JOIN device d ON d.id = sr.device_id
        JOIN heating_zone hz ON hz.id = d.heating_zone_id
        JOIN room r ON r.id = hz.room_id
        JOIN room_type rt ON rt.id = r.room_type_id
        WHERE sr.time >= :ab AND sr.time < :bis
          AND d.kind = 'thermostat'
          AND d.retired_at IS NULL
          AND EXISTS (
              SELECT 1 FROM occupancy o
              WHERE o.room_id = r.id
                AND o.is_active
                AND o.cancelled_at IS NULL
                AND sr.time >= o.check_in
                AND sr.time < o.check_out
          )
    ), je_zimmer AS (
        -- Erst je Zimmer, dann ueber die Zimmer (Korrektur vom
        -- 06.12.2026). ``avg(temperature)`` ueber alle Messwerte der
        -- Gruppe hat ein Zimmer mit drei Thermostaten dreimal so stark
        -- gewogen wie eines mit einem. Verglichen werden aber Zimmer,
        -- nicht Thermostate — und wie viele Fuehler in einem Zimmer
        -- haengen, ist eine Eigenschaft der Montage, keine der Etage.
        SELECT gruppe, room_id, avg(temperature) AS innen
        FROM zeilen
        WHERE gruppe IS NOT NULL AND temperature IS NOT NULL
        GROUP BY 1, 2
    ), innen_je_gruppe AS (
        SELECT gruppe, avg(innen) AS innen
        FROM je_zimmer
        GROUP BY 1
    ), ventil_je_zimmer AS (
        -- Eigene Stufe und nicht eine Spalte in ``je_zimmer``: dort
        -- filtert ``temperature IS NOT NULL``, und ein Messwert ohne
        -- Temperatur kann eine Ventilstellung tragen (08.12.2026). Mit
        -- demselben Filter waere die Hauptzahl stillschweigend die
        -- Ventilstellung der Messwerte *mit* Temperatur.
        SELECT gruppe, room_id, avg(valve_position) AS ventil
        FROM zeilen
        WHERE gruppe IS NOT NULL AND valve_position IS NOT NULL
        GROUP BY 1, 2
    ), ventil_je_gruppe AS (
        SELECT gruppe,
               avg(ventil) AS ventil,
               count(*) AS zimmer_mit_ventil
        FROM ventil_je_zimmer
        GROUP BY 1
    )
    SELECT z.gruppe,
           count(DISTINCT z.room_id) AS zimmer_mit_daten,
           i.innen AS innen,
           v.ventil AS ventil,
           coalesce(v.zimmer_mit_ventil, 0) AS zimmer_mit_ventil,
           sum(z.valve_position) AS ventil_summe,
           count(*) AS messwerte,
           count(*) FILTER (
               WHERE z.temperature IS NOT NULL AND z.setpoint IS NOT NULL
           ) AS komfort_gesamt,
           count(*) FILTER (
               WHERE z.temperature IS NOT NULL AND z.setpoint IS NOT NULL
                 AND z.temperature >= z.setpoint - :toleranz
           ) AS komfort_erfuellt
    FROM zeilen z
    LEFT JOIN innen_je_gruppe i ON i.gruppe = z.gruppe
    LEFT JOIN ventil_je_gruppe v ON v.gruppe = z.gruppe
    WHERE z.gruppe IS NOT NULL
    GROUP BY z.gruppe, i.innen, v.ventil, v.zimmer_mit_ventil
"""

# Eine Zeile **je Zimmer**, nicht je Gruppe: dieselbe Zuordnung zaehlt
# zweimal — die Zimmer einer Gruppe und die Drehungen ihrer Zimmer. Zwei
# Abfragen mit zwei ``CASE``-Ketten waeren zwei Wahrheiten darueber,
# welches Zimmer wohin gehoert (Paragraph 5.53).
_ZIMMER_SQL = """
    SELECT r.id AS room_id, {gruppe} AS gruppe
    FROM room r
    JOIN room_type rt ON rt.id = r.room_type_id
    WHERE {gruppe} IS NOT NULL
"""


async def lies_vergleich(
    session: AsyncSession,
    *,
    gruppierung: Gruppierung,
    ab: datetime,
    bis: datetime,
) -> list[Vergleichsgruppe]:
    """Die Gruppen eines Vergleichs, sortiert wie die Anzeige sie zeigt.

    Drei Abfragen: Werte, Zimmer, Uebersteuerungen. Getrennt, weil sie
    verschiedene Koerner haben — Messwert, Zimmer, Uebersteuerung — und
    ein Join daraus die Sorte Abfrage ist, die bei der ersten Aenderung
    stillschweigend doppelt zaehlt.

    Die Drehungen kommen aus ``services/uebersteuerungen`` und werden
    hier **je Zimmer** in ihre Gruppe gelegt. Deshalb braucht die
    Zimmer-Abfrage die Zimmer-Nummern und nicht bloss eine Anzahl: die
    Zuordnung Zimmer → Gruppe ist dieselbe, ob man Zimmer zaehlt oder
    Drehungen.

    Eine Gruppe **ohne** belegte Messwerte erscheint trotzdem, mit
    ``None`` in den Werten: dass eine Etage keine Daten hat, ist die
    Auskunft, nach der jemand sucht — eine fehlende Zeile waere es nicht.
    """
    settings = get_settings()
    spalte = _GRUPPENSPALTE[gruppierung]
    takt_h = Decimal(settings.index_melde_intervall_min) / Decimal(60)

    werte: dict[str, object] = {
        zeile.gruppe: zeile
        for zeile in (
            await session.execute(
                text(_WERTE_SQL.format(gruppe=spalte, gueltig=ventilwert_gueltig("sr"))),  # noqa: S608 — Spalte aus _GRUPPENSPALTE, Bedingung aus ventilwerte
                {"ab": ab, "bis": bis, "toleranz": settings.komfort_toleranz_k},
            )
        ).all()
    }
    zimmer_gruppe: dict[int, str] = {
        int(zeile.room_id): zeile.gruppe
        for zeile in (
            await session.execute(text(_ZIMMER_SQL.format(gruppe=spalte)))  # noqa: S608
        ).all()
    }
    drehungen = await uebersteuerungen.lies_drehungen(session, ab=ab, bis=bis)

    if gruppierung is Gruppierung.HIMMELSRICHTUNG:
        werte = _falte_himmelsrichtung(werte)
        zimmer_gruppe = _falte_zimmergruppen(zimmer_gruppe)

    zimmer: dict[str, int] = {}
    for gruppe in zimmer_gruppe.values():
        zimmer[gruppe] = zimmer.get(gruppe, 0) + 1

    richtung: dict[str, _Richtungszahlen] = {}
    for drehung in drehungen:
        gruppe_der_drehung = zimmer_gruppe.get(drehung.room_id)
        if gruppe_der_drehung is None:
            # Ein Zimmer ohne Gruppenwert (Etage oder Himmelsrichtung
            # nicht gesetzt) — dieselbe Auslassung wie bei der Zimmerzahl.
            continue
        richtung.setdefault(gruppe_der_drehung, _Richtungszahlen()).aufnehmen(drehung)

    gruppen: list[Vergleichsgruppe] = []
    for schluessel in _reihenfolge(gruppierung, set(werte) | set(zimmer) | set(richtung)):
        w = werte.get(schluessel)
        rg = richtung.get(schluessel)
        ventil_summe = getattr(w, "ventil_summe", None)
        mit_daten = int(getattr(w, "zimmer_mit_daten", 0) or 0)
        komfort_gesamt = int(getattr(w, "komfort_gesamt", 0) or 0)
        gruppen.append(
            Vergleichsgruppe(
                schluessel=schluessel,
                bezeichnung=_bezeichnung(gruppierung, schluessel),
                zimmer=zimmer.get(schluessel, 0),
                zimmer_mit_daten=mit_daten,
                innen_mittel_c=_q1(getattr(w, "innen", None)),
                ventil_mittel_pct=_q1(getattr(w, "ventil", None)),
                zimmer_mit_ventil=int(getattr(w, "zimmer_mit_ventil", 0) or 0),
                heizbedarf_index_je_zimmer=(
                    (Decimal(int(ventil_summe)) * takt_h / Decimal(mit_daten)).quantize(
                        Decimal("0.1")
                    )
                    if ventil_summe is not None and mit_daten > 0
                    else None
                ),
                komfortquote_pct=(
                    round(100 * int(getattr(w, "komfort_erfuellt", 0) or 0) / komfort_gesamt)
                    if komfort_gesamt
                    else None
                ),
                uebersteuerungen_hoch=int(getattr(rg, "hoch", 0) or 0),
                uebersteuerungen_runter=int(getattr(rg, "runter", 0) or 0),
                ohne_richtung=int(getattr(rg, "ohne_richtung", 0) or 0),
                messwerte=int(getattr(w, "messwerte", 0) or 0),
            )
        )
    return gruppen


# ---------------------------------------------------------------------------
# Falten und Sortieren
# ---------------------------------------------------------------------------


def _gruppe_der_richtung(wert: str) -> str | None:
    try:
        return HIMMELSRICHTUNG_GRUPPE[Orientation(wert)]
    except ValueError:
        # Ein Wert, den die Datenbank fuehrt und das Programm nicht kennt.
        # Still zu verwerfen waere falsch — die Zahl fehlte dann ohne
        # Spur; gemeldet und verworfen ist die ehrliche Form.
        logger.warning("vergleich: unbekannte Himmelsrichtung %r", wert)
        return None


def _falte_himmelsrichtung(werte: dict[str, object]) -> dict[str, object]:
    """Acht Orientierungen zu vier Gruppen summieren.

    **In Python und nicht in SQL.** Die Zuordnung ist eine Konvention des
    Programms (Modulkopf); sie als ``CASE``-Kette ins SQL zu schreiben
    hiesse, sie an zwei Stellen zu fuehren — hier als Tabelle und dort als
    Verzweigung (Paragraph 5.53).

    Summiert wird, was summierbar ist. Der Innen-Mittelwert wird dabei mit
    der Zahl der **Zimmer mit Daten** gewogen und nicht mit der Zahl der
    Messwerte (Korrektur vom 06.12.2026): die Teilwerte sind seit
    derselben Korrektur Mittel **ueber Zimmer**, und wer Mittel ueber
    Zimmer zusammenlegt, waegt sie mit der Zahl der Zimmer. Damit kommt
    beim Falten genau das heraus, was eine Abfrage ueber die vier
    gefalteten Gruppen ergeben haette — mit Messwerten als Gewicht waere
    es eine dritte Zahl gewesen, die weder das eine noch das andere ist
    (Paragraph 5.53).
    """
    ergebnis: dict[str, _GefalteneWerte] = {}
    for rohschluessel, zeile in werte.items():
        gruppe = _gruppe_der_richtung(rohschluessel)
        if gruppe is None:
            continue
        ziel = ergebnis.setdefault(gruppe, _GefalteneWerte())
        ziel.aufnehmen(zeile)
    return dict(ergebnis.items())


def _falte_zimmergruppen(zimmer_gruppe: dict[int, str]) -> dict[int, str]:
    """Die Zimmer-Zuordnung von acht Orientierungen auf vier Gruppen.

    Uebersetzt wird **je vorkommenden Wert** und nicht je Zimmer: sonst
    meldete ein unbekannter Wert der Datenbank einmal pro Zimmer, und
    hundert gleiche Warnungen sind keine Warnung mehr.
    """
    uebersetzung = {roh: _gruppe_der_richtung(roh) for roh in set(zimmer_gruppe.values())}
    return {
        room_id: gruppe
        for room_id, roh in zimmer_gruppe.items()
        if (gruppe := uebersetzung[roh]) is not None
    }


class _GefalteneWerte:
    """Ein Summenbehaelter mit denselben Feldnamen wie eine SQL-Zeile.

    Damit der Aufrufer nicht wissen muss, ob er eine gefaltete oder eine
    rohe Zeile in der Hand hat — derselbe Zugriff, dasselbe Ergebnis.
    """

    def __init__(self) -> None:
        self.zimmer_mit_daten = 0
        self.zimmer_mit_ventil = 0
        self.ventil_summe: int | None = None
        self.messwerte = 0
        self.komfort_gesamt = 0
        self.komfort_erfuellt = 0
        self._innen_gewicht = 0
        self._innen_summe = Decimal(0)
        self._ventil_gewicht = 0
        self._ventil_summe = Decimal(0)

    def aufnehmen(self, zeile: object) -> None:
        self.zimmer_mit_daten += int(getattr(zeile, "zimmer_mit_daten", 0) or 0)
        self.messwerte += int(getattr(zeile, "messwerte", 0) or 0)
        self.komfort_gesamt += int(getattr(zeile, "komfort_gesamt", 0) or 0)
        self.komfort_erfuellt += int(getattr(zeile, "komfort_erfuellt", 0) or 0)
        summe = getattr(zeile, "ventil_summe", None)
        if summe is not None:
            self.ventil_summe = (self.ventil_summe or 0) + int(summe)
        innen = getattr(zeile, "innen", None)
        gewicht = int(getattr(zeile, "zimmer_mit_daten", 0) or 0)
        if innen is not None and gewicht > 0:
            self._innen_summe += Decimal(str(innen)) * gewicht
            self._innen_gewicht += gewicht
        # Eigenes Gewicht: die Zahl der Zimmer **mit Ventildaten**. Mit
        # ``zimmer_mit_daten`` zu waegen waere beinahe richtig und in
        # genau dem Fall falsch, in dem ein Zimmer Temperatur meldet und
        # die Ventilstellung nicht.
        ventil = getattr(zeile, "ventil", None)
        ventilgewicht = int(getattr(zeile, "zimmer_mit_ventil", 0) or 0)
        self.zimmer_mit_ventil += ventilgewicht
        if ventil is not None and ventilgewicht > 0:
            self._ventil_summe += Decimal(str(ventil)) * ventilgewicht
            self._ventil_gewicht += ventilgewicht

    @property
    def innen(self) -> Decimal | None:
        if self._innen_gewicht == 0:
            return None
        return self._innen_summe / self._innen_gewicht

    @property
    def ventil(self) -> Decimal | None:
        if self._ventil_gewicht == 0:
            return None
        return self._ventil_summe / self._ventil_gewicht


class _Richtungszahlen:
    """Drei Zaehler je Gruppe, gefuellt aus den Drehungen des Dienstes.

    Die Richtung selbst beurteilt ``Drehung`` (dort steht, warum „kein
    damaliger Sollwert" ein eigener Zustand ist und nicht „hoch").
    """

    def __init__(self) -> None:
        self.hoch = 0
        self.runter = 0
        self.ohne_richtung = 0

    def aufnehmen(self, drehung: uebersteuerungen.Drehung) -> None:
        if drehung.hoch:
            self.hoch += 1
        elif drehung.runter:
            self.runter += 1
        elif drehung.ohne_richtung:
            self.ohne_richtung += 1


def _reihenfolge(gruppierung: Gruppierung, schluessel: set[str]) -> list[str]:
    """Etagen als Zahl, Himmelsrichtungen herum, Raumtypen alphabetisch.

    Etagen **als Zahl** sortiert: nach Text kaeme 10 vor 2. Ein Haus mit
    zehn Etagen hat dieses Haus nicht — aber der Fehler waere dann in der
    Anzeige und nicht im Code zu sehen.
    """
    if gruppierung is Gruppierung.HIMMELSRICHTUNG:
        return [s for s in HIMMELSRICHTUNG_REIHE if s in schluessel]
    if gruppierung is Gruppierung.ETAGE:
        return sorted(schluessel, key=lambda s: (not s.lstrip("-").isdigit(), _als_zahl(s), s))
    return sorted(schluessel)


def _als_zahl(wert: str) -> int:
    try:
        return int(wert)
    except ValueError:
        return 0


def _bezeichnung(gruppierung: Gruppierung, schluessel: str) -> str:
    if gruppierung is Gruppierung.ETAGE:
        return f"{schluessel}. Etage" if schluessel != "0" else "Erdgeschoss"
    if gruppierung is Gruppierung.HIMMELSRICHTUNG:
        return {"N": "Nord", "O": "Ost", "S": "Süd", "W": "West"}.get(schluessel, schluessel)
    return schluessel


def _q1(wert: Decimal | float | None) -> Decimal | None:
    if wert is None:
        return None
    return Decimal(str(wert)).quantize(Decimal("0.1"))


__all__ = [
    "GAST_QUELLEN",
    "HIMMELSRICHTUNG_GRUPPE",
    "HIMMELSRICHTUNG_REIHE",
    "Gruppierung",
    "Vergleichsgruppe",
    "lies_vergleich",
]

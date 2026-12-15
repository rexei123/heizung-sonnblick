"""Die Datenlage: alles, was die zwanzig Regeln brauchen, einmal geladen.

Zwanzig Regeln, die jede ihre eigene Abfrage mitbringen, sind zwanzig
Abfragen je Aufruf des Unterreiters — und, schlimmer, zwanzig Stellen, an
denen „belegt", „am Limit" oder „nachts" je eine Spur anders definiert
ist. Nach dem dritten Nachjustieren widersprechen sich zwei Regeln, und
niemand sieht, welche recht hat (Paragraph 5.53).

Deshalb dieser Aufbau: **ein** Ladevorgang, danach sind die Regeln reine
Funktionen ueber den geladenen Zustand. Das hat drei Folgen, die alle
erwuenscht sind:

* Eine Regel ist ohne Datenbank pruefbar. Ihr Test baut eine Datenlage
  im Arbeitsspeicher und sagt genau, was sie enthaelt — kein Fixture-
  Baum, keine Reihenfolge-Abhaengigkeit.
* Eine neue Regel kostet eine Datei und keine Abfrage.
* Was eine Regel **nicht** sieht, steht hier und ist damit nachlesbar.

Das Rueckgrat: Stundenwerte
---------------------------

Neun der zwanzig Regeln fragen nach einem Verlauf innerhalb des Tages —
morgens kalt, nach der Abreise noch warm, Sturz zur Reinigungszeit. Alle
neun lesen dieselben **Stundenwerte je Zimmer**. Die Stunde ist damit die
dokumentierte Auflösung dieses Unterreiters: eine Aussage wie „mehr als
zwei Stunden nach dem Check-out" ist auf plus/minus eine Stunde genau,
und das steht in der Oberflaeche und im Handbuch.

Feiner waere moeglich (die Rohtabelle hat Zehn-Minuten-Takt) und waere
teurer in jeder Abfrage. Es waere auch eine Scheingenauigkeit: der
Zeitpunkt eines Check-outs ist die Hotelzeit 11:00, nicht die Minute, in
der der Gast die Tuer zugezogen hat.

Was hier **nicht** entschieden wird
-----------------------------------

Die Groessen-Schranke („mindestens fuenf Zimmer"), die Richtungs-
Dominanz, das Wetter-Gate und das Wegklicken. Das sind Entscheidungen
**ueber** Befunde und stehen in ``dienst``. Eine Regel, die ihre eigene
Schranke prueft, prueft sie beim naechsten Mal anders.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from heizung.config import get_settings
from heizung.models.enums import Orientation, RuleConfigScope
from heizung.models.global_config import GlobalConfig
from heizung.models.rule_config import RuleConfig
from heizung.services import battery_health, hausanalyse, relais_verlauf, uebersteuerungen, wetter
from heizung.services import ventile as ventile_dienst
from heizung.services.ventilwerte import ventilwert_gueltig
from heizung.services.vergleich import HIMMELSRICHTUNG_GRUPPE
from heizung.uhrzeit import ist_in_nachtfenster

logger = logging.getLogger(__name__)

#: Vorgabe, wenn kein Scope ein Nachtfenster setzt. Dieselben Zeiten, die
#: die Engine als Vorgabe kennt — eine zweite Zahl hier waere ein
#: Nachtfenster, das die Auffaelligkeit anders zieht als die Steuerung.
NACHT_VORGABE = (time(22, 0), time(6, 0))


# ---------------------------------------------------------------------------
# Die Bausteine
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Zimmer:
    """Ein Zimmer mit allem, was eine Regel ueber es wissen muss."""

    room_id: int
    nummer: str
    etage: int | None
    richtung: Orientation | None
    raumtyp_id: int | None
    raumtyp: str
    soll_belegt_c: Decimal | None
    soll_frei_c: Decimal | None
    #: Das Nachtfenster dieses Zimmers (Kette Zimmer > Raumtyp > hausweit).
    nacht_von: time
    nacht_bis: time
    #: Ob fuer dieses Zimmer ein **Tagesplan** hinterlegt ist. Dann liest
    #: die Steuerung das Nachtfenster nicht mehr (Engine-Docstring), und
    #: eine Einteilung in Tag und Nacht waere hier eine Behauptung.
    hat_tagesplan: bool
    #: Zahl der in Betrieb befindlichen Thermostate.
    thermostate: int
    #: Ob der Raumtyp **buchbar** ist (``room_type.is_bookable``).
    #:
    #: ``False`` sind die Allgemeinbereiche — Rezeption, Gang, Lager. Sie
    #: stehen in der Zimmerliste, weil sie Thermostate haben, aber sie
    #: haben **keinen Gast**: „frei" ist dort der Normalzustand und keine
    #: Lage. Vier Regeln nehmen sie deshalb aus (``helfer.gaestezimmer``);
    #: die uebrigen Regeln sehen sie weiter, denn ein Gang, der morgens
    #: seinen Sollwert nicht erreicht, ist derselbe Vorlauf-Befund wie ein
    #: Zimmer.
    #:
    #: Begruendet am 09.12.2026: „Rezeption" stand im Befund von Regel 10
    #: („freies Zimmer zu warm"), und das ist kein Befund, sondern die
    #: Rezeption.
    buchbar: bool

    @property
    def gruppe_richtung(self) -> str | None:
        """Die gefaltete Himmelsrichtung — dieselbe Faltung wie im Vergleich."""
        if self.richtung is None:
            return None
        return HIMMELSRICHTUNG_GRUPPE.get(self.richtung)


@dataclass(frozen=True, slots=True)
class Zimmerstunde:
    """Eine Stunde eines Zimmers, verdichtet aus allen seinen Thermostaten."""

    room_id: int
    #: Beginn der Stunde in UTC.
    stunde: datetime
    #: Dieselbe Stunde in Ortszeit — die Regeln rechnen damit (Paragraph 5.65).
    ort: datetime
    messwerte: int
    #: Wie viele der Messwerte aus belegter Zeit stammen.
    messwerte_belegt: int
    ist_c: Decimal | None
    soll_c: Decimal | None
    ventil_pct: int | None

    @property
    def belegt(self) -> bool:
        """Ob diese Stunde ueberhaupt belegte Messwerte hatte."""
        return self.messwerte_belegt > 0

    @property
    def abstand_k(self) -> Decimal | None:
        """Ist minus Soll. Negativ heisst „zu kalt"."""
        if self.ist_c is None or self.soll_c is None:
            return None
        return self.ist_c - self.soll_c


@dataclass(frozen=True, slots=True)
class Geraetestunde:
    """Eine Stunde **eines Geraets** — fuer die Regel „zwei gegeneinander"."""

    device_id: int
    room_id: int
    #: Die Heizzone des Geraets. Zwei Thermostate verschiedener Zonen
    #: regeln **nicht** gegeneinander, auch wenn sie im selben Zimmer
    #: haengen: das Bad einer Suite ist eine eigene Zone mit eigenem
    #: Sollwert (Befund vom 09.12.2026 zu 215, 306, 404).
    zone_id: int
    stunde: datetime
    messwerte: int
    ventil_pct: int | None
    #: Der Sollwert, den das Geraet in dieser Stunde gemeldet hat
    #: (Mittel). ``None`` heisst „nicht gemeldet" — nicht „kein Soll".
    soll_c: Decimal | None = None


@dataclass(frozen=True, slots=True)
class Aufenthalt:
    """Ein Aufenthalt im Fenster. ``id`` unterscheidet die Gaeste."""

    id: int
    room_id: int
    ankunft: datetime
    abreise: datetime


@dataclass(frozen=True, slots=True)
class Gastdrehung:
    """Eine Gast-Drehung mit ihrer Tageszeit und dem Wetter des Tages."""

    drehung: uebersteuerungen.Drehung
    #: ``True`` nachts, ``False`` am Tag, ``None`` bei Zimmern mit
    #: Tagesplan — dort liest die Steuerung kein Nachtfenster, und eine
    #: Einteilung waere geraten.
    nacht: bool | None
    #: Ortszeit-Tag der Drehung, fuer die Zaehlung „Tage in Folge".
    tag: date
    #: Tagesmittel der Aussentemperatur, falls bekannt (Regel 6).
    aussen_c: Decimal | None

    @property
    def room_id(self) -> int:
        return self.drehung.room_id


@dataclass(slots=True)
class Datenlage:
    """Der geladene Zustand. Die Regeln lesen, sie fragen nicht nach."""

    #: Fensteranfang (inklusiv) und -ende (exklusiv), beide UTC.
    ab: datetime
    bis: datetime
    tz: ZoneInfo
    #: Die Hotelzeiten, aus ``global_config`` — nicht aus den Settings:
    #: sie sind pro Haus einstellbar, und die Oberflaeche zeigt sie.
    checkin: time
    checkout: time

    zimmer: list[Zimmer]
    stunden: list[Zimmerstunde]
    geraetestunden: list[Geraetestunde]
    aufenthalte: list[Aufenthalt]
    drehungen: list[Gastdrehung]
    ventile: list[ventile_dienst.Ventilzeile]
    batterien: dict[int, battery_health.BatteryVerdict]
    relaiszonen: list[relais_verlauf.Zonenbericht]
    haustage: list[hausanalyse.Haustag]
    signatur: hausanalyse.Energiesignatur | None
    aussentage: dict[date, wetter.Aussentag]
    wetterstand: wetter.WetterStand

    #: Nachschlagewerke, beim Laden gefuellt.
    _je_zimmer: dict[int, Zimmer] = field(default_factory=dict)
    _stunden_je_zimmer: dict[int, list[Zimmerstunde]] = field(default_factory=dict)
    _aufenthalte_je_zimmer: dict[int, list[Aufenthalt]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self._je_zimmer = {z.room_id: z for z in self.zimmer}
        for s in self.stunden:
            self._stunden_je_zimmer.setdefault(s.room_id, []).append(s)
        for a in self.aufenthalte:
            self._aufenthalte_je_zimmer.setdefault(a.room_id, []).append(a)

    # --- Zugriffe, die mehr als eine Regel braucht ---------------------

    def zimmer_mit(self, room_id: int) -> Zimmer | None:
        return self._je_zimmer.get(room_id)

    def stunden_von(self, room_id: int) -> list[Zimmerstunde]:
        """Die Stunden eines Zimmers, in Zeitfolge."""
        return self._stunden_je_zimmer.get(room_id, [])

    def aufenthalte_von(self, room_id: int) -> list[Aufenthalt]:
        return self._aufenthalte_je_zimmer.get(room_id, [])

    @property
    def zimmer_gesamt(self) -> int:
        return len(self.zimmer)

    def belegte_zimmer(self) -> set[int]:
        """Zimmer, die im Fenster belegte Messwerte hatten.

        **Aus den Messwerten und nicht aus ``room.status``.** Der Status
        ist der Stand von jetzt; gefragt ist, wer im Fenster da war.
        """
        return {s.room_id for s in self.stunden if s.belegt}

    def gruppen(self, art: str) -> dict[str, list[Zimmer]]:
        """Die Zimmer nach Etage, Himmelsrichtung oder Raumtyp.

        Zimmer ohne Gruppenwert fehlen — eine Gruppe „None" waere eine
        Gruppe, die niemand ansprechen kann.
        """
        ergebnis: dict[str, list[Zimmer]] = {}
        for z in self.zimmer:
            schluessel: str | None
            if art == "etage":
                schluessel = None if z.etage is None else str(z.etage)
            elif art == "himmelsrichtung":
                schluessel = z.gruppe_richtung
            else:
                schluessel = z.raumtyp
            if schluessel is None:
                continue
            ergebnis.setdefault(schluessel, []).append(z)
        return ergebnis

    def ortszeit(self, zeitpunkt: datetime) -> datetime:
        return zeitpunkt.astimezone(self.tz)

    def aussen_am(self, tag: date) -> Decimal | None:
        eintrag = self.aussentage.get(tag)
        return None if eintrag is None else eintrag.mittel_c

    @property
    def wetter_reicht(self) -> bool:
        """Ob die Regeln mit „braucht Wetter" urteilen duerfen."""
        return self.wetterstand.reicht(get_settings().wetter_min_tage)


# ---------------------------------------------------------------------------
# Abfragen
# ---------------------------------------------------------------------------

_ZIMMER_SQL = text("""
    SELECT r.id AS room_id,
           r.number AS nummer,
           r.floor AS etage,
           r.orientation::text AS richtung,
           rt.id AS raumtyp_id,
           rt.name AS raumtyp,
           rt.default_t_occupied AS soll_belegt,
           rt.default_t_vacant AS soll_frei,
           rt.is_bookable AS buchbar,
           EXISTS (
               SELECT 1 FROM tagesplan_fenster tf WHERE tf.room_id = r.id
           ) AS hat_tagesplan,
           (
               SELECT count(*)
               FROM device d
               JOIN heating_zone hz ON hz.id = d.heating_zone_id
               WHERE hz.room_id = r.id
                 AND d.kind = 'thermostat'
                 AND d.retired_at IS NULL
           ) AS thermostate
    FROM room r
    JOIN room_type rt ON rt.id = r.room_type_id
    ORDER BY r.id
""")

# Stundenwerte je Zimmer. ``time_bucket`` mit Zeitzone, damit die Stunde
# dort beginnt, wo sie fuer den Menschen beginnt — bei halbstuendigen
# Zonen (Indien) waere eine UTC-Stunde um 30 Minuten verschoben.
#
# Die Belegung je **Messwert** und nicht je Stunde: eine Stunde, in die
# ein Check-in faellt, ist halb belegt, und „belegt" ist der Nenner der
# meisten Regeln.
#: Die Gueltigkeits-Bedingung fuer den Alias ``sr``, einmal ausgerechnet.
gueltig = ventilwert_gueltig("sr")

_STUNDEN_SQL = text(f"""
    SELECT time_bucket(INTERVAL '1 hour', sr.time, :tz) AS stunde,
           r.id AS room_id,
           count(*) AS messwerte,
           count(*) FILTER (
               WHERE EXISTS (
                   SELECT 1 FROM occupancy o
                   WHERE o.room_id = r.id
                     AND o.is_active
                     AND o.cancelled_at IS NULL
                     AND sr.time >= o.check_in
                     AND sr.time < o.check_out
               )
           ) AS messwerte_belegt,
           avg(sr.temperature) AS ist,
           avg(sr.setpoint) AS soll,
           -- 15.12.2026: ``FILTER`` und nicht ``WHERE``. Ein Thermostat
           -- ohne Rueckplatte misst die Raumtemperatur weiter richtig —
           -- nur seine Ventilstellung sagt nichts. Die Bedingung in die
           -- ``WHERE``-Klausel zu haengen, haette ``ist`` und ``soll``
           -- derselben Stunde gleich mit verworfen, und damit saehen die
           -- Regeln ohne Ventilbezug ploetzlich weniger Daten.
           -- ``services/ventilwerte.py`` sagt, warum ``NULL`` dabei kein
           -- Befund ist.
           avg(sr.valve_position) FILTER (WHERE {gueltig}) AS ventil
    FROM sensor_reading sr
    JOIN device d ON d.id = sr.device_id
    JOIN heating_zone hz ON hz.id = d.heating_zone_id
    JOIN room r ON r.id = hz.room_id
    WHERE sr.time >= :ab AND sr.time < :bis
      AND d.kind = 'thermostat'
      AND d.retired_at IS NULL
    GROUP BY 1, 2
    ORDER BY 2, 1
""")

_GERAETESTUNDEN_SQL = text(f"""
    SELECT time_bucket(INTERVAL '1 hour', sr.time, :tz) AS stunde,
           sr.device_id,
           r.id AS room_id,
           hz.id AS zone_id,
           count(*) AS messwerte,
           -- Siehe oben: ``FILTER`` je Spalte, nicht ``WHERE`` je Zeile.
           avg(sr.valve_position) FILTER (WHERE {gueltig}) AS ventil,
           avg(sr.setpoint) AS soll
    FROM sensor_reading sr
    JOIN device d ON d.id = sr.device_id
    JOIN heating_zone hz ON hz.id = d.heating_zone_id
    JOIN room r ON r.id = hz.room_id
    WHERE sr.time >= :ab AND sr.time < :bis
      AND d.kind = 'thermostat'
      AND d.retired_at IS NULL
    GROUP BY 1, 2, 3, 4
    ORDER BY 3, 2, 1
""")

# Jeder Aufenthalt, der das Fenster **beruehrt** — auch einer, der vorher
# begann. Ein Gast, der am Fensteranfang schon da war, ist belegt.
_AUFENTHALTE_SQL = text("""
    SELECT o.id, o.room_id, o.check_in, o.check_out
    FROM occupancy o
    WHERE o.is_active
      AND o.cancelled_at IS NULL
      AND o.check_out >= :ab
      AND o.check_in < :bis
    ORDER BY o.room_id, o.check_in
""")

_THERMOSTAT_IDS_SQL = text("""
    SELECT d.id
    FROM device d
    WHERE d.kind = 'thermostat' AND d.retired_at IS NULL
    ORDER BY d.id
""")


async def lade_datenlage(session: AsyncSession, *, jetzt: datetime | None = None) -> Datenlage:
    """Alles laden, was die zwanzig Regeln lesen.

    ``jetzt`` ist der rechte Rand des Fensters; die Vorgabe ist die Uhr.
    Als Argument, damit ein Test ein Fenster festlegen kann, ohne die Uhr
    einzufrieren — eine eingefrorene Uhr erreicht die Datenbank nicht
    (Paragraph 5.59, dritter Fall).
    """
    settings = get_settings()
    bis = jetzt or datetime.now(tz=UTC)
    ab = bis - timedelta(days=settings.auffaellig_fenster_tage)

    tz_name, checkin, checkout = await _hotelzeiten(session)
    tz = ZoneInfo(tz_name)

    nachtfenster = await _nachtfenster(session)
    zimmer = [
        Zimmer(
            room_id=int(z.room_id),
            nummer=z.nummer,
            etage=z.etage,
            richtung=_richtung(z.richtung),
            raumtyp_id=z.raumtyp_id,
            raumtyp=z.raumtyp,
            soll_belegt_c=_dez(z.soll_belegt),
            soll_frei_c=_dez(z.soll_frei),
            nacht_von=nachtfenster.fuer(int(z.room_id), z.raumtyp_id)[0],
            nacht_bis=nachtfenster.fuer(int(z.room_id), z.raumtyp_id)[1],
            hat_tagesplan=bool(z.hat_tagesplan),
            thermostate=int(z.thermostate or 0),
            buchbar=bool(z.buchbar),
        )
        for z in (await session.execute(_ZIMMER_SQL)).all()
    ]
    je_zimmer = {z.room_id: z for z in zimmer}

    fenster = {"ab": ab, "bis": bis, "tz": tz_name}
    stunden = [
        Zimmerstunde(
            room_id=int(s.room_id),
            stunde=s.stunde,
            ort=s.stunde.astimezone(tz),
            messwerte=int(s.messwerte or 0),
            messwerte_belegt=int(s.messwerte_belegt or 0),
            ist_c=_q1(s.ist),
            soll_c=_q1(s.soll),
            ventil_pct=None if s.ventil is None else round(float(s.ventil)),
        )
        for s in (await session.execute(_STUNDEN_SQL, fenster)).all()
    ]
    geraetestunden = [
        Geraetestunde(
            device_id=int(g.device_id),
            room_id=int(g.room_id),
            zone_id=int(g.zone_id),
            stunde=g.stunde,
            messwerte=int(g.messwerte or 0),
            ventil_pct=None if g.ventil is None else round(float(g.ventil)),
            soll_c=_q1(g.soll),
        )
        for g in (await session.execute(_GERAETESTUNDEN_SQL, fenster)).all()
    ]
    aufenthalte = [
        Aufenthalt(
            id=int(a.id),
            room_id=int(a.room_id),
            ankunft=a.check_in,
            abreise=a.check_out,
        )
        for a in (await session.execute(_AUFENTHALTE_SQL, {"ab": ab, "bis": bis})).all()
    ]

    aussentage = {
        t.tag: t
        for t in await wetter.lies_aussentage(
            session,
            station_id=settings.wetter_station_id,
            strahlung_station_id=settings.wetter_strahlung_station_id or None,
            ab=ab,
            bis=bis,
        )
    }
    drehungen = [
        _gastdrehung(d, je_zimmer.get(d.room_id), tz, aussentage)
        for d in await uebersteuerungen.lies_drehungen(session, ab=ab, bis=bis)
    ]

    thermostat_ids = [int(r.id) for r in (await session.execute(_THERMOSTAT_IDS_SQL)).all()]
    batterien = await battery_health.battery_verdicts(session, thermostat_ids, now=bis)

    relaiszonen = [
        await relais_verlauf.bericht(session, zone, relais, ab=ab, bis=bis)
        for zone, relais in await relais_verlauf.zonen_mit_relais(session)
    ]

    # Die Signatur braucht mehr Tage als das Fenster — sie ist die Linie,
    # gegen die der einzelne Tag gehalten wird. Ein Fenster von sieben
    # Tagen gegen eine Gerade aus denselben sieben Tagen waere ein
    # Vergleich mit sich selbst.
    signaturtage = await hausanalyse.lies_haustage(
        session, ab=bis - timedelta(days=settings.signatur_fenster_tage), bis=bis
    )
    haustage = [t for t in signaturtage if ab.date() <= t.tag]

    return Datenlage(
        ab=ab,
        bis=bis,
        tz=tz,
        checkin=checkin,
        checkout=checkout,
        zimmer=zimmer,
        stunden=stunden,
        geraetestunden=geraetestunden,
        aufenthalte=aufenthalte,
        drehungen=drehungen,
        ventile=await ventile_dienst.lies_ventile(session, ab=ab, bis=bis),
        batterien=batterien,
        relaiszonen=relaiszonen,
        haustage=haustage,
        signatur=hausanalyse.energiesignatur(signaturtage),
        aussentage=aussentage,
        wetterstand=await wetter.lies_stand(session, settings.wetter_station_id),
    )


# ---------------------------------------------------------------------------
# Hilfen beim Laden
# ---------------------------------------------------------------------------


async def _hotelzeiten(session: AsyncSession) -> tuple[str, time, time]:
    """Zeitzone, Check-in und Check-out aus ``global_config``.

    Defensiver Rueckfall, wenn die Zeile fehlt (frisches Setup vor dem
    Seed): dieselben Vorgaben, die das Modell kennt. Ohne Rueckfall
    waere der ganze Unterreiter leer, weil eine Tabelle leer ist.
    """
    zeile = (await session.execute(select(GlobalConfig).limit(1))).scalar_one_or_none()
    if zeile is None:
        logger.warning("auffaelligkeiten: global_config leer, Vorgaben verwendet")
        return "Europe/Vienna", time(14, 0), time(11, 0)
    return (
        zeile.timezone or "Europe/Vienna",
        zeile.default_checkin_time,
        zeile.default_checkout_time,
    )


@dataclass(frozen=True, slots=True)
class Nachtfenster:
    """Die drei Ebenen des Nachtfensters, in der Reihenfolge der Kette.

    **Eine Abfrage und die Kette in Python.** ``lade_rule_configs`` je
    Zimmer waere bei hundert Zimmern hundert Abfragen fuer eine Tabelle
    mit einer Handvoll Zeilen. Die Reihenfolge ist dieselbe, die
    ``resolve_rule_field`` zieht — Zimmer schlaegt Raumtyp schlaegt
    hausweit; der Aufruf dort kommt nicht in Frage, weil er je Zimmer
    seine eigene Abfrage macht.
    """

    je_zimmer: dict[int, tuple[time, time]]
    je_raumtyp: dict[int, tuple[time, time]]
    hausweit: tuple[time, time] | None

    def fuer(self, room_id: int, raumtyp_id: int | None) -> tuple[time, time]:
        """Das Fenster dieses Zimmers — oder die Vorgabe.

        Keine Konfiguration ist **kein Fehler**: dann gilt das Fenster,
        das die Engine ohne Konfiguration auch nimmt. Ein ``None`` hier
        waere ein Zimmer, fuer das keine Drehung je in die Nacht fallen
        kann, und das sieht aus wie ein Haus, in dem nachts niemand dreht.
        """
        eigen = self.je_zimmer.get(room_id)
        if eigen is not None:
            return eigen
        if raumtyp_id is not None:
            vom_typ = self.je_raumtyp.get(raumtyp_id)
            if vom_typ is not None:
                return vom_typ
        return self.hausweit or NACHT_VORGABE


async def _nachtfenster(session: AsyncSession) -> Nachtfenster:
    """Die gesetzten Nachtfenster aller drei Ebenen, in einer Abfrage.

    Nur Zeilen, die **beide** Zeiten setzen: eine halbe Angabe ist kein
    Fenster, und sie mit der Vorgabe zu mischen ergaebe ein Fenster, das
    in keiner Konfiguration steht.
    """
    zeilen = (
        await session.execute(
            select(
                RuleConfig.scope,
                RuleConfig.room_id,
                RuleConfig.room_type_id,
                RuleConfig.night_start,
                RuleConfig.night_end,
            ).where(RuleConfig.night_start.is_not(None), RuleConfig.night_end.is_not(None))
        )
    ).all()

    je_zimmer: dict[int, tuple[time, time]] = {}
    je_raumtyp: dict[int, tuple[time, time]] = {}
    hausweit: tuple[time, time] | None = None
    for z in zeilen:
        paar = (z.night_start, z.night_end)
        if z.scope == RuleConfigScope.ROOM and z.room_id is not None:
            je_zimmer[z.room_id] = paar
        elif z.scope == RuleConfigScope.ROOM_TYPE and z.room_type_id is not None:
            je_raumtyp[z.room_type_id] = paar
        elif z.scope == RuleConfigScope.GLOBAL:
            hausweit = paar
    return Nachtfenster(je_zimmer=je_zimmer, je_raumtyp=je_raumtyp, hausweit=hausweit)


def _gastdrehung(
    drehung: uebersteuerungen.Drehung,
    zimmer: Zimmer | None,
    tz: ZoneInfo,
    aussentage: dict[date, wetter.Aussentag],
) -> Gastdrehung:
    """Eine Drehung in Ortszeit einordnen: Tag oder Nacht, welcher Tag.

    Die Ortszeit und nicht UTC: 23:30 Ortszeit ist in der Nacht, 22:30
    UTC im Winter nicht (Paragraph 5.65).
    """
    ort = drehung.zeitpunkt.astimezone(tz)
    nacht: bool | None
    if zimmer is None or zimmer.hat_tagesplan:
        nacht = None
    else:
        nacht = ist_in_nachtfenster(ort.time(), zimmer.nacht_von, zimmer.nacht_bis)
    eintrag = aussentage.get(ort.date())
    return Gastdrehung(
        drehung=drehung,
        nacht=nacht,
        tag=ort.date(),
        aussen_c=None if eintrag is None else eintrag.mittel_c,
    )


def _richtung(wert: str | None) -> Orientation | None:
    if wert is None:
        return None
    try:
        return Orientation(wert)
    except ValueError:
        logger.warning("auffaelligkeiten: unbekannte Himmelsrichtung %r", wert)
        return None


def _dez(wert: object) -> Decimal | None:
    return None if wert is None else Decimal(str(wert))


def _q1(wert: object) -> Decimal | None:
    if wert is None:
        return None
    return Decimal(str(wert)).quantize(Decimal("0.1"))


__all__ = [
    "NACHT_VORGABE",
    "Aufenthalt",
    "Nachtfenster",
    "Datenlage",
    "Gastdrehung",
    "Geraetestunde",
    "Zimmer",
    "Zimmerstunde",
    "lade_datenlage",
]

r"""Tageswerte des Hauses, Heizgradtage und Energiesignatur (05.12.2026).

Der Reiter „Analyse" fragt nach Zahlen, die es bisher nicht gab, und die
Spezifikation vom 05.12.2026 nennt sie beim Namen. Dieses Modul
beantwortet die Unterreiter **Haus** und **Wetter und Energie**; Vergleich
und Ventile folgen in PR-B, die Auffaelligkeiten in PR-C.

Der Heizbedarf-Index, und warum er keine Energie ist
----------------------------------------------------

Das Haus heizt mit Gas und hat **keinen** Zaehler je Zimmer. Was messbar
ist, ist die Ventiloeffnung: ``Index = Summe(Ventiloeffnung in Prozent x
Dauer)`` ueber alle Thermostate, in **Ventilstunden-Prozent**. Ein Ventil,
das eine Stunde zu 50 Prozent offen war, traegt 50 bei.

**Die Einheit ist nie kWh**, und das ist keine Formsache: zwei Zimmer mit
gleichem Index koennen verschieden viel Waerme aufgenommen haben, weil
Heizkoerpergroesse und Vorlauftemperatur nicht eingehen. Der Index taugt
zum **Vergleich** — dieses Zimmer gegen jenes, diese Woche gegen die
vorige — und nicht als Verbrauch. Wer ihn in kWh umbenennt, erzeugt eine
Zahl, die der Betreiber gegen seine Gasrechnung haelt.

Die Dauer je Messung ist ``index_melde_intervall_min`` und **nicht** der
Abstand zur naechsten Meldung. Begruendung: faellt ein Thermostat zwei
Stunden aus, ist nicht bekannt, wie sein Ventil in dieser Zeit stand; der
Abstand wuerde den letzten bekannten Stand ueber die Luecke strecken und
damit eine Messung behaupten. Der feste Takt zaehlt stattdessen nur, was
gemeldet wurde — der Index wird bei Funkausfall also **kleiner**, und das
ist die ehrliche Richtung. Die Zahl der Messwerte steht in jeder Zeile
daneben, damit ein solcher Tag erkennbar ist.

Komfortquote und Absenkstunden haengen an der Belegung
------------------------------------------------------

Beide Zahlen fragen nach dem Zustand **zum Zeitpunkt der Messung**, nicht
nach dem Tagesstatus des Zimmers: ein Zimmer, in dem um 14:00 jemand
eincheckt, ist um 09:00 frei und um 20:00 belegt. Die Abfragen pruefen
deshalb je Messwert, ob eine aktive Belegung ihn einschliesst
(``check_in <= time < check_out``), und nicht ``room.status`` — das ist
der abgeleitete Stand von **jetzt** und fuer eine Rueckschau falsch
(Paragraph 5.53).

* **Komfortquote** = Anteil der Messwerte belegter Zimmer, deren Ist
  nicht mehr als ``komfort_toleranz_k`` unter dem Soll liegt. Nur nach
  **unten** tolerant: ein Zimmer, das zu warm ist, hat kein
  Komfortproblem, sondern ein Sparproblem — das ist Regel 16, nicht diese
  Zahl.
* **Absenkstunden** = Stunden, in denen ein **freies** Zimmer einen
  Sollwert **unter** der Komforttemperatur seines Raumtyps hatte
  (``room_type.default_t_occupied``). Gerechnet wird mit demselben Takt
  wie der Index.

  **Warum nicht gegen den Vakanz-Sollwert.** Der liegt nicht an einer
  Stelle: ``room_type.default_t_vacant`` ist die Vorgabe,
  ``rule_config.t_vacant`` kann sie je Zimmer, Raumtyp oder global
  ueberschreiben, und die Rangfolge loest ``rules.engine`` in Python auf
  (``_resolve_t_mit_quelle``). Dieselbe Kaskade in SQL nachzubauen waere
  eine zweite Wahrheit, die beim ersten Nachziehen auseinanderlaeuft
  (Paragraph 5.53) — und sie wuerde pro Messwert eine Zimmer-Rangfolge
  aufloesen, also dreissig Tage Historie gegen die Konfiguration von
  **heute** rechnen.

  Die Komforttemperatur des Raumtyps ist dagegen **eine** Spalte und
  beantwortet die Frage, die der Betreiber stellt: stand das Zimmer
  unter dem, was ein Gast bekommen haette. Dass ein Zimmer mit
  zimmereigenem Sollwert knapp darunter liegt und als abgesenkt zaehlt,
  ist die Unschaerfe dieser Wahl; sie steht im Statuseintrag.

Die Panel-kWh kommen aus ``relais_verlauf``
-------------------------------------------

Die Infrarot-Panels haben einen echten Zaehler, und seine Auswertung
steht seit dem 16.11.2026 in ``services/relais_verlauf`` — mit dem
Ruecksprung-Fall, der Aufteilung an der Stundengrenze und der
Ortszeit-Buendelung. Dieses Modul rechnet **nicht** nach, sondern ruft
dort an und summiert die Tageszeilen der Zonen. Eine zweite
Energie-Rechnung waere eine zweite Wahrheit, und die unbeobachtete von
zwei Rechnungen ist nach dem ersten Nachziehen falsch (Paragraph 5.53).

Heizgradtage: oesterreichische Definition, HGT 20/12
----------------------------------------------------

Ein **Heiztag** ist ein Tag mit Aussen-Tagesmittel unter
``heizgrenze_c`` (12 Grad). Die Heizgradtage eines Tages sind
``raumtemperatur_norm_c - Tagesmittel`` (20 Grad minus Mittel), Einheit
Kelvintage (Kd); an Nicht-Heiztagen null. Quellen und die Abgrenzung zur
deutschen VDI 2067 (15 Grad) stehen im RUNBOOK, Paragraph 10bo.

Die **Energiesignatur** ist die Gerade ``Index = a + b x HGT`` durch die
Tage mit Wetter, nach kleinsten Quadraten. Sie dient zwei Dingen: dem
Diagramm im Unterreiter „Wetter und Energie" und der Auffaelligkeit 20.
Ein Tag ist **Ausreisser**, wenn er mehr als ``signatur_ausreisser_pct``
ueber dem erwarteten Wert liegt — nach oben, weil die Frage „heizen wir
mehr als bei diesem Wetter noetig" lautet und nicht „weniger".

Mit weniger als ``wetter_min_tage`` Tagen gibt es **keine** Signatur,
sondern ``None``. Eine Gerade durch drei Punkte ist keine Signatur,
sondern eine Gerade durch drei Punkte.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from heizung.config import get_settings
from heizung.rules.constants import DEFAULT_HOTEL_TIMEZONE
from heizung.services import relais_verlauf, wetter

logger = logging.getLogger(__name__)

#: Die Einheit des Index, an **einer** Stelle. Die Oberflaeche liest sie
#: von hier, damit nirgends „kWh" getippt werden kann (Modulkopf).
INDEX_EINHEIT = "Ventilstunden-%"


@dataclass(frozen=True, slots=True)
class Haustag:
    """Ein Ortszeit-Kalendertag des ganzen Hauses."""

    tag: date
    #: Mittel der Zimmertemperaturen — **zweistufig**: erst je Zimmer
    #: ueber seine Thermostate (nach Zahl der Messwerte gewichtet), dann
    #: ungewichtet ueber die Zimmer. Siehe ``_INNEN_SQL``.
    innen_mittel_c: Decimal | None
    aussen_mittel_c: Decimal | None
    zimmer_gesamt: int
    zimmer_belegt: int
    belegungsquote_pct: int | None
    #: In ``INDEX_EINHEIT``. Siehe Modulkopf — **nie** kWh. Steht seit
    #: dem 08.12.2026 **nicht mehr in der Oberflaeche**, nur noch in der
    #: CSV: 464177 ist keine Zahl, mit der jemand etwas anfangen kann
    #: (Befund des Betreibers). Die Oberflaeche zeigt
    #: ``ventil_mittel_pct``.
    heizbedarf_index: Decimal | None
    #: Mittlere Ventiloeffnung in Prozent — **zweistufig wie
    #: ``innen_mittel_c``**: erst je Thermostat (``ventil_summe /
    #: ventil_messungen``), innerhalb des Zimmers nach Zahl der
    #: Ventil-Messwerte gewichtet, dann ungewichtet ueber die Zimmer.
    #:
    #: Dieselbe Grundmenge wie beim Innen-Mittel, und aus demselben
    #: Grund: gemeint ist „wie weit ist das Ventil eines Zimmers offen",
    #: nicht „wie weit ist ein Thermostat offen". Ein Zimmer mit drei
    #: Heizkoerpern zoge sonst dreifach.
    ventil_mittel_pct: Decimal | None
    komfortquote_pct: int | None
    absenkstunden_h: Decimal | None
    #: Aus ``relais_verlauf``; ``None`` heisst „der Zaehler sagt dazu
    #: nichts", nicht „null verbraucht".
    panel_kwh: Decimal | None
    #: Zahl der Thermostat-Messwerte des Tages. Steht dabei, damit ein
    #: Tag mit Funkausfall nicht wie ein sparsamer Tag aussieht.
    messwerte: int


# ---------------------------------------------------------------------------
# Abfragen
# ---------------------------------------------------------------------------

# Innen, Index und Messwerte kommen aus dem continuous aggregate
# ``tageswerte_geraet`` (Migration 0045) — die Spezifikation verlangt die
# Tageswerte als continuous aggregate, und das Aggregat ist bereits in
# Ortszeit gebuendelt.
#
# Gefiltert wird auf **aktive** Thermostate (Paragraph 5.58): ein
# ausgemustertes Geraet traegt seine alten Zeilen weiter im Aggregat, und
# ohne Filter waeren Tage vor einem Tausch mit zwei Geraeten gerechnet.
#
# **Das Innen-Mittel ist zweistufig** (Korrektur vom 06.12.2026): erst je
# Zimmer ueber seine Thermostate, dann ungewichtet ueber die Zimmer.
#
# Vorher stand hier ein einziges, mit ``messungen`` gewichtetes Mittel
# ueber alle Geraete. Das war innerhalb eines Zimmers richtig und
# darueber hinaus falsch: ein Zimmer mit drei Thermostaten brachte
# dreimal so viele Messwerte mit wie eines mit einem und zog damit das
# Hausmittel dreimal so stark. Gemeint ist aber „wie warm ist ein
# Zimmer im Haus", nicht „wie warm ist ein Thermostat" — die Zimmer sind
# die Grundmenge, und jedes zaehlt einmal.
#
# Innerhalb eines Zimmers bleibt die Gewichtung nach ``messungen``, und
# zwar aus dem Grund, der vorher fuer das ganze Haus genannt war: ein
# Thermostat, das halb ausgefallen ist, soll das Zimmermittel nicht so
# stark ziehen wie ein vollstaendiges. Die alte Begruendung war also
# nicht falsch, nur auf der falschen Ebene angewandt.
#
# **Nebenwirkung, gewollt:** das Innen-Mittel zaehlt nur noch
# Thermostate, die in einem Zimmer haengen (``room_id IS NOT NULL``).
# Ein Geraet im Vorrat hat kein Zimmer, kann also in keiner
# Zimmer-Stufe vorkommen — und eine Schubladen-Temperatur gehoert ohnehin
# nicht ins Hausmittel. Der Heizbedarf-Index und die Zahl der Messwerte
# summieren **unveraendert** ueber alle aktiven Thermostate; sonst waere
# mit dieser Korrektur stillschweigend auch die Energiesignatur
# verschoben, und die ist eine andere Aussage (Paragraph 5.1).
_INNEN_SQL = text("""
    WITH geraetetag AS (
        SELECT t.tag,
               hz.room_id,
               t.temperatur_mittel,
               t.messungen,
               t.ventil_summe,
               t.ventil_messungen
        FROM tageswerte_geraet t
        JOIN device d ON d.id = t.device_id
        LEFT JOIN heating_zone hz ON hz.id = d.heating_zone_id
        WHERE t.tag >= :ab AND t.tag < :bis
          AND d.kind = 'thermostat'
          AND d.retired_at IS NULL
    ), je_zimmer AS (
        SELECT tag,
               room_id,
               sum(temperatur_mittel * messungen) / nullif(sum(messungen), 0) AS innen,
               sum(ventil_summe) / nullif(sum(ventil_messungen), 0) AS ventil
        FROM geraetetag
        WHERE room_id IS NOT NULL
        GROUP BY 1, 2
    ), innen_je_tag AS (
        -- Ohne ``WHERE innen IS NOT NULL`` (08.12.2026), und das aendert
        -- am Innen-Mittel **nichts**: ``avg`` uebergeht NULL ohnehin, die
        -- Zeile wurde vorher nur eine Stufe frueher aussortiert. Noetig
        -- ist es fuer ``ventil``: ein Zimmer kann eine Ventilstellung
        -- gemeldet haben und keine Temperatur, und umgekehrt. Mit dem
        -- alten Filter waere diese Zimmerzeile auch aus dem
        -- Ventil-Mittel gefallen.
        SELECT tag,
               avg(innen) AS innen,
               avg(ventil) AS ventil
        FROM je_zimmer
        GROUP BY 1
    ), summen AS (
        SELECT tag,
               sum(ventil_summe) AS ventil_summe,
               sum(ventil_messungen) AS ventil_messungen,
               sum(messungen) AS messungen
        FROM geraetetag
        GROUP BY 1
    )
    SELECT s.tag,
           i.innen,
           i.ventil,
           s.ventil_summe,
           s.ventil_messungen,
           s.messungen
    FROM summen s
    LEFT JOIN innen_je_tag i ON i.tag = s.tag
    ORDER BY 1
""")

# Belegungsquote je Ortszeit-Tag. Die Tagesliste kommt aus
# ``generate_series`` und nicht aus den Belegungen: ein Tag ohne jede
# Belegung ist eine Quote von 0 Prozent und keine fehlende Zeile.
#
# Die ``::timestamptz``-Casts sind nicht Zierde: asyncpg schickt
# Parameter ohne Typ, und ``$1 - interval`` ist dann zweideutig —
# Postgres loest es als ``interval`` auf und bricht an ``AT TIME ZONE``
# mit „function pg_catalog.timezone(unknown, interval) does not exist"
# ab (gemessen am 05.12.2026).
_BELEGUNG_SQL = text(f"""
    WITH tage AS (
        SELECT generate_series(
            date_trunc('day', (:ab)::timestamptz AT TIME ZONE '{DEFAULT_HOTEL_TIMEZONE}'),
            date_trunc('day',
                ((:bis)::timestamptz - interval '1 microsecond')
                    AT TIME ZONE '{DEFAULT_HOTEL_TIMEZONE}'),
            interval '1 day'
        )::date AS tag
    ), gesamt AS (
        SELECT count(*) AS zimmer FROM room
    )
    SELECT t.tag,
           g.zimmer AS zimmer_gesamt,
           count(DISTINCT o.room_id) AS zimmer_belegt
    FROM tage t
    CROSS JOIN gesamt g
    LEFT JOIN occupancy o
           ON o.is_active
          AND o.cancelled_at IS NULL
          AND o.check_in < ((t.tag + 1)::timestamp AT TIME ZONE '{DEFAULT_HOTEL_TIMEZONE}')
          AND o.check_out > (t.tag::timestamp AT TIME ZONE '{DEFAULT_HOTEL_TIMEZONE}')
    GROUP BY t.tag, g.zimmer
    ORDER BY t.tag
""")  # noqa: S608 — die Zone ist eine Modulkonstante, keine Eingabe

# Komfortquote und Absenkstunden in **einer** Abfrage: beide fragen
# dieselbe Zeile nach Belegung, Ist und Soll, nur mit anderem Filter.
# Zweimal zu fragen hiesse, denselben Durchlauf durch ``sensor_reading``
# zweimal zu bezahlen.
#
# Abgesenkt heisst: unter der Komforttemperatur des Raumtyps. Die
# Begruendung gegen die ``t_vacant``-Kaskade steht im Modulkopf.
_KOMFORT_SQL = text(f"""
    WITH zeilen AS (
        SELECT time_bucket('1 day', sr.time, '{DEFAULT_HOTEL_TIMEZONE}') AS tag,
               sr.temperature,
               sr.setpoint,
               rt.default_t_occupied AS komfort_soll,
               EXISTS (
                   SELECT 1 FROM occupancy o
                   WHERE o.room_id = hz.room_id
                     AND o.is_active
                     AND o.cancelled_at IS NULL
                     AND sr.time >= o.check_in
                     AND sr.time < o.check_out
               ) AS belegt
        FROM sensor_reading sr
        JOIN device d ON d.id = sr.device_id
        JOIN heating_zone hz ON hz.id = d.heating_zone_id
        JOIN room r ON r.id = hz.room_id
        JOIN room_type rt ON rt.id = r.room_type_id
        WHERE sr.time >= :ab AND sr.time < :bis
          AND d.kind = 'thermostat'
          AND d.retired_at IS NULL
    )
    SELECT z.tag,
           count(*) FILTER (
               WHERE z.belegt AND z.temperature IS NOT NULL AND z.setpoint IS NOT NULL
           ) AS komfort_gesamt,
           count(*) FILTER (
               WHERE z.belegt AND z.temperature IS NOT NULL AND z.setpoint IS NOT NULL
                 AND z.temperature >= z.setpoint - :toleranz
           ) AS komfort_erfuellt,
           count(*) FILTER (
               WHERE NOT z.belegt AND z.setpoint IS NOT NULL
                 AND z.setpoint < z.komfort_soll
           ) AS absenk_messwerte
    FROM zeilen z
    GROUP BY z.tag
    ORDER BY z.tag
""")  # noqa: S608 — Zone aus der Modulkonstante


async def lies_haustage(session: AsyncSession, *, ab: datetime, bis: datetime) -> list[Haustag]:
    """Die Tageszeilen des Hauses zwischen ``ab`` (inklusiv) und ``bis``.

    Das Ende ist **nicht** Teil des Fensters, damit zwei aneinander
    stossende Fenster keinen Messwert doppelt zaehlen — dieselbe Grenze
    wie in ``services/wetter`` und ``scripts/funkqualitaet``.

    Vier Abfragen und ein Aufruf nach ``relais_verlauf``, danach in Python
    je Tag zusammengelegt. **Nicht** ein einziges SQL mit fuenf CTEs: die
    Teile haben verschiedene Koerner (Geraet, Zimmer, Messwert, Relais),
    und ein Join daraus ist die Art Abfrage, die bei der ersten Aenderung
    stillschweigend doppelt zaehlt.
    """
    settings = get_settings()
    zone = ZoneInfo(DEFAULT_HOTEL_TIMEZONE)
    takt_h = Decimal(settings.index_melde_intervall_min) / Decimal(60)

    innen = {
        _ortstag(zeile.tag, zone): zeile
        for zeile in (await session.execute(_INNEN_SQL, {"ab": ab, "bis": bis})).all()
    }
    belegung = {
        zeile.tag: zeile
        for zeile in (await session.execute(_BELEGUNG_SQL, {"ab": ab, "bis": bis})).all()
    }
    komfort = {
        _ortstag(zeile.tag, zone): zeile
        for zeile in (
            await session.execute(
                _KOMFORT_SQL,
                {"ab": ab, "bis": bis, "toleranz": settings.komfort_toleranz_k},
            )
        ).all()
    }
    panel = await _panel_kwh_je_tag(session, ab=ab, bis=bis)
    aussen = {
        tag.tag: tag
        for tag in await wetter.lies_aussentage(
            session,
            station_id=settings.wetter_station_id,
            strahlung_station_id=settings.wetter_strahlung_station_id,
            ab=ab,
            bis=bis,
        )
    }

    tage: list[Haustag] = []
    for tag in sorted(set(innen) | set(belegung) | set(komfort) | set(panel) | set(aussen)):
        i = innen.get(tag)
        b = belegung.get(tag)
        k = komfort.get(tag)
        gesamt = int(b.zimmer_gesamt or 0) if b else 0
        belegt = int(b.zimmer_belegt or 0) if b else 0
        ventil_summe = i.ventil_summe if i is not None else None
        komfort_gesamt = int(k.komfort_gesamt or 0) if k else 0
        tage.append(
            Haustag(
                tag=tag,
                innen_mittel_c=_q1(i.innen) if i is not None else None,
                aussen_mittel_c=aussen[tag].mittel_c if tag in aussen else None,
                zimmer_gesamt=gesamt,
                zimmer_belegt=belegt,
                belegungsquote_pct=(round(100 * belegt / gesamt) if gesamt else None),
                heizbedarf_index=(
                    (Decimal(int(ventil_summe)) * takt_h).quantize(Decimal("0.1"))
                    if ventil_summe is not None
                    else None
                ),
                ventil_mittel_pct=(
                    _q1(i.ventil) if i is not None and i.ventil is not None else None
                ),
                komfortquote_pct=(
                    round(100 * int(k.komfort_erfuellt or 0) / komfort_gesamt)
                    if k and komfort_gesamt
                    else None
                ),
                absenkstunden_h=(
                    (Decimal(int(k.absenk_messwerte or 0)) * takt_h).quantize(Decimal("0.1"))
                    if k
                    else None
                ),
                panel_kwh=panel.get(tag),
                messwerte=int(i.messungen or 0) if i is not None else 0,
            )
        )
    return tage


async def _panel_kwh_je_tag(
    session: AsyncSession, *, ab: datetime, bis: datetime
) -> dict[date, Decimal]:
    """Panel-Energie je Ortszeit-Tag, aus ``relais_verlauf`` summiert.

    Die Zonen werden einzeln abgerufen, weil ``relais_verlauf.bericht``
    je Zone rechnet — im Haus sind das zwei. Tage ohne Zaehleraussage
    fehlen im Ergebnis; ``dict.get`` gibt dafuer ``None``, und das heisst
    „der Zaehler sagt dazu nichts" statt „null verbraucht".
    """
    je_tag: dict[date, Decimal] = {}
    for zone, relais in await relais_verlauf.zonen_mit_relais(session):
        bericht = await relais_verlauf.bericht(session, zone, relais, ab=ab, bis=bis)
        for tageszeile in relais_verlauf.tage_aus_stunden(bericht.stunden, DEFAULT_HOTEL_TIMEZONE):
            if tageszeile.energie_wh is None:
                continue
            kwh = (Decimal(tageszeile.energie_wh) / Decimal(1000)).quantize(Decimal("0.01"))
            je_tag[tageszeile.tag] = je_tag.get(tageszeile.tag, Decimal("0.00")) + kwh
    return je_tag


# ---------------------------------------------------------------------------
# Heizgradtage und Energiesignatur
# ---------------------------------------------------------------------------


def heizgradtag(aussen_mittel_c: Decimal | None) -> Decimal | None:
    """HGT 20/12 eines Tages in Kelvintagen, oesterreichische Definition.

    ``None`` heisst „kein Wetter fuer diesen Tag"; ``0`` heisst „kein
    Heiztag". Die zwei zu verwechseln hiesse, eine Luecke in der
    Wetterreihe als milden Tag zu zaehlen — und die Energiesignatur
    bekaeme einen Punkt bei HGT 0, der dort nicht hingehoert.
    """
    if aussen_mittel_c is None:
        return None
    settings = get_settings()
    if aussen_mittel_c >= settings.heizgrenze_c:
        return Decimal("0.0")
    return (settings.raumtemperatur_norm_c - aussen_mittel_c).quantize(Decimal("0.1"))


@dataclass(frozen=True, slots=True)
class Signaturpunkt:
    """Ein Tag im Energiesignatur-Diagramm."""

    tag: date
    hgt: Decimal
    index: Decimal
    #: Was die Gerade fuer diesen HGT erwartet.
    erwartet: Decimal
    #: Abweichung in Prozent des erwarteten Werts, vorzeichenbehaftet.
    abweichung_pct: Decimal | None
    #: Ob der Tag die Schwelle ``signatur_ausreisser_pct`` **nach oben**
    #: ueberschreitet. Siehe Modulkopf.
    ausreisser: bool


@dataclass(frozen=True, slots=True)
class Energiesignatur:
    """Die Gerade ``index = achse + steigung x hgt`` und ihre Punkte."""

    #: Achsenabschnitt in ``INDEX_EINHEIT``.
    achse: Decimal
    #: Index je Kelvintag.
    steigung: Decimal
    punkte: list[Signaturpunkt]
    #: Zahl der Tage, die in die Gerade eingegangen sind.
    tage: int


def energiesignatur(tage: list[Haustag]) -> Energiesignatur | None:
    """Kleinste Quadrate ueber die Tage mit Wetter **und** Index.

    ``None``, wenn weniger als ``wetter_min_tage`` solche Tage vorliegen
    oder alle denselben HGT haben — durch Punkte auf einer Senkrechten
    laesst sich keine Gerade legen, und das Ergebnis waere eine Division
    durch null, nicht eine Signatur.

    Gerechnet wird in ``float``, und das ist hier richtig: eine
    Regression ist eine Schaetzung, kein Betrag. Gerundet wird erst das
    Ergebnis, und zwar als ``Decimal`` — ab da ist die Zahl eine Aussage.
    """
    settings = get_settings()
    paare = [
        (float(hgt), float(tag.heizbedarf_index), tag, hgt)
        for tag in tage
        if (hgt := heizgradtag(tag.aussen_mittel_c)) is not None
        and tag.heizbedarf_index is not None
    ]
    if len(paare) < settings.wetter_min_tage:
        logger.debug("energiesignatur: nur %d Tage mit Wetter und Index", len(paare))
        return None

    n = float(len(paare))
    summe_x = sum(x for x, _, _, _ in paare)
    summe_y = sum(y for _, y, _, _ in paare)
    summe_xx = sum(x * x for x, _, _, _ in paare)
    summe_xy = sum(x * y for x, y, _, _ in paare)
    nenner = n * summe_xx - summe_x * summe_x
    if nenner == 0:
        # Alle Tage mit demselben HGT. Kommt vor, wenn das Fenster nur
        # Nicht-Heiztage enthaelt (dann sind alle HGT null).
        return None
    steigung = (n * summe_xy - summe_x * summe_y) / nenner
    achse = (summe_y - steigung * summe_x) / n

    schwelle = settings.signatur_ausreisser_pct
    punkte: list[Signaturpunkt] = []
    for x, y, tag, hgt in paare:
        erwartet = achse + steigung * x
        abweichung = (
            (Decimal(str(100.0 * (y - erwartet) / erwartet))).quantize(Decimal("0.1"))
            if erwartet > 0
            else None
        )
        punkte.append(
            Signaturpunkt(
                tag=tag.tag,
                hgt=hgt,
                index=tag.heizbedarf_index or Decimal("0.0"),
                erwartet=Decimal(str(erwartet)).quantize(Decimal("0.1")),
                abweichung_pct=abweichung,
                ausreisser=abweichung is not None and abweichung > schwelle,
            )
        )
    return Energiesignatur(
        achse=Decimal(str(achse)).quantize(Decimal("0.1")),
        steigung=Decimal(str(steigung)).quantize(Decimal("0.01")),
        punkte=punkte,
        tage=len(paare),
    )


# ---------------------------------------------------------------------------
# Hilfen
# ---------------------------------------------------------------------------


def _ortstag(wert: datetime | date, zone: ZoneInfo) -> date:
    """Der Ortszeit-Tag einer ``time_bucket``-Marke.

    ``time_bucket`` mit Zone gibt die Ortszeit-Mitternacht als
    ``timestamptz``; ``.date()`` darauf ist im Winter der **Vortag**
    (derselbe Fall wie in ``services/wetter``, gemessen am 05.12.2026).
    Eine ``date`` aus einem ``::date``-Cast kommt dagegen schon als Tag
    und wird durchgereicht.
    """
    if isinstance(wert, datetime):
        return wert.astimezone(zone).date()
    return wert


# ---------------------------------------------------------------------------
# Heizbedarf ueber das ganze Fenster (08.12.2026)
# ---------------------------------------------------------------------------
#
# Die Oberflaeche zeigt eine **Hauptzahl** je Unterreiter, und die ist
# nicht das Mittel der Tageswerte: ein Mittel von Mitteln gewichtet jeden
# Tag gleich, auch einen mit halbem Funk. Gerechnet wird deshalb ueber das
# ganze Fenster in derselben Stufung wie der Tageswert — erst je
# Thermostat, dann je Zimmer, dann ueber die Zimmer.
#
# **Warum eine zweite Abfrage und nicht ein Nachrechnen in Python.** Die
# Stufung braucht die Summen je Geraet ueber das Fenster; die Tageszeilen
# haben sie schon zu Tagesmitteln verdichtet. Wer aus ihnen zurueckrechnet,
# braucht die Messwertzahl je Zimmer und Tag — also genau die Zeilen, die
# diese Abfrage liefert, nur in Python nachgebaut (Paragraph 5.53).

_HEIZBEDARF_SQL = text("""
    WITH geraet AS (
        SELECT d.id AS device_id,
               hz.room_id,
               sum(t.ventil_summe) AS ventil_summe,
               sum(t.ventil_messungen) AS ventil_messungen
        FROM tageswerte_geraet t
        JOIN device d ON d.id = t.device_id
        LEFT JOIN heating_zone hz ON hz.id = d.heating_zone_id
        WHERE t.tag >= :ab AND t.tag < :bis
          AND d.kind = 'thermostat'
          AND d.retired_at IS NULL
        GROUP BY 1, 2
    ), je_zimmer AS (
        SELECT room_id,
               sum(ventil_summe) / nullif(sum(ventil_messungen), 0) AS ventil
        FROM geraet
        WHERE room_id IS NOT NULL
        GROUP BY 1
    )
    SELECT (SELECT avg(ventil) FROM je_zimmer WHERE ventil IS NOT NULL) AS ventil,
           (SELECT count(*) FROM je_zimmer WHERE ventil IS NOT NULL) AS zimmer_mit_daten,
           (SELECT count(*) FROM geraet) AS thermostate,
           (SELECT coalesce(sum(ventil_summe), 0) FROM geraet) AS ventil_summe,
           (SELECT coalesce(sum(ventil_messungen), 0) FROM geraet) AS ventil_messungen
""")


@dataclass(frozen=True, slots=True)
class Heizbedarf:
    """Der Heizbedarf eines Fensters, in der Einheit der Oberflaeche."""

    von: date
    bis: date
    #: **Die Hauptzahl**: mittlere Ventiloeffnung in Prozent, zweistufig
    #: (siehe ``Haustag.ventil_mittel_pct``).
    ventil_mittel_pct: Decimal | None
    #: Die Rohzahl in ``INDEX_EINHEIT`` — ab 08.12.2026 nur noch fuer die
    #: CSV. Sie ist eine Summe ueber Geraete und Zeit und waechst daher mit
    #: der Zahl der Thermostate; als Zahl in einer Kachel hat sie keinen
    #: Bezug (der Betreiber sah 464177).
    ventilstunden_pct: Decimal | None
    zimmer_mit_daten: int
    thermostate: int
    ventil_messwerte: int
    #: ``ventil_messwerte * Takt``. Der Nenner der Hauptzahl, und die
    #: Bruecke zur Rohzahl: ``ventilstunden_pct / thermostatstunden`` ist
    #: das **flache** Mittel ueber alle Messwerte. Es steht hier, damit die
    #: Umrechnung nachvollziehbar ist, und nicht, weil die Oberflaeche es
    #: zeigt — die Hauptzahl ist die zweistufige.
    gemessene_thermostatstunden: Decimal


async def lies_heizbedarf(
    session: AsyncSession,
    *,
    ab: datetime,
    bis: datetime,
) -> Heizbedarf:
    """Der Heizbedarf eines Fensters. Ohne Zeilen: alles ``None`` bzw. 0."""
    settings = get_settings()
    takt_h = Decimal(settings.index_melde_intervall_min) / Decimal(60)
    zeile = (await session.execute(_HEIZBEDARF_SQL, {"ab": ab, "bis": bis})).one()
    messwerte = int(zeile.ventil_messungen or 0)
    summe = zeile.ventil_summe
    return Heizbedarf(
        von=ab.date(),
        bis=(bis - timedelta(days=1)).date(),
        ventil_mittel_pct=_q1(zeile.ventil),
        ventilstunden_pct=(
            (Decimal(int(summe)) * takt_h).quantize(Decimal("0.1")) if summe is not None else None
        ),
        zimmer_mit_daten=int(zeile.zimmer_mit_daten or 0),
        thermostate=int(zeile.thermostate or 0),
        ventil_messwerte=messwerte,
        gemessene_thermostatstunden=(Decimal(messwerte) * takt_h).quantize(Decimal("0.1")),
    )


def _q1(wert: Decimal | float | None) -> Decimal | None:
    """Eine Dezimalstelle, oder nichts."""
    if wert is None:
        return None
    return Decimal(str(wert)).quantize(Decimal("0.1"))

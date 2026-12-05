"""API des Reiters „Analyse" (05.12.2026).

    GET /api/v1/analyse/haus              -> HausanalyseRead
    GET /api/v1/analyse/haus.csv          -> text/csv
    GET /api/v1/analyse/wetter-energie    -> WetterEnergieRead
    GET /api/v1/analyse/vergleich         -> VergleichRead
    GET /api/v1/analyse/ventile           -> VentileRead

Read-only, ``require_user`` (Admin und Mitarbeiter) — die Tipps-Kachel
aus Spezifikation D ist admin-only, die Analyse selbst nicht: wer das
Haus betreut, darf sehen, wie es laeuft.

Das Fenster kommt als ``range``
-------------------------------

``7d``, ``30d`` und ``saison``. Die Grenzen werden auf **Ortszeit-
Mitternacht** gelegt, nicht auf „jetzt minus sieben Tage": eine
Tageszeile, die um 11:17 beginnt, beantwortet keine Frage, die jemand
gestellt hat (dieselbe Haltung wie ``relais_verlauf.Tag``). Der laufende
Tag ist **Teil** des Fensters und noch unvollstaendig — die Zahl der
Messwerte steht in jeder Zeile und sagt das.

``saison`` ist die laufende Heizsaison, beginnend am 1. September. Ein
Datum und keine Konfiguration, solange niemand eine zweite Saison
braucht (S6); der Wert steht als ``_SAISON_BEGINN_MONAT`` hier und nicht
verstreut im Code.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession

from heizung.auth.dependencies import require_user
from heizung.config import get_settings
from heizung.db import get_session
from heizung.models.user import User
from heizung.rules.constants import DEFAULT_HOTEL_TIMEZONE
from heizung.schemas.analyse import (
    EnergiesignaturRead,
    HausanalyseRead,
    HaustagRead,
    SignaturpunktRead,
    VentileRead,
    VentilzeileRead,
    VergleichRead,
    VergleichsgruppeRead,
    WetterEnergieRead,
    WetterstandRead,
    WettertagRead,
)
from heizung.services import geosphere, hausanalyse, ventile, vergleich, wetter

router = APIRouter(prefix="/analyse", tags=["analyse"])

#: Der 1. September. Die Heizsaison des Hauses beginnt vor der ersten
#: Anreise im Oktober, und der Kessel laeuft ab Mitte Oktober — ein
#: Fenster, das im September beginnt, enthaelt damit den Anlauf.
_SAISON_BEGINN_MONAT = 9

Bereich = Literal["7d", "30d", "saison"]
BereichQuery = Query(default="7d", alias="range")


def _fenster(bereich: Bereich) -> tuple[datetime, datetime]:
    """Fenstergrenzen auf Ortszeit-Mitternacht, Ende exklusiv.

    Das Ende ist Mitternacht des **folgenden** Tages, damit der laufende
    Tag vollstaendig im Fenster liegt. Dieselbe halboffene Grenze wie in
    ``services/wetter`` — zwei aneinander stossende Fenster zaehlen
    keinen Messwert doppelt.
    """
    zone = ZoneInfo(DEFAULT_HOTEL_TIMEZONE)
    heute = datetime.now(tz=UTC).astimezone(zone).date()
    if bereich == "saison":
        jahr = heute.year if heute.month >= _SAISON_BEGINN_MONAT else heute.year - 1
        von = date(jahr, _SAISON_BEGINN_MONAT, 1)
    else:
        von = heute - timedelta(days=7 if bereich == "7d" else 30)
    ab = datetime.combine(von, datetime.min.time(), tzinfo=zone)
    bis = datetime.combine(heute + timedelta(days=1), datetime.min.time(), tzinfo=zone)
    return ab, bis


@router.get(
    "/haus",
    response_model=HausanalyseRead,
    summary="Tageswerte des Hauses (Unterreiter Haus)",
)
async def lies_hausanalyse(
    bereich: Bereich = BereichQuery,
    _user: User = Depends(require_user),  # noqa: B008
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> HausanalyseRead:
    ab, bis = _fenster(bereich)
    tage = await hausanalyse.lies_haustage(session, ab=ab, bis=bis)
    return HausanalyseRead(
        bereich=bereich,
        von=ab.date(),
        bis=(bis - timedelta(days=1)).date(),
        index_einheit=hausanalyse.INDEX_EINHEIT,
        tage=[HaustagRead.model_validate(t) for t in tage],
    )


#: Semikolon, weil die Tabellenkalkulation im deutschen Gebietsschema das
#: Komma als Dezimaltrenner liest (Spezifikation B1, dieselbe Wahl wie in
#: ``api/v1/relays``).
_CSV_TRENNER = ";"


def _csv_zahl(wert: Decimal | int | None) -> str:
    """Zahl mit Dezimalkomma, ``None`` als leere Zelle.

    Leer und nicht 0: ein Tag ohne Messwert ist in der Tabelle dasselbe
    Nichts wie in der Ansicht. Eine 0 waere die Aussage „nichts
    geheizt", und die stimmt bei Funkausfall nicht.
    """
    if wert is None:
        return ""
    return str(wert).replace(".", ",")


@router.get(
    "/haus.csv",
    summary="Tageswerte des Hauses als CSV",
    response_class=Response,
    responses={200: {"content": {"text/csv": {}}, "description": "CSV mit Tageszeilen"}},
)
async def lies_hausanalyse_csv(
    bereich: Bereich = BereichQuery,
    _user: User = Depends(require_user),  # noqa: B008
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> Response:
    """Dieselben Zahlen als Datei zum Weitergeben.

    Die Tage tragen ihre Zone als eigene Spalte — ein Datum ohne seine
    Zone neben einem anderen ist die Falle aus Paragraph 5.79. Die
    Heizgradtage stehen mit dabei, obwohl sie im anderen Unterreiter
    gezeigt werden: wer die Datei in eine Tabellenkalkulation legt, will
    Index und HGT nebeneinander, und sie dort nachzurechnen hiesse, die
    Heizgrenze ein zweites Mal zu tippen.
    """
    ab, bis = _fenster(bereich)
    tage = await hausanalyse.lies_haustage(session, ab=ab, bis=bis)

    kopf = [
        "Tag (Ortszeit)",
        "Zeitzone",
        "Innen Mittel C",
        "Aussen Mittel C",
        "HGT 20/12 Kd",
        "Zimmer belegt",
        "Zimmer gesamt",
        "Belegungsquote %",
        f"Heizbedarf-Index ({hausanalyse.INDEX_EINHEIT})",
        "Komfortquote %",
        "Absenkstunden h",
        "Panel kWh",
        "Messwerte",
    ]
    zeilen = [_CSV_TRENNER.join(kopf)]
    for t in tage:
        zeilen.append(
            _CSV_TRENNER.join(
                [
                    t.tag.isoformat(),
                    DEFAULT_HOTEL_TIMEZONE,
                    _csv_zahl(t.innen_mittel_c),
                    _csv_zahl(t.aussen_mittel_c),
                    _csv_zahl(hausanalyse.heizgradtag(t.aussen_mittel_c)),
                    str(t.zimmer_belegt),
                    str(t.zimmer_gesamt),
                    _csv_zahl(t.belegungsquote_pct),
                    _csv_zahl(t.heizbedarf_index),
                    _csv_zahl(t.komfortquote_pct),
                    _csv_zahl(t.absenkstunden_h),
                    _csv_zahl(t.panel_kwh),
                    str(t.messwerte),
                ]
            )
        )

    # CRLF und ein BOM: diese Datei wird in Excel geoeffnet, und ohne BOM
    # liest Excel sie als Windows-1252 — aus „Aussen" wird dann
    # Kauderwelsch.
    inhalt = "﻿" + "\r\n".join(zeilen) + "\r\n"
    name = f"analyse-haus-{bereich}.csv"
    return Response(
        content=inhalt.encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


@router.get(
    "/wetter-energie",
    response_model=WetterEnergieRead,
    summary="Wetterverlauf, Heizgradtage und Energiesignatur",
)
async def lies_wetter_energie(
    bereich: Bereich = BereichQuery,
    _user: User = Depends(require_user),  # noqa: B008
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> WetterEnergieRead:
    """Zwei Reihen und eine Gerade.

    Der **Stand** steht immer in der Antwort, auch wenn die Signatur
    fehlt: „sammelt Daten, 3 von 14 Tagen" ist eine Auskunft, ein leeres
    Diagramm ohne Erklaerung nicht (Paragraph 5.76 — die Wirkung ist hier
    sichtbar, nicht der Task-Status).
    """
    settings = get_settings()
    ab, bis = _fenster(bereich)
    stand = await wetter.lies_stand(session, settings.wetter_station_id)
    aussentage = await wetter.lies_aussentage(
        session,
        station_id=settings.wetter_station_id,
        strahlung_station_id=settings.wetter_strahlung_station_id,
        ab=ab,
        bis=bis,
    )
    haustage = await hausanalyse.lies_haustage(session, ab=ab, bis=bis)
    signatur = hausanalyse.energiesignatur(haustage)

    return WetterEnergieRead(
        bereich=bereich,
        von=ab.date(),
        bis=(bis - timedelta(days=1)).date(),
        index_einheit=hausanalyse.INDEX_EINHEIT,
        quelle=geosphere.QUELLENANGABE,
        stand=WetterstandRead(
            station_id=settings.wetter_station_id,
            strahlung_station_id=settings.wetter_strahlung_station_id,
            tage=stand.tage,
            min_tage=settings.wetter_min_tage,
            reicht=stand.reicht(settings.wetter_min_tage),
            erste=stand.erste,
            letzte=stand.letzte,
            messwerte=stand.messwerte,
        ),
        wetter=[
            WettertagRead(
                tag=t.tag,
                mittel_c=t.mittel_c,
                min_c=t.min_c,
                max_c=t.max_c,
                sonne_h=t.sonne_h,
                strahlung_mittel_wm2=t.strahlung_mittel_wm2,
                hgt_kd=hausanalyse.heizgradtag(t.mittel_c),
                messwerte=t.messwerte,
            )
            for t in aussentage
        ],
        signatur=(
            EnergiesignaturRead(
                achse=signatur.achse,
                steigung=signatur.steigung,
                tage=signatur.tage,
                punkte=[SignaturpunktRead.model_validate(p) for p in signatur.punkte],
            )
            if signatur is not None
            else None
        ),
    )


@router.get(
    "/vergleich",
    response_model=VergleichRead,
    summary="Vergleich nach Etage, Himmelsrichtung oder Raumtyp",
)
async def lies_vergleich_api(
    gruppierung: vergleich.Gruppierung = Query(default=vergleich.Gruppierung.ETAGE),  # noqa: B008
    bereich: Bereich = BereichQuery,
    _user: User = Depends(require_user),  # noqa: B008
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> VergleichRead:
    """Gruppen unter **gleichen Bedingungen**.

    Der Vorbehalt steht als Satz in der Antwort (``bedingung``) und nicht
    in der Oberflaeche: er gehoert zur Zahl, und eine getippte Fussnote
    laeuft von ihr weg, sobald sich die Bedingung aendert.
    """
    ab, bis = _fenster(bereich)
    gruppen = await vergleich.lies_vergleich(session, gruppierung=gruppierung, ab=ab, bis=bis)
    return VergleichRead(
        bereich=bereich,
        von=ab.date(),
        bis=(bis - timedelta(days=1)).date(),
        gruppierung=gruppierung.value,
        index_einheit=hausanalyse.INDEX_EINHEIT,
        bedingung=(
            "Nur Messwerte aus belegten Zimmern, alle Gruppen im selben Zeitraum "
            "und damit beim selben Wetter. Heizbedarf je Zimmer mit Daten."
        ),
        gruppen=[VergleichsgruppeRead.model_validate(g) for g in gruppen],
    )


@router.get(
    "/ventile",
    response_model=VentileRead,
    summary="Ventil-Listen: am Limit und zu warm ohne Heizen",
)
async def lies_ventile_api(
    bereich: Bereich = BereichQuery,
    _user: User = Depends(require_user),  # noqa: B008
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> VentileRead:
    """Zwei Listen aus **einer** Abfrage.

    Die Schwellen gehen mit in die Antwort: die Oberflaeche beschriftet
    damit ihre Spalten („>= 90 % offen") statt die Zahlen zu tippen. Eine
    getippte Schwelle ist nach dem ersten Nachjustieren falsch, und zwar
    genau dort, wo sie erklaeren soll (Paragraph 5.77).
    """
    settings = get_settings()
    ab, bis = _fenster(bereich)
    zeilen = await ventile.lies_ventile(session, ab=ab, bis=bis)
    schwelle = settings.ventil_anteil_pct
    return VentileRead(
        bereich=bereich,
        von=ab.date(),
        bis=(bis - timedelta(days=1)).date(),
        schwelle_anteil_pct=schwelle,
        schwelle_soll_pct=settings.ventil_soll_anteil_pct,
        limit_pct=settings.ventil_limit_pct,
        zu_pct=settings.ventil_zu_pct,
        zu_warm_delta_k=settings.zu_warm_delta_k,
        am_limit=[
            VentilzeileRead.model_validate(z)
            for z in ventile.am_limit(zeilen, schwelle_pct=schwelle)
        ],
        zu_warm=[
            VentilzeileRead.model_validate(z)
            for z in ventile.zu_warm(zeilen, schwelle_pct=schwelle)
        ],
        zu_warm_ursachen=list(ventile.ZU_WARM_URSACHEN),
    )

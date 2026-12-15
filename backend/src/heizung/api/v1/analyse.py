"""API des Reiters „Analyse" (05.12.2026).

    GET /api/v1/analyse/haus              -> HausanalyseRead
    GET /api/v1/analyse/haus.csv          -> text/csv
    GET /api/v1/analyse/wetter-energie    -> WetterEnergieRead
    GET /api/v1/analyse/vergleich         -> VergleichRead
    GET /api/v1/analyse/ventile           -> VentileRead
    GET /api/v1/analyse/auffaelligkeiten  -> AuffaelligkeitenRead
    POST /api/v1/analyse/auffaelligkeiten/wegklicken
    POST /api/v1/analyse/auffaelligkeiten/zurueckholen
    GET /api/v1/analyse/tipps             -> TippsRead (admin)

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

import asyncio
import logging
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from heizung.auffaelligkeiten import basis, dienst, schnappschuss
from heizung.auth.dependencies import require_admin, require_user
from heizung.config import get_settings
from heizung.db import get_session
from heizung.models.user import User
from heizung.rules.constants import DEFAULT_HOTEL_TIMEZONE
from heizung.schemas.analyse import (
    AuffaelligkeitenAntwortRead,
    AuffaelligkeitenRead,
    AuffaelligkeitRead,
    BetroffenRead,
    EnergiesignaturRead,
    HausanalyseRead,
    HaustagRead,
    HeizbedarfRead,
    PostenRead,
    SignaturpunktRead,
    TippRead,
    TippsRead,
    VentileRead,
    VentilzeileRead,
    VergleichRead,
    VergleichsgruppeRead,
    VorschlagRead,
    WartendeRegelRead,
    WegklickenRequest,
    WetterEnergieRead,
    WetterstandRead,
    WettertagRead,
)
from heizung.services import (
    geosphere,
    hausanalyse,
    ventile,
    ventilwerte,
    vergleich,
    wetter,
)

logger = logging.getLogger(__name__)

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


def _vorfenster(ab: datetime, bis: datetime) -> tuple[datetime, datetime]:
    """Der Vorzeitraum **gleicher Laenge**, unmittelbar vor ``ab``.

    Gleiche Laenge und nicht „der Vormonat": nur so ist die Veraenderung
    eine Aussage. Ein 7-Tage-Fenster wird mit den sieben Tagen davor
    verglichen, die laufende Saison mit genauso vielen Tagen vor ihrem
    Beginn — das reicht dann in die alte Saison zurueck, und das ist
    gewollt: verglichen wird Wetter mit Wetter, nicht Kalender mit
    Kalender.
    """
    laenge = bis - ab
    return ab - laenge, ab


async def _heizbedarf(
    session: AsyncSession,
    *,
    ab: datetime,
    bis: datetime,
    einordnung_moeglich: bool,
) -> HeizbedarfRead:
    """Die Hauptzahl eines Unterreiters samt Vergleich zum Vorzeitraum.

    Zwei Abfragen und nicht eine mit ``union``: die zweite ist dieselbe
    Abfrage auf anderen Grenzen, und ein ``union`` haette die Zuordnung
    „welche Zeile ist welches Fenster" in die Abfrage verlegt, wo sie
    niemand mehr sieht.

    **Was hier nicht gerechnet wird.** Die Richtung (weniger ist gut) und
    die Farbe stehen nicht in der Antwort. Weniger Ventiloeffnung ist
    nicht immer besser — bei Funkausfall ist sie auch kleiner. Die
    Oberflaeche faerbt deshalb gruen fuer weniger und **grau** fuer mehr,
    nie rot: die Zahl ist eine Beobachtung, kein Urteil.
    """
    jetzt = await hausanalyse.lies_heizbedarf(session, ab=ab, bis=bis)
    ab_v, bis_v = _vorfenster(ab, bis)
    vorher = await hausanalyse.lies_heizbedarf(session, ab=ab_v, bis=bis_v)

    a, b = jetzt.ventil_mittel_pct, vorher.ventil_mittel_pct
    # Kein Wert, kein Vergleich — und durch Null wird nicht geteilt. Ein
    # Vorzeitraum mit 0,0 % kommt bei Funkausfall vor, und „unendlich
    # mehr" ist keine Aussage, die jemand lesen will.
    if a is None or b is None or b == 0:
        rel: Decimal | None = None
        punkte: Decimal | None = None
    else:
        rel = ((a - b) / b * Decimal(100)).quantize(Decimal("0.1"))
        punkte = (a - b).quantize(Decimal("0.1"))

    return HeizbedarfRead(
        von=jetzt.von,
        bis=jetzt.bis,
        ventil_mittel_pct=a,
        ventil_mittel_pct_vorher=b,
        von_vorher=vorher.von,
        bis_vorher=vorher.bis,
        veraenderung_pct=rel,
        veraenderung_pct_punkte=punkte,
        volllast_h_je_zimmer_tag=(
            (a / Decimal(100) * Decimal(24)).quantize(Decimal("0.1")) if a is not None else None
        ),
        ventilstunden_pct=jetzt.ventilstunden_pct,
        zimmer_mit_daten=jetzt.zimmer_mit_daten,
        thermostate=jetzt.thermostate,
        ventil_messwerte=jetzt.ventil_messwerte,
        gemessene_thermostatstunden=jetzt.gemessene_thermostatstunden,
        einordnung_moeglich=einordnung_moeglich,
    )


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
        heizbedarf=await _heizbedarf(
            session,
            ab=ab,
            bis=bis,
            # Dieselbe Bedingung wie im Unterreiter „Wetter und Energie":
            # ohne Gerade gibt es kein „normal fuer diese Kaelte", und die
            # Kachel darf dann keinen Zusatz zeigen.
            einordnung_moeglich=hausanalyse.energiesignatur(tage) is not None,
        ),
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
        # Die Hauptzahl zuerst, die Rohzahl daneben: in der Oberflaeche
        # steht seit dem 08.12.2026 nur noch die Hauptzahl, in der Datei
        # bleiben beide — wer nachrechnet, braucht die Rohzahl.
        "Ventiloeffnung Mittel %",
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
                    _csv_zahl(t.ventil_mittel_pct),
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
        heizbedarf=await _heizbedarf(
            session, ab=ab, bis=bis, einordnung_moeglich=signatur is not None
        ),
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
        # Eine zweite, kleine Abfrage und keine Spalte in der ersten:
        # ``lies_ventile`` gruppiert ueber Geraete **mit** gueltigen
        # Werten und kann die ohne gar nicht sehen — sie fallen in ihrer
        # ``WHERE``-Klausel heraus. Ein ``count`` in derselben Abfrage
        # muesste den Filter also wieder aufmachen und am Ende doppelt
        # gruppieren.
        geraete_ohne_ventilwerte=await ventilwerte.zaehle_ohne_gueltige_ventilwerte(
            session, ab=ab, bis=bis
        ),
    )


# ---------------------------------------------------------------------------
# Unterreiter „Auffaelligkeiten" (Spezifikation C)
# ---------------------------------------------------------------------------
#
# **Kein ``range``.** Das Fenster der Auffaelligkeiten steht in der
# Konfiguration (``auffaellig_fenster_tage``, Vorgabe 7) und ist Teil
# ihrer Aussage: „mindestens vier von sieben Tagen" heisst nichts mehr,
# wenn der Betrachter das Fenster auf dreissig Tage zieht. Ein
# Umschalter waere ein Regelwerk, dessen Schwellen sich mit der Ansicht
# aendern — und die Oberflaeche nennt das Fenster deshalb ausdruecklich.


@router.get(
    "/auffaelligkeiten",
    response_model=AuffaelligkeitenAntwortRead,
    summary="Auffaelligkeiten der letzten Tage (Unterreiter 5)",
)
async def lies_auffaelligkeiten_api(
    weggeklickte: bool = Query(default=False, description="Weggeklickte mit anzeigen"),
    _user: User = Depends(require_user),  # noqa: B008
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> AuffaelligkeitenAntwortRead:
    """Den Schnappschuss lesen und den Wegklick-Zustand darauflegen.

    **Hier wird nicht gerechnet, und das ist der Punkt.** Bis zum
    09.12.2026 lief an dieser Stelle ``dienst.lies_auffaelligkeiten``:
    zwanzig Abfragen ueber bis zu 90 Tage, gemessen 19,3 Sekunden — und
    der Browser bricht nach 15 ab. Der Unterreiter war damit nicht
    langsam, sondern unerreichbar, ohne eine einzige Zeile im Protokoll
    (uvicorn schreibt seine Zugriffszeile erst beim Senden der Antwort).

    Gerechnet wird seither alle dreissig Minuten im Hintergrund
    (``tasks/auffaelligkeiten_tasks``). Hier werden zwei Zeilen gelesen:
    der Stand und die Wegklicks. Deshalb wirkt ein Wegklicken **sofort**,
    obwohl die Zahlen bis zu eine halbe Stunde alt sind.

    **Der Aufruf committet nicht mehr**, denn er schreibt nicht mehr: das
    Aufraeumen beendeter Wegklick-Zeilen macht der Hintergrund-Auftrag
    (``dienst.vergessene_wegklicks``). Ein Lesevorgang, der schreibt, war
    eine Abwaegung, solange er ohnehin rechnete.

    **Die Zeitgrenze ist ein Netz**, kein Rechenbudget: sie fasst den
    Fall, in dem **dieses Lesen** haengt — eine gesperrte Tabelle, eine
    Verbindung, die nicht antwortet. Zwoelf Sekunden, also vor dem
    Browser: so sieht der Betreiber „dauert zu lange" mit einem Knopf
    „Wiederholen" und nicht ein leeres Feld.
    """
    settings = get_settings()
    try:
        async with asyncio.timeout(settings.auffaellig_antwort_grenze_s):
            gelesen = await schnappschuss.lies_stand(session)
            wegklicks = await dienst.weggeklickte(session)
    except TimeoutError:
        logger.warning(
            "auffaelligkeiten: Lesen hat %d s nicht gereicht",
            settings.auffaellig_antwort_grenze_s,
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                f"Die Auffaelligkeiten liessen sich nicht in "
                f"{settings.auffaellig_antwort_grenze_s} Sekunden lesen. "
                "Bitte erneut versuchen."
            ),
        ) from None

    if gelesen is None:
        # Noch kein Stand: erster Start, frisch migriert, oder eine Zeile
        # aus einem anderen Programmstand. Kein Fehler und keine leere
        # Liste — ein Zustand, der sich in hoechstens einer halben Stunde
        # von selbst erledigt.
        return AuffaelligkeitenAntwortRead(stand=None)

    rohstand, berechnet_am = gelesen
    ergebnis = dienst.mit_wegklick(
        rohstand, wegklicks, mit_weggeklickten=weggeklickte, settings=settings
    )
    return AuffaelligkeitenAntwortRead(
        stand=AuffaelligkeitenRead(
            berechnet_am=berechnet_am,
            von=ergebnis.ab.date(),
            bis=ergebnis.bis.date(),
            fenster_tage=settings.auffaellig_fenster_tage,
            zimmer_gesamt=ergebnis.zimmer_gesamt,
            min_zimmer=settings.auffaellig_min_zimmer,
            min_anteil_pct=settings.auffaellig_min_anteil_pct,
            auffaelligkeiten=[_als_read(f) for f in ergebnis.faelle],
            wartend=[WartendeRegelRead.model_validate(w) for w in ergebnis.wartend],
            weggeklickt_gesamt=len([f for f in ergebnis.faelle if f.weggeklickt]),
            steuerung_aktiv_ab=settings.steuerung_aktiv_ab,
            daten_vor_steuerung=ergebnis.ab.date() < settings.steuerung_aktiv_ab,
        )
    )


@router.post(
    "/auffaelligkeiten/wegklicken",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Eine Auffaelligkeit wegklicken",
)
async def wegklicken_api(
    anfrage: WegklickenRequest,
    request: Request,
    user: User = Depends(require_user),  # noqa: B008
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> Response:
    """Wegklicken samt Zahlenstand (Audit in ``business_audit``).

    ``require_user`` und nicht ``require_admin``: wer das Haus betreut,
    darf eine Zeile als gesehen markieren. Die **Einstellung** aendert
    das nicht — der Vorschlag bleibt ein Vorschlag, und die Kachel
    aendert ohnehin nichts (Spezifikation D).
    """
    await dienst.wegklicken(
        session,
        regel=anfrage.regel,
        schluessel=anfrage.schluessel,
        zimmer=anfrage.zimmer,
        anteil_pct=anfrage.anteil_pct,
        user_id=user.id,
        request_ip=request.client.host if request.client else None,
    )
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/auffaelligkeiten/zurueckholen",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Ein Wegklicken zuruecknehmen",
)
async def zurueckholen_api(
    anfrage: WegklickenRequest,
    request: Request,
    user: User = Depends(require_user),  # noqa: B008
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> Response:
    """Die Gegenrichtung zum Wegklicken.

    Nicht in der Spezifikation und deshalb begruendet: sie verlangt einen
    Filter, der weggeklickte Faelle zeigt. Ohne Rueckweg waere das eine
    Sackgasse — wer versehentlich klickt, muesste warten, bis sich die
    Zahl um die Haelfte aendert (``dienst.zuruecknehmen``).

    **Kein 404**, wenn es kein Wegklicken gab: das Ziel ist erreicht —
    der Fall ist sichtbar. Ein Fehler waere hier nur laestig.
    """
    await dienst.zuruecknehmen(
        session,
        regel=anfrage.regel,
        schluessel=anfrage.schluessel,
        user_id=user.id,
        request_ip=request.client.host if request.client else None,
    )
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/tipps",
    response_model=TippsRead,
    summary="Tipps-Kachel des Dashboards (Spezifikation D)",
)
async def lies_tipps_api(
    _user: User = Depends(require_admin),  # noqa: B008
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> TippsRead:
    """Hoechstens drei Tipps — **admin-only**.

    Ein Tipp ist ein Vorschlag, eine Einstellung des Hauses zu aendern.
    Das ist eine Entscheidung des Betreibers; ein Mitarbeiter, der sie
    auf dem Dashboard liest, liest einen Auftrag, den er nicht geben
    kann. Die Liste im Reiter Analyse sieht er weiterhin.
    """
    settings = get_settings()
    # Derselbe Schnappschuss wie der Unterreiter, dieselbe Zeitgrenze.
    # Die Kachel steht auf dem Dashboard, also auf der ersten Seite nach
    # der Anmeldung — 19 Sekunden Rechnen waren hier noch teurer als im
    # Reiter Analyse, den jemand bewusst oeffnet.
    try:
        async with asyncio.timeout(settings.auffaellig_antwort_grenze_s):
            gelesen = await schnappschuss.lies_stand(session)
            wegklicks = await dienst.weggeklickte(session)
    except TimeoutError:
        logger.warning("tipps: Lesen hat %d s nicht gereicht", settings.auffaellig_antwort_grenze_s)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Die Tipps liessen sich nicht laden. Bitte erneut versuchen.",
        ) from None

    if gelesen is None:
        # Keine Tipps, weil noch nicht gerechnet — und die Kachel sagt
        # das. „Keine Tipps" hiesse „es gibt nichts zu verbessern".
        return TippsRead(
            tipps=[],
            hoechstzahl=settings.tipps_max,
            min_tage_folge=settings.tipps_min_tage_folge,
            berechnet_am=None,
        )
    rohstand, berechnet_am = gelesen
    ergebnis = dienst.mit_wegklick(rohstand, wegklicks, settings=settings)
    return TippsRead(
        tipps=[
            TippRead(
                regel=f.befund.regel,
                schluessel=f.befund.schluessel,
                nummer=f.nummer,
                titel=f.befund.titel,
                befund=f.befund.befund,
                vorschlag=_vorschlag_read(f.befund.vorschlag),
                kategorie=f.befund.kategorie.value,
                zimmer=f.befund.zimmer,
                anteil_pct=f.befund.anteil_pct,
                tage_in_folge=f.befund.tage_in_folge,
            )
            for f in dienst.tipps(ergebnis, settings=settings)
        ],
        hoechstzahl=settings.tipps_max,
        min_tage_folge=settings.tipps_min_tage_folge,
        berechnet_am=berechnet_am,
    )


def _vorschlag_read(vorschlag: basis.Vorschlag) -> VorschlagRead:
    """Ein Vorschlag als Antwortfeld.

    ``ziel_art`` wird ausdruecklich auf ``.value`` gelegt und nicht ueber
    ``model_validate`` durchgereicht. ``ZielArt`` ist eine ``StrEnum``,
    das ginge also auch stillschweigend durch — und genau das ist der
    Grund: wer das Feld spaeter auf eine gewoehnliche ``Enum`` umstellt,
    bekaeme dann einen Antworttext wie ``ZielArt.ZIMMER`` und erst in der
    Oberflaeche einen Knopf, der nirgends hinfuehrt. Hier steht, was
    hinausgeht.
    """
    return VorschlagRead(
        text=vorschlag.text,
        ziel=vorschlag.ziel,
        alt=vorschlag.alt,
        neu=vorschlag.neu,
        ziel_art=None if vorschlag.ziel_art is None else vorschlag.ziel_art.value,
        ziel_id=vorschlag.ziel_id,
    )


def _als_read(fall: dienst.Fall) -> AuffaelligkeitRead:
    """Ein Fall als Antwortzeile.

    Von Hand und nicht ueber ``model_validate``: der Fall ist zwei
    Schichten tief (``Fall`` haelt ``Befund``), und ein verschachtelter
    Schema-Baum waere eine zweite Form derselben Daten.
    """
    b = fall.befund
    return AuffaelligkeitRead(
        regel=b.regel,
        schluessel=b.schluessel,
        nummer=fall.nummer,
        titel=b.titel,
        befund=b.befund,
        vorschlag=_vorschlag_read(b.vorschlag),
        kategorie=b.kategorie.value,
        umfang=b.umfang.value,
        zimmer=b.zimmer,
        zimmer_gesamt=b.zimmer_gesamt,
        anteil_pct=b.anteil_pct,
        tage_in_folge=b.tage_in_folge,
        betroffene=[BetroffenRead(text=e.text, room_id=e.room_id) for e in fall.betroffene],
        posten=[
            PostenRead(text=p.text, room_id=p.room_id, zahlen=dict(p.zahlen)) for p in b.posten
        ],
        zahlen=dict(b.zahlen),
        weggeklickt=fall.weggeklickt,
        weggeklickt_am=fall.weggeklickt_am,
        wieder_seit=fall.wieder_seit,
        tipp_faehig=fall.tipp_faehig,
    )

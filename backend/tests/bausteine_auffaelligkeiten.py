"""Bausteine fuer die Regel-Tests: eine ``Datenlage`` im Arbeitsspeicher.

Die zwanzig Regeln sind reine Funktionen ueber die ``Datenlage``
(``auffaelligkeiten/basis``, Modulkopf). Ihr Test braucht deshalb **keine**
Datenbank — aber er braucht eine Datenlage, und die hat siebzehn Felder.
Sie in jedem Test von Hand zu bauen waere siebzehn Zeilen Rauschen vor
jeder Aussage, und der Blick auf das eine Feld, um das es geht, waere
verdeckt.

Darum diese Bausteine. Jede Funktion hier hat Vorgaben, die **nichts
ausloesen**: ein Zimmer ohne Stunden, eine Stunde ohne Messwert, ein
Fenster ohne Drehung. Ein Test setzt genau das, was seine Regel ausloesen
soll, und was er nicht setzt, kann ihn nicht gruen machen.

**Die Zeiten sind feste Werte** und nicht ``datetime.now()``. Das Fenster
(``AB`` bis ``BIS``) liegt im Dezember 2026, Ortszeit Wien ist dort
UTC+1. Beides ist Absicht: §5.59 in beide Richtungen gelesen — keine
zweite Zeitquelle, und die Regeln rechnen in Ortszeit (§5.65), was nur
auffaellt, wenn Ortszeit und UTC sich unterscheiden.

**Echte Daten, nicht erfundene Formen.** Die Bausteine bauen genau die
Datenklassen, die ``lade_datenlage`` aus der Datenbank fuellt — dieselben
Felder, dieselben Typen, dieselben ``None``-Faelle. Dass das Laden selbst
funktioniert, prueft ``test_auffaelligkeiten_dienst`` gegen Postgres.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from heizung.auffaelligkeiten.datenlage import (
    Aufenthalt,
    Datenlage,
    Gastdrehung,
    Geraetestunde,
    Zimmer,
    Zimmerstunde,
)
from heizung.models.enums import Orientation
from heizung.services import hausanalyse, relais_verlauf, uebersteuerungen, wetter
from heizung.services import ventile as ventile_dienst
from heizung.services.battery_health import BatteryVerdict

TZ = ZoneInfo("Europe/Vienna")

#: Rechter Rand des Fensters (Freitag, 05.12.2026, 13:00 Ortszeit).
BIS = datetime(2026, 12, 5, 12, 0, tzinfo=UTC)
#: Linker Rand — sieben Tage, wie ``auffaellig_fenster_tage``.
AB = BIS - timedelta(days=7)

CHECKIN = time(14, 0)
CHECKOUT = time(11, 0)


def wann(tag_offset: int, stunde_ort: int, minute: int = 0) -> datetime:
    """Ein Zeitpunkt im Fenster, angegeben in **Ortszeit**.

    ``tag_offset`` zaehlt Ortszeit-Tage ab dem Tag des Fensteranfangs.
    Mit 1 bis 6 liegt der ganze Tag im Fenster; 0 und 7 sind die
    angeschnittenen Raender.
    """
    tag = (AB.astimezone(TZ) + timedelta(days=tag_offset)).date()
    return datetime.combine(tag, time(stunde_ort, minute), tzinfo=TZ).astimezone(UTC)


def ortstag(tag_offset: int) -> date:
    return (AB.astimezone(TZ) + timedelta(days=tag_offset)).date()


# ---------------------------------------------------------------------------
# Zimmer, Stunden, Aufenthalte
# ---------------------------------------------------------------------------


def zimmer(
    room_id: int,
    *,
    nummer: str | None = None,
    etage: int | None = 1,
    richtung: Orientation | None = None,
    raumtyp_id: int | None = 1,
    raumtyp: str = "Doppelzimmer",
    soll_belegt: str | None = "22.0",
    soll_frei: str | None = "18.0",
    nacht: tuple[time, time] = (time(22, 0), time(6, 0)),
    hat_tagesplan: bool = False,
    thermostate: int = 1,
    buchbar: bool = True,
) -> Zimmer:
    return Zimmer(
        room_id=room_id,
        nummer=nummer if nummer is not None else str(100 + room_id),
        etage=etage,
        richtung=richtung,
        raumtyp_id=raumtyp_id,
        raumtyp=raumtyp,
        soll_belegt_c=None if soll_belegt is None else Decimal(soll_belegt),
        soll_frei_c=None if soll_frei is None else Decimal(soll_frei),
        nacht_von=nacht[0],
        nacht_bis=nacht[1],
        hat_tagesplan=hat_tagesplan,
        thermostate=thermostate,
        # Vorgabe ``True``: die meisten Raeume sind Zimmer. Ein
        # Allgemeinbereich ist der Sonderfall und wird im Test gesagt —
        # ``buchbar=False`` ist dann die eine Zeile, um die es geht.
        buchbar=buchbar,
    )


def stunde(
    room_id: int,
    zeitpunkt: datetime,
    *,
    ist: str | None = None,
    soll: str | None = None,
    ventil: int | None = None,
    messwerte: int = 6,
    belegt: int = 0,
) -> Zimmerstunde:
    """Eine Stundenzeile, wie ``time_bucket`` sie liefert.

    ``belegt`` ist die Zahl der Messwerte aus belegter Zeit — nicht ein
    Schalter. So steht es in der Datenbank, und die halb belegte
    Anreisestunde ist der Fall, um den es dabei geht.
    """
    return Zimmerstunde(
        room_id=room_id,
        stunde=zeitpunkt,
        ort=zeitpunkt.astimezone(TZ),
        messwerte=messwerte,
        messwerte_belegt=belegt,
        ist_c=None if ist is None else Decimal(ist),
        soll_c=None if soll is None else Decimal(soll),
        ventil_pct=ventil,
    )


def stundenreihe(
    room_id: int,
    start: datetime,
    anzahl: int,
    *,
    ist: str | None = None,
    ist_schritt: str = "0",
    soll: str | None = None,
    ventil: int | None = None,
    messwerte: int = 6,
    belegt: int = 0,
) -> list[Zimmerstunde]:
    """``anzahl`` aufeinanderfolgende Stunden ab ``start``.

    ``ist_schritt`` addiert sich je Stunde auf das Ist — ein negativer
    Wert ist eine auskuehlende Reihe. Ohne Schritt bleibt das Ist gleich.
    """
    reihe: list[Zimmerstunde] = []
    wert = None if ist is None else Decimal(ist)
    schritt = Decimal(ist_schritt)
    for i in range(anzahl):
        reihe.append(
            stunde(
                room_id,
                start + timedelta(hours=i),
                ist=None if wert is None else str(wert),
                soll=soll,
                ventil=ventil,
                messwerte=messwerte,
                belegt=belegt,
            )
        )
        if wert is not None:
            wert += schritt
    return reihe


def geraetestunde(
    device_id: int,
    room_id: int,
    zeitpunkt: datetime,
    *,
    ventil: int | None,
    messwerte: int = 6,
    zone_id: int | None = None,
    soll: str | None = "22.0",
) -> Geraetestunde:
    """Eine Stunde eines Geraets.

    ``zone_id`` ohne Angabe ist die ``room_id``: ein Zimmer, eine Zone —
    der haeufige Fall. Regel 17 vergleicht nur innerhalb **einer** Zone,
    und ein Test, der zwei Zonen braucht (Suite mit Bad), sagt es.

    ``soll`` ist der Sollwert, den das Geraet in dieser Stunde gemeldet
    hat. Vorgabe fuer alle Geraete derselbe — Regel 17 vergleicht nur
    Stunden mit gleichem Soll, und zwei verschiedene Werte sind der
    Sonderfall, den ein Test nennt.
    """
    return Geraetestunde(
        device_id=device_id,
        room_id=room_id,
        zone_id=room_id if zone_id is None else zone_id,
        stunde=zeitpunkt,
        messwerte=messwerte,
        ventil_pct=ventil,
        soll_c=None if soll is None else Decimal(soll),
    )


def aufenthalt(
    room_id: int, ankunft: datetime, abreise: datetime, *, nummer: int = 0
) -> Aufenthalt:
    """Ein Aufenthalt. ``nummer`` ist die ``id`` — sie unterscheidet die Gaeste."""
    return Aufenthalt(id=nummer, room_id=room_id, ankunft=ankunft, abreise=abreise)


def drehung(
    room_id: int,
    zeitpunkt: datetime,
    *,
    neu: str,
    damals: str | None = "22.0",
    nacht: bool | None = False,
    aussen: str | None = None,
) -> Gastdrehung:
    """Eine Gast-Drehung, schon eingeordnet (wie ``_gastdrehung`` es tut).

    ``nacht=None`` ist der Zimmer-mit-Tagesplan-Fall: die Drehung zaehlt
    in keiner Tageszeit.
    """
    return Gastdrehung(
        drehung=uebersteuerungen.Drehung(
            room_id=room_id,
            zeitpunkt=zeitpunkt,
            soll_neu=Decimal(neu),
            soll_damals=None if damals is None else Decimal(damals),
        ),
        nacht=nacht,
        tag=zeitpunkt.astimezone(TZ).date(),
        aussen_c=None if aussen is None else Decimal(aussen),
    )


# ---------------------------------------------------------------------------
# Ventile, Batterien, Relais, Wetter, Signatur
# ---------------------------------------------------------------------------


def ventilzeile(
    device_id: int,
    room_id: int,
    *,
    zimmer_nummer: str | None = None,
    anteil_limit_pct: int | None = None,
    anteil_zu_warm_pct: int | None = None,
    soll_anteil_am_limit_pct: int | None = None,
    soll_erreicht: bool | None = None,
    zu_warm_delta_k: str | None = None,
    messwerte: int = 600,
) -> ventile_dienst.Ventilzeile:
    return ventile_dienst.Ventilzeile(
        device_id=device_id,
        dev_eui=f"deadbeef{device_id:08d}",
        etikett=f"V{device_id}",
        room_id=room_id,
        zimmer=zimmer_nummer if zimmer_nummer is not None else str(100 + room_id),
        zone_id=room_id,
        zone="Heizkoerper",
        messwerte=messwerte,
        messwerte_belegt=messwerte,
        oeffnung_mittel_pct=50,
        anteil_limit_pct=anteil_limit_pct,
        anteil_zu_warm_pct=anteil_zu_warm_pct,
        soll_anteil_am_limit_pct=soll_anteil_am_limit_pct,
        soll_erreicht=soll_erreicht,
        zu_warm_delta_k=None if zu_warm_delta_k is None else Decimal(zu_warm_delta_k),
    )


def batterie(median_v: str | None, *, stage: str = "warn", samples: int = 6) -> BatteryVerdict:
    return BatteryVerdict(
        stage=stage,  # type: ignore[arg-type]
        median_v=None if median_v is None else Decimal(median_v),
        samples=samples,
    )


def relaisstunde(
    zeitpunkt: datetime,
    *,
    ein_prozent: int | None,
    minuten: int = 60,
    ist: str | None = None,
    soll: str | None = None,
) -> relais_verlauf.Stunde:
    return relais_verlauf.Stunde(
        stunde=zeitpunkt,
        ein_prozent=ein_prozent,
        erfasste_minuten=minuten,
        einschaltungen=1,
        ist_mittel=None if ist is None else Decimal(ist),
        ist_min=None if ist is None else Decimal(ist),
        ist_max=None if ist is None else Decimal(ist),
        soll=None if soll is None else Decimal(soll),
    )


def relaiszone(
    zone_id: int,
    room_id: int,
    stunden: list[relais_verlauf.Stunde],
    *,
    zimmer_nummer: str | None = None,
) -> relais_verlauf.Zonenbericht:
    return relais_verlauf.Zonenbericht(
        zone_id=zone_id,
        room_id=room_id,
        zone_name="Panel",
        zimmer=zimmer_nummer if zimmer_nummer is not None else str(100 + room_id),
        relais=[f"R{zone_id}"],
        stunden=stunden,
    )


def aussentag(tag: date, mittel: str | None) -> wetter.Aussentag:
    return wetter.Aussentag(
        tag=tag,
        mittel_c=None if mittel is None else Decimal(mittel),
        min_c=None,
        max_c=None,
        sonne_h=None,
        strahlung_mittel_wm2=None,
        messwerte=144,
    )


def wetterstand(tage: int = 30) -> wetter.WetterStand:
    return wetter.WetterStand(
        tage=tage,
        erste=BIS - timedelta(days=tage),
        letzte=BIS,
        messwerte=tage * 144,
        mit_strahlung=tage * 144,
    )


def haustag(tag: date, *, index: str = "10.0", aussen: str = "2.0") -> hausanalyse.Haustag:
    return hausanalyse.Haustag(
        tag=tag,
        innen_mittel_c=Decimal("21.0"),
        aussen_mittel_c=Decimal(aussen),
        zimmer_gesamt=10,
        zimmer_belegt=5,
        belegungsquote_pct=50,
        heizbedarf_index=Decimal(index),
        ventil_mittel_pct=None,
        komfortquote_pct=90,
        absenkstunden_h=Decimal("8.0"),
        panel_kwh=None,
        messwerte=600,
    )


def signaturpunkt(
    tag: date, *, abweichung_pct: str | None, ausreisser: bool = True
) -> hausanalyse.Signaturpunkt:
    return hausanalyse.Signaturpunkt(
        tag=tag,
        hgt=Decimal("18.0"),
        index=Decimal("12.0"),
        erwartet=Decimal("10.0"),
        abweichung_pct=None if abweichung_pct is None else Decimal(abweichung_pct),
        ausreisser=ausreisser,
    )


def signatur(
    punkte: list[hausanalyse.Signaturpunkt], *, tage: int = 90
) -> hausanalyse.Energiesignatur:
    return hausanalyse.Energiesignatur(
        achse=Decimal("1.0"),
        steigung=Decimal("0.5"),
        punkte=punkte,
        tage=tage,
    )


# ---------------------------------------------------------------------------
# Die Datenlage selbst
# ---------------------------------------------------------------------------


def lage(
    *,
    zimmer: list[Zimmer] | None = None,
    stunden: list[Zimmerstunde] | None = None,
    geraetestunden: list[Geraetestunde] | None = None,
    aufenthalte: list[Aufenthalt] | None = None,
    drehungen: list[Gastdrehung] | None = None,
    ventile: list[ventile_dienst.Ventilzeile] | None = None,
    batterien: dict[int, BatteryVerdict] | None = None,
    relaiszonen: list[relais_verlauf.Zonenbericht] | None = None,
    haustage: list[hausanalyse.Haustag] | None = None,
    signatur: hausanalyse.Energiesignatur | None = None,
    aussentage: dict[date, wetter.Aussentag] | None = None,
    wetterstand_: wetter.WetterStand | None = None,
    ab: datetime = AB,
    bis: datetime = BIS,
) -> Datenlage:
    """Eine Datenlage, in der ohne Zutun **keine** Regel etwas findet."""
    return Datenlage(
        ab=ab,
        bis=bis,
        tz=TZ,
        checkin=CHECKIN,
        checkout=CHECKOUT,
        zimmer=zimmer or [],
        stunden=stunden or [],
        geraetestunden=geraetestunden or [],
        aufenthalte=aufenthalte or [],
        drehungen=drehungen or [],
        ventile=ventile or [],
        batterien=batterien or {},
        relaiszonen=relaiszonen or [],
        haustage=haustage or [],
        signatur=signatur,
        aussentage=aussentage or {},
        wetterstand=wetterstand_ if wetterstand_ is not None else wetterstand(),
    )


__all__ = [
    "AB",
    "BIS",
    "CHECKIN",
    "CHECKOUT",
    "TZ",
    "aufenthalt",
    "aussentag",
    "batterie",
    "drehung",
    "geraetestunde",
    "haustag",
    "lage",
    "ortstag",
    "relaisstunde",
    "relaiszone",
    "signatur",
    "signaturpunkt",
    "stunde",
    "stundenreihe",
    "ventilzeile",
    "wann",
    "wetterstand",
    "zimmer",
]

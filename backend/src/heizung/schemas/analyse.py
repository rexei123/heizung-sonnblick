"""Antwort-Schemas des Reiters „Analyse" (05.12.2026).

Ein Aufruf je Unterreiter, nicht ein Aufruf je Kachel: die Zahlen eines
Unterreiters gehoeren zu **einem** Fenster, und wer sie in drei Requests
holt, kann drei verschiedene Fenster erwischen.

**Zahlen als ``Decimal``, nicht als ``float``.** Temperaturen, Index und
Heizgradtage gehen gerundet aus den Diensten heraus; ein Umweg ueber
``float`` wuerde aus 21,3 ein 21,299999999999997 machen, und die
Oberflaeche rundet dann ein zweites Mal.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class HaustagRead(BaseModel):
    """Eine Tageszeile des Hauses."""

    model_config = ConfigDict(from_attributes=True)

    tag: date
    innen_mittel_c: Decimal | None
    aussen_mittel_c: Decimal | None
    zimmer_gesamt: int
    zimmer_belegt: int
    belegungsquote_pct: int | None
    #: In ``index_einheit`` der Antwort — **nie** kWh (Spezifikation A).
    heizbedarf_index: Decimal | None
    komfortquote_pct: int | None
    absenkstunden_h: Decimal | None
    panel_kwh: Decimal | None
    messwerte: int


class WettertagRead(BaseModel):
    """Ein Tag Aussenwetter samt Heizgradtagen."""

    model_config = ConfigDict(from_attributes=True)

    tag: date
    mittel_c: Decimal | None
    min_c: Decimal | None
    max_c: Decimal | None
    sonne_h: Decimal | None
    strahlung_mittel_wm2: int | None
    #: HGT 20/12, Kelvintage. ``None`` heisst „kein Wetter fuer diesen
    #: Tag", ``0`` heisst „kein Heiztag" — zwei verschiedene Aussagen.
    hgt_kd: Decimal | None
    messwerte: int


class SignaturpunktRead(BaseModel):
    """Ein Punkt im Energiesignatur-Diagramm."""

    model_config = ConfigDict(from_attributes=True)

    tag: date
    hgt: Decimal
    index: Decimal
    erwartet: Decimal
    abweichung_pct: Decimal | None
    ausreisser: bool


class EnergiesignaturRead(BaseModel):
    """Die Gerade und ihre Punkte."""

    model_config = ConfigDict(from_attributes=True)

    achse: Decimal
    steigung: Decimal
    tage: int
    punkte: list[SignaturpunktRead]


class WetterstandRead(BaseModel):
    """Wie viel Wetter vorliegt — das Gate der Regeln „braucht Wetter"."""

    station_id: str
    strahlung_station_id: str | None
    tage: int
    min_tage: int
    #: ``False`` heisst: die Oberflaeche zeigt „sammelt Daten" statt einer
    #: Signatur, und die Regeln 6 und 20 urteilen nicht.
    reicht: bool
    erste: datetime | None
    letzte: datetime | None
    messwerte: int


class HausanalyseRead(BaseModel):
    """Unterreiter „Haus": Tageszeilen und ihre Einheit."""

    bereich: str
    von: date
    bis: date
    #: Die Einheit des Index, aus ``services.hausanalyse.INDEX_EINHEIT``.
    #: Steht in der Antwort, damit die Oberflaeche sie nicht tippt — eine
    #: getippte Einheit kann „kWh" heissen (Spezifikation, Risiken).
    index_einheit: str
    tage: list[HaustagRead]


class WetterEnergieRead(BaseModel):
    """Unterreiter „Wetter und Energie"."""

    bereich: str
    von: date
    bis: date
    index_einheit: str
    quelle: str = Field(description="Sichtbare Quellenangabe der Wetterdaten")
    stand: WetterstandRead
    wetter: list[WettertagRead]
    #: ``None``, solange nicht genug Tage vorliegen. Die Oberflaeche zeigt
    #: dann den Hinweis aus ``stand``.
    signatur: EnergiesignaturRead | None


class VergleichsgruppeRead(BaseModel):
    """Eine Gruppe im Vergleich (Unterreiter 3)."""

    model_config = ConfigDict(from_attributes=True)

    schluessel: str
    bezeichnung: str
    zimmer: int
    zimmer_mit_daten: int
    innen_mittel_c: Decimal | None
    #: Ventilstunden-Prozent **je Zimmer**, nie als Summe. Eine Etage mit
    #: zwanzig Zimmern hat sonst immer den hoechsten Wert.
    heizbedarf_index_je_zimmer: Decimal | None
    komfortquote_pct: int | None
    uebersteuerungen_hoch: int
    uebersteuerungen_runter: int
    #: Uebersteuerungen ohne auffindbaren damaligen Sollwert. Stehen
    #: getrennt, weil sie weder „hoch" noch „runter" sind.
    ohne_richtung: int
    messwerte: int


class VergleichRead(BaseModel):
    """Unterreiter „Vergleich"."""

    bereich: str
    von: date
    bis: date
    gruppierung: str
    index_einheit: str
    #: Dass nur **belegte** Messwerte eingehen, steht als Satz in der
    #: Antwort und nicht in der Oberflaeche: der Vorbehalt gehoert zur
    #: Zahl, und eine getippte Fussnote laeuft von ihr weg.
    bedingung: str
    gruppen: list[VergleichsgruppeRead]


class VentilzeileRead(BaseModel):
    """Ein Thermostat in einer der zwei Ventil-Listen (Unterreiter 4)."""

    model_config = ConfigDict(from_attributes=True)

    device_id: int
    dev_eui: str
    etikett: str
    room_id: int
    zimmer: str
    zone_id: int
    zone: str
    messwerte: int
    messwerte_belegt: int
    oeffnung_mittel_pct: int | None
    anteil_limit_pct: int | None
    anteil_zu_warm_pct: int | None
    soll_anteil_am_limit_pct: int | None
    #: ``None`` heisst „war nie am Limit", nicht „verfehlt".
    soll_erreicht: bool | None
    zu_warm_delta_k: Decimal | None


class VentileRead(BaseModel):
    """Unterreiter „Ventile": zwei Listen, zwei Fragen."""

    bereich: str
    von: date
    bis: date
    #: Ab welchem Zeitanteil ein Geraet in einer Liste steht.
    schwelle_anteil_pct: int
    #: Ab welchem Anteil der Messwerte am Limit das Soll als dort
    #: erreicht gilt. Eigene Zahl: die eine entscheidet ueber die Liste,
    #: die andere ueber das Urteil in ihr.
    schwelle_soll_pct: int
    limit_pct: int
    zu_pct: int
    zu_warm_delta_k: Decimal
    am_limit: list[VentilzeileRead]
    zu_warm: list[VentilzeileRead]
    #: Die Ursachen, die bei „zu warm ohne Heizen" in Frage kommen — eine
    #: Liste und keine Vermutung.
    zu_warm_ursachen: list[str]

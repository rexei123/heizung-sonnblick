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
    #: Bleibt in der Antwort und in der CSV; die Oberflaeche zeigt seit
    #: dem 08.12.2026 ``ventil_mittel_pct``.
    heizbedarf_index: Decimal | None
    #: Mittlere Ventiloeffnung in Prozent, zweistufig wie
    #: ``innen_mittel_c`` — die Zahl, die in der Oberflaeche steht.
    ventil_mittel_pct: Decimal | None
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


class HeizbedarfRead(BaseModel):
    """Die Hauptzahl eines Unterreiters und ihr Vergleich (08.12.2026).

    **Warum nicht die Rohzahl.** Bis zum 08.12.2026 stand in der
    Oberflaeche der Heizbedarf-Index in ``Ventilstunden-%``, und auf
    Produktion hiess das ``464177``. Die Zahl ist richtig und unbrauchbar:
    sie summiert ueber Geraete **und** Zeit, waechst also mit jedem
    zusaetzlichen Thermostat und mit jedem Tag Fenster. Wer sie liest, hat
    keinen Bezug — und zwei Fenster verschiedener Laenge sind damit nicht
    vergleichbar.

    Die Hauptzahl ist deshalb die **mittlere Ventiloeffnung in Prozent**.
    Sie hat einen Bezug (0 bis 100), haengt nicht an der Zahl der Geraete
    und ist zwischen Fenstern vergleichbar. Die Rohzahl bleibt in der
    Antwort und in der CSV.
    """

    model_config = ConfigDict(from_attributes=True)

    von: date
    bis: date
    #: Die Hauptzahl. ``None`` heisst „kein Zimmer mit Ventildaten".
    ventil_mittel_pct: Decimal | None
    #: Derselbe Wert fuer den **Vorzeitraum gleicher Laenge** unmittelbar
    #: davor. ``None`` heisst „dafuer liegen keine Daten vor" — und das ist
    #: nicht dasselbe wie „keine Veraenderung".
    ventil_mittel_pct_vorher: Decimal | None
    von_vorher: date
    bis_vorher: date
    #: Veraenderung **relativ** zum Vorzeitraum, in Prozent: 26,6 gegen
    #: 24,0 sind ``+10.8``. ``None``, wenn ein Wert fehlt oder der
    #: Vorzeitraum 0 war — durch Null geteilt wird nicht, und „unendlich
    #: mehr" ist keine Aussage.
    veraenderung_pct: Decimal | None
    #: Dieselbe Veraenderung in **Prozentpunkten** (26,6 gegen 24,0 sind
    #: ``+2.6``). Steht daneben, weil „Prozent von Prozent" sonst zwei
    #: Lesarten hat; die Oberflaeche nennt beide im Tooltip.
    veraenderung_pct_punkte: Decimal | None
    #: ``ventil_mittel_pct / 100 * 24`` — die Tooltip-Zahl „etwa X Stunden
    #: Volllast je Zimmer und Tag". Ein **Vergleichswert**, kein Verbrauch:
    #: wie lange ein Ventil ganz offen stehen muesste, um dieselbe
    #: Oeffnung ueber den Tag zu ergeben.
    volllast_h_je_zimmer_tag: Decimal | None
    #: Die Rohzahl in ``index_einheit``. Nur fuer die CSV.
    ventilstunden_pct: Decimal | None
    zimmer_mit_daten: int
    thermostate: int
    ventil_messwerte: int
    #: Der Nenner der Rohzahl-Umrechnung: ``ventil_messwerte * Takt``.
    gemessene_thermostatstunden: Decimal
    #: ``True``, sobald die Energiesignatur genug Tage hat. Solange
    #: ``False``, blendet die Oberflaeche den Zusatz „normal / hoch fuer
    #: diese Kaelte" aus und schreibt „sammelt Daten" (Spezifikation vom
    #: 08.12.2026 — vorbereiten, nicht zeigen).
    einordnung_moeglich: bool


class HausanalyseRead(BaseModel):
    """Unterreiter „Haus": Tageszeilen und ihre Einheit."""

    bereich: str
    von: date
    bis: date
    #: Die Einheit des Index, aus ``services.hausanalyse.INDEX_EINHEIT``.
    #: Steht in der Antwort, damit die Oberflaeche sie nicht tippt — eine
    #: getippte Einheit kann „kWh" heissen (Spezifikation, Risiken).
    index_einheit: str
    #: Die Hauptzahl des Fensters samt Vergleich — siehe
    #: ``HeizbedarfRead``.
    heizbedarf: HeizbedarfRead
    tage: list[HaustagRead]


class WetterEnergieRead(BaseModel):
    """Unterreiter „Wetter und Energie"."""

    bereich: str
    von: date
    bis: date
    index_einheit: str
    heizbedarf: HeizbedarfRead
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
    #: zwanzig Zimmern hat sonst immer den hoechsten Wert. Bleibt in der
    #: Antwort und in der CSV; die Oberflaeche zeigt seit dem 08.12.2026
    #: ``ventil_mittel_pct``.
    heizbedarf_index_je_zimmer: Decimal | None
    #: Mittlere Ventiloeffnung der Gruppe in Prozent, zweistufig wie
    #: ``innen_mittel_c``: erst je Thermostat, dann je Zimmer, dann
    #: ungewichtet ueber die Zimmer der Gruppe.
    ventil_mittel_pct: Decimal | None
    #: Nenner von ``ventil_mittel_pct``. Kann kleiner sein als
    #: ``zimmer_mit_daten``.
    zimmer_mit_ventil: int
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
    #: Wie viele Thermostate im Zeitraum **keinen einzigen** gueltigen
    #: Ventilwert hatten (15.12.2026). ``0`` heisst „kein Hinweis" — und
    #: zwar sowohl bei einem vollstaendigen Haus als auch bei einem leeren
    #: Zeitraum; beides sieht in der Oberflaeche gleich aus, weil in beiden
    #: Faellen nichts fehlt, was jemand suchen muesste.
    #:
    #: Die Zahl steht in **dieser** Antwort und nicht in jeder, die
    #: Ventilwerte zeigt. Der Unterreiter „Ventile" ist der Ort, an dem der
    #: Betreiber die Liste der betroffenen Zimmer erwartet; ein Hinweis an
    #: vier Stellen waere viermal dieselbe Zahl und dreimal ohne
    #: Anschluss. Was die anderen Unterreiter brauchen, ist nicht ein
    #: zweiter Zaehler, sondern dass ihre Zahlen stimmen — und das tun sie
    #: ab hier.
    geraete_ohne_ventilwerte: int


# ---------------------------------------------------------------------------
# Unterreiter „Auffaelligkeiten" und Tipps-Kachel (Spezifikation C und D)
# ---------------------------------------------------------------------------


class VorschlagRead(BaseModel):
    """Was zu tun waere: Ziel und Wertepaar.

    ``alt`` und ``neu`` sind ``None``, wenn die Regel kein neues Soll
    nennen kann — etwa weil eine Richtung nicht deutlich ueberwiegt oder
    der Wert in einer Kette steht, die die Regel nicht laedt. Die
    Oberflaeche zeigt dann nur den Satz, und das ist richtig: eine Zahl
    waere erfunden.
    """

    model_config = ConfigDict(from_attributes=True)

    text: str
    ziel: str | None
    alt: Decimal | None
    neu: Decimal | None
    #: Welche Seite der Knopf „Einstellung oeffnen" oeffnet, als Marke
    #: (``zimmer``, ``geraet``, ``geraete``, ``raumtypen``, ``zeiten``,
    #: ``temperaturen``). ``None`` heisst: **kein Knopf**.
    #:
    #: Als Zeichenkette und nicht als Aufzaehlung, aus demselben Grund
    #: wie ``umfang`` und ``kategorie``: eine neue Marke im Backend darf
    #: die Oberflaeche nicht am Lesen der Antwort hindern. Sie kennt die
    #: unbekannte Marke dann nicht und zeigt keinen Knopf — das ist der
    #: richtige Rueckfall.
    ziel_art: str | None
    #: Die Kennung zur Marke, wo sie eine braucht (``room_id`` bei
    #: ``zimmer``, ``device_id`` bei ``geraet``).
    ziel_id: int | None


class BetroffenRead(BaseModel):
    """Ein Eintrag der Liste „betroffene": Anzeige und Kennung.

    ``text`` ist die Zimmernummer, wie sie an der Tuer steht — die
    Oberflaeche zeigt genau das. ``room_id`` ist dafuer da, dass sie einen
    Link darauf bauen kann, ohne die Nummer zu zerlegen. ``None`` heisst
    „kein Zimmer dahinter": bei Regel 20 sind die Eintraege **Tage**.
    """

    model_config = ConfigDict(from_attributes=True)

    text: str
    room_id: int | None


class PostenRead(BaseModel):
    """Ein Zimmer **innerhalb** einer gebuendelten Karte."""

    model_config = ConfigDict(from_attributes=True)

    #: Die Zimmernummer, wie sie an der Tuer steht.
    text: str
    #: Die Kennung fuer den Link, wo es ein Zimmer gibt.
    room_id: int | None
    #: Die Zahlen **dieses** Zimmers — dieselbe Abbildung wie ``zahlen``
    #: der Karte, nur je Zimmer.
    zahlen: dict[str, str]


class AuffaelligkeitRead(BaseModel):
    """Eine Auffaelligkeit, wie der Unterreiter sie zeigt."""

    model_config = ConfigDict(from_attributes=True)

    #: Der Schluessel der **Regel** — die Oberflaeche braucht ihn zum
    #: Wegklicken.
    regel: str
    #: Der Schluessel des **Falls**, inklusive Gruppe oder Zimmer.
    schluessel: str
    nummer: int
    titel: str
    befund: str
    vorschlag: VorschlagRead
    kategorie: str
    umfang: str
    zimmer: int
    zimmer_gesamt: int | None
    anteil_pct: int | None
    tage_in_folge: int | None
    #: Zimmernummern (oder Tage bei Regel 20). Die Anzeige ist die
    #: Nummer — „12a" ist keine Kennung —, die ``room_id`` daneben macht
    #: sie zum Link.
    betroffene: list[BetroffenRead]
    #: Die Zahlen des Befunds, als Text. Die Oberflaeche zeigt sie unter
    #: „Zahlen"; dass sie je Regel andere sind, ist der Grund fuer eine
    #: Abbildung und keine festen Felder.
    zahlen: dict[str, str]
    #: Die Einzelfaelle einer **gebuendelten** Karte, nach Schwere
    #: geordnet. Leer bei jeder anderen Karte.
    #:
    #: Die Oberflaeche zeigt sie als aufklappbare Liste. Sieben Regeln
    #: melden einen Fall je Zimmer; am 09.12.2026 waren das auf dem
    #: Produktivstand 84 von 93 Karten, und 84 Karten mit demselben Satz
    #: sind keine Liste. ``schwere`` steht hier **nicht**: sie ordnet nur
    #: und ist zwischen Regeln nicht vergleichbar.
    posten: list[PostenRead]
    weggeklickt: bool
    weggeklickt_am: datetime | None
    #: Gesetzt, wenn der Fall weggeklickt war und wegen deutlicher
    #: Aenderung wieder erscheint.
    wieder_seit: datetime | None
    #: Ob dieser Fall in die Tipps-Kachel kommen kann.
    tipp_faehig: bool


class WartendeRegelRead(BaseModel):
    """Eine Regel, die noch nicht urteilt („sammelt Daten")."""

    model_config = ConfigDict(from_attributes=True)

    schluessel: str
    nummer: int
    titel: str
    tage_vorhanden: int
    tage_noetig: int
    #: Der Grund als fertiger Satz, wenn es **nicht** das Wetter ist.
    #: ``None`` heisst „wartet auf Wetterdaten"; die Oberflaeche setzt
    #: dann ihren eigenen Satz mit den beiden Zahlen davor. Siehe
    #: ``dienst.WartendeRegel.grund``.
    grund: str | None = None


class AuffaelligkeitenRead(BaseModel):
    """Unterreiter „Auffaelligkeiten" — ein **Stand**."""

    #: Wann der Hintergrund-Auftrag diesen Stand gerechnet hat. Die
    #: Oberflaeche zeigt ihn als „Stand: 14:30".
    #:
    #: Pflichtfeld: ein Stand ohne Zeitpunkt waere eine Zahlenreihe, der
    #: niemand ansehen kann, ob sie von heute ist. Dass es **keinen**
    #: Stand geben kann, sagt ``AuffaelligkeitenAntwortRead.stand``.
    berechnet_am: datetime
    von: date
    bis: date
    fenster_tage: int
    zimmer_gesamt: int
    #: Die Schranke, die eine Gruppen-Regel ueberschreiten muss — damit
    #: die Oberflaeche sie nennen kann, statt sie zu tippen
    #: (Paragraph 5.77).
    min_zimmer: int
    min_anteil_pct: Decimal
    auffaelligkeiten: list[AuffaelligkeitRead]
    #: Regeln, die noch keine Wetterdaten haben. Eigene Liste und nicht
    #: stillschweigend weggelassen: eine fehlende Regel sieht aus wie
    #: eine, die nichts gefunden hat.
    wartend: list[WartendeRegelRead]
    #: Wie viele Faelle weggeklickt und damit ausgeblendet sind.
    weggeklickt_gesamt: int

    # --- S1 vom 10.12.2026 ------------------------------------------------
    #: Ab welchem Tag die Daten eine **gesteuerte** Anlage beschreiben.
    #:
    #: Vom 28.11. bis zum 10.12.2026 hat die Engine hausweit keinen
    #: Sollwert gesendet; die Zimmer heizten nach dem Wert, der zuletzt im
    #: Geraet stand. Jede Auffaelligkeit ueber diesen Zeitraum ist richtig
    #: gerechnet und trotzdem irrefuehrend.
    #:
    #: **Aus der Antwort und nicht in der Oberflaeche getippt**: es ist ein
    #: Konfigurationswert, und eine Zahl im Text verfaellt beim ersten
    #: Nachstellen (Paragraph 5.77).
    steuerung_aktiv_ab: date
    #: Ob das Fenster dieses Standes noch davor beginnt. **Diese** Zahl
    #: entscheidet, ob der Hinweis erscheint — ein Vergleich zweier Daten
    #: in der Oberflaeche waere die zweite Stelle, an der dasselbe
    #: entschieden wird (Paragraph 5.53).
    daten_vor_steuerung: bool = False


class AuffaelligkeitenAntwortRead(BaseModel):
    """Die Antwort des Unterreiters: ein Stand — oder noch keiner.

    **Ein Feld und nicht zwei.** ``stand`` ist ``None``, solange kein
    Schnappschuss vorliegt: nach dem ersten Start, nach der Migration,
    oder wenn eine gespeicherte Zeile zu einem anderen Programmstand
    gehoert (``schnappschuss.aus_json``). Die Oberflaeche sagt dann „wird
    berechnet".

    **Und nicht eine leere Liste.** Eine Antwort mit null
    Auffaelligkeiten hiesse „nichts gefunden", und das ist das Gegenteil
    von „noch nicht gerechnet" (Paragraph 5.79: ein Melder, der nichts
    gesehen hat, darf nicht gruen melden). Ein Fehler waere es auch
    nicht — es ist ein Zustand, der sich von selbst erledigt.
    """

    stand: AuffaelligkeitenRead | None


class WegklickenRequest(BaseModel):
    """Der Zahlenstand beim Wegklicken, vom Aufrufer.

    **Aus der Anzeige und nicht aus einem neuen Durchgang**: zwischen
    Anzeige und Klick koennte eine andere Zahl entstehen, und der Mensch
    haette etwas anderes weggeklickt als das, was er gesehen hat.
    """

    regel: str = Field(max_length=50)
    schluessel: str = Field(max_length=160)
    zimmer: int = Field(ge=0)
    anteil_pct: int | None = Field(default=None, ge=0, le=100)


class TippRead(BaseModel):
    """Eine Zeile der Tipps-Kachel (Spezifikation D)."""

    model_config = ConfigDict(from_attributes=True)

    regel: str
    schluessel: str
    nummer: int
    titel: str
    befund: str
    vorschlag: VorschlagRead
    kategorie: str
    zimmer: int
    anteil_pct: int | None
    tage_in_folge: int | None


class TippsRead(BaseModel):
    """Die Kachel: hoechstens drei, ausgeblendet wenn keine."""

    tipps: list[TippRead]
    #: Hoechstzahl aus der Konfiguration — die Kachel schreibt „3" nicht
    #: in ihren Text.
    hoechstzahl: int
    #: Wie viele Tage in Folge ein Fall bestehen muss, damit er hier
    #: erscheint. Steht in der Antwort, weil die Kachel es erklaert.
    min_tage_folge: int
    #: Wann der Stand gerechnet wurde, aus dem diese Tipps kommen.
    #: ``None`` heisst „es gibt noch keinen" — die Kachel sagt dann
    #: „wird berechnet" und **nicht** „keine Tipps". Eine leere Kachel
    #: heisst „es gibt nichts zu verbessern", und das waere hier eine
    #: Behauptung (Paragraph 5.79).
    berechnet_am: datetime | None

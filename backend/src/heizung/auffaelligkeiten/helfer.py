"""Was mehr als eine Regel braucht — und deshalb nur einmal steht.

Jede Funktion hier beantwortet eine Frage, die in mehreren Regeln
vorkommt: ein Median, ein Anteil, „wie viele Tage in Folge", „auf halbe
Grad gerundet". Zwei Regeln, die den Median verschieden bilden, geben
zwei Zahlen fuer denselben Sachverhalt — und die zweite ist die, die
niemand nachrechnet (Paragraph 5.53).

Alles hier ist eine **reine Funktion** ohne Datenbank und ohne Uhr.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from datetime import date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal

from heizung.auffaelligkeiten.datenlage import Datenlage, Zimmer, Zimmerstunde
from heizung.config import get_settings

#: Eine Stunde — die Auflösung dieses Unterreiters (``datenlage``).
STUNDE = timedelta(hours=1)


def median(werte: Sequence[Decimal]) -> Decimal | None:
    """Median, bei gerader Stichprobe das Mittel der beiden Mittleren.

    ``None`` bei leerer Reihe — **nicht** ``0``. Eine Null waere eine
    Messung, die es nicht gab, und sie wuerde in jedem Vergleich
    mitrechnen.
    """
    if not werte:
        return None
    geordnet = sorted(werte)
    mitte = len(geordnet) // 2
    if len(geordnet) % 2 == 1:
        return geordnet[mitte]
    return ((geordnet[mitte - 1] + geordnet[mitte]) / 2).quantize(Decimal("0.01"))


def auf_schritt(wert: Decimal, schritt: Decimal | None = None) -> Decimal:
    """Auf das Raster runden, in dem Sollwerte einstellbar sind.

    Vorgabe ``soll_schritt_k`` (0,5). Ein Vorschlag von 21,3 Grad waere
    nicht eingebbar, und ein Vorschlag, den die Oberflaeche ablehnt, ist
    schlimmer als keiner.
    """
    raster = schritt if schritt is not None else get_settings().soll_schritt_k
    if raster <= 0:
        return wert
    return (wert / raster).quantize(Decimal("1"), rounding=ROUND_HALF_UP) * raster


def anteil_pct(teil: int, ganz: int) -> int | None:
    """Anteil in Prozent, gerundet. ``None`` bei leerem Nenner.

    ``None`` und nicht ``0``: „null von null" ist keine Null, sondern
    keine Aussage — und eine Null wuerde jede ``>=``-Schwelle bestehen,
    die bei 0 beginnt.
    """
    if ganz <= 0:
        return None
    return round(100 * teil / ganz)


def tage_in_folge(tage: Iterable[date]) -> int:
    """Die laengste Kette aufeinanderfolgender Tage.

    Die Spezifikation verlangt fuer die Tipps-Kachel „mindestens drei
    Tage in Folge". Gezaehlt wird die **laengste** Kette und nicht die
    Zahl der Tage: sieben einzelne Tage ueber sieben Wochen waeren sonst
    „sieben in Folge".
    """
    geordnet = sorted(set(tage))
    if not geordnet:
        return 0
    beste = laufend = 1
    for vorher, jetzt in zip(geordnet, geordnet[1:], strict=False):
        laufend = laufend + 1 if jetzt - vorher == timedelta(days=1) else 1
        beste = max(beste, laufend)
    return beste


def dominanz_pct(eine: int, andere: int) -> int | None:
    """Anteil der einen Richtung an beiden, in Prozent.

    Entscheidet, ob aus einer Auffaelligkeit ein **Vorschlag** wird: bei
    halb hoch und halb runter ist der Sollwert nicht falsch, sondern die
    Gaeste sind verschieden.
    """
    return anteil_pct(eine, eine + andere)


def soll_verfehlt(stunde: Zimmerstunde) -> bool | None:
    """Lag das Ist mehr als die Komfort-Toleranz unter dem Soll?

    ``None`` heisst „nicht beurteilbar" (eine der beiden Zahlen fehlt) —
    und das ist nicht dasselbe wie „Soll gehalten". Dieselbe Toleranz wie
    die Komfortquote im Unterreiter „Haus", damit nicht zwei Zahlen
    darueber entscheiden, wann ein Zimmer zu kalt ist.
    """
    abstand = stunde.abstand_k
    if abstand is None:
        return None
    return abstand < -get_settings().komfort_toleranz_k


def ist_belegt(lage: Datenlage, room_id: int, zeitpunkt: datetime) -> bool:
    """Ob zu diesem Zeitpunkt ein Aufenthalt lief.

    Aus der Aufenthaltsliste und **nicht** aus ``room.status``: der Status
    ist der Stand von jetzt, gefragt ist ein Zeitpunkt im Fenster
    (Paragraph 5.53 — zwei Quellen fuer dieselbe Wahrheit).
    """
    return any(a.ankunft <= zeitpunkt < a.abreise for a in lage.aufenthalte_von(room_id))


def gaestezimmer(lage: Datenlage) -> list[Zimmer]:
    """Die **buchbaren** Zimmer — ohne Rezeption, Gang und Lager.

    Vier Regeln sprechen ueber einen Gast, der nicht da ist: „frei und zu
    warm", „frei und Ventil offen", „heizt nach der Abreise weiter",
    „zu frueh vorgeheizt". Ein Allgemeinbereich hat keinen Gast; „frei"
    ist dort der Dauerzustand. Ein Befund darueber ist kein Befund,
    sondern die Rezeption (Befund des Betreibers vom 09.12.2026: dort
    stand „Rezeption" in der Liste der zu warmen freien Zimmer).

    **Die uebrigen Regeln sehen diese Raeume weiter.** Ein Gang, der
    morgens seinen Sollwert nicht erreicht, ist derselbe Vorlauf-Befund
    wie ein Zimmer; ein Panel, das dauernd laeuft, ebenso. Der Filter
    gehoert deshalb in die vier Regeln und nicht in die Datenlage —
    sonst verschwinden die Raeume aus Aussagen, in die sie gehoeren.
    """
    return [z for z in lage.zimmer if z.buchbar]


def freie_stunden(lage: Datenlage, room_id: int) -> list[Zimmerstunde]:
    """Die Stunden, in denen das Zimmer **nicht** belegt war.

    „Nicht belegt" heisst hier: keiner der Messwerte dieser Stunde fiel in
    einen Aufenthalt. Eine Stunde, in die ein Check-in faellt, zaehlt
    damit als belegt — und das ist die vorsichtige Richtung: ein Befund
    „frei und zu warm" soll nicht an der Anreisestunde haengen.
    """
    return [s for s in lage.stunden_von(room_id) if s.messwerte_belegt == 0]


def belegte_stunden(lage: Datenlage, room_id: int) -> list[Zimmerstunde]:
    return [s for s in lage.stunden_von(room_id) if s.belegt]


def stunden_im_fenster(
    stunden: Sequence[Zimmerstunde], *, von_uhr: int, bis_uhr: int
) -> list[Zimmerstunde]:
    """Die Stunden, deren **Ortszeit** im Tagesfenster liegt.

    Halboffen: ``von_uhr`` gehoert dazu, ``bis_uhr`` nicht. Dieselbe
    Lesart wie ueberall in diesem Repo (``heizung.uhrzeit``).
    """
    return [s for s in stunden if von_uhr <= s.ort.hour < bis_uhr]


def freie_tage(lage: Datenlage, zimmer: Zimmer) -> int:
    """Wie viele **ganze** Ortszeit-Tage des Fensters frei waren.

    Ganze Tage und nicht Stunden: „frei seit zwei Tagen" ist die Aussage
    der Spezifikation, und ein Zimmer, das an zwei Tagen je eine Stunde
    frei war, ist nicht zwei Tage frei gewesen.
    """
    je_tag: dict[date, list[Zimmerstunde]] = {}
    for s in lage.stunden_von(zimmer.room_id):
        je_tag.setdefault(s.ort.date(), []).append(s)
    return sum(1 for stunden in je_tag.values() if all(s.messwerte_belegt == 0 for s in stunden))


def gewogenes_mittel(stunden: Sequence[Zimmerstunde]) -> Decimal | None:
    """Mittlere Ist-Temperatur, gewogen mit der Zahl der Messwerte.

    **Nicht der Mittelwert der Stundenmittel.** Eine Stunde mit zwei
    Meldungen zaehlte darin so schwer wie eine mit sechs, und am Rand des
    Fensters sind die Stunden immer kurz (dieselbe Rechnung wie in
    ``services/relais_verlauf``).

    ``None`` heisst „keine Stunde sagt etwas" — eine Null waere eine
    Temperatur, die es nicht gab.
    """
    mit_wert = [s for s in stunden if s.ist_c is not None]
    gewicht = sum(s.messwerte for s in mit_wert)
    if gewicht == 0:
        return None
    summe = sum(((s.ist_c or Decimal(0)) * s.messwerte for s in mit_wert), Decimal(0))
    return (summe / gewicht).quantize(Decimal("0.1"))


def stunde_bei(lage: Datenlage, room_id: int, zeitpunkt: datetime) -> Zimmerstunde | None:
    """Die Stunde, in die dieser Zeitpunkt faellt — oder ``None``.

    ``None`` heisst „in dieser Stunde hat kein Thermostat gemeldet". Das
    ist nicht dasselbe wie „war warm" oder „war kalt", und keine Regel
    darf es als eines von beidem lesen.
    """
    return next(
        (s for s in lage.stunden_von(room_id) if s.stunde <= zeitpunkt < s.stunde + STUNDE),
        None,
    )


def stunden_zwischen(
    lage: Datenlage, room_id: int, von: datetime, bis: datetime
) -> list[Zimmerstunde]:
    """Die Stunden, deren Beginn in ``[von, bis)`` liegt, in Zeitfolge."""
    return [s for s in lage.stunden_von(room_id) if von <= s.stunde < bis]


def gruppenname(art: str, schluessel: str) -> str:
    """Die Gruppe, wie der Mensch sie liest."""
    if art == "etage":
        return "Erdgeschoss" if schluessel == "0" else f"{schluessel}. Etage"
    if art == "himmelsrichtung":
        return {"N": "Nordseite", "O": "Ostseite", "S": "Südseite", "W": "Westseite"}.get(
            schluessel, schluessel
        )
    return schluessel


def uhr(wert: time) -> str:
    """``time(8, 0)`` zu ``"08:00"`` — fuer Befundtexte."""
    return f"{wert.hour:02d}:{wert.minute:02d}"


def zahl(wert: Decimal | int, *, stellen: int = 1) -> str:
    """Eine Zahl, wie sie in einem deutschen Satz steht.

    **Eine** Stelle, an der aus einer Zahl Text wird — und deshalb eine
    Stelle, an der das Dezimalkomma sitzt. Vorher stand in den Befunden
    an fuenfzehn Orten ein ``f"{wert}"``, und jedes davon lieferte den
    Punkt der Programmiersprache: „der Sollwert war im Median 8.00
    Stunden vor der Ankunft erreicht" (Befund des Betreibers vom
    10.12.2026).

    **Leere Nachkommastellen fallen weg.** ``Decimal("8.00")`` wird „8"
    und nicht „8,0": die zweite Stelle behauptet eine Genauigkeit, die
    die Messung nicht hat — derselbe Fehler wie die zweistellige
    Prozentzahl bei 0,1-V-Auflösung (AE-72 Paragraph 1). Eine Null
    **vor** dem Komma bleibt, ``Decimal("0.85")`` wird „0,85".

    ``stellen`` ist die **Obergrenze**, nicht die Vorschrift: die
    Abkuehlrate braucht zwei (0,85 Grad je Stunde), ein Faktor eine
    (4,2-fache), eine Stundenzahl keine. Wer mehr Stellen verlangt als
    der Wert hat, bekommt nicht mehr Stellen.
    """
    gerundet = Decimal(wert).quantize(Decimal(1).scaleb(-stellen))
    # ``normalize`` wirft die leeren Stellen weg, schreibt aber grosse
    # Zahlen als Exponenten (``1E+2``); ``quantize`` auf den Exponenten
    # 0 holt sie zurueck. Ohne das waere aus 100 Stunden „1E+2 Stunden".
    knapp = gerundet.normalize()
    if knapp == knapp.to_integral_value():
        knapp = knapp.quantize(Decimal(1))
    return f"{knapp}".replace(".", ",")


def kelvin(wert: Decimal) -> str:
    """Eine Temperaturdifferenz, wie sie im Text steht: ``"1,5 K"``."""
    return f"{zahl(wert)} K"


def grad(wert: Decimal) -> str:
    """Ein Sollwert, wie er im Text steht: ``"21,5 Grad"``."""
    return f"{zahl(wert)} Grad"


def dauer(wert: Decimal | int) -> str:
    """Eine Dauer in Stunden, mit richtigem Singular: ``"1 Stunde"``.

    Die Einzahl ist kein Feinschliff: „in 1 Stunden" liest sich wie ein
    Programmfehler, und genau das ist es auch.

    **Nicht ``stunden``**, obwohl das der nächstliegende Name wäre: in
    den Regeln heisst eine Liste von ``Zimmerstunde`` fast immer
    ``stunden``, und ein Import gleichen Namens überdeckt sie je nach
    Reihenfolge — in ``zu_frueh_vorgeheizt`` fiel genau das als
    ``TypeError: 'list' object is not callable`` auf. Ein Name, der in
    zwanzig Dateien kollidieren kann, ist der falsche Name.
    """
    text = zahl(wert)
    return f"{text} Stunde" if text == "1" else f"{text} Stunden"


__all__ = [
    "gaestezimmer",
    "STUNDE",
    "anteil_pct",
    "auf_schritt",
    "belegte_stunden",
    "dominanz_pct",
    "freie_stunden",
    "freie_tage",
    "gewogenes_mittel",
    "grad",
    "gruppenname",
    "ist_belegt",
    "kelvin",
    "dauer",
    "median",
    "soll_verfehlt",
    "stunde_bei",
    "stunden_im_fenster",
    "stunden_zwischen",
    "tage_in_folge",
    "zahl",
    "uhr",
]

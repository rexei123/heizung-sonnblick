"""Wie die Analyse **aussieht** — Umlaute, Zahlen, erreichbare Ziele.

Befund des Betreibers vom 10.12.2026 auf dem Produktivstand: in den
Befundtexten stand „Gaeste", „Suedseite", „Uebersteuerung"; Zahlen kamen
als „8.00 Stunden" und „4.2-fache"; und Regel 5 schlug einen „eigenen
Sollwert fuer die Nordseite" vor — eine Einstellung, die es im System
nicht gibt.

Die drei Pruefungen hier halten das fest, und zwar an der Quelle:

* **Umlaute** — ein Waechter ueber die *sichtbaren* Texte. Nicht ueber
  die Dateien: ``zu_frueh_vorgeheizt`` und ``kuehlt_schnell_aus`` sind
  Bezeichner und bleiben es. Die Bereiche kommen deshalb aus dem
  Syntaxbaum (``titel=``, ``befund=``, ``text=``, ``ziel=``), nicht aus
  einer Textsuche.
* **Zahlen** — die Regeln laufen und ihre Texte werden gelesen. Ein
  Dezimalpunkt zwischen zwei Ziffern ist ein Fehlschlag; das ist die
  Mutationsprobe zu ``helfer.zahl``, denn sie wird rot, sobald jemand
  einen ``Decimal`` wieder nackt in einen f-String stellt.
* **Ziele** — jede Marke, die eine Regel setzt, muss in
  ``lib/analyse/ziel.ts`` einen Fall haben, und der Pfad dort muss eine
  Seite sein, die es gibt. Ein Knopf ins Leere ist schlimmer als keiner
  (Paragraph 5.79).
"""

from __future__ import annotations

import ast
import pathlib
import re
from collections.abc import Iterator
from datetime import timedelta
from decimal import Decimal

import pytest

from heizung.auffaelligkeiten.helfer import dauer, grad, kelvin, zahl
from heizung.auffaelligkeiten.regeln import (
    batterien_schwach,
    kaelte_hoch,
    kuehlt_schnell_aus,
    richtung_friert,
    zu_frueh_vorgeheizt,
)
from heizung.config import get_settings
from heizung.models.enums import Orientation
from tests.bausteine_auffaelligkeiten import (
    aufenthalt,
    aussentag,
    batterie,
    drehung,
    lage,
    ortstag,
    stunde,
    stundenreihe,
    wann,
    zimmer,
)

REPO = pathlib.Path(__file__).resolve().parents[2]
PAKET = pathlib.Path(__file__).resolve().parents[1] / "src" / "heizung" / "auffaelligkeiten"
HANDBUCH = REPO / "frontend" / "content" / "handbuch"

#: Die Schluesselwoerter, deren Werte ein Mensch zu lesen bekommt.
SICHTBAR = frozenset({"titel", "befund", "text", "ziel"})

#: ``ae``/``oe``/``ue`` als Ersatz fuer einen Umlaut — aber nur, wenn
#: davor kein Vokal und kein ``q`` steht. Sonst faengt das Muster
#: „Quelle", „neuer", „teuer", „Steuerung" und „genauer" mit, und eine
#: Ausnahmeliste muesste halb Deutsch enthalten. Die Einschraenkung
#: kostet nichts: ein Umlaut-Ersatz steht nie hinter einem Vokal.
UMLAUT_ERSATZ = re.compile(
    r"[A-Za-zÄÖÜäöüß]*"
    # Am Wortanfang gross: „Uebersteuerung", „Aenderung", „Oeffnung".
    # Diese Form braucht einen eigenen Zweig, weil die Einschraenkung
    # unten das grosse ``U`` selbst als Vokal liest und den Treffer
    # sonst verschluckt — genau daran ist die erste Fassung dieses
    # Waechters an „Uebersteuerung" vorbeigelaufen.
    r"(?:(?<![A-Za-zÄÖÜäöüß])[AOU]e|(?<![aeiouqAEIOUQ])(?:ae|oe|ue))"
    r"[A-Za-zÄÖÜäöüß]*"
)

#: ``ss`` statt ``ß`` braucht eine **Wortliste** und kein Muster, und das
#: ist keine Bequemlichkeit: ob ``ss`` richtig ist, entscheidet die Laenge
#: des Vokals davor („muss", „lassen", „Kessel", „Adresse" sind richtig;
#: „Mass", „schliesst", „gross" sind es nicht). Das sieht man einem Wort
#: nicht an, und ein Muster ueber alle ``ss`` waere ein Waechter, den
#: niemand gruen bekommt — also einer, den jemand abschaltet.
SS_ERSATZ = re.compile(
    r"\b(?:gross\w*|groess\w*|schliess\w*|heiss\w*|Mass|Masse|Strasse\w*|"
    r"aussen\w*|Aussen\w*|draussen|weiss\w*|Fuss\w*|fliess\w*|giess\w*|"
    r"reiss\w*|beiss\w*|stoss\w*|gruess\w*)\b"
)

#: Echte Woerter, die das Muster trotzdem trifft. Kurz zu halten war der
#: Zweck der Einschraenkung oben; wer hier etwas eintraegt, prueft erst,
#: ob es wirklich ein Wort und kein Versehen ist.
ECHTE_WOERTER = frozenset(
    {
        "aktuell",
        "aktuelle",
        "aktuellen",
        "aktueller",
        "aktuelles",
        "duell",
        "individuell",
        "individuelle",
        "manuell",
        "manuelle",
        "manuellen",
        "manueller",
        "manuelles",
        "statue",
        "visuell",
        "zuerst",
        "israel",
        "poesie",
        "koexistenz",
    }
)


def _ersatzschreibungen(text: str) -> list[str]:
    """Die Woerter in ``text``, die einen Umlaut oder ein ß ersetzen."""
    gefunden = [m.group(0) for m in UMLAUT_ERSATZ.finditer(text)]
    gefunden += [m.group(0) for m in SS_ERSATZ.finditer(text)]
    return [w for w in gefunden if w.lower() not in ECHTE_WOERTER]


def _sichtbare_texte() -> Iterator[tuple[str, int, str]]:
    """Jeder sichtbare Textbaustein des Pakets, mit Datei und Zeile."""
    for pfad in sorted(PAKET.rglob("*.py")):
        quelle = pfad.read_text(encoding="utf-8")
        for knoten in ast.walk(ast.parse(quelle)):
            if not isinstance(knoten, ast.Call):
                continue
            for kw in knoten.keywords:
                if kw.arg not in SICHTBAR:
                    continue
                for teil in ast.walk(kw.value):
                    if isinstance(teil, ast.Constant) and isinstance(teil.value, str):
                        yield pfad.name, teil.lineno, teil.value


def test_der_waechter_findet_eine_ersatzschreibung() -> None:
    """Erst die Probe am Waechter selbst.

    Ein Waechter, der nie anschlaegt, sieht aus wie ein gruener Test
    (§5.55). Die Woerter hier sind genau die, die der Betreiber am
    10.12.2026 auf dem Produktivstand gelesen hat.
    """
    for wort in (
        "Gaeste",
        "Suedseite",
        "fuer",
        "Raeume",
        "Waerme",
        "Kuehlt",
        "frueh",
        "schliesst",
        "Mass",
        "koennen",
        "hoechstens",
        "Uebersteuerung",
        "laeuft",
        "ueber",
        "pruefen",
        "Kaelte",
        "ungewoehnlich",
        "Baeder",
        "Ueberschuss",
        "Aenderung",
        "Oeffnung",
    ):
        assert _ersatzschreibungen(f"Satz mit {wort} darin") == [wort], wort

    # Und er schweigt bei echten Woertern — sonst waere er unbenutzbar.
    for wort in (
        "dass",
        "muss",
        "lassen",
        "Kessel",
        "Adresse",
        "Messwerte",
        "Steuerung",
        "Quelle",
        "neuer",
        "teuer",
        "genauer",
        "Dauer",
        "aktuell",
        "manuell",
        "zuerst",
        "Prozess",
        "Aussage",
    ):
        assert _ersatzschreibungen(f"Satz mit {wort} darin") == [], wort


def test_sichtbare_regeltexte_tragen_echte_umlaute() -> None:
    funde = [
        f"{datei}:{zeile} — {', '.join(woerter)}"
        for datei, zeile, text in _sichtbare_texte()
        if (woerter := _ersatzschreibungen(text))
    ]
    assert funde == [], "Ersatzschreibung in sichtbarem Text:\n" + "\n".join(funde)


def test_das_handbuch_traegt_echte_umlaute() -> None:
    """Dasselbe fuer die Artikel — sie sind reiner Text, also reine Prosa.

    Das Handbuch ist die zweite Stelle, an der der Betreiber liest, und
    Goldene Regel 13 zieht es mit jeder Oberflaechen-Aenderung nach. Ein
    Artikel mit „Baeder" im Raumtyp-Text war der Fund vom 10.12.2026.
    """
    funde = []
    for pfad in sorted(HANDBUCH.glob("*.md")):
        for nr, zeile in enumerate(pfad.read_text(encoding="utf-8").splitlines(), 1):
            if woerter := _ersatzschreibungen(zeile):
                funde.append(f"{pfad.name}:{nr} — {', '.join(woerter)}")
    assert funde == [], "Ersatzschreibung im Handbuch:\n" + "\n".join(funde)


@pytest.mark.parametrize(
    ("wert", "stellen", "erwartet"),
    [
        (Decimal("8.00"), 1, "8"),
        (Decimal("8.50"), 1, "8,5"),
        (Decimal("0.85"), 2, "0,85"),
        (Decimal("0.846"), 2, "0,85"),
        (Decimal("4.20"), 1, "4,2"),
        (Decimal("-5.0"), 1, "-5"),
        (Decimal("0.0"), 1, "0"),
        (Decimal("100"), 1, "100"),
        (Decimal("2.90"), 1, "2,9"),
        (21, 1, "21"),
    ],
)
def test_zahl_schreibt_deutsch(wert: Decimal | int, stellen: int, erwartet: str) -> None:
    assert zahl(wert, stellen=stellen) == erwartet


def test_zahl_schreibt_grosse_werte_nicht_als_exponent() -> None:
    """``normalize`` macht aus 100 ein ``1E+2`` — die Falle in ``zahl``."""
    assert zahl(Decimal("100.0")) == "100"
    assert zahl(Decimal("1000")) == "1000"


def test_dauer_kennt_den_singular() -> None:
    assert dauer(Decimal("1.0")) == "1 Stunde"
    assert dauer(Decimal("8.00")) == "8 Stunden"
    assert dauer(Decimal("12.5")) == "12,5 Stunden"
    assert dauer(2) == "2 Stunden"


def test_kelvin_und_grad_gehen_durch_dieselbe_stelle() -> None:
    """Sonst steht in der einen Einheit ein Komma und in der anderen nicht."""
    assert kelvin(Decimal("1.50")) == "1,5 K"
    assert kelvin(Decimal("2.0")) == "2 K"
    assert grad(Decimal("21.50")) == "21,5 Grad"
    assert grad(Decimal("21.0")) == "21 Grad"


# ---------------------------------------------------------------------------
# Die Zahlen in den echten Texten — die Mutationsprobe zu ``helfer.zahl``
# ---------------------------------------------------------------------------

#: Datumsangaben („05.12.", „01.12.2026"). Kommen **vor** der Pruefung
#: heraus: „01.12.2026" enthaelt mit „2.2" eine Gruppe, die von einer
#: Dezimalzahl nicht zu unterscheiden ist, solange man nur drei Zeichen
#: ansieht — ein Blick nach vorn reicht hier nicht.
DATUM = re.compile(r"\b\d{1,2}\.\d{1,2}\.(?:\d{2,4})?")

#: Eine Ziffer, ein Punkt, eine Ziffer. Das Muster, das der Betreiber
#: gemeldet hat („8.00 Stunden", „0.85 Grad je Stunde", „4.2-fache").
DEZIMALPUNKT = re.compile(r"\d\.\d")


def _texte(befund: object) -> list[str]:
    """Titel, Befund, Vorschlagssatz und Ziel eines Befundes."""
    return [
        befund.titel,  # type: ignore[attr-defined]
        befund.befund,  # type: ignore[attr-defined]
        befund.vorschlag.text,  # type: ignore[attr-defined]
        befund.vorschlag.ziel or "",  # type: ignore[attr-defined]
    ]


def _ohne_dezimalpunkt(befunde: list[object]) -> None:
    for b in befunde:
        for text in _texte(b):
            assert DEZIMALPUNKT.search(DATUM.sub(" ", text)) is None, text


def _belegte_stunde(room_id: int, tag: int = 1) -> list[object]:
    return [stunde(room_id, wann(tag, 12), ist="22.0", soll="22.0", belegt=6)]


def test_regel7_schreibt_stunden_ohne_nachkommastellen() -> None:
    """Der gemeldete Fall: „im Median 8.00 Stunden vor der Ankunft".

    Das ist die Probe, die rot wird, sobald jemand ``dauer`` wieder gegen
    ein nacktes ``{mitte}`` tauscht.
    """
    settings = get_settings()
    ankunft = wann(3, 14)
    vorlauf = int(settings.vorheiz_vorlauf_h) + 3
    ergebnis = zu_frueh_vorgeheizt.pruefe(
        lage(
            zimmer=[zimmer(1)],
            stunden=stundenreihe(
                1,
                ankunft - timedelta(hours=vorlauf),
                vorlauf,
                ist="22.0",
                soll="22.0",
            ),
            aufenthalte=[aufenthalt(1, ankunft, wann(5, 11), nummer=1)],
        )
    )

    assert len(ergebnis) == 1
    assert f"{vorlauf} Stunden vor der Ankunft" in ergebnis[0].befund
    assert "8.00" not in ergebnis[0].befund
    _ohne_dezimalpunkt(list(ergebnis))


def test_regel13_schreibt_die_abkuehlrate_mit_komma() -> None:
    """„0,85 Grad je Stunde" — zwei Stellen, Komma, und der Faktor dazu."""
    kalt = stundenreihe(1, wann(2, 1), 4, ist="22.0", ist_schritt="-2.0", soll="18.0", ventil=0)
    warm = [
        s
        for i in (2, 3)
        for s in stundenreihe(
            i, wann(2, 1), 4, ist="22.0", ist_schritt="-0.5", soll="18.0", ventil=0
        )
    ]
    ergebnis = kuehlt_schnell_aus.pruefe(
        lage(zimmer=[zimmer(i) for i in (1, 2, 3)], stunden=kalt + warm)
    )

    assert len(ergebnis) == 1
    assert "2 Grad je Stunde" in ergebnis[0].befund
    assert "das 4-fache" in ergebnis[0].befund
    _ohne_dezimalpunkt(list(ergebnis))


def test_regel6_schreibt_die_frostgrenze_mit_komma() -> None:
    settings = get_settings()
    frost = str(settings.frost_grenze_c - 1)
    mild = str(settings.mild_grenze_c + 3)
    ergebnis = kaelte_hoch.pruefe(
        lage(
            zimmer=[zimmer(1)],
            stunden=_belegte_stunde(1),
            aussentage={
                ortstag(1): aussentag(ortstag(1), frost),
                ortstag(2): aussentag(ortstag(2), frost),
                ortstag(4): aussentag(ortstag(4), mild),
                ortstag(5): aussentag(ortstag(5), mild),
            },
            drehungen=[
                drehung(1, wann(1, 16), neu="23.0"),
                drehung(1, wann(1, 18), neu="23.0"),
                drehung(1, wann(2, 16), neu="23.0"),
                drehung(1, wann(2, 18), neu="23.0"),
                drehung(1, wann(4, 16), neu="23.0"),
            ],
        )
    )

    assert len(ergebnis) == 1
    assert f"(unter {zahl(settings.frost_grenze_c)} Grad)" in ergebnis[0].befund
    assert "das 4-fache je Tag" in ergebnis[0].befund
    _ohne_dezimalpunkt(list(ergebnis))


def test_regel18_schreibt_die_spannung_mit_komma() -> None:
    settings = get_settings()
    schwach = str(settings.battery_ok_min_v - Decimal("0.1"))
    anzahl = settings.batterie_sammeltausch_min
    ergebnis = batterien_schwach.pruefe(
        lage(
            zimmer=[zimmer(i) for i in range(1, anzahl + 1)],
            batterien={i: batterie(schwach) for i in range(1, anzahl + 1)},
        )
    )

    assert len(ergebnis) == 1
    assert f"{zahl(settings.battery_ok_min_v)} Volt" in ergebnis[0].befund
    _ohne_dezimalpunkt(list(ergebnis))


def test_regel5_nennt_so_viele_zimmer_wie_sie_auflistet() -> None:
    """Zahl und Liste muessen zusammenpassen.

    Befund des Betreibers vom 10.12.2026: „Nordseite friert" nannte elf
    Zimmer und listete acht. Die elf war die Grundmenge der Gruppe, die
    acht die Zimmer, in denen wirklich gedreht wurde — zwei richtige
    Zahlen, die nebeneinander wie ein Widerspruch aussehen. Der Satz sagt
    jetzt „in 2 von 3 belegten Zimmern", und die 2 ist die Laenge der
    Liste.
    """
    nord = [zimmer(i, richtung=Orientation.NORTH) for i in (1, 2, 3)]
    sued = [zimmer(i, richtung=Orientation.SOUTH) for i in (4, 5)]
    stunden = [s for i in (1, 2, 3, 4, 5) for s in _belegte_stunde(i)]
    ergebnis = richtung_friert.pruefe(
        lage(
            zimmer=nord + sued,
            stunden=stunden,
            drehungen=[
                drehung(1, wann(1, 16), neu="23.0"),
                drehung(1, wann(2, 16), neu="23.0"),
                drehung(2, wann(2, 17), neu="23.0"),
                drehung(2, wann(3, 17), neu="23.0"),
                drehung(4, wann(3, 18), neu="23.0"),
            ],
        )
    )

    assert len(ergebnis) == 1
    b = ergebnis[0]
    assert len(b.betroffene) == b.zimmer == 2
    assert f"in {len(b.betroffene)} von {b.zimmer_gesamt} belegten" in b.befund
    # Und der Vorschlag nennt keine Einstellung, die es nicht gibt.
    assert "Sollwert für die Zimmer" not in b.vorschlag.text
    assert b.vorschlag.text.startswith("Soll der betroffenen Zimmer anheben")
    assert b.vorschlag.ziel == "Soll je Zimmer"
    _ohne_dezimalpunkt(list(ergebnis))


# ---------------------------------------------------------------------------
# Jeder Vorschlag mit Marke braucht ein erreichbares Ziel
# ---------------------------------------------------------------------------

ZIEL_TS = REPO / "frontend" / "src" / "lib" / "analyse" / "ziel.ts"
APP = REPO / "frontend" / "src" / "app"


def _marken_der_regeln() -> set[str]:
    """Jede ``ZielArt``, die irgendeine Regel setzt — aus dem Syntaxbaum.

    Nicht ueber einen Lauf aller zwanzig Regeln: dafuer braeuchte jede
    eine eigene Datenlage, und eine Regel, die in diesem Test nicht
    feuert, waere stillschweigend ungeprueft. Der Quellcode sagt
    vollstaendig, welche Marken vorkommen.
    """
    marken: set[str] = set()
    for pfad in sorted(PAKET.rglob("*.py")):
        for knoten in ast.walk(ast.parse(pfad.read_text(encoding="utf-8"))):
            if (
                isinstance(knoten, ast.Attribute)
                and isinstance(knoten.value, ast.Name)
                and knoten.value.id == "ZielArt"
            ):
                marken.add(knoten.attr)
    return marken


def _faelle_der_oberflaeche() -> dict[str, str]:
    """``{"zimmer": "/zimmer/${id}", …}`` aus ``lib/analyse/ziel.ts``."""
    quelle = ZIEL_TS.read_text(encoding="utf-8")
    faelle: dict[str, str] = {}
    offen: list[str] = []
    for zeile in quelle.splitlines():
        if (m := re.search(r'case "([a-z_]+)":', zeile)) is not None:
            offen.append(m.group(1))
            continue
        if offen and (m := re.search(r'return (?:[^`"\']*)[`"\']([^`"\']+)[`"\']', zeile)):
            for wert in offen:
                faelle[wert] = m.group(1)
            offen = []
    return faelle


def _seite_existiert(pfad: str) -> bool:
    """Ob ein Pfad der Oberflaeche eine Seite im ``app``-Baum hat."""
    ohne_frage = pfad.split("?")[0].strip("/")
    verzeichnis = APP
    for teil in ohne_frage.split("/"):
        if not teil:
            continue
        if teil.startswith("${"):
            # Ein dynamisches Segment: der Ordnername steht in Klammern
            # und heisst nicht wie die Variable (``[id]``, ``[device_id]``).
            kinder = [k for k in verzeichnis.iterdir() if k.is_dir() and k.name.startswith("[")]
            if len(kinder) != 1:
                return False
            verzeichnis = kinder[0]
            continue
        verzeichnis = verzeichnis / teil
        if not verzeichnis.is_dir():
            return False
    return (verzeichnis / "page.tsx").is_file()


def test_jede_marke_der_regeln_hat_einen_fall_in_der_oberflaeche() -> None:
    faelle = _faelle_der_oberflaeche()
    from heizung.auffaelligkeiten.basis import ZielArt

    fehlend = {m for m in _marken_der_regeln() if ZielArt[m].value not in faelle}
    assert fehlend == set(), (
        f"Diese Marken setzt eine Regel, aber ziel.ts kennt sie nicht: {sorted(fehlend)} "
        f"(bekannt: {sorted(faelle)})"
    )


def test_jede_marke_des_datenmodells_hat_einen_fall() -> None:
    """Auch die, die heute keine Regel setzt.

    Sonst ist der Knopf fuer die **naechste** Regel still weg: ``ziel.ts``
    faellt bei einer unbekannten Marke bewusst auf ``null`` zurueck, und
    das ist als Rueckfall richtig und als Dauerzustand falsch.
    """
    from heizung.auffaelligkeiten.basis import ZielArt

    faelle = _faelle_der_oberflaeche()
    fehlend = {z.value for z in ZielArt} - set(faelle)
    assert fehlend == set(), f"ohne Fall in ziel.ts: {sorted(fehlend)}"


def test_jedes_ziel_zeigt_auf_eine_seite_die_es_gibt() -> None:
    funde = [
        f"{marke} -> {pfad}"
        for marke, pfad in sorted(_faelle_der_oberflaeche().items())
        if not _seite_existiert(pfad)
    ]
    assert funde == [], "Knopf ins Leere:\n" + "\n".join(funde)


def test_die_reiter_im_ziel_gibt_es_auf_der_seite() -> None:
    """``?reiter=zeiten`` muss die Seite auch lesen.

    Der Pfad allein genuegt nicht: landet man auf der richtigen Seite,
    aber auf dem falschen Reiter, ist der Knopf eine Abkuerzung, die
    nicht abkuerzt — und genau dafuer traegt ``ziel.ts`` den Parameter.
    """
    for marke, pfad in sorted(_faelle_der_oberflaeche().items()):
        if "?" not in pfad:
            continue
        frage = pfad.split("?", 1)[1]
        name, _, wert = frage.partition("=")
        seite = APP / pfad.split("?")[0].strip("/") / "page.tsx"
        quelle = seite.read_text(encoding="utf-8")
        assert f'"{name}"' in quelle, f"{marke}: {seite.name} liest kein {name}"
        assert f'"{wert}"' in quelle, f"{marke}: {seite.name} kennt kein {name}={wert}"

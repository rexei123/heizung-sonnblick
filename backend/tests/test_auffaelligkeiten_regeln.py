"""Die zwanzig Regeln, je einzeln (Spezifikation C, 05.12.2026).

Ein Test je Regel fuer den Fall, den sie **finden** soll, und einer fuer
den Nachbarfall, den sie **nicht** finden darf. Der zweite ist der
wichtigere: eine Regel, die immer meldet, ist so wertlos wie eine, die
nie meldet (Paragraph 5.79).

Ohne Datenbank — die Regeln sind reine Funktionen ueber die
``Datenlage``, und die baut ``tests.bausteine_auffaelligkeiten`` im
Arbeitsspeicher. Dass das **Laden** stimmt, prueft
``test_auffaelligkeiten_dienst`` gegen Postgres; hier geht es um die
Aussagen.

Die Schwellen stehen **nicht** in diesem File. Jeder Test liest sie aus
``get_settings()`` und baut seine Zahlen daran — sonst muesste jemand,
der eine Schwelle verstellt, zwanzig Tests nachziehen, und der erste
vergessene waere ein gruener Test, der nichts mehr prueft (§5.59, die
Probe „anderes Datum, anderer Wert").
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import timedelta
from decimal import Decimal

import pytest

from heizung.auffaelligkeiten import registry
from heizung.auffaelligkeiten.basis import Kategorie, Regel, Umfang, Vorschlag, ZielArt
from heizung.auffaelligkeiten.datenlage import (
    Aufenthalt,
    Datenlage,
    Geraetestunde,
    Zimmer,
    Zimmerstunde,
)
from heizung.auffaelligkeiten.regeln import (
    anreise_kalt,
    batterien_schwach,
    etage_morgens_kalt,
    frei_ventil_offen,
    frei_zu_warm,
    heizbedarf_hoch,
    kaelte_hoch,
    kuehlt_schnell_aus,
    lueften_reinigung,
    nach_abreise_warm,
    nachts_runter,
    panel_dauernd_ein,
    richtung_friert,
    tags_hoch,
    tags_runter,
    thermostate_gegeneinander,
    ventil_am_limit,
    ventile_zu_warm,
    zimmer_immer_hoch,
    zu_frueh_vorgeheizt,
)
from heizung.config import get_settings
from heizung.models.enums import Orientation
from tests.bausteine_auffaelligkeiten import (
    aufenthalt,
    aussentag,
    batterie,
    drehung,
    geraetestunde,
    haustag,
    lage,
    ortstag,
    relaisstunde,
    relaiszone,
    signatur,
    signaturpunkt,
    stunde,
    stundenreihe,
    ventilzeile,
    wann,
    zimmer,
)


@pytest.fixture(autouse=True)
def _vorgaben(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Die Vorgabe-Schwellen, unabhaengig von der Umgebung des Laeufers.

    Ein ``.env`` auf dem Rechner, der die Tests laeuft, darf die Aussagen
    hier nicht verschieben. Die Werte selbst liest jeder Test aus den
    Settings; gesichert ist nur, dass es die Vorgaben sind.
    """
    monkeypatch.setenv("ENVIRONMENT", "test")
    monkeypatch.setenv("ALLOW_DEFAULT_SECRETS", "1")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _belegte_stunde(room_id: int, tag_offset: int = 1) -> list[Zimmerstunde]:
    """Eine belegte Stunde — damit das Zimmer als belegt gilt.

    ``belegte_zimmer`` kommt aus den Messwerten und nicht aus
    ``room.status`` (``Datenlage.belegte_zimmer``). Ein Zimmer ohne eine
    einzige belegte Stunde ist fuer die Gruppen-Regeln nicht vorhanden —
    das ist der haeufigste Grund, warum ein neuer Test „nichts findet".
    """
    return [stunde(room_id, wann(tag_offset, 12), ist="22.0", soll="22.0", belegt=6)]


# ---------------------------------------------------------------------------
# Die Registry selbst
# ---------------------------------------------------------------------------


def test_die_registry_ist_vollstaendig_und_ohne_doppel() -> None:
    """Zwanzig Regeln, Nummern 1 bis 20, jede genau einmal.

    Die Nummern sind die Sprache, in der das Handbuch und der Betreiber
    ueber die Regeln sprechen (``registry``-Modulkopf). Eine doppelte
    Nummer waere zweimal „Regel 7", eine fehlende eine Luecke, die
    niemand sieht.
    """
    nummern = sorted(r.nummer for r in registry.REGELN)
    assert nummern == list(range(1, 21))
    schluessel = [r.schluessel for r in registry.REGELN]
    assert len(set(schluessel)) == len(schluessel)
    assert all(r.titel for r in registry.REGELN)


def test_die_tipp_nummern_zeigen_auf_vorhandene_regeln() -> None:
    vorhanden = {r.nummer for r in registry.REGELN}
    assert vorhanden >= registry.TIPP_NUMMERN
    assert set(registry.TIPP_NUMMERN) == {1, 3, 4, 5, 7, 8, 16}


def test_nur_zwei_regeln_brauchen_wetter() -> None:
    """Regel 6 und 20 — und sonst keine.

    Die Unterscheidung entscheidet, was „sammelt Daten" sagt
    (``dienst``). Eine Regel, die ohne Not auf Wetter wartet, ist in den
    ersten zwei Wochen stumm, ohne es zu muessen.
    """
    assert {r.nummer for r in registry.REGELN if r.braucht_wetter} == {6, 20}


def test_eine_unbekannte_regel_ist_kein_fehler() -> None:
    assert registry.nach_schluessel("gibt_es_nicht") is None
    assert registry.nach_schluessel("tags_hoch") is tags_hoch.REGEL


def test_eine_marke_mit_kennung_verlangt_eine_kennung() -> None:
    """``ZIMMER`` und ``GERAET`` zeigen auf eines — ohne Kennung auf nichts.

    Geprueft wird die Zusicherung in ``Vorschlag.__post_init__`` und nicht
    jede Regel einzeln: sie gilt fuer alle, auch fuer die einundzwanzigste.
    Ohne sie entstuende in der Oberflaeche ein Pfad wie
    ``/zimmer/undefined`` — ein Knopf, der aussieht wie einer.
    """
    with pytest.raises(ValueError, match="ohne ziel_id"):
        Vorschlag(text="x", ziel_art=ZielArt.ZIMMER)
    with pytest.raises(ValueError, match="ohne ziel_id"):
        Vorschlag(text="x", ziel_art=ZielArt.GERAET)


def test_eine_kennung_ohne_passende_marke_ist_ein_fehler() -> None:
    """Die Gegenrichtung, und sie ist die leisere.

    Eine Kennung an ``RAUMTYPEN`` oder ``ZEITEN`` wuerde niemand lesen:
    diese Seiten zeigen alles. Sie waere eine Zusicherung, die keine
    Seite haelt — und faellt erst auf, wenn jemand sich darauf verlaesst
    (Paragraph 5.77).
    """
    with pytest.raises(ValueError, match="ohne passende ziel_art"):
        Vorschlag(text="x", ziel_art=ZielArt.RAUMTYPEN, ziel_id=3)
    with pytest.raises(ValueError, match="ohne passende ziel_art"):
        Vorschlag(text="x", ziel_id=3)


@pytest.mark.parametrize("regel", registry.REGELN, ids=lambda r: r.schluessel)
def test_jede_regel_vertraegt_eine_leere_datenlage(regel: Regel) -> None:
    """Kein Haus, keine Messwerte, kein Wetter — und kein Absturz.

    Das ist der Zustand eines frischen Systems, und er ist der
    wahrscheinlichste: zwischen Migration und erstem Uplink liegen
    Minuten, in denen jemand den Reiter oeffnet.
    """
    assert regel.pruefe(lage()) == []


# ---------------------------------------------------------------------------
# Regeln 1 bis 3: der Drehring
# ---------------------------------------------------------------------------


def _zwei_suiten() -> tuple[list[Zimmer], list[Zimmerstunde]]:
    zimmerliste = [
        zimmer(1, raumtyp="Suite", raumtyp_id=2),
        zimmer(2, raumtyp="Suite", raumtyp_id=2),
    ]
    stunden = _belegte_stunde(1) + _belegte_stunde(2)
    return zimmerliste, stunden


def test_regel1_tagsueber_hochgedreht() -> None:
    zimmerliste, stunden = _zwei_suiten()
    ergebnis = tags_hoch.pruefe(
        lage(
            zimmer=zimmerliste,
            stunden=stunden,
            drehungen=[
                drehung(1, wann(1, 16), neu="23.0", damals="22.0"),
                drehung(2, wann(2, 17), neu="23.0", damals="22.0"),
            ],
        )
    )

    assert len(ergebnis) == 1
    befund = ergebnis[0]
    assert befund.schluessel == "tags_hoch:Suite"
    assert befund.zimmer == 2
    assert befund.zimmer_gesamt == 2
    assert befund.anteil_pct == 100
    assert befund.umfang is Umfang.GRUPPE
    assert befund.kategorie is Kategorie.KOMFORT
    # Der Vorschlag nennt ein Wertepaar: eine Richtung ueberwiegt klar,
    # und der Raumtyp hat einen einheitlichen Sollwert.
    assert befund.vorschlag.alt == Decimal("22.0")
    assert befund.vorschlag.neu == Decimal("23.0")
    assert befund.zahlen["dominanz_pct"] == "100"
    # Der Knopf fuehrt auf die Raumtypen-Seite, ohne Kennung: dort
    # steht der Komfort-Sollwert, den der Vorschlag meint.
    assert befund.vorschlag.ziel_art is ZielArt.RAUMTYPEN
    assert befund.vorschlag.ziel_id is None


def test_regel1_zaehlt_nachtdrehungen_nicht_mit() -> None:
    zimmerliste, stunden = _zwei_suiten()
    nachts = lage(
        zimmer=zimmerliste,
        stunden=stunden,
        drehungen=[
            drehung(1, wann(1, 23), neu="23.0", nacht=True),
            drehung(2, wann(2, 23), neu="23.0", nacht=True),
        ],
    )
    assert tags_hoch.pruefe(nachts) == []


def test_regel2_tagsueber_runtergedreht() -> None:
    zimmerliste, stunden = _zwei_suiten()
    ergebnis = tags_runter.pruefe(
        lage(
            zimmer=zimmerliste,
            stunden=stunden,
            drehungen=[
                drehung(1, wann(1, 16), neu="21.0", damals="22.0"),
                drehung(2, wann(2, 17), neu="21.0", damals="22.0"),
            ],
        )
    )

    assert len(ergebnis) == 1
    assert ergebnis[0].kategorie is Kategorie.SPAREN
    # Vorzeichen -1: der Vorschlag senkt.
    assert ergebnis[0].vorschlag.neu == Decimal("21.0")


def test_regel3_nachts_runtergedreht_nennt_kein_wertepaar() -> None:
    """Der Absenkwert steht in einer Kette, die die Regel nicht laedt.

    Deshalb Befund und Vorschlag, aber **kein** ``alt -> neu``: eine Zahl
    waere hier erfunden (``_drehungen.soll_der_gruppe``, ``nachts``).
    """
    zimmerliste, stunden = _zwei_suiten()
    ergebnis = nachts_runter.pruefe(
        lage(
            zimmer=zimmerliste,
            stunden=stunden,
            drehungen=[
                drehung(1, wann(1, 23), neu="20.0", nacht=True),
                drehung(2, wann(2, 2), neu="20.0", nacht=True),
            ],
        )
    )

    assert len(ergebnis) == 1
    assert ergebnis[0].vorschlag.alt is None
    assert ergebnis[0].vorschlag.neu is None
    assert "Nachtabsenkung" in ergebnis[0].vorschlag.text


def test_eine_drehung_ohne_tageszeit_zaehlt_in_keiner_regel() -> None:
    """Zimmer mit Tagesplan: ``nacht is None`` — und das faellt nicht dem Tag zu.

    Die Steuerung liest fuer diese Zimmer kein Nachtfenster, eine
    Einteilung waere also geraten (``datenlage.Gastdrehung``). Beide
    Regeln muessen leer bleiben, nicht nur eine.
    """
    zimmerliste = [
        zimmer(1, raumtyp="Suite", raumtyp_id=2, hat_tagesplan=True),
        zimmer(2, raumtyp="Suite", raumtyp_id=2, hat_tagesplan=True),
    ]
    ohne_tageszeit = lage(
        zimmer=zimmerliste,
        stunden=_belegte_stunde(1) + _belegte_stunde(2),
        drehungen=[
            drehung(1, wann(1, 16), neu="21.0", nacht=None),
            drehung(2, wann(2, 23), neu="21.0", nacht=None),
        ],
    )
    assert tags_runter.pruefe(ohne_tageszeit) == []
    assert nachts_runter.pruefe(ohne_tageszeit) == []


def test_bei_beiden_richtungen_gibt_es_keinen_befund() -> None:
    """Halb hoch, halb runter: **kein** Befund (09.12.2026).

    Bis dahin blieb der Befund sichtbar und nur der Vorschlag entfiel
    („Kein Vorschlag: es wird in beide Richtungen gedreht"). Auf dem
    Produktivstand waren das zwei von vier Drehungs-Karten, und beide
    sagten dem Betreiber: hier ist etwas, aber es ist nichts zu tun. Das
    ist keine Auffaelligkeit, sondern die Beschreibung verschiedener
    Gaeste — die Karte liess sich nur wegklicken
    (``_drehungen.befunde``, Entscheidung des Betreibers).
    """
    zimmerliste = [zimmer(i, raumtyp="Suite", raumtyp_id=2) for i in (1, 2)]
    stunden = _belegte_stunde(1) + _belegte_stunde(2)
    lage_beide = lage(
        zimmer=zimmerliste,
        stunden=stunden,
        drehungen=[
            drehung(1, wann(1, 16), neu="23.0", damals="22.0"),
            drehung(2, wann(2, 17), neu="21.0", damals="22.0"),
        ],
    )

    assert tags_hoch.pruefe(lage_beide) == []
    # Und die Gegenrichtung sagt dasselbe: 50 zu 50 ist in **beiden**
    # Lesarten keine Mehrheit, und zwar in derselben Rechnung.
    assert tags_runter.pruefe(lage_beide) == []


def test_eine_deutliche_mehrheit_bleibt_ein_befund() -> None:
    """Drei von vier in eine Richtung: 75 Prozent, also ueber der Grenze.

    Die Gegenprobe zum Test darueber — ohne sie wuerde eine Schwelle von
    100 Prozent genauso gruen aussehen (``auffaellig_richtung_dominanz_pct``,
    Vorgabe 70).
    """
    zimmerliste = [zimmer(i, raumtyp="Suite", raumtyp_id=2) for i in (1, 2, 3, 4)]
    stunden = sum((_belegte_stunde(i) for i in (1, 2, 3, 4)), [])
    ergebnis = tags_hoch.pruefe(
        lage(
            zimmer=zimmerliste,
            stunden=stunden,
            drehungen=[
                drehung(1, wann(1, 16), neu="23.0", damals="22.0"),
                drehung(2, wann(1, 16), neu="23.0", damals="22.0"),
                drehung(3, wann(2, 17), neu="23.0", damals="22.0"),
                drehung(4, wann(2, 17), neu="21.0", damals="22.0"),
            ],
        )
    )

    assert len(ergebnis) == 1
    assert ergebnis[0].zahlen["dominanz_pct"] == "75"
    assert ergebnis[0].vorschlag.alt == Decimal("22.0")


def test_ein_leeres_zimmer_ist_kein_nenner() -> None:
    """Der Nenner sind die **belegten** Zimmer der Gruppe.

    Ein Raumtyp mit zwei belegten Zimmern, in denen gedreht wurde, ist
    ein Befund — auch wenn dreissig leere daneben stehen (``sammle``).
    """
    zimmerliste = [zimmer(i, raumtyp="Suite", raumtyp_id=2) for i in range(1, 11)]
    ergebnis = tags_hoch.pruefe(
        lage(
            zimmer=zimmerliste,
            stunden=_belegte_stunde(1) + _belegte_stunde(2),
            drehungen=[
                drehung(1, wann(1, 16), neu="23.0"),
                drehung(2, wann(2, 17), neu="23.0"),
            ],
        )
    )

    assert len(ergebnis) == 1
    assert ergebnis[0].zimmer_gesamt == 2, "zehn Zimmer, zwei belegt"


# ---------------------------------------------------------------------------
# Regel 4: ein Zimmer wird immer hochgedreht
# ---------------------------------------------------------------------------


def _drei_gaeste() -> list[Aufenthalt]:
    return [
        aufenthalt(1, wann(1, 14), wann(2, 11), nummer=1),
        aufenthalt(1, wann(2, 14), wann(3, 11), nummer=2),
        aufenthalt(1, wann(3, 14), wann(4, 11), nummer=3),
    ]


def _vier_gaeste() -> list[Aufenthalt]:
    return [*_drei_gaeste(), aufenthalt(1, wann(4, 14), wann(5, 11), nummer=4)]


def test_regel4_drei_gaeste_nacheinander() -> None:
    settings = get_settings()
    ergebnis = zimmer_immer_hoch.pruefe(
        lage(
            zimmer=[zimmer(1)],
            aufenthalte=_drei_gaeste(),
            drehungen=[
                drehung(1, wann(1, 20), neu="24.0", damals="22.0"),
                drehung(1, wann(2, 20), neu="24.0", damals="22.0"),
                drehung(1, wann(3, 20), neu="24.0", damals="22.0"),
            ],
        )
    )

    assert len(ergebnis) == 1
    assert ergebnis[0].zahlen["gaeste_in_folge"] == str(settings.zimmer_gaeste_in_folge)
    assert ergebnis[0].umfang is Umfang.ZIMMER
    assert ergebnis[0].zimmer == 1


def test_regel4_ein_gast_ohne_drehung_bricht_die_kette() -> None:
    """„Drei nacheinander" ist eine Aussage ueber Verlaesslichkeit.

    Drei von zehn Gaesten koennten Zufall sein; drei hintereinander sind
    es nicht (``_laengste_kette``). Der mittlere Gast dreht hier nicht —
    damit ist die laengste Kette eins, nicht zwei.
    """
    ergebnis = zimmer_immer_hoch.pruefe(
        lage(
            zimmer=[zimmer(1)],
            aufenthalte=_drei_gaeste(),
            drehungen=[
                drehung(1, wann(1, 20), neu="24.0"),
                drehung(1, wann(3, 20), neu="24.0"),
            ],
        )
    )
    assert ergebnis == []


def test_regel4_die_kette_zaehlt_nicht_die_summe() -> None:
    """Drei Drehungen sind kein Befund, wenn eine davon abseits liegt.

    Der Test davor zeigt die Luecke, **unterscheidet aber nicht**: bei
    drei Aufenthalten bleibt auch eine Zaehlung ohne Ketten-Bruch unter
    der Schwelle, der Befund entfaellt also aus dem falschen Grund. Hier
    drehen **drei von vier** Gaesten — die Summe erreicht die Schwelle,
    die laengste Folge nicht (Gast 3 dreht nicht). Wer den Bruch in
    ``_laengste_kette`` entfernt, macht daraus einen Befund; dieser Test
    ist die Stelle, an der das auffaellt (Paragraph 5.59 — eine Probe mit
    einem anderen Wert).
    """
    ergebnis = zimmer_immer_hoch.pruefe(
        lage(
            zimmer=[zimmer(1)],
            aufenthalte=_vier_gaeste(),
            drehungen=[
                drehung(1, wann(1, 20), neu="24.0"),
                drehung(1, wann(2, 20), neu="24.0"),
                drehung(1, wann(4, 20), neu="24.0"),
            ],
        )
    )
    assert ergebnis == []


# ---------------------------------------------------------------------------
# Regel 5: eine Himmelsrichtung friert
# ---------------------------------------------------------------------------


def test_regel5_die_nordseite_friert() -> None:
    nord = [zimmer(i, richtung=Orientation.NORTH) for i in (1, 2)]
    sued = [zimmer(i, richtung=Orientation.SOUTH) for i in (3, 4)]
    stunden = [s for i in (1, 2, 3, 4) for s in _belegte_stunde(i)]
    ergebnis = richtung_friert.pruefe(
        lage(
            zimmer=nord + sued,
            stunden=stunden,
            drehungen=[
                drehung(1, wann(1, 16), neu="23.0"),
                drehung(1, wann(2, 16), neu="23.0"),
                drehung(2, wann(2, 17), neu="23.0"),
                drehung(2, wann(3, 17), neu="23.0"),
                drehung(3, wann(3, 18), neu="23.0"),
            ],
        )
    )

    assert [b.schluessel for b in ergebnis] == ["richtung_friert:N"]
    assert ergebnis[0].zimmer == 2, "zwei Nordzimmer haben gedreht"
    assert ergebnis[0].zimmer_gesamt == 2
    assert ergebnis[0].zahlen["rate_hier"] == "2.00"
    assert ergebnis[0].zahlen["rate_gegen"] == "0.50"
    # **Kein Knopf.** Einen Sollwert je Himmelsrichtung
    # gibt es nicht; die betroffenen Zimmer stehen als Liste da.
    assert ergebnis[0].vorschlag.ziel_art is None
    assert ergebnis[0].vorschlag.ziel_id is None


def test_regel5_gleiche_raten_sind_kein_befund() -> None:
    nord = [zimmer(1, richtung=Orientation.NORTH)]
    sued = [zimmer(2, richtung=Orientation.SOUTH)]
    ergebnis = richtung_friert.pruefe(
        lage(
            zimmer=nord + sued,
            stunden=_belegte_stunde(1) + _belegte_stunde(2),
            drehungen=[
                drehung(1, wann(1, 16), neu="23.0"),
                drehung(2, wann(1, 17), neu="23.0"),
            ],
        )
    )
    assert ergebnis == []


# ---------------------------------------------------------------------------
# Regel 6: bei Kaelte wird mehr hochgedreht
# ---------------------------------------------------------------------------


def test_regel6_frosttage_gegen_milde_tage() -> None:
    settings = get_settings()
    frost = str(settings.frost_grenze_c - 1)
    mild = str(settings.mild_grenze_c + 3)
    aussen = {
        ortstag(1): aussentag(ortstag(1), frost),
        ortstag(2): aussentag(ortstag(2), frost),
        ortstag(4): aussentag(ortstag(4), mild),
        ortstag(5): aussentag(ortstag(5), mild),
    }
    ergebnis = kaelte_hoch.pruefe(
        lage(
            zimmer=[zimmer(1)],
            stunden=_belegte_stunde(1),
            aussentage=aussen,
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
    assert ergebnis[0].zahlen["frosttage"] == "2"
    assert ergebnis[0].zahlen["milde_tage"] == "2"
    assert ergebnis[0].zahlen["rate_frost"] == "2.00"
    assert ergebnis[0].zahlen["rate_mild"] == "0.50"


def test_regel6_ein_frosttag_ohne_drehung_zaehlt_im_nenner() -> None:
    """Die Tage kommen aus dem Wetter, nicht aus den Drehungen.

    Sonst waere die Rate immer gleich hoch, egal wie viele kalte Tage es
    gab (``kaelte_hoch._lager``). Hier: vier Frosttage mit zusammen zwei
    Drehungen sind eine Rate von 0,5 — und damit kein Befund gegen eine
    milde Rate von 0,5.
    """
    settings = get_settings()
    frost = str(settings.frost_grenze_c - 1)
    mild = str(settings.mild_grenze_c + 3)
    aussen = {ortstag(i): aussentag(ortstag(i), frost) for i in (1, 2, 3, 4)}
    aussen[ortstag(5)] = aussentag(ortstag(5), mild)
    aussen[ortstag(6)] = aussentag(ortstag(6), mild)
    ergebnis = kaelte_hoch.pruefe(
        lage(
            zimmer=[zimmer(1)],
            stunden=_belegte_stunde(1),
            aussentage=aussen,
            drehungen=[
                drehung(1, wann(1, 16), neu="23.0"),
                drehung(1, wann(2, 16), neu="23.0"),
                drehung(1, wann(5, 16), neu="23.0"),
            ],
        )
    )
    assert ergebnis == []


# ---------------------------------------------------------------------------
# Regel 7: zu frueh vorgeheizt
# ---------------------------------------------------------------------------


def test_regel7_der_sollwert_stand_stunden_zu_frueh() -> None:
    settings = get_settings()
    ankunft = wann(3, 14)
    vorlauf = int(settings.vorheiz_vorlauf_h) + 3
    stunden = stundenreihe(
        1,
        ankunft - timedelta(hours=vorlauf),
        vorlauf,
        ist="22.0",
        soll="22.0",
    )
    ergebnis = zu_frueh_vorgeheizt.pruefe(
        lage(
            zimmer=[zimmer(1)],
            stunden=stunden,
            aufenthalte=[aufenthalt(1, ankunft, wann(5, 11), nummer=1)],
        )
    )

    assert len(ergebnis) == 1
    assert ergebnis[0].zahlen["median_vorlauf_h"] == str(vorlauf)
    assert ergebnis[0].zahlen["grenze_h"] == str(settings.vorheiz_vorlauf_h)
    assert ergebnis[0].betroffene == ("101",)


def test_regel7_eine_kalte_stunde_bricht_den_vorlauf() -> None:
    """Die Kette bricht bei der ersten Stunde, in der das Soll fehlte.

    Hier ist die vorletzte Stunde zu kalt: der Vorlauf ist damit eine
    Stunde und nicht fuenf — und eine Stunde ist weniger als die Grenze.
    """
    ankunft = wann(3, 14)
    stunden = stundenreihe(1, ankunft - timedelta(hours=5), 4, ist="19.0", soll="22.0")
    stunden += [stunde(1, ankunft - timedelta(hours=1), ist="22.0", soll="22.0")]
    ergebnis = zu_frueh_vorgeheizt.pruefe(
        lage(
            zimmer=[zimmer(1)],
            stunden=stunden,
            aufenthalte=[aufenthalt(1, ankunft, wann(5, 11), nummer=1)],
        )
    )
    assert ergebnis == []


def test_regel7_ohne_sollwert_ist_der_vorlauf_unbekannt() -> None:
    """Eine Stunde ohne Sollwert ist nicht „warm genug".

    ``soll_verfehlt`` gibt dort ``None``, und die Kette bricht —
    ``is not False`` und nicht ``if verfehlt`` (``_vorlauf_h``). Sonst
    waere eine Reihe ohne Sollwerte ein langer Vorlauf.
    """
    ankunft = wann(3, 14)
    stunden = stundenreihe(1, ankunft - timedelta(hours=6), 6, ist="22.0", soll=None)
    ergebnis = zu_frueh_vorgeheizt.pruefe(
        lage(
            zimmer=[zimmer(1)],
            stunden=stunden,
            aufenthalte=[aufenthalt(1, ankunft, wann(5, 11), nummer=1)],
        )
    )
    assert ergebnis == []


def test_regel7_eine_luecke_ist_kein_warmer_vorlauf() -> None:
    """Eine Stunde ohne Messwerte bricht die Kette ebenfalls.

    „Unbekannt" als „war warm" zu lesen ist die teurere Richtung
    (Paragraph 5.79): sonst meldet die Regel zu frueh vorgeheizt, weil
    der Funk ausgefallen war.
    """
    ankunft = wann(3, 14)
    stunden = stundenreihe(1, ankunft - timedelta(hours=8), 4, ist="22.0", soll="22.0")
    stunden += stundenreihe(1, ankunft - timedelta(hours=2), 2, ist="22.0", soll="22.0")
    ergebnis = zu_frueh_vorgeheizt.pruefe(
        lage(
            zimmer=[zimmer(1)],
            stunden=stunden,
            aufenthalte=[aufenthalt(1, ankunft, wann(5, 11), nummer=1)],
        )
    )
    assert ergebnis == [], "zwei Stunden Vorlauf, nicht acht"


# ---------------------------------------------------------------------------
# Regel 8: bei Anreise zu kalt
# ---------------------------------------------------------------------------


def test_regel8_bei_anreise_war_es_zu_kalt() -> None:
    ankunft = wann(3, 14)
    ergebnis = anreise_kalt.pruefe(
        lage(
            zimmer=[zimmer(1)],
            stunden=[stunde(1, ankunft, ist="20.0", soll="22.0", belegt=3)],
            aufenthalte=[aufenthalt(1, ankunft, wann(5, 11), nummer=1)],
        )
    )

    assert len(ergebnis) == 1
    assert ergebnis[0].anteil_pct == 100
    assert ergebnis[0].zahlen["zu_kalt"] == "1"
    assert ergebnis[0].zahlen["schlimmster_fehlbetrag_k"] == "-2.0"


def test_regel8_eine_anreise_ohne_sollwert_wird_nicht_beurteilt() -> None:
    """``soll_verfehlt`` gibt ``None`` — und das ist nicht „zu kalt".

    Die Anreise faellt aus **Zaehler und Nenner**; ein Anteil von 100
    Prozent aus einem einzigen unbeurteilbaren Fall waere eine Aussage
    ohne Messung (``helfer.soll_verfehlt``).
    """
    ankunft = wann(3, 14)
    ergebnis = anreise_kalt.pruefe(
        lage(
            zimmer=[zimmer(1)],
            stunden=[stunde(1, ankunft, ist="20.0", soll=None, belegt=3)],
            aufenthalte=[aufenthalt(1, ankunft, wann(5, 11), nummer=1)],
        )
    )
    assert ergebnis == []


# ---------------------------------------------------------------------------
# Regel 9: heizt nach der Abreise weiter
# ---------------------------------------------------------------------------


def test_regel9_das_ventil_stand_nach_dem_checkout_offen() -> None:
    settings = get_settings()
    abreise = wann(3, 11)
    offen = int(settings.nach_abreise_ventil_pct) + 40
    nach = abreise + timedelta(hours=float(settings.nach_abreise_stunden))
    ergebnis = nach_abreise_warm.pruefe(
        lage(
            zimmer=[zimmer(1)],
            stunden=stundenreihe(1, nach, 3, ist="22.0", soll="18.0", ventil=offen),
            aufenthalte=[aufenthalt(1, wann(1, 14), abreise, nummer=1)],
        )
    )

    assert len(ergebnis) == 1
    assert ergebnis[0].zahlen["stunden"] == "3"
    assert ergebnis[0].zahlen["hoechste_oeffnung_pct"] == str(offen)


def test_regel9_und_10_sehen_keinen_allgemeinbereich() -> None:
    """Die Rezeption hat keinen Gast — „frei" ist dort der Normalzustand.

    Zwei Regeln in einem Test, weil es dieselbe Zeile ist
    (``helfer.gaestezimmer``) und derselbe Befund des Betreibers vom
    09.12.2026: „frei_zu_warm enthaelt ‚Rezeption' (Allgemeinbereich)".
    Die Gegenprobe steckt im Aufbau: dasselbe Zimmer **mit**
    ``buchbar=True`` loest aus — das zeigen die Tests darueber.
    """
    settings = get_settings()
    rezeption = zimmer(
        1, nummer="Rezeption", raumtyp="Allgemein", raumtyp_id=9, buchbar=False, soll_frei="18.0"
    )

    # Regel 9: Ventil offen lange nach einer (hier eingetragenen) Abreise.
    abreise = wann(3, 11)
    offen = int(settings.nach_abreise_ventil_pct) + 40
    nach = abreise + timedelta(hours=float(settings.nach_abreise_stunden))
    assert (
        nach_abreise_warm.pruefe(
            lage(
                zimmer=[rezeption],
                stunden=stundenreihe(1, nach, 3, ist="22.0", soll="18.0", ventil=offen),
                aufenthalte=[aufenthalt(1, wann(1, 14), abreise, nummer=1)],
            )
        )
        == []
    )

    # Regel 10: tagelang frei und deutlich ueber dem Frei-Wert.
    ueber = Decimal("18.0") + settings.frei_zu_warm_delta_k + Decimal("1.0")
    assert (
        frei_zu_warm.pruefe(lage(zimmer=[rezeption], stunden=_freie_tage_stunden(1, str(ueber))))
        == []
    )


def test_regel9_die_reinigungsstunden_zaehlen_nicht() -> None:
    """Innerhalb des Nachlaufs ist ein offenes Ventil kein Befund.

    Zwei Stunden nach der Abreise wird geputzt; erst danach ist „heizt
    weiter" eine Aussage (``nach_abreise_stunden``).
    """
    settings = get_settings()
    abreise = wann(3, 11)
    offen = int(settings.nach_abreise_ventil_pct) + 40
    ergebnis = nach_abreise_warm.pruefe(
        lage(
            zimmer=[zimmer(1)],
            stunden=stundenreihe(1, abreise, 2, ist="22.0", soll="18.0", ventil=offen),
            aufenthalte=[aufenthalt(1, wann(1, 14), abreise, nummer=1)],
        )
    )
    assert ergebnis == []


# ---------------------------------------------------------------------------
# Regel 10: freies Zimmer zu warm
# ---------------------------------------------------------------------------


def _freie_tage_stunden(room_id: int, ist: str) -> list[Zimmerstunde]:
    """Zwei ganze freie Ortszeit-Tage mit je drei Stunden."""
    return [
        s
        for tag in (2, 3)
        for s in stundenreihe(room_id, wann(tag, 10), 3, ist=ist, soll="18.0", ventil=0)
    ]


def test_regel10_das_freie_zimmer_lag_ueber_dem_frei_wert() -> None:
    settings = get_settings()
    frei = Decimal("18.0")
    ueber = frei + settings.frei_zu_warm_delta_k + Decimal("1.0")
    ergebnis = frei_zu_warm.pruefe(
        lage(
            zimmer=[zimmer(1, soll_frei=str(frei))],
            stunden=_freie_tage_stunden(1, str(ueber)),
        )
    )

    assert len(ergebnis) == 1
    assert ergebnis[0].tage_in_folge == settings.frei_tage
    assert ergebnis[0].zahlen["grenze_c"] == str(frei + settings.frei_zu_warm_delta_k)
    # Der Knopf zeigt auf die Zimmerseite, und zwar mit der **Kennung**:
    # „Zimmer 101" im Text ist fuer Menschen, 1 ist die room_id.
    assert ergebnis[0].vorschlag.ziel == "Zimmer 101"
    assert ergebnis[0].vorschlag.ziel_art is ZielArt.ZIMMER
    assert ergebnis[0].vorschlag.ziel_id == 1


def test_regel10_knapp_ueber_dem_frei_wert_ist_kein_befund() -> None:
    settings = get_settings()
    frei = Decimal("18.0")
    knapp = frei + settings.frei_zu_warm_delta_k
    ergebnis = frei_zu_warm.pruefe(
        lage(
            zimmer=[zimmer(1, soll_frei=str(frei))],
            stunden=_freie_tage_stunden(1, str(knapp)),
        )
    )
    assert ergebnis == [], "die Grenze selbst ist noch kein Befund"


def test_regel10_eine_belegte_stunde_nimmt_dem_tag_die_freiheit() -> None:
    """Ganze freie Tage, nicht freie Stunden (``helfer.freie_tage``)."""
    stunden = _freie_tage_stunden(1, "25.0")
    stunden.append(stunde(1, wann(3, 20), ist="25.0", soll="22.0", belegt=6))
    stunden.sort(key=lambda s: s.stunde)
    ergebnis = frei_zu_warm.pruefe(lage(zimmer=[zimmer(1)], stunden=stunden))
    assert ergebnis == [], "nur noch ein freier Tag"


# ---------------------------------------------------------------------------
# Regel 11: frei, aber Ventil offen
# ---------------------------------------------------------------------------


def test_regel11_das_ventil_stand_im_leeren_zimmer_offen() -> None:
    settings = get_settings()
    offen = settings.frei_ventil_pct + 30
    anzahl = int(settings.frei_ventil_stunden) + 1
    ergebnis = frei_ventil_offen.pruefe(
        lage(
            zimmer=[zimmer(1)],
            stunden=stundenreihe(1, wann(2, 10), anzahl, ist="22.0", soll="18.0", ventil=offen),
        )
    )

    assert len(ergebnis) == 1
    assert ergebnis[0].zahlen["stunden"] == str(anzahl)


def test_regel11_genau_an_der_stundengrenze_noch_nicht() -> None:
    settings = get_settings()
    offen = settings.frei_ventil_pct + 30
    anzahl = int(settings.frei_ventil_stunden)
    ergebnis = frei_ventil_offen.pruefe(
        lage(
            zimmer=[zimmer(1)],
            stunden=stundenreihe(1, wann(2, 10), anzahl, ist="22.0", soll="18.0", ventil=offen),
        )
    )
    assert ergebnis == []


def test_regel11_ein_belegtes_zimmer_ist_nicht_gemeint() -> None:
    settings = get_settings()
    offen = settings.frei_ventil_pct + 30
    anzahl = int(settings.frei_ventil_stunden) + 2
    ergebnis = frei_ventil_offen.pruefe(
        lage(
            zimmer=[zimmer(1)],
            stunden=stundenreihe(
                1, wann(2, 10), anzahl, ist="22.0", soll="22.0", ventil=offen, belegt=6
            ),
        )
    )
    assert ergebnis == []


# ---------------------------------------------------------------------------
# Regel 12: Lueften zur Reinigungszeit
# ---------------------------------------------------------------------------


def _sturz_tage(room_id: int, tage: list[int], sturz: Decimal) -> list[Zimmerstunde]:
    settings = get_settings()
    stunden: list[Zimmerstunde] = []
    for tag in tage:
        warm = Decimal("22.0")
        stunden.append(
            stunde(room_id, wann(tag, settings.lueften_von_uhr), ist=str(warm), soll="22.0")
        )
        spaeter = wann(tag, settings.lueften_von_uhr + 1)
        stunden.append(stunde(room_id, spaeter, ist=str(warm - sturz), soll="22.0"))
    return stunden


def test_regel12_der_sturz_zur_reinigungszeit_an_genug_tagen() -> None:
    settings = get_settings()
    tage = list(range(1, settings.lueften_min_tage + 1))
    sturz = settings.lueften_sturz_k + Decimal("0.5")
    ergebnis = lueften_reinigung.pruefe(
        lage(zimmer=[zimmer(1)], stunden=_sturz_tage(1, tage, sturz))
    )

    assert len(ergebnis) == 1
    assert ergebnis[0].zahlen["tage_mit_sturz"] == str(settings.lueften_min_tage)
    assert ergebnis[0].zahlen["groesster_sturz_k"] == str(sturz)


def test_regel12_ein_tag_zu_wenig_ist_kein_muster() -> None:
    settings = get_settings()
    tage = list(range(1, settings.lueften_min_tage))
    sturz = settings.lueften_sturz_k + Decimal("0.5")
    ergebnis = lueften_reinigung.pruefe(
        lage(zimmer=[zimmer(1)], stunden=_sturz_tage(1, tage, sturz))
    )
    assert ergebnis == []


def test_regel12_ein_sturz_ueber_eine_fehlende_stunde_zaehlt_nicht() -> None:
    """Zwei Stunden sind benachbart oder sie bilden kein Paar.

    Ein Abfall ueber eine fehlende Stunde hinweg koennte auch zwei
    Stunden gedauert haben — dann ist er kein Fenster, sondern eine
    Nachtabsenkung (``_stuerze_je_tag``).
    """
    settings = get_settings()
    stunden: list[Zimmerstunde] = []
    for tag in range(1, settings.lueften_min_tage + 1):
        stunden.append(stunde(1, wann(tag, settings.lueften_von_uhr), ist="22.0", soll="22.0"))
        stunden.append(stunde(1, wann(tag, settings.lueften_von_uhr + 2), ist="18.0", soll="22.0"))
    assert lueften_reinigung.pruefe(lage(zimmer=[zimmer(1)], stunden=stunden)) == []


def test_regel12_ausserhalb_der_reinigungszeit_zaehlt_nicht() -> None:
    """Dasselbe Muster am Abend ist kein Reinigungs-Befund.

    Das Fenster ist halboffen: ``lueften_bis_uhr`` gehoert nicht dazu
    (``helfer.stunden_im_fenster``).
    """
    settings = get_settings()
    stunden: list[Zimmerstunde] = []
    for tag in range(1, settings.lueften_min_tage + 1):
        stunden.append(stunde(1, wann(tag, settings.lueften_bis_uhr), ist="22.0", soll="22.0"))
        stunden.append(stunde(1, wann(tag, settings.lueften_bis_uhr + 1), ist="18.0", soll="22.0"))
    assert lueften_reinigung.pruefe(lage(zimmer=[zimmer(1)], stunden=stunden)) == []


# ---------------------------------------------------------------------------
# Regel 13: kuehlt schnell aus
# ---------------------------------------------------------------------------


def _auskuehlung(room_id: int, schritt: str) -> list[Zimmerstunde]:
    """Vier Stunden mit geschlossenem Ventil und fallendem Ist."""
    return stundenreihe(
        room_id, wann(2, 1), 4, ist="22.0", ist_schritt=schritt, soll="18.0", ventil=0
    )


def test_regel13_ein_zimmer_faellt_schneller_als_seine_nachbarn() -> None:
    ergebnis = kuehlt_schnell_aus.pruefe(
        lage(
            zimmer=[zimmer(1), zimmer(2), zimmer(3)],
            stunden=_auskuehlung(1, "-2.0") + _auskuehlung(2, "-0.5") + _auskuehlung(3, "-0.5"),
        )
    )

    assert [b.schluessel for b in ergebnis] == ["kuehlt_schnell_aus:1"]
    assert Decimal(ergebnis[0].zahlen["rate_k_je_h"]) == Decimal("2.0")
    assert Decimal(ergebnis[0].zahlen["median_k_je_h"]) == Decimal("0.5")
    assert ergebnis[0].kategorie is Kategorie.TECHNIK


def test_regel13_ein_offenes_ventil_ist_keine_auskuehlung() -> None:
    """Gemessen wird bei **geschlossenem** Ventil.

    Faellt die Temperatur, waehrend das Ventil offen ist, sagt das etwas
    ueber die Heizung und nichts ueber die Huelle (``ventil_zu_pct``).
    """
    settings = get_settings()
    offen = settings.ventil_zu_pct + 50
    stunden = stundenreihe(
        1, wann(2, 1), 4, ist="22.0", ist_schritt="-2.0", soll="18.0", ventil=offen
    )
    stunden += _auskuehlung(2, "-0.5") + _auskuehlung(3, "-0.5")
    drei = lage(zimmer=[zimmer(i) for i in (1, 2, 3)], stunden=stunden)
    assert kuehlt_schnell_aus.pruefe(drei) == []


def test_regel13_ein_einzelnes_messbares_zimmer_hat_keine_vergleichsgruppe() -> None:
    ergebnis = kuehlt_schnell_aus.pruefe(
        lage(zimmer=[zimmer(1), zimmer(2)], stunden=_auskuehlung(1, "-2.0"))
    )
    assert ergebnis == [], "ein Zimmer ist seine eigene Vergleichsgruppe nicht"


# ---------------------------------------------------------------------------
# Regel 14: Ventil am Limit, Soll verfehlt
# ---------------------------------------------------------------------------


def test_regel14_am_limit_und_das_soll_verfehlt() -> None:
    settings = get_settings()
    ergebnis = ventil_am_limit.pruefe(
        lage(
            zimmer=[zimmer(1)],
            ventile=[
                ventilzeile(
                    7,
                    1,
                    anteil_limit_pct=settings.ventil_anteil_pct + 30,
                    soll_anteil_am_limit_pct=10,
                    soll_erreicht=False,
                )
            ],
        )
    )

    assert [b.schluessel for b in ergebnis] == ["ventil_am_limit:7"]
    assert ergebnis[0].umfang is Umfang.GERAET
    assert ergebnis[0].zahlen["etikett"] == "V7"
    # Ein verstopfter Heizkoerper ist ein **Geraet**, nicht das Zimmer:
    # in einem Zimmer mit zwei Thermostaten ist genau einer gemeint.
    assert ergebnis[0].vorschlag.ziel_art is ZielArt.GERAET
    assert ergebnis[0].vorschlag.ziel_id == 7


def test_regel14_nie_am_limit_ist_nicht_verfehlt() -> None:
    """``soll_erreicht is None`` heisst „war nie am Limit".

    Als ``False`` gelesen waere das ein Befund, den es nicht gibt — die
    dreiwertige Lesart ist der Punkt (``ventile.Ventilzeile``).
    """
    settings = get_settings()
    ergebnis = ventil_am_limit.pruefe(
        lage(
            zimmer=[zimmer(1)],
            ventile=[
                ventilzeile(
                    7,
                    1,
                    anteil_limit_pct=settings.ventil_anteil_pct + 30,
                    soll_anteil_am_limit_pct=None,
                    soll_erreicht=None,
                )
            ],
        )
    )
    assert ergebnis == []


# ---------------------------------------------------------------------------
# Regel 15: Etage morgens kalt
# ---------------------------------------------------------------------------


def _kalte_morgen(tage: tuple[int, ...]) -> list[Zimmerstunde]:
    """Zwei Zimmer der 2. Etage, eines davon an diesen Tagen morgens kalt."""
    morgen = get_settings().etage_morgens_bis_uhr - 1
    stunden: list[Zimmerstunde] = []
    for tag in tage:
        stunden.append(stunde(1, wann(tag, morgen), ist="20.0", soll="22.0", belegt=6))
        stunden.append(stunde(2, wann(tag, morgen), ist="22.0", soll="22.0", belegt=6))
    return stunden


def test_regel15_die_haelfte_der_etage_war_an_genug_morgen_kalt() -> None:
    settings = get_settings()
    tage = tuple(range(settings.etage_morgens_min_tage))
    ergebnis = etage_morgens_kalt.pruefe(
        lage(zimmer=[zimmer(1, etage=2), zimmer(2, etage=2)], stunden=_kalte_morgen(tage))
    )

    assert [b.schluessel for b in ergebnis] == ["etage_morgens_kalt:2"]
    assert ergebnis[0].anteil_pct == 50
    assert ergebnis[0].titel == "2. Etage morgens kalt"
    assert ergebnis[0].zahlen["morgen_mit_befund"] == str(settings.etage_morgens_min_tage)
    # **Kein Knopf.** Vorlauf und Strang sind Hydraulik
    # und stehen in keiner Einstellung dieser Anlage.
    assert ergebnis[0].vorschlag.ziel_art is None
    assert ergebnis[0].vorschlag.ziel_id is None


def test_regel15_ein_morgen_zu_wenig_ist_keine_kalte_etage() -> None:
    """Ein Morgen unter der Grenze: kein Befund (09.12.2026).

    Bis dahin genuegte **ein** betroffener Morgen. Gemeldet wurden damit
    das Erdgeschoss und die zweite Etage mit je einem Morgen von acht —
    das ist ein kalter Morgen und keine Etage, die morgens kalt ist
    (``etage_morgens_min_tage``).
    """
    settings = get_settings()
    tage = tuple(range(settings.etage_morgens_min_tage - 1))
    ergebnis = etage_morgens_kalt.pruefe(
        lage(zimmer=[zimmer(1, etage=2), zimmer(2, etage=2)], stunden=_kalte_morgen(tage))
    )
    assert ergebnis == []


def test_regel15_ein_kaltes_zimmer_von_dreien_ist_kein_etagenbefund() -> None:
    settings = get_settings()
    morgen = settings.etage_morgens_bis_uhr - 1
    stunden = [stunde(1, wann(2, morgen), ist="20.0", soll="22.0", belegt=6)]
    stunden += [stunde(i, wann(2, morgen), ist="22.0", soll="22.0", belegt=6) for i in (2, 3)]
    ergebnis = etage_morgens_kalt.pruefe(
        lage(zimmer=[zimmer(i, etage=2) for i in (1, 2, 3)], stunden=stunden)
    )
    assert ergebnis == []


def test_regel15_die_absenkstunde_um_vier_ist_nicht_gemeint() -> None:
    """Je Tag zaehlt die **letzte** Stunde vor der Grenze.

    Eine kalte Stunde um 04:00 ist die Nachtabsenkung; gefragt ist, ob
    das Zimmer **bis** zur Grenze warm geworden ist
    (``_morgenstunden``).
    """
    settings = get_settings()
    stunden = [
        stunde(1, wann(2, 4), ist="19.0", soll="22.0", belegt=6),
        stunde(1, wann(2, settings.etage_morgens_bis_uhr - 1), ist="22.0", soll="22.0", belegt=6),
    ]
    ergebnis = etage_morgens_kalt.pruefe(lage(zimmer=[zimmer(1, etage=2)], stunden=stunden))
    assert ergebnis == []


# ---------------------------------------------------------------------------
# Regel 16: viele Ventile zu, Raeume bleiben warm
# ---------------------------------------------------------------------------


def test_regel16_genug_belegte_zimmer_sind_zu_warm() -> None:
    settings = get_settings()
    zimmerliste = [zimmer(i) for i in range(1, 6)]
    stunden = [s for i in range(1, 6) for s in _belegte_stunde(i)]
    ventile = [
        ventilzeile(
            i,
            i,
            anteil_zu_warm_pct=settings.ventil_anteil_pct + 20,
            zu_warm_delta_k="1.5",
        )
        for i in (1, 2)
    ]
    ergebnis = ventile_zu_warm.pruefe(lage(zimmer=zimmerliste, stunden=stunden, ventile=ventile))

    assert len(ergebnis) == 1
    assert ergebnis[0].zimmer == 2
    assert ergebnis[0].zimmer_gesamt == 5
    assert ergebnis[0].anteil_pct == 40
    # **Kein Knopf.** Die Heizkurve steht am Kessel.

    assert ergebnis[0].vorschlag.ziel_art is None
    assert ergebnis[0].vorschlag.ziel_id is None


def test_regel16_ein_einzelnes_zimmer_ist_keine_heizkurve() -> None:
    settings = get_settings()
    zimmerliste = [zimmer(i) for i in range(1, 6)]
    stunden = [s for i in range(1, 6) for s in _belegte_stunde(i)]
    ventile = [ventilzeile(1, 1, anteil_zu_warm_pct=settings.ventil_anteil_pct + 20)]
    assert ventile_zu_warm.pruefe(lage(zimmer=zimmerliste, stunden=stunden, ventile=ventile)) == []


def test_regel16_ein_leeres_zimmer_gehoert_nicht_in_die_rechnung() -> None:
    """Nur belegte Zimmer — ein leeres darf warm sein, ohne Heizkurve.

    **Die Stunden sind da, nur unbelegt** (``belegt=0``). Eine Datenlage
    ohne jede Stunde haette denselben leeren Befund, aber aus dem
    falschen Grund: ``belegte_zimmer`` waere dann auch ohne den
    ``belegt``-Filter leer, und der Test wuerde die Unterscheidung
    behaupten, ohne sie zu pruefen. Die Zahl der Zimmer ist dieselbe wie
    im Positiv-Test, damit allein die Belegung den Unterschied macht.
    """
    settings = get_settings()
    zimmerliste = [zimmer(i) for i in range(1, 6)]
    unbelegt = [stunde(i, wann(1, 12), ist="22.0", soll="22.0") for i in range(1, 6)]
    ventile = [
        ventilzeile(i, i, anteil_zu_warm_pct=settings.ventil_anteil_pct + 20) for i in (1, 2)
    ]
    ohne_belegung = lage(zimmer=zimmerliste, stunden=unbelegt, ventile=ventile)
    assert ventile_zu_warm.pruefe(ohne_belegung) == []


# ---------------------------------------------------------------------------
# Regel 17: zwei Thermostate gegeneinander
# ---------------------------------------------------------------------------


def test_regel17_eines_offen_eines_zu_in_derselben_stunde() -> None:
    settings = get_settings()
    offen = settings.gegenlauf_offen_pct
    zu = settings.gegenlauf_zu_pct
    geraete: list[Geraetestunde] = []
    for i in range(2):
        zeit = wann(2, 10 + i)
        geraete.append(geraetestunde(1, 1, zeit, ventil=offen))
        geraete.append(geraetestunde(2, 1, zeit, ventil=zu))
    ergebnis = thermostate_gegeneinander.pruefe(
        lage(zimmer=[zimmer(1, thermostate=2)], geraetestunden=geraete)
    )

    assert [b.schluessel for b in ergebnis] == ["thermostate_gegeneinander:1"]
    assert ergebnis[0].anteil_pct == 100
    assert ergebnis[0].zahlen["thermostate"] == "2"


def test_regel17_einigkeit_ist_kein_gegenlauf() -> None:
    geraete: list[Geraetestunde] = []
    for i in range(3):
        zeit = wann(2, 10 + i)
        geraete.append(geraetestunde(1, 1, zeit, ventil=50))
        geraete.append(geraetestunde(2, 1, zeit, ventil=55))
    assert (
        thermostate_gegeneinander.pruefe(
            lage(zimmer=[zimmer(1, thermostate=2)], geraetestunden=geraete)
        )
        == []
    )


def test_regel17_zwei_zonen_im_zimmer_laufen_nicht_gegeneinander() -> None:
    """Suite mit Bad: zwei Zonen, zwei Sollwerte, kein Gegenlauf (09.12.2026).

    Bis dahin verglich die Regel alle Thermostate eines **Zimmers**.
    Gemeldet wurden damit 215, 306 und 404 — alle drei Suiten mit
    Bad-Thermostat. Das Bad steht hoeher, sein Ventil ist offen, das
    Zimmer ist warm und schliesst: zwei richtig arbeitende Regelkreise
    (``Geraetestunde.zone_id``).
    """
    settings = get_settings()
    geraete: list[Geraetestunde] = []
    for i in range(3):
        zeit = wann(2, 10 + i)
        # Zone 1: das Zimmer, Soll 22, Ventil zu (es ist warm).
        geraete.append(
            geraetestunde(1, 1, zeit, ventil=settings.gegenlauf_zu_pct, zone_id=1, soll="22.0")
        )
        # Zone 2: das Bad, Soll 24, Ventil offen.
        geraete.append(
            geraetestunde(2, 1, zeit, ventil=settings.gegenlauf_offen_pct, zone_id=2, soll="24.0")
        )
    zwei_zonen = lage(zimmer=[zimmer(1, thermostate=2)], geraetestunden=geraete)
    assert thermostate_gegeneinander.pruefe(zwei_zonen) == []


def test_regel17_verschiedene_sollwerte_in_einer_zone_zaehlen_nicht() -> None:
    """Dieselbe Zone, aber die Geraete melden verschiedene Sollwerte.

    Dann regeln sie nicht auf dasselbe Ziel, und „eines offen, eines zu"
    ist die Folge der Sollwerte und kein Gegeneinander
    (``gegenlauf_soll_toleranz_k``, Vorgabe 0,5).
    """
    settings = get_settings()
    geraete: list[Geraetestunde] = []
    for i in range(3):
        zeit = wann(2, 10 + i)
        geraete.append(
            geraetestunde(1, 1, zeit, ventil=settings.gegenlauf_offen_pct, zone_id=1, soll="23.0")
        )
        geraete.append(
            geraetestunde(2, 1, zeit, ventil=settings.gegenlauf_zu_pct, zone_id=1, soll="21.0")
        )
    assert (
        thermostate_gegeneinander.pruefe(
            lage(zimmer=[zimmer(1, thermostate=2)], geraetestunden=geraete)
        )
        == []
    )


def test_regel17_eine_halbe_stufe_unterschied_zaehlt_noch() -> None:
    """Die Toleranz ist kein Freibrief, aber sie faengt das Stundenmittel.

    Gegenprobe zum Test darueber: 0,4 K Unterschied sind dieselbe
    Einstellung, verschieden gemittelt — ohne Toleranz faellt jede Stunde
    aus, in der die Steuerung den Wert verstellt hat, und das sind die
    interessanten.
    """
    settings = get_settings()
    geraete: list[Geraetestunde] = []
    for i in range(3):
        zeit = wann(2, 10 + i)
        geraete.append(
            geraetestunde(1, 1, zeit, ventil=settings.gegenlauf_offen_pct, zone_id=1, soll="22.0")
        )
        geraete.append(
            geraetestunde(2, 1, zeit, ventil=settings.gegenlauf_zu_pct, zone_id=1, soll="22.4")
        )
    ergebnis = thermostate_gegeneinander.pruefe(
        lage(zimmer=[zimmer(1, thermostate=2)], geraetestunden=geraete)
    )
    assert [b.schluessel for b in ergebnis] == ["thermostate_gegeneinander:1"]


def test_regel17_ein_geraet_ohne_sollwert_laesst_die_stunde_ausfallen() -> None:
    """„Nicht gemeldet" ist nicht „derselbe Wert" (``_ein_sollwert``).

    Ein Befund auf einer unbekannten Grundlage waere eine Behauptung
    (Paragraph 5.68).
    """
    settings = get_settings()
    geraete: list[Geraetestunde] = []
    for i in range(3):
        zeit = wann(2, 10 + i)
        geraete.append(
            geraetestunde(1, 1, zeit, ventil=settings.gegenlauf_offen_pct, zone_id=1, soll="22.0")
        )
        geraete.append(
            geraetestunde(2, 1, zeit, ventil=settings.gegenlauf_zu_pct, zone_id=1, soll=None)
        )
    assert (
        thermostate_gegeneinander.pruefe(
            lage(zimmer=[zimmer(1, thermostate=2)], geraetestunden=geraete)
        )
        == []
    )


def test_regel17_ein_einzelnes_thermostat_kann_nicht_gegen_sich_laufen() -> None:
    settings = get_settings()
    geraete = [
        geraetestunde(1, 1, wann(2, 10), ventil=settings.gegenlauf_offen_pct),
        geraetestunde(2, 1, wann(2, 10), ventil=settings.gegenlauf_zu_pct),
    ]
    einzeln = lage(zimmer=[zimmer(1, thermostate=1)], geraetestunden=geraete)
    assert thermostate_gegeneinander.pruefe(einzeln) == []


# ---------------------------------------------------------------------------
# Regel 18: Batterien gleichzeitig schwach
# ---------------------------------------------------------------------------


def test_regel18_genug_batterien_fuer_einen_sammelgang() -> None:
    settings = get_settings()
    schwach = str(settings.battery_ok_min_v - Decimal("0.1"))
    anzahl = settings.batterie_sammeltausch_min
    ergebnis = batterien_schwach.pruefe(
        lage(
            zimmer=[zimmer(i) for i in range(1, anzahl + 1)],
            batterien={i: batterie(schwach) for i in range(1, anzahl + 1)},
            ventile=[ventilzeile(i, i) for i in range(1, anzahl + 1)],
        )
    )

    assert len(ergebnis) == 1
    assert ergebnis[0].zahlen["geraete"] == str(anzahl)
    assert ergebnis[0].zimmer == anzahl
    assert ergebnis[0].umfang is Umfang.GERAET
    # Die Geraeteliste und nicht ein Geraet: der Vorschlag ist der
    # Sammelgang. Eine Kennung waere hier eine Auswahl, die der
    # Befund gar nicht trifft.
    assert ergebnis[0].vorschlag.ziel_art is ZielArt.GERAETE
    assert ergebnis[0].vorschlag.ziel_id is None


def test_regel18_ein_einzelnes_geraet_ist_kein_sammelgang() -> None:
    settings = get_settings()
    schwach = str(settings.battery_ok_min_v - Decimal("0.1"))
    anzahl = settings.batterie_sammeltausch_min - 1
    ergebnis = batterien_schwach.pruefe(
        lage(
            zimmer=[zimmer(i) for i in range(1, anzahl + 1)],
            batterien={i: batterie(schwach) for i in range(1, anzahl + 1)},
            ventile=[ventilzeile(i, i) for i in range(1, anzahl + 1)],
        )
    )
    assert ergebnis == []


def test_regel18_eine_unbekannte_spannung_zaehlt_nicht_als_schwach() -> None:
    """``median_v is None`` heisst „keine Stufe", nicht „leer".

    Ein Geraet ohne Messwerte waere sonst ein Grund fuer einen Rundgang
    (``battery_health.BatteryVerdict``).
    """
    anzahl = get_settings().batterie_sammeltausch_min + 2
    ergebnis = batterien_schwach.pruefe(
        lage(
            zimmer=[zimmer(i) for i in range(1, anzahl + 1)],
            batterien={
                i: batterie(None, stage="unbekannt", samples=0) for i in range(1, anzahl + 1)
            },
            ventile=[ventilzeile(i, i) for i in range(1, anzahl + 1)],
        )
    )
    assert ergebnis == []


# ---------------------------------------------------------------------------
# Regel 19: Panel laeuft dauernd
# ---------------------------------------------------------------------------


def test_regel19_das_panel_lief_fast_durchgehend_mit_heizwunsch() -> None:
    settings = get_settings()
    anteil = int(settings.relais_dauer_anteil_pct) + 5
    stunden = [
        relaisstunde(wann(2, 10 + i), ein_prozent=anteil, ist="20.0", soll="22.0") for i in range(3)
    ]
    ergebnis = panel_dauernd_ein.pruefe(
        lage(zimmer=[zimmer(1)], relaiszonen=[relaiszone(5, 1, stunden)])
    )

    assert [b.schluessel for b in ergebnis] == ["panel_dauernd_ein:5"]
    assert ergebnis[0].anteil_pct == anteil
    assert ergebnis[0].zahlen["stunden_mit_heizwunsch"] == "3"
    # Eine Zone hat keine eigene Seite — der Sollwert steht beim Zimmer.
    assert ergebnis[0].vorschlag.ziel_art is ZielArt.ZIMMER
    assert ergebnis[0].vorschlag.ziel_id == 1


def test_regel19_ohne_heizwunsch_ist_ein_niedriger_anteil_richtig() -> None:
    """Stunden, in denen der Raum warm genug war, sagen nichts.

    Dort ist ein Panel, das selten laeuft, kein Befund — und eines, das
    dauernd laeuft, auch keiner dieser Regel
    (``Zonenbericht.stunden_mit_heizwunsch``).
    """
    settings = get_settings()
    anteil = int(settings.relais_dauer_anteil_pct) + 5
    stunden = [
        relaisstunde(wann(2, 10 + i), ein_prozent=anteil, ist="23.0", soll="22.0") for i in range(3)
    ]
    ergebnis = panel_dauernd_ein.pruefe(
        lage(zimmer=[zimmer(1)], relaiszonen=[relaiszone(5, 1, stunden)])
    )
    assert ergebnis == []


# ---------------------------------------------------------------------------
# Regel 20: Heizbedarf ungewoehnlich hoch
# ---------------------------------------------------------------------------


def _ueber_der_linie(anzahl: int) -> Datenlage:
    settings = get_settings()
    ueber = str(settings.signatur_ausreisser_pct + Decimal("10"))
    tage = [ortstag(i) for i in range(1, anzahl + 1)]
    return lage(
        zimmer=[zimmer(1)],
        haustage=[haustag(t) for t in tage],
        signatur=signatur([signaturpunkt(t, abweichung_pct=ueber) for t in tage]),
    )


def test_regel20_drei_tage_ueber_der_signatur() -> None:
    settings = get_settings()
    ergebnis = heizbedarf_hoch.pruefe(_ueber_der_linie(settings.signatur_ausreisser_tage))

    assert len(ergebnis) == 1
    assert ergebnis[0].zahlen["tage_ueber"] == str(settings.signatur_ausreisser_tage)
    assert ergebnis[0].umfang is Umfang.HAUS, "kein Zimmer, keine Gruppe — das Haus"
    assert ergebnis[0].betroffene, "die Tage stehen in der Liste"
    # **Kein Knopf.** Der Vorschlag ist ein Blick ins
    # Diagramm derselben Seite, keine Einstellung.
    assert ergebnis[0].vorschlag.ziel_art is None
    assert ergebnis[0].vorschlag.ziel_id is None


def test_regel20_zwei_tage_sind_noch_zufall() -> None:
    settings = get_settings()
    assert heizbedarf_hoch.pruefe(_ueber_der_linie(settings.signatur_ausreisser_tage - 1)) == []


def test_regel20_ein_tag_ausserhalb_des_fensters_zaehlt_nicht() -> None:
    """Die Signatur reicht neunzig Tage zurueck, das Fenster sieben.

    Gemeldet werden nur Tage **im Fenster**; die uebrigen bilden die
    Linie, gegen die gemessen wird (``signatur_fenster_tage``).
    """
    settings = get_settings()
    ueber = str(settings.signatur_ausreisser_pct + Decimal("10"))
    alte_tage = [ortstag(-i) for i in range(10, 10 + settings.signatur_ausreisser_tage)]
    ergebnis = heizbedarf_hoch.pruefe(
        lage(
            zimmer=[zimmer(1)],
            haustage=[],
            signatur=signatur([signaturpunkt(t, abweichung_pct=ueber) for t in alte_tage]),
        )
    )
    assert ergebnis == []


def test_regel20_ohne_signatur_gibt_es_keine_aussage() -> None:
    assert heizbedarf_hoch.pruefe(lage(zimmer=[zimmer(1)], haustage=[haustag(ortstag(1))])) == []

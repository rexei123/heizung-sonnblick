"""Die fuenf Hardware-Regeln (15.12.2026) -- ohne Datenbank, ohne Uhr.

Geprueft wird ``beurteile``: die reine Funktion hinter den Fehlern. Der
Schnitt zwischen Sammeln und Urteilen ist genau deshalb im Modul
gezogen -- jede Regel bekommt hier eine Mutationsprobe, und die
Zeitachse eines Falles steht als Zahl im Test statt als eingefuegte
Zeile.

**Die Faelle sind die echten.** Sie kommen aus dem Hauscheck vom
15.12.2026, 06:54: sieben Geraete ohne Rueckplatte mit
``motor_range = 0``, drei mit leerlaufendem Motor und
``motor_position = 0``. Ein Test, der sich seine Lage selbst ausdenkt,
haette die Regel bestaetigt, nicht geprueft.

Die Zeit kommt als ``jetzt``-Parameter und nicht aus ``freeze_time``:
``beurteile`` hat keine eigene Uhr, also gibt es auch keine zweite
(Paragraph 5.59). Die Grenzfaelle (23 h gegen 25 h) sind damit
Rechnung statt Kalender -- die Datei kann nicht ueber Nacht rot werden.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from heizung.services.geraete_fehler import (
    LEERLAUF_ANTEIL_MIN_PCT,
    MIN_MESSUNGEN,
    FehlerSchwellen,
    Messlage,
    beurteile,
)

JETZT = datetime(2026, 12, 15, 6, 54, tzinfo=UTC)

SCHWELLEN = FehlerSchwellen(
    montage_fehlt_h=24,
    motor_fenster_h=24,
    ventil_kalt_k=Decimal("2.0"),
    ventil_warm_k=Decimal("2.0"),
)


def _lage(
    *,
    messungen: int = 144,
    meldet_rueckplatte: bool = True,
    rueckplatte_vor_h: float | None = 0.2,
    leerlauf: int = 0,
    range_immer_null: bool = False,
    position: int | None = 250,
    position_max: int | None = None,
    range_zuletzt: int | None = 492,
    ist: str | None = "21.0",
    soll: str | None = "21.0",
) -> Messlage:
    """Ein gesundes Geraet, von dem aus jeder Test genau eine Sache aendert.

    ``rueckplatte_vor_h`` ist **Alter in Stunden** und kein Datum -- die
    Umkehrung aus dem dritten Fall von Paragraph 5.59. ``None`` heisst
    "im Fenster nie mit Rueckplatte gemeldet".
    """
    return Messlage(
        messungen=messungen,
        meldet_rueckplatte=meldet_rueckplatte,
        letzte_mit_rueckplatte=(
            None if rueckplatte_vor_h is None else JETZT - timedelta(hours=rueckplatte_vor_h)
        ),
        leerlauf_meldungen=leerlauf,
        range_immer_null=range_immer_null,
        position_min=position,
        position_max=position if position_max is None else position_max,
        range_zuletzt=range_zuletzt,
        position_zuletzt=position,
        ist_mittel=None if ist is None else Decimal(ist),
        soll_mittel=None if soll is None else Decimal(soll),
    )


def _fehler(lage: Messlage) -> set[str]:
    return set(beurteile(lage, SCHWELLEN, jetzt=JETZT).fehler)


# ---------------------------------------------------------------------------
# Das gesunde Geraet -- ohne diesen Test prueft keiner der anderen etwas
# ---------------------------------------------------------------------------


def test_ein_gesundes_geraet_traegt_keinen_fehler() -> None:
    """**Der wichtigste Test der Datei.**

    Ohne ihn koennte jede Regel dauerhaft zutreffen, und alle folgenden
    Tests waeren trotzdem gruen -- sie pruefen ja nur, dass *ihr* Fehler
    dabei ist (Paragraph 5.55).
    """
    assert _fehler(_lage()) == set()


# ---------------------------------------------------------------------------
# Regel 1 -- nicht montiert
# ---------------------------------------------------------------------------


def test_24_stunden_ohne_rueckplatte_ist_nicht_montiert() -> None:
    """Der Fall der sieben Geraete vom 15.12.2026."""
    assert "nicht_montiert" in _fehler(_lage(rueckplatte_vor_h=25))


def test_23_stunden_ohne_rueckplatte_noch_nicht() -> None:
    """Die Grenze haelt in **beide** Richtungen.

    Unter 24 Stunden bleibt der bestehende Hinweis "Taster meldet aktuell
    nicht" -- eine Vicki kann waehrend einer Montage oder eines
    Batteriewechsels stundenlang ohne Rueckplatte melden.
    """
    assert "nicht_montiert" not in _fehler(_lage(rueckplatte_vor_h=23))


def test_im_fenster_nie_mit_rueckplatte_ist_nicht_montiert() -> None:
    """Keine einzige Meldung mit Rueckplatte -- also laenger als das Fenster."""
    befund = beurteile(_lage(rueckplatte_vor_h=None), SCHWELLEN, jetzt=JETZT)
    assert "nicht_montiert" in befund.fehler
    assert befund.ohne_rueckplatte_h == Decimal(24)


def test_eine_einzige_meldung_mit_rueckplatte_beendet_den_fehler() -> None:
    """Wer aufsteckt, soll den roten Hinweis verschwinden sehen.

    Keine Mehrheit, kein Quittier-Haekchen, kein Warten auf ein neues
    Fenster: die juengste Meldung mit Rueckplatte entscheidet.
    """
    assert "nicht_montiert" not in _fehler(_lage(rueckplatte_vor_h=0.1))


def test_ein_geraet_ohne_rueckplatten_feld_wird_nicht_beschuldigt() -> None:
    """**Die Verteidigung gegen den naheliegenden Fehlalarm** (S5).

    ``attached_backplate`` gibt es erst ab Firmware 4.1. Ein aelteres
    Geraet meldet NULL, und NULL heisst "unklar", nicht "abgefallen".
    Ohne diese Pruefung traege jedes Geraet mit alter Firmware einen
    roten Hinweis -- und der Hausmeister liefe wegen einer Spalte durchs
    Haus, die das Geraet gar nicht fuellt.
    """
    lage = _lage(meldet_rueckplatte=False, rueckplatte_vor_h=None)
    assert _fehler(lage) == set()


# ---------------------------------------------------------------------------
# Regel 2 -- Motor laeuft ins Leere
# ---------------------------------------------------------------------------


def test_leerlauf_in_fast_jeder_meldung() -> None:
    """Der Fall von 015, 017 und 065."""
    assert "motor_laeuft_leer" in _fehler(_lage(messungen=100, leerlauf=95))


def test_leerlauf_in_genau_der_haelfte_reicht_nicht() -> None:
    """ "> 50 %", nicht ">= 50 %".

    Genau auf der Grenze prueft der Test, wie der Vergleich rundet, und
    nicht, was der Mechanismus tut -- deshalb steht hier die exakte
    Haelfte und daneben ein Wert mit Luft.
    """
    assert "motor_laeuft_leer" not in _fehler(_lage(messungen=100, leerlauf=50))
    assert "motor_laeuft_leer" in _fehler(_lage(messungen=100, leerlauf=51))


def test_vereinzelter_leerlauf_ist_kein_fehler() -> None:
    """Das Bit kann in der Meldung nach einer Fahrt einmal fehlen -- und
    umgekehrt einmal gesetzt sein, ohne dass der Motor ins Leere faehrt.
    """
    assert "motor_laeuft_leer" not in _fehler(_lage(messungen=144, leerlauf=3))


# ---------------------------------------------------------------------------
# Regel 3 -- nicht eingemessen
# ---------------------------------------------------------------------------


def test_motor_range_null_in_allen_meldungen() -> None:
    """Der zweite Befund der sieben Geraete: ``motor_range`` 0.

    Ein Vicki ohne Rueckplatte hat nichts, wogegen er einmessen koennte --
    die beiden Fehler treten deshalb zusammen auf, und beide stehen in
    der Liste. Eine Vorrangregel haette dem Hausmeister die Haelfte des
    Befundes verschwiegen.
    """
    lage = _lage(range_immer_null=True, range_zuletzt=0, rueckplatte_vor_h=25)
    assert _fehler(lage) == {"nicht_eingemessen", "nicht_montiert"}


def test_ohne_gueltigen_bereich_kein_urteil_ueber_die_richtung() -> None:
    """Bei ``motor_range = 0`` ist "ganz zu" und "ganz offen" dasselbe.

    Der Codec setzt ``valve_openness`` dann auf 0 -- das sieht wie "ganz
    zu" aus und ist keines. Regel 4 und 5 schweigen deshalb, und Regel 3
    hat den Fall ohnehin benannt.
    """
    lage = _lage(range_immer_null=True, range_zuletzt=0, position=0, ist="26.0", soll="20.0")
    assert _fehler(lage) == {"nicht_eingemessen"}


# ---------------------------------------------------------------------------
# Regel 4 -- Ventil oeffnet nicht
# ---------------------------------------------------------------------------


def test_motor_steht_ganz_zu_und_das_zimmer_ist_kalt() -> None:
    assert "ventil_oeffnet_nicht" in _fehler(
        _lage(position=492, range_zuletzt=492, ist="18.0", soll="21.0")
    )


def test_ganz_zu_aber_das_zimmer_ist_warm_genug() -> None:
    """Ein geschlossenes Ventil in einem warmen Zimmer ist richtig."""
    assert "ventil_oeffnet_nicht" not in _fehler(
        _lage(position=492, range_zuletzt=492, ist="21.0", soll="21.0")
    )


def test_ein_motor_der_faehrt_ist_kein_hardware_fall() -> None:
    """**Die Abgrenzung zu ``valve_health``.**

    Bewegt sich die Stellung im Fenster, ist die Hardware in Ordnung und
    die Temperatur eine Frage der Regelung. Dafuer gibt es das
    2-h-Fenster von ``valve_health`` -- hier wird ueber das Geraet
    geurteilt, nicht ueber die Wirkung.
    """
    lage = _lage(position=492, position_max=180, range_zuletzt=492, ist="18.0", soll="21.0")
    assert _fehler(lage) == set()


def test_die_kaelte_grenze_haelt() -> None:
    """1,9 K Abstand reicht nicht, 2,1 K schon."""
    knapp = _lage(position=492, range_zuletzt=492, ist="19.1", soll="21.0")
    reicht = _lage(position=492, range_zuletzt=492, ist="18.9", soll="21.0")
    assert "ventil_oeffnet_nicht" not in _fehler(knapp)
    assert "ventil_oeffnet_nicht" in _fehler(reicht)


# ---------------------------------------------------------------------------
# Regel 5 -- Ventil schliesst nicht
# ---------------------------------------------------------------------------


def test_motor_steht_ganz_offen_und_das_zimmer_ist_warm() -> None:
    """Der Fall, den die Oberflaeche am 15.12. als einziger zeigte (065)."""
    assert "ventil_schliesst_nicht" in _fehler(
        _lage(position=0, range_zuletzt=492, ist="24.0", soll="21.0")
    )


def test_ganz_offen_in_einem_kalten_zimmer_ist_richtig() -> None:
    assert "ventil_schliesst_nicht" not in _fehler(
        _lage(position=0, range_zuletzt=492, ist="18.0", soll="21.0")
    )


def test_die_waerme_grenze_haelt() -> None:
    knapp = _lage(position=0, range_zuletzt=492, ist="22.9", soll="21.0")
    reicht = _lage(position=0, range_zuletzt=492, ist="23.1", soll="21.0")
    assert "ventil_schliesst_nicht" not in _fehler(knapp)
    assert "ventil_schliesst_nicht" in _fehler(reicht)


# ---------------------------------------------------------------------------
# Mehrere Fehler, und was "unbeurteilt" heisst
# ---------------------------------------------------------------------------


def test_die_drei_geraete_mit_leerlauf_tragen_beide_befunde() -> None:
    """015, 017, 065: Leerlauf **und** ganz offen bei zu warmem Zimmer.

    Die Reihenfolge der Liste ist die der Diagnose, nicht eine Rangfolge:
    erst sitzt das Geraet, dann ist es eingemessen, dann faehrt der Motor
    gegen etwas, dann stimmt die Richtung.
    """
    befund = beurteile(
        _lage(messungen=100, leerlauf=95, position=0, range_zuletzt=492, ist="24.0", soll="20.0"),
        SCHWELLEN,
        jetzt=JETZT,
    )
    assert befund.fehler == ("motor_laeuft_leer", "ventil_schliesst_nicht")
    assert befund.leerlauf_pct == 95


@pytest.mark.parametrize("messungen", [0, 1, MIN_MESSUNGEN - 1])
def test_zu_wenige_messwerte_geben_kein_urteil(messungen: int) -> None:
    """Unter der Untergrenze wird **nicht** geurteilt, auch nicht "gesund".

    Ein Geraet ohne Messwerte ist nicht in Ordnung, es ist unbeurteilt --
    und die Oberflaeche muss den Unterschied sagen koennen. Deshalb
    traegt der Befund ``messungen`` mit.
    """
    befund = beurteile(
        _lage(
            messungen=messungen, rueckplatte_vor_h=None, range_immer_null=True, leerlauf=messungen
        ),
        SCHWELLEN,
        jetzt=JETZT,
    )
    assert befund.fehler == ()
    assert befund.messungen == messungen
    assert befund.hat_fehler is False


def test_die_grenze_zum_urteil_ist_erreichbar() -> None:
    """Gegenprobe zum Test darueber: bei genau ``MIN_MESSUNGEN`` wird geurteilt.

    Ohne diese Gegenprobe koennte die Untergrenze beliebig hoch stehen und
    alle Regel-Tests waeren trotzdem gruen -- weil sie 144 Messwerte
    setzen (Paragraph 5.55).
    """
    befund = beurteile(
        _lage(messungen=MIN_MESSUNGEN, rueckplatte_vor_h=None),
        SCHWELLEN,
        jetzt=JETZT,
    )
    assert befund.fehler == ("nicht_montiert",)


def test_der_leerlauf_anteil_steht_im_befund() -> None:
    """Die gemessene Zahl, nicht die Schwelle.

    Wer einen roten Hinweis sieht, will wissen, wie weit die Lage von der
    Grenze weg ist. Die Grenze selbst ist pro Haus verstellbar und
    gehoert nicht in den Befund (Paragraph 5.77).
    """
    befund = beurteile(_lage(messungen=80, leerlauf=60), SCHWELLEN, jetzt=JETZT)
    assert befund.leerlauf_pct == 75
    assert befund.leerlauf_pct > LEERLAUF_ANTEIL_MIN_PCT

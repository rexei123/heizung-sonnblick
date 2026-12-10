"""Buendelung, Schnappschuss und Wegklicken an der Sammelkarte (09.12.2026).

**Der Anlass steht in Zahlen.** Am 09.12.2026 lieferte der Unterreiter
auf dem Produktivstand **93 Karten**, davon 84 aus sieben Zimmer- und
zwei Geraete-Regeln — 31 Mal „heizt nach der Abreise weiter", 23 Mal
„frei, aber Ventil offen", 19 Mal „freies Zimmer zu warm", und so
weiter. Derselbe Satz mit anderer Nummer, vierundachtzig Mal. Seither
fasst der Dienst sie je Regel zu **einer** Karte mit aufklappbarer
Zimmerliste zusammen (``dienst._buendel``).

Geprueft wird hier:

* dass aus vielen Faellen **eine** Karte wird, und zwar eine je Regel;
* dass die Zimmerliste nach **Schwere** geordnet ist und die Zahlen je
  Zimmer traegt;
* dass ein Allgemeinbereich nicht in den vier Gast-Regeln auftaucht;
* dass das Wegklicken an der **Karte** haengt und die Karte bei
  deutlicher Aenderung wiederkommt;
* dass ein Schnappschuss denselben Stand zurueckgibt, den er bekommen
  hat — und dass eine fremde Formatversion **uebergangen** wird.

Alles ohne Datenbank: die Rechnung ist eine reine Funktion auf der
Datenlage (``dienst.aus_datenlage``). Dass das **Laden** funktioniert,
prueft ``test_auffaelligkeiten_dienst`` gegen Postgres.
"""

from __future__ import annotations

from decimal import Decimal

from heizung.auffaelligkeiten import schnappschuss
from heizung.auffaelligkeiten.basis import Umfang
from heizung.auffaelligkeiten.dienst import Fall, aus_datenlage, mit_wegklick
from heizung.auffaelligkeiten.registry import REGELN
from heizung.config import get_settings
from heizung.models.auffaelligkeit import AuffaelligkeitWeggeklickt
from tests.bausteine_auffaelligkeiten import (
    lage,
    stundenreihe,
    wann,
    zimmer,
)


def _offene_ventile(room_ids: dict[int, int]) -> list:
    """Freie Zimmer mit offenem Ventil — ``{room_id: Stunden}``.

    Die Stundenzahl ist die **Schwere** von Regel 11; verschiedene Werte
    je Zimmer sind die Grundlage der Reihenfolge in der Sammelkarte.
    """
    settings = get_settings()
    offen = settings.frei_ventil_pct + 30
    stunden = []
    for room_id, anzahl in room_ids.items():
        stunden += stundenreihe(room_id, wann(2, 0), anzahl, ist="22.0", soll="18.0", ventil=offen)
    return stunden


def _karte(faelle: list[Fall], regel: str) -> Fall:
    passend = [f for f in faelle if f.befund.regel == regel]
    assert len(passend) == 1, f"{regel}: {len(passend)} Karten statt einer"
    return passend[0]


def test_viele_zimmer_einer_regel_sind_eine_karte() -> None:
    """23 betroffene Zimmer, **eine** Karte, 23 Posten.

    Die Mutationsprobe dazu steht eine Zeile darunter: ohne Buendelung
    waeren es 23 Karten, und genau das war der Zustand vom 09.12.2026.
    """
    settings = get_settings()
    anzahl = int(settings.frei_ventil_stunden) + 1
    betroffen = {i: anzahl + i for i in range(1, 24)}
    datenlage = lage(
        zimmer=[zimmer(i) for i in range(1, 24)],
        stunden=_offene_ventile(betroffen),
    )
    faelle = aus_datenlage(datenlage).faelle

    # **Die Probe auf das Gegenteil, im selben Test.** Die Regeln melden
    # unveraendert einen Befund je Zimmer — 23 Mal „Ventil offen" und
    # (weil die langen Reihen auch die Tage-Schranke reissen) 4 Mal
    # „freies Zimmer zu warm". Das waren 27 Karten; es sind zwei.
    einzeln = sum(len(regel.pruefe(datenlage)) for regel in REGELN)
    assert einzeln == 27
    assert len(faelle) == 2, "zwei ausloesende Regeln, zwei Karten"

    karte = _karte(faelle, "frei_ventil_offen")
    assert len(karte.befund.posten) == 23
    assert karte.befund.zimmer == 23
    assert karte.befund.titel == "Frei, aber Ventil offen: 23 Zimmer"
    assert karte.befund.schluessel == "frei_ventil_offen:alle"
    # Die Zahlen stehen je Zimmer und **nicht** an der Karte: eine Summe
    # darueber waere eine Zahl, die keine Regel gerechnet hat.
    assert karte.befund.zahlen == {}
    assert all(p.zahlen["stunden"] for p in karte.befund.posten)
    # Und kein Knopf: das Ziel der Einzelkarte war ein Zimmer, eine
    # Sammelkarte hat keines. Die Zimmer darunter sind Links.
    assert karte.befund.vorschlag.ziel_art is None
    assert karte.befund.vorschlag.ziel is None


def test_die_zimmerliste_ist_nach_schwere_geordnet() -> None:
    """Das schlimmste Zimmer steht oben, nicht das mit der kleinsten Nummer.

    Ohne Reihenfolge waere eine Liste von 23 Zimmern dasselbe Problem wie
    23 Karten: man muesste sie ganz lesen, um das eine zu finden.
    """
    settings = get_settings()
    grund = int(settings.frei_ventil_stunden) + 1
    # Zimmer 101 am kuerzesten offen, 103 am laengsten.
    faelle = aus_datenlage(
        lage(
            zimmer=[zimmer(i) for i in (1, 2, 3)],
            stunden=_offene_ventile({1: grund, 2: grund + 5, 3: grund + 9}),
        )
    ).faelle

    posten = _karte(faelle, "frei_ventil_offen").befund.posten
    assert [p.text for p in posten] == ["103", "102", "101"]
    assert [p.room_id for p in posten] == [3, 2, 1]
    schweren = [p.schwere for p in posten]
    assert schweren == sorted(schweren, reverse=True)
    assert posten[0].zahlen["stunden"] == str(grund + 9)


def test_ein_allgemeinbereich_ist_kein_freies_zimmer() -> None:
    """Die Rezeption ist immer frei — das ist kein Befund (09.12.2026).

    Mutationsprobe zu ``helfer.gaestezimmer``: ohne den Filter stand
    „Rezeption" in der Liste der zu warmen freien Zimmer, und der
    Betreiber hat genau das gemeldet.
    """
    settings = get_settings()
    anzahl = int(settings.frei_ventil_stunden) + 3
    faelle = aus_datenlage(
        lage(
            zimmer=[
                zimmer(1),
                zimmer(2, nummer="Rezeption", raumtyp="Allgemein", raumtyp_id=9, buchbar=False),
            ],
            stunden=_offene_ventile({1: anzahl, 2: anzahl + 5}),
        )
    ).faelle

    posten = _karte(faelle, "frei_ventil_offen").befund.posten
    assert [p.text for p in posten] == ["101"]


def test_eine_regel_die_selbst_sammelt_bleibt_eine_karte() -> None:
    """Regel 18 buendelt nicht — sie ist schon ein Sammelbefund.

    „Mehrere Batterien gleichzeitig schwach" ist **ein** Befund ueber
    viele Geraete. Eine Buendelung darueber waere eine Karte mit einem
    Posten und einem schlechteren Titel (``Regel.sammelt_selbst``).
    """
    nach_schluessel = {r.schluessel: r for r in REGELN}
    assert nach_schluessel["batterien_schwach"].buendelt is False
    assert nach_schluessel["frei_ventil_offen"].buendelt is True
    # Und keine Gruppen-Regel buendelt: dort ist ein Befund ohnehin eine
    # Aussage ueber viele Zimmer.
    assert not any(r.buendelt for r in REGELN if r.umfang is Umfang.GRUPPE)


def test_wegklicken_haengt_an_der_karte_und_kommt_wieder() -> None:
    """Eine Karte weggeklickt heisst: die Regel ist weg, nicht ein Zimmer.

    Und sie kommt wieder, wenn die Zahl der Zimmer um die Haelfte
    gewachsen ist (``wieder_zimmer_plus_pct``, Vorgabe 50). Bei
    Einzelkarten war das unmoeglich: dort stand ``zimmer`` auf 1 und
    blieb es, ein weggeklickter Einzelfall kam also nie von selbst
    zurueck. Die Sammelkarte hat eine Zahl, die wachsen kann — und damit
    greift die Spezifikation „Wiederkommen bei deutlicher Aenderung"
    erstmals auch fuer diese neun Regeln.
    """
    settings = get_settings()
    anzahl = int(settings.frei_ventil_stunden) + 1
    gerechnet = aus_datenlage(
        lage(
            zimmer=[zimmer(i) for i in range(1, 7)],
            stunden=_offene_ventile(dict.fromkeys(range(1, 7), anzahl)),
        )
    )
    karte = _karte(gerechnet.faelle, "frei_ventil_offen")
    assert karte.befund.zimmer == 6, "sonst vergleicht der Test gegen die falsche Zahl"

    def weggeklickt_bei(zimmer_stand: int) -> dict:
        return {
            ("frei_ventil_offen", "frei_ventil_offen:alle"): AuffaelligkeitWeggeklickt(
                regel="frei_ventil_offen",
                schluessel="frei_ventil_offen:alle",
                zimmer_stand=zimmer_stand,
                anteil_stand=None,
                weggeklickt_am=gerechnet.bis,
            )
        }

    # Weggeklickt, als es vier Zimmer waren: jetzt sind es sechs, also
    # die Haelfte mehr — die Karte ist wieder da und sagt es.
    gewachsen = mit_wegklick(gerechnet, weggeklickt_bei(4), settings=settings)
    wieder = _karte(gewachsen.faelle, "frei_ventil_offen")
    assert wieder.wieder_seit == gerechnet.bis
    assert wieder.weggeklickt is False

    # Weggeklickt, als es fuenf waren: sechs sind keine Haelfte mehr,
    # die Karte bleibt weg.
    gleich = mit_wegklick(gerechnet, weggeklickt_bei(5), settings=settings)
    assert gleich.faelle == []
    # Mit Filter steht sie da, als weggeklickt gekennzeichnet.
    mit_filter = mit_wegklick(
        gerechnet, weggeklickt_bei(5), mit_weggeklickten=True, settings=settings
    )
    assert _karte(mit_filter.faelle, "frei_ventil_offen").weggeklickt is True


def test_der_schnappschuss_gibt_denselben_stand_zurueck() -> None:
    """Hin und zurueck, und nichts geht verloren.

    Besonders die ``Decimal``-Felder: sie ueberleben als Zeichenkette
    (``schnappschuss``, Modulkopf), und ein Gleitkommawert dazwischen
    waere eine Rundung, die niemand bestellt hat.
    """
    settings = get_settings()
    anzahl = int(settings.frei_ventil_stunden) + 1
    gerechnet = aus_datenlage(
        lage(
            zimmer=[zimmer(i) for i in (1, 2)],
            stunden=_offene_ventile({1: anzahl, 2: anzahl + 4}),
        )
    )

    inhalt = schnappschuss.nach_json(gerechnet)
    zurueck = schnappschuss.aus_json(inhalt)

    assert zurueck is not None
    assert zurueck.ab == gerechnet.ab
    assert zurueck.bis == gerechnet.bis
    assert zurueck.zimmer_gesamt == gerechnet.zimmer_gesamt
    assert len(zurueck.faelle) == len(gerechnet.faelle)
    vorher, nachher = gerechnet.faelle[0].befund, zurueck.faelle[0].befund
    assert nachher == vorher, "Befund, Vorschlag und Posten unveraendert"
    assert isinstance(nachher.posten[0].schwere, Decimal)
    assert nachher.kategorie is vorher.kategorie
    assert nachher.umfang is vorher.umfang


def test_ein_fremdes_format_wird_uebergangen() -> None:
    """Andere Formatversion: ``None``, und die Oberflaeche sagt „wird berechnet".

    **Nicht** ein Fehler und nicht ein halb gelesenes Ergebnis: der
    naechste Lauf ist in hoechstens dreissig Minuten da (``VERSION``).
    """
    gerechnet = aus_datenlage(lage(zimmer=[zimmer(1)]))
    inhalt = schnappschuss.nach_json(gerechnet)

    assert schnappschuss.aus_json(inhalt) is not None
    assert schnappschuss.aus_json({**inhalt, "version": schnappschuss.VERSION + 1}) is None
    # Und ein Feld, das fehlt, ist derselbe Fall.
    ohne_faelle = {k: v for k, v in inhalt.items() if k != "faelle"}
    assert schnappschuss.aus_json(ohne_faelle) is None

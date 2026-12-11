"""Die vier Entscheidungen **ueber** Befunde (``auffaelligkeiten/dienst``).

Die Regeln sagen, was sie sehen; hier wird entschieden, was davon
gezeigt wird. Geprueft sind genau die vier Entscheidungen, die deshalb
nicht in den Regeln stehen:

1. **Gross genug** — fuenf Zimmer oder zwanzig Prozent einer Gruppe, und
   nicht fuer Einzelzimmer-, Geraete- und Haus-Regeln.
2. **Genug Wetter** — Regel 6 und 20 warten, und sie sagen es („sammelt
   Daten") statt stumm zu fehlen.
3. **Weggeklickt** — mit Zahlenstand, mit Rueckweg, und mit dem
   Wiederkommen bei deutlicher Aenderung.
4. **Tipp** — hoechstens drei, nur die genannten Regeln, nur ab drei
   Tagen in Folge.

**Die Datenlage ist gesetzt, nicht geladen.** ``lade_datenlage`` ist hier
ersetzt: geprueft werden die Entscheidungen, nicht das Laden. Dass das
Laden selbst gegen echtes Postgres laeuft, prueft
``test_datenlage_laden`` am Ende dieser Datei — mit demselben Fenster und
derselben Sitzung.

Das Wegklicken braucht die Datenbank (eine Zeile und ein Audit-Eintrag),
deshalb laeuft der zweite Teil nur mit ``TEST_DATABASE_URL``. Der erste
Teil ist eine reine Funktion und laeuft immer.
"""

from __future__ import annotations

import os
import uuid
from collections.abc import AsyncIterator, Iterator
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
import pytest_asyncio
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from heizung.auffaelligkeiten import dienst, schnappschuss
from heizung.auffaelligkeiten.basis import Befund, Kategorie, Regel, Umfang, Vorschlag
from heizung.auffaelligkeiten.datenlage import Datenlage
from heizung.auth.password import hash_password
from heizung.config import get_settings
from heizung.models.auffaelligkeit import AuffaelligkeitWeggeklickt
from heizung.models.business_audit import BusinessAudit
from heizung.models.enums import Orientation, UserRole
from heizung.models.user import User
from tests.bausteine_auffaelligkeiten import (
    AB,
    BIS,
    aufenthalt,
    drehung,
    haustag,
    lage,
    ortstag,
    signatur,
    signaturpunkt,
    stunde,
    stundenreihe,
    wann,
    wetterstand,
    zimmer,
)

TEST_DB_URL = os.environ.get("TEST_DATABASE_URL")


@pytest.fixture(autouse=True)
def _vorgaben(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("ENVIRONMENT", "test")
    monkeypatch.setenv("ALLOW_DEFAULT_SECRETS", "1")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


# ---------------------------------------------------------------------------
# Entscheidung 4, als reine Funktion
# ---------------------------------------------------------------------------


def _fall(
    nummer: int,
    *,
    tipp_faehig: bool = True,
    tage: int | None = 5,
    weggeklickt: datetime | None = None,
    wieder: datetime | None = None,
) -> dienst.Fall:
    befund = Befund(
        regel=f"regel{nummer}",
        schluessel=f"regel{nummer}:x",
        titel=f"Regel {nummer}",
        befund="etwas",
        vorschlag=Vorschlag(text="etwas tun"),
        kategorie=Kategorie.KOMFORT,
        umfang=Umfang.GRUPPE,
        zimmer=6,
        zimmer_gesamt=10,
        anteil_pct=60,
        tage_in_folge=tage,
    )
    return dienst.Fall(
        befund=befund,
        nummer=nummer,
        braucht_wetter=False,
        tipp_faehig=tipp_faehig,
        weggeklickt_am=weggeklickt,
        wieder_seit=wieder,
    )


# ---------------------------------------------------------------------------
# Die betroffenen Zimmer: Anzeige bleibt die Nummer, Kennung kommt dazu
# ---------------------------------------------------------------------------


def _regel(schluessel: str, *, zimmer: bool) -> Regel:
    """Eine Regel-Beschreibung ohne Pruefung — nur ihre Angaben zaehlen hier."""
    return Regel(
        schluessel=schluessel,
        nummer=1,
        titel="egal",
        kategorie=Kategorie.KOMFORT,
        umfang=Umfang.ZIMMER,
        pruefe=lambda _lage: [],
        betroffene_sind_zimmer=zimmer,
    )


def _mit_betroffenen(*eintraege: str) -> Befund:
    return Befund(
        regel="r",
        schluessel="r:x",
        titel="t",
        befund="b",
        vorschlag=Vorschlag(text="etwas tun"),
        kategorie=Kategorie.KOMFORT,
        umfang=Umfang.ZIMMER,
        zimmer=len(eintraege),
        betroffene=eintraege,
    )


def test_eine_zimmernummer_bekommt_ihre_kennung() -> None:
    """Angezeigt wird „12a", verlinkt wird die Kennung.

    Die Zuordnung kommt aus der Datenlage und nicht aus dem Text — eine
    Nummer wie „12a" ist keine Zahl und laesst sich nicht umrechnen
    (Paragraph 5.16: ein Pfad wird zusammengesetzt, nicht geraten).
    """
    ergebnis = dienst._betroffene(
        _mit_betroffenen("12a", "13"),
        _regel("egal", zimmer=True),
        {"12a": 7, "13": 8},
    )

    assert [(e.text, e.room_id) for e in ergebnis] == [("12a", 7), ("13", 8)]


def test_eine_unbekannte_nummer_bleibt_ohne_link() -> None:
    """Kein Zimmer zur Nummer heisst kein Link, nicht ein geratener.

    Vorkommen kann das, wenn ein Zimmer nach dem Messen umbenannt oder
    geloescht wurde: die Messwerte tragen die alte Nummer, die Zimmerliste
    des Fensters nicht mehr.
    """
    ergebnis = dienst._betroffene(
        _mit_betroffenen("12a", "weg"),
        _regel("egal", zimmer=True),
        {"12a": 7},
    )

    assert [(e.text, e.room_id) for e in ergebnis] == [("12a", 7), ("weg", None)]


def test_tage_bekommen_keine_kennung_auch_wenn_ein_zimmer_so_heisst() -> None:
    """Regel 20 nennt **Tage** — und das entscheidet die Regel, nicht der Text.

    Der Fall ist mit Absicht gemein: ein Zimmer traegt die Nummer
    „05.12.". Wer die Eintraege einfach gegen die Zimmerliste haelt,
    verlinkt hier ein Zimmer, von dem im Befund nie die Rede war — und
    zwar genau einmal im Jahr, an dem Tag, an dem niemand damit rechnet.
    """
    ergebnis = dienst._betroffene(
        _mit_betroffenen("05.12.", "06.12."),
        _regel("heizbedarf_hoch", zimmer=False),
        {"05.12.": 99},
    )

    assert [(e.text, e.room_id) for e in ergebnis] == [("05.12.", None), ("06.12.", None)]


def _ergebnis(faelle: list[dienst.Fall]) -> dienst.Auffaelligkeiten:
    return dienst.Auffaelligkeiten(faelle=faelle, wartend=[], ab=AB, bis=BIS, zimmer_gesamt=10)


def test_die_kachel_zeigt_hoechstens_drei_in_regelreihenfolge() -> None:
    """Die Reihenfolge ist die Regelnummer und keine Rangliste.

    Eine Sortierung nach „Wichtigkeit" waere eine Zahl, die niemand
    belegen kann (``dienst.tipps``).
    """
    settings = get_settings()
    ergebnis = _ergebnis([_fall(n) for n in (8, 1, 16, 4)])

    gezeigt = dienst.tipps(ergebnis, settings=settings)

    assert len(gezeigt) == settings.tipps_max
    assert [f.nummer for f in gezeigt] == [1, 4, 8]


def test_ohne_drei_tage_in_folge_kein_tipp() -> None:
    settings = get_settings()
    zu_kurz = settings.tipps_min_tage_folge - 1
    gezeigt = dienst.tipps(_ergebnis([_fall(1, tage=zu_kurz)]), settings=settings)
    assert gezeigt == []


def test_eine_regel_ohne_tipp_nummer_kommt_nicht_in_die_kachel() -> None:
    gezeigt = dienst.tipps(_ergebnis([_fall(2, tipp_faehig=False)]))
    assert gezeigt == []


def test_ein_fall_ohne_tageszaehlung_kommt_nicht_in_die_kachel() -> None:
    """``tage_in_folge is None`` heisst „nicht ermittelt".

    Als „lange genug" gelesen waere es ein Tipp auf dem Dashboard, der
    sich auf eine Zahl stuetzt, die es nicht gibt (Paragraph 5.79).
    """
    assert dienst.tipps(_ergebnis([_fall(7, tage=None)])) == []


def test_weggeklickte_faelle_sind_keine_tipps() -> None:
    weg = _fall(1, weggeklickt=BIS)
    assert weg.weggeklickt is True
    assert dienst.tipps(_ergebnis([weg])) == []


def test_ein_wiedergekommener_fall_ist_wieder_ein_tipp() -> None:
    """Weggeklickt **und** wieder aufgetaucht ist nicht weggeklickt.

    ``Fall.weggeklickt`` ist deshalb kein Blick auf ``weggeklickt_am``
    allein — sonst waere ein Fall, der sich verdoppelt hat, dauerhaft
    unsichtbar.
    """
    wieder = _fall(1, weggeklickt=AB, wieder=BIS)
    assert wieder.weggeklickt is False
    assert [f.nummer for f in dienst.tipps(_ergebnis([wieder]))] == [1]


# ---------------------------------------------------------------------------
# Datenbank: Entscheidungen 1 bis 3 im Durchgang
# ---------------------------------------------------------------------------

db = pytest.mark.skipif(
    not TEST_DB_URL, reason="TEST_DATABASE_URL nicht gesetzt - DB-Tests brauchen Postgres"
)


@pytest_asyncio.fixture
async def session() -> AsyncIterator[AsyncSession]:
    """Eine Sitzung — und eine leere Wegklick-Tabelle.

    Die Tabelle wird **ganz** geleert, vorher und nachher. Anders als bei
    Zimmern gibt es hier keinen Test-Praefix, an dem sich fremde Zeilen
    unterscheiden liessen: der Schluessel ist der Fall, und den bestimmt
    die Regel. Eine Zeile aus einem frueheren Lauf wuerde einen Fall als
    weggeklickt zeigen, den der Test sichtbar erwartet (Paragraph 5.39 —
    die zweite Verteidigungslinie, ein Filter auf eigene Zeilen, faellt
    hier weg).
    """
    if not TEST_DB_URL:
        pytest.skip("TEST_DATABASE_URL nicht gesetzt")
    engine = create_async_engine(TEST_DB_URL)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    async with maker() as s:
        await s.execute(text("DELETE FROM auffaelligkeit_weggeklickt"))
        await s.commit()
        yield s
        await s.execute(text("DELETE FROM auffaelligkeit_weggeklickt"))
        await s.commit()
    await engine.dispose()


@pytest_asyncio.fixture
async def benutzer(session: AsyncSession) -> AsyncIterator[int]:
    """Ein Benutzer fuer den Audit-Eintrag — und sein Aufraeumen.

    Die Reihenfolge beim Loeschen ist FK-sicher: erst die Audit-Zeilen,
    dann die Wegklick-Zeilen, dann der Benutzer. Der Test committet
    (``wegklicken`` schreibt), ein Rollback greift also nicht
    (Paragraph 5.60).
    """
    suffix = uuid.uuid4().hex[:8]
    nutzer = User(
        email=f"auff-{suffix}@test.example.com",
        password_hash=hash_password("AuffaelligkeitTest12345!"),
        role=UserRole.ADMIN,
        is_active=True,
        must_change_password=False,
    )
    session.add(nutzer)
    await session.flush()
    nutzer_id = nutzer.id
    await session.commit()
    try:
        yield nutzer_id
    finally:
        await session.execute(
            text("DELETE FROM business_audit WHERE user_id = :u"), {"u": nutzer_id}
        )
        await session.execute(
            text("DELETE FROM auffaelligkeit_weggeklickt WHERE weggeklickt_von = :u"),
            {"u": nutzer_id},
        )
        await session.execute(text('DELETE FROM "user" WHERE id = :u'), {"u": nutzer_id})
        await session.commit()


def _setze_datenlage(monkeypatch: pytest.MonkeyPatch, gesetzt: Datenlage) -> None:
    async def _laden(_session: AsyncSession, *, jetzt: datetime | None = None) -> Datenlage:
        return gesetzt

    monkeypatch.setattr(dienst, "lade_datenlage", _laden)


def _drehlage(*, zimmer_mit_drehung: int, zimmer_gesamt: int, tage: int = 3) -> Datenlage:
    """Ein Raumtyp mit ``zimmer_gesamt`` belegten Zimmern, davon einige drehen.

    Alle Drehungen liegen auf aufeinanderfolgenden Tagen, damit
    ``tage_in_folge`` gesetzt ist — das Gate der Tipps-Kachel.
    """
    zimmerliste = [zimmer(i, raumtyp="Suite", raumtyp_id=2) for i in range(1, zimmer_gesamt + 1)]
    stunden = [
        stunde(i, wann(1, 12), ist="22.0", soll="22.0", belegt=6)
        for i in range(1, zimmer_gesamt + 1)
    ]
    drehungen = [
        drehung(i, wann(tag, 16), neu="23.0", damals="22.0")
        for i in range(1, zimmer_mit_drehung + 1)
        for tag in range(1, tage + 1)
    ]
    return lage(zimmer=zimmerliste, stunden=stunden, drehungen=drehungen)


def _vorheizlage(zimmer_anzahl: int) -> Datenlage:
    """Zimmer, die alle zu lange vorgeheizt haben (Regel 7).

    Regel 7 nennt **keinen Anteil** — ihr Befund traegt nur die Zahl der
    Zimmer. Damit prueft sie den Zweig „mindestens fuenf Zimmer" der
    Schranke in Reinform; die Drehring-Regeln koennen das nicht, weil sie
    mit ``drehung_zimmer_anteil_pct`` (30 Prozent) eine **eigene**, hoehere
    Schwelle haben und den 17-Prozent-Fall nie bis zur Schranke tragen.
    """
    ankunft = wann(3, 14)
    vorlauf = int(get_settings().vorheiz_vorlauf_h) + 3
    zimmerliste = []
    stunden = []
    aufenthalte = []
    for i in range(1, zimmer_anzahl + 1):
        zimmerliste.append(zimmer(i))
        stunden += stundenreihe(
            i, ankunft - timedelta(hours=vorlauf), vorlauf, ist="22.0", soll="22.0"
        )
        aufenthalte.append(aufenthalt(i, ankunft, wann(5, 11), nummer=i))
    return lage(zimmer=zimmerliste, stunden=stunden, aufenthalte=aufenthalte)


@db
@pytest.mark.asyncio
async def test_vier_zimmer_ohne_anteil_fallen_durch_die_schranke(
    session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Weder fuenf Zimmer noch ein Anteil — also nicht gezeigt.

    Der Befund **gibt es**: die Regel hat ihn gemeldet. Die Schranke
    entscheidet, dass vier Zimmer in diesem Haus keine Hausentscheidung
    tragen (Spezifikation C).
    """
    settings = get_settings()
    knapp = settings.auffaellig_min_zimmer - 1
    _setze_datenlage(monkeypatch, _vorheizlage(knapp))

    ergebnis = await dienst.lies_auffaelligkeiten(session, aufraeumen=False)

    assert [f.befund.regel for f in ergebnis.faelle] == []


@db
@pytest.mark.asyncio
async def test_fuenf_zimmer_genuegen_auch_ohne_anteil(
    session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Dieselbe Lage mit einem Zimmer mehr — und sie steht in der Liste.

    **``regel7_stumm_tage`` wird hier auf 0 gesetzt** (S1 vom 10.12.2026).
    Regel 7 schweigt sonst, solange das Fenster in die Tage hineinreicht,
    in denen die Engine keine Sollwerte gesendet hat. Gegenstand dieses
    Tests ist aber die **Schranke** der Regel, nicht ihr Schweigen — und
    ein Test, der nur bis zu einem Datum gruen ist, ist ein Test mit
    Ablaufdatum (Paragraph 5.59, Nachtrag vom 01.11.2026).
    """
    monkeypatch.setenv("REGEL7_STUMM_TAGE", "0")
    monkeypatch.setenv("STEUERUNG_AKTIV_AB", "2000-01-01")
    get_settings.cache_clear()
    settings = get_settings()
    _setze_datenlage(monkeypatch, _vorheizlage(settings.auffaellig_min_zimmer))

    ergebnis = await dienst.lies_auffaelligkeiten(session, aufraeumen=False)

    treffer = [f for f in ergebnis.faelle if f.befund.regel == "zu_frueh_vorgeheizt"]
    assert len(treffer) == 1
    assert treffer[0].befund.zimmer == settings.auffaellig_min_zimmer
    assert treffer[0].befund.anteil_pct is None, "diese Regel kennt keinen Anteil"


@db
@pytest.mark.asyncio
async def test_der_anteil_allein_genuegt_fuer_eine_kleine_gruppe(
    session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Zwei von vier Zimmern sind ein Befund, obwohl es keine fuenf sind.

    ``oder`` und nicht ``und``: mit ``und`` wuerde eine kleine Gruppe nie
    melden (``dienst._gross_genug``).
    """
    settings = get_settings()
    _setze_datenlage(monkeypatch, _drehlage(zimmer_mit_drehung=2, zimmer_gesamt=4))

    ergebnis = await dienst.lies_auffaelligkeiten(session, aufraeumen=False)

    treffer = [f for f in ergebnis.faelle if f.befund.regel == "tags_hoch"]
    assert len(treffer) == 1
    assert treffer[0].befund.zimmer < settings.auffaellig_min_zimmer
    assert treffer[0].befund.anteil_pct == 50


@db
@pytest.mark.asyncio
async def test_eine_haus_regel_kennt_keine_schranke(
    session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Regel 20 nennt kein Zimmer — mit der Schranke waere sie stumm.

    Sie ist die Abweichung, die ``OHNE_SCHRANKE`` begruendet: ``zimmer``
    ist 0, ``anteil_pct`` ``None``, und beide Zweige der Schranke wuerden
    sie verschlucken (``basis.Umfang.HAUS``).
    """
    settings = get_settings()
    ueber = str(settings.signatur_ausreisser_pct + Decimal("10"))
    tage = [ortstag(i) for i in range(1, settings.signatur_ausreisser_tage + 1)]
    _setze_datenlage(
        monkeypatch,
        lage(
            zimmer=[zimmer(1)],
            haustage=[haustag(tag) for tag in tage],
            signatur=signatur([signaturpunkt(tag, abweichung_pct=ueber) for tag in tage]),
        ),
    )

    ergebnis = await dienst.lies_auffaelligkeiten(session, aufraeumen=False)

    treffer = [f for f in ergebnis.faelle if f.befund.regel == "heizbedarf_hoch"]
    assert len(treffer) == 1
    assert treffer[0].befund.zimmer == 0
    assert treffer[0].befund.umfang is Umfang.HAUS


@db
@pytest.mark.asyncio
async def test_eine_einzelzimmer_regel_kennt_keine_schranke(
    session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Ein einzelnes Zimmer ist genau der Fall, den Regel 11 sucht.

    Mit der Schranke waere sie stumm — ``Umfang.ZIMMER`` steht deshalb in
    ``OHNE_SCHRANKE``.
    """
    settings = get_settings()
    offen = settings.frei_ventil_pct + 30
    anzahl = int(settings.frei_ventil_stunden) + 2
    _setze_datenlage(
        monkeypatch,
        lage(
            zimmer=[zimmer(1)],
            stunden=stundenreihe(1, wann(2, 10), anzahl, ist="22.0", soll="18.0", ventil=offen),
        ),
    )

    ergebnis = await dienst.lies_auffaelligkeiten(session, aufraeumen=False)

    treffer = [f for f in ergebnis.faelle if f.befund.regel == "frei_ventil_offen"]
    assert len(treffer) == 1
    assert treffer[0].befund.zimmer == 1


@db
@pytest.mark.asyncio
async def test_ohne_wetter_warten_die_wetter_regeln_mit_namen(
    session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """„Sammelt Daten" und nicht „alles in Ordnung" (Paragraph 5.79).

    Und mit Namen: eine Regel, die stillschweigend fehlt, sieht aus wie
    eine, die nichts gefunden hat.
    """
    settings = get_settings()
    zu_wenig = settings.wetter_min_tage - 1
    _setze_datenlage(
        monkeypatch,
        lage(zimmer=[zimmer(1)], wetterstand_=wetterstand(tage=zu_wenig)),
    )

    ergebnis = await dienst.lies_auffaelligkeiten(session, aufraeumen=False)

    # Regel 7 steht seit dem 10.12.2026 mit **eigenem Grund** in derselben
    # Liste (S1). Geprueft wird deshalb getrennt: die Wetter-Regeln nennen
    # Tage, die stummen nennen einen Satz. Beide in einer Liste ist
    # Absicht — fuer den Leser ist es dieselbe Aussage.
    wetter = [w for w in ergebnis.wartend if w.grund is None]
    stumm = [w for w in ergebnis.wartend if w.grund is not None]
    assert {w.nummer for w in wetter} == {6, 20}
    assert {w.nummer for w in stumm} == {7}
    for wartend in wetter:
        assert wartend.tage_vorhanden == zu_wenig
        assert wartend.tage_noetig == settings.wetter_min_tage
        assert wartend.titel
    for wartend in stumm:
        assert wartend.titel
        assert "urteilt wieder ab" in (wartend.grund or "")


@db
@pytest.mark.asyncio
async def test_mit_genug_wetter_wartet_niemand(
    session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Genug Wetter **und** keine Stummschaltung — dann wartet niemand.

    Das zweite ist seit dem 10.12.2026 noetig: Regel 7 schweigt bis
    14 Tage nach ``steuerung_aktiv_ab``, und das ist kein Warten auf
    Wetter. Der Test setzt beides, damit er die Aussage prueft, die sein
    Name nennt.
    """
    monkeypatch.setenv("REGEL7_STUMM_TAGE", "0")
    monkeypatch.setenv("STEUERUNG_AKTIV_AB", "2000-01-01")
    get_settings.cache_clear()
    settings = get_settings()
    _setze_datenlage(
        monkeypatch,
        lage(zimmer=[zimmer(1)], wetterstand_=wetterstand(tage=settings.wetter_min_tage)),
    )

    ergebnis = await dienst.lies_auffaelligkeiten(session, aufraeumen=False)

    assert ergebnis.wartend == []


@db
@pytest.mark.asyncio
async def test_ein_weggeklickter_fall_verschwindet_aus_der_liste(
    session: AsyncSession, monkeypatch: pytest.MonkeyPatch, benutzer: int
) -> None:
    _setze_datenlage(monkeypatch, _drehlage(zimmer_mit_drehung=2, zimmer_gesamt=4))

    vorher = await dienst.lies_auffaelligkeiten(session, aufraeumen=False)
    fall = next(f for f in vorher.faelle if f.befund.regel == "tags_hoch")

    await dienst.wegklicken(
        session,
        regel=fall.befund.regel,
        schluessel=fall.befund.schluessel,
        zimmer=fall.befund.zimmer,
        anteil_pct=fall.befund.anteil_pct,
        user_id=benutzer,
    )
    await session.commit()

    nachher = await dienst.lies_auffaelligkeiten(session, aufraeumen=False)
    assert [f.befund.schluessel for f in nachher.sichtbare if f.befund.regel == "tags_hoch"] == []
    assert nachher.faelle == [], "ohne Filter steht er nicht einmal in der Liste"

    mit_filter = await dienst.lies_auffaelligkeiten(
        session, mit_weggeklickten=True, aufraeumen=False
    )
    weg = next(f for f in mit_filter.faelle if f.befund.regel == "tags_hoch")
    assert weg.weggeklickt is True
    assert weg.weggeklickt_am is not None


@db
@pytest.mark.asyncio
async def test_das_wegklicken_steht_im_audit(session: AsyncSession, benutzer: int) -> None:
    """Mit dem Fall in den Werten — ``target_id`` ist eine Zahl.

    Der Fall selbst ist eine Zeichenkette und steht deshalb in
    ``new_value`` (``dienst.wegklicken``).
    """
    await dienst.wegklicken(
        session,
        regel="tags_hoch",
        schluessel="tags_hoch:Suite",
        zimmer=2,
        anteil_pct=50,
        user_id=benutzer,
        request_ip="203.0.113.7",
    )
    await session.commit()

    zeile = (
        (
            await session.execute(
                select(BusinessAudit)
                .where(BusinessAudit.user_id == benutzer)
                .order_by(BusinessAudit.id.desc())
            )
        )
        .scalars()
        .first()
    )

    assert zeile is not None
    assert zeile.action == "auffaelligkeit_weggeklickt"
    assert zeile.target_type == "auffaelligkeit"
    assert isinstance(zeile.new_value, dict)
    assert zeile.new_value["fall"] == "tags_hoch:Suite"
    assert zeile.new_value["zimmer"] == 2


@db
@pytest.mark.asyncio
async def test_zweimal_wegklicken_ueberschreibt_den_stand(
    session: AsyncSession, benutzer: int
) -> None:
    for zahl in (2, 4):
        await dienst.wegklicken(
            session,
            regel="tags_hoch",
            schluessel="tags_hoch:Suite",
            zimmer=zahl,
            anteil_pct=10 * zahl,
            user_id=benutzer,
        )
    await session.commit()

    zeilen = (await session.execute(select(AuffaelligkeitWeggeklickt))).scalars().all()
    assert len(zeilen) == 1, "ein Fall, eine Zeile"
    assert zeilen[0].zimmer_stand == 4
    assert zeilen[0].anteil_stand == 40


@db
@pytest.mark.asyncio
async def test_ein_zurueckgeholter_fall_ist_wieder_sichtbar(
    session: AsyncSession, monkeypatch: pytest.MonkeyPatch, benutzer: int
) -> None:
    """Und der Rueckweg steht im Audit — mit einem Wert, nicht mit ``null``.

    ``business_audit.new_value`` ist ``NOT NULL`` (Migration 0014); der
    neue Zustand ist „wieder sichtbar" und damit eine Aussage.
    """
    _setze_datenlage(monkeypatch, _drehlage(zimmer_mit_drehung=2, zimmer_gesamt=4))
    await dienst.wegklicken(
        session,
        regel="tags_hoch",
        schluessel="tags_hoch:Suite",
        zimmer=2,
        anteil_pct=50,
        user_id=benutzer,
    )
    await session.commit()

    zurueck = await dienst.zuruecknehmen(
        session, regel="tags_hoch", schluessel="tags_hoch:Suite", user_id=benutzer
    )
    await session.commit()

    assert zurueck is True
    ergebnis = await dienst.lies_auffaelligkeiten(session, aufraeumen=False)
    assert [f.befund.regel for f in ergebnis.sichtbare] == ["tags_hoch"]

    letzte = (
        (
            await session.execute(
                select(BusinessAudit)
                .where(BusinessAudit.user_id == benutzer)
                .order_by(BusinessAudit.id.desc())
            )
        )
        .scalars()
        .first()
    )
    assert letzte is not None
    assert letzte.action == "auffaelligkeit_zurueckgeholt"
    assert letzte.new_value is not None


@db
@pytest.mark.asyncio
async def test_zuruecknehmen_ohne_wegklicken_ist_kein_fehler(
    session: AsyncSession, benutzer: int
) -> None:
    """Das Ziel ist erreicht — der Fall ist sichtbar (Endpoint: kein 404)."""
    assert (
        await dienst.zuruecknehmen(
            session, regel="tags_hoch", schluessel="tags_hoch:gibt_es_nicht", user_id=benutzer
        )
        is False
    )


@db
@pytest.mark.asyncio
async def test_bei_deutlich_mehr_zimmern_kommt_der_fall_wieder(
    session: AsyncSession, monkeypatch: pytest.MonkeyPatch, benutzer: int
) -> None:
    """Zwei weggeklickt, jetzt vier: die Haelfte mehr genuegt.

    Ohne diesen Weg verschwaende ein Problem, das schlimmer wird
    (``models/auffaelligkeit``, Begruendung des Zahlenstands).
    """
    await dienst.wegklicken(
        session,
        regel="tags_hoch",
        schluessel="tags_hoch:Suite",
        zimmer=2,
        anteil_pct=50,
        user_id=benutzer,
    )
    await session.commit()

    _setze_datenlage(monkeypatch, _drehlage(zimmer_mit_drehung=4, zimmer_gesamt=8))
    ergebnis = await dienst.lies_auffaelligkeiten(session, aufraeumen=False)

    fall = next(f for f in ergebnis.faelle if f.befund.regel == "tags_hoch")
    assert fall.weggeklickt is False
    assert fall.wieder_seit == BIS
    assert fall.weggeklickt_am is not None, "woher er kommt, bleibt sichtbar"


@db
@pytest.mark.asyncio
async def test_bei_deutlich_hoeherem_anteil_kommt_der_fall_wieder(
    session: AsyncSession, monkeypatch: pytest.MonkeyPatch, benutzer: int
) -> None:
    """Prozent**punkte** und nicht Prozent: von 25 auf 50 ist eine neue Lage."""
    settings = get_settings()
    await dienst.wegklicken(
        session,
        regel="tags_hoch",
        schluessel="tags_hoch:Suite",
        zimmer=2,
        anteil_pct=25,
        user_id=benutzer,
    )
    await session.commit()

    _setze_datenlage(monkeypatch, _drehlage(zimmer_mit_drehung=2, zimmer_gesamt=4))
    ergebnis = await dienst.lies_auffaelligkeiten(session, aufraeumen=False)

    fall = next(f for f in ergebnis.faelle if f.befund.regel == "tags_hoch")
    assert fall.befund.anteil_pct == 50
    assert Decimal(50) >= Decimal(25) + settings.wieder_anteil_plus_punkte
    assert fall.wieder_seit == BIS


@db
@pytest.mark.asyncio
async def test_eine_kleine_aenderung_laesst_ihn_weggeklickt(
    session: AsyncSession, monkeypatch: pytest.MonkeyPatch, benutzer: int
) -> None:
    """Von 50 auf 60 Prozent bei gleicher Zimmerzahl ist keine neue Lage."""
    await dienst.wegklicken(
        session,
        regel="tags_hoch",
        schluessel="tags_hoch:Suite",
        zimmer=3,
        anteil_pct=50,
        user_id=benutzer,
    )
    await session.commit()

    _setze_datenlage(monkeypatch, _drehlage(zimmer_mit_drehung=3, zimmer_gesamt=5))
    ergebnis = await dienst.lies_auffaelligkeiten(session, mit_weggeklickten=True, aufraeumen=False)

    fall = next(f for f in ergebnis.faelle if f.befund.regel == "tags_hoch")
    assert fall.befund.anteil_pct == 60
    assert fall.weggeklickt is True
    assert fall.wieder_seit is None


@db
@pytest.mark.asyncio
async def test_ein_beendeter_fall_verliert_seine_wegklick_zeile(
    session: AsyncSession, monkeypatch: pytest.MonkeyPatch, benutzer: int
) -> None:
    """Tritt er spaeter wieder auf, ist das ein **neuer** Fall.

    Sonst wuerde er an einem Zahlenstand von vor Wochen gemessen
    (``dienst._vergessen``).
    """
    await dienst.wegklicken(
        session,
        regel="tags_hoch",
        schluessel="tags_hoch:Suite",
        zimmer=2,
        anteil_pct=50,
        user_id=benutzer,
    )
    await session.commit()

    # Eine Datenlage, in der nichts auffaellt: der Fall ist beendet.
    _setze_datenlage(monkeypatch, lage(zimmer=[zimmer(1)]))
    await dienst.lies_auffaelligkeiten(session)
    await session.commit()

    zeilen = (await session.execute(select(AuffaelligkeitWeggeklickt))).scalars().all()
    assert zeilen == []


@db
@pytest.mark.asyncio
async def test_ohne_aufraeumen_bleibt_die_zeile_stehen(
    session: AsyncSession, monkeypatch: pytest.MonkeyPatch, benutzer: int
) -> None:
    """Der Schalter ist der Grund, warum ein Lesen schreiben darf.

    Wer nur lesen will (ein Bericht, ein Test), schaltet es ab — und
    bekommt dieselbe Liste.
    """
    await dienst.wegklicken(
        session,
        regel="tags_hoch",
        schluessel="tags_hoch:Suite",
        zimmer=2,
        anteil_pct=50,
        user_id=benutzer,
    )
    await session.commit()

    _setze_datenlage(monkeypatch, lage(zimmer=[zimmer(1)]))
    await dienst.lies_auffaelligkeiten(session, aufraeumen=False)
    await session.commit()

    zeilen = (await session.execute(select(AuffaelligkeitWeggeklickt))).scalars().all()
    assert len(zeilen) == 1


@db
@pytest.mark.asyncio
async def test_eine_gefallene_regel_nimmt_die_uebrigen_nicht_mit(
    session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Zonen-Isolation der Engine, auf Regeln uebertragen (AE-54).

    Faellt eine Regel, fehlt **ihre** Zeile und nicht der ganze
    Unterreiter — und der Fehler wird geloggt, nicht verschluckt.
    """
    _setze_datenlage(monkeypatch, _drehlage(zimmer_mit_drehung=2, zimmer_gesamt=4))

    def _faellt(_lage: Datenlage) -> list[Befund]:
        raise RuntimeError("Regel ist gefallen")

    from heizung.auffaelligkeiten.regeln import frei_ventil_offen, tags_hoch

    # ``Regel`` ist unveraenderlich (frozen) — ersetzt wird deshalb die
    # Registry, nicht das Feld. Das ist auch der ehrlichere Eingriff: so
    # laeuft der Dienst ueber eine Liste, in der eine Regel kaputt ist.
    kaputt = replace(frei_ventil_offen.REGEL, pruefe=_faellt)
    monkeypatch.setattr(dienst, "REGELN", (tags_hoch.REGEL, kaputt))
    ergebnis = await dienst.lies_auffaelligkeiten(session, aufraeumen=False)

    assert [f.befund.regel for f in ergebnis.faelle] == ["tags_hoch"]


@db
@pytest.mark.asyncio
async def test_ein_tipp_braucht_tage_in_folge(
    session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Derselbe Befund, einmal mit drei Tagen und einmal mit einem.

    Beides steht in der Liste; nur das erste kommt in die Kachel
    (Spezifikation D).
    """
    settings = get_settings()
    lang = _drehlage(zimmer_mit_drehung=2, zimmer_gesamt=4, tage=settings.tipps_min_tage_folge)
    _setze_datenlage(monkeypatch, lang)
    genug = await dienst.lies_auffaelligkeiten(session, aufraeumen=False)
    assert [f.nummer for f in dienst.tipps(genug)] == [1]

    _setze_datenlage(monkeypatch, _drehlage(zimmer_mit_drehung=2, zimmer_gesamt=4, tage=1))
    kurz = await dienst.lies_auffaelligkeiten(session, aufraeumen=False)
    assert [f.befund.regel for f in kurz.faelle] == ["tags_hoch"]
    assert dienst.tipps(kurz) == []


# ---------------------------------------------------------------------------
# Das Laden selbst — gegen echtes Postgres
# ---------------------------------------------------------------------------


@db
@pytest.mark.asyncio
async def test_das_laden_laeuft_gegen_echte_tabellen(session: AsyncSession) -> None:
    """Jede Abfrage von ``lade_datenlage`` einmal ausgefuehrt.

    Der Rest dieser Datei setzt die Datenlage; **dieser** Test ist der
    Grund, warum das zulaessig ist. Er prueft keine Zahlen — die haengen
    am Datenbestand des Laeufers —, sondern dass siebzehn Abfragen gegen
    das heutige Schema laufen und ein Fenster von der richtigen Breite
    ergeben. Eine umbenannte Spalte faellt hier auf und nirgends sonst
    (Paragraph 5.62: das Schema schlaegt die Annahme).
    """
    from heizung.auffaelligkeiten.datenlage import lade_datenlage

    settings = get_settings()
    jetzt = datetime(2026, 12, 5, 12, 0, tzinfo=UTC)

    geladen = await lade_datenlage(session, jetzt=jetzt)

    assert geladen.bis == jetzt
    assert (geladen.bis - geladen.ab).days == settings.auffaellig_fenster_tage
    assert geladen.checkin is not None
    assert geladen.checkout is not None
    assert str(geladen.tz)
    for z in geladen.zimmer:
        assert z.nummer
        assert z.nacht_von is not None and z.nacht_bis is not None
        assert z.richtung is None or isinstance(z.richtung, Orientation)
    for s in geladen.stunden:
        assert s.messwerte_belegt <= s.messwerte
        assert s.ort.utcoffset() is not None
    assert isinstance(geladen.wetterstand.tage, int)


@db
@pytest.mark.asyncio
async def test_der_ganze_durchgang_laeuft_gegen_echte_tabellen(session: AsyncSession) -> None:
    """Alle zwanzig Regeln ueber die echte Datenlage, ohne Ersatz.

    Was dabei gefunden wird, haengt am Datenbestand — geprueft ist, dass
    nichts faellt und dass jede Zeile vollstaendig ist.
    """
    ergebnis = await dienst.lies_auffaelligkeiten(session, jetzt=BIS)
    await session.commit()

    for fall in ergebnis.faelle:
        assert fall.befund.titel
        assert fall.befund.befund
        assert fall.befund.vorschlag.text
        assert 1 <= fall.nummer <= 20
        assert fall.befund.schluessel.startswith(fall.befund.regel)


@db
@pytest.mark.asyncio
async def test_der_schnappschuss_ueberlebt_die_datenbank(session: AsyncSession) -> None:
    """Rechnen, ablegen, lesen — und die Tabelle haelt **eine** Zeile.

    Der Weg des Hintergrund-Auftrags, gegen echtes Postgres: ohne diesen
    Test waere die Zusicherung „der Abruf liest eine Zeile" nur gegen
    Ersatzdaten geprueft, und ``JSONB`` mit ``Decimal`` als Zeichenkette
    ist genau die Naht, an der so etwas schiefgeht (Paragraph 5.50).
    """
    await session.execute(text("DELETE FROM auffaelligkeiten_stand"))
    await session.commit()

    gerechnet = await dienst.rechne(session, jetzt=BIS)
    erster = await schnappschuss.schreibe_stand(session, gerechnet, dauer_ms=19300)
    await session.commit()

    gelesen = await schnappschuss.lies_stand(session)
    assert gelesen is not None
    stand, berechnet_am = gelesen
    assert berechnet_am == erster
    assert len(stand.faelle) == len(gerechnet.faelle)
    assert stand.ab == gerechnet.ab
    assert [f.befund.schluessel for f in stand.faelle] == [
        f.befund.schluessel for f in gerechnet.faelle
    ]

    # Ein zweiter Lauf ersetzt den ersten. Zwei Staende waeren zwei
    # Wahrheiten mit einer Reihenfolge, die jemand lesen muesste.
    zweiter = await schnappschuss.schreibe_stand(session, gerechnet, dauer_ms=1)
    await session.commit()
    zeilen = (await session.execute(text("SELECT berechnet_am FROM auffaelligkeiten_stand"))).all()
    assert len(zeilen) == 1
    assert zeilen[0][0] == zweiter

    await session.execute(text("DELETE FROM auffaelligkeiten_stand"))
    await session.commit()


@db
@pytest.mark.asyncio
async def test_der_auftrag_raeumt_beendete_wegklicks_auf(
    session: AsyncSession, benutzer: int
) -> None:
    """Aufraeumen ist Sache des Auftrags, nicht des Abrufs (09.12.2026).

    Bis dahin loeschte der **Lesevorgang** die Zeilen beendeter Faelle.
    Jetzt tut es der Hintergrund-Auftrag, und der Abruf schreibt nicht
    mehr (``dienst.vergessene_wegklicks``).
    """
    await dienst.wegklicken(
        session,
        regel="tags_hoch",
        schluessel="tags_hoch:gibt-es-nicht-mehr",
        zimmer=4,
        anteil_pct=30,
        user_id=benutzer,
    )
    await session.commit()
    assert ("tags_hoch", "tags_hoch:gibt-es-nicht-mehr") in await dienst.weggeklickte(session)

    gerechnet = await dienst.rechne(session, jetzt=BIS)
    vergessen = await dienst.vergessene_wegklicks(session, dienst.gesehene_faelle(gerechnet))
    await session.commit()

    assert vergessen == 1
    assert await dienst.weggeklickte(session) == {}

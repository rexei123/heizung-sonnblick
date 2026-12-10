"""Der Dienst: Regeln laufen lassen und die Entscheidungen **ueber** Befunde.

Die zwanzig Regeln sagen, was sie sehen. Hier steht, was davon gezeigt
wird — und das sind vier Entscheidungen, die absichtlich **nicht** in den
Regeln stehen:

1. **Gross genug?** Mindestens fuenf Zimmer oder zwanzig Prozent einer
   Gruppe (Spezifikation C). Nicht fuer Einzelzimmer- und Geraete-Regeln:
   dort ist der Einzelfall der Gegenstand.
2. **Genug Wetter?** Regeln mit „braucht Wetter" urteilen erst ab
   ``wetter_min_tage``. Vorher sagt die Oberflaeche „sammelt Daten" —
   und zwar **mit Namen der Regel**, damit niemand sie fuer fehlend haelt.
3. **Weggeklickt?** Und wenn ja: hat sich die Lage deutlich genug
   geaendert, dass der Fall wiederkommt.
4. **Tipp?** Drei Zeilen auf dem Dashboard, aus den Regeln, die die
   Spezifikation dafuer nennt.

**Warum hier und nicht in den Regeln.** Jede dieser Entscheidungen gilt
fuer alle zwanzig. Zwanzig Mal „mindestens fuenf Zimmer" waere zwanzig
Gelegenheiten, es verschieden zu schreiben — und beim ersten
Nachjustieren ziehen nicht alle mit (Paragraph 5.53).

Dazu kommt seit dem 09.12.2026 eine fuenfte:

5. **Buendeln.** Sieben Regeln melden einen Fall je Zimmer, zwei je
   Geraet. Auf dem Produktivstand waren das 84 von 93 Karten — und 84
   Karten mit demselben Satz und anderer Nummer sind keine Liste. Der
   Dienst macht daraus **eine** Karte je Regel mit einer aufklappbaren
   Zimmerliste (``_buendel``).

**Teuer und billig sind getrennt — und das ist die Form dieses Moduls.**

``rechne`` laedt die Datenlage und laesst die Regeln laufen; das dauerte
am 09.12.2026 auf dem Produktivstand **19,3 Sekunden**, und der Browser
bricht nach 15 ab. Es laeuft deshalb nicht mehr im Abruf, sondern alle
dreissig Minuten im Hintergrund (``tasks/auffaelligkeiten_tasks``), und
das Ergebnis liegt als Schnappschuss in der Datenbank
(``auffaelligkeiten/schnappschuss``).

``mit_wegklick`` legt den Wegklick-Zustand auf ein fertiges Ergebnis —
eine Abfrage auf eine kleine Tabelle, Millisekunden. **Das** laeuft im
Abruf, und deshalb wirkt ein Wegklicken sofort, obwohl die Zahlen aus
dem Schnappschuss kommen.

``lies_auffaelligkeiten`` ist beides hintereinander. Es bleibt der Weg
fuer Tests und fuer den Hintergrund-Auftrag; **kein Endpunkt** ruft es
mehr auf.

**Eine Auffaelligkeit wird nicht gespeichert — der Schnappschuss ist
keine Ausnahme.** Er ist ein Zwischenergebnis mit Verfallsdatum und
keine Wahrheit: er wird bei jedem Lauf ersetzt, und fehlt er, sagt die
Oberflaeche „wird berechnet" und nicht „nichts gefunden". Gespeichert im
Sinne einer Entscheidung ist nur das Wegklicken samt Zahlenstand
(``models/auffaelligkeit``, dort die Begruendung).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from heizung.auffaelligkeiten.basis import Befund, Posten, Regel, Umfang, Vorschlag
from heizung.auffaelligkeiten.datenlage import Datenlage, lade_datenlage
from heizung.auffaelligkeiten.helfer import anteil_pct
from heizung.auffaelligkeiten.registry import REGELN, tipp_faehig
from heizung.config import Settings, get_settings
from heizung.models.auffaelligkeit import AuffaelligkeitWeggeklickt
from heizung.services.business_audit_service import record_business_action

logger = logging.getLogger(__name__)

#: Regeln, fuer die die Groessen-Schranke **nicht** gilt: ihr Gegenstand
#: ist ein einzelnes Zimmer, ein einzelnes Geraet oder das ganze Haus.
#: Die Schranke darauf anzuwenden hiesse, genau den Fall zu verschlucken,
#: den die Regel sucht (Spezifikation C: „ausser Einzelzimmer-Regeln").
#:
#: ``HAUS`` steht dabei nicht in der Spezifikation und ist eine
#: begruendete Abweichung: Regel 20 sagt etwas ueber den Heizbedarf des
#: **Hauses** an einzelnen Tagen. Sie nennt kein betroffenes Zimmer und
#: keinen Anteil einer Gruppe — mit der Schranke waere sie dauerhaft
#: stumm, also ein Melder, der nie meldet (``basis.Umfang.HAUS``).
OHNE_SCHRANKE = (Umfang.ZIMMER, Umfang.GERAET, Umfang.HAUS)


@dataclass(frozen=True, slots=True)
class Betroffen:
    """Ein Eintrag der Liste „betroffene" — Anzeige und Kennung.

    Angezeigt wird immer ``text``: die **Zimmernummer**, so wie sie im
    Haus an der Tuer steht („12a"). Eine ``room_id`` in der Anzeige waere
    eine Zahl, die niemand kennt.

    ``room_id`` ist dafuer da, dass die Oberflaeche einen Link bauen kann,
    ohne die Nummer zu zerlegen oder eine Zimmerliste nachzuladen. ``None``
    heisst: zu diesem Eintrag gibt es kein Zimmer — entweder weil er keines
    meint (Regel 20 nennt Tage) oder weil die Nummer in der Zimmerliste
    des Fensters nicht vorkommt. Dann steht der Text da, ohne Link; ein
    Link ins Nichts waere schlimmer (Paragraph 5.16: ein Pfad wird
    zusammengesetzt, nicht geraten).
    """

    text: str
    room_id: int | None = None


@dataclass(frozen=True, slots=True)
class Fall:
    """Ein Befund mit allem, was die Oberflaeche ueber ihn wissen muss."""

    befund: Befund
    nummer: int
    braucht_wetter: bool
    tipp_faehig: bool
    #: Die betroffenen Zimmer mit ihrer Kennung — aufgeloest im Dienst und
    #: nicht in der Regel. Die Zuordnung Nummer zu Kennung steht in der
    #: Datenlage, also genau einmal (Paragraph 5.53); zwanzig Regeln, die
    #: sie je mitfuehren, waeren zwanzig Gelegenheiten, sie zu verlieren.
    betroffene: tuple[Betroffen, ...] = ()
    weggeklickt_am: datetime | None = None
    #: Gesetzt, wenn der Fall weggeklickt **war** und wegen deutlicher
    #: Aenderung wieder erscheint. Die Oberflaeche sagt das — sonst steht
    #: ein weggeklickter Fall wieder da, ohne Grund.
    wieder_seit: datetime | None = None

    @property
    def weggeklickt(self) -> bool:
        return self.weggeklickt_am is not None and self.wieder_seit is None


@dataclass(frozen=True, slots=True)
class WartendeRegel:
    """Eine Regel, die noch nicht urteilt.

    Bis zum 10.12.2026 gab es dafuer genau einen Grund — fehlende
    Wetterdaten (Entscheidung 2). Seit S1 gibt es einen zweiten: Regel 7
    schweigt, solange das Analysefenster in die Zeit hineinreicht, in der
    die Engine nicht gesendet hat.

    **Beide in derselben Liste und nicht in zwei.** Fuer den Leser ist es
    dieselbe Aussage — „diese Regel urteilt heute nicht" —, und zwei
    Listen untereinander wuerden ihn fragen lassen, worin der Unterschied
    liegt. Der Unterschied steht im ``grund``.
    """

    schluessel: str
    nummer: int
    titel: str
    tage_vorhanden: int
    tage_noetig: int
    #: Der Grund als fertiger Satz, **wenn** es nicht das Wetter ist.
    #: ``None`` heisst „wartet auf Wetterdaten"; die Oberflaeche setzt
    #: dann ihren eigenen Satz mit den beiden Zahlen davor.
    #:
    #: Warum der Satz hier entsteht und nicht in der Oberflaeche: er nennt
    #: ein Datum aus der Konfiguration, und eine Oberflaeche, die
    #: Konfigurationswerte selbst zu Saetzen baut, ist die zweite Stelle,
    #: an der dasselbe entschieden wird (Paragraph 5.53).
    grund: str | None = None


@dataclass(frozen=True, slots=True)
class Auffaelligkeiten:
    """Das Ergebnis eines Durchgangs."""

    faelle: list[Fall]
    wartend: list[WartendeRegel]
    ab: datetime
    bis: datetime
    zimmer_gesamt: int

    @property
    def sichtbare(self) -> list[Fall]:
        return [f for f in self.faelle if not f.weggeklickt]


async def lies_auffaelligkeiten(
    session: AsyncSession,
    *,
    mit_weggeklickten: bool = False,
    jetzt: datetime | None = None,
    aufraeumen: bool = True,
) -> Auffaelligkeiten:
    """Rechnen **und** den Wegklick-Zustand auflegen, in einem Aufruf.

    Der Weg fuer Tests und fuer den Hintergrund-Auftrag. **Kein Endpunkt
    ruft ihn mehr**: der Teil, der hier 19 Sekunden braucht, steckt in
    ``rechne`` und laeuft im Hintergrund (Modul-Docstring).

    ``mit_weggeklickten`` nimmt die weggeklickten Faelle in die Liste auf
    (der Filter der Oberflaeche). Sie sind als solche gekennzeichnet; die
    Liste ohne sie liefert ``sichtbare``.

    ``aufraeumen`` loescht Wegklick-Zeilen, deren Fall nicht mehr
    auftritt: „endet die Auffaelligkeit und tritt spaeter neu auf, ist das
    ein neuer Fall" (Spezifikation). **Committet nicht** — das macht der
    Aufrufer (Paragraph 5.61).
    """
    rohstand = await rechne(session, jetzt=jetzt)
    weggeklickt = await weggeklickte(session)
    if aufraeumen:
        await _vergessen(session, weggeklickt, gesehene_faelle(rohstand))
    return mit_wegklick(rohstand, weggeklickt, mit_weggeklickten=mit_weggeklickten)


async def rechne(session: AsyncSession, *, jetzt: datetime | None = None) -> Auffaelligkeiten:
    """Die Datenlage laden, die Regeln laufen lassen, buendeln.

    **Der teure Teil**, und der einzige, der die Datenlage braucht: rund
    zwanzig Abfragen plus sechs je Relaiszone, breitestes Fenster 90 Tage
    (``datenlage.lade_datenlage``). Gemessen am 09.12.2026 auf dem
    Produktivstand: 19,3 Sekunden.

    Der Wegklick-Zustand steht hier **nicht** drin: ``weggeklickt_am``
    und ``wieder_seit`` sind ``None``, und zwar bei jedem Fall. Das ist
    kein Versehen, sondern die Trennung, die den Schnappschuss moeglich
    macht — wer ihn speichert, speichert keine Entscheidung eines
    Menschen mit, die sich in der Zwischenzeit aendern kann.
    """
    return aus_datenlage(await lade_datenlage(session, jetzt=jetzt))


def aus_datenlage(lage: Datenlage, *, settings: Settings | None = None) -> Auffaelligkeiten:
    """Die Regeln auf eine **fertige** Datenlage anwenden.

    Die Naht zwischen Laden und Rechnen, und sie liegt hier, damit die
    Rechnung ohne Datenbank pruefbar ist — dieselbe Entscheidung wie bei
    den Regeln selbst (``basis``, Modulkopf). Was ``rechne`` dazu tut,
    ist die eine teure Zeile davor.
    """
    s = settings or get_settings()
    #: Nummer zu Kennung, einmal fuer alle Regeln. Zimmernummern sind in
    #: der Datenbank eindeutig; stolpert eine Zuordnung doch, gewinnt die
    #: erste — und der Fall bekommt einen Link zu viel, nicht einen
    #: falschen Befund.
    nummern = {z.nummer: z.room_id for z in lage.zimmer}

    faelle: list[Fall] = []
    wartend: list[WartendeRegel] = []

    # S1 vom 10.12.2026: ab wann die Daten eine **gesteuerte** Anlage
    # beschreiben. Einmal gerechnet, nicht je Regel.
    stumm_bis = s.steuerung_aktiv_ab + timedelta(days=s.regel7_stumm_tage)

    for regel in REGELN:
        if regel.braucht_gesteuerte_daten and lage.ab.date() < stumm_bis:
            wartend.append(
                WartendeRegel(
                    schluessel=regel.schluessel,
                    nummer=regel.nummer,
                    titel=regel.titel,
                    tage_vorhanden=0,
                    tage_noetig=0,
                    grund=(
                        "urteilt wieder ab "
                        f"{stumm_bis.strftime('%d.%m.%Y')}. Bis dahin reicht "
                        "der Zeitraum in die Tage hinein, in denen die "
                        "Steuerung keine Sollwerte gesendet hat — die Zimmer "
                        "sind nie abgekühlt, und ein Befund daraus würde zu "
                        "einer Verstellung auffordern, die nichts verbessert."
                    ),
                )
            )
            continue
        if regel.braucht_wetter and not lage.wetter_reicht:
            wartend.append(
                WartendeRegel(
                    schluessel=regel.schluessel,
                    nummer=regel.nummer,
                    titel=regel.titel,
                    tage_vorhanden=lage.wetterstand.tage,
                    tage_noetig=s.wetter_min_tage,
                )
            )
            continue
        befunde = [b for b in _befunde_der_regel(regel, lage) if _gross_genug(b, regel, s)]
        if regel.buendelt and befunde:
            befunde = [_buendel(regel, befunde, lage, nummern)]
        for befund in befunde:
            faelle.append(
                Fall(
                    befund=befund,
                    nummer=regel.nummer,
                    braucht_wetter=regel.braucht_wetter,
                    tipp_faehig=tipp_faehig(regel),
                    betroffene=_betroffene(befund, regel, nummern),
                )
            )

    faelle.sort(key=lambda f: (f.nummer, f.befund.schluessel))
    return Auffaelligkeiten(
        faelle=faelle,
        wartend=wartend,
        ab=lage.ab,
        bis=lage.bis,
        zimmer_gesamt=lage.zimmer_gesamt,
    )


def gesehene_faelle(ergebnis: Auffaelligkeiten) -> set[tuple[str, str]]:
    """Welche Faelle dieser Durchgang gesehen hat — fuer ``_vergessen``.

    Regel und Fall-Schluessel, also genau der Schluessel der
    Wegklick-Tabelle.
    """
    return {(f.befund.regel, f.befund.schluessel) for f in ergebnis.faelle}


def mit_wegklick(
    ergebnis: Auffaelligkeiten,
    weggeklickt: dict[tuple[str, str], AuffaelligkeitWeggeklickt],
    *,
    mit_weggeklickten: bool = False,
    settings: Settings | None = None,
) -> Auffaelligkeiten:
    """Den Wegklick-Zustand auf ein fertiges Ergebnis legen.

    **Der billige Teil**, und der einzige, der bei jedem Abruf laufen
    muss: eine Abfrage auf eine Tabelle mit so vielen Zeilen, wie jemand
    weggeklickt hat. Deshalb wirkt ein Wegklicken **sofort**, obwohl die
    Zahlen aus einem Schnappschuss von vor hoechstens dreissig Minuten
    kommen.

    Weggeklickte Faelle fallen aus der Liste, wenn ``mit_weggeklickten``
    nicht gesetzt ist — und kommen zurueck, wenn die Lage sich deutlich
    geaendert hat (``_kommt_wieder``).
    """
    s = settings or get_settings()
    faelle: list[Fall] = []
    for fall in ergebnis.faelle:
        befund = fall.befund
        alt = weggeklickt.get((befund.regel, befund.schluessel))
        wieder = alt is not None and _kommt_wieder(alt, befund, s)
        gemerkt = Fall(
            befund=befund,
            nummer=fall.nummer,
            braucht_wetter=fall.braucht_wetter,
            tipp_faehig=fall.tipp_faehig,
            betroffene=fall.betroffene,
            weggeklickt_am=None if alt is None else alt.weggeklickt_am,
            wieder_seit=ergebnis.bis if wieder else None,
        )
        if gemerkt.weggeklickt and not mit_weggeklickten:
            continue
        faelle.append(gemerkt)

    faelle.sort(key=lambda f: (f.weggeklickt, f.nummer, f.befund.schluessel))
    return Auffaelligkeiten(
        faelle=faelle,
        wartend=list(ergebnis.wartend),
        ab=ergebnis.ab,
        bis=ergebnis.bis,
        zimmer_gesamt=ergebnis.zimmer_gesamt,
    )


def _buendel(
    regel: Regel,
    befunde: list[Befund],
    lage: Datenlage,
    nummern: dict[str, int],
) -> Befund:
    """Die Faelle **einer** Regel zu einer Karte zusammenfassen.

    **Immer, auch bei einem einzigen Zimmer.** Eine Regel, die bei einem
    Zimmer eine Einzelkarte und bei zwei eine Sammelkarte zeigt, hat zwei
    Formen — und das Wegklicken bedeutet in jeder etwas anderes. Eine
    Karte mit einem Posten liest sich etwas umstaendlicher als die alte
    Einzelkarte; das ist der Preis dafuer, dass „weggeklickt" immer
    dasselbe heisst.

    **Der Schluessel ist die Regel.** Damit haengt das Wegklicken an der
    Karte: wer „frei, aber Ventil offen" wegklickt, klickt die Regel weg
    und nicht ein Zimmer. Alte Wegklick-Zeilen auf einzelne Zimmer
    (``frei_ventil_offen:123``) zeigen auf keinen Fall mehr und werden
    beim naechsten Durchgang aufgeraeumt (``_vergessen``) — die Faelle
    erscheinen also einmal wieder. Das ist richtig: die neue Karte ist
    eine andere Aussage als die alte, und sie war noch nie gesehen.

    **Die Reihenfolge ist die Schwere**, mit der Zimmernummer als zweitem
    Schluessel. Eine Regel ohne ``schwere`` ordnet damit nach Nummer; das
    ist eine Reihenfolge und behauptet keine Rangfolge.
    """
    geordnet = sorted(befunde, key=_rang)
    erster = geordnet[0]
    ist_zimmer = regel.umfang is Umfang.ZIMMER
    posten = tuple(
        Posten(
            text=_posten_text(b),
            room_id=nummern.get(_posten_text(b)) if regel.betroffene_sind_zimmer else None,
            schwere=b.schwere,
            zahlen=dict(b.zahlen),
        )
        for b in geordnet
    )
    zimmer = len({p.text for p in posten})
    # „23 Zimmer" bei Zimmer-Regeln, „3 Geraete" bei Geraete-Regeln: zwei
    # Geraete koennen im selben Zimmer haengen, und dann ist die Zahl der
    # Geraete die Aussage. Das Feld ``zimmer`` zaehlt trotzdem Zimmer —
    # es ist der Vergleichswert beim Wiederkommen und heisst, was es
    # heisst.
    if ist_zimmer:
        anzahl = f"{zimmer} Zimmer"
    else:
        anzahl = "1 Gerät" if len(posten) == 1 else f"{len(posten)} Geräte"
    tage = [b.tage_in_folge for b in geordnet if b.tage_in_folge is not None]
    schweren = [b.schwere for b in geordnet if b.schwere is not None]

    return Befund(
        regel=regel.schluessel,
        # Nicht einfach ``regel.schluessel``: der Fall-Schluessel ist in
        # der Wegklick-Tabelle ein eigenes Feld, und ein Wert, der dem
        # Regelnamen gleicht, laedt zur Verwechslung ein. Der Zusatz sagt
        # ausserdem, dass diese Zeile eine Sammelkarte meint — eine alte
        # Zeile auf ein Zimmer sieht anders aus.
        schluessel=f"{regel.schluessel}:alle",
        titel=f"{regel.titel}: {anzahl}",
        befund=(
            f"{anzahl} von {lage.zimmer_gesamt} Zimmern im Haus. Am deutlichsten: {erster.befund}"
        ),
        vorschlag=Vorschlag(
            # Derselbe Satz wie in der Einzelkarte — er ist je Regel
            # einer und nennt die Ursache, nicht das Zimmer.
            text=erster.vorschlag.text,
            # **Kein Ziel und kein Knopf.** Das Ziel der Einzelkarte war
            # ein Zimmer; eine Sammelkarte hat keines. Ein Knopf auf das
            # erste Zimmer waere eine Auswahl, die niemand getroffen hat.
            # Die Zimmer stehen darunter und sind Links.
            ziel=None,
            ziel_art=None,
        ),
        kategorie=regel.kategorie,
        umfang=regel.umfang,
        zimmer=zimmer,
        zimmer_gesamt=lage.zimmer_gesamt,
        anteil_pct=anteil_pct(zimmer, lage.zimmer_gesamt),
        # Das Hoechste und nicht die Summe: „seit 4 Tagen" ist eine
        # Aussage ueber den aeltesten Fall der Karte.
        tage_in_folge=max(tage) if tage else None,
        # Leer: die betroffenen Zimmer stehen als ``posten`` mit ihren
        # Zahlen. Zwei Listen derselben Zimmer waeren eine zu viel
        # (Paragraph 5.53).
        betroffene=(),
        # Ebenso leer: die Zahlen gehoeren je Zimmer zum Posten. Eine
        # Summe darueber waere eine neue Zahl, die keine Regel gerechnet
        # hat.
        zahlen={},
        schwere=max(schweren) if schweren else None,
        posten=posten,
    )


def _rang(befund: Befund) -> tuple[int, Decimal, str]:
    """Sortierschluessel innerhalb einer Sammelkarte: Schwere abwaerts.

    ``None`` nach hinten, und zwar ueber das erste Glied — ein
    Ersatzwert wie ``0`` wuerde eine Regel ohne Schwere zwischen die
    Zahlen einsortieren und damit eine Schwere behaupten.
    """
    schwer = befund.schwere
    return (0 if schwer is not None else 1, -(schwer or Decimal(0)), _posten_text(befund))


def _posten_text(befund: Befund) -> str:
    """Die Anzeige eines Postens: die Zimmernummer aus ``betroffene``.

    Jede gebuendelte Regel nennt dort genau einen Eintrag — ihr Fall ist
    ein Zimmer oder ein Geraet in einem Zimmer. Ist die Liste leer
    (eine kuenftige Regel, die das anders macht), steht der
    Fall-Schluessel da: unschoen und nachvollziehbar, statt einer leeren
    Zeile.
    """
    return befund.betroffene[0] if befund.betroffene else befund.schluessel


def _betroffene(befund: Befund, regel: Regel, nummern: dict[str, int]) -> tuple[Betroffen, ...]:
    """Die Liste ``betroffene`` mit Kennungen versehen, wo es welche gibt.

    Gefragt wird die **Regel**, nicht der Text: ``betroffene_sind_zimmer``
    sagt, ob die Eintraege Zimmernummern sind. Jeden Eintrag einfach gegen
    die Zimmerliste zu halten waere bequemer und falsch — Regel 20 nennt
    Tage, und ein Zimmer mit der Nummer „05.12." bekaeme damit einen Link,
    von dem im Befund nie die Rede war.
    """
    if not regel.betroffene_sind_zimmer:
        return tuple(Betroffen(text=eintrag) for eintrag in befund.betroffene)
    return tuple(
        Betroffen(text=eintrag, room_id=nummern.get(eintrag)) for eintrag in befund.betroffene
    )


def _befunde_der_regel(regel: Regel, lage: Datenlage) -> list[Befund]:
    """Eine Regel laufen lassen — und ihren Fehler nicht weitergeben.

    Faellt eine Regel, fehlt **ihre** Zeile und nicht der ganze
    Unterreiter. Das ist dieselbe Entscheidung wie die Zonen-Isolation der
    Engine (AE-54): ein Fehler in einem Teil darf die uebrigen nicht
    mitnehmen.

    Der Fehler wird **geloggt und nicht verschluckt**: eine Regel, die
    still ausfaellt, sieht aus wie eine Regel, die nichts gefunden hat —
    und das ist der Melder, dem niemand glauben kann (Paragraph 5.79).
    """
    try:
        return regel.pruefe(lage)
    except Exception:
        logger.exception("auffaelligkeiten: Regel %s ist gefallen", regel.schluessel)
        return []


def _gross_genug(befund: Befund, regel: Regel, settings: Settings) -> bool:
    """Mindestens fuenf Zimmer **oder** zwanzig Prozent einer Gruppe.

    ``oder`` und nicht ``und``: fuenf Zimmer sind in diesem Haus ein
    Befund, und in einer Gruppe von sechs sind zwei ebenfalls einer. Mit
    ``und`` wuerde eine kleine Gruppe nie melden.
    """
    if regel.umfang in OHNE_SCHRANKE:
        return True
    if befund.zimmer >= settings.auffaellig_min_zimmer:
        return True
    return befund.anteil_pct is not None and (
        Decimal(befund.anteil_pct) >= settings.auffaellig_min_anteil_pct
    )


async def weggeklickte(
    session: AsyncSession,
) -> dict[tuple[str, str], AuffaelligkeitWeggeklickt]:
    """Die Wegklick-Zeilen, nach ``(Regel, Fall)``.

    Eine Abfrage auf eine Tabelle mit so vielen Zeilen, wie jemand
    weggeklickt hat — das ist der billige Teil, der bei jedem Abruf
    laufen muss (``mit_wegklick``).
    """
    zeilen = (await session.execute(select(AuffaelligkeitWeggeklickt))).scalars().all()
    return {(z.regel, z.schluessel): z for z in zeilen}


def _kommt_wieder(alt: AuffaelligkeitWeggeklickt, befund: Befund, settings: Settings) -> bool:
    """Ob ein weggeklickter Fall wieder erscheint.

    Zwei Wege, und einer genuegt: die Zahl der betroffenen Zimmer ist um
    die Haelfte gewachsen, **oder** der Anteil ist um zwanzig
    Prozentpunkte gestiegen (Spezifikation).

    **Prozentpunkte und nicht Prozent** beim Anteil: von 20 auf 24 Prozent
    ist ein Fuenftel mehr, aber keine neue Lage. Von 20 auf 40 ist eine.

    Ein Fall ohne Anteil (Einzelzimmer, Geraete) entscheidet allein ueber
    die Zimmerzahl — und die ist dort 1 und bleibt 1. Solche Faelle kommen
    also **nicht** von selbst wieder; wer sie wegklickt, hat sie gesehen.
    """
    if alt.zimmer_stand > 0:
        gewachsen = Decimal(befund.zimmer) >= Decimal(alt.zimmer_stand) * (
            1 + settings.wieder_zimmer_plus_pct / 100
        )
        if gewachsen:
            return True
    if alt.anteil_stand is not None and befund.anteil_pct is not None:
        return (
            Decimal(befund.anteil_pct)
            >= Decimal(alt.anteil_stand) + settings.wieder_anteil_plus_punkte
        )
    return False


async def vergessene_wegklicks(session: AsyncSession, gesehen: set[tuple[str, str]]) -> int:
    """Aufraeumen, als eigener Aufruf fuer den Hintergrund-Auftrag.

    Gibt zurueck, wie viele Zeilen gegangen sind — der Auftrag schreibt
    die Zahl ins Protokoll, damit „es raeumt nicht auf" eine
    nachsehbare Aussage ist und keine Vermutung.
    """
    return await _vergessen(session, await weggeklickte(session), gesehen)


async def _vergessen(
    session: AsyncSession,
    weggeklickt: dict[tuple[str, str], AuffaelligkeitWeggeklickt],
    gesehen: set[tuple[str, str]],
) -> int:
    """Wegklick-Zeilen loeschen, deren Fall nicht mehr auftritt.

    Damit ist ein spaeteres Wiederauftreten ein **neuer** Fall, wie die
    Spezifikation es verlangt — und nicht ein alter, der an einem
    Zahlenstand von vor Wochen gemessen wird.

    **Seit dem 09.12.2026 laeuft das im Hintergrund-Auftrag und nicht
    mehr im Abruf.** Bis dahin schrieb ein Lesevorgang dabei in die
    Datenbank; das stand hier als Abwaegung („zwei Rechnungen ueber
    dieselbe Frage sind der teurere Fehler") und war richtig, solange der
    Abruf selbst rechnete. Jetzt rechnet er nicht mehr — und damit gibt
    es die zweite Rechnung nicht, sondern nur noch die Frage, wer
    aufraeumt. Das tut der, der rechnet. Committet wird nicht hier.
    """
    veraltet = [schluessel for schluessel in weggeklickt if schluessel not in gesehen]
    if not veraltet:
        return 0
    for regel, fall in veraltet:
        await session.execute(
            delete(AuffaelligkeitWeggeklickt).where(
                AuffaelligkeitWeggeklickt.regel == regel,
                AuffaelligkeitWeggeklickt.schluessel == fall,
            )
        )
    logger.info("auffaelligkeiten: %d weggeklickte Faelle sind beendet", len(veraltet))
    return len(veraltet)


async def wegklicken(
    session: AsyncSession,
    *,
    regel: str,
    schluessel: str,
    zimmer: int,
    anteil_pct: int | None,
    user_id: int,
    request_ip: str | None = None,
) -> AuffaelligkeitWeggeklickt:
    """Einen Fall wegklicken und den Zahlenstand festhalten.

    Der Zahlenstand kommt vom **Aufrufer** und nicht aus einem neuen
    Durchgang: sonst koennte zwischen Anzeige und Klick eine andere Zahl
    entstehen, und der Mensch haette etwas anderes weggeklickt als das,
    was er gesehen hat.

    Zweimal dasselbe Wegklicken ist kein Fehler: der Stand wird
    ueberschrieben (der Mensch hat es gerade wieder gesehen). Committet
    **nicht** (Paragraph 5.61).
    """
    vorhanden = (
        await session.execute(
            select(AuffaelligkeitWeggeklickt).where(
                AuffaelligkeitWeggeklickt.regel == regel,
                AuffaelligkeitWeggeklickt.schluessel == schluessel,
            )
        )
    ).scalar_one_or_none()

    alt = (
        None
        if vorhanden is None
        else {"zimmer": vorhanden.zimmer_stand, "anteil_pct": vorhanden.anteil_stand}
    )
    if vorhanden is None:
        vorhanden = AuffaelligkeitWeggeklickt(
            regel=regel,
            schluessel=schluessel,
            zimmer_stand=zimmer,
            anteil_stand=anteil_pct,
            weggeklickt_von=user_id,
        )
        session.add(vorhanden)
    else:
        vorhanden.zimmer_stand = zimmer
        vorhanden.anteil_stand = anteil_pct
        vorhanden.weggeklickt_von = user_id
    await session.flush()

    # ``target_id`` ist im Audit eine Zahl; der Fall selbst ist eine
    # Zeichenkette und steht deshalb in den Werten. Gezeigt wird die
    # Zeile des Wegklickens — die gibt es nach dem ``flush``.
    await record_business_action(
        session,
        user_id=user_id,
        action="auffaelligkeit_weggeklickt",
        target_type="auffaelligkeit",
        target_id=vorhanden.id,
        old_value=alt,
        new_value={
            "regel": regel,
            "fall": schluessel,
            "zimmer": zimmer,
            "anteil_pct": anteil_pct,
        },
        request_ip=request_ip,
    )
    return vorhanden


async def zuruecknehmen(
    session: AsyncSession,
    *,
    regel: str,
    schluessel: str,
    user_id: int,
    request_ip: str | None = None,
) -> bool:
    """Ein Wegklicken zuruecknehmen. Rueckgabe: ob es eines gab.

    **Nicht in der Spezifikation**, und deshalb hier begruendet: sie
    verlangt einen Filter, der weggeklickte Faelle zeigt. Ein Filter, der
    etwas zeigt, das man nicht zuruueckholen kann, ist eine Sackgasse —
    wer versehentlich klickt, muesste warten, bis sich die Zahl um die
    Haelfte aendert. Fuenfzehn Zeilen gegen eine Falle.
    """
    vorhanden = (
        await session.execute(
            select(AuffaelligkeitWeggeklickt).where(
                AuffaelligkeitWeggeklickt.regel == regel,
                AuffaelligkeitWeggeklickt.schluessel == schluessel,
            )
        )
    ).scalar_one_or_none()
    if vorhanden is None:
        return False
    stand = {
        "regel": regel,
        "fall": schluessel,
        "zimmer": vorhanden.zimmer_stand,
        "anteil_pct": vorhanden.anteil_stand,
    }
    zeile_id = vorhanden.id
    await session.delete(vorhanden)
    await session.flush()
    await record_business_action(
        session,
        user_id=user_id,
        action="auffaelligkeit_zurueckgeholt",
        target_type="auffaelligkeit",
        target_id=zeile_id,
        old_value=stand,
        # **Nicht ``None``**, und der Grund ist fachlich, nicht
        # technisch: der neue Zustand ist eine Aussage und keine Leere
        # — der Fall ist wieder sichtbar.
        #
        # Hier stand bis zum 06.12.2026, ein ``None`` sei eine
        # Verletzung von ``NOT NULL`` (Migration 0014) und faellt beim
        # Commit. **Das ist falsch.** Die Spalte ist ``JSONB``, und
        # SQLAlchemy schreibt Python-``None`` dort als **JSON-null**
        # (``JSON.none_as_null`` ist standardmaessig ``False``) — die
        # Bedingung ist also erfuellt. Gemessen gegen die Testdatenbank
        # am 06.12.2026: ``new_value IS NULL`` ist ``false``,
        # ``jsonb_typeof(new_value)`` ist ``'null'``. Eine plausible
        # Kausalkette ist kein Befund (Paragraph 5.68), und ein falscher
        # Vermerk ueber eine Zusicherung ist selbst einer (5.77).
        new_value={"regel": regel, "fall": schluessel, "weggeklickt": False},
        request_ip=request_ip,
    )
    return True


def tipps(ergebnis: Auffaelligkeiten, *, settings: Settings | None = None) -> list[Fall]:
    """Die Tipps-Kachel: hoechstens drei, und nur „wichtige" (Spezifikation D).

    Drei Bedingungen, **alle** muessen zutreffen:

    1. Die Regel ist eine der genannten (``registry.TIPP_NUMMERN``).
    2. Gross genug — dieselbe Schranke wie die Liste, und bei Regel 4
       („ein Zimmer immer hochgedreht") stattdessen mehrere Gaeste
       nacheinander, was die Regel ohnehin voraussetzt.
    3. Mindestens drei Tage in Folge.

    **Weggeklickte sind nicht dabei**, und zwar ohne eigene Pruefung: sie
    stehen nicht in ``sichtbare``.

    **Die Reihenfolge ist die Regelnummer** und keine Rangliste. Eine
    Sortierung nach „Wichtigkeit" waere eine Zahl, die niemand belegen
    kann; die Spezifikation nennt die Regeln in der Reihenfolge, in der
    der Betreiber sie aufgeschrieben hat.
    """
    s = settings or get_settings()
    passend = [
        f
        for f in ergebnis.sichtbare
        if f.tipp_faehig and (f.befund.tage_in_folge or 0) >= s.tipps_min_tage_folge
    ]
    return sorted(passend, key=lambda f: (f.nummer, f.befund.schluessel))[: s.tipps_max]


__all__ = [
    "OHNE_SCHRANKE",
    "Auffaelligkeiten",
    "Fall",
    "WartendeRegel",
    "aus_datenlage",
    "gesehene_faelle",
    "lies_auffaelligkeiten",
    "mit_wegklick",
    "rechne",
    "tipps",
    "vergessene_wegklicks",
    "weggeklickte",
    "wegklicken",
    "zuruecknehmen",
]

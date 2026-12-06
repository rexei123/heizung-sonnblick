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

**Eine Auffaelligkeit wird nicht gespeichert.** Sie wird bei jedem Aufruf
gerechnet. Gespeichert ist nur das Wegklicken samt Zahlenstand
(``models/auffaelligkeit``, dort die Begruendung).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from heizung.auffaelligkeiten.basis import Befund, Regel, Umfang
from heizung.auffaelligkeiten.datenlage import Datenlage, lade_datenlage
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
    """Eine Regel, die auf Wetterdaten wartet (Entscheidung 2)."""

    schluessel: str
    nummer: int
    titel: str
    tage_vorhanden: int
    tage_noetig: int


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
    """Alle Regeln laufen lassen und die vier Entscheidungen anwenden.

    ``mit_weggeklickten`` nimmt die weggeklickten Faelle in die Liste auf
    (der Filter der Oberflaeche). Sie sind als solche gekennzeichnet; die
    Liste ohne sie liefert ``sichtbare``.

    ``aufraeumen`` loescht Wegklick-Zeilen, deren Fall nicht mehr
    auftritt: „endet die Auffaelligkeit und tritt spaeter neu auf, ist das
    ein neuer Fall" (Spezifikation). **Committet nicht** — das macht der
    Aufrufer (Paragraph 5.61).
    """
    settings = get_settings()
    lage = await lade_datenlage(session, jetzt=jetzt)
    weggeklickt = await _weggeklickte(session)
    #: Nummer zu Kennung, einmal fuer alle Regeln. Zimmernummern sind in
    #: der Datenbank eindeutig; stolpert eine Zuordnung doch, gewinnt die
    #: erste — und der Fall bekommt einen Link zu viel, nicht einen
    #: falschen Befund.
    nummern = {z.nummer: z.room_id for z in lage.zimmer}

    faelle: list[Fall] = []
    wartend: list[WartendeRegel] = []
    gesehen: set[tuple[str, str]] = set()

    for regel in REGELN:
        if regel.braucht_wetter and not lage.wetter_reicht:
            wartend.append(
                WartendeRegel(
                    schluessel=regel.schluessel,
                    nummer=regel.nummer,
                    titel=regel.titel,
                    tage_vorhanden=lage.wetterstand.tage,
                    tage_noetig=settings.wetter_min_tage,
                )
            )
            continue
        for befund in _befunde_der_regel(regel, lage):
            if not _gross_genug(befund, regel, settings):
                continue
            gesehen.add((regel.schluessel, befund.schluessel))
            alt = weggeklickt.get((regel.schluessel, befund.schluessel))
            wieder = alt is not None and _kommt_wieder(alt, befund, settings)
            fall = Fall(
                befund=befund,
                nummer=regel.nummer,
                braucht_wetter=regel.braucht_wetter,
                tipp_faehig=tipp_faehig(regel),
                betroffene=_betroffene(befund, regel, nummern),
                weggeklickt_am=None if alt is None else alt.weggeklickt_am,
                wieder_seit=lage.bis if wieder else None,
            )
            if fall.weggeklickt and not mit_weggeklickten:
                continue
            faelle.append(fall)

    if aufraeumen:
        await _vergessen(session, weggeklickt, gesehen)

    faelle.sort(key=lambda f: (f.weggeklickt, f.nummer, f.befund.schluessel))
    return Auffaelligkeiten(
        faelle=faelle,
        wartend=wartend,
        ab=lage.ab,
        bis=lage.bis,
        zimmer_gesamt=lage.zimmer_gesamt,
    )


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


async def _weggeklickte(
    session: AsyncSession,
) -> dict[tuple[str, str], AuffaelligkeitWeggeklickt]:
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


async def _vergessen(
    session: AsyncSession,
    weggeklickt: dict[tuple[str, str], AuffaelligkeitWeggeklickt],
    gesehen: set[tuple[str, str]],
) -> None:
    """Wegklick-Zeilen loeschen, deren Fall nicht mehr auftritt.

    Damit ist ein spaeteres Wiederauftreten ein **neuer** Fall, wie die
    Spezifikation es verlangt — und nicht ein alter, der an einem
    Zahlenstand von vor Wochen gemessen wird.

    **Das ist ein Schreibvorgang beim Lesen**, und das ist eine Abwaegung:
    die Alternative waere ein eigener Lauf, der dieselbe Rechnung noch
    einmal macht, nur um aufzuraeumen. Zwei Rechnungen ueber dieselbe
    Frage sind der teurere Fehler (Paragraph 5.53). Committet wird nicht
    hier.
    """
    veraltet = [schluessel for schluessel in weggeklickt if schluessel not in gesehen]
    if not veraltet:
        return
    for regel, fall in veraltet:
        await session.execute(
            delete(AuffaelligkeitWeggeklickt).where(
                AuffaelligkeitWeggeklickt.regel == regel,
                AuffaelligkeitWeggeklickt.schluessel == fall,
            )
        )
    logger.info("auffaelligkeiten: %d weggeklickte Faelle sind beendet", len(veraltet))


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
    "lies_auffaelligkeiten",
    "tipps",
    "wegklicken",
    "zuruecknehmen",
]

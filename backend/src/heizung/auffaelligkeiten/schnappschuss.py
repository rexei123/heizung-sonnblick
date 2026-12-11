"""Der Schnappschuss: ein Ergebnis als JSON und zurueck (09.12.2026).

Der Hintergrund-Auftrag rechnet (``dienst.rechne``) und legt das Ergebnis
in ``auffaelligkeiten_stand`` ab; der Abruf liest es und legt den
Wegklick-Zustand darauf (``dienst.mit_wegklick``). Dazwischen steht
dieses Modul, und es ist absichtlich langweilig: Felder hin, Felder her.

**Warum Pydantic und kein ``dataclasses.asdict``.** Beim Lesen kommt
JSON aus der Datenbank, und zwar JSON, das ein **anderer Programmstand**
geschrieben haben kann — nach einem Rueckfall per ``PIN_SHA`` etwa, oder
nach einem Rollout, der die Reihenfolge der Container nicht garantiert.
``asdict`` hin ist einfach; zurueck waere es ``Befund(**daten)``, und das
nimmt alles an, was die Datenbank hergibt, bis es irgendwo im
Oberflaechen-Code als ``None`` auffaellt. Pydantic prueft an der Naht.

**``VERSION`` ist das Ablaufdatum des Formats.** Wer ein Feld an
``Befund`` haengt, zaehlt sie hoch. Eine Zeile mit anderer Version wird
**uebergangen**, nicht repariert: die Oberflaeche sagt dann „wird
berechnet", der naechste Lauf ist in hoechstens dreissig Minuten da, und
niemand hat ein halb gelesenes Ergebnis gesehen.

**Decimal ueberlebt als Zeichenkette.** ``model_dump(mode="json")``
schreibt ``Decimal("2.5")`` als ``"2.5"``, und ``Decimal("2.5")`` liest
es exakt zurueck. Ein Gleitkommawert dazwischen waere eine Rundung, die
niemand bestellt hat — und diese Zahlen stehen als Kelvin und Prozent in
der Oberflaeche.
"""

from __future__ import annotations

import logging
from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ValidationError
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from heizung.auffaelligkeiten.basis import Befund, Kategorie, Posten, Umfang, Vorschlag, ZielArt
from heizung.auffaelligkeiten.dienst import Auffaelligkeiten, Betroffen, Fall, WartendeRegel
from heizung.models.auffaelligkeit import AuffaelligkeitenStand

logger = logging.getLogger(__name__)

#: Die Formatversion von ``auffaelligkeiten_stand.inhalt``.
#:
#: Hochzaehlen, wer ein Feld an ``Befund``, ``Posten``, ``Vorschlag``,
#: ``Fall`` oder ``WartendeRegel`` haengt oder eines entfernt. Nicht
#: hochzaehlen bei einer neuen Regel: die ist ein Wert, kein Feld.
#:
#: **2 seit dem 10.12.2026**: ``WartendeRegel`` hat einen ``grund``
#: bekommen. Das Feld hat eine Vorgabe, eine alte Zeile waere also
#: lesbar — und wuerde Regel 7 als „wartet auf Wetterdaten" ausgeben,
#: was sie nicht tut. Ein uebergangener Schnappschuss kostet eine halbe
#: Stunde Anzeige, eine falsche Begruendung kostet Vertrauen in alle
#: anderen.
VERSION = 2


class VorschlagJson(BaseModel):
    text: str
    ziel: str | None = None
    alt: Decimal | None = None
    neu: Decimal | None = None
    ziel_art: str | None = None
    ziel_id: int | None = None


class PostenJson(BaseModel):
    text: str
    room_id: int | None = None
    schwere: Decimal | None = None
    zahlen: dict[str, str] = {}


class BefundJson(BaseModel):
    regel: str
    schluessel: str
    titel: str
    befund: str
    vorschlag: VorschlagJson
    kategorie: str
    umfang: str
    zimmer: int
    zimmer_gesamt: int | None = None
    anteil_pct: int | None = None
    tage_in_folge: int | None = None
    betroffene: list[str] = []
    zahlen: dict[str, str] = {}
    schwere: Decimal | None = None
    posten: list[PostenJson] = []


class BetroffenJson(BaseModel):
    text: str
    room_id: int | None = None


class FallJson(BaseModel):
    befund: BefundJson
    nummer: int
    braucht_wetter: bool
    tipp_faehig: bool
    betroffene: list[BetroffenJson] = []


class WartendJson(BaseModel):
    schluessel: str
    nummer: int
    titel: str
    tage_vorhanden: int
    tage_noetig: int
    grund: str | None = None


class StandJson(BaseModel):
    """Der ganze Schnappschuss — genau das, was in ``inhalt`` steht."""

    version: int
    ab: datetime
    bis: datetime
    zimmer_gesamt: int
    faelle: list[FallJson]
    wartend: list[WartendJson]


def nach_json(ergebnis: Auffaelligkeiten) -> dict[str, Any]:
    """Ein gerechnetes Ergebnis als JSON-faehige Abbildung.

    Der Wegklick-Zustand wird **nicht** mitgeschrieben, auch wenn er am
    Fall haengt: er aendert sich zwischen zwei Laeufen, und ein
    gespeicherter Zustand waere ab dem ersten Klick falsch
    (``dienst.mit_wegklick``).
    """
    stand = StandJson(
        version=VERSION,
        ab=ergebnis.ab,
        bis=ergebnis.bis,
        zimmer_gesamt=ergebnis.zimmer_gesamt,
        faelle=[
            FallJson(
                befund=BefundJson(
                    regel=f.befund.regel,
                    schluessel=f.befund.schluessel,
                    titel=f.befund.titel,
                    befund=f.befund.befund,
                    vorschlag=VorschlagJson(
                        text=f.befund.vorschlag.text,
                        ziel=f.befund.vorschlag.ziel,
                        alt=f.befund.vorschlag.alt,
                        neu=f.befund.vorschlag.neu,
                        ziel_art=(
                            None
                            if f.befund.vorschlag.ziel_art is None
                            else f.befund.vorschlag.ziel_art.value
                        ),
                        ziel_id=f.befund.vorschlag.ziel_id,
                    ),
                    kategorie=f.befund.kategorie.value,
                    umfang=f.befund.umfang.value,
                    zimmer=f.befund.zimmer,
                    zimmer_gesamt=f.befund.zimmer_gesamt,
                    anteil_pct=f.befund.anteil_pct,
                    tage_in_folge=f.befund.tage_in_folge,
                    betroffene=list(f.befund.betroffene),
                    zahlen=dict(f.befund.zahlen),
                    schwere=f.befund.schwere,
                    posten=[
                        PostenJson(
                            text=p.text,
                            room_id=p.room_id,
                            schwere=p.schwere,
                            zahlen=dict(p.zahlen),
                        )
                        for p in f.befund.posten
                    ],
                ),
                nummer=f.nummer,
                braucht_wetter=f.braucht_wetter,
                tipp_faehig=f.tipp_faehig,
                betroffene=[BetroffenJson(text=e.text, room_id=e.room_id) for e in f.betroffene],
            )
            for f in ergebnis.faelle
        ],
        wartend=[
            WartendJson(
                schluessel=w.schluessel,
                nummer=w.nummer,
                titel=w.titel,
                tage_vorhanden=w.tage_vorhanden,
                tage_noetig=w.tage_noetig,
                grund=w.grund,
            )
            for w in ergebnis.wartend
        ],
    )
    return stand.model_dump(mode="json")


def aus_json(inhalt: dict[str, Any]) -> Auffaelligkeiten | None:
    """Ein gespeicherter Schnappschuss als Ergebnis — oder ``None``.

    ``None`` heisst „nicht lesbar": andere Formatversion, fehlendes Feld,
    ein Wert, den keine Aufzaehlung kennt. Der Aufrufer behandelt das wie
    einen fehlenden Schnappschuss, und die Oberflaeche sagt „wird
    berechnet". Das ist der richtige Rueckfall: der naechste Lauf ist in
    hoechstens dreissig Minuten da, und bis dahin hat niemand Zahlen
    gesehen, die niemand pruefen konnte (Paragraph 5.79).

    **Der Fehler wird geloggt.** Ein stiller Rueckfall sieht aus wie ein
    Auftrag, der nie gelaufen ist — und das ist eine andere Diagnose.
    """
    if inhalt.get("version") != VERSION:
        logger.warning(
            "auffaelligkeiten: Schnappschuss hat Version %s, erwartet %s — uebergangen",
            inhalt.get("version"),
            VERSION,
        )
        return None
    try:
        stand = StandJson.model_validate(inhalt)
    except ValidationError:
        logger.exception("auffaelligkeiten: Schnappschuss ist nicht lesbar — uebergangen")
        return None
    try:
        faelle = [_fall(f) for f in stand.faelle]
    except ValueError:
        # Eine Aufzaehlung, die diesen Wert nicht kennt (``Kategorie``,
        # ``Umfang``, ``ZielArt``), oder ein ``Vorschlag``, dessen
        # Bedingungen nicht passen. Beides heisst: anderer
        # Programmstand, und dieselbe Antwort wie oben.
        logger.exception("auffaelligkeiten: Schnappschuss passt nicht zu diesem Stand")
        return None
    return Auffaelligkeiten(
        faelle=faelle,
        wartend=[
            WartendeRegel(
                schluessel=w.schluessel,
                nummer=w.nummer,
                titel=w.titel,
                tage_vorhanden=w.tage_vorhanden,
                tage_noetig=w.tage_noetig,
                grund=w.grund,
            )
            for w in stand.wartend
        ],
        ab=stand.ab,
        bis=stand.bis,
        zimmer_gesamt=stand.zimmer_gesamt,
    )


def _fall(f: FallJson) -> Fall:
    b = f.befund
    return Fall(
        befund=Befund(
            regel=b.regel,
            schluessel=b.schluessel,
            titel=b.titel,
            befund=b.befund,
            vorschlag=Vorschlag(
                text=b.vorschlag.text,
                ziel=b.vorschlag.ziel,
                alt=b.vorschlag.alt,
                neu=b.vorschlag.neu,
                ziel_art=None if b.vorschlag.ziel_art is None else ZielArt(b.vorschlag.ziel_art),
                ziel_id=b.vorschlag.ziel_id,
            ),
            kategorie=Kategorie(b.kategorie),
            umfang=Umfang(b.umfang),
            zimmer=b.zimmer,
            zimmer_gesamt=b.zimmer_gesamt,
            anteil_pct=b.anteil_pct,
            tage_in_folge=b.tage_in_folge,
            betroffene=tuple(b.betroffene),
            zahlen=dict(b.zahlen),
            schwere=b.schwere,
            posten=tuple(
                Posten(text=p.text, room_id=p.room_id, schwere=p.schwere, zahlen=dict(p.zahlen))
                for p in b.posten
            ),
        ),
        nummer=f.nummer,
        braucht_wetter=f.braucht_wetter,
        tipp_faehig=f.tipp_faehig,
        betroffene=tuple(Betroffen(text=e.text, room_id=e.room_id) for e in f.betroffene),
    )


async def schreibe_stand(
    session: AsyncSession,
    ergebnis: Auffaelligkeiten,
    *,
    dauer_ms: int,
) -> datetime:
    """Den Schnappschuss ablegen und die aelteren Zeilen loeschen.

    **Committet nicht** — das macht der Aufrufer (Paragraph 5.61). Der
    Hintergrund-Auftrag tut es, und erst damit wird der neue Stand
    sichtbar: ein Abruf sieht entweder den alten oder den neuen, nie
    einen halben.

    Geloescht werden alle Zeilen **ausser der neuen**. Nicht „aelter als
    X": die Tabelle haelt einen Stand, und zwei Staende waeren zwei
    Wahrheiten mit einer Reihenfolge, die jemand lesen muesste
    (Paragraph 5.53).
    """
    zeile = AuffaelligkeitenStand(
        version=VERSION,
        dauer_ms=dauer_ms,
        inhalt=nach_json(ergebnis),
    )
    session.add(zeile)
    await session.flush()
    await session.execute(delete(AuffaelligkeitenStand).where(AuffaelligkeitenStand.id != zeile.id))
    return zeile.berechnet_am


async def lies_stand(session: AsyncSession) -> tuple[Auffaelligkeiten, datetime] | None:
    """Den juengsten lesbaren Schnappschuss — oder ``None``.

    ``None`` heisst „es gibt keinen, den dieser Stand lesen kann": die
    Tabelle ist leer (erster Start, gerade migriert) oder die Zeile hat
    ein anderes Format (``aus_json``). Die Oberflaeche sagt dann „wird
    berechnet" und **nicht** „nichts gefunden".

    Liest genau eine Zeile. Das ist der ganze Grund, warum dieser
    Unterreiter seit dem 09.12.2026 nicht mehr neunzehn Sekunden braucht.
    """
    zeile = (
        (
            await session.execute(
                select(AuffaelligkeitenStand).order_by(AuffaelligkeitenStand.berechnet_am.desc())
            )
        )
        .scalars()
        .first()
    )
    if zeile is None:
        return None
    ergebnis = aus_json(zeile.inhalt)
    if ergebnis is None:
        return None
    return ergebnis, zeile.berechnet_am


__all__ = [
    "VERSION",
    "StandJson",
    "aus_json",
    "lies_stand",
    "nach_json",
    "schreibe_stand",
]

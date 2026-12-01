r"""Funkqualitaet eines Geraets ueber ein Zeitfenster (02.11.2026).

**Wofuer.** Relais 109 steht seit dem 02.11.2026 um 07:05 Ortszeit am
Endplatz in der Dose am Eingang — nur Zuleitung, kein Panel,
zurueckgenommen. Nach 12 bis 24 Stunden soll eine Zahl auf dem Tisch
liegen, an der die Entscheidung ueber ein ADR-Plugin haengt (DR3,
``nbTrans`` 2, nur fuer das Profil „Relais 16ASPM"). Vorher zu
entscheiden hiesse, eine Datenrate gegen eine provisorische Position zu
waehlen.

Aufruf (Prod-Container heisst ``deploy-api-1``):

    docker exec <api> python -m heizung.scripts.funkqualitaet \
        --geraet 109 --seit "2026-11-02 07:05"

    docker exec <api> python -m heizung.scripts.funkqualitaet --stunden 24

``--seit`` ist **Ortszeit** (Europe/Vienna), weil der Mensch sie so
aufgeschrieben hat. Ohne Angabe gilt ``--stunden`` (Vorgabe 24).

**``--bis`` setzt das Ende des Fensters** (30.11.2026). Ohne Angabe ist
das Ende „jetzt"; mit Angabe liegt das Fenster in der Vergangenheit:

    # zwei Fenster, fair vergleichbar: 48 h davor, 48 h danach
    ... funkqualitaet --seit "2026-11-28 07:50" --bis "2026-11-30 07:50"
    ... funkqualitaet --seit "2026-11-30 07:50"

    # dasselbe Ende, Laenge aus --stunden
    ... funkqualitaet --bis "2026-11-30 07:50" --stunden 48

**Der Anlass** ist die Umstellung der Sendeleistung am 30.11.2026
(RUNBOOK Paragraph 10bl): „vorher gegen nachher" war bis dahin nur mit
einer SQL-Abfrage von Hand zu bekommen, und ein Lauf ueber 96 Stunden
mischt beide Zustaende in **eine** Zahl, die dann nichts mehr belegt.

**Das Ende gehoert nicht mehr dazu** (``time < bis``). Zwei Fenster, die
an derselben Uhrzeit aneinanderstossen, zaehlen damit keine Meldung
doppelt — dieselbe Grenze wie in der Abfrage in Paragraph 10bl.

**Einen Zweitnamen ``--von`` gibt es nicht.** Zwei Schalter fuer einen
Anfang waeren zwei Namen fuer eine Sache, und der Hilfetext muesste
erklaeren, dass sie dasselbe tun (Paragraph 0 S6).

**Es wird nichts gesendet.** Dieses Werkzeug liest, deshalb hat es
keinen ``--ausfuehren``-Schalter.

Was es NICHT liefert
--------------------

**Die Datenrate steht seit dem 01.12.2026 in der Tabelle** (Spalte
``DR``, Migration 0044). Hier stand bis dahin das Gegenteil: „sie steht
nur in ChirpStacks Geraete-Sitzung, und der Weg dorthin liest ein
internes, undokumentiertes Feld". Das war falsch —
``integration.proto`` von ChirpStack v4 fuehrt sie als ``uint32 dr = 6;``
im **Uplink-Ereignis**, Kommentar dort „Data-rate". Der Weg war die ganze
Zeit dokumentiert und lag in dem Ereignis, das der Subscriber ohnehin
liest (Paragraph 5.77).

**Der Vermerk hatte zwei Werte verwechselt.** „Nur in der
Geraete-Sitzung, ueber ein internes Feld" gilt fuer die
**Sendeleistungsstufe** (``tx_power_index``) — das ist #423, und das ist
weiter richtig: im Uplink-Ereignis steht sie nicht, ``tx_info`` traegt
Frequenz und Modulation des Geraets, nicht seine Stufe. Die Datenrate
stand daneben und ist mitgeparkt worden.

**Zeilen von vor dem Einbau tragen einen Strich**, keine Null: DR0 ist
ein gueltiger Wert und heisst „langsam und weitreichend". Die Verteilung
je Stunde ueber Monate fuehrt weiterhin **ChirpStack → Device →
Metriken** (RUNBOOK Paragraph 10au).

**RSSI und SNR gibt es seit dem 16.11.2026 fuer beide Gerätearten.** Die
Empfangsdaten stehen in ``sensor_reading`` und, seit Migration 0041, in
``relay_reading`` — gleiche Spaltennamen, gleiche Typen. Der Satz an
dieser Stelle lautete bis dahin „nur fuer Vickis", und der Nachtrag
daneben sagte, das Nachziehen sei ein eigener PR, der „fuer diese Messung
zu spaet" komme. Beides war richtig; der PR ist jetzt gebaut.

**Fuer Relais liefert die Spalte erst ab dem Einbau Werte.** Ein Fenster,
das weiter zurueckreicht, zeigt Striche — eine Null waere eine
Behauptung ueber einen Funk, den wir nicht gemessen haben.
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from statistics import median
from zoneinfo import ZoneInfo

# Siehe ``geraetegrenzen``: der Guard trennt den CLI-Aufruf vom Import
# durch die Tests.
if __name__ == "__main__":  # pragma: no cover - Einstiegspunkt
    os.environ.setdefault("ENVIRONMENT", "test")
    os.environ.setdefault("ALLOW_DEFAULT_SECRETS", "1")

import asyncio  # noqa: E402

from sqlalchemy import or_, select  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession  # noqa: E402

from heizung.db import SessionLocal  # noqa: E402
from heizung.models.device import Device  # noqa: E402
from heizung.models.enums import DeviceKind  # noqa: E402
from heizung.models.relay_reading import RelayReading  # noqa: E402
from heizung.models.sensor_reading import SensorReading  # noqa: E402
from heizung.services import paketverlust  # noqa: E402

logger = logging.getLogger("funkqualitaet")

ZONE = "Europe/Vienna"


@dataclass(frozen=True, slots=True)
class Empfang:
    """Was die Zeitreihe eines Geraets ueber den Funk sagt.

    Eine Klasse und kein Tupel, seit die Datenrate dazugekommen ist:
    sieben Werte in Klammern sind an der Entnahmestelle nicht mehr
    unterscheidbar, und ein vertauschtes Paar faellt in keiner Pruefung
    auf.
    """

    rssi_min: int | None
    rssi_median: int | None
    snr_min: Decimal | None
    snr_median: Decimal | None
    #: Die Datenrate der **juengsten** Meldung im Fenster — die, mit der
    #: das Geraet gerade sendet.
    dr_letzte: int | None
    dr_min: int | None
    dr_max: int | None


@dataclass(frozen=True, slots=True)
class Zeile:
    geraet: Device
    verlust: paketverlust.Paketverlust
    empfang: Empfang


def _ortszeit(wert: datetime | None) -> str:
    """Zeitpunkt in Ortszeit, mit Zone im Text.

    Eine Uhrzeit ohne Zone neben einer anderen ohne Zone sieht wie ein
    Vergleich aus und ist keiner (Paragraph 5.79, Belegungs-Import).
    """
    if wert is None:
        return "—"
    return wert.astimezone(ZoneInfo(ZONE)).strftime("%d.%m. %H:%M")


def _parse_seit(text: str) -> datetime:
    """``--seit`` als **Ortszeit** lesen.

    Der Mensch tippt die Uhrzeit, die an seiner Wand steht. Sie als UTC
    zu lesen waere im Winter eine Stunde daneben und im Sommer zwei —
    dieselbe Falle wie in Paragraph 5.65, nur am Eingang statt im Regler.
    """
    roh = datetime.fromisoformat(text)
    if roh.tzinfo is None:
        roh = roh.replace(tzinfo=ZoneInfo(ZONE))
    return roh.astimezone(UTC)


def _fenster(
    *, seit: str | None, bis: str | None, stunden: int, jetzt: datetime
) -> tuple[datetime, datetime]:
    """Anfang und Ende des Fensters, beides in UTC.

    **Die Uhr wird einmal gelesen**, nicht an zwei Stellen: vorher
    rechnete der Anfang gegen ein ``now()`` und die Fensterlaenge gegen
    ein zweites. Zwei Zeitquellen in einer Rechnung sind dieselbe Falle
    wie in Paragraph 5.59, nur um Millisekunden statt um Stunden.

    Die Regel ist eine Zeile: **das Ende ist ``--bis`` oder jetzt, der
    Anfang ist ``--seit`` oder das Ende minus ``--stunden``.** Damit
    bedeutet ``--bis`` ohne ``--seit`` „die letzten N Stunden **vor**
    diesem Zeitpunkt" — genau der Vergleich, fuer den der Schalter
    gebaut ist.

    Ein Fenster ohne Dauer wird abgewiesen und nicht leer ausgegeben.
    Eine leere Tabelle sieht aus wie „kein Funk" und waere eine Aussage
    ueber die Anlage statt ueber die Eingabe.
    """
    ende = _parse_seit(bis) if bis else jetzt
    ab = _parse_seit(seit) if seit else ende - timedelta(hours=stunden)
    if ab >= ende:
        raise ValueError(
            f"--seit ({_ortszeit(ab)}) liegt nicht vor --bis ({_ortszeit(ende)}) — "
            "das Fenster hat keine Dauer"
        )
    return ab, ende


async def _empfangsdaten(
    session: AsyncSession, device_id: int, ab: datetime, bis: datetime, *, art: DeviceKind
) -> Empfang:
    """RSSI, SNR und Datenrate aus der Zeitreihe — in **einer** Abfrage.

    Der **Median** und nicht der Durchschnitt: ein einzelner Ausreisser
    nach unten — ein Frame, den ein zweites Gateway schwach mitgehoert
    hat — soll das Bild nicht verschieben. Dieselbe Wahl wie bei der
    Batterie (AE-72).

    **Zwei Tabellen, eine Rechnung.** Ein Relais schreibt nach
    ``relay_reading``, ein Thermostat nach ``sensor_reading``; die Spalten
    heissen in beiden gleich und tragen dieselben Typen (Migration 0041).
    Die Auswahl der Tabelle ist deshalb eine Zeile, nicht ein zweiter
    Auswertungsweg — ein zweiter waere ein Feld mit zwei Bedeutungen
    (Paragraph 5.51).

    Vor dem 16.11.2026 gab dieses Werkzeug fuer Relais ``None`` zurueck,
    weil die Spalten fehlten. Deshalb liefern Relais-Zeilen erst **ab dem
    Einbau** Werte: fuer ein Fenster, das weiter zurueckreicht, stehen dort
    Striche, und das ist richtig so. Fuer die **Datenrate** gilt dasselbe
    ab dem 01.12.2026 (Migration 0044).

    **Kein Median fuer die Datenrate**, sondern der juengste Wert und die
    Spanne. Ein Median von DR0 und DR2 waere DR1 — eine Datenrate, mit
    der das Geraet nie gesendet hat. Was die Entscheidung braucht, ist
    „womit sendet es jetzt" und „wie weit ist es gewandert".

    **Sortiert nach Zeit**, weil „die juengste" sonst die ist, die
    Postgres zufaellig zuletzt liefert.
    """
    quelle = RelayReading if art == DeviceKind.RELAY else SensorReading
    zeilen = (
        await session.execute(
            select(quelle.rssi_dbm, quelle.snr_db, quelle.dr)
            .where(quelle.device_id == device_id)
            .where(quelle.time >= ab)
            .where(quelle.time < bis)
            .order_by(quelle.time)
        )
    ).all()

    rssis = [r for r, _, _ in zeilen if r is not None]
    snrs = [s for _, s, _ in zeilen if s is not None]
    drs = [d for _, _, d in zeilen if d is not None]
    return Empfang(
        rssi_min=min(rssis) if rssis else None,
        rssi_median=int(median(rssis)) if rssis else None,
        snr_min=min(snrs) if snrs else None,
        snr_median=Decimal(median(snrs)).quantize(Decimal("0.1")) if snrs else None,
        dr_letzte=drs[-1] if drs else None,
        dr_min=min(drs) if drs else None,
        dr_max=max(drs) if drs else None,
    )


async def _lade(args: argparse.Namespace, *, ab: datetime, bis: datetime) -> int:
    stunden = max(1, round((bis - ab).total_seconds() / 3600))

    async with SessionLocal() as session:
        stmt = select(Device).where(Device.retired_at.is_(None)).order_by(Device.label)
        if args.geraet:
            muster = f"%{args.geraet}%"
            stmt = stmt.where(
                or_(
                    Device.label.ilike(muster),
                    Device.dev_eui.ilike(muster),
                    Device.hardware_number.ilike(muster),
                )
            )
        geraete = list((await session.execute(stmt)).scalars().all())

        if not geraete:
            print(f"Kein Geraet gefunden fuer '{args.geraet}'.")
            return 1

        zeilen: list[Zeile] = []
        for geraet in geraete:
            verlust = await paketverlust.fuer_geraet(
                session, geraet, stunden=stunden, ab=ab, bis=bis
            )
            # Seit Migration 0041 gilt der Pfad fuer **beide** Gerätearten;
            # vorher stand hier ein Zweig, der Relais auf None setzte.
            empfang = await _empfangsdaten(session, geraet.id, ab, bis, art=geraet.kind)
            zeilen.append(Zeile(geraet, verlust, empfang))

    _zeige(zeilen, ab=ab, bis=bis)
    return 0


def _zeige(zeilen: list[Zeile], *, ab: datetime, bis: datetime) -> None:
    # **Beide Grenzen in der Kopfzeile, immer.** Vorher stand dort nur
    # „seit X", und das Ende war stillschweigend „jetzt". Wer zwei
    # Ausgaben nebeneinanderlegt, muss an der Zahl sehen, welches Fenster
    # sie meint — sonst vergleicht er zwei Zeitraeume, die er nicht kennt.
    print(f"\nFunkqualitaet von {_ortszeit(ab)} bis {_ortszeit(bis)} Ortszeit ({ZONE})\n")

    kopf = [
        "Geraet",
        "Art",
        "empf.",
        "erw.",
        "verl.",
        "Verlust",
        "Neust.",
        "RSSI min/med",
        "SNR min/med",
        "DR letzt/min/max",
        "erster",
        "letzter",
    ]
    tabelle: list[list[str]] = []
    for z in zeilen:
        v = z.verlust
        e = z.empfang
        tabelle.append(
            [
                z.geraet.label or z.geraet.dev_eui,
                "Relais" if z.geraet.kind == DeviceKind.RELAY else "Vicki",
                str(v.empfangen),
                str(v.erwartet),
                str(v.verloren),
                f"{v.anteil} %" if v.anteil is not None else "—",
                str(v.neustarts),
                f"{e.rssi_min} / {e.rssi_median}" if e.rssi_min is not None else "—",
                f"{e.snr_min} / {e.snr_median}" if e.snr_min is not None else "—",
                f"{e.dr_letzte} / {e.dr_min} / {e.dr_max}" if e.dr_letzte is not None else "—",
                _ortszeit(v.von),
                _ortszeit(v.bis),
            ]
        )

    breiten = [max(len(kopf[i]), max(len(t[i]) for t in tabelle)) for i in range(len(kopf))]
    print("  " + " | ".join(kopf[i].ljust(breiten[i]) for i in range(len(kopf))))
    print("  " + "-+-".join("-" * b for b in breiten))
    for t in tabelle:
        print("  " + " | ".join(t[i].ljust(breiten[i]) for i in range(len(kopf))))

    # Hier stand bis zum 01.12.2026: „RSSI, SNR und die Datenrate
    # speichern wir fuer Relais nicht." Das war schon seit Migration 0041
    # (16.11.2026) falsch — die Abfrage oben liest fuer Relais dieselben
    # Spalten wie fuer Vickis, und die Datenrate kommt mit 0044 dazu. Ein
    # Vermerk, der eine vorhandene Zahl bestreitet, haelt jemanden davon
    # ab, sie zu benutzen (Paragraph 5.77).
    print(
        "\n  DR ist die Datenrate des Uplinks (EU868 0 bis 5): niedrig heisst"
        "\n  langsam, weitreichend und robust, hoch heisst schnell und kurz."
        "\n  Gespeichert seit dem 01.12.2026 — aeltere Zeilen stehen mit „—“."
    )
    wenig = [z for z in zeilen if z.verlust.anteil is None]
    if wenig:
        print(
            "\n  „—" + "“ im Verlust heisst: unter zwei Frames im Fenster."
            "\n  Das ist nicht 0 % — ohne zwei Frames gibt es keine Luecke zu sehen."
        )
    neustarts = [z for z in zeilen if z.verlust.neustarts]
    if neustarts:
        print(
            "\n  Eine Ruecksetzung des Zaehlers ist ein Neustart und KEIN Verlust."
            "\n  Die Reihe wird dort geteilt und beide Teile getrennt gerechnet."
        )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Paketverlust aus fCnt-Luecken, dazu RSSI/SNR bei Vickis. Liest nur."
    )
    parser.add_argument(
        "--geraet",
        help="Teil von Etikett, DevEUI oder Hardware-Nummer. Ohne Angabe: alle.",
    )
    parser.add_argument(
        "--seit",
        help='Beginn des Fensters in ORTSZEIT, z. B. "2026-11-02 07:05".',
    )
    parser.add_argument(
        "--bis",
        help='Ende des Fensters in ORTSZEIT, z. B. "2026-11-30 07:50". '
        "Ohne Angabe: jetzt. Der Zeitpunkt selbst gehoert nicht mehr dazu.",
    )
    parser.add_argument(
        "--stunden",
        type=int,
        default=24,
        help="Fenster in Stunden, wenn --seit fehlt. Vorgabe 24.",
    )
    args = parser.parse_args()
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s %(message)s")
    return _verteile(args)


def _verteile(args: argparse.Namespace) -> int:
    """Rechnet das Fenster und startet den Lauf — **und nur das**.

    Eigene Funktion aus demselben Grund wie in ``geraetegrenzen``: ein
    Test, der ``main()`` aufruft, startet sonst mit ``asyncio.run`` einen
    zweiten Event-Loop mitten in der pytest-Sitzung (Paragraph 5.14).

    **Das Fenster wird hier gerechnet und nicht im Lauf**, damit eine
    unbrauchbare Eingabe auffaellt, bevor eine Verbindung aufgebaut und
    eine leere Tabelle gedruckt wird.
    """
    try:
        ab, bis = _fenster(
            seit=args.seit, bis=args.bis, stunden=args.stunden, jetzt=datetime.now(tz=UTC)
        )
    except ValueError as exc:
        print(f"Abbruch: {exc}")
        return 2
    return asyncio.run(_lade(args, ab=ab, bis=bis))


if __name__ == "__main__":
    sys.exit(main())

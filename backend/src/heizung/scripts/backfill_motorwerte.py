r"""Einmal-Backfill fuer die drei Motorspalten aus ``raw_payload`` (15.12.2026).

Migration 0048 legt ``motor_position``, ``motor_range`` und
``low_motor_consumption`` **ohne** Backfill an. Dieses Skript holt ihn fuer
die letzten Tage nach.

**Warum er gebraucht wird.** Die Regeln in ``services/geraete_fehler.py``
urteilen ueber ein 24-h-Fenster. Direkt nach dem Ausrollen ist dieses
Fenster leer -- der Subscriber fuellt die Spalten erst ab dem naechsten
Uplink. Einen Tag lang stuende an jedem Geraet "unbeurteilt", und zwar
genau an den zehn, derentwegen die Regeln entstehen. Der Backfill macht
das Fenster am ersten Tag brauchbar.

**Warum nicht in der Migration.** Eine Migration laeuft genau einmal und
ist nicht wiederholbar; dieser Backfill rechnet Rohbytes nach und muss
notfalls erneut laufen koennen (Paragraph 5.61). Ausserdem haelt eine
Migration mit Byte-Arithmetik ueber hunderttausend Zeilen das Ausrollen
auf, waehrend `api` schon neu startet.

**Warum Rohbytes hier erlaubt sind und im Produktivcode nicht.** Der
Auftrag vom 15.12.2026 (Punkt 8) verbietet Rohbyte-Auswertung im
**Produktivcode** -- also auf dem Lesepfad, der jeden Tag laeuft. Dieses
Skript laeuft einmal; es ist die Bruecke zwischen der Zeit ohne Spalten
und der Zeit mit ihnen. Die Rechnung steht trotzdem nur **einmal** in
diesem Repo auf Python-Seite, naemlich hier, und sie ist gegen die
Codec-Formel geprueft (``tests/test_backfill_motorwerte.py`` haelt sie
gegen dieselben Bytes, die ``test-mclimate-vicki.js`` benutzt).

**Die Rechnung** (``infra/chirpstack/codecs/mclimate-vicki.js``, Zeilen
215-235 und 258-267):

    motor_range    = (bytes[6] & 0x0f) << 8 | bytes[5]
    motor_position = ((bytes[6] >> 4) & 0x0f) << 8 | bytes[4]
    lowMotorConsumption = bool(bytes[7] & 0x02)

Nur periodische Frames tragen diese Bytes; sie beginnen mit ``0x01`` oder
``0x81`` (``bytes[0]``). Alles andere ist eine Befehlsantwort und wird
uebersprungen -- dort stuende an den Stellen etwas anderes, und eine
Rechnung darauf waere kein Fehler, den jemand bemerkt, sondern eine Zahl,
die plausibel aussieht.

**Wiederholbar.** Die Auswahl traegt ``motor_range IS NULL``: ein zweiter
Lauf fasst nur Zeilen an, die noch keinen Wert haben, und ueberschreibt
nie einen bestehenden -- auch keinen, den der Subscriber inzwischen
geschrieben hat. Zeilen, deren Rohbytes nicht reichen, bleiben NULL und
werden bei jedem Lauf erneut uebersprungen; das ist gewollt, NULL heisst
"nicht gemeldet" und ist eine gueltige Antwort.

**Vorgabe ist der Probelauf.** Ohne ``--ausfuehren`` schreibt das Skript
nichts und meldet nur, was es taete (Auftrag Punkt 8: "Probelauf
Vorgabe").

Aufruf (Vorschau, schreibt nichts):

    docker compose -f infra/deploy/docker-compose.prod.yml exec api \
      python -m heizung.scripts.backfill_motorwerte

Aufruf (schreibt):

    docker compose -f infra/deploy/docker-compose.prod.yml exec api \
      python -m heizung.scripts.backfill_motorwerte --ausfuehren
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update

from heizung.db import SessionLocal
from heizung.models.sensor_reading import SensorReading

logger = logging.getLogger(__name__)

#: Wie weit zurueck gefuellt wird. Sieben Tage, weil der Auftrag das sagt
#: und weil es die Spanne ist, die die Gegenabfragen betrachten. Das
#: 24-h-Fenster der Regeln liegt darin mit Luft.
TAGE_VORGABE = 7

#: ``bytes[0]`` eines periodischen Frames. Alles andere ist eine
#: Befehlsantwort (Paragraph 5.21: das Befehls-Byte entscheidet, nicht der
#: fPort).
PERIODISCHE_FRAMES = frozenset({0x01, 0x81})

#: So viele Bytes braucht die Rechnung mindestens: bis einschliesslich
#: ``bytes[7]`` fuer das Lastbit.
MIN_BYTES = 8

#: Zeilen je Schreibvorgang. Gross genug, dass der Lauf nicht an der
#: Rundreise haengt, klein genug, dass eine lange Transaktion nicht den
#: Autovacuum auf einer Hypertable blockiert.
STAPEL = 500


@dataclass(frozen=True, slots=True)
class Motorwerte:
    position: int
    range_: int
    leerlauf: bool


def motorwerte_aus_bytes(roh: bytes) -> Motorwerte | None:
    """Die drei Werte aus einem periodischen Frame. ``None``, wenn keiner.

    Gibt ``None`` zurueck bei zu kurzen Frames und bei allem, was nicht
    mit ``0x01`` oder ``0x81`` beginnt -- und zwar **ohne** Fehler: eine
    Befehlsantwort ist kein Problem, sondern eine Zeile, die diese Werte
    nicht traegt.
    """
    if len(roh) < MIN_BYTES or roh[0] not in PERIODISCHE_FRAMES:
        return None
    return Motorwerte(
        position=((roh[6] >> 4) & 0x0F) << 8 | roh[4],
        range_=(roh[6] & 0x0F) << 8 | roh[5],
        leerlauf=bool(roh[7] & 0x02),
    )


def _entschluesseln(payload: str | None) -> bytes | None:
    """``raw_payload`` ist base64. Unlesbares wird uebersprungen, nicht gemeldet.

    Eine kaputte Zeile aus der Vergangenheit ist kein Anlass, den Lauf
    abzubrechen -- sie ist eine Zeile weniger im Fenster. Gezaehlt wird
    sie trotzdem, damit die Meldung am Ende nicht so aussieht, als waere
    alles glattgegangen.
    """
    if not payload:
        return None
    try:
        return base64.b64decode(payload, validate=True)
    except (ValueError, TypeError):
        return None


async def main_async(*, ausfuehren: bool, tage: int) -> int:
    seit = datetime.now(tz=UTC) - timedelta(days=tage)

    gelesen = 0
    gefuellt = 0
    uebersprungen_antwort = 0
    uebersprungen_unlesbar = 0

    async with SessionLocal() as session:
        # Nur Zeilen ohne Wert und mit Rohbytes. ``motor_range IS NULL``
        # ist die Idempotenz-Bedingung; ``raw_payload IS NOT NULL`` spart
        # die Zeilen, bei denen es ohnehin nichts zu rechnen gibt.
        stmt = (
            select(SensorReading.device_id, SensorReading.time, SensorReading.raw_payload)
            .where(SensorReading.time >= seit)
            .where(SensorReading.motor_range.is_(None))
            .where(SensorReading.raw_payload.is_not(None))
            .order_by(SensorReading.time)
        )
        stapel: list[dict[str, object]] = []

        async def _schreiben() -> None:
            """Einen Stapel schreiben. Im Probelauf: nichts."""
            nonlocal stapel
            if stapel and ausfuehren:
                for eintrag in stapel:
                    await session.execute(
                        update(SensorReading)
                        .where(SensorReading.device_id == eintrag["device_id"])
                        .where(SensorReading.time == eintrag["time"])
                        # Noch einmal: zwischen Auswahl und Schreiben kann
                        # der Subscriber dieselbe Zeile gefuellt haben.
                        .where(SensorReading.motor_range.is_(None))
                        .values(
                            motor_position=eintrag["motor_position"],
                            motor_range=eintrag["motor_range"],
                            low_motor_consumption=eintrag["low_motor_consumption"],
                        )
                    )
                await session.commit()
            stapel = []

        for device_id, zeit, payload in (await session.execute(stmt)).all():
            gelesen += 1
            roh = _entschluesseln(payload)
            if roh is None:
                uebersprungen_unlesbar += 1
                continue
            werte = motorwerte_aus_bytes(roh)
            if werte is None:
                uebersprungen_antwort += 1
                continue
            gefuellt += 1
            stapel.append(
                {
                    "device_id": device_id,
                    "time": zeit,
                    "motor_position": werte.position,
                    "motor_range": werte.range_,
                    "low_motor_consumption": werte.leerlauf,
                }
            )
            if len(stapel) >= STAPEL:
                await _schreiben()
        await _schreiben()

    vorwort = "WUERDE FUELLEN" if not ausfuehren else "GEFUELLT"
    print(f"Zeilen angesehen:        {gelesen}")
    print(f"{vorwort:<24} {gefuellt}")
    print(f"uebersprungen (Antwort): {uebersprungen_antwort}")
    print(f"uebersprungen (unlesbar):{uebersprungen_unlesbar}")
    if not ausfuehren:
        print()
        print("Probelauf -- es wurde nichts geschrieben. Mit --ausfuehren schreiben.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Fuellt motor_position, motor_range und low_motor_consumption "
            "aus raw_payload nach (Migration 0048). Vorgabe ist der Probelauf."
        )
    )
    parser.add_argument(
        "--ausfuehren",
        action="store_true",
        help="Tatsaechlich schreiben. Ohne diese Marke passiert nichts.",
    )
    parser.add_argument(
        "--tage",
        type=int,
        default=TAGE_VORGABE,
        help=f"Wie weit zurueck (Vorgabe: {TAGE_VORGABE}).",
    )
    args = parser.parse_args()
    # Die Naht aus Paragraph 5.14: ``main`` startet den Loop, alles
    # Pruefbare liegt darunter. Ein Test, der ``main`` riefe, brauchte
    # einen zweiten Event-Loop und beschaedigte den Pool der Suite.
    return asyncio.run(main_async(ausfuehren=args.ausfuehren, tage=args.tage))


if __name__ == "__main__":
    raise SystemExit(main())

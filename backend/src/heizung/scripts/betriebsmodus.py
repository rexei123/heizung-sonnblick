r"""Den Betriebsmodus der Thermostate abfragen und stellen (11.12.2026).

Zwei Unterbefehle, und mehr soll es hier nicht geben:

    abfragen   ``0x18`` -- fragt den Modus. Ohne Wirkung am Ventil.
    stellen    ``0x0D01`` -- stellt auf Zielwert-Modus. Aendert das Heizen.

**Warum dieses Werkzeug entstanden ist.** Am 11.12.2026 melden vier
Thermostate ein Ventil von durchgehend 100 %, waehrend ihr Istwert 4 bis
15 K **ueber** ihrem Sollwert liegt; bei Geraet 103/015 ist die
Motorstellung konstant 0 und die Kalibrierung in Ordnung. Im
Zielwert-Modus ist das unmoeglich. Dieses Repo hat den Modus nie gesetzt
-- die Befehlsliste von ``downlink_adapter`` kannte ``0x0D`` bis heute
nicht --, also steht er auf der Werkseinstellung, und die ist unter
Firmware 3.5 der **Handbetrieb**. Dort gibt der Server die
Motorstellung vor, und weil nie eine kam, steht das Ventil, wo es beim
Einschalten stand.

**Ein Probelauf ist der Standard.** Ohne ``--ausfuehren`` wird nichts
gesendet, sondern aufgezaehlt, was gesendet wuerde -- mit Nutzlast,
Firmware und den Ausnahmen samt Grund. Dieselbe Form wie
``scripts/geraetegrenzen`` und ``scripts/fenstererkennung``, und die
Zielauswahl kommt aus demselben Modul (``services/geraete_ziele``):
es soll nicht zwei Listen darueber geben, welche Geraete Befehle
bekommen (Paragraph 5.53).

**Warum ``stellen`` keinen Modus als Argument nimmt.** Erlaubt ist
``0x0D01``, der Zielwert-Modus, und nichts sonst. Ein ``--modus``
waere die Moeglichkeit, mit einem Tippfehler ``0x0D00`` an ein Ventil
in einem belegten Zimmer zu schicken -- also genau den Zustand
herzustellen, den dieses Werkzeug beheben soll. Der Handbetrieb wird
hier verlassen, nicht angeboten.

**Was das Werkzeug nicht kann, und das ist Absicht:** ``0x4F``
(Ventiloeffnung von Hand). Es wuerde den Handbetrieb **benutzen** statt
ihn zu verlassen -- der Server muesste die Motorstellung dauerhaft
fuehren, fuer jedes Geraet, und die Anlage haette eine zweite
Betriebsart, die kein Melder ueberwacht (Paragraph 0 S6).

**Wo die Antwort landet.** ``0x18`` wird asynchron beantwortet: das
Geraet haengt ``0x18{XX}`` an einen seiner naechsten Uplinks (Class A,
also wenn es selbst sendet -- Minuten bis zu einer Stunde). Die Antwort
steht danach in ``sensor_reading.raw_payload``, zweites Byte. Der
Unterbefehl ``abfragen`` wartet **nicht** darauf; die Auswertung ist
eine Abfrage, und sie steht in
``docs/sql/2026-12-11-betriebsmodus-antworten.sql``.

Aufruf (Prod-Container heisst ``deploy-api-1``):

    docker exec <api> python -m heizung.scripts.betriebsmodus abfragen
    docker exec <api> python -m heizung.scripts.betriebsmodus abfragen \
        --nur "215 Kinderzimmer" --ausfuehren
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from collections.abc import Sequence

from heizung.db import SessionLocal
from heizung.services import downlink_adapter, geraete_ziele
from heizung.services.geraete_ziele import MehrdeutigeAuswahlError, Zielgeraet

#: Abstand zwischen zwei Geraeten, in Sekunden.
#:
#: **Der Grund ist nicht die Funkordnung, sondern die Warteschlange.** Ein
#: Downlink an eine Class-A-Vicki wird in ChirpStack **eingereiht** und erst
#: beim naechsten Uplink des Geraets abgeholt -- das Senden selbst belastet
#: kein Zeitfenster am Geraet. Was die Staffelung schuetzt, ist die
#: Engine: sie reiht ihre Sollwerte in dieselbe Warteschlange, und das
#: Repo leert sie vor dem Einreihen nicht (Backlog B-25-S1-1). Zwei
#: Sekunden je Geraet verteilen 69 Geraete auf gut zwei Minuten, und in
#: diesem Fenster laeuft hoechstens ein Engine-Durchgang.
#:
#: Derselbe Wert wie in ``geraetegrenzen`` (dort ``--pause``, Vorgabe 2.0).
PAUSE_S = 2.0


def _zeile(ziel: Zielgeraet, nutzlast: bytes) -> str:
    fw = ziel.firmware_version or "?"
    return f"  {ziel.bezeichnung:<24} {ziel.dev_eui}  fw {fw:<5} -> {nutzlast.hex().upper()}"


async def _lauf(
    *,
    stellen: bool,
    nur: Sequence[str],
    ausfuehren: bool,
    pause: float,
) -> int:
    async with SessionLocal() as session:
        try:
            ziele, ausnahmen = await geraete_ziele.lade_ziele(session, nur=nur or None)
        except MehrdeutigeAuswahlError as exc:
            print(f"FEHLER: {exc}", file=sys.stderr)
            return 2

    nutzlast = (
        downlink_adapter.mode_set_bytes(downlink_adapter.VICKI_MODUS_ZIELWERT)
        if stellen
        else bytes([downlink_adapter.VICKI_MODE_GET_COMMAND])
    )
    was = "0x0D01 (Zielwert-Modus stellen)" if stellen else "0x18 (Modus abfragen)"

    if not ziele:
        print("Keine Ziele. Nichts zu tun.")
        if ausnahmen:
            print("\nAusgenommen:")
            for a in ausnahmen:
                print(f"  {a.label or a.dev_eui}: {a.grund}")
        return 1

    print(f"{was} an {len(ziele)} Geraet(e), Abstand {pause} s:")
    for z in ziele:
        print(_zeile(z, nutzlast))
    if ausnahmen:
        print(f"\nAusgenommen ({len(ausnahmen)}):")
        for a in ausnahmen:
            print(f"  {a.label or a.dev_eui}: {a.grund}")

    if not ausfuehren:
        print("\nPROBELAUF -- nichts gesendet. Mit --ausfuehren wird gesendet.")
        return 0

    fehler = 0
    for z in ziele:
        try:
            if stellen:
                await downlink_adapter.set_operational_mode(
                    z.dev_eui, downlink_adapter.VICKI_MODUS_ZIELWERT
                )
            else:
                await downlink_adapter.get_operational_mode(z.dev_eui)
            print(f"  gesendet: {z.bezeichnung} ({z.dev_eui}) {nutzlast.hex().upper()}")
        except Exception as exc:  # noqa: BLE001 -- alle Geraete berichten, dann Exit-Code
            fehler += 1
            print(f"  FEHLER: {z.bezeichnung} ({z.dev_eui}) -> {exc}", file=sys.stderr)
        await asyncio.sleep(pause)

    if fehler:
        print(f"\n{fehler} von {len(ziele)} fehlgeschlagen.", file=sys.stderr)
        return 1
    print(f"\n{len(ziele)} gesendet. Die Antwort kommt mit dem naechsten Uplink je Geraet.")
    return 0


def _bauen() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="betriebsmodus",
        description=(
            "Betriebsmodus der Thermostate abfragen (0x18) oder auf Zielwert stellen (0x0D01)."
        ),
    )
    unter = p.add_subparsers(dest="befehl", required=True)
    for name, hilfe in (
        ("abfragen", "0x18 senden -- fragt den Modus, ohne Wirkung am Ventil"),
        ("stellen", "0x0D01 senden -- stellt auf Zielwert-Modus, aendert das Heizen"),
    ):
        sp = unter.add_parser(name, help=hilfe)
        sp.add_argument(
            "--nur",
            action="append",
            default=[],
            metavar="BEZEICHNUNG",
            help="DevEUI, Etikett, Zimmernummer oder 'Zimmer Zone'; mehrfach erlaubt",
        )
        sp.add_argument(
            "--ausfuehren",
            action="store_true",
            help="wirklich senden (ohne dieses Flag ist es ein Probelauf)",
        )
        sp.add_argument("--pause", type=float, default=PAUSE_S, metavar="SEK")
    return p


def _verteile(args: argparse.Namespace) -> int:
    """Die Naht, an der Tests ansetzen -- ohne eigenen Event-Loop (Paragraph 5.14)."""
    return asyncio.run(
        _lauf(
            stellen=args.befehl == "stellen",
            nur=args.nur,
            ausfuehren=args.ausfuehren,
            pause=args.pause,
        )
    )


def main(argv: Sequence[str] | None = None) -> int:
    return _verteile(_bauen().parse_args(argv))


if __name__ == "__main__":
    raise SystemExit(main())

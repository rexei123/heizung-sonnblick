"""``mqtt-firewall.sh``: Port 1883 nur fuer die Hotel-IP (01.12.2026).

Geprueft wird das **echte** Skript, nicht ein Nachbau: der Test haengt
Attrappen fuer ``iptables``, ``ip6tables``, ``ip`` und ``ss`` vor den
``PATH`` und laesst das Skript darauf laufen. Die Attrappe fuehrt einen
Regelstand in einer Datei mit, sonst waeren Reihenfolge, Idempotenz und
Rueckweg nicht pruefbar. Vorbild: ``test_deploy_pull_aufraeumen``.

**Warum eine Datei mit Zusicherungen fuer vier Zeilen iptables.** Weil
diese vier Zeilen den Datenweg der Anlage betreffen. Am 07.11.2026 hat
**eine** Regel in ``DOCKER-USER`` 31 Minuten ohne Messwerte erzeugt
(``docs/status/2026-11-07-vorfall-1883-sperre.md``), und die beiden
Fehler, die dasselbe wieder tun wuerden, sind Einzeiler:

* die Sperre vor die Erlaubnis zu schreiben,
* das ``-i eth0`` zu vergessen -- dann trifft die Sperre auch die
  Verbindungen **zwischen** den Containern, also ChirpStack und die API,
  und die Anlage steht ohne jeden Fremdzugriff.

Dazu die zwei Faelle, in denen das Skript **nichts** tun darf: fehlende
und falsch geschriebene Hotel-IP. Eine Adresse mit Tippfehler sperrt das
Gateway aus, und zwar genau so lautlos wie am 07.11.

``bash`` ist Voraussetzung; ohne wird uebersprungen. In CI (ubuntu)
laeuft es immer. Unter Windows ist dieselbe Logik am 01.12.2026 mit
denselben Attrappen von Hand belegt worden.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

REPO_WURZEL = Path(__file__).resolve().parents[2]
SKRIPT = REPO_WURZEL / "infra" / "deploy" / "mqtt-firewall.sh"

pytestmark = pytest.mark.skipif(
    os.name != "posix" or shutil.which("bash") is None,
    reason="braucht POSIX-bash (CI: ubuntu)",
)

#: **Eine Beispiel-Adresse, nicht die echte** (RFC 5737, 203.0.113.0/24).
#: Die echte Hotel-IP steht auf dem Server in
#: ``/etc/default/mqtt-firewall`` und nicht in diesem oeffentlichen
#: Repo. Fuer die Zusicherungen hier ist sie ohnehin beliebig: geprueft
#: wird, **dass** die konfigurierte Adresse in die RETURN-Regel kommt,
#: nicht welche.
HOTEL_IP = "203.0.113.49"

#: Eine Attrappe mit Gedaechtnis: ``-I`` schreibt vorne an, ``-D``
#: loescht eine Zeilennummer, ``-L`` numeriert und erfindet Zaehler. Ohne
#: den Zustand koennte dieser Test die Reihenfolge nicht sehen -- und die
#: Reihenfolge ist hier die ganze Logik.
ATTRAPPE = """#!/bin/bash
ZUSTAND="@ZUSTAND@"
KETTE_DA="@KETTE@"
echo "$0 $*" >> "@PROTOKOLL@"
case "$1" in
  -S)
    [ "$KETTE_DA" = "ja" ] || exit 1
    cat "$ZUSTAND"
    ;;
  -I)
    shift 3
    tmp="$(mktemp)"
    printf '%s\\n' "$*" > "$tmp"
    cat "$ZUSTAND" >> "$tmp"
    mv "$tmp" "$ZUSTAND"
    ;;
  -D)
    sed -i "$3d" "$ZUSTAND"
    ;;
  -L)
    echo "Chain DOCKER-USER (1 references)"
    echo "num pkts bytes target prot opt in out source destination"
    awk '{printf "%-5d %5d %5d %s\\n", NR, NR*7, NR*700, $0}' "$ZUSTAND"
    ;;
esac
exit 0
"""


def _stub(pfad: Path, inhalt: str) -> None:
    pfad.write_text(inhalt, encoding="utf-8")
    pfad.chmod(0o755)


class Umgebung:
    """Attrappen, Konfig und zwei Regelstaende -- v4 und v6 getrennt."""

    def __init__(self, tmp_path: Path, *, ipv6_kette: bool = True) -> None:
        self.wurzel = tmp_path
        self.bin = tmp_path / "bin"
        self.bin.mkdir()
        self.v4 = tmp_path / "v4.rules"
        self.v6 = tmp_path / "v6.rules"
        self.v4.write_text("", encoding="utf-8")
        self.v6.write_text("", encoding="utf-8")
        self.protokoll = tmp_path / "aufrufe.txt"
        self.konfig = tmp_path / "mqtt-firewall.default"
        self.setze_konfig(f"HOTEL_IP={HOTEL_IP}\nWAN_IF=\n")

        for name, zustand, kette in (
            ("iptables", self.v4, "ja"),
            ("ip6tables", self.v6, "ja" if ipv6_kette else "nein"),
        ):
            _stub(
                self.bin / name,
                ATTRAPPE.replace("@ZUSTAND@", zustand.as_posix())
                .replace("@KETTE@", kette)
                .replace("@PROTOKOLL@", self.protokoll.as_posix()),
            )
        # Die Standardroute liefert das Interface, wenn WAN_IF leer ist.
        _stub(
            self.bin / "ip",
            "#!/bin/sh\necho 'default via 10.0.0.1 dev eth0 proto dhcp metric 100'\n",
        )
        _stub(self.bin / "ss", "#!/bin/sh\nexit 0\n")

    def setze_konfig(self, inhalt: str) -> None:
        self.konfig.write_text(inhalt, encoding="utf-8")

    def lauf(self, *args: str) -> subprocess.CompletedProcess[str]:
        env = dict(os.environ)
        env["PATH"] = f"{self.bin.as_posix()}:/usr/bin:/bin"
        env["MQTT_FIREWALL_KONFIG"] = self.konfig.as_posix()
        return subprocess.run(
            ["bash", str(SKRIPT), *args],
            capture_output=True,
            text=True,
            env=env,
            cwd=self.wurzel,
        )

    def regeln(self, *, v6: bool = False) -> list[str]:
        datei = self.v6 if v6 else self.v4
        return [z for z in datei.read_text(encoding="utf-8").splitlines() if z.strip()]


@pytest.fixture
def umgebung(tmp_path: Path) -> Umgebung:
    return Umgebung(tmp_path)


# ---------------------------------------------------------------------------
# Die Reihenfolge und das Interface -- die zwei Einzeiler, die weh tun
# ---------------------------------------------------------------------------


def test_erlauben_steht_vor_sperren(umgebung: Umgebung) -> None:
    """Die Hotel-Regel muss **oben** stehen, sonst sperrt die Sperre alles.

    ``DOCKER-USER`` wird von oben nach unten gelesen. Eine Sperre vor der
    Ausnahme ist nicht „fast richtig", sondern genau der Zustand vom
    07.11.2026: Port dicht, Gateway draussen, keine Messwerte.
    """
    ergebnis = umgebung.lauf("anwenden")
    assert ergebnis.returncode == 0, ergebnis.stderr

    regeln = umgebung.regeln()
    assert len(regeln) == 2, regeln
    assert "-j RETURN" in regeln[0] and HOTEL_IP in regeln[0]
    assert "-j DROP" in regeln[1] and HOTEL_IP not in regeln[1]


def test_jede_regel_haengt_am_externen_interface(umgebung: Umgebung) -> None:
    """``-i eth0`` ist die Zusicherung „interne Verbindungen bleiben".

    Ohne das Interface trifft die Sperre jedes Paket in FORWARD mit Ziel
    1883 — also auch ChirpStack und die API, die ueber das Docker-Netz
    mit Mosquitto reden. Das Ergebnis waere eine Anlage, die nicht nur
    keine Uplinks bekommt, sondern auch keine Befehle mehr abgibt.
    """
    umgebung.lauf("anwenden")
    for regel in umgebung.regeln() + umgebung.regeln(v6=True):
        assert "-i eth0" in regel, regel


def test_der_zweite_lauf_ergibt_dieselben_zwei_regeln(umgebung: Umgebung) -> None:
    """Wiederholbar: die Unit laeuft bei jedem Docker-Start erneut.

    Ohne Idempotenz stapelt sich die Kette mit jedem Neustart, und der
    Rueckweg muesste wissen, wie oft angewendet wurde.
    """
    umgebung.lauf("anwenden")
    umgebung.lauf("anwenden")
    assert len(umgebung.regeln()) == 2
    assert len(umgebung.regeln(v6=True)) == 1


# ---------------------------------------------------------------------------
# Der Rueckweg
# ---------------------------------------------------------------------------


def test_der_rueckweg_laesst_fremde_regeln_stehen(umgebung: Umgebung) -> None:
    """Ein Rueckweg, der zu viel loescht, ist schlimmer als keiner.

    In ``DOCKER-USER`` kann noch etwas anderes stehen. Geloescht wird
    ueber das Kennzeichen ``mqtt-hotel``, nicht ueber die Kette.
    """
    umgebung.lauf("anwenden")
    fremd = "-i eth0 -p tcp --dport 9999 -j DROP /* fremd */"
    umgebung.v4.write_text(umgebung.v4.read_text(encoding="utf-8") + fremd + "\n", encoding="utf-8")

    ergebnis = umgebung.lauf("zuruecknehmen")
    assert ergebnis.returncode == 0, ergebnis.stderr
    assert umgebung.regeln() == [fremd]
    assert umgebung.regeln(v6=True) == []


# ---------------------------------------------------------------------------
# Die zwei Faelle, in denen nichts gesetzt werden darf
# ---------------------------------------------------------------------------


def test_ohne_hotel_ip_wird_keine_regel_gesetzt(umgebung: Umgebung) -> None:
    """Keine Adresse heisst keine Regel — nicht „dann sperren wir alles".

    Ein Skript, das ohne Konfiguration eine Sperre setzt, ist ein
    Skript, das bei einer leeren Datei die Anlage abschaltet.
    """
    umgebung.setze_konfig("WAN_IF=\n")
    ergebnis = umgebung.lauf("anwenden")
    assert ergebnis.returncode != 0
    assert "HOTEL_IP" in ergebnis.stderr
    assert umgebung.regeln() == []


@pytest.mark.parametrize("falsch", ["203.0.113", "203.0.113.49/32", "hotel", ""])
def test_eine_unbrauchbare_ip_wird_abgewiesen(umgebung: Umgebung, falsch: str) -> None:
    """Der Tippfehler ist der wahrscheinlichste Weg, das Gateway auszusperren.

    ``/32`` ist mit Absicht dabei: ``iptables`` nimmt es, aber es ist
    nicht das, was in der Konfiguration vereinbart ist — und wer es
    einmal durchlaesst, bekommt beim naechsten Mal ``203.0.113.0/24``
    hinein, also ein ganzes Netz.
    """
    umgebung.setze_konfig(f"HOTEL_IP={falsch}\nWAN_IF=\n")
    ergebnis = umgebung.lauf("anwenden")
    assert ergebnis.returncode != 0
    # **Auf die Meldung, nicht nur auf den Rueckgabewert.** Ein Skript, das
    # gar nicht gefunden wird, endet auch mit != 0 und setzt auch keine
    # Regel -- dieser Test war damit einmal gruen, ohne etwas geprueft zu
    # haben (Paragraph 5.55; aufgefallen in der Handprobe am 01.12.2026).
    assert "FEHLER" in ergebnis.stderr, ergebnis.stderr
    assert umgebung.regeln() == []


# ---------------------------------------------------------------------------
# IPv6
# ---------------------------------------------------------------------------


def test_ipv6_wird_gesperrt_und_hat_keine_ausnahme(umgebung: Umgebung) -> None:
    """Das Gateway kommt ueber IPv4 — eine v6-Ausnahme haette keinen Nutzer.

    Und sie waere nicht nur nutzlos: ``-s <IPv4>`` in
    ``ip6tables`` ist keine gueltige Adresse, die Regel wuerde gar nicht
    gesetzt und die Sperre damit vielleicht auch nicht.
    """
    umgebung.lauf("anwenden")
    v6 = umgebung.regeln(v6=True)
    assert len(v6) == 1
    assert "-j DROP" in v6[0]
    assert "RETURN" not in v6[0]
    assert HOTEL_IP not in v6[0]


def test_ohne_ip6tables_kette_laeuft_v4_trotzdem(tmp_path: Path) -> None:
    """Kein IPv6 in Docker ist ein Hinweis, kein Abbruch.

    Verwaltet dieser Docker kein ``ip6tables``, gibt es auch keine
    IPv6-Veroeffentlichung — dann ist nichts zu sperren, und die
    v4-Sperre darf daran nicht scheitern.
    """
    umgebung = Umgebung(tmp_path, ipv6_kette=False)
    ergebnis = umgebung.lauf("anwenden")
    assert ergebnis.returncode == 0, ergebnis.stderr
    assert len(umgebung.regeln()) == 2
    assert umgebung.regeln(v6=True) == []
    assert "kein IPv6" in ergebnis.stdout or "keine Kette" in ergebnis.stdout

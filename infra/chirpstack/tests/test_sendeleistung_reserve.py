"""Die SNR-Reserve -- die Zahl, die die Sendeleistung festhaelt.

**Der Anlass** ist die Messung vom 30.11.2026, zwei Tage nach der
Datenraten-Grenze ``max_dr = 2``. Die Problemgeraete sind in Ordnung
(004 von 44 auf 12 %, 001 von 37 auf 16 %), und die vorher guten sind
verdorben: 091 von 0,7 auf 15 %, 095 von 0 auf 12 %, 044 von 0 auf 11 %.
Die Ursache steht im Code und ist an den Daten belegt -- ``010``, ``044``
und ``095`` standen auf ``tx_power_index 7``, also 14 dB unter voller
Leistung, bei einem um 10 bis 15 dB gefallenen RSSI-Median.

**Warum das der Algorithmus ist und kein Nebeneffekt.** Bei
``dr == max_dr`` wird jeder positive Schritt zur Leistungsabsenkung
(``chirpstack/src/adr/default.rs`` 4.17.0, Zeile 29-38):

    if nb_step > 0 {
        if dr < max_dr {
            dr += 1;
        } else if tx_power_index < max_tx_power_index {
            // Decrease the tx-power.
            tx_power_index += 1;
        }
        nb_step -= 1;
    }

Die Funktion ruft sich danach selbst auf -- ein Durchlauf verbraucht
alle Schritte. Der Weg zurueck steht unter einer Bedingung, die der
Weg nach unten nicht hat (Zeile 181):

    if n_step < 0 && self.get_history_count(req) != self.required_history_count() {
        return Ok(resp);
    }

Das sind **20 empfangene Meldungen auf derselben Leistungsstufe**
(Zeile 56-66). Gesenkt wird sofort und mehrstufig, gehoben nach
Stunden. Und weil ``get_max_snr`` nur die angekommenen Meldungen sieht,
bemerkt ADR den Verlust nicht, den es selbst erzeugt: von sich aus kommt
die Leistung **nie** zurueck. Die Reserve ist der einzige Hebel.

**Was diese Datei prueft.** Dass die Zahl dort steht, dass die Rechnung
dahinter aufgeht, dass der Kommentar in der Regionsdatei dieselbe
Rechnung nennt, und dass unsere Konfiguration im **echten Abbild**
laedt, ohne dass der Dienst danach abbricht. **Nicht** geprueft wird der
ausgehende ``LinkADRReq`` -- dafuer braeuchte es einen angemeldeten
Gateway und einen Uplink mit gueltigem MIC. Der Nachweis dafuer ist die
Kontrolle nach dem Rollout (RUNBOOK Paragraph 10bl): alle Geraete auf
``tx_power_index 0`` nach einer halben Stunde, und der Vergleich der
Verlustspalte nach 48 Stunden.

**Der Wachposten fuer die Zahl stand bis zum 30.11.2026 in
``test_adr_plugins.py``** -- dort, weil die Reserve die Alternative zu
einem zweiten ADR-Plugin war. Mit dieser Datei hat sie ihren eigenen
Platz; zwei Dateien, die dieselbe Zeile zusichern, waeren zwei
Wahrheiten (Paragraph 5.53).
"""

from __future__ import annotations

import pathlib
import re

import pytest
from conftest import (
    KONFIG,
    baue_konfiguration,
    starte_chirpstack,
)

#: Die Zielreserve. Bis 16.11.2026 stand sie auf 10, danach auf 20.
ZIEL_RESERVE = 30.0

#: Die Demodulations-Schwelle von DR2 (SF10) in dB. Hardware, aus
#: ``config::get_required_snr_for_sf``. DR2 ist die Datenrate, auf der
#: seit dem 28.11.2026 **alle** Geraete stehen (``max_dr = 2``), und
#: deshalb ist sie die einzige, auf die es hier ankommt.
SCHWELLE_DR2 = -15.0

#: Drei dB je Schritt: ``n_step = (snr_margin / 3.0) as isize``.
SCHRITT_DB = 3.0

#: Die noetige Reserve des schlechtesten Geraets, aus der Messung vom
#: 30.11.2026. Die Abfrage gibt je Geraet ``floor(snr_max + 12) + 1``
#: aus; der groesste Wert war **27** (088, 090, 064, 065).
RESERVE_NOETIG_MAX = 27.0

#: Daraus folgt das hoechste gemessene ``snr_max``: ``floor(x + 12) = 26``
#: heisst ``x`` zwischen +14 und +15 dB. Gerechnet wird mit dem
#: schlechtesten Fall dieses Fensters -- wer mit +14,0 rechnet, rechnet
#: sich die Reserve um einen Schritt zu gross.
SNR_MAX_GEMESSEN = 14.9


def _n_step(snr_max: float, reserve: float, schwelle: float = SCHWELLE_DR2) -> int:
    """Die Schrittzahl des Standard-Algorithmus, Zeile fuer Zeile.

    ``snr_margin = snr_max - required_snr_for_dr - installation_margin``,
    dann ``(snr_margin / 3.0) as isize``. Rust schneidet gegen Null ab,
    Python ``int()`` ebenso -- bei negativen Werten ist das **nicht**
    dasselbe wie abrunden, und genau darauf kommt es an: ein Rest von
    -2,9 dB ist noch kein Schritt nach oben.
    """
    return int((snr_max - schwelle - reserve) / SCHRITT_DB)


def _region_text() -> str:
    return (KONFIG / "region_eu868.toml").read_text(encoding="utf-8")


def _reserve_zeilen() -> list[str]:
    return [
        z.strip()
        for z in _region_text().splitlines()
        if z.strip().startswith("installation_margin")
    ]


def _reserve_aus_der_datei() -> float:
    zeilen = _reserve_zeilen()
    assert len(zeilen) == 1, f"erwartet genau eine Zeile mit der Reserve, gefunden: {zeilen}"
    return float(zeilen[0].split("=")[1])


# ---------------------------------------------------------------- Stufe 1


def test_die_reserve_steht_auf_dreissig() -> None:
    """**Der Wachposten fuer die Entscheidung vom 30.11.2026.**

    Ein Rueckfall auf 20 waere ohne diesen Test nicht zu bemerken:
    nichts bricht, nichts meldet. ADR nimmt die Leistung dann wieder
    weg, eine Stufe je Entscheidung, und der Verlust der vorher guten
    Geraete steht erst im naechsten ``funkqualitaet``-Lauf.

    **Die Zahl steht in der Region und nicht im Geraeteprofil**, weil
    ChirpStack sie nur dort kennt (``config.rs``, ``RegionNetwork``). Je
    Geraet ist sie nicht einstellbar; wer das braucht, braucht ein
    ADR-Plugin.
    """
    zeilen = _reserve_zeilen()
    assert zeilen == [f"installation_margin = {ZIEL_RESERVE}"], (
        f"erwartet genau eine Zeile 'installation_margin = {ZIEL_RESERVE}', gefunden: {zeilen}"
    )


def test_kein_geraet_gibt_bei_dr2_noch_leistung_ab() -> None:
    """**Die Bedingung, um die es geht** -- und sie ist eine Ungleichung.

    Bei ``dr == max_dr`` ist jeder positive Schritt eine Absenkung der
    Sendeleistung. Dass **keines** der Geraete einen hat, heisst

        snr_max + 15 - installation_margin < 3

    also ``installation_margin > snr_max + 12``. Geprueft wird das am
    hoechsten gemessenen ``snr_max`` des Hauses: faellt dieser Test nach
    einer Aenderung der Reserve, gibt mindestens ein Geraet wieder
    Leistung ab -- und der Preis dafuer stand am 28.11.2026 bei 15 %
    Verlust an 091.

    **Gerechnet wird mit dem Maximum, nicht mit dem Median.** ADR liest
    ``get_max_snr`` -- den hoechsten Wert der letzten 20 Meldungen. Eine
    Rechnung am Median setzte die Reserve zu klein an.
    """
    reserve = _reserve_aus_der_datei()
    assert _n_step(SNR_MAX_GEMESSEN, reserve) <= 0, (
        f"bei snr_max = {SNR_MAX_GEMESSEN} dB und Reserve {reserve} ergibt der "
        f"Algorithmus {_n_step(SNR_MAX_GEMESSEN, reserve)} positive Schritte -- "
        "jeder davon nimmt zwei dB Sendeleistung weg"
    )
    assert reserve > RESERVE_NOETIG_MAX, (
        f"die Messung vom 30.11.2026 verlangt mehr als {RESERVE_NOETIG_MAX} -- "
        f"{reserve} liegt nicht darueber"
    )


def test_eine_kleinere_reserve_haette_weiter_gedaempft() -> None:
    """**Warum 30 und nicht 25** -- nachrechenbar, nicht gewaehlt.

    25 deckt ``snr_max`` bis unter +13 dB. Das hoechste gemessene liegt
    bei +14,x dB, also haetten die vier staerksten Geraete weiter
    gedaempft -- und genau die sind es, die am 28.11. von 0 auf 11 bis
    15 % Verlust gesprungen sind.

    Dieser Test ist die Gegenprobe zum vorigen: ohne ihn waere auch eine
    Reserve von 60 „richtig", und die Begruendung im Kommentar waere
    beliebig.
    """
    assert _n_step(SNR_MAX_GEMESSEN, 25.0) > 0, (
        "wenn 25 keine Daempfung mehr erzeugt, ist die Begruendung fuer 30 hinfaellig "
        "und der Kommentar in der Regionsdatei gehoert neu geschrieben"
    )
    assert _n_step(SNR_MAX_GEMESSEN, 20.0) > 0, (
        "mit der alten Reserve 20 muss die Rechnung eine Absenkung ergeben -- "
        "sonst erklaert sie den Befund vom 30.11.2026 nicht"
    )
    assert _n_step(SNR_MAX_GEMESSEN, RESERVE_NOETIG_MAX) <= 0, (
        f"{RESERVE_NOETIG_MAX} ist der kleinste Wert, der reicht -- stimmt das nicht, "
        "ist die Spalte 'reserve_noetig' der Messung falsch abgeleitet"
    )


def test_die_reserve_laesst_luft_nach_oben() -> None:
    """**Wie viel Spielraum 30 hat, in dB** -- die Zahl im Kommentar.

    Steigt das beste SNR eines Geraets ueber +18 dB, faengt es wieder an
    Leistung abzugeben. Das ist kein Mangel, sondern die Grenze, bis zu
    der die Zahl traegt: zwischen dem hoechsten gemessenen Wert (+14,x)
    und dieser Grenze liegt ein Schritt Luft.

    Faellt dieser Test, weil jemand die Reserve erhoeht hat, gehoert die
    Angabe „bis unter +18 dB" im Kommentar nachgezogen -- sonst steht
    dort eine Zahl, die niemand nachgerechnet hat (Paragraph 5.68).
    """
    reserve = _reserve_aus_der_datei()
    assert _n_step(17.9, reserve) <= 0, (
        f"die Reserve {reserve} traegt nicht bis +17,9 dB -- der Kommentar nennt +18"
    )
    assert _n_step(18.0, reserve) > 0, (
        f"die Reserve {reserve} traegt weiter als bis +18 dB -- dann ist die Angabe "
        "im Kommentar zu klein und gehoert nachgezogen"
    )


def test_die_rechnung_im_kommentar_stimmt() -> None:
    """**Die Begruendung steht an der Zahl, nicht nur im Statuseintrag.**

    Wer in einem Jahr die Reserve anfasst, liest die Datei und nicht den
    Statuseintrag vom 30.11.2026. Eine Rechnung im Kommentar, die
    niemand nachrechnet, ist eine Behauptung an genau der Stelle, an der
    spaeter eine Entscheidung darauf gestuetzt wird (Paragraph 5.68).
    """
    region = _region_text()
    for marke in (
        "installation_margin > snr_max + 12",
        f"**{RESERVE_NOETIG_MAX:.0f}**",
        "+18 dB",
        "tx_power_index 7",
    ):
        assert marke in region, f"der Kommentar nennt {marke!r} nicht"


# ---------------------------------------------------------------- Stufe 2

#: Ein Wert, den ChirpStack nicht als Zahl lesen kann.
UNLESBAR = 'installation_margin = "dreissig"'


def _mit_ersetzter_reserve(ersatz: str) -> str:
    region = _region_text()
    kaputt, ersetzt = re.subn(
        rf"^    installation_margin = {ZIEL_RESERVE}$", f"    {ersatz}", region, flags=re.MULTILINE
    )
    assert ersetzt == 1, (
        f"erwartet genau eine Zeile 'installation_margin = {ZIEL_RESERVE}' zum Umbiegen, "
        f"gefunden: {ersetzt} -- ohne sie prueft die Probe nichts"
    )
    return kaputt


@pytest.mark.slow
def test_die_reserve_laedt_in_der_echten_engine(
    funk_backend: dict[str, str], tmp_path: pathlib.Path
) -> None:
    """**Die Bedingung, ohne die diese Aenderung nicht ausgerollt wird.**

    Kein Nachbau: ``chirpstack/chirpstack:4`` aus der
    Produktions-Compose, unsere ``chirpstack.toml``, unsere
    ``region_eu868.toml``. Zwei Zusicherungen -- die Regionsdatei wurde
    gelesen, und der Dienst **laeuft danach weiter**. Ein
    Konfigurationsfehler beendet ChirpStack mit Exit 1, und am Server
    heisst das eine Neustart-Schleife: am 15.11.2026 sieben Minuten, in
    denen die Anlage nichts verarbeitet hat.

    MQTT-Fehler im Protokoll sind **erwartet** und kein Mangel: der Test
    gibt keinen Broker, und ChirpStack laeuft ohne ihn weiter.
    """
    konfig = tmp_path / "cfg"
    baue_konfiguration(konfig, funk_backend)
    protokoll, status, code = starte_chirpstack(funk_backend, konfig)

    assert "Setting up regions" in protokoll, (
        f"ChirpStack ist nicht bis zu den Regionen gekommen.\nProtokoll:\n{protokoll[-2000:]}"
    )
    assert status == "running", (
        f"ChirpStack ist beendet (Status {status}, Exit {code}) -- am Server waere das "
        f"eine Neustart-Schleife.\nProtokoll:\n{protokoll[-2000:]}"
    )


@pytest.mark.slow
def test_ein_unlesbarer_wert_bricht_den_start_ab(
    funk_backend: dict[str, str], tmp_path: pathlib.Path
) -> None:
    """**Die Probe, die „die Reserve wird geladen" beweisbar macht.**

    Dass der Dienst mit unserer Konfiguration laeuft, zeigt noch nicht,
    dass er *diese Zeile* liest -- ``RegionNetwork`` traegt
    ``#[serde(default)]``, ein verschriebener Name waere stillschweigend
    wirkungslos und die Reserve stillschweigend **0**. Hier wird der
    **Wert** unlesbar gemacht: liest ChirpStack
    ``regions.network.installation_margin``, kann es ``"dreissig"`` nicht
    als Zahl deuten und bricht ab.

    **Und die Probe faengt den Tippfehler mit.** Stuende der Schluessel
    falsch in unserer Datei, traefe die Ersetzung den falschen Namen, der
    Dienst startete -- und dieser Test wuerde rot.
    """
    konfig = tmp_path / "cfg-unlesbar"
    baue_konfiguration(konfig, funk_backend, region_text=_mit_ersetzter_reserve(UNLESBAR))
    uebergeben = (konfig / "region_eu868.toml").read_text(encoding="utf-8")
    assert UNLESBAR in uebergeben, (
        f"die Zeile {UNLESBAR!r} steht nicht in der Datei, die der Behaelter bekommt -- "
        "die Uebersteuerung kommt nicht an, und die Probe prueft die gute Fassung"
    )

    protokoll, status, code = starte_chirpstack(funk_backend, konfig)

    assert status == "exited" and code == 1, (
        "ChirpStack hat einen unlesbaren installation_margin-Wert hingenommen -- dann "
        f"liest es den Schluessel nicht, und die Reserve waere wirkungslos. "
        f"Status {status}, Exit {code}.\nProtokoll:\n{protokoll[-2000:]}"
    )
    assert "installation_margin" in protokoll, (
        "der Abbruch nennt installation_margin nicht -- dann ist es ein anderer Fehler "
        f"als der erwartete.\nProtokoll:\n{protokoll[-2000:]}"
    )

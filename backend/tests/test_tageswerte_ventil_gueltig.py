r"""Die Bedingung steht zweimal — dieser Test haelt sie zusammen.

``services/ventilwerte.py`` entscheidet zur Laufzeit, welcher Ventilwert
gilt; Migration ``0049`` entscheidet dasselbe beim Aufbau des
Tagesaggregats. Beide Fassungen sind ausgeschrieben, und zwar mit Absicht
(der Kopf der Migration sagt warum: ein Import wuerde eine historische
Migration mit dem heutigen Dienst-Modul mitwandern lassen).

Der Preis dafuer ist genau die Gefahr, die Paragraph 5.53 beschreibt: zwei
Quellen fuer dieselbe Aussage, die auseinanderlaufen koennen. Dieser Test
ist die Klammer. Laeuft jemand die drei Bedingungen im Dienst-Modul
nach, ohne das Aggregat anzufassen, faellt es hier auf — und nicht erst
daran, dass der Heizbedarf-Index andere Zahlen zeigt als die Ventil-Liste
daneben.

Was der Test **nicht** kann: pruefen, ob die Bedingung richtig ist. Er
prueft, ob die beiden Stellen dasselbe sagen.
"""

from __future__ import annotations

import re

# Die Migration wird als Datei **gelesen** und nicht importiert:
# ``alembic`` haengt die ``versions``-Dateien zur Laufzeit in einen eigenen
# Namensraum, und ein ``import`` von dort ist in der Suite nicht
# verlaesslich.
from pathlib import Path

from heizung.services.ventilwerte import ventilwert_gueltig

_MIGRATION = (
    Path(__file__).resolve().parents[1]
    / "alembic"
    / "versions"
    / "0049_tageswerte_ventil_gueltig.py"
)


def _gueltig_aus_migration() -> str:
    """Den Wert von ``GUELTIG`` aus der Migrationsdatei lesen."""
    quelltext = _MIGRATION.read_text(encoding="utf-8")
    treffer = re.search(r"^GUELTIG = \(\n(.*?)^\)$", quelltext, re.M | re.S)
    assert treffer is not None, "GUELTIG nicht gefunden — wurde die Konstante umbenannt?"
    # Die Zeichenketten-Teile zusammensetzen, wie Python es taete.
    teile = re.findall(r'"([^"]*)"', treffer.group(1))
    assert teile, "GUELTIG ist leer"
    return "".join(teile)


def test_migration_und_dienst_sagen_dasselbe() -> None:
    """Wort fuer Wort dieselbe Bedingung, ohne Alias."""
    assert _gueltig_aus_migration() == ventilwert_gueltig()


def test_alle_drei_bedingungen_stehen_drin() -> None:
    """Falls jemand eine streicht, statt sie zu aendern.

    Der Test oben faende das nicht: streicht jemand dieselbe Bedingung an
    **beiden** Stellen, sind sie weiter gleich. Diese Zusicherung nennt
    die drei deshalb einzeln.
    """
    bedingung = ventilwert_gueltig()
    assert "attached_backplate IS DISTINCT FROM false" in bedingung
    assert "motor_range IS DISTINCT FROM 0" in bedingung
    assert "low_motor_consumption IS NOT TRUE" in bedingung


def test_null_ist_kein_befund() -> None:
    """Die teuerste Zeile des Moduls, als Zusicherung.

    ``!=`` statt ``IS DISTINCT FROM`` haette in SQL ``NULL`` ergeben und
    damit jede Zeile ohne ``motor_range`` verworfen — den gesamten Bestand
    vor dem 15.12.2026. Der Schaden waere lautlos gewesen: die Analyse
    haette einfach weniger Daten gezeigt.
    """
    bedingung = ventilwert_gueltig()
    assert "!=" not in bedingung, "``!=`` behandelt NULL als ungueltig"
    assert "<>" not in bedingung, "``<>`` ebenso"
    # ``NOT attached_backplate`` waere derselbe Fehler in der Boolean-Form.
    assert "NOT attached_backplate" not in bedingung
    assert "NOT low_motor_consumption" not in bedingung


def test_alias_wird_vorangestellt() -> None:
    """Mit Alias traegt jede der drei Spalten den Praefix, nicht nur die erste."""
    mit = ventilwert_gueltig("sr")
    assert mit.count("sr.") == 3, mit
    assert "sr.attached_backplate" in mit
    assert "sr.motor_range" in mit
    assert "sr.low_motor_consumption" in mit

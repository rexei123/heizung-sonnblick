"""Die Byte-Rechnung des Motor-Backfills, gegen die Zahlen des Codecs.

``scripts/backfill_motorwerte.py`` rechnet dieselbe Formel wie
``infra/chirpstack/codecs/mclimate-vicki.js``. Zwei Rechnungen fuer
dieselbe Aussage sind eine Doppelung -- sie ist hier unvermeidlich (die
eine laeuft in ChirpStack, die andere ueber Altbestand in unserer
Datenbank) und deshalb **gepinnt**: dieselben Byte-Folgen wie in
``test-mclimate-vicki.js``, dieselben erwarteten Zahlen.

**Warum das der richtige Test ist und nicht ein selbst ausgedachter.**
Eine eigene Byte-Folge haette geprueft, ob die Rechnung mit sich selbst
uebereinstimmt. Diese hier prueft, ob sie mit der **anderen** Rechnung
uebereinstimmt -- und nur das ist die Frage. Laeuft der Codec einmal
auseinander, faellt es hier auf und nicht erst an einer Zahl in der
Oberflaeche, die plausibel aussieht.

Keine Datenbank: die Rechnung ist eine reine Funktion, und der Lesepfad
drumherum ist in ``test_backfill_motorwerte_db``-Form nicht noetig --
``WHERE motor_range IS NULL`` ist SQL, das die Suite an anderer Stelle
schon faehrt.
"""

from __future__ import annotations

import base64

import pytest

from heizung.scripts.backfill_motorwerte import (
    MIN_BYTES,
    _entschluesseln,
    motorwerte_aus_bytes,
)

# Die Byte-Folgen stammen 1:1 aus ``test-mclimate-vicki.js``. Die
# Kommentare nennen, welcher Test dort sie faehrt -- wer eine aendert,
# aendert sie dort mit.
PERIODISCH_V1 = bytes([0x01, 21, 142, 64, 0x10, 0xA0, 0x14, 0xA1, 0x00])  # Test 1
PERIODISCH_V2 = bytes([0x81, 22, 138, 80, 0x10, 0xA0, 0x14, 0xB2, 0x00])  # Test 2
CLAMP_FALL = bytes([0x01, 21, 130, 64, 0xC0, 0xAA, 0x70, 0xA0, 0x00])  # Test 3
NORMALFALL = bytes([0x01, 21, 130, 64, 100, 200, 0x00, 0xA0, 0x00])  # Test 4
SETPOINT_ANTWORT = bytes([0x52, 0x00, 0xD7])  # Test 5

# **Keine Byte-Folge aus dem Codec-Test, und mit Grund.** Alle
# Antwort-Frames dort sind kuerzer als acht Bytes; mit ihnen allein
# greift die Laengenpruefung, und die Pruefung des **Befehls-Bytes**
# bliebe ungeprueft. Eine Mutationsprobe am 15.12.2026 hat genau das
# gezeigt: das Befehls-Byte aus der Bedingung zu entfernen liess alle
# sechzehn Tests gruen.
#
# Diese Folge ist deshalb konstruiert: ein periodischer Frame, bei dem
# **nur** das erste Byte auf eine Antwort geaendert ist. Damit ist das
# Befehls-Byte der einzige Unterschied, und der Test kann nichts anderes
# mehr pruefen als ihn.
ANTWORT_IN_VOLLER_LAENGE = bytes([0x52]) + PERIODISCH_V1[1:]


def test_normalfall_wie_im_codec() -> None:
    """Test 4 des Codecs: ``motorPosition=100``, ``motorRange=200``.

    Der Codec rechnet daraus 50 % Oeffnung. Hier stehen die beiden
    Rohwerte, aus denen er das rechnet -- wenn die stimmen, stimmt auch
    seine Ableitung.
    """
    werte = motorwerte_aus_bytes(NORMALFALL)
    assert werte is not None
    assert werte.position == 100
    assert werte.range_ == 200


def test_der_clamp_fall_aus_aufgabe_86() -> None:
    """Test 3 des Codecs: Stellung groesser als Bereich.

    1984 zu 170 -- der Vicki sendet das manchmal. Der Codec klemmt die
    **Oeffnung** daraufhin auf 0; die Rohwerte bleiben, was sie sind, und
    genau die speichert der Backfill. Das ist Absicht: eine geklemmte
    Ableitung verdeckt, dass das Geraet Unsinn meldet, die Rohwerte nicht.

    Die Rechnung mit dem geteilten Byte 6 ist hier interessant -- obere
    Haelfte Stellung, untere Haelfte Bereich.
    """
    werte = motorwerte_aus_bytes(CLAMP_FALL)
    assert werte is not None
    assert werte.position == 1984, "(0x07 << 8) | 0xc0"
    assert werte.range_ == 170, "(0x00 << 8) | 0xaa"


@pytest.mark.parametrize(
    ("frame", "leerlauf"),
    [
        # byte7 = 0xa1 -> 0b1010_0001: Bit 1 (0x02) nicht gesetzt.
        (PERIODISCH_V1, False),
        # byte7 = 0xb2 -> 0b1011_0010: Bit 1 gesetzt.
        (PERIODISCH_V2, True),
    ],
)
def test_das_lastbit_sitzt_an_der_richtigen_stelle(frame: bytes, leerlauf: bool) -> None:
    """``lowMotorConsumption = bytes[7] & 0x02``.

    Die beiden Frames des Codecs unterscheiden sich an Byte 7 um genau
    dieses Bit -- ein Glueckstreffer der Bestandstests, und der beste
    verfuegbare Beleg: ohne ihn muesste der Test sich die Bytes selbst
    ausdenken (siehe Modul-Docstring).

    ``0x01`` waere ``brokenSensor``, ``0x04`` ``highMotorConsumption``,
    ``0x08`` ``openWindow``. Ein Griff daneben traefe also ein anderes,
    ebenfalls plausibles Merkmal -- deshalb steht hier beides, gesetzt und
    nicht gesetzt.
    """
    werte = motorwerte_aus_bytes(frame)
    assert werte is not None
    assert werte.leerlauf is leerlauf


def test_eine_kurze_befehlsantwort_traegt_keine_motorwerte() -> None:
    """Test 5 des Codecs: eine Antwort auf ``0x51``, drei Bytes lang.

    Abgewiesen wird sie hier schon an der Laenge -- was der naechste Test
    erklaert.
    """
    assert motorwerte_aus_bytes(SETPOINT_ANTWORT) is None


def test_eine_lange_befehlsantwort_wird_am_befehls_byte_abgewiesen() -> None:
    """**Der wichtigste Test dieser Datei**, und er fehlte beinahe.

    An den Stellen 4 bis 7 einer Antwort stehen andere Daten; eine
    Rechnung darauf gaebe keine Fehlermeldung, sondern eine Zahl, die
    aussieht wie eine Motorstellung -- und die dann 24 Stunden lang in
    einer Regel mitzaehlt.

    Die Byte-Folge ist ein periodischer Frame mit getauschtem erstem Byte
    (siehe ``ANTWORT_IN_VOLLER_LAENGE``). Die Laenge stimmt also, und
    abgewiesen werden kann sie nur am Befehls-Byte (Paragraph 5.21: das
    Byte entscheidet, nicht der fPort).

    **Zur Entstehung:** die erste Fassung dieser Datei hatte nur den Test
    darueber. Eine Mutationsprobe, die das Befehls-Byte aus der Bedingung
    entfernte, blieb gruen -- sechzehn Tests, keiner hat es gemerkt. Das
    ist Paragraph 5.55 in Reinform, und dieser Test ist die Antwort
    darauf.
    """
    # Gegenprobe zuerst: mit dem richtigen ersten Byte rechnet dieselbe
    # Folge sehr wohl. Ohne sie koennte die Funktion alles abweisen.
    assert motorwerte_aus_bytes(PERIODISCH_V1) is not None
    assert motorwerte_aus_bytes(ANTWORT_IN_VOLLER_LAENGE) is None


@pytest.mark.parametrize("laenge", list(range(MIN_BYTES)))
def test_zu_kurze_frames_werden_uebersprungen(laenge: int) -> None:
    """Jede Laenge unter acht Bytes, nicht nur eine.

    Ein Frame mit sieben Bytes haette bei ``roh[7]`` einen
    ``IndexError`` ausgeloest -- mitten in einem Lauf ueber
    hunderttausend Zeilen, nach dem ersten Stapel, also mit halb
    geschriebenem Ergebnis. Die Laengenpruefung ist deshalb keine
    Hoeflichkeit.
    """
    assert motorwerte_aus_bytes(PERIODISCH_V1[:laenge]) is None


def test_ein_vollstaendiger_frame_reicht_genau() -> None:
    """Die Gegenprobe zur Laengenpruefung: acht Bytes genuegen.

    Ohne sie koennte ``MIN_BYTES`` beliebig hoch stehen und alle Tests
    oben waeren gruen -- sie pruefen ja nur, dass zu kurze Frames
    abgewiesen werden (Paragraph 5.55).
    """
    assert motorwerte_aus_bytes(PERIODISCH_V1[:MIN_BYTES]) is not None


def test_base64_wird_gelesen_und_unlesbares_uebersprungen() -> None:
    """``raw_payload`` liegt als base64 in der Datenbank.

    Unlesbares bricht den Lauf **nicht** ab: eine kaputte Zeile aus der
    Vergangenheit ist eine Zeile weniger im Fenster, kein Anlass, die
    restlichen hunderttausend liegen zu lassen.
    """
    assert _entschluesseln(base64.b64encode(NORMALFALL).decode()) == NORMALFALL
    assert _entschluesseln(None) is None
    assert _entschluesseln("") is None
    assert _entschluesseln("kein base64 !!") is None


def test_die_kette_vom_payload_bis_zu_den_werten() -> None:
    """Beides zusammen, so wie der Lauf es tut.

    Die beiden Funktionen einzeln zu pruefen laesst offen, ob sie
    zusammenpassen -- etwa, ob jemand ``validate=True`` gegen eine
    Kodierung mit Zeilenumbruechen setzt.
    """
    roh = _entschluesseln(base64.b64encode(NORMALFALL).decode())
    assert roh is not None
    werte = motorwerte_aus_bytes(roh)
    assert werte is not None
    assert (werte.position, werte.range_) == (100, 200)

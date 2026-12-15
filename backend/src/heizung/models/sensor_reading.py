"""Zeitreihen-Messwerte von LoRaWAN-Geräten.

In der Migration wird die Tabelle zur TimescaleDB-Hypertable über
``time`` konvertiert. Dafür muss die Zeit-Spalte Teil des Primärschlüssels
sein.

Keine ``updated_at``/``created_at`` — Readings sind unveränderlich.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
)
from sqlalchemy.orm import Mapped, mapped_column

from heizung.db import Base


class SensorReading(Base):
    __tablename__ = "sensor_reading"

    # Composite PK (time, device_id): Timescale-Anforderung + natürlicher
    # Zugriffspfad.
    time: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), primary_key=True, nullable=False
    )
    device_id: Mapped[int] = mapped_column(
        ForeignKey("device.id", ondelete="CASCADE"),
        primary_key=True,
        nullable=False,
    )

    # LoRaWAN Frame Counter — fuer idempotenten MQTT-Replay-Schutz
    # (UNIQUE auf (time, device_id, fcnt) plus ON CONFLICT DO NOTHING im Subscriber).
    # Nullable, weil Bestandsdaten aus Sprint 0/2 keinen fcnt hatten.
    fcnt: Mapped[int | None] = mapped_column(Integer)

    temperature: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    setpoint: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    valve_position: Mapped[int | None] = mapped_column(SmallInteger)  # 0..100 %
    battery_percent: Mapped[int | None] = mapped_column(SmallInteger)

    # Sprint 20 (AE-72): Geraete-Spannung aus dem Codec-Feld
    # ``battery_voltage`` (mclimate-vicki.js:142), Raster 0.1 V. Seit
    # Migration 0024 die Quelle der drei Batterie-Stufen — ``battery_percent``
    # bleibt als Rueckfallpfad bestehen, hat aber keinen Konsumenten mehr.
    #
    # NULL = kein Spannungswert fuer diese Zeile (Bestandsdaten vor 0024,
    # Frame ohne das Feld), NICHT 0.0 V. Die Bewertung zaehlt NULL nicht mit.
    #
    # Decimal, nicht Float: der Schwellen-Vergleich laeuft exakt auf dem
    # 0.1-V-Raster, und 2.9 hat in IEEE-754 keine exakte Darstellung.
    battery_voltage: Mapped[Decimal | None] = mapped_column(Numeric(3, 1))

    #: Die Datenrate des Uplinks (EU868: 0 bis 5 im Betrieb dieser
    #: Anlage). Sie steht im **Ereignis**, nicht in der Nutzlast —
    #: ``integration.proto`` von ChirpStack v4 fuehrt sie als
    #: ``uint32 dr = 6;``. Niedrig heisst langsam, weitreichend und
    #: robust; hoch heisst schnell, kurz und empfindlich.
    #:
    #: ``None`` fuer Zeilen von vor dem 01.12.2026 und fuer Ereignisse
    #: ohne ``rxInfo``. **Nicht 0**: DR0 ist ein gueltiger Wert
    #: (Migration 0044).
    dr: Mapped[int | None] = mapped_column(SmallInteger)

    rssi_dbm: Mapped[int | None] = mapped_column(SmallInteger)
    snr_db: Mapped[Decimal | None] = mapped_column(Numeric(4, 1))

    # Sprint 9.10: Vicki-Codec-Feld ``openWindow`` aus Periodic-Reports.
    # NULL = Feld nicht im Payload vorhanden (alter Codec / Recovery-Daten),
    # NICHT identisch mit False. Layer 4 behandelt NULL + False gleich.
    open_window: Mapped[bool | None] = mapped_column(Boolean)

    # Sprint 9.11x: Vicki-Codec-Feld ``attachedBackplate`` (FW >= 4.1).
    # True = Vicki an Wandhalterung angeflanscht, False = demontiert.
    # NULL = Feld nicht im Payload vorhanden (alter Codec). Layer 4
    # Detached-Trigger fordert AND-Semantik ueber alle Devices der Zone:
    # NULL zaehlt als "unklar" (Device blockt den Trigger), False alleine
    # reicht nicht — beide letzten frischen Frames muessen False sein.
    attached_backplate: Mapped[bool | None] = mapped_column(Boolean)

    # 15.12.2026: die drei Motorwerte, die der Codec seit Sprint 6.8
    # liefert und die bis Migration 0048 **verworfen** wurden.
    #
    # Der Anlass: seit PR #469 (11.12.2026) regeln die Motoren wieder, und
    # dabei loesen sich Vickis von der Rueckplatte — der Motor drueckt sie
    # beim Schliessen ab. Zehn Geraete betroffen, die Oberflaeche zeigte
    # eines. Was gefehlt hat, waren genau diese Zahlen.
    #
    # ``motor_position``: wo der Motor steht. **0 heisst ganz offen** —
    # die Zaehlrichtung ist invers, ``valve_openness`` rechnet
    # ``1 - position/range``.
    motor_position: Mapped[int | None] = mapped_column(SmallInteger)

    # ``motor_range``: wie weit der Motor fahren kann, aus der Einmessung.
    # **0 heisst nicht eingemessen**, und dann ist ``valve_position`` eine
    # Zahl ohne Bedeutung: der Codec setzt sie in diesem Fall auf 0, was
    # wie "ganz zu" aussieht und keines ist.
    #
    # NULL ist etwas anderes als 0. NULL heisst "nicht gemeldet" (alter
    # Codec, Antwort-Frame, Zeile vor Migration 0048); 0 ist ein Befund.
    # Der Unterschied traegt die Regel "nicht eingemessen".
    motor_range: Mapped[int | None] = mapped_column(SmallInteger)

    # ``low_motor_consumption``: Bit 1 des Low-Nibbles von Byte 7
    # (``mclimate-vicki.js``). Der Motor zieht zu wenig Strom, faehrt also
    # ins Leere — kein Ventilstift unter dem Stoessel, keine Rueckplatte,
    # oder beides. Das ist der Befund, den die drei Geraete 015, 017 und
    # 065 am 15.12.2026 in fast jeder Meldung tragen.
    #
    # NULL = Feld nicht im Payload, NICHT identisch mit False. Nur True
    # ist ein Befund.
    low_motor_consumption: Mapped[bool | None] = mapped_column(Boolean)

    # Sprint 19 (PR B): Vicki-Codec-Feld ``brokenSensor`` — Bit 0 des
    # Low-Nibbles von Byte 7 (mclimate-vicki.js:161). Der Codec liefert es
    # seit je her, persistiert wurde es bis Migration 0023 nicht.
    #
    # Der Eingangstest urteilt ueber die Ventilstellung, und die Vicki regelt
    # gegen ihren internen Temperatursensor. Meldet der einen Defekt, ist die
    # Aussage ueber das Ventil wertlos — das Geraet regelt gegen einen
    # Messwert, dem es selbst nicht traut.
    #
    # NULL = Feld nicht im Payload (alter Codec), NICHT identisch mit False.
    # Nur True ist ein Defekt-Befund.
    broken_sensor: Mapped[bool | None] = mapped_column(Boolean)

    # Sprint 20f (T7, Migration 0025): Vicki ``calibrationFailed``
    # (``status8 & 0x40``). Der Codec setzt das Bit seit Sprint 6.8 und es
    # wurde bis hierher bei jedem Frame verworfen.
    #
    # Warum es zaehlt: ein Geraet mit fehlgeschlagener Kalibrierung fuehrt
    # das Ventil nicht richtig. Der Eingangstest urteilt ueber die
    # Ventilstellung und faellt es durch, ohne den Grund nennen zu koennen —
    # mit dem Bit heisst derselbe Befund "Kalibrierung fehlgeschlagen" und
    # ist ein Handgriff am Geraet (Cmd 0x03) statt einer Fehlersuche.
    # Erster belegter Fall: Geraet 026 am 05.10.2026 (``status8 = 0x70``).
    #
    # NULL = Feld nicht im Payload, NICHT identisch mit False. Nur True ist
    # ein Befund — dieselbe Drei-Zustands-Regel wie bei ``open_window``,
    # ``attached_backplate`` und ``broken_sensor``.
    calibration_failed: Mapped[bool | None] = mapped_column(Boolean)

    # Sprint 24 (Paket E, Migration 0030): Vicki ``childLock``
    # (``status8 & 0x80``). Derselbe Fall wie ``calibration_failed`` vor
    # Sprint 20f: der Codec setzt das Bit seit Sprint 6.8
    # (``mclimate-vicki.js:177``) und es wurde bis hierher bei jedem
    # Frame verworfen.
    #
    # Warum es jetzt zaehlt: S7 verlangt, dass die Kindersicherung an
    # einem Fuehler-Geraet bei der Provisionierung gesetzt **und
    # verifiziert** wird. Ohne persistierten Wert ist die Verifikation
    # nicht moeglich — man koennte den Befehl senden und nie erfahren, ob
    # er angekommen ist. Eine Zusicherung, die man nicht nachsehen kann,
    # ist keine.
    #
    # Die Hersteller-Doku nennt das Bit ausdruecklich als Quelle: „A 0x80
    # flag in the keep-alive means the rotary encoder is disabled".
    #
    # NULL = Feld nicht im Payload, NICHT identisch mit False. Anders als
    # bei ``open_window`` ist hier **False** der Befund (Rad offen, obwohl
    # es gesperrt sein sollte) und True der gewuenschte Zustand — die
    # Drei-Zustands-Regel gilt trotzdem: NULL heisst „diese Zeile sagt
    # nichts darueber".
    child_lock: Mapped[bool | None] = mapped_column(Boolean)

    # Sprint 23 T1: die Grenzen, in denen das **Drehrad** verstellen darf
    # — aus der Antwort auf ``0x15``, in ganzen Grad Celsius. Werk ist
    # 5/30.
    #
    # Das ist die Antwort auf „was steht am Geraet". Was **wir** gesendet
    # haben, steht in ``control_command`` und ist eine Absicht; eine
    # Anzeige, die das Gesendete zeigt, waere eine Zusicherung ohne
    # Deckung — genau die, die wir vor Sprint 20f fuer den Sollwert
    # hatten.
    #
    # NULL = diese Zeile fuehrt das Feld nicht (ein Keepalive ohne
    # ``0x15``-Antwort sagt ueber die Grenzen nichts). Gelesen wird
    # deshalb die juengste Zeile, **die sie fuehrt** — dieselbe
    # Drei-Zustands-Regel wie oben.
    temp_range_min: Mapped[int | None] = mapped_column(SmallInteger)
    temp_range_max: Mapped[int | None] = mapped_column(SmallInteger)

    # Der Stand der **Fenstererkennung im Geraet** — aus der Antwort auf
    # ``0x46`` (Migration 0038).
    #
    # **Nicht zu verwechseln mit ``open_window`` oben.** Die beiden
    # beantworten verschiedene Fragen:
    #
    #   open_window          -> „ist jetzt ein Fenster offen?" (Zustand)
    #   ow_detection_enabled -> „ist die Erkennung eingeschaltet?" (Konfig)
    #
    # Ein Geraet mit ausgeschalteter Erkennung meldet ``open_window =
    # False`` **immer**, ohne je gemessen zu haben. Wer die Spalten
    # verwechselt, liest aus lauter ``False`` den Befund „es wurde nie
    # gelueftet" statt „die Erkennung war aus" — die Verwechslung, die am
    # 05.11.2026 offenstand.
    #
    # NULL = diese Zeile fuehrt das Feld nicht. Gelesen wird die juengste
    # Zeile, **die es fuehrt**; deren ``time`` ist der
    # Bestaetigungszeitpunkt. Dieselbe Drei-Zustands-Regel wie oben.
    ow_detection_enabled: Mapped[bool | None] = mapped_column(Boolean)
    ow_detection_duration_min: Mapped[int | None] = mapped_column(SmallInteger)
    ow_detection_delta_c: Mapped[Decimal | None] = mapped_column(Numeric(3, 1))

    # Raw-Payload nur für Debugging/Audit. Große Volumina — ggf. später
    # in ein separates "cold" Schema auslagern.
    raw_payload: Mapped[str | None] = mapped_column(String)

    __table_args__ = (Index("ix_sensor_reading_device_time", "device_id", "time"),)

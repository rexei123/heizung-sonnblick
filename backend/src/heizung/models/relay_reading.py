"""Zeitreihen-Messwerte von Relais-Aktoren (16ASPM).

**Warum eine eigene Tabelle und nicht ``sensor_reading``.** Die beiden
Gerätearten melden verschiedene Dinge, und keine einzige Spalte ist
gemeinsam: ``sensor_reading`` führt Raumtemperatur, Sollwert,
Ventilstellung und Batterie; ein Relais meldet Schaltzustand, Leistung,
Energie, Netzspannung, Netzstrom und seine Gehäusetemperatur. Eine
gemeinsame Tabelle hätte zwölf Spalten, von denen je Zeile die Hälfte
``NULL`` wäre — und jede Abfrage müsste zusätzlich nach Geräteart
filtern, auch die bestehenden.

Wie ``sensor_reading`` wird die Tabelle in der Migration zur
TimescaleDB-Hypertable über ``time``; die Zeit-Spalte ist deshalb Teil
des Primärschlüssels.

Keine ``created_at``/``updated_at`` — Messwerte sind unveränderlich.

**Energie ist ein Zähler, kein Messwert.** ``energy_wh`` ist der
Stand des geräteinternen Zählers, nicht der Verbrauch seit der letzten
Meldung. Er

- läuft bei 0xFFFFFFFF über (4 294 967 295 Wh, also knapp 4,3 GWh),
- wird vom Befehl ``0x26`` („Clear accumulated energy") auf 0 gesetzt,
- und beginnt nach einem Gerätetausch bei 0.

Wer ihn wie eine Temperatur differenziert, bekommt bei jedem dieser drei
Ereignisse einen **negativen** Verbrauch. Ein Verbrauch über eine Spanne
ist deshalb nur mit ausdrücklicher Behandlung des Rücksprungs zu bilden.

**Seit dem 17.11.2026 wird die Spalte gelesen** — vom Relais-Verlauf
(``services/relais_verlauf``), und genau mit dieser Behandlung: summiert
werden die **positiven** Sprünge, ein negativer wird gezählt und in der
Antwort ausgewiesen (``ruecksprunge``) statt stillschweigend den
Verbrauch zu verkleinern. Hier stand bis dahin „Energiereports sind in
Sprint 24 nicht im Umfang"; der Satz war richtig und ist es nicht mehr.

**Die Einheit der Gehäusetemperatur ist nicht belegt.** Der
Hersteller-Dekoder liest ein Byte und nennt keine Einheit; die Doku
schweigt (AE-78). Gespeichert wird deshalb der **Rohwert** als
``internal_temperature_raw``, nicht eine Zahl, die wie °C aussieht. Die
Deutung gehört in die Anzeige, sobald sie am Gerät geprüft ist.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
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


class RelayReading(Base):
    __tablename__ = "relay_reading"

    # Composite PK (time, device_id) wie bei ``sensor_reading``:
    # Timescale-Anforderung und natuerlicher Zugriffspfad.
    time: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), primary_key=True, nullable=False
    )
    device_id: Mapped[int] = mapped_column(
        ForeignKey("device.id", ondelete="CASCADE"),
        primary_key=True,
        nullable=False,
    )

    # LoRaWAN-Frame-Counter, fuer den Replay-Schutz — dieselbe Rolle wie
    # in ``sensor_reading``. Nullable, weil ein Uplink ohne fcnt denkbar
    # ist (Bestandspfad des Subscribers).
    fcnt: Mapped[int | None] = mapped_column(Integer)

    # Der Schaltzustand, wie das **Geraet** ihn meldet. Das ist die
    # einzige belastbare Quelle: was wir gesendet haben, steht in
    # ``control_command`` (derselbe Unterschied, der Sprint 20f
    # zugrunde liegt).
    relay_on: Mapped[bool | None] = mapped_column(Boolean)

    # Restlaufzeit des Relais-Timers in Sekunden, aus einer 0x58-Antwort.
    # NULL heisst "diese Zeile sagt nichts darueber" — nicht "kein Timer".
    timer_remaining_s: Mapped[int | None] = mapped_column(Integer)

    # Grund der letzten Zustandsaenderung aus 0x54, als snake_case-Marke
    # des Codecs (``radio_timer``, ``manual_button``,
    # ``overheating_protection``, ...). String und kein Enum: die Liste
    # steht in der Geraete-Firmware, nicht bei uns, und ein unbekannter
    # Wert soll als Rohwert ankommen statt eine Zeile zu verwerfen.
    change_reason: Mapped[str | None] = mapped_column(String(40))

    power_w: Mapped[int | None] = mapped_column(Integer)

    # Zaehlerstand in Wh. ``BigInteger``, weil der Rohwert bis
    # 4 294 967 295 geht und ``Integer`` bei 2 147 483 647 endet — ein
    # ``int4`` waere bei der Haelfte des Zaehlerbereichs uebergelaufen.
    energy_wh: Mapped[int | None] = mapped_column(BigInteger)

    ac_voltage_v: Mapped[int | None] = mapped_column(Integer)
    ac_current_ma: Mapped[int | None] = mapped_column(Integer)

    # Rohwert, Einheit unbelegt — siehe Modul-Docstring.
    internal_temperature_raw: Mapped[int | None] = mapped_column(Integer)

    # Empfangsdaten des Uplinks, aus ``rxInfo`` des ChirpStack-Ereignisses
    # (Migration 0041). Gleiche Typen wie in ``sensor_reading``, damit die
    # Auswertung nicht zwei Formen derselben Zahl kennen muss (§5.51).
    #
    # **NULL heisst nicht „kein Empfang", sondern „diese Zeile sagt nichts
    # darueber".** Fuer jede Zeile vor der Migration, und dauerhaft fuer
    # jeden Uplink ohne ``rxInfo``-Block. Eine 0 waere eine Behauptung
    # ueber einen Funk, den wir nicht gemessen haben.
    #
    # Bei ``snr_db`` gilt zusaetzlich die 0-dB-Luecke von protojson:
    # ``"snr": 0.0`` fehlt im JSON, weil protojson Default-Werte weglaesst.
    # Die Entscheidung „Block da, Feld weg -> genau 0" trifft
    # ``services/mqtt_subscriber._snr_db`` fuer **beide** Gerätearten, nicht
    # dieser Pfad noch einmal (§5.53).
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

    __table_args__ = (Index("ix_relay_reading_device_time", "device_id", "time"),)

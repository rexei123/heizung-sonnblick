"""Wetter: Messwerte einer Station und Prognose am Hotelstandort (05.12.2026).

Quelle ist der **GeoSphere Austria Data Hub**
(``dataset.api.hub.geosphere.at``), schluessellos, CC BY 4.0, kommerziell
erlaubt. Die Quellenangabe gehoert sichtbar in die Oberflaeche:
„Datenquelle: GeoSphere Austria - https://data.hub.geosphere.at".

**Zwei Tabellen, weil es zwei verschiedene Dinge sind.** Ein Messwert ist
gemessen und aendert sich nie; eine Prognose ist eine Aussage **von**
einem Zeitpunkt **ueber** einen Zeitpunkt, und zu derselben Stunde gibt
es im Laufe eines Tages mehrere — jede aus einem neueren Modellauf. Wer
beides in eine Tabelle legt, kann die Frage „was wussten wir um 06:00
ueber 18:00" nicht mehr beantworten, und genau die ist die Grundlage des
spaeteren Algorithmus.

**Warum die Station in den Primaerschluessel gehoert.** Die naechste
TAWES-Station liefert nicht alle fuenf Groessen (Befund vom 05.12.2026,
Statuseintrag): die Globalstrahlung kommt von einer zweiten Station. Die
Tabelle fuehrt deshalb Zeilen **je Station**, und die Oberflaeche sagt,
welche Zahl von wo kommt. Eine Tabelle mit einer stillschweigend
gemischten Herkunft waere die teurere Variante derselben Luecke.

**Die Werte sind nullbar, alle.** Die API liefert ``null`` fuer eine
Groesse, die eine Station nicht hat — und auch fuer den laufenden
Zehn-Minuten-Slot, der noch nicht fertig gemessen ist. Eine Null statt
``NULL`` waere an beiden Stellen eine erfundene Messung (Paragraph 5.68).

Keine ``created_at``/``updated_at``: Messwerte sind unveraenderlich, und
bei der Prognose steht die Entstehungszeit als ``ref_time`` ohnehin im
Schluessel.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, Index, Numeric, SmallInteger, String
from sqlalchemy.orm import Mapped, mapped_column

from heizung.db import Base


class WeatherObservation(Base):
    """Ein Zehn-Minuten-Messwert einer TAWES-Station.

    In der Migration ``0045`` zur TimescaleDB-Hypertable ueber ``time``;
    die Zeitspalte ist deshalb Teil des Primaerschluessels.
    """

    __tablename__ = "weather_observation"

    time: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)

    #: Die Stationsnummer der GeoSphere, als Zeichenkette — die API gibt
    #: sie so zurueck (``properties.station``), und fuehrende Nullen sind
    #: damit nicht zu verlieren.
    station_id: Mapped[str] = mapped_column(String(10), primary_key=True)

    #: ``TL`` — Lufttemperatur in Grad Celsius.
    temperature_c: Mapped[Decimal | None] = mapped_column(Numeric(4, 1))

    #: ``RF`` — relative Feuchte in Prozent.
    humidity_pct: Mapped[int | None] = mapped_column(SmallInteger)

    #: ``FF`` — Windgeschwindigkeit in Meter je Sekunde, Mittel ueber
    #: zehn Minuten.
    wind_ms: Mapped[Decimal | None] = mapped_column(Numeric(4, 1))

    #: ``GLOW`` — Globalstrahlung in Watt je Quadratmeter. Bleibt
    #: ``NULL``, wenn die Station sie nicht misst; die naechstgelegene
    #: tut das nicht.
    global_radiation_wm2: Mapped[int | None] = mapped_column(SmallInteger)

    #: ``SO`` — Sonnenscheindauer der letzten zehn Minuten in Sekunden
    #: (0 bis 600).
    sunshine_s: Mapped[int | None] = mapped_column(SmallInteger)

    __table_args__ = (
        # Der Zugriffspfad ist „eine Station ueber einen Zeitraum" —
        # Tagesmittel, Verlauf, Heizgradtage. Die Hypertable indiziert
        # ``time`` von selbst; dieser Index macht den Stationsfilter
        # davor billig.
        Index("ix_weather_observation_station_time", "station_id", "time"),
    )


class WeatherForecast(Base):
    """Ein Prognosewert des NWP-v2-1-km-Modells am Hotelstandort.

    ``ref_time`` ist der Modellauf (die GeoSphere stellt alle drei
    Stunden einen neuen bereit), ``valid_time`` die Stunde, ueber die er
    etwas sagt. Beide zusammen sind der Schluessel: derselbe
    ``valid_time`` kommt im Laufe eines Tages mehrfach vor, jedes Mal aus
    einem neueren Lauf, und der **aelteste** Lauf ist der, an dem sich
    spaeter messen laesst, wie gut die Prognose war.

    Keine Hypertable: es sind rund 20 Laeufe am Tag mal 61 Stunden, also
    einige hundert Zeilen taeglich. Eine Hypertable traegt ihre
    Chunk-Verwaltung, und die kostet hier mehr als sie bringt
    (Paragraph 0 S6). ``weather_observation`` ist eine, weil dort je
    Station 144 Zeilen am Tag dauerhaft anfallen.
    """

    __tablename__ = "weather_forecast"

    ref_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)
    valid_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)

    #: ``2t`` — Temperatur in zwei Meter Hoehe, Grad Celsius.
    temperature_c: Mapped[Decimal | None] = mapped_column(Numeric(4, 1))

    #: ``2r`` — relative Feuchte in Prozent.
    humidity_pct: Mapped[int | None] = mapped_column(SmallInteger)

    #: Aus ``10u`` und ``10v`` gerechnet: der Betrag des Windvektors in
    #: Meter je Sekunde. Das Modell gibt zwei Komponenten, die
    #: Oberflaeche zeigt eine Geschwindigkeit — gerechnet wird einmal,
    #: beim Schreiben (Paragraph 5.53).
    wind_ms: Mapped[Decimal | None] = mapped_column(Numeric(4, 1))

    #: ``ssrd`` — Globalstrahlung an der Oberflaeche in Watt je
    #: Quadratmeter. **Am Hotelstandort**, und damit die raeumlich
    #: naechste Strahlungsgroesse, die diese Anlage hat.
    global_radiation_wm2: Mapped[int | None] = mapped_column(SmallInteger)

    #: ``sund`` — Sonnenscheindauer der Stunde in Sekunden (0 bis 3600).
    sunshine_s: Mapped[int | None] = mapped_column(SmallInteger)

    #: ``tcc`` — Gesamtbedeckung in Prozent.
    cloud_cover_pct: Mapped[int | None] = mapped_column(SmallInteger)

    #: ``tp`` — Niederschlag der Stunde in Millimeter.
    precipitation_mm: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))

    __table_args__ = (
        # „Was sagt der jueengste Lauf ueber die naechsten Stunden" ist
        # die Frage der Oberflaeche, und sie liest nach ``valid_time``.
        Index("ix_weather_forecast_valid", "valid_time", "ref_time"),
    )

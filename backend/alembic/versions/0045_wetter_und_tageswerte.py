"""Wetter-Zeitreihen und Tageswerte je Geraet (05.12.2026).

Drei Dinge, und sie gehoeren zusammen, weil der Reiter „Analyse" ohne
alle drei nichts anzeigt:

1. ``weather_observation`` — Zehn-Minuten-Messwerte der TAWES-Stationen,
   als TimescaleDB-Hypertable ueber ``time``.
2. ``weather_forecast`` — Prognosewerte des NWP-v2-1-km-Modells am
   Hotelstandort, mit ``ref_time``/``valid_time`` im Schluessel. **Keine**
   Hypertable (Begruendung im Modell-Docstring).
3. ``tageswerte_geraet`` — ein **continuous aggregate** auf
   ``sensor_reading``: je Tag und Geraet die Zahlen, aus denen die
   Tageswerte des Hauses gerechnet werden.

Was im Aggregat steht und was nicht
-----------------------------------

Drin sind die **schwellenfreien** Summen: Zahl der Messungen, Summe und
Zahl der Ventilstellungen, Mittel und Spanne der Temperatur, Mittel des
Sollwerts.

**Nicht** drin sind die Komfortquote und alles, was eine Belegung
braucht. Zwei Gruende, und der erste ist der harte:

* Die Komfort-Toleranz (``KOMFORT_TOLERANZ_K``, Vorgabe 0,5) ist eine
  **Einstellung**. Eine Schwelle in einer materialisierten Sicht heisst,
  dass ihr Nachjustieren einen Neuaufbau der Sicht verlangt — und bis
  dahin zeigt die Oberflaeche Zahlen nach der alten Schwelle, ohne es zu
  sagen (Paragraph 5.77 in Datenform).
* Die Belegung steht in ``occupancy``, nicht in ``sensor_reading``. Ein
  Aggregat kann sie nicht mitnehmen, ohne zu einem Join zu werden, den
  TimescaleDB in einem continuous aggregate nicht erlaubt.

Die Komfortquote rechnet deshalb der Dienst
(``services/hausanalyse``) aus ``sensor_reading`` mit der Toleranz aus
der Konfiguration.

Der Tag ist ein **Ortszeit**-Tag
--------------------------------

``time_bucket('1 day', time, 'Europe/Vienna')`` und nicht
``time_bucket('1 day', time)``. Ohne die Zone waere der „Tag" der
UTC-Tag, und damit begaenne er im Winter um 01:00 und im Sommer um 02:00
Ortszeit. Fuer eine Nachtabsenkung, die um 22:00 beginnt, ist das die
falsche Grenze — und der Fehler faellt nicht auf, weil die Zahlen
plausibel bleiben (dieselbe Familie wie Paragraph 5.65).

Die Zeitzone steht hier als Zeichenkette und nicht aus
``global_config.timezone``: eine materialisierte Sicht kann ihre
Gruppierung nicht aus einer Tabelle lesen. Wer die Hotel-Zeitzone
aendert, baut diese Sicht neu — der Hinweis steht in RUNBOOK
Paragraph 10bo.

Gemessen, nicht angenommen (05.12.2026, TimescaleDB 2.26.3)
-----------------------------------------------------------

``CREATE MATERIALIZED VIEW ... WITH (timescaledb.continuous)`` und
``add_continuous_aggregate_policy`` laufen in dieser Version **innerhalb**
einer Transaktion. Diese Migration braucht deshalb kein ``COMMIT`` von
Hand, wie es aeltere TimescaleDB-Staende verlangten. Geprueft gegen
``timescale/timescaledb:latest-pg16``, dasselbe Abbild wie in CI.

Migration additiv: ja — zwei neue Tabellen und eine neue Sicht. An
bestehenden Tabellen wird nichts geaendert; ``sensor_reading`` wird
gelesen, nicht angefasst. Ohne diese Migration verhaelt sich die
Steuerung wie vorher.
Handbuch: angepasst — ``seite-analyse.md`` (neu) beschreibt den Reiter,
der auf diesen Daten steht.
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision: str = "0045_wetter_tageswerte"
down_revision: str | None = "0044_datenrate"
branch_labels: str | None = None
depends_on: str | None = None

#: Die Zeitzone des Hauses. Siehe Docstring — sie steht hier und nicht in
#: ``global_config``, weil eine materialisierte Sicht ihre Gruppierung
#: nicht aus einer Tabelle lesen kann.
ZEITZONE = "Europe/Vienna"

#: Der Name der Sicht. Als Konstante, damit ``upgrade`` und ``downgrade``
#: nicht zwei Zeichenketten pflegen.
SICHT = "tageswerte_geraet"


def upgrade() -> None:
    op.create_table(
        "weather_observation",
        sa.Column("time", sa.DateTime(timezone=True), primary_key=True, nullable=False),
        sa.Column("station_id", sa.String(10), primary_key=True, nullable=False),
        sa.Column("temperature_c", sa.Numeric(4, 1), nullable=True),
        sa.Column("humidity_pct", sa.SmallInteger(), nullable=True),
        sa.Column("wind_ms", sa.Numeric(4, 1), nullable=True),
        sa.Column("global_radiation_wm2", sa.SmallInteger(), nullable=True),
        sa.Column("sunshine_s", sa.SmallInteger(), nullable=True),
    )
    op.create_index(
        "ix_weather_observation_station_time", "weather_observation", ["station_id", "time"]
    )
    op.execute(
        "SELECT create_hypertable('weather_observation', 'time',"
        " chunk_time_interval => INTERVAL '7 days', if_not_exists => TRUE,"
        " migrate_data => TRUE)"
    )

    op.create_table(
        "weather_forecast",
        sa.Column("ref_time", sa.DateTime(timezone=True), primary_key=True, nullable=False),
        sa.Column("valid_time", sa.DateTime(timezone=True), primary_key=True, nullable=False),
        sa.Column("temperature_c", sa.Numeric(4, 1), nullable=True),
        sa.Column("humidity_pct", sa.SmallInteger(), nullable=True),
        sa.Column("wind_ms", sa.Numeric(4, 1), nullable=True),
        sa.Column("global_radiation_wm2", sa.SmallInteger(), nullable=True),
        sa.Column("sunshine_s", sa.SmallInteger(), nullable=True),
        sa.Column("cloud_cover_pct", sa.SmallInteger(), nullable=True),
        sa.Column("precipitation_mm", sa.Numeric(5, 2), nullable=True),
    )
    op.create_index("ix_weather_forecast_valid", "weather_forecast", ["valid_time", "ref_time"])

    # --- Tageswerte je Geraet ------------------------------------------
    #
    # ``WITH NO DATA``: der Aufbau ueber die vorhandene Historie wuerde
    # die Migration um Minuten verlaengern, und ein Deploy, der auf einem
    # Aggregat wartet, ist ein Deploy, bei dem niemand weiss, ob er
    # haengt. Die Policy unten holt es im ersten Lauf nach.
    op.execute(f"""
        CREATE MATERIALIZED VIEW {SICHT}
        WITH (timescaledb.continuous) AS
        SELECT time_bucket('1 day', time, '{ZEITZONE}') AS tag,
               device_id,
               count(*) AS messungen,
               count(valve_position) AS ventil_messungen,
               sum(valve_position) AS ventil_summe,
               avg(temperature) AS temperatur_mittel,
               min(temperature) AS temperatur_min,
               max(temperature) AS temperatur_max,
               avg(setpoint) AS sollwert_mittel
        FROM sensor_reading
        GROUP BY 1, 2
        WITH NO DATA
    """)  # noqa: S608 — ``SICHT`` und ``ZEITZONE`` sind Modulkonstanten

    # **Echtzeit-Aggregat, nicht nur materialisiert.** TimescaleDB 2.26
    # legt neue Aggregate mit ``materialized_only = true`` an (gemessen am
    # 05.12.2026) — eine Abfrage sieht dann nur, was die Policy schon
    # gerechnet hat, und der **laufende Tag fehlt**. Die Oberflaeche zeigt
    # aber Tageswerte bis heute.
    #
    # Die Gegenvariante waere ein zweiter Abfragepfad fuer den heutigen
    # Tag gegen ``sensor_reading`` — zwei Rechnungen fuer dieselbe Zahl,
    # und die zweite waere die, die niemand pflegt (Paragraph 5.53). Mit
    # ``materialized_only = false`` setzt TimescaleDB die fehlenden
    # Stunden selbst aus der Rohtabelle dazu. Der Preis ist eine
    # Vereinigung je Abfrage; bei 104 Geraeten und einem Tag Rohdaten ist
    # das nichts.
    op.execute(f"ALTER MATERIALIZED VIEW {SICHT} SET (timescaledb.materialized_only = false)")  # noqa: S608

    # ``start_offset`` 90 Tage: so weit reicht die Sicht „Saison" zurueck.
    # ``end_offset`` eine Stunde, damit der laufende Tag nicht in jedem
    # Lauf neu gerechnet wird; die Oberflaeche liest den laufenden Tag
    # ohnehin aus ``sensor_reading`` (der Dienst sagt, warum).
    op.execute(f"""
        SELECT add_continuous_aggregate_policy('{SICHT}',
            start_offset => INTERVAL '90 days',
            end_offset => INTERVAL '1 hour',
            schedule_interval => INTERVAL '1 hour')
    """)  # noqa: S608 — dieselbe Modulkonstante


def downgrade() -> None:
    # Die Policy geht mit der Sicht; ``DROP MATERIALIZED VIEW`` nimmt sie
    # mit (geprueft am 05.12.2026).
    op.execute(f"DROP MATERIALIZED VIEW IF EXISTS {SICHT}")  # noqa: S608
    op.drop_index("ix_weather_forecast_valid", table_name="weather_forecast")
    op.drop_table("weather_forecast")
    op.drop_index("ix_weather_observation_station_time", table_name="weather_observation")
    op.drop_table("weather_observation")

r"""Das Tagesaggregat zaehlt nur noch gueltige Ventilwerte (15.12.2026).

Revision ID: 0049_ventil_gueltig
Revises: 0048_motorwerte
Create Date: 2026-12-15

Migration additiv: **nein** — ``tageswerte_geraet`` wird geloescht und neu
angelegt. TimescaleDB kennt kein ``ALTER`` auf die ``SELECT``-Liste eines
continuous aggregate; jede Aenderung an einer seiner Spalten ist ein
``DROP`` und ein ``CREATE``. Die Spalten**namen** bleiben gleich, ihre
Bedeutung wird enger: ``ventil_messungen`` und ``ventil_summe`` zaehlen ab
hier nur Messungen mit **gueltigem** Ventilwert.

Was das fuer einen Rueckfall heisst (RUNBOOK §10u): alter Code liest
dieselben zwei Spalten und laeuft weiter — er bekommt dann die engere
Zahl, also den besseren Heizbedarf-Index, ohne es zu wissen. Kein
Fehlschlag, aber auch keine Rueckkehr zur alten Zahl. Wer die wirklich
wieder braucht, faehrt ``downgrade`` und baut das Aggregat damit in der
alten Form neu auf.

Warum die Sicht und nicht die Abfrage
-------------------------------------

Der Heizbedarf-Index liest ``tageswerte_geraet``, nicht
``sensor_reading`` — das war die Antwort auf #465 (die Auffaelligkeiten
liefen in den Client-Zeitueberlauf von 15 s). Die Bedingung gehoert
deshalb in die Sicht; sie in der Abfrage nachzuholen hiesse, wieder ueber
die Rohtabelle zu gehen und die Lehre von #465 zurueckzunehmen.

Warum das keinen Ausfall gibt
-----------------------------

``WITH NO DATA`` wie in ``0045``, aus demselben Grund: ein Deploy, der
auf einem Aggregat wartet, ist ein Deploy, bei dem niemand weiss, ob er
haengt. Die Kachel bleibt trotzdem gefuellt, und zwar wegen
``materialized_only = false`` — TimescaleDB vereinigt die (zunaechst
leere) Materialisierung mit der Rohtabelle und rechnet die fehlenden Tage
bei jeder Abfrage selbst. Bis die Policy nachgezogen hat, ist der
Unterreiter also **langsamer**, nicht leer. Bei 90 Tagen Fenster ueber
104 Geraete sind das einige Sekunden; die Policy laeuft stuendlich.

Diese Eigenschaft ist der Grund, warum diese Migration ueberhaupt
vertretbar ist. Waere das Aggregat ``materialized_only = true``, stuende
die Hauptzahl des Unterreiters bis zum ersten Policy-Lauf auf „keine
Daten" — mitten in der Heizperiode.

Warum die Bedingung hier ausgeschrieben steht
----------------------------------------------

Dieselben drei Bedingungen stehen in ``services/ventilwerte.py``, und die
naheliegende Form waere, sie von dort zu importieren. Sie steht hier
trotzdem noch einmal: eine Migration ist ein **historischer Stand**, und
was sie auf einer frischen Datenbank anlegt, darf sich nicht aendern,
weil jemand spaeter das Dienst-Modul umbaut. Ein Import wuerde genau das
tun, und zwar lautlos.

Dass die beiden Fassungen trotzdem zusammenpassen, prueft
``tests/test_tageswerte_ventil_gueltig.py`` — die Bedingung dieser Datei
wird dort gegen ``ventilwert_gueltig()`` gehalten. Ein Test ist hier die
bessere Klammer als ein Import: er faellt auf, wenn die beiden
auseinanderlaufen, ohne dass das alte Verhalten sich mitbewegt.
"""

from __future__ import annotations

from alembic import op

revision = "0049_ventil_gueltig"
down_revision = "0048_motorwerte"
branch_labels = None
depends_on = None

ZEITZONE = "Europe/Vienna"
SICHT = "tageswerte_geraet"

#: Die drei Bedingungen, ausgeschrieben (siehe Kopf). ``IS DISTINCT FROM``
#: und ``IS NOT TRUE``, weil ``NULL`` hier „nicht gemeldet" heisst und
#: nicht „null": ``motor_range`` gibt es erst seit ``0048``, jede aeltere
#: Zeile traegt dort ``NULL``. Mit ``!= 0`` waere der gesamte Bestand vor
#: dem 15.12.2026 als ungueltig gezaehlt worden — in SQL ist
#: ``NULL != 0`` nicht wahr, sondern ``NULL``.
GUELTIG = (
    "attached_backplate IS DISTINCT FROM false"
    " AND motor_range IS DISTINCT FROM 0"
    " AND low_motor_consumption IS NOT TRUE"
)

#: ``messungen`` bleibt die **ungefilterte** Zahl. Sie wiegt in
#: ``hausanalyse`` das Temperaturmittel (``sum(temperatur_mittel *
#: messungen)``), und ein Thermostat ohne Rueckplatte misst die
#: Raumtemperatur weiter richtig. Wer sie mitfiltert, verschiebt das
#: Innentemperatur-Mittel des Hauses — eine Zahl, mit der die drei
#: Befunde nichts zu tun haben.
_AUSWAHL = f"""
        SELECT time_bucket('1 day', time, '{ZEITZONE}') AS tag,
               device_id,
               count(*) AS messungen,
               count(valve_position) FILTER (WHERE {GUELTIG}) AS ventil_messungen,
               sum(valve_position) FILTER (WHERE {GUELTIG}) AS ventil_summe,
               avg(temperature) AS temperatur_mittel,
               min(temperature) AS temperatur_min,
               max(temperature) AS temperatur_max,
               avg(setpoint) AS sollwert_mittel
        FROM sensor_reading
        GROUP BY 1, 2
"""

#: Die Fassung aus ``0045``, Wort fuer Wort — fuer ``downgrade``. Sie
#: steht hier und nicht als Import aus ``0045``, weil eine Migration ihren
#: Rueckweg selbst kennen muss.
_AUSWAHL_0045 = f"""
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
"""


def _neu_anlegen(auswahl: str) -> None:
    """Sicht loeschen und mit ``auswahl`` neu anlegen, samt Policy.

    Die Policy geht beim ``DROP`` mit (geprueft am 05.12.2026, ``0045``)
    und wird deshalb hier wieder gesetzt — mit denselben Abstaenden wie
    dort, damit ein Blick in ``timescaledb_information.jobs`` nach dieser
    Migration dasselbe zeigt wie davor.
    """
    op.execute(f"DROP MATERIALIZED VIEW IF EXISTS {SICHT}")  # noqa: S608 — Modulkonstante
    op.execute(f"""
        CREATE MATERIALIZED VIEW {SICHT}
        WITH (timescaledb.continuous) AS
        {auswahl}
        WITH NO DATA
    """)  # noqa: S608 — ``SICHT`` und die Auswahl sind Modulkonstanten
    op.execute(f"ALTER MATERIALIZED VIEW {SICHT} SET (timescaledb.materialized_only = false)")  # noqa: S608
    op.execute(f"""
        SELECT add_continuous_aggregate_policy('{SICHT}',
            start_offset => INTERVAL '90 days',
            end_offset => INTERVAL '1 hour',
            schedule_interval => INTERVAL '1 hour')
    """)  # noqa: S608 — dieselbe Modulkonstante


def upgrade() -> None:
    _neu_anlegen(_AUSWAHL)


def downgrade() -> None:
    _neu_anlegen(_AUSWAHL_0045)

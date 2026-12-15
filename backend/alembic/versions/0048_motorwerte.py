"""Motorstellung, Motorbereich und Motorlast als eigene Spalten (15.12.2026).

****Warum die Kennung so kurz ist.** ``alembic_version.version_num``
ist ``VARCHAR(32)``. Die erste Fassung hiess
``0048_motorwerte_in_sensor_reading`` -- 33 Zeichen -- und ist beim
Probelauf gegen echtes Postgres mit
``StringDataRightTruncationError`` gescheitert, **nachdem** die drei
Spalten bereits angelegt waren (die Transaktion hat sie
zurueckgerollt). Eine Kennung ist kein Satz; wer die naechste
schreibt, zaehlt die Zeichen (Paragraph 5.49, dieselbe Familie).

Migration additiv: ja.** Drei neue, nullable Spalten auf
``sensor_reading``, ohne Server-Vorgabe und ohne Anfassen einer
Bestandszeile. Keine Spalte wird entfernt, umbenannt oder verengt, kein
Typ geaendert. Ein Rueckfall per ``PIN_SHA`` (RUNBOOK Paragraph 10u)
bleibt zulaessig (Goldene Regel 10, AE-77).

**Warum diese drei Spalten, und warum jetzt.** Seit dem Ausrollen von
PR #469 am 11.12.2026 regeln die Motoren wieder -- und dabei loesen sich
Vickis von der Rueckplatte, weil der Motor sie beim Schliessen abdrueckt.
Der Hauscheck vom 15.12.2026 zaehlt zehn betroffene Geraete; die
Oberflaeche zeigt davon **eines**.

Die drei Werte, die den Unterschied sagen, kommen vom Codec seit Sprint
6.8 und wurden bis hierher **verworfen**:

* ``motor_position`` -- wo der Motor steht. 0 heisst ganz offen.
* ``motor_range`` -- wie weit er fahren kann. 0 heisst nicht eingemessen,
  und dann ist ``valve_position`` eine Zahl ohne Bedeutung.
* ``low_motor_consumption`` -- der Motor zieht zu wenig Strom, faehrt also
  ins Leere: kein Ventilstift, keine Rueckplatte, oder beides.

``attached_backplate`` gibt es seit Migration 0022 und ist gefuellt; es
ist der vierte Wert und bleibt, wo er ist.

**Warum nicht aus ``raw_payload`` rechnen.** Die Rohnutzlast steht in der
Tabelle, und die Bytes sind bekannt -- die Diagnose-Abfragen vom
11.12.2026 tun genau das. Fuer eine **Abfrage** ist das richtig, fuer
Produktivcode nicht: ``get_byte(decode(raw_payload,'base64'), 6)`` ist
dieselbe Byte-Arithmetik wie im Codec, an einer zweiten Stelle, ohne
Test gegen die erste (Paragraph 5.53). Der Codec rechnet sie bereits und
liefert sie fertig; sie wegzuwerfen und spaeter nachzurechnen ist die
teurere Haelfte.

**Warum SMALLINT nicht reicht.** ``motor_range`` liegt bei den Geraeten
im Haus um 500, ``motor_position`` kann groesser als ``motor_range``
gemeldet werden (Bug Task #86, Live-Beleg 7102 vs. 5400) -- beides passt
in SMALLINT. Der Codec baut die Werte aber aus einem 4-Bit-Nibble und
einem Byte, also bis 4095, und ein kuenftiges Geraet mit groesserem
Bereich bliebe darunter. SMALLINT genuegt mit Abstand; INTEGER waere das
Doppelte an Platz je Zeile in einer Hypertable mit Millionen Zeilen.

**Kein Index.** Die Spalten werden immer zusammen mit
``(device_id, time)`` gelesen, und darauf liegt seit Migration 0001
``ix_sensor_reading_device_time``. Ein eigener Index waere Schreiblast
auf dem heissen Pfad fuer eine Abfrage, die ihn nicht braucht.

**Rueckweg:** ``downgrade`` entfernt die drei Spalten. Die damit
aufgezeichneten Motorwerte sind dann weg -- was bei einem Rueckfall
gewollt ist, denn ohne die Spalten gibt es auch keine Fehleranzeige, die
sie liest. ``raw_payload`` bleibt und traegt sie weiter, das
Nachfuell-Skript kann sie also erneut herausholen.
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "0048_motorwerte"
down_revision = "0047_auffaelligkeiten_stand"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # schema_constraint: sensor_reading.motor_position/motor_range SMALLINT
    # (0..4095 aus dem Codec), low_motor_consumption BOOLEAN. Alle nullable:
    # eine Bestandszeile hat diese Werte nicht, und NULL heisst hier
    # "nicht gemeldet" -- nicht 0. Der Unterschied ist der ganze Punkt:
    # motor_range = 0 ist ein Befund ("nicht eingemessen"), motor_range
    # NULL ist keiner.
    op.add_column("sensor_reading", sa.Column("motor_position", sa.SmallInteger(), nullable=True))
    op.add_column("sensor_reading", sa.Column("motor_range", sa.SmallInteger(), nullable=True))
    op.add_column("sensor_reading", sa.Column("low_motor_consumption", sa.Boolean(), nullable=True))


def downgrade() -> None:
    op.drop_column("sensor_reading", "low_motor_consumption")
    op.drop_column("sensor_reading", "motor_range")
    op.drop_column("sensor_reading", "motor_position")

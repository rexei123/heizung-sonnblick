"""Datenrate je Uplink speichern: ``dr`` in sensor_reading und relay_reading.

**Der Anlass, 01.12.2026.** Am 28.11. wurde die Datenrate hausweit auf
``max_dr = 2`` begrenzt (RUNBOOK Paragraph 10bj), am 30.11. die
Sendeleistung freigegeben (``installation_margin = 30``, Paragraph 10bl).
Beide Eingriffe wirken **auf die Datenrate**, und ob sie gewirkt haben,
liess sich bis heute nur in ChirpStacks Metrik-Reiter ansehen — Gerät für
Gerät, ohne Fenster und ohne Vergleich.

**Die Datenrate steht im Uplink-Ereignis.** ``integration.proto`` von
ChirpStack v4 fuehrt sie als ``uint32 dr = 6;`` mit dem Kommentar
„Data-rate" — ein dokumentiertes Feld des Ereignisses, kein internes der
Geraete-Sitzung. In ``scripts/funkqualitaet`` stand bis heute das
Gegenteil („sie steht nur in ChirpStacks Geraete-Sitzung, und der Weg
dorthin liest ein internes, undokumentiertes Feld"); dieser PR zieht den
Vermerk nach (Paragraph 5.77).

Warum ``SMALLINT`` und nullbar
------------------------------

EU868 kennt die Datenraten 0 bis 7, davon 0 bis 5 im Betrieb dieser
Anlage. ``SMALLINT`` ist dafuer reichlich und so breit wie
``valve_position`` daneben.

**Nullbar, weil die Zeilen von vorher keinen Wert haben.** Es wird nichts
nachgetragen: die Datenrate eines Uplinks vom vorigen Monat steht
nirgends, und eine Null hineinzuschreiben waere eine erfundene Messung —
DR0 ist ein gueltiger Wert und bedeutet „langsam und weitreichend", nicht
„unbekannt" (Paragraph 5.68). ``funkqualitaet`` zeigt fuer solche Zeilen
einen Strich.

**Kein Index.** Gefragt wird immer „die Zeilen **dieses** Geraets in
**diesem** Fenster", und dafuer greift ``ix_sensor_reading_device_time``
bzw. ``ix_relay_reading_device_time``. Ein Index auf die Datenrate selbst
haette keinen Aufrufer (Paragraph 0 S6).

Beide Tabellen sind Hypertables, und ``ADD COLUMN`` ist auf ihnen
dieselbe Anweisung wie auf einer gewoehnlichen Tabelle — die Chunks
erben sie. Verdichtet ist von diesen zwei nichts (das ist ``event_log``,
Paragraph 10bm); eine verdichtete Hypertable haette den Einbau nicht
verhindert, aber die alten Chunks tragen die Spalte dann erst nach dem
naechsten Auspacken.

Zur Kette
---------

``down_revision`` zeigt auf ``0043_event_log_policy``. Beim Schreiben
stand dort ``0042``, weil ``0043`` (PR #450) noch offen war; mit dessen
Merge am 01.12.2026 ist die Kette nachgezogen — **ein Commit, kein
Rebase**. Haetten beide auf ``0042`` gezeigt, stuenden zwei Koepfe
daneben, und ``alembic upgrade head`` waere beim naechsten Deploy mit
„Multiple head revisions are present" abgebrochen.

Migration additiv: ja — zwei nullbare Spalten, kein Backfill, keine
Beschraenkung auf Bestandszeilen.
Handbuch: nicht noetig, weil keine Oberflaeche betroffen ist —
``funkqualitaet`` ist ein Werkzeug im Behaelter, kein Bildschirm.
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision: str = "0044_datenrate"
down_revision: str | None = "0043_event_log_policy"
branch_labels: str | None = None
depends_on: str | None = None

#: Die zwei Hypertables, die Uplinks mitschreiben. Als Liste, damit die
#: Spalte nicht zweimal von Hand dasteht und beim naechsten Lesen die
#: Frage aufkommt, ob sie gleich definiert ist.
TABELLEN = ("sensor_reading", "relay_reading")


def upgrade() -> None:
    for tabelle in TABELLEN:
        op.add_column(tabelle, sa.Column("dr", sa.SmallInteger(), nullable=True))


def downgrade() -> None:
    for tabelle in TABELLEN:
        op.drop_column(tabelle, "dr")

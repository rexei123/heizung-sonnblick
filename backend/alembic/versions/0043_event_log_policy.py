"""event_log dauerhaft verdichten: add_compression_policy (01.12.2026).

**Der Anlass.** ``event_log`` waechst um rund 4,8 GB im Monat; am
13.11.2026 war die Platte zu 94 Prozent belegt. Am 01.12.2026 hat der
Betreiber im Wartungsfenster 28 Chunks von Hand verdichtet — die Platte
ging von 25 auf 35 GB frei, ohne eine Zeile zu verlieren. Der Handgriff
ist damit **einmal** gemacht; diese Migration macht ihn dauerhaft.

Was sie tut
-----------

Zwei Anweisungen, und beide stehen unten als Vorlage, damit der Test sie
auf einer eigenen Hypertable laufen lassen kann statt sie abzuschreiben:

1. die Verdichtungs-Eigenschaften der Hypertable setzen (``segmentby``,
   ``orderby``) — dieselben Werte wie im Werkzeug
   ``scripts/event_log_verdichten``;
2. ``add_compression_policy`` mit ``compress_after => 14 days`` und
   einem Takt von einem Tag.

**Es wird dabei nichts verdichtet.** ``add_compression_policy`` legt
eine Zeile in ``_timescaledb_config.bgw_job`` an, nichts weiter —
gemessen gegen ``timescale/timescaledb:latest-pg16`` (TimescaleDB
2.26.3): nach dem Aufruf steht die Zahl der verdichteten Chunks
unveraendert, ``timescaledb_information.job_stats`` zeigt
``total_runs = 0``, und der Auftrag hat seinen ersten Start in der
Zukunft. ``test_event_log_policy`` haelt das fest; das war die
ausdrueckliche Bedingung des Betreibers an diesen PR.

Warum 14 Tage und ein Tag Takt
------------------------------

Das Chunk-Intervall ist sieben Tage (Migration ``0003b``). Mit 14 Tagen
bleiben der laufende und der vorige Chunk unangetastet — in beide wird
noch geschrieben, in den laufenden ohnehin, in den vorigen, solange eine
Auswertung mit altem Zeitstempel nachkommt. Dieselbe Grenze hat das
Werkzeug als ``VORGABE_TAGE``, und ein Test haelt die beiden
gegeneinander.

Ein Takt von einem Tag heisst: je Lauf wird **hoechstens ein** Chunk
faellig, und zwar einmal pro Woche einer. Ein stuendlicher Takt haette
dieselbe Wirkung bei 24-mal so vielen Laeufen, die nichts finden.

**Der erste Start liegt in der naechsten Nacht um 03:00 Ortszeit** —
berechnet aus dem Zeitpunkt der Migration, nicht als festes Datum. Ein
festes Datum waere auf einer frisch eingerichteten Maschine Monate in
der Vergangenheit, und der Auftrag liefe dann sofort beim ersten
Scheduler-Takt. Die Zeitzone steht hier als Zeichenkette und nicht aus
``global_config``: eine Migration liest keine Anwendungskonfiguration
(§5.65 gilt fuer die Steuerung, nicht fuer die Einrichtung eines
Auftrags).

Warum in der Nacht: ist beim Einspielen noch ein Rueckstand offen — etwa
weil ein Lauf abgebrochen ist, wie am 01.12.2026 um 07:21 durch den
Deploy-Timer —, dann holt ihn der **erste** Lauf in einem Zug. Das ist
der einzige Lauf dieser Policy, der mehr als einen Chunk anfassen kann,
und er gehoert in die Nacht und nicht in den Vormittag.

Was der ``downgrade`` nicht tut
-------------------------------

Er nimmt die Policy weg und **laesst die Verdichtung eingeschaltet**.
Sie abzuschalten verlangt, vorher jeden verdichteten Chunk auszupacken —
zehn Gigabyte, die wieder Platz brauchen, und damit ein
Wartungsfenster. Ein ``downgrade`` darf keines brauchen. Die
verdichteten Chunks bleiben lesbar; der Weg zurueck von Hand steht im
Werkzeug (``--zuruecknehmen``) und in RUNBOOK Paragraph 10bh.

**Eine Warnung fuer spaetere Aenderungen:** ``ALTER TABLE ... SET
(timescaledb.compress_segmentby = ...)`` nimmt auch **andere** Werte an,
wenn bereits verdichtete Chunks liegen — ohne Fehler, ohne Warnung
(gemessen am 01.12.2026). Die neuen Werte gelten dann fuer die naechsten
Chunks, die alten bleiben, wie sie sind. Wer hier etwas verstellt, hat
danach zwei Formen in einer Tabelle und keine Fehlermeldung, die darauf
hinweist.

Migration additiv: ja — keine Spalte, keine Tabelle, keine Zeile
veraendert. Ohne diese Policy verhaelt sich die Anlage wie vorher, nur
muss jemand den Befehl aus Paragraph 10bh von Hand tippen.
Handbuch: nicht noetig, weil keine Oberflaeche betroffen ist — die
Verdichtung ist fuer den Betreiber an der Platte sichtbar, nicht am
Bildschirm.
"""

from __future__ import annotations

from alembic import op

revision: str = "0043_event_log_policy"
down_revision: str | None = "0042_tagesplan_fenster"
branch_labels: str | None = None
depends_on: str | None = None

#: Die Hypertable. Eine Migration ist ein historisches Stueck und liest
#: keine Modulkonstante der Anwendung — die Werte stehen deshalb hier
#: noch einmal, und ``test_event_log_policy`` haelt sie gegen
#: ``scripts/event_log_verdichten``.
TABELLE = "event_log"
SEGMENTBY = "room_id"
ORDERBY = "time DESC, evaluation_id, layer"
NACH_TAGEN = 14
TAKT = "1 day"
ZEITZONE = "Europe/Vienna"
STUNDE = 3

#: Die beiden Anweisungen als Vorlage. ``{tabelle}`` ist die einzige
#: Stelle, die der Test austauscht, damit er sie auf einer eigenen
#: Hypertable laufen lassen kann (Paragraph 5.50: gegen echtes
#: TimescaleDB, nicht gegen einen Doppelgaenger des Katalogs).
ANWEISUNGEN: tuple[str, ...] = (
    f"""
    ALTER TABLE {{tabelle}} SET (
        timescaledb.compress,
        timescaledb.compress_segmentby = '{SEGMENTBY}',
        timescaledb.compress_orderby = '{ORDERBY}'
    )
    """,
    f"""
    SELECT add_compression_policy(
        '{{tabelle}}',
        compress_after => INTERVAL '{NACH_TAGEN} days',
        schedule_interval => INTERVAL '{TAKT}',
        initial_start => (
            date_trunc('day', now() AT TIME ZONE '{ZEITZONE}')
            + INTERVAL '1 day {STUNDE} hours'
        ) AT TIME ZONE '{ZEITZONE}',
        if_not_exists => true
    )
    """,
)


def upgrade() -> None:
    for anweisung in ANWEISUNGEN:
        op.execute(anweisung.format(tabelle=TABELLE))


def downgrade() -> None:
    op.execute(f"SELECT remove_compression_policy('{TABELLE}', if_exists => true)")

"""Schnappschuss der Auffaelligkeiten.

Migration additiv: ja — eine neue Tabelle, keine Spalte geaendert, kein
Enum verengt, keine Bedingung verengt. Ein Rueckfall per ``PIN_SHA``
(RUNBOOK Paragraph 10u) laesst sie stehen; der alte Programmstand kennt
sie nicht und stoert sich nicht an ihr. Er rechnet dann wieder im Abruf
— also wieder 19 Sekunden, aber er laeuft.

**Warum eine Tabelle und nicht Redis.** Der Schnappschuss ist das
Ergebnis von zwanzig Abfragen ueber bis zu 90 Tage; er ueberlebt den
Neustart des Zwischenspeichers besser dort, wo auch seine Eingangsdaten
liegen. Und er ist nachsehbar: ``SELECT berechnet_am, dauer_ms FROM
auffaelligkeiten_stand`` beantwortet im Betrieb die Frage „laeuft der
Auftrag noch" ohne ein zweites Werkzeug (Paragraph 5.76 — die Wirkung
ueberwachen, nicht die Mechanik).

Was hier **nicht** entsteht: eine Tabelle fuer die Auffaelligkeiten
selbst. Der Schnappschuss ist ein Zwischenergebnis mit Zeitstempel, das
jeder Lauf ersetzt, und keine zweite Wahrheit neben den Messdaten
(Modell-Docstring, Paragraph 5.53).

Revision ID: 0047_auffaelligkeiten_stand
Revises: 0046_auffaelligkeit_weggeklickt
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0047_auffaelligkeiten_stand"
down_revision: str | None = "0046_auffaelligkeit_weggeklickt"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "auffaelligkeiten_stand",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "berechnet_am",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("dauer_ms", sa.Integer(), nullable=False),
        sa.Column("inhalt", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    )
    # Gelesen wird immer die juengste Zeile, und sonst nichts. Der Index
    # ist deshalb genau diese Abfrage; die Tabelle haelt im Betrieb eine
    # einzige Zeile, und der Index kostet entsprechend nichts.
    op.create_index(
        "ix_auffaelligkeiten_stand_berechnet_am",
        "auffaelligkeiten_stand",
        [sa.text("berechnet_am DESC")],
    )


def downgrade() -> None:
    op.drop_index("ix_auffaelligkeiten_stand_berechnet_am", table_name="auffaelligkeiten_stand")
    op.drop_table("auffaelligkeiten_stand")

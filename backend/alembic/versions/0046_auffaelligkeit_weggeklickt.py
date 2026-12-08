"""Weggeklickte Auffaelligkeiten.

Migration additiv: ja — eine neue Tabelle, keine Spalte geaendert, kein
Enum verengt. Ein Rueckfall per ``PIN_SHA`` (RUNBOOK Paragraph 10u) laesst
sie stehen; der alte Programmstand kennt sie nicht und stoert sich nicht
an ihr.

Was hier **nicht** entsteht: eine Tabelle fuer die Auffaelligkeiten
selbst. Sie werden gerechnet und nicht gespeichert (Modell-Docstring).
Eine gespeicherte Auffaelligkeit waere ein Befund, der weiterlebt, wenn
seine Ursache verschwunden ist — und niemand koennte unterscheiden,
welche der beiden Wahrheiten gilt (Paragraph 5.53).

Revision ID: 0046_auffaelligkeit_weggeklickt
Revises: 0045_wetter_tageswerte
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0046_auffaelligkeit_weggeklickt"
down_revision: str | None = "0045_wetter_tageswerte"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "auffaelligkeit_weggeklickt",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("regel", sa.String(length=50), nullable=False),
        sa.Column("schluessel", sa.String(length=160), nullable=False),
        sa.Column("zimmer_stand", sa.Integer(), nullable=False),
        sa.Column("anteil_stand", sa.Integer(), nullable=True),
        sa.Column(
            "weggeklickt_am",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "weggeklickt_von",
            sa.Integer(),
            sa.ForeignKey("user.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.UniqueConstraint("regel", "schluessel", name="uq_auffaelligkeit_weggeklickt_fall"),
    )


def downgrade() -> None:
    op.drop_table("auffaelligkeit_weggeklickt")

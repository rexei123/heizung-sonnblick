"""Weggeklickte Auffaelligkeiten (05.12.2026).

Eine Auffaelligkeit wird **nicht** gespeichert — sie wird bei jedem
Aufruf aus den Daten gerechnet (``auffaelligkeiten/dienst``). Gespeichert
wird nur, was der Mensch dazu gesagt hat: „gesehen, weggeklickt" — und
der **Zahlenstand** in diesem Augenblick.

**Warum der Zahlenstand mitgespeichert wird.** Die Spezifikation verlangt
„Wiederkommen nur bei deutlicher Aenderung". Dazu braucht man die Zahl,
gegen die „deutlich" gemessen wird. Ohne sie gaebe es nur zwei
Moeglichkeiten: weggeklickt bleibt ewig weg (dann verschwindet ein
Problem, das schlimmer wird) oder es kommt beim naechsten Lauf wieder
(dann ist das Wegklicken wirkungslos). Beides ist schlechter als eine
Zahl.

**Warum nicht in ``business_audit`` allein.** Das Audit haelt, **dass**
jemand etwas getan hat, und es wird auch hier geschrieben
(``record_business_action``). Aber es ist ein Protokoll und keine
Arbeitsliste: die Frage „ist dieser Fall weggeklickt" waere eine Suche
nach dem jeweils neuesten Eintrag je Schluessel, und eine Oberflaeche,
die bei jedem Laden ein Protokoll durchsucht, beantwortet eine
Zustandsfrage mit einer Historie.

**Der Schluessel ist der Fall, nicht die Regel.** „Etage 2 dreht hoch"
weggeklickt heisst nicht, dass „Etage 3 dreht hoch" weg ist. Deshalb
``(regel, schluessel)`` und nicht ``regel`` allein.

**Endet eine Auffaelligkeit, verschwindet ihre Zeile.** Tritt sie spaeter
wieder auf, ist das nach Spezifikation ein **neuer Fall** und wird wieder
gezeigt. Das Aufraeumen macht der Dienst beim Auflisten; hier steht
nichts, was es verhindern wuerde.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from heizung.db import Base


class AuffaelligkeitWeggeklickt(Base):
    __tablename__ = "auffaelligkeit_weggeklickt"
    __table_args__ = (
        UniqueConstraint("regel", "schluessel", name="uq_auffaelligkeit_weggeklickt_fall"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    #: Der Schluessel der Regel (``Regel.schluessel``), etwa ``tags_hoch``.
    regel: Mapped[str] = mapped_column(String(50), nullable=False)

    #: Der Schluessel des **Falls** (``Befund.schluessel``), etwa
    #: ``tags_hoch:Doppelzimmer``. Laenger bemessen als ein Regelname: er
    #: enthaelt Raumtyp-Namen, und die sind bis 100 Zeichen lang.
    schluessel: Mapped[str] = mapped_column(String(160), nullable=False)

    #: Zahl der betroffenen Zimmer beim Wegklicken.
    zimmer_stand: Mapped[int] = mapped_column(Integer, nullable=False)

    #: Anteil in Prozent beim Wegklicken. ``NULL`` bei Regeln ohne
    #: Anteil (Einzelzimmer, Geraete) — dann entscheidet allein die
    #: Zimmerzahl ueber das Wiederkommen.
    anteil_stand: Mapped[int | None] = mapped_column(Integer)

    weggeklickt_am: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    #: Wer weggeklickt hat. ``NULL`` bleibt moeglich, damit das Loeschen
    #: eines Benutzers die Arbeitsliste nicht veraendert (``SET NULL``) —
    #: wer es war, steht ohnehin im ``business_audit``.
    weggeklickt_von: Mapped[int | None] = mapped_column(ForeignKey("user.id", ondelete="SET NULL"))

    def __repr__(self) -> str:
        return (
            f"<AuffaelligkeitWeggeklickt {self.schluessel} "
            f"zimmer={self.zimmer_stand} anteil={self.anteil_stand}>"
        )

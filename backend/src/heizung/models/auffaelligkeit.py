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
from typing import Any

from sqlalchemy import DateTime, ForeignKey, Integer, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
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


class AuffaelligkeitenStand(Base):
    """Der **Schnappschuss** der Auffaelligkeiten (09.12.2026).

    **Warum es diese Tabelle gibt.** Die zwanzig Regeln brauchen die
    Datenlage des Fensters: rund zwanzig Abfragen, plus sechs je
    Relaiszone, breitestes Fenster 90 Tage. Gemessen am 09.12.2026 auf
    dem Produktivstand sind das **19,3 Sekunden** — und der Browser
    bricht nach 15 ab (``frontend/src/lib/api/client.ts``). Der
    Unterreiter war damit nicht langsam, sondern **nicht erreichbar**:
    der erste Abruf lief in den Abbruch, die beiden Wiederholungen
    standen aus, und im Protokoll der Schnittstelle stand keine Zeile,
    weil uvicorn seine Zugriffszeile erst beim Senden der Antwort
    schreibt.

    Gerechnet wird deshalb alle dreissig Minuten im Hintergrund
    (``tasks/auffaelligkeiten_tasks``), und hier liegt das Ergebnis. Der
    Abruf liest eine Zeile.

    **Das ist keine neue Wahrheit, sondern ein Zwischenergebnis.** Es
    wird bei jedem Lauf ersetzt; fehlt es, sagt die Oberflaeche „wird
    berechnet" — **nicht** „nichts gefunden" (Paragraph 5.79: ein
    Melder, der nichts gesehen hat, darf nicht gruen melden). Und es
    enthaelt den **Wegklick-Zustand nicht**: der kommt bei jedem Abruf
    aus ``auffaelligkeit_weggeklickt`` dazu, und deshalb wirkt ein
    Wegklicken sofort und nicht erst in einer halben Stunde.

    **Eine Zeile, nicht eine Reihe.** Jeder Lauf schreibt eine neue und
    loescht die aelteren; gelesen wird die juengste. Nicht ein festes
    ``id = 1`` mit ``UPDATE``: eine Kennung, die im Code steht, ist eine
    Verabredung, die niemand sieht — und zwei Laeufe, die gleichzeitig
    schreiben, haetten sich an derselben Zeile zu streiten. So gewinnt
    der juengere, und der aeltere verschwindet.

    **``version`` ist das Ablaufdatum des Formats.** Aendert sich der
    Aufbau von ``inhalt`` (ein Feld mehr am ``Befund``), passt eine alte
    Zeile nicht mehr. Dann wird sie **uebergangen** und die Oberflaeche
    sagt „wird berechnet", bis der naechste Lauf da ist — statt einen
    Fehler zu zeigen oder, schlimmer, ein halb gelesenes Ergebnis.
    """

    __tablename__ = "auffaelligkeiten_stand"

    id: Mapped[int] = mapped_column(primary_key=True)

    #: Wann der Lauf **fertig** war. Diese Zahl steht in der Oberflaeche
    #: („Stand: 14:30"), und sie ist der Grund, warum der Betreiber einem
    #: Schnappschuss trauen kann: er sieht, wie alt er ist.
    berechnet_am: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    #: Die Formatversion von ``inhalt`` (``schnappschuss.VERSION``).
    version: Mapped[int] = mapped_column(Integer, nullable=False)

    #: Wie lange der Lauf gebraucht hat. Nicht fuer die Oberflaeche,
    #: sondern fuer die Frage „wird es schlimmer": 19,3 s waren der Stand
    #: vom 09.12.2026, und ob daraus 40 werden, sieht man nur, wenn es
    #: jemand mitschreibt (Paragraph 5.76 — die Wirkung ueberwachen).
    dauer_ms: Mapped[int] = mapped_column(Integer, nullable=False)

    #: Das Ergebnis als JSON (``schnappschuss.StandJson``).
    inhalt: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)

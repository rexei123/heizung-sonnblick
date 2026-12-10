"""Regel 14: das Ventil steht am Limit und das Soll wird verfehlt.

Ein Thermostat, das die Haelfte der Zeit ganz offen ist und trotzdem nicht
warm wird, sagt etwas ueber den Heizkoerper und nichts ueber die
Einstellung: Luft im Koerper, ein zugedrehtes Rueckflussventil, ein
Koerper, der fuer den Raum zu klein ist. Deshalb ``TECHNIK`` und deshalb
kein Zahlen-Vorschlag — eine hoehere Zahl aendert nichts, wenn das Ventil
schon offen ist.

**Die Rechnung steht in ``services/ventile``** und nicht hier. Derselbe
Dienst speist den Unterreiter „Ventile", und dort stehen dieselben
Zahlen mit demselben Vorbehalt. Zwei Rechnungen waeren eine Liste, die
ein Geraet zeigt, und eine Auffaelligkeit, die es nicht meldet
(Paragraph 5.53).

**``soll_erreicht is False`` und nicht ``not soll_erreicht``.** ``None``
heisst „war nie am Limit" und ist kein Verfehlen; mit ``not`` waere jedes
Geraet ohne Limit-Messwert ein Befund. Die Unterscheidung ist der Grund,
warum das Feld drei Werte hat.
"""

from __future__ import annotations

from decimal import Decimal

from heizung.auffaelligkeiten.basis import Befund, Kategorie, Regel, Umfang, Vorschlag, ZielArt
from heizung.auffaelligkeiten.datenlage import Datenlage
from heizung.config import get_settings
from heizung.services import ventile as ventile_dienst

SCHLUESSEL = "ventil_am_limit"


def pruefe(lage: Datenlage) -> list[Befund]:
    settings = get_settings()
    befunde: list[Befund] = []
    for zeile in ventile_dienst.am_limit(lage.ventile, schwelle_pct=settings.ventil_anteil_pct):
        if zeile.soll_erreicht is not False:
            continue
        befunde.append(
            Befund(
                regel=SCHLUESSEL,
                schluessel=f"{SCHLUESSEL}:{zeile.device_id}",
                titel=f"Zimmer {zeile.zimmer}: Ventil am Limit, Soll verfehlt",
                befund=(
                    f"Das Thermostat in Zimmer {zeile.zimmer} ({zeile.zone}) stand "
                    f"{zeile.anteil_limit_pct} Prozent der Messwerte mindestens "
                    f"{settings.ventil_limit_pct} Prozent offen und hat den Sollwert "
                    f"dabei nur in {zeile.soll_anteil_am_limit_pct} Prozent dieser "
                    "Messwerte gehalten."
                ),
                vorschlag=Vorschlag(
                    text=(
                        "Heizkoerper entlueften, danach Rueckfluss und Vorlauf "
                        "pruefen. Den Sollwert anzuheben hilft nicht: das Ventil "
                        "ist schon offen."
                    ),
                    ziel=f"Heizkoerper Zimmer {zeile.zimmer}",
                    ziel_art=ZielArt.GERAET,
                    ziel_id=zeile.device_id,
                ),
                kategorie=Kategorie.TECHNIK,
                umfang=Umfang.GERAET,
                zimmer=1,
                zimmer_gesamt=None,
                anteil_pct=zeile.anteil_limit_pct,
                tage_in_folge=None,
                betroffene=(zeile.zimmer,),
                # ``None`` bleibt ``None``: ein fehlender Anteil ist keine
                # Null, und eine Null waere in der Reihenfolge der
                # Sammelkarte eine Aussage („am wenigsten schlimm").
                schwere=(
                    None if zeile.anteil_limit_pct is None else Decimal(zeile.anteil_limit_pct)
                ),
                zahlen={
                    "anteil_limit_pct": str(zeile.anteil_limit_pct),
                    "soll_anteil_pct": str(zeile.soll_anteil_am_limit_pct),
                    "messwerte": str(zeile.messwerte),
                    "etikett": zeile.etikett,
                },
            )
        )
    return befunde


REGEL = Regel(
    schluessel=SCHLUESSEL,
    nummer=14,
    titel="Ventil am Limit, Soll verfehlt",
    kategorie=Kategorie.TECHNIK,
    umfang=Umfang.GERAET,
    pruefe=pruefe,
)

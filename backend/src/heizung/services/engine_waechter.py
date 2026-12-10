"""Waechter: die Engine schweigt, obwohl Geraete neben dem Soll stehen (S1, 10.12.2026).

**Der Anlass.** Zwischen dem 28.11. und dem 10.12.2026 hat die Engine im
ganzen Haus keinen Sollwert mehr gesendet. Das Entprellen sammelte bei
jedem Tick von vorn (``entprellen._lies``), 69 Geraete in 39 Zimmern
standen am Ende mehr als ein Grad neben ihrem Soll — und **niemand hat es
bemerkt**. Zwoelf Tage.

Der Fehler selbst ist behoben, und die Notbremse im Dispatch
(``sollwert_entprell_notbremse_s``) verhindert, dass genau diese Sorte
Fehler wieder zum Dauerzustand wird. Dieses Modul ist der dritte Teil, und
es ist der einzige, der auch den **naechsten** Fehler findet, an den heute
niemand denkt.

**Es ueberwacht die Wirkung, nicht die Mechanik** (Paragraph 5.76). Nicht
„laeuft der Beat", nicht „ist der Merker gesund", nicht „ist das Fenster
richtig gesetzt" — sondern: *geht ein Befehl hinaus, obwohl einer
noetig ist?* Diese Frage haette am 28.11. angeschlagen, ohne dass jemand
das Entprellen verdaechtigt haben muesste. Ein Melder auf den
Mechanismus haette damals gruen gemeldet: der Takt lief, Redis
antwortete, das Fenster stand auf 60 Sekunden. Alles in Ordnung, und das
Haus kuehlte aus.

**Eine Abfrage, zwei Lesarten, und das ist kein Sparen.** Der Auftrag
nennt zwei Waechter: hausweit „> 2 h kein Engine-Senden, obwohl mindestens
ein Geraet abweicht" und je Geraet „> 6 h entprellt oder abweichend ohne
Senden". Beide Bedingungen haben denselben Kern — *dieses Geraet weicht
ab, keine Uebersteuerung erklaert das, und es ist kein Befehl hinausgegangen*
—, sie unterscheiden sich nur in der Frist und darin, ob gezaehlt oder
gemeldet wird. Zwei Abfragen daraus zu machen hiesse, dieselbe Bedingung
zweimal zu pflegen; laufen sie auseinander, widersprechen sich Kachel und
Mail, und niemand weiss, welche recht hat (Paragraph 5.53). Die
Begruendung steht hier, weil der Auftrag zwei Mechanismen verlangt und
dies einer ist.

**Der Vergleichswert ist der gemeldete, nicht der gesendete.** Genau das
ist der Unterschied zur Hysterese, und es ist der Grund, dass dieser
Waechter ueberhaupt etwas sieht: die Hysterese vergleicht gegen den
zuletzt **gesendeten** Wert und ist deshalb still, wenn nichts gesendet
wurde. Der Engine-Soll kommt aus der juengsten ``HARD_CLAMP``-Zeile je
Zimmer (derselbe Wert, den die Oberflaeche zeigt — siehe
``event_log.latest_hard_clamp_zone_setpoints``), der Geraetewert aus dem
juengsten Messwert.

**Was er bewusst nicht meldet.** Geraete mit Kindersicherung, mit
gesetzter Gastsperre, ``measure_only``, Relais, ausgemusterte und solche
ohne Zone. Bei ihnen ist „kein Befehl" der richtige Zustand, und ein
Melder, der richtige Zustaende meldet, wird abgeschaltet (Paragraph 5.79).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import bindparam, text
from sqlalchemy.ext.asyncio import AsyncSession

#: Frischefenster fuer den gemeldeten Geraetewert. Ein Vicki meldet
#: mindestens stuendlich; vier Stunden ohne Meldung heisst, dass die
#: Offline-Achse zustaendig ist (``health_state``) und nicht dieser
#: Waechter. Ein alter Messwert waere sonst eine Abweichung, die vielleicht
#: seit Tagen nicht mehr besteht.
MESSWERT_FRISCHE = timedelta(hours=4)

#: Frischefenster fuer den Engine-Soll aus der ``HARD_CLAMP``-Zeile.
#: Derselbe Wert wie in ``event_log._HARD_CLAMP_FRESHNESS`` — steht dort
#: nichts Frisches, ist der Takt selbst das Problem, und darauf hat die
#: Kachel „Letzte Auswertung" schon eine Antwort.
ENGINE_SOLL_FRISCHE = timedelta(hours=1)


@dataclass(frozen=True, slots=True)
class GeraetBefund:
    """Ein Geraet, das neben dem Soll steht, ohne dass es jemand gewollt hat."""

    device_id: int
    dev_eui: str
    etikett: str | None
    zimmer: str
    zone: str | None
    #: Was das Geraet meldet, und was die Engine will. Beide in Grad.
    geraet_soll_c: Decimal
    engine_soll_c: int
    #: Zeitpunkt des letzten erfolgreich gesendeten **Engine**-Befehls.
    #: ``None`` heisst „noch nie" — und das ist der schwerere Fall.
    letzter_befehl_um: datetime | None
    #: Alter dieses Befehls in Minuten. ``None`` bei „noch nie".
    stille_min: int | None

    @property
    def abweichung_k(self) -> Decimal:
        return abs(self.geraet_soll_c - Decimal(self.engine_soll_c))


@dataclass(frozen=True, slots=True)
class Lage:
    """Was der Waechter insgesamt sieht."""

    #: Alle abweichenden Geraete, aelteste Stille zuerst. „Noch nie
    #: gesendet" steht vorn, weil es der schwerere Fall ist.
    abweichend: tuple[GeraetBefund, ...]
    #: Juengster Engine-Befehl im **ganzen Haus**. ``None`` heisst: in
    #: diesem Haus hat die Engine noch nie gesendet oder seit dem
    #: Rueckhaltefenster nicht mehr.
    hausweit_letzter_befehl_um: datetime | None
    hausweit_stille_min: int | None

    def hausweiter_alarm(self, *, grenze_min: int) -> bool:
        """Hausweit: lange nichts gesendet, obwohl mindestens eines abweicht.

        ``hausweit_stille_min is None`` heisst „kein Engine-Befehl in der
        Datenbank". Steht daneben ein abweichendes Geraet, ist das der
        Alarm in seiner schaerfsten Form und nicht sein Fehlen.
        """
        if not self.abweichend:
            return False
        return self.hausweit_stille_min is None or self.hausweit_stille_min >= grenze_min

    def geraete_alarm(self, *, grenze_min: int) -> tuple[GeraetBefund, ...]:
        """Je Geraet: so lange ohne Befehl, dass es kein Sammeln mehr ist."""
        return tuple(
            b for b in self.abweichend if b.stille_min is None or b.stille_min >= grenze_min
        )


# ``manual`` und ``manual_event`` sind die Befehle, die ein Mensch ausgeloest
# hat. Alles andere kommt aus der Engine. Die Trennung steht hier und in
# der Betriebsabfrage ``docs/sql/2026-12-10-geraete-soll-abweichung.sql`` —
# bei einer Aenderung gehoeren beide nachgezogen.
_MENSCHLICHE_GRUENDE = ("manual", "manual_event")

#: ``expanding=True``: eine Liste in ``NOT IN`` muss SQLAlchemy in
#: Einzelparameter aufloesen. Ohne das Flag landet das Tupel als **ein**
#: Wert in der Abfrage und Postgres vergleicht einen Text mit einem
#: Verbund — der Fehler kommt erst zur Laufzeit, nicht beim Uebersetzen.
_ABFRAGE = text(
    """
WITH gemeldet AS (
    SELECT DISTINCT ON (s.device_id)
           s.device_id, s.setpoint, s.time
      FROM sensor_reading s
     WHERE s.time > :messwert_ab
       AND s.setpoint IS NOT NULL
     ORDER BY s.device_id, s.time DESC
),
engine_zeile AS (
    SELECT DISTINCT ON (e.room_id)
           e.room_id, e.details -> 'downlink_zone_status' AS zonen
      FROM event_log e
     WHERE e.layer = 'hard_clamp'
       AND e.time > :engine_ab
     ORDER BY e.room_id, e.time DESC
),
engine_soll AS (
    SELECT ez.room_id,
           (z ->> 'zone_id')::int    AS zone_id,
           (z ->> 'setpoint_c')::int AS setpoint_c
      FROM engine_zeile ez
     CROSS JOIN LATERAL jsonb_array_elements(ez.zonen) AS z
     WHERE jsonb_typeof(ez.zonen) = 'array'
       AND z ->> 'zone_id'    IS NOT NULL
       AND z ->> 'setpoint_c' IS NOT NULL
),
letzter_befehl AS (
    SELECT DISTINCT ON (c.device_id)
           c.device_id, c.sent_to_gateway_at
      FROM control_command c
     WHERE c.sent_to_gateway_at IS NOT NULL
       AND c.reason NOT IN :menschlich
     ORDER BY c.device_id, c.sent_to_gateway_at DESC
)
SELECT d.id            AS device_id,
       d.dev_eui       AS dev_eui,
       d.label         AS etikett,
       r.number        AS zimmer,
       hz.name         AS zone,
       g.setpoint      AS geraet_soll_c,
       es.setpoint_c   AS engine_soll_c,
       lb.sent_to_gateway_at AS letzter_befehl_um
  FROM device d
  JOIN heating_zone hz ON hz.id = d.heating_zone_id
  JOIN room r          ON r.id  = hz.room_id
  JOIN gemeldet g      ON g.device_id = d.id
  JOIN engine_soll es  ON es.room_id = r.id AND es.zone_id = hz.id
  LEFT JOIN letzter_befehl lb ON lb.device_id = d.id
 WHERE d.retired_at IS NULL
   AND d.kind = 'thermostat'
   AND d.health_state = 'healthy'
   AND d.measure_only IS NOT TRUE
   AND r.guest_override_blocked IS NOT TRUE
   AND abs(g.setpoint - es.setpoint_c) > :grenze_k
   -- Eine laufende Uebersteuerung erklaert die Abweichung. Sie wird
   -- hier **ausgeschlossen**, nicht mitgezaehlt: der Waechter fragt, ob
   -- ein Befehl fehlt, den niemand verhindert hat.
   AND NOT EXISTS (
       SELECT 1 FROM manual_override mo
        WHERE mo.room_id = r.id
          AND (mo.heating_zone_id IS NULL OR mo.heating_zone_id = hz.id)
          AND mo.revoked_at IS NULL
          AND mo.expires_at > :jetzt
   )
   -- Kindersicherung: das Geraet nimmt den Befehl ohnehin nicht an, und
   -- das ist ein eigener Befund mit eigener Kachel.
   AND NOT EXISTS (
       SELECT 1 FROM sensor_reading cl
        WHERE cl.device_id = d.id
          AND cl.time > :messwert_ab
          AND cl.child_lock IS TRUE
   )
 ORDER BY lb.sent_to_gateway_at ASC NULLS FIRST
"""
).bindparams(bindparam("menschlich", expanding=True))

_HAUSWEIT = text(
    """
SELECT max(c.sent_to_gateway_at)
  FROM control_command c
 WHERE c.sent_to_gateway_at IS NOT NULL
   AND c.reason NOT IN :menschlich
"""
).bindparams(bindparam("menschlich", expanding=True))


async def lage(
    session: AsyncSession,
    *,
    grenze_k: Decimal,
    jetzt: datetime | None = None,
) -> Lage:
    """Liest die Lage. **Nur lesend**, keine Nebenwirkung, kein Commit."""
    now = jetzt or datetime.now(tz=UTC)
    parameter = {
        "messwert_ab": now - MESSWERT_FRISCHE,
        "engine_ab": now - ENGINE_SOLL_FRISCHE,
        "jetzt": now,
        "grenze_k": grenze_k,
        "menschlich": _MENSCHLICHE_GRUENDE,
    }
    zeilen = (await session.execute(_ABFRAGE, parameter)).mappings().all()
    befunde = tuple(
        GeraetBefund(
            device_id=z["device_id"],
            dev_eui=z["dev_eui"],
            etikett=z["etikett"],
            zimmer=z["zimmer"],
            zone=z["zone"],
            geraet_soll_c=Decimal(z["geraet_soll_c"]),
            engine_soll_c=int(z["engine_soll_c"]),
            letzter_befehl_um=z["letzter_befehl_um"],
            stille_min=_minuten(z["letzter_befehl_um"], now),
        )
        for z in zeilen
    )
    hausweit = (
        await session.execute(_HAUSWEIT, {"menschlich": _MENSCHLICHE_GRUENDE})
    ).scalar_one_or_none()
    return Lage(
        abweichend=befunde,
        hausweit_letzter_befehl_um=hausweit,
        hausweit_stille_min=_minuten(hausweit, now),
    )


def _minuten(wann: datetime | None, jetzt: datetime) -> int | None:
    """Alter in ganzen Minuten. ``None`` bleibt ``None`` — nicht 0.

    Eine 0 waere die Behauptung „gerade eben gesendet" fuer einen Befehl,
    den es nicht gibt (Paragraph 5.68).
    """
    if wann is None:
        return None
    if wann.tzinfo is None:
        wann = wann.replace(tzinfo=UTC)
    return max(0, int((jetzt - wann).total_seconds() // 60))


# ---------------------------------------------------------------------------
# Der Text. Er ist das Einzige, was der Betreiber von diesem Waechter sieht.
# ---------------------------------------------------------------------------
#
# Eigene Funktionen und nicht zwei f-Strings im Task — dieselbe Begruendung
# wie bei ``funk_waechter`` und ``abgleich_meldung``: im Task waere der Text
# nur ueber den Task pruefbar. Die Handlungsanweisung steht **vor** den
# Zahlen; wer eine Mail ueber eine Heizung liest, will zuerst wissen, ob er
# jetzt aufstehen muss.


def betreff(lage_: Lage) -> str:
    anzahl = len(lage_.abweichend)
    zimmer = len({b.zimmer for b in lage_.abweichend})
    return (
        f"Heizung Sonnblick: Engine sendet nicht — "
        f"{anzahl} Geräte in {zimmer} Zimmern neben dem Soll"
    )


def nachricht(lage_: Lage, *, zeitzone: str, grenze_min: int) -> str:
    """Was der Befund bedeutet, was zu tun ist, und was er **nicht** heisst."""
    tz = ZoneInfo(zeitzone)
    jetzt_txt = datetime.now(tz=tz).strftime("%d.%m.%Y %H:%M")
    if lage_.hausweit_letzter_befehl_um is None:
        stille_txt = "Es ist noch nie ein Engine-Befehl ausgegangen."
    else:
        wann = lage_.hausweit_letzter_befehl_um.astimezone(tz).strftime("%d.%m.%Y %H:%M")
        stunden = (lage_.hausweit_stille_min or 0) / 60
        stille_txt = (
            f"Der letzte Engine-Befehl im Haus ging am {wann} hinaus — "
            f"das sind {stunden:.1f} Stunden."
        )

    zeilen = [
        "Die Heizungssteuerung schickt keine Sollwerte mehr an die Thermostate.",
        "",
        "Was zu tun ist: im Betriebshandbuch den Abschnitt",
        "„Engine sendet nicht“ aufschlagen (RUNBOOK §10bq).",
        "Die Zimmer heizen weiter — aber",
        "nach dem Wert, der zuletzt im Gerät stand, nicht nach dem geplanten.",
        "",
        stille_txt,
        f"Grenze für diese Meldung: {grenze_min} Minuten.",
        "",
        f"Betroffen sind {len(lage_.abweichend)} Geräte:",
    ]
    for b in lage_.abweichend[:15]:
        ort = f"{b.zimmer}" + (f" / {b.zone}" if b.zone else "")
        wie_lang = "noch nie" if b.stille_min is None else f"{b.stille_min // 60} h"
        zeilen.append(
            f"  {ort}: Gerät steht auf {b.geraet_soll_c} °C, "
            f"Soll wäre {b.engine_soll_c} °C (letzter Befehl: {wie_lang})"
        )
    if len(lage_.abweichend) > 15:
        zeilen.append(f"  … und {len(lage_.abweichend) - 15} weitere.")
    zeilen += [
        "",
        "Was diese Meldung NICHT heißt: dass die Geräte defekt sind oder der",
        "Funk ausgefallen ist. Sie melden sich, sie nehmen nur keinen neuen",
        "Sollwert an — oder es wird keiner geschickt. Geräte mit laufender",
        "Übersteuerung, Kindersicherung oder gesperrter Gast-Übersteuerung",
        "sind hier bewusst nicht gezählt.",
        "",
        f"Stand: {jetzt_txt}",
    ]
    return "\n".join(zeilen)

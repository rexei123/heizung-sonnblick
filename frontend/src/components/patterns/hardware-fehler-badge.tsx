"use client";

/**
 * HardwareFehlerBadge (15.12.2026) — die vier Hardware-Befunde am Thermostat.
 *
 * **Der Anlass.** Seit PR #469 regeln die Motoren wieder, und dabei lösen
 * sich Vickis von der Rückplatte: der Motor drückt sie beim Schließen ab.
 * Der Hauscheck vom 15.12.2026, 06:54 zählte zehn betroffene Geräte — die
 * Oberfläche zeigte **eines**. Die anderen neun standen als grünes
 * „Montiert" mit dem Zusatz „Taster meldet aktuell nicht", also als
 * Funkproblem statt als Hardware-Schaden. Ein Gerät, das seit sechs
 * Stunden zuverlässig „ohne Rückplatte" meldet, meldet nicht „aktuell
 * nicht": es meldet einen Befund.
 *
 * **Warum eine eigene Komponente neben `ValveHintBadge`.** Zwei Fenster und
 * zwei Fragen. `ValveHintBadge` zeigt das 2-h-Urteil über die **Wirkung**
 * im Zimmer, dieser Badge das 24-h-Urteil über das **Gerät**. Ein Gerät
 * ohne Rückplatte ist ein Befund, auch wenn das Zimmer zufällig die
 * richtige Temperatur hat.
 *
 * **Mehrere Pillen, nicht eine.** Ein Gerät kann mehrere Fehler zugleich
 * tragen, und das ist der Normalfall: sieben der zehn Geräte vom 15.12.
 * sind ohne Rückplatte **und** nicht eingemessen, weil ein Vicki ohne
 * Rückplatte nichts hat, wogegen er einmessen könnte. Eine Vorrangregel
 * hätte dem Hausmeister die Hälfte des Befundes verschwiegen.
 *
 * Quelle ist `device.hardware_fehler` aus dem Device-Response — kein
 * eigener API-Call, prop-getrieben wie `BatteryBadge` und `ValveHintBadge`.
 * Das Urteil kommt vollständig aus dem Backend
 * (`services/geraete_fehler.py`); das Frontend baut **keine** Schwellen
 * nach. Die Grenzen stehen in den Settings und sind pro Haus verstellbar —
 * eine Zahl im Text wäre eine zweite Wahrheit, die beim ersten
 * Nachjustieren still falsch wird (§5.77). Was im Hinweistext an Zahlen
 * steht, sind **gemessene** Werte, keine Grenzen.
 *
 * | Fehler | Anzeige | Farbe |
 * |---|---|---|
 * | `nicht_montiert`       | Nicht montiert       | rot |
 * | `motor_laeuft_leer`    | Motor läuft ins Leere| rot |
 * | `nicht_eingemessen`    | Nicht eingemessen    | gelb |
 * | `ventil_oeffnet_nicht` | Ventil öffnet nicht  | gelb |
 * | `ventil_schliesst_nicht`| Ventil schließt nicht| rot |
 *
 * **Rot folgt dem Schaden, nicht der Dringlichkeit des Handgriffs** — wie
 * bei `ValveHintBadge`. „Nicht montiert" und „Motor läuft ins Leere"
 * heißen: das Gerät regelt gar nicht, das Zimmer hängt an der Rücklauf-
 * Temperatur. „Nicht eingemessen" und „Ventil öffnet nicht" kosten Komfort
 * in einem Zimmer.
 *
 * **Kein Quittier-Häkchen, keine Mail, keine eigene Seite.** Die Fehler
 * verschwinden von selbst, sobald die Bedingung im Fenster nicht mehr gilt
 * — bei der Rückplatte schon mit der ersten Meldung, die sie wieder
 * meldet. Wer aufsteckt, soll das sehen und nicht 24 Stunden warten.
 */

import type { GeraeteFehler } from "@/lib/api/types";

type Variant = "compact" | "detailed";

interface HardwareFehlerBadgeProps {
  fehler: GeraeteFehler[] | null | undefined;
  /** Stunden seit der letzten Meldung mit Rückplatte (`device.stunden_ohne_rueckplatte`). */
  stundenOhneRueckplatte?: number | null;
  /** Anteil der Messmeldungen mit Motor-Leerlauf (`device.leerlauf_anteil_pct`). */
  leerlaufAnteilPct?: number | null;
  /** Zuletzt gemeldete Motorstellung und -bereich, für den Hinweistext. */
  motorPosition?: number | null;
  motorRange?: number | null;
  variant?: Variant;
}

/** Was der Hinweistext zur Verfügung hat — alles schon formatiert. */
interface HintDaten {
  stunden: string | null;
  anteil: string | null;
  stellung: string | null;
}

interface FehlerConfig {
  label: string;
  icon: string;
  badgeClass: string;
  hint: (daten: HintDaten) => string;
}

/**
 * Die Reihenfolge, in der die Pillen erscheinen — die der **Diagnose**,
 * nicht eine Rangfolge: erst sitzt das Gerät, dann ist es eingemessen,
 * dann fährt der Motor gegen etwas, dann stimmt die Richtung.
 *
 * Sie steht hier und nicht im Backend-Ergebnis, obwohl der Dienst dieselbe
 * Reihenfolge liefert. Das ist Absicht: die Anzeige soll stabil sein, auch
 * wenn jemand im Dienst eine Regel verschiebt — und ein Test hält beide
 * gegeneinander.
 */
/**
 * Die Reihenfolge der Pillen — und sie ist die der Diagnose, keine
 * Rangfolge: erst sitzt das Gerät, dann ist es eingemessen, dann fährt der
 * Motor gegen etwas, dann stimmt die Richtung. Wer die Liste von oben
 * liest, liest sie in der Reihenfolge, in der er am Heizkörper vorgeht.
 *
 * **``nicht_montiert`` fehlt hier mit Absicht.** Diesen Befund zeigt die
 * Montage-Pille selbst (``HardwareStatusBadge``), die dafür
 * ``stundenOhneRueckplatte`` bekommt — der Auftrag vom 15.12.2026 sagt
 * „Nicht montiert **statt** Montiert", nicht „zusätzlich zu". Eine zweite
 * rote Pille neben einer grünen „Montiert" wäre ein Widerspruch auf dem
 * Bildschirm, den der Hausmeister auflösen müsste.
 *
 * Aus der **API** ist der Fehler deshalb nicht verschwunden: er steht
 * weiter in ``hardware_fehler``, zählt in die Auswahl „Ventil prüfen" und
 * in die Kachel. Nur die Darstellung liegt woanders.
 */
const REIHENFOLGE: GeraeteFehler[] = [
  "nicht_eingemessen",
  "motor_laeuft_leer",
  "ventil_oeffnet_nicht",
  "ventil_schliesst_nicht",
];

const CONFIG: Record<GeraeteFehler, FehlerConfig> = {
  nicht_montiert: {
    label: "Nicht montiert",
    icon: "link_off",
    badgeClass: "bg-danger-soft text-danger",
    // Die gemessene Zahl steht im Satz, die Schwelle nicht: wer den
    // Hinweis sieht, will wissen, wie lange schon — die Grenze ist
    // verstellbar und gehört nicht in den Text (§5.77).
    hint: ({ stunden }) =>
      `Gerät meldet${stunden ? ` seit ${stunden}` : ""} ohne Rückplatte. ` +
      `Aufstecken und einrasten lassen; der Hinweis verschwindet mit der ` +
      `ersten Meldung, die die Rückplatte wieder meldet.`,
  },
  nicht_eingemessen: {
    label: "Nicht eingemessen",
    icon: "straighten",
    badgeClass: "bg-warning-soft text-warning",
    hint: () =>
      `Gerät meldet keinen gültigen Motorbereich. Solange das so ist, sagt ` +
      `die gemeldete Ventilöffnung nichts aus. Meist Folge einer fehlenden ` +
      `Rückplatte; sonst neu einmessen lassen.`,
  },
  motor_laeuft_leer: {
    label: "Motor läuft ins Leere",
    icon: "settings_motion_mode",
    badgeClass: "bg-danger-soft text-danger",
    hint: ({ anteil, stellung }) =>
      `Motor meldet${anteil ? ` in ${anteil} der Meldungen` : ""} zu geringe ` +
      `Last${stellung ? `, Stellung ${stellung}` : ""} — er fährt gegen nichts. ` +
      `Sitz auf dem Ventil prüfen, Adapter kontrollieren.`,
  },
  ventil_oeffnet_nicht: {
    label: "Ventil öffnet nicht",
    icon: "ac_unit",
    badgeClass: "bg-warning-soft text-warning",
    hint: ({ stellung }) =>
      `Motor steht seit 24 Stunden ganz zu${stellung ? ` (${stellung})` : ""}, ` +
      `das Zimmer bleibt trotzdem unter seinem Sollwert. Ventilstift ` +
      `klemmt oder der Motor fährt nicht.`,
  },
  ventil_schliesst_nicht: {
    label: "Ventil schließt nicht",
    icon: "heat",
    badgeClass: "bg-danger-soft text-danger",
    hint: ({ stellung }) =>
      `Motor steht seit 24 Stunden ganz offen${stellung ? ` (${stellung})` : ""}, ` +
      `das Zimmer liegt trotzdem über seinem Sollwert. Ventil fährt nicht ` +
      `zu — Energie läuft gegen das Fenster.`,
  },
};

/**
 * Formatiert die Stundenzahl, und zwar **total**: kein Eingabewert kann
 * werfen.
 *
 * Dieselbe Totalität wie `formatDelta` in `valve-hint-badge.tsx`, aus
 * demselben Anlass: am 07.10.2026 hat ein `Decimal`-Feld, das als
 * JSON-String ankam, mit `TypeError: a.toFixed is not a function` die
 * ganze Geräteseite mitgenommen. Der Typ sagt `number | null` — aber ein
 * Typ ist eine Behauptung über fremde Daten, keine Zusicherung. Geprüft
 * wird deshalb auf `typeof === "number"` und nicht auf die Abwesenheit von
 * `null`.
 *
 * Ab 48 Stunden in Tagen: „73,2 Stunden" liest niemand, „3 Tage" schon.
 */
function formatStunden(h: unknown): string | null {
  if (typeof h !== "number" || !Number.isFinite(h) || h < 0) return null;
  if (h >= 48) return `${Math.floor(h / 24)} Tagen`;
  return `${h.toFixed(1).replace(".", ",")} Stunden`;
}

/** „91 %" — total wie `formatStunden`, aus demselben Grund. */
function formatAnteil(p: unknown): string | null {
  if (typeof p !== "number" || !Number.isFinite(p)) return null;
  return `${Math.round(p)} %`;
}

/**
 * „0 von 492" — die Motorstellung als gemessenes Zahlenpaar.
 *
 * Bewusst **nicht** in Prozent umgerechnet: genau diese Umrechnung ist der
 * Grund, warum die Regeln seit dem 15.12.2026 auf der Stellung urteilen
 * und nicht auf der Öffnung. Bei `motor_range = 0` ist der Prozentwert
 * eine Zahl ohne Bedeutung, und ein Hinweistext soll nicht dieselbe Falle
 * aufstellen, die die Regel gerade verlassen hat.
 */
function formatStellung(position: unknown, range: unknown): string | null {
  if (typeof position !== "number" || !Number.isFinite(position)) return null;
  if (typeof range !== "number" || !Number.isFinite(range) || range <= 0) {
    return `${Math.round(position)} (kein gültiger Bereich)`;
  }
  return `${Math.round(position)} von ${Math.round(range)}`;
}

export function HardwareFehlerBadge({
  fehler,
  stundenOhneRueckplatte,
  leerlaufAnteilPct,
  motorPosition,
  motorRange,
  variant = "compact",
}: HardwareFehlerBadgeProps) {
  // Positiv geprüft statt als Ausschlussliste, und das ist nicht Kosmetik:
  // ein Wert, den diese Fassung nicht kennt — eine neue Regel im Backend,
  // ein veralteter Mock, eine Antwort ohne das Feld — darf die Geräteliste
  // nicht abschießen. Derselbe Fehler ist im `ValveHintBadge` schon einmal
  // passiert und hat fünf Bestands-Specs rot gemacht.
  //
  // `Array.isArray` steht davor, weil `hardware_fehler` aus fremden Daten
  // kommt: ein Mock ohne das Feld liefert `undefined`, und `.includes` auf
  // `undefined` nimmt die ganze Zeile mit.
  const vorhanden = Array.isArray(fehler) ? fehler : [];
  const anzuzeigen = REIHENFOLGE.filter((f) => vorhanden.includes(f));
  if (anzuzeigen.length === 0) {
    return null;
  }

  const daten: HintDaten = {
    stunden: formatStunden(stundenOhneRueckplatte),
    anteil: formatAnteil(leerlaufAnteilPct),
    stellung: formatStellung(motorPosition, motorRange),
  };

  const pillen = anzuzeigen.map((f) => {
    const config = CONFIG[f];
    const hint = config.hint(daten);
    const pill = (
      <span
        key={f}
        className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-sm text-xs font-medium w-fit ${config.badgeClass}`}
        title={variant === "compact" ? hint : undefined}
      >
        <span
          className="material-symbols-outlined"
          aria-hidden
          style={{ fontSize: 14 }}
        >
          {config.icon}
        </span>
        {config.label}
      </span>
    );
    if (variant !== "detailed") return pill;
    return (
      <div key={f} className="flex flex-col gap-0.5">
        {pill}
        <span className="text-xs text-text-tertiary">{hint}</span>
      </div>
    );
  });

  return (
    <div
      className={
        variant === "detailed" ? "flex flex-col gap-2" : "flex flex-wrap gap-1"
      }
      role="status"
      data-testid="hardware-fehler"
    >
      {pillen}
    </div>
  );
}

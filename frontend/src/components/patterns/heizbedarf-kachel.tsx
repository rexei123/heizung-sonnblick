"use client";

/**
 * Die Hauptzahl „Heizbedarf" als Kachel (08.12.2026).
 *
 * **Warum es diese Datei gibt.** Bis zum 08.12.2026 stand in drei
 * Unterreitern dieselbe Rohzahl in drei eigenen Kacheln: der
 * Heizbedarf-Index in „Ventilstunden-%", auf Produktion `464177`. Die
 * Zahl ist richtig und unlesbar — sie summiert über Geräte **und** Zeit,
 * wächst also mit jedem Thermostat und jedem Tag Fenster, und zwei
 * Fenster verschiedener Länge sind damit nicht vergleichbar.
 *
 * Gezeigt wird deshalb die **mittlere Ventilöffnung in Prozent**. Sie hat
 * einen Bezug (0 bis 100), hängt nicht an der Zahl der Geräte und ist
 * zwischen Fenstern vergleichbar. Die Rohzahl bleibt in der Antwort und
 * in der CSV — wer nachrechnet, braucht sie; wer die Seite ansieht,
 * nicht.
 *
 * **Eine Kachel für alle drei Unterreiter.** Haus, „Wetter und Energie"
 * und Vergleich zeigen denselben Wert; drei Kopien wären drei Formeln,
 * von denen eine anders rundet (§5.53).
 *
 * **Gerechnet wird im Backend.** Veränderung, Volllaststunden und die
 * Zähler kommen aus `HeizbedarfRead`. Hier wird nur dargestellt.
 *
 * **Weniger ist grün, mehr ist grau — nie rot.** Weniger Ventilöffnung
 * ist nicht immer besser: bei Funkausfall ist sie auch kleiner, und bei
 * Kälte ist mehr richtig. Rot wäre ein Urteil über eine Zahl, die eine
 * Beobachtung ist (Spezifikation vom 08.12.2026).
 */

import type { Heizbedarf } from "@/lib/api/analyse";
import { formatCalendarDate } from "@/lib/format";

/** Die Beschriftung. Steht hier, damit alle drei Reiter dieselbe nehmen. */
export const HEIZBEDARF_BEZEICHNUNG = "Heizbedarf";

/**
 * Der eine Satz Erklärung aus der Spezifikation.
 *
 * Er sagt, was die Zahl **nicht** ist. Der Index hieß nie kWh, und die
 * Volllaststunden sind erst recht kein Verbrauch — sie sind dieselbe
 * Öffnung, anders aufgeschrieben.
 */
export const HEIZBEDARF_ERKLAERUNG =
  "Vergleichswert, kein Verbrauch: so lange müsste ein Ventil ganz offen " +
  "stehen, um über den Tag dieselbe mittlere Öffnung zu ergeben.";

/** „26,6 %", oder „–" für „keine Ventildaten" (und nie „0 %"). */
export function ventilProzent(wert: number | null, stellen = 1): string {
  if (wert === null) return "–";
  return `${wert.toFixed(stellen).replace(".", ",")} %`;
}

/** „2,1" — Betrag mit Dezimalkomma, das Vorzeichen trägt der Pfeil. */
function betrag(wert: number, stellen = 1): string {
  return Math.abs(wert).toFixed(stellen).replace(".", ",");
}

/**
 * Die Hauptzahl mit Vergleich, Tooltip und (später) Einordnung.
 *
 * Die Kachel sieht aus wie die `Kennzahl`-Kacheln daneben — dieselbe
 * Fläche, dieselben Abstände —, hat aber mehr Teile, und die gehören
 * zusammen: Zahl, Veränderung, Vergleichswert.
 */
export function HeizbedarfKachel({
  heizbedarf,
  testId = "heizbedarf",
}: {
  heizbedarf: Heizbedarf;
  testId?: string;
}) {
  return (
    <div className="bg-surface-alt rounded-md p-3" data-testid={testId}>
      <p className="text-text-tertiary text-xs">{HEIZBEDARF_BEZEICHNUNG}</p>
      <p
        className="text-text-primary mt-1 text-xl font-medium tabular-nums"
        data-testid={`${testId}-wert`}
      >
        {ventilProzent(heizbedarf.ventil_mittel_pct)}
      </p>
      <p className="text-text-tertiary text-xs">Ventilöffnung im Mittel</p>
      <Veraenderung heizbedarf={heizbedarf} testId={testId} />
      <Volllast heizbedarf={heizbedarf} testId={testId} />
      <Einordnung heizbedarf={heizbedarf} testId={testId} />
    </div>
  );
}

/**
 * Pfeil und Prozent gegen den Vorzeitraum gleicher Länge.
 *
 * **Ohne Vorzeitraum steht da, dass es keinen gibt** — und nicht „0 %".
 * Ein fehlender Wert und „unverändert" sind zwei verschiedene Auskünfte;
 * das Haus hat im Herbst keine Ventildaten, und ein grauer Nullpfeil
 * wäre dort eine Behauptung.
 *
 * Der Pfeil ist `aria-hidden`: er wiederholt, was der Text sagt. Wer
 * vorliest, soll „2,1 % weniger als die 7 Tage davor" hören und nicht
 * „Pfeil nach unten 2,1 Prozent".
 */
function Veraenderung({
  heizbedarf,
  testId,
}: {
  heizbedarf: Heizbedarf;
  testId: string;
}) {
  const v = heizbedarf.veraenderung_pct;
  const zeitraum = `${formatCalendarDate(heizbedarf.von_vorher)} bis ${formatCalendarDate(heizbedarf.bis_vorher)}`;

  if (v === null) {
    return (
      <p
        className="text-text-tertiary mt-2 text-xs"
        data-testid={`${testId}-ohne-vergleich`}
      >
        Für den Vorzeitraum ({zeitraum}) liegen keine Ventildaten vor.
      </p>
    );
  }

  // Grün nur für weniger, Grau für mehr **und** für unverändert. Kein
  // Rot: siehe Dateikopf.
  const weniger = v < 0;
  const gleich = v === 0;
  const symbol = gleich ? "remove" : weniger ? "arrow_downward" : "arrow_upward";
  const farbe = weniger ? "text-success" : "text-text-secondary";
  const satz = gleich
    ? `unverändert gegenüber ${zeitraum}`
    : `${betrag(v)} % ${weniger ? "weniger" : "mehr"} als ${zeitraum}`;

  return (
    <p
      className={`mt-2 flex items-center gap-1 text-xs ${farbe}`}
      data-testid={`${testId}-veraenderung`}
      data-richtung={gleich ? "gleich" : weniger ? "weniger" : "mehr"}
    >
      <span
        className="material-symbols-outlined leading-none"
        aria-hidden
        style={{ fontSize: 16 }}
      >
        {symbol}
      </span>
      <span className="tabular-nums">{satz}</span>
    </p>
  );
}

/**
 * „≈ X h Volllast je Zimmer und Tag".
 *
 * **Sichtbar und nicht nur im Tooltip.** Die Spezifikation nennt sie als
 * Tooltip; der erklärende Satz steht dort auch. Die Zahl selbst bleibt
 * sichtbar, weil ein Tooltip auf dem Tablet an der Rezeption niemand
 * aufklappt — und sie ist der Grund, warum die Prozentzahl überhaupt
 * etwas bedeutet.
 */
function Volllast({
  heizbedarf,
  testId,
}: {
  heizbedarf: Heizbedarf;
  testId: string;
}) {
  const h = heizbedarf.volllast_h_je_zimmer_tag;
  if (h === null) return null;
  return (
    <p
      className="text-text-tertiary mt-1 text-xs"
      title={HEIZBEDARF_ERKLAERUNG}
      data-testid={`${testId}-volllast`}
    >
      ≈ {betrag(h)} h Volllast je Zimmer und Tag
    </p>
  );
}

/**
 * „normal / hoch für diese Kälte" — **vorbereitet, noch ausgeblendet**.
 *
 * Die Einordnung braucht die Energiesignatur: ohne Gerade gibt es kein
 * „normal für diese Kälte", nur eine Vermutung. Solange
 * `einordnung_moeglich` `false` ist, steht hier der Stand („sammelt
 * Daten") und nicht die Einordnung.
 *
 * Der Text der Einordnung selbst kommt, wenn die Signatur steht: er muss
 * aus der Abweichung des Fensters von der Geraden folgen, und die liefert
 * die Antwort heute je **Tag** und nicht je Fenster. Hier steht deshalb
 * der Platz und die Bedingung, nicht eine geratene Einordnung
 * (Paragraph 5.76 — angekündigt ist nicht gezeigt).
 */
function Einordnung({
  heizbedarf,
  testId,
}: {
  heizbedarf: Heizbedarf;
  testId: string;
}) {
  if (!heizbedarf.einordnung_moeglich) {
    return (
      <p
        className="text-text-tertiary mt-1 text-xs"
        data-testid={`${testId}-sammelt-daten`}
      >
        Einordnung „normal für diese Kälte": sammelt noch Daten.
      </p>
    );
  }
  return null;
}

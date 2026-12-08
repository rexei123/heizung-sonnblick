"use client";

/**
 * Die drei Zwischenzustände der Analyse-Unterreiter (08.12.2026).
 *
 * Anlass ist ein Befund des Betreibers: ein Unterreiter zeigte dauerhaft
 * ein graues Rechteck. Was dabei half, war nichts — das Skelett sagt
 * nicht, ob gerade geladen wird, ob das Recht fehlt oder ob die Abfrage
 * gescheitert ist, und es bot keinen Weg zurück.
 *
 * **Drei Zustände, drei Antworten, eine Stelle:**
 *
 * | Zustand | Was erscheint |
 * | --- | --- |
 * | lädt | das Skelett, mit `aria-busy` — und nie als Dauerzustand |
 * | kein Recht | der Satz „Nur für Administratoren" |
 * | Fehler | die Meldung **mit** Knopf „Wiederholen" |
 *
 * **Warum drei kleine Bauteile und nicht ein Wrapper um die Daten.** Ein
 * Wrapper müsste die Daten durchleiten, und damit verliert TypeScript die
 * Einengung von `data` im Erfolgszweig — jeder Unterreiter bräuchte dann
 * eine zweite Prüfung auf `undefined`, die nichts prüft. So bleibt die
 * Verzweigung dort, wo die Daten sind, und geteilt ist nur das Aussehen.
 *
 * Die Unterreiter rufen `refetch()` der eigenen Abfrage. Kein
 * `invalidateQueries` über den ganzen Schlüsselbaum: wer auf
 * „Wiederholen" drückt, will diese Kachel noch einmal, nicht alle.
 */

import { Button } from "@/components/ui/button";

/** Das Ladeskelett. `hoehe` ist eine Tailwind-Klasse (`h-64`, `h-72`). */
export function AnalyseSkelett({ hoehe = "h-72" }: { hoehe?: string }) {
  return (
    <div
      className={`bg-surface-alt mt-4 ${hoehe} animate-pulse rounded`}
      aria-busy="true"
      role="status"
      aria-label="Daten werden geladen"
      data-testid="analyse-skelett"
    />
  );
}

/**
 * Die Abfrage ist gescheitert.
 *
 * `gegenstand` ist das Subjekt des Satzes („Die Tageswerte"), damit die
 * Meldung sagt, was fehlt, und nicht „Ein Fehler ist aufgetreten".
 */
export function AnalyseFehler({
  gegenstand,
  onWiederholen,
}: {
  gegenstand: string;
  onWiederholen: () => void;
}) {
  return (
    <div className="mt-4" data-testid="analyse-fehler">
      <p role="alert" className="text-error text-sm">
        {gegenstand} sind gerade nicht abrufbar.
      </p>
      <Button
        size="sm"
        variant="secondary"
        icon="refresh"
        className="mt-2"
        onClick={onWiederholen}
        data-testid="analyse-wiederholen"
      >
        Wiederholen
      </Button>
    </div>
  );
}

/**
 * Das Recht fehlt.
 *
 * Steht als Satz da und nicht als leere Fläche: eine Kachel, die ohne
 * Begründung verschwindet, ist von einer kaputten nicht zu unterscheiden
 * — und genau das war der Befund („Tipps-Kachel fehlt").
 */
export function AnalyseKeinRecht({ gegenstand }: { gegenstand: string }) {
  return (
    <p
      className="text-text-secondary mt-4 text-sm"
      data-testid="analyse-kein-recht"
    >
      {gegenstand} sehen nur Administratoren.
    </p>
  );
}

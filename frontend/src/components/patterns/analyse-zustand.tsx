"use client";

/**
 * Die Zwischenzustände der Analyse-Unterreiter (08.12.2026).
 *
 * Anlass ist ein Befund des Betreibers: ein Unterreiter zeigte dauerhaft
 * ein graues Rechteck. Was dabei half, war nichts — das Skelett sagt
 * nicht, ob gerade geladen wird oder ob die Abfrage gescheitert ist, und
 * es bot keinen Weg zurück.
 *
 * **Zwei Zustände, zwei Antworten, eine Stelle:**
 *
 * | Zustand | Was erscheint |
 * | --- | --- |
 * | lädt | das Skelett, mit `aria-busy` — und nie als Dauerzustand |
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

/*
 * Hier stand ein drittes Bauteil `AnalyseKeinRecht` („… sehen nur
 * Administratoren"), gebaut am 08.12.2026 und am 09.12.2026 wieder
 * entfernt: sein einziger Nutzer war die Tipps-Kachel, und die ist für
 * einen Mitarbeiter wieder ganz unsichtbar (Entscheidung vom 05.12.,
 * bestätigt am 09.12. — `tipps-kachel.tsx`). Ein Bauteil ohne Nutzer
 * wäre eine Einladung, den Hinweis an anderer Stelle wieder einzubauen.
 */

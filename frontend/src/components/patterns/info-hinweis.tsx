"use client";

/**
 * Ein ⓘ-Symbol, hinter dem ein Erklärtext steht (10.12.2026).
 *
 * **Warum überhaupt verstecken.** Im Unterreiter „Auffälligkeiten"
 * standen über der Liste drei Erklärzeilen — die Schranke der
 * Gruppen-Regeln, der Rechenstand, das Fenster — und in der Tipps-Kachel
 * eine vierte. Zusammen waren das mehr Text über die Liste als Liste.
 * Befund des Betreibers vom 10.12.2026: hinter ein Symbol damit.
 *
 * **Warum kein reiner Tooltip.** Ein `title`-Attribut erscheint nur beim
 * Überfahren mit der Maus: auf dem Telefon gibt es den Text dann nicht,
 * und mit der Tastatur auch nicht. Genau das war der Befund aus §5.57 —
 * eine Spalte, deren Bedeutung ausschliesslich im Tooltip stand, war für
 * Sehende leer und für Screenreader versteckt.
 *
 * Deshalb ist das hier ein **Knopf**: er trägt `title` für die Maus,
 * `aria-label` für die Vorlesehilfe, `aria-expanded` für den Zustand —
 * und ein Klick (oder die Leertaste) zeigt den Text als gewöhnlichen
 * Absatz. Zugeklappt ist die Vorgabe, aufgeklappt ist ein Klick.
 *
 * Der Text steht **nicht** in dieser Datei, sondern dort, wo er gilt:
 * er kommt als `children` und nennt die Zahlen aus der Antwort (§5.77 —
 * eine getippte Schranke ist nach dem ersten Nachjustieren falsch).
 */

import { useId, useState, type ReactNode } from "react";

export function InfoHinweis({
  beschriftung,
  children,
  testId,
}: {
  /** Was der Knopf erklärt — für Tooltip und Vorlesehilfe. */
  beschriftung: string;
  children: ReactNode;
  testId?: string;
}) {
  const [offen, setOffen] = useState(false);
  const id = useId();
  return (
    <span className="inline-flex flex-wrap items-center gap-1">
      <button
        type="button"
        onClick={() => setOffen((v) => !v)}
        aria-expanded={offen}
        aria-controls={id}
        aria-label={beschriftung}
        title={beschriftung}
        className="text-text-tertiary hover:text-text-primary focus-visible:ring-primary inline-flex items-center rounded focus-visible:ring-2 focus-visible:outline-none"
        data-testid={testId}
      >
        <span
          className="material-symbols-outlined text-base leading-none"
          aria-hidden
        >
          info
        </span>
      </button>
      {offen ? (
        <span
          id={id}
          className="text-text-tertiary text-xs"
          data-testid={testId === undefined ? undefined : `${testId}-text`}
        >
          {children}
        </span>
      ) : null}
    </span>
  );
}

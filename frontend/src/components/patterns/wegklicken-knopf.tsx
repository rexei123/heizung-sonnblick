"use client";

/**
 * Das ×, mit dem ein Fall verschwindet (10.12.2026).
 *
 * Vorher stand hier ein Knopf in voller Breite mit dem Wort
 * „Wegklicken", und zwar in jeder Karte und in jeder Kachel-Zeile —
 * zwischen Befund und Vorschlag, also mitten in dem Satz, den man lesen
 * soll. Befund des Betreibers vom 10.12.2026: ein kleines × oben rechts,
 * mit Tooltip.
 *
 * **Icon allein, und das ist hier zulässig.** §5.57 verlangt sichtbaren
 * Text, wo ein Symbol eine *Bedeutung* trägt — eine Spalte, die ohne
 * Beschriftung blind ist. Hier trägt das Symbol eine **Handlung** in der
 * Ecke eines Elements, und für die ist × die Konvention (dieselbe
 * Ausnahme, die §5.57 für Aktionsspalten nennt). Die Handlung steht
 * trotzdem in Worten da, dreifach: `title` für die Maus, `aria-label`
 * für die Vorlesehilfe — und das `aria-label` nennt **den Fall**, nicht
 * nur „Wegklicken", damit eine Liste aus zwölf Karten nicht zwölfmal
 * dasselbe sagt.
 *
 * **Eine Stelle für beide Orte.** Karte und Kachel hatten den Knopf
 * zweimal getippt. Zwei Knöpfe für dieselbe Handlung laufen beim ersten
 * Nachbessern auseinander (§5.53).
 */

export function WegklickenKnopf({
  titel,
  disabled,
  onClick,
  testId,
}: {
  /** Der Titel des Falls — für die Vorlesehilfe. */
  titel: string;
  disabled?: boolean;
  onClick: () => void;
  testId: string;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      title="Wegklicken"
      aria-label={`„${titel}“ wegklicken`}
      className="text-text-tertiary hover:bg-surface-alt hover:text-text-primary focus-visible:ring-primary -mt-1 -mr-1 inline-flex shrink-0 items-center rounded p-1 focus-visible:ring-2 focus-visible:outline-none disabled:cursor-not-allowed disabled:opacity-50"
      data-testid={testId}
    >
      <span
        className="material-symbols-outlined text-lg leading-none"
        aria-hidden
      >
        close
      </span>
    </button>
  );
}

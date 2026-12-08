"use client";

/**
 * Der Knopf „Einstellung öffnen" — eine Form für Karte und Kachel.
 *
 * Die Spezifikation verlangt ihn an zwei Stellen (Teil C für die Karten
 * im Unterreiter, Teil D für die Tipps-Kachel), und beide zeigen denselben
 * Vorschlag. Zwei Umsetzungen hätten zwei Beschriftungen, zwei
 * Abbildungen auf Pfade und zwei Gelegenheiten, die eine zu ändern und die
 * andere zu vergessen (§5.53).
 *
 * **Er öffnet, er stellt nicht.** Das ist der Punkt der Spezifikation
 * („KEINE Änderung aus der Kachel") und gilt für die Karte genauso: der
 * Mensch sieht die Einstellung, mit dem Vorschlag im Kopf, und entscheidet
 * dort. Ein Knopf, der hier den Sollwert setzt, hätte keinen Kontext —
 * und jede Änderung soll eine Spur haben, die man später erklären kann
 * (§0 S3).
 *
 * **Gibt es kein Ziel, gibt es keinen Knopf** und keinen ausgegrauten
 * Platzhalter. Ein toter Knopf sieht aus wie ein Weg (§5.79); der
 * Vorschlagssatz nennt in diesen Fällen den Handgriff — Heizkurve,
 * Vorlauf, ein Blick ins Diagramm.
 */

import Link from "next/link";

import type { Vorschlag } from "@/lib/api/analyse";
import { zielPfad } from "@/lib/analyse/ziel";

export function EinstellungOeffnen({
  vorschlag,
  testId,
}: {
  vorschlag: Vorschlag;
  /** Eigene Marke je Fundstelle — Karte und Kachel sind zwei Prüfungen. */
  testId: string;
}) {
  const pfad = zielPfad(vorschlag);
  if (pfad === null) return null;
  return (
    <Link
      /* Zusammengesetzt als Zeichenkette und hier eingehängt: die
         typisierten Routen von Next lösen `/zimmer/[id]` aus einem Objekt
         nicht auf, sondern hängen die Kennung als Abfrage an (§5.16).
         Dieselbe Form wie in `analyse-ventile.tsx` und `zimmer/page.tsx`. */
      href={pfad as never}
      className="text-primary inline-flex items-center gap-1 text-sm hover:underline"
      data-testid={testId}
      /* Das Ziel in der Beschriftung für den Screenreader: „Einstellung
         öffnen" allein ist in einer Liste mit zehn Karten zehnmal
         derselbe Text (§5.57 — eine Marke ohne Kontext ist blind). */
      aria-label={
        vorschlag.ziel
          ? `Einstellung öffnen: ${vorschlag.ziel}`
          : "Einstellung öffnen"
      }
    >
      Einstellung öffnen
      <span className="material-symbols-outlined text-base" aria-hidden>
        arrow_forward
      </span>
    </Link>
  );
}

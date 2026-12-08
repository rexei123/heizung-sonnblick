"use client";

/**
 * Die Tipps-Kachel des Dashboards (Spezifikation D, 05.12.2026).
 *
 * Höchstens drei Vorschläge, jeder seit mehreren Tagen bestehend, jeder
 * mit Ziel und Wertepaar. Die Zahlen dazu stehen in der Antwort — die
 * Kachel schreibt weder „drei" noch „drei Tage" in ihren Text (§5.77).
 *
 * **Drei Wege je Zeile**, und keiner davon verstellt etwas (Spezifikation
 * D, nachgezogen am 06.12.2026): „Einstellung öffnen" führt auf die Seite
 * der betroffenen Einstellung, „Details" in den Unterreiter
 * „Auffälligkeiten", „Wegklicken" blendet den Fall aus — über **dieselbe**
 * Funktion und mit demselben Zahlenstand wie im Reiter, damit auch
 * derselbe Audit-Eintrag entsteht und das Wiederkommen an derselben
 * Bedingung hängt (`wegklicken`, `Wegklickbar`).
 *
 * Kein **Zurückholen** hier. Weggeklickte Fälle sieht man im Reiter, über
 * den Filter; die Kachel zeigt drei Zeilen und ist kein Verwaltungsort.
 * Der Rückweg existiert — nur nicht auf dem Dashboard.
 *
 * **Sie ändert nichts.** Kein Knopf hier stellt einen Sollwert. Ein Tipp
 * ist ein Satz und ein Ziel; wer ihn umsetzt, tut das an der Stelle, die
 * dafür da ist, und „Einstellung öffnen" bringt ihn dorthin. Eine Kachel,
 * die aus dem Vorbeigehen die Heizung verstellt, ist genau die Bedienung,
 * die man hinterher nicht erklären kann (§0 S3 — jede Änderung soll eine
 * Spur haben, und ein Klick auf dem Dashboard hat keinen Kontext).
 *
 * **Nur für den Betreiber.** Der Endpunkt ist `require_admin`, und das
 * ist nicht Vorsicht, sondern Zuständigkeit: ein Tipp schlägt vor, eine
 * **Einstellung des Hauses** zu ändern. Ein Mitarbeiter, der das auf dem
 * Dashboard liest, liest einen Auftrag, den er nicht geben kann — die
 * Liste im Reiter Analyse sieht er weiterhin.
 *
 * **Nichts Rotes.** Die Kachel ist keine Warnung. Sie verschwindet
 * vollständig, wenn es nichts zu sagen gibt — und ebenso, wenn der Abruf
 * scheitert: eine Fehlermeldung an dieser Stelle wäre ein Alarm über eine
 * Empfehlung, und das Dashboard hat Kacheln, bei denen Rot etwas bedeutet.
 *
 * Ein **gescheitertes Wegklicken** ist davon ausgenommen und steht als
 * Satz da. Der Unterschied ist die Ursache: ein stiller Abruf, der nicht
 * geht, betrifft die Kachel; ein Klick, der nicht wirkt, betrifft den
 * Menschen, der gerade geklickt hat. Ohne Meldung hätte er eine Zeile
 * angeklickt, die bleibt, und keinen Grund dafür (§5.79).
 *
 * **Keine Links in die Zimmer.** Ein Tipp nennt sein Ziel als Text
 * („Zimmer 12a", „Etage 2"); die betroffenen Zimmer stehen als Links im
 * Reiter, nicht hier — die Kachel ist eine Zusammenfassung und keine
 * Liste. Der Weg zur Einstellung geht über die Marke in der Antwort, nie
 * über diesen Text (`lib/analyse/ziel.ts`).
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";

import { EinstellungOeffnen } from "@/components/patterns/einstellung-oeffnen";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/contexts/auth-context";
import { fetchTipps, wegklicken, type Tipp } from "@/lib/api/analyse";
import { fehlerText } from "@/lib/api/fehler";
import { darfKonfigurationAendern } from "@/lib/auth/rechte";

/** Dorthin führen „Details" und „Alle Auffälligkeiten". */
const REITER = "/analyse?unterreiter=auffaelligkeiten";

/** Das Wertepaar, oder nichts — eine erfundene Zahl wäre schlimmer. */
function wertepaar(alt: number | null, neu: number | null): string | null {
  if (alt === null || neu === null) return null;
  const f = (w: number) => `${w.toFixed(1).replace(".", ",")} °C`;
  return `${f(alt)} → ${f(neu)}`;
}

export function TippsKachel() {
  const { user } = useAuth();
  /**
   * Das Recht entscheidet **vor** dem Abruf.
   *
   * `darfKonfigurationAendern` und nicht ein neues Prädikat: die Frage
   * ist dieselbe, die der Endpunkt stellt — darf diese Person
   * Einstellungen des Hauses ändern. Ohne das Gate würde ein Mitarbeiter
   * eine 403 holen, die niemand sieht, und die Kachel wäre trotzdem leer.
   */
  const darf = darfKonfigurationAendern(user);

  const { data } = useQuery({
    queryKey: ["analyse", "tipps"],
    queryFn: fetchTipps,
    enabled: darf,
  });

  const queryClient = useQueryClient();
  const [fehler, setFehler] = useState<string | null>(null);
  const weg = useMutation({
    mutationFn: wegklicken,
    onSuccess: () => {
      setFehler(null);
      // **Beide** Listen. Der Fall verschwindet aus der Kachel und ist im
      // Reiter ab jetzt nur noch über den Filter zu sehen; wer beide offen
      // hat, sähe sonst zwei Wahrheiten über denselben Fall (§5.53).
      void queryClient.invalidateQueries({ queryKey: ["analyse", "tipps"] });
      void queryClient.invalidateQueries({
        queryKey: ["analyse", "auffaelligkeiten"],
      });
    },
    onError: (err) => setFehler(fehlerText(err)),
  });

  // Kein Ladeskelett: eine Kachel, die erst erscheint und dann wieder
  // verschwindet, lässt das Raster springen. Sie ist entweder da oder
  // nicht — und „noch nicht geladen" ist für einen Vorschlag kein Zustand,
  // den jemand sehen muss.
  if (!darf || data === undefined || data.tipps.length === 0) return null;

  return (
    <section
      className="border-border bg-surface mt-6 rounded-lg border p-4 sm:p-6"
      data-testid="tipps-kachel"
    >
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-text-primary flex items-center gap-2 text-lg font-medium">
            <span
              className="material-symbols-outlined text-primary text-xl leading-none"
              aria-hidden
            >
              lightbulb
            </span>
            Tipps
          </h2>
          <p className="text-text-secondary mt-1 text-sm">
            Höchstens {data.hoechstzahl}, und nur was seit mindestens{" "}
            {data.min_tage_folge} Tagen in Folge besteht. Vorschläge — die
            Kachel ändert nichts.
          </p>
        </div>
        <Link
          href={REITER as never}
          className="text-primary text-sm hover:underline"
          data-testid="tipps-kachel-alle"
        >
          Alle Auffälligkeiten
        </Link>
      </header>

      {fehler !== null ? (
        <p
          role="alert"
          className="text-error mt-3 text-sm"
          data-testid="tipps-kachel-fehler"
        >
          {fehler}
        </p>
      ) : null}

      <ul className="mt-4 space-y-3">
        {data.tipps.map((t) => (
          <Zeile
            key={`${t.regel}:${t.schluessel}`}
            tipp={t}
            arbeitet={weg.isPending}
            onWegklicken={(tipp) => weg.mutate(tipp)}
          />
        ))}
      </ul>
    </section>
  );
}

function Zeile({
  tipp,
  arbeitet,
  onWegklicken,
}: {
  tipp: Tipp;
  arbeitet: boolean;
  onWegklicken: (tipp: Tipp) => void;
}) {
  const paar = wertepaar(tipp.vorschlag.alt, tipp.vorschlag.neu);
  return (
    <li
      className="border-border border-t pt-3 first:border-t-0 first:pt-0"
      data-testid="tipps-kachel-zeile"
      data-regel={tipp.regel}
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-text-primary text-sm font-medium">{tipp.titel}</p>
          <p className="text-text-secondary mt-1 text-sm">{tipp.befund}</p>
        </div>
        <Button
          size="sm"
          variant="secondary"
          disabled={arbeitet}
          onClick={() => onWegklicken(tipp)}
          aria-label={`„${tipp.titel}“ wegklicken`}
          data-testid="tipps-kachel-wegklicken"
        >
          <span className="material-symbols-outlined text-base" aria-hidden>
            close
          </span>
          Wegklicken
        </Button>
      </div>
      <p className="text-text-secondary mt-1 text-sm">
        {tipp.vorschlag.ziel ? (
          <span className="text-text-primary font-medium">
            {tipp.vorschlag.ziel}:{" "}
          </span>
        ) : null}
        {tipp.vorschlag.text}
      </p>
      {paar ? (
        <p
          className="text-text-primary mt-1 text-sm"
          data-testid="tipps-kachel-wertepaar"
        >
          {paar}
        </p>
      ) : null}
      {tipp.tage_in_folge !== null ? (
        <p className="text-text-tertiary mt-1 text-xs">
          {tipp.tage_in_folge === 1
            ? "seit 1 Tag"
            : `seit ${tipp.tage_in_folge} Tagen`}
        </p>
      ) : null}
      <div className="mt-2 flex flex-wrap items-center gap-4">
        <EinstellungOeffnen
          vorschlag={tipp.vorschlag}
          testId="tipps-kachel-einstellung"
        />
        <Link
          href={REITER as never}
          className="text-text-secondary text-sm hover:underline"
          data-testid="tipps-kachel-details"
          aria-label={`Details zu „${tipp.titel}“ im Reiter Analyse`}
        >
          Details
        </Link>
      </div>
    </li>
  );
}

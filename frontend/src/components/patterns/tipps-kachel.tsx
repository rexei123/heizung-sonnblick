"use client";

/**
 * Die Tipps-Kachel des Dashboards (Spezifikation D, 05.12.2026).
 *
 * Höchstens drei Vorschläge, jeder seit mehreren Tagen bestehend, jeder
 * mit Ziel und Wertepaar. Die Zahlen dazu stehen in der Antwort — die
 * Kachel schreibt weder „drei" noch „drei Tage" in ihren Text (§5.77).
 *
 * **Sie ändert nichts.** Kein Knopf hier stellt einen Sollwert. Ein Tipp
 * ist ein Satz und ein Ziel; wer ihn umsetzt, tut das an der Stelle, die
 * dafür da ist. Eine Kachel, die aus dem Vorbeigehen die Heizung
 * verstellt, ist genau die Bedienung, die man hinterher nicht erklären
 * kann (§0 S3 — jede Änderung soll eine Spur haben, und ein Klick auf dem
 * Dashboard hat keinen Kontext).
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
 * **Keine Links in die Zimmer.** Ein Tipp nennt sein Ziel als Text
 * („Zimmer 12a", „Etage 2"), nicht als `room_id`; ein Link daraus wäre
 * geraten. Der Weg führt deshalb in den Reiter Analyse, wo die ganze
 * Liste steht — ein statischer Pfad, kein zusammengesetzter (§5.16 wäre
 * hier gar nicht anwendbar, weil es keine Kennung gibt).
 */

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";

import { useAuth } from "@/contexts/auth-context";
import { fetchTipps, type Tipp } from "@/lib/api/analyse";
import { darfKonfigurationAendern } from "@/lib/auth/rechte";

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
          href="/analyse"
          className="text-primary text-sm hover:underline"
          data-testid="tipps-kachel-alle"
        >
          Alle Auffälligkeiten
        </Link>
      </header>

      <ul className="mt-4 space-y-3">
        {data.tipps.map((t) => (
          <Zeile key={`${t.regel}:${t.schluessel}`} tipp={t} />
        ))}
      </ul>
    </section>
  );
}

function Zeile({ tipp }: { tipp: Tipp }) {
  const paar = wertepaar(tipp.vorschlag.alt, tipp.vorschlag.neu);
  return (
    <li
      className="border-border border-t pt-3 first:border-t-0 first:pt-0"
      data-testid="tipps-kachel-zeile"
      data-regel={tipp.regel}
    >
      <p className="text-text-primary text-sm font-medium">{tipp.titel}</p>
      <p className="text-text-secondary mt-1 text-sm">{tipp.befund}</p>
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
    </li>
  );
}

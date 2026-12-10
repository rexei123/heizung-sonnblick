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
 * **Einstellung des Hauses** zu ändern. Für einen Mitarbeiter ist die
 * Kachel **gar nicht da** — kein Rahmen, keine Überschrift, kein
 * Hinweis; die Liste im Reiter Analyse sieht er weiterhin. Die Anfrage
 * geht nicht hinaus (`enabled: darf`).
 *
 * Diese Stelle hat am 08.12.2026 kurz einen Hinweis getragen („Tipps
 * sehen nur Administratoren"), und der Betreiber hat ihn am 09.12.2026
 * wieder gestrichen: die Entscheidung vom 05.12. steht. Ein Mitarbeiter
 * soll nicht lesen, dass es hier etwas gibt, das ihm nicht gehört — ein
 * Hinweis auf eine Zuständigkeit ist für ihn keine Information, sondern
 * eine Tür ohne Griff. Der Zweck des Hinweises (einen Ausfall von
 * „nichts vorzuschlagen" unterscheidbar machen) bleibt erfüllt, aber
 * dort, wo er hingehört: beim **Betreiber**, der die Kachel sieht
 * (Fehlerzweig mit „Wiederholen", unten).
 *
 * **Nichts Rotes.** Die Kachel ist keine Warnung. Sie verschwindet
 * vollständig, solange sie lädt. Ein **gescheiterter Abruf** steht seit
 * dem 08.12.2026 als Satz mit „Wiederholen" da und nicht als Leerstelle:
 * vorher war ein Ausfall von „es gibt nichts vorzuschlagen" nicht zu
 * unterscheiden, und das war der Befund des Betreibers. Der Satz ist
 * trotzdem kein Alarm — kein Rot, keine Glocke.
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
import { useState, type ReactNode } from "react";

import { EinstellungOeffnen } from "@/components/patterns/einstellung-oeffnen";
import { AnalyseFehler } from "@/components/patterns/analyse-zustand";
import { InfoHinweis } from "@/components/patterns/info-hinweis";
import { WegklickenKnopf } from "@/components/patterns/wegklicken-knopf";
import { useAuth } from "@/contexts/auth-context";
import { fetchTipps, wegklicken, type Tipp } from "@/lib/api/analyse";
import { fehlerText } from "@/lib/api/fehler";
import { darfKonfigurationAendern } from "@/lib/auth/rechte";
import { formatTemperature } from "@/lib/format";

/** Dorthin führen „Details" und „Alle Auffälligkeiten". */
const REITER = "/analyse?unterreiter=auffaelligkeiten";

/** Das Wertepaar, oder nichts — eine erfundene Zahl wäre schlimmer. */
function wertepaar(alt: number | null, neu: number | null): string | null {
  if (alt === null || neu === null) return null;
  // Dieselbe Funktion wie in der Karte (`lib/format`): das Dezimalkomma
  // gehört an eine Stelle, nicht in jede Komponente (10.12.2026).
  return `${formatTemperature(alt)} → ${formatTemperature(neu)}`;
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

  const { data, isError, refetch } = useQuery({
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

  /**
   * Fünf Gründe, die Kachel nicht zu füllen — und früher ein Bild für
   * alle: keines (behoben am 08.12.2026).
   *
   * Hier stand `if (!darf || data === undefined || data.tipps.length === 0)
   * return null`. Für den Betreiber heißt das: die Kachel „fehlt", und
   * ob die Abfrage gescheitert ist oder es gerade nichts vorzuschlagen
   * gibt, ist nicht zu unterscheiden. Genau so gemeldet am 08.12.2026.
   *
   * | Zustand | Was erscheint |
   * | --- | --- |
   * | kein Recht | **nichts** — für einen Mitarbeiter gibt es die Kachel nicht |
   * | Fehler | Meldung **mit** „Wiederholen" |
   * | lädt | nichts (siehe unten) |
   * | noch nicht gerechnet | der Satz, der **das** sagt (09.12.2026) |
   * | nichts vorzuschlagen | der Satz, der das sagt |
   *
   * Die erste Zeile ist die Ausnahme von der Regel „jeder Zustand hat
   * ein Bild", und sie ist gewollt: ein fehlendes Recht ist kein
   * Zustand **dieser Kachel**, sondern eine Aussage darüber, wessen
   * Dashboard das ist. Unterscheidbar sein muss ein Ausfall, und das ist
   * er — für die Person, die die Kachel überhaupt sieht.
   *
   * **Beim Laden weiter nichts.** Eine Kachel, die erscheint und wieder
   * verschwindet, lässt das Raster des Dashboards springen; „noch nicht
   * geladen" ist für einen Vorschlag kein Zustand, den jemand sehen
   * muss. Dauerhaft werden kann dieser Zustand nicht — die Abfrage
   * bricht nach 15 s ab (`lib/api/client.ts`) und landet dann im
   * Fehlerzweig darüber.
   */
  if (!darf) return null;
  if (isError) {
    return (
      <KachelRahmen>
        <AnalyseFehler
          gegenstand="Die Tipps"
          onWiederholen={() => void refetch()}
        />
      </KachelRahmen>
    );
  }
  if (data === undefined) return null;
  /**
   * Fünfter Grund seit dem 09.12.2026: **noch nicht gerechnet.**
   *
   * Die Tipps kommen aus demselben Schnappschuss wie der Unterreiter
   * (`berechnet_am === null` heißt „der Hintergrund-Auftrag war noch
   * nicht dran"). Ohne diesen Zweig stünde hier „Zurzeit kein Vorschlag"
   * — eine Aussage über das Haus, wo es eine über den Rechenstand sein
   * muss. Das ist derselbe Unterschied wie bei den wartenden Regeln
   * (§5.79).
   */
  if (data.berechnet_am === null) {
    return (
      <KachelRahmen>
        <p
          className="text-text-secondary mt-4 text-sm"
          data-testid="tipps-kachel-wird-berechnet"
        >
          Die Vorschläge werden gerade berechnet. Das läuft im Hintergrund;
          spätestens in einer halben Stunde steht hier etwas.
        </p>
      </KachelRahmen>
    );
  }
  if (data.tipps.length === 0) {
    return (
      <KachelRahmen>
        <p
          className="text-text-secondary mt-4 text-sm"
          data-testid="tipps-kachel-leer"
        >
          Zurzeit kein Vorschlag — es besteht nichts seit mindestens{" "}
          {data.min_tage_folge} Tagen in Folge.
        </p>
      </KachelRahmen>
    );
  }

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
            {/* Die Erklärzeile stand als eigener Absatz unter der
                Überschrift und war länger als die Tipps selbst; sie steht
                seit dem 10.12.2026 hinter dem Symbol. Die Zahlen kommen
                weiter aus der Antwort (§5.77). */}
            <InfoHinweis
              beschriftung="Was in dieser Kachel steht"
              testId="tipps-kachel-erklaerung"
            >
              Höchstens {data.hoechstzahl}, und nur was seit mindestens{" "}
              {data.min_tage_folge} Tagen in Folge besteht. Vorschläge — die
              Kachel ändert nichts.
            </InfoHinweis>
          </h2>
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

/**
 * Die Hülle der Kachel ohne ihren Inhalt.
 *
 * Damit die Zustände oben dieselbe Überschrift und denselben Rand
 * tragen: eine Kachel, die je Zustand anders aussieht, liest sich wie
 * verschiedene Dinge. Die Erklärzeile unter der Überschrift gehört
 * **nicht** hierher — sie nennt `hoechstzahl` und `min_tage_folge` aus
 * der Antwort, und die gibt es in den anderen Zuständen nicht.
 */
function KachelRahmen({ children }: { children: ReactNode }) {
  return (
    <section
      className="border-border bg-surface mt-6 rounded-lg border p-4 sm:p-6"
      data-testid="tipps-kachel"
    >
      <h2 className="text-text-primary flex items-center gap-2 text-lg font-medium">
        <span
          className="material-symbols-outlined text-primary text-xl leading-none"
          aria-hidden
        >
          lightbulb
        </span>
        Tipps
      </h2>
      {children}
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
      {/* Kein `flex-wrap`: der Befundtext ist lang, und mit Umbruch
          rutscht das × unter den Text statt in die Ecke. `min-w-0`
          am Textblock laesst ihn schrumpfen, `shrink-0` am Knopf
          haelt ihn ganz. */}
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0 flex-1">
          <p className="text-text-primary text-sm font-medium">{tipp.titel}</p>
          <p className="text-text-secondary mt-1 text-sm">{tipp.befund}</p>
        </div>
        <WegklickenKnopf
          titel={tipp.titel}
          disabled={arbeitet}
          onClick={() => onWegklicken(tipp)}
          testId="tipps-kachel-wegklicken"
        />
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

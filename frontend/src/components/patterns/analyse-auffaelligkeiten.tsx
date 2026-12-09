"use client";

/**
 * Unterreiter „Auffälligkeiten" des Reiters Analyse (05.12.2026).
 *
 * Zwanzig Regeln, ein Durchgang, eine Liste. Jede Zeile sagt drei Dinge:
 * was gemessen wurde, wie groß es ist, und was zu tun wäre.
 *
 * **Kein Bereichs-Umschalter.** Die vier Unterreiter davor haben einen
 * (7 Tage / 30 Tage / Saison); dieser nicht, und das ist eine
 * Entscheidung und kein Versehen. Das Fenster steht in der Konfiguration
 * und ist **Teil der Aussage**: „an mindestens vier von sieben Tagen"
 * heißt nichts mehr, wenn der Betrachter auf dreißig Tage zieht. Die
 * Seite nennt das Fenster deshalb ausdrücklich, statt es verstellbar zu
 * machen.
 *
 * **Die Schranke steht in der Antwort, nicht hier.** „Mindestens fünf
 * Zimmer oder 20 Prozent einer Gruppe" sind zwei Einstellungen; getippt
 * wären sie nach dem ersten Nachjustieren genau dort falsch, wo sie
 * erklären sollen (§5.77).
 *
 * **Wartende Regeln haben einen Namen.** Eine Regel, die auf Wetterdaten
 * wartet, steht in einer eigenen Liste mit „sammelt Daten" — sie wird
 * nicht weggelassen. Eine fehlende Regel sähe aus wie eine, die nichts
 * gefunden hat, und das ist der Unterschied zwischen „in Ordnung" und
 * „nicht geprüft" (§5.79).
 *
 * **Weggeklickt ist nicht gelöscht.** Ein Fall verschwindet aus der
 * Liste, aber der Filter holt ihn zurück, und ein Knopf nimmt das
 * Wegklicken zurück. Ohne Rückweg wäre ein Fehlklick eine Sackgasse,
 * bis sich die Zahl um die Hälfte ändert.
 *
 * **Keine Links in die Zimmer.** `betroffene` trägt Zimmer**nummern**
 * („12a"), nicht `room_id` — ein Link daraus wäre geraten. Die Nummern
 * stehen als Text, und wer nachsehen will, nimmt die Zimmerliste. (Die
 * Tipps-Kachel hat dasselbe Problem und löst es genauso.)
 *
 * **Die Oberfläche ändert nichts.** Kein Knopf hier stellt einen
 * Sollwert. Der Vorschlag ist ein Satz mit Ziel und Wertepaar; die
 * Änderung macht ein Mensch an der Stelle, die dafür da ist.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";

import { AnalyseFehler, AnalyseSkelett } from "@/components/patterns/analyse-zustand";
import { EinstellungOeffnen } from "@/components/patterns/einstellung-oeffnen";
import { Button } from "@/components/ui/button";
import {
  fetchAuffaelligkeiten,
  wegklicken,
  zurueckholen,
  type Auffaelligkeit,
  type Auffaelligkeiten,
  type Betroffen,
  type WartendeRegel,
} from "@/lib/api/analyse";
import { fehlerText } from "@/lib/api/fehler";
import { formatCalendarDate, formatDateTime } from "@/lib/format";

/** Material-Symbol und Wort je Kategorie. Die Werte kommen aus `Kategorie`. */
const KATEGORIE: Record<string, { wort: string; icon: string }> = {
  komfort: { wort: "Komfort", icon: "sentiment_satisfied" },
  sparen: { wort: "Sparen", icon: "savings" },
  technik: { wort: "Technik", icon: "build" },
};

function kategorie(wert: string): { wort: string; icon: string } {
  // Ein unbekannter Wert bekommt sich selbst als Wort und ein neutrales
  // Zeichen — eine neue Kategorie im Backend soll die Zeile nicht
  // verschwinden lassen.
  return KATEGORIE[wert] ?? { wort: wert, icon: "label" };
}

/**
 * Das Wertepaar „alt → neu", oder nichts.
 *
 * Beide Werte sind `null`, wenn die Regel kein neues Soll nennen kann —
 * etwa weil keine Richtung deutlich überwiegt. Dann steht hier nichts,
 * und das ist richtig: eine Zahl wäre erfunden.
 */
function wertepaar(alt: number | null, neu: number | null): string | null {
  if (alt === null || neu === null) return null;
  const f = (w: number) => `${w.toFixed(1).replace(".", ",")} °C`;
  return `${f(alt)} → ${f(neu)}`;
}

/** „seit 4 Tagen" — oder nichts, wenn die Regel keine Tage zählt. */
function seitWann(tage: number | null): string | null {
  if (tage === null) return null;
  return tage === 1 ? "seit 1 Tag" : `seit ${tage} Tagen`;
}

export function AnalyseAuffaelligkeiten() {
  const [mitWeggeklickten, setMitWeggeklickten] = useState(false);
  const [meldung, setMeldung] = useState<string | null>(null);
  const queryClient = useQueryClient();

  const { data, isLoading, isError, refetch } = useQuery({
    queryKey: ["analyse", "auffaelligkeiten", mitWeggeklickten],
    queryFn: () => fetchAuffaelligkeiten(mitWeggeklickten),
  });

  /**
   * Ein Durchgang nach dem Klick, nicht ein Eingriff in die Liste.
   *
   * `invalidateQueries` über **beide** Filterstände: wer wegklickt und
   * dann den Filter umlegt, soll den Fall dort finden, wo er hingehört.
   * Eine von Hand gepflegte Liste im Zustand wäre eine zweite Wahrheit
   * neben der Antwort des Servers.
   */
  const aktualisieren = () =>
    void queryClient.invalidateQueries({
      queryKey: ["analyse", "auffaelligkeiten"],
    });

  const wegMut = useMutation({
    mutationFn: (fall: Auffaelligkeit) => wegklicken(fall),
    onSuccess: () => {
      setMeldung(null);
      aktualisieren();
    },
    onError: (fehler: unknown) =>
      setMeldung(`Wegklicken fehlgeschlagen: ${fehlerText(fehler)}`),
  });

  const zurueckMut = useMutation({
    mutationFn: (fall: Auffaelligkeit) => zurueckholen(fall),
    onSuccess: () => {
      setMeldung(null);
      aktualisieren();
    },
    onError: (fehler: unknown) =>
      setMeldung(`Zurückholen fehlgeschlagen: ${fehlerText(fehler)}`),
  });

  return (
    <section data-testid="analyse-auffaelligkeiten">
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-text-primary text-lg font-medium">
            Auffälligkeiten
          </h2>
          <p className="text-text-secondary mt-1 text-sm">
            Zwanzig Regeln sehen die letzten Tage durch. Was hier steht, ist
            gemessen — der Vorschlag daneben ist ein Vorschlag.
          </p>
        </div>
        <Button
          size="sm"
          variant={mitWeggeklickten ? "primary" : "secondary"}
          onClick={() => setMitWeggeklickten((v) => !v)}
          aria-pressed={mitWeggeklickten}
          data-testid="auffaelligkeiten-filter-weggeklickt"
        >
          Weggeklickte zeigen
        </Button>
      </header>

      {meldung ? (
        <p role="alert" className="text-error mt-4 text-sm">
          {meldung}
        </p>
      ) : null}

      {isLoading ? (
        <AnalyseSkelett hoehe="h-64" />
      ) : isError || data === undefined ? (
        <AnalyseFehler
          gegenstand="Die Auffälligkeiten"
          onWiederholen={() => void refetch()}
        />
      ) : (
        <>
          <Kopfzeilen daten={data} />
          <Liste
            daten={data}
            onWegklicken={(f) => wegMut.mutate(f)}
            onZurueckholen={(f) => zurueckMut.mutate(f)}
            arbeitet={wegMut.isPending || zurueckMut.isPending}
          />
          <Wartend regeln={data.wartend} />
        </>
      )}
    </section>
  );
}

/**
 * Fenster und Schranke, beides aus der Antwort.
 *
 * Steht **über** der Liste und nicht darunter: wer die Befunde liest,
 * hat vorher gelesen, über welchen Zeitraum sie gelten und wie groß
 * etwas sein muss, um hier zu erscheinen.
 */
function Kopfzeilen({ daten }: { daten: Auffaelligkeiten }) {
  const anteil = `${daten.min_anteil_pct.toFixed(0)} %`;
  return (
    <div className="mt-4 space-y-1">
      <p
        className="text-text-tertiary text-xs"
        data-testid="auffaelligkeiten-fenster"
      >
        {formatCalendarDate(daten.von)} bis {formatCalendarDate(daten.bis)} —{" "}
        {daten.fenster_tage} Tage, {daten.zimmer_gesamt} Zimmer im Haus.
      </p>
      <p
        className="text-text-tertiary text-xs"
        data-testid="auffaelligkeiten-schranke"
      >
        Eine Gruppen-Regel meldet erst ab {daten.min_zimmer} Zimmern oder{" "}
        {anteil} ihrer Gruppe. Einzelne Zimmer, einzelne Geräte und das ganze
        Haus kennen diese Schranke nicht.
      </p>
      {daten.weggeklickt_gesamt > 0 && !mitWeggeklicktenSichtbar(daten) ? (
        <p
          className="text-text-tertiary text-xs"
          data-testid="auffaelligkeiten-weggeklickt-hinweis"
        >
          {daten.weggeklickt_gesamt} weggeklickt und deshalb ausgeblendet.
        </p>
      ) : null}
    </div>
  );
}

/**
 * Ob die weggeklickten Fälle schon in der Liste stehen.
 *
 * Abgeleitet aus den Daten und nicht aus dem Zustand des Filters: die
 * Antwort weiß, was sie geliefert hat. Zwei Quellen für dieselbe Frage
 * wären eine davon zu viel (§5.53).
 */
function mitWeggeklicktenSichtbar(daten: Auffaelligkeiten): boolean {
  return daten.auffaelligkeiten.some((f) => f.weggeklickt);
}

function Liste({
  daten,
  onWegklicken,
  onZurueckholen,
  arbeitet,
}: {
  daten: Auffaelligkeiten;
  onWegklicken: (fall: Auffaelligkeit) => void;
  onZurueckholen: (fall: Auffaelligkeit) => void;
  arbeitet: boolean;
}) {
  if (daten.auffaelligkeiten.length === 0) {
    return (
      <p
        className="text-text-secondary mt-4 text-sm"
        data-testid="auffaelligkeiten-leer"
      >
        In diesem Fenster ist nichts aufgefallen.
        {daten.wartend.length > 0
          ? " Die Regeln unten sammeln noch Daten — sie haben nichts gesagt, nicht „alles in Ordnung“."
          : ""}
      </p>
    );
  }

  return (
    <ul className="mt-4 space-y-3">
      {daten.auffaelligkeiten.map((fall) => (
        <Zeile
          key={`${fall.regel}:${fall.schluessel}`}
          fall={fall}
          onWegklicken={onWegklicken}
          onZurueckholen={onZurueckholen}
          arbeitet={arbeitet}
        />
      ))}
    </ul>
  );
}

function Zeile({
  fall,
  onWegklicken,
  onZurueckholen,
  arbeitet,
}: {
  fall: Auffaelligkeit;
  onWegklicken: (fall: Auffaelligkeit) => void;
  onZurueckholen: (fall: Auffaelligkeit) => void;
  arbeitet: boolean;
}) {
  const kat = kategorie(fall.kategorie);
  const paar = wertepaar(fall.vorschlag.alt, fall.vorschlag.neu);
  const seit = seitWann(fall.tage_in_folge);
  const zahlen = Object.entries(fall.zahlen).filter(([, wert]) => wert !== "");

  return (
    <li
      className="border-border bg-surface rounded-lg border p-4"
      data-testid="auffaelligkeit"
      data-regel={fall.regel}
      /* Der Zustand als Attribut und nicht nur als blasse Schrift: ein
         Test, der `data-weggeklickt` liest, prüft die Entscheidung; einer,
         der eine Tailwind-Klasse liest, prüft deren Umsetzung. */
      data-weggeklickt={fall.weggeklickt ? "ja" : "nein"}
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <span
              className="material-symbols-outlined text-text-tertiary text-base leading-none"
              aria-hidden
            >
              {kat.icon}
            </span>
            <h3 className="text-text-primary text-sm font-medium">
              {fall.titel}
            </h3>
            <span className="text-text-tertiary text-xs">{kat.wort}</span>
            {seit ? (
              <span
                className="text-text-tertiary text-xs"
                data-testid="auffaelligkeit-seit"
              >
                {seit}
              </span>
            ) : null}
          </div>
          <p className="text-text-secondary mt-2 text-sm">{fall.befund}</p>
        </div>
        {fall.weggeklickt ? (
          <Button
            size="sm"
            variant="secondary"
            disabled={arbeitet}
            onClick={() => onZurueckholen(fall)}
            data-testid="auffaelligkeit-zurueckholen"
          >
            Zurückholen
          </Button>
        ) : (
          <Button
            size="sm"
            variant="secondary"
            disabled={arbeitet}
            onClick={() => onWegklicken(fall)}
            aria-label={`„${fall.titel}“ wegklicken`}
            data-testid="auffaelligkeit-wegklicken"
          >
            <span className="material-symbols-outlined text-base" aria-hidden>
              close
            </span>
            Wegklicken
          </Button>
        )}
      </div>

      {/* **Der Vorschlag, nicht der Eingriff.** Ziel und Wertepaar stehen
          da; der Handgriff gehört dem Menschen. */}
      <div className="border-border mt-3 border-t pt-3">
        <p className="text-text-secondary text-sm">
          {fall.vorschlag.ziel ? (
            <span className="text-text-primary font-medium">
              {fall.vorschlag.ziel}:{" "}
            </span>
          ) : null}
          {fall.vorschlag.text}
        </p>
        {paar ? (
          <p
            className="text-text-primary mt-1 text-sm"
            data-testid="auffaelligkeit-wertepaar"
          >
            {paar}
          </p>
        ) : null}
        <div className="mt-2">
          <EinstellungOeffnen
            vorschlag={fall.vorschlag}
            testId="auffaelligkeit-einstellung"
          />
        </div>
      </div>

      {fall.betroffene.length > 0 ? (
        <p
          className="text-text-tertiary mt-3 text-xs"
          data-testid="auffaelligkeit-betroffene"
        >
          Betrifft: <Betroffene eintraege={fall.betroffene} />
          {fall.zimmer_gesamt !== null
            ? ` (${fall.zimmer} von ${fall.zimmer_gesamt}${
                fall.anteil_pct !== null ? `, ${fall.anteil_pct} %` : ""
              })`
            : ""}
        </p>
      ) : null}

      {zahlen.length > 0 ? (
        <dl
          className="text-text-tertiary mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs"
          data-testid="auffaelligkeit-zahlen"
        >
          {zahlen.map(([name, wert]) => (
            <div key={name} className="flex gap-1">
              <dt>{name.replaceAll("_", " ")}:</dt>
              <dd className="text-text-secondary">{wert}</dd>
            </div>
          ))}
        </dl>
      ) : null}

      {fall.weggeklickt ? (
        <p className="text-text-tertiary mt-2 text-xs">
          Weggeklickt am {formatDateTime(fall.weggeklickt_am)}.
        </p>
      ) : null}
      {fall.wieder_seit ? (
        <p
          className="text-text-secondary mt-2 text-xs"
          data-testid="auffaelligkeit-wieder"
        >
          War weggeklickt und ist seit {formatDateTime(fall.wieder_seit)}{" "}
          deutlich größer — deshalb wieder da.
        </p>
      ) : null}
    </li>
  );
}

/**
 * Regeln ohne Wetterdaten.
 *
 * Eigene Liste mit eigener Überschrift: „sammelt Daten" ist eine andere
 * Aussage als „nichts gefunden", und der Unterschied ist der Grund für
 * diesen Abschnitt.
 */
/**
 * Die betroffenen Zimmer — als Links, wo es ein Zimmer gibt.
 *
 * **Angezeigt wird immer die Nummer.** „12a" steht an der Tür; die
 * `room_id` ist eine Zahl, die niemand im Haus kennt. Sie kommt aus der
 * Antwort, weil die Nummer sich nicht in eine Kennung umrechnen lässt —
 * und ein zweiter Abruf der Zimmerliste nur, um einen Link zu bauen, wäre
 * eine zweite Quelle für dieselbe Zuordnung (§5.53).
 *
 * **Ohne Kennung bleibt der Text ein Text.** Regel 20 nennt Tage
 * („05.12."), und ein umbenanntes Zimmer hat seine alte Nummer nicht
 * mehr. Ein Link ins Nichts wäre schlimmer als keiner.
 */
function Betroffene({ eintraege }: { eintraege: Betroffen[] }) {
  return (
    <>
      {eintraege.map((eintrag, i) => (
        <span key={`${eintrag.text}-${i}`}>
          {i > 0 ? ", " : ""}
          {eintrag.room_id === null ? (
            eintrag.text
          ) : (
            <Link
              /* Zeichenkette, kein Objekt — siehe `einstellung-oeffnen.tsx`
                 und Paragraph 5.16. */
              href={`/zimmer/${eintrag.room_id}` as never}
              className="text-primary hover:underline"
              data-testid="auffaelligkeit-zimmer-link"
              aria-label={`Zimmer ${eintrag.text} öffnen`}
            >
              {eintrag.text}
            </Link>
          )}
        </span>
      ))}
    </>
  );
}


function Wartend({ regeln }: { regeln: WartendeRegel[] }) {
  if (regeln.length === 0) return null;
  return (
    <div className="mt-6" data-testid="auffaelligkeiten-wartend">
      <h3 className="text-text-primary text-sm font-medium">Sammelt Daten</h3>
      <p className="text-text-secondary mt-1 text-sm">
        Diese Regeln brauchen eine Wetterreihe und urteilen noch nicht. Sie
        sagen nicht, dass alles in Ordnung ist — sie sagen nichts.
      </p>
      <ul className="mt-2 space-y-1">
        {regeln.map((r) => (
          <li
            key={r.schluessel}
            className="text-text-secondary text-sm"
            data-testid="auffaelligkeiten-wartend-regel"
          >
            {r.titel} — {r.tage_vorhanden} von {r.tage_noetig} Tagen.
          </li>
        ))}
      </ul>
    </div>
  );
}

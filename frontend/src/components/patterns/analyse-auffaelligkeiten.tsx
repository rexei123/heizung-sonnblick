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
 * **Eine Karte je Regel, nicht je Zimmer** (09.12.2026). Am
 * Produktivstand standen hier **93 Karten**, davon 84 derselbe Satz mit
 * anderer Zimmernummer. Die Zimmer-Regeln kommen seither als Sammelkarte
 * („Frei, aber Ventil offen: 23 Zimmer") mit aufklappbarer Zimmerliste;
 * wegklicken gilt für die Karte. Aus 93 werden damit rund zwölf.
 *
 * **Der Stand steht über der Liste.** Gerechnet wird im Hintergrund, alle
 * dreißig Minuten — der Durchgang braucht 19,3 Sekunden, der Browser
 * bricht nach 15 ab. Ohne Zeitpunkt wäre eine zwei Tage alte Zahl von
 * einer frischen nicht zu unterscheiden; ohne den Fall „wird berechnet"
 * sähe der erste Start aus wie „nichts gefunden" (§5.79).
 *
 * **Die Oberfläche ändert nichts.** Kein Knopf hier stellt einen
 * Sollwert. Der Vorschlag ist ein Satz mit Ziel und Wertepaar; die
 * Änderung macht ein Mensch an der Stelle, die dafür da ist.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";

import {
  AnalyseFehler,
  AnalyseSkelett,
} from "@/components/patterns/analyse-zustand";
import { EinstellungOeffnen } from "@/components/patterns/einstellung-oeffnen";
import { InfoHinweis } from "@/components/patterns/info-hinweis";
import { WegklickenKnopf } from "@/components/patterns/wegklicken-knopf";
import { Button } from "@/components/ui/button";
import {
  fetchAuffaelligkeiten,
  wegklicken,
  zurueckholen,
  type Auffaelligkeit,
  type Auffaelligkeiten,
  type Betroffen,
  type Posten,
  type WartendeRegel,
} from "@/lib/api/analyse";
import { fehlerText } from "@/lib/api/fehler";
import {
  formatCalendarDate,
  formatDateTime,
  formatPercent,
  formatRelative,
  formatTemperature,
  formatTime,
} from "@/lib/format";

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
  // `formatTemperature` und nicht eine eigene Zeile: das Dezimalkomma
  // gehört an **eine** Stelle (`lib/format`), sonst steht in der nächsten
  // Komponente wieder ein Punkt (Befund vom 10.12.2026).
  return `${formatTemperature(alt)} → ${formatTemperature(neu)}`;
}

/** „seit 4 Tagen" — oder nichts, wenn die Regel keine Tage zählt. */
function seitWann(tage: number | null): string | null {
  if (tage === null) return null;
  return tage === 1 ? "seit 1 Tag" : `seit ${tage} Tagen`;
}

/**
 * Die Länge der Liste, in Worten — oder nichts.
 *
 * „Betrifft (8 Zimmer): 101, 102, …". Die Zahl kommt aus der Liste
 * selbst und kann ihr deshalb nicht widersprechen; das war der Befund
 * vom 10.12.2026 (siehe die Stelle, an der sie steht).
 *
 * **Nichts bei Regel 20.** Ihre Einträge sind **Tage** („05.12."), keine
 * Zimmer — erkennbar daran, dass kein Eintrag eine `room_id` hat. „8
 * Zimmer" wäre dort schlicht falsch, und das Wort zu erraten ist keine
 * Aufgabe dieser Oberfläche: eine Liste aus drei Datumsangaben zählt
 * jeder selbst.
 */
function betrifftZahl(fall: Auffaelligkeit): string {
  const zimmer = fall.betroffene.filter((e) => e.room_id !== null).length;
  if (zimmer === 0) return "";
  if (zimmer !== fall.betroffene.length) return "";
  return zimmer === 1 ? " (1 Zimmer)" : ` (${zimmer} Zimmer)`;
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
      ) : data === null ? (
        <WirdBerechnet onWiederholen={() => void refetch()} />
      ) : (
        <>
          <SteuerungsHinweis daten={data} />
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
 * Noch kein Stand — und das ist **nicht** „nichts gefunden".
 *
 * Der Fall tritt beim ersten Start auf, bis der Hintergrund-Auftrag
 * einmal gelaufen ist, und nach einem Formatwechsel. Beides ist in
 * höchstens dreißig Minuten vorbei, deshalb ein Hinweis mit Knopf und
 * kein Fehler: ein roter Kasten würde eine Störung behaupten, die es
 * nicht gibt (§5.79).
 */
function WirdBerechnet({ onWiederholen }: { onWiederholen: () => void }) {
  return (
    <div
      className="border-border bg-surface mt-4 rounded-lg border p-4"
      data-testid="auffaelligkeiten-wird-berechnet"
    >
      <p className="text-text-secondary text-sm">
        Die Auffälligkeiten werden gerade berechnet. Der Durchgang läuft im
        Hintergrund und braucht ein paar Sekunden; spätestens in einer halben
        Stunde steht hier ein Stand.
      </p>
      <div className="mt-3">
        <Button size="sm" variant="secondary" onClick={onWiederholen}>
          Erneut nachsehen
        </Button>
      </div>
    </div>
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
  return (
    <div className="mt-4 space-y-1">
      <p
        className="text-text-tertiary flex flex-wrap items-center gap-1 text-xs"
        data-testid="auffaelligkeiten-fenster"
      >
        <span>
          {formatCalendarDate(daten.von)} bis {formatCalendarDate(daten.bis)} —{" "}
          {daten.fenster_tage} Tage, {daten.zimmer_gesamt} Zimmer im Haus.
        </span>
        <InfoHinweis
          beschriftung="Ab wann eine Gruppen-Regel meldet"
          testId="auffaelligkeiten-schranke"
        >
          Eine Gruppen-Regel meldet erst ab {daten.min_zimmer} Zimmern oder{" "}
          {formatPercent(daten.min_anteil_pct)} ihrer Gruppe. Einzelne Zimmer,
          einzelne Geräte und das ganze Haus kennen diese Schranke nicht.
        </InfoHinweis>
      </p>
      <p
        className="text-text-tertiary flex flex-wrap items-center gap-1 text-xs"
        data-testid="auffaelligkeiten-stand"
      >
        <span>
          Stand: {formatTime(daten.berechnet_am)} (
          {formatRelative(daten.berechnet_am)})
        </span>
        <InfoHinweis beschriftung="Wie oft gerechnet wird">
          Gerechnet wird im Hintergrund, etwa halbstündlich.
        </InfoHinweis>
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
        {daten.wartend.length > 0 ? " Die Regeln unten sammeln noch Daten." : ""}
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
      {/* Kein `flex-wrap`: der Befundtext ist lang, und mit Umbruch
          rutscht das × unter den Text statt in die Ecke. `min-w-0`
          am Textblock laesst ihn schrumpfen, `shrink-0` am Knopf
          haelt ihn ganz. */}
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0 flex-1">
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
          /* Das × oben rechts, nicht ein Knopf zwischen Befund und
             Vorschlag: der Satz, den man lesen soll, soll nicht
             unterbrochen werden (Befund vom 10.12.2026). Zurückholen
             bleibt ein Knopf mit Wort — es ist der seltene Weg und
             braucht keine Konvention, sondern eine Erklärung. */
          <WegklickenKnopf
            titel={fall.titel}
            disabled={arbeitet}
            onClick={() => onWegklicken(fall)}
            testId="auffaelligkeit-wegklicken"
          />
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

      {fall.posten.length > 0 ? <Postenliste posten={fall.posten} /> : null}

      {fall.betroffene.length > 0 ? (
        <p
          className="text-text-tertiary mt-3 text-xs"
          data-testid="auffaelligkeit-betroffene"
        >
          {/* **Die Zahl gehört zur Liste, nicht zum Befund.** Hier stand
              „(8 von 11)" neben einer Liste mit acht Einträgen — und die 11
              war die Grundmenge der Gruppe, nicht die Länge der Liste. Wer
              beides nebeneinander liest, zählt nach und findet einen
              Widerspruch (Befund des Betreibers vom 10.12.2026: „Nordseite
              friert nennt 11 Zimmer, listet 8"). Die Zahl ist jetzt die der
              Liste und kann ihr deshalb nicht widersprechen; das Verhältnis
              zur Gruppe steht im Befundtext, wo die Regel es rechnet. */}
          Betrifft{betrifftZahl(fall)}: <Betroffene eintraege={fall.betroffene} />
        </p>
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
 * Die Zimmer einer Sammelkarte, aufklappbar und nach Schwere geordnet.
 *
 * **Zugeklappt als Vorgabe.** Die Karte sagt die Zahl im Titel („23
 * Zimmer"); wer wissen will, welche, klappt auf. Dreiundzwanzig Zeilen
 * im Normalfall wären dasselbe Problem wie dreiundzwanzig Karten, nur
 * eingerückt.
 *
 * **Die Reihenfolge kommt aus der Antwort.** Sie ist nach Schwere
 * geordnet, und zwar mit der Zahl, die die Regel gerechnet hat. Ein
 * Sortieren hier wäre eine zweite Rangfolge nach einem Maß, das die
 * Oberfläche nicht kennt (§5.53).
 *
 * ``<details>`` und nicht ein eigener Knopf: Aufklappen, Tastatur und
 * die Ansage für Screenreader bringt das Element mit; ein Nachbau mit
 * ``aria-expanded`` wäre mehr Code für dasselbe.
 */
function Postenliste({ posten }: { posten: Posten[] }) {
  return (
    <details className="mt-3 text-xs" data-testid="auffaelligkeit-posten">
      <summary className="text-text-secondary hover:text-text-primary cursor-pointer">
        {posten.length === 1 ? "Das Zimmer" : `Alle ${posten.length} Zimmer`}{" "}
        anzeigen
      </summary>
      <ul className="mt-2 space-y-1">
        {posten.map((p, i) => (
          <li
            key={`${p.text}-${i}`}
            className="text-text-tertiary flex flex-wrap gap-x-3"
            data-testid="auffaelligkeit-posten-zeile"
          >
            <span className="text-text-secondary min-w-14 font-medium">
              {p.room_id === null ? (
                p.text
              ) : (
                <Link
                  /* Zeichenkette, kein Objekt — Paragraph 5.16. */
                  href={`/zimmer/${p.room_id}` as never}
                  className="text-primary hover:underline"
                  data-testid="auffaelligkeit-posten-link"
                  aria-label={`Zimmer ${p.text} öffnen`}
                >
                  {p.text}
                </Link>
              )}
            </span>
            {/* **Die Zahl je Zimmer bleibt**, und das ist eine Entscheidung
                gegen den ersten Leseeindruck des Auftrags vom 10.12.2026.
                Entfernt wurden die technischen Feldzeilen der **Karte**
                (`faktor`, `rate hier`, `median vorlauf h` …) — genau die,
                die der Betreiber aufgezählt hat. Hier steht etwas anderes:
                der Wert **dieses Zimmers**, und er ist der Grund, warum die
                Liste am 09.12.2026 ausdrücklich mit Zahlen je Zimmer
                bestellt wurde („23 Zimmer" allein sagt nicht, welches wie
                weit offen stand). Beides zu entfernen hiesse, die
                Bestellung von gestern mit der von heute zu überschreiben,
                ohne dass eine von beiden das verlangt. */}
            {Object.entries(p.zahlen)
              .filter(([, wert]) => wert !== "")
              .map(([name, wert]) => (
                <span key={name}>
                  {name.replaceAll("_", " ")}: {wert}
                </span>
              ))}
          </li>
        ))}
      </ul>
    </details>
  );
}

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

/**
 * S1 vom 10.12.2026 — der Hinweis über allen Auffälligkeiten.
 *
 * **Warum ein Hinweis und nicht zwanzig.** Der Auftrag nennt „Hinweis im
 * Befundtext". Derselbe Satz in jeder der zwanzig Regeln wäre zwanzig
 * Stellen, an denen ein Datum steht — und beim nächsten Vorfall zwanzig
 * Stellen, die nachzuziehen sind. Ein Satz über der Liste gilt für alle
 * und steht dort, wo man zu lesen anfängt.
 *
 * **Er verschwindet von selbst.** `daten_vor_steuerung` rechnet das
 * Backend aus dem Fenster dieses Standes; sobald es vollständig hinter
 * dem Datum liegt, ist der Hinweis weg. Kein Schalter, den jemand
 * zurückstellen muss — ein Hinweis, der stehen bleibt, nachdem er nicht
 * mehr stimmt, ist die Stelle, die später als Befund gelesen wird (§5.77).
 */
function SteuerungsHinweis({ daten }: { daten: Auffaelligkeiten }) {
  if (!daten.daten_vor_steuerung) return null;
  return (
    <p
      className="border-warning/40 bg-warning-soft text-text-primary mt-4 rounded-md border p-3 text-sm"
      data-testid="auffaelligkeiten-steuerungs-hinweis"
    >
      <span className="font-medium">
        Daten vor dem {formatCalendarDate(daten.steuerung_aktiv_ab)} nur
        eingeschränkt aussagekräftig.
      </span>{" "}
      Bis zu diesem Tag hat die Steuerung keine Sollwerte an die Thermostate
      gesendet — die Zimmer heizten nach dem Wert, der zuletzt im Gerät stand.
      Die Befunde unten sind richtig gerechnet, beschreiben aber eine Anlage,
      die nicht gesteuert wurde.
    </p>
  );
}

function Wartend({ regeln }: { regeln: WartendeRegel[] }) {
  if (regeln.length === 0) return null;
  return (
    <div className="mt-6" data-testid="auffaelligkeiten-wartend">
      <h3 className="text-text-primary text-sm font-medium">Sammelt Daten</h3>
      <ul className="mt-2 space-y-1">
        {regeln.map((r) => (
          <li
            key={r.schluessel}
            className="text-text-secondary text-sm"
            data-testid="auffaelligkeiten-wartend-regel"
          >
            {r.titel} —{" "}
            {r.grund ??
              `wartet auf Wetterdaten: ${r.tage_vorhanden} von ${r.tage_noetig} Tagen.`}
          </li>
        ))}
      </ul>
    </div>
  );
}

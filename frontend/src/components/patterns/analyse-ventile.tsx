"use client";

/**
 * Unterreiter „Ventile" des Reiters Analyse (05.12.2026).
 *
 * Zwei Listen, zwei Fragen:
 *
 * * **Am Limit** — das Ventil steht lange ganz offen. Hält das Zimmer
 *   dabei sein Soll, ist der Heizkörper knapp bemessen und es reicht;
 *   hält es es nicht, ist es ein Befund (entlüften, Vorlauf prüfen).
 * * **Zu warm ohne Heizen** — das Ventil ist zu und das Zimmer ist
 *   trotzdem wärmer als sein Soll. Die Wärme kommt von woanders.
 *
 * **Die Schwellen stehen in der Antwort, nicht hier.** „≥ 90 % offen" ist
 * eine Einstellung; eine getippte Zahl wäre nach dem ersten Nachjustieren
 * genau dort falsch, wo sie erklären soll (§5.77).
 *
 * **„Nie am Limit" ist nicht „verfehlt".** `soll_erreicht === null` heißt,
 * dass das Gerät nie ganz offen war — die Spalte zeigt dann „–" und kein
 * rotes Zeichen. Ein Befund, den es nicht gibt, kostet einen Gang.
 *
 * **Die Ursachen werden genannt, nicht gewählt.** Welche von vieren es
 * ist, sieht man am Haus und nicht am Bildschirm; die Liste steht als
 * Hinweis über der Tabelle, und die Oberfläche sortiert sie nicht nach
 * Wahrscheinlichkeit.
 *
 * **Je Gerät, nicht je Zone.** Eine Zone mit zwei Thermostaten hat zwei
 * Heizkörper; ein Zonenmittel würde den einen mit dem anderen verdecken.
 * Zimmer und Zone stehen deshalb in jeder Zeile.
 */

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useMemo, useState } from "react";

import { AnalyseFehler, AnalyseSkelett } from "@/components/patterns/analyse-zustand";
import { InfoHinweis } from "@/components/patterns/info-hinweis";
import {
  fetchVentile,
  type AnalyseBereich,
  type Ventile,
  type Ventilzeile,
} from "@/lib/api/analyse";
import { formatCalendarDate } from "@/lib/format";

/** Die Spalten, nach denen sortiert werden kann (Spezifikation B4). */
type SortSpalte = "zimmer" | "anteil" | "oeffnung" | "messwerte";

type SortZustand = { spalte: SortSpalte; absteigend: boolean };

function prozent(wert: number | null): string {
  return wert === null ? "–" : `${wert} %`;
}

function kelvin(wert: number | null): string {
  if (wert === null) return "–";
  return `+${wert.toFixed(1).replace(".", ",")} K`;
}

/**
 * Der Zahlenwert einer Spalte für die Sortierung.
 *
 * `null` wird zu `-1` und landet damit **unten** — eine fehlende Zahl ist
 * keine kleine Zahl, aber ganz oben wäre sie irreführend.
 */
function sortWert(zeile: Ventilzeile, spalte: SortSpalte, anteil: AnteilFeld) {
  switch (spalte) {
    case "zimmer":
      return zeile.zimmer;
    case "anteil":
      return zeile[anteil] ?? -1;
    case "oeffnung":
      return zeile.oeffnung_mittel_pct ?? -1;
    case "messwerte":
      return zeile.messwerte;
  }
}

type AnteilFeld = "anteil_limit_pct" | "anteil_zu_warm_pct";

function sortiere(
  zeilen: Ventilzeile[],
  zustand: SortZustand,
  anteil: AnteilFeld,
): Ventilzeile[] {
  const richtung = zustand.absteigend ? -1 : 1;
  return [...zeilen].sort((a, b) => {
    const wa = sortWert(a, zustand.spalte, anteil);
    const wb = sortWert(b, zustand.spalte, anteil);
    if (typeof wa === "string" || typeof wb === "string") {
      return String(wa).localeCompare(String(wb), "de") * richtung;
    }
    if (wa === wb) return a.zimmer.localeCompare(b.zimmer, "de");
    return (wa < wb ? -1 : 1) * richtung;
  });
}

/**
 * „N Geräte ohne gültige Ventilwerte im Zeitraum" (15.12.2026).
 *
 * **Warum das überhaupt dasteht.** Seit dem 15.12.2026 zählt ein
 * Ventilwert nur noch, wenn die Meldung, aus der er stammt, eine
 * Rückplatte hatte, das Gerät eingemessen war und der Motor gegen etwas
 * gedrückt hat. Das ist die richtige Rechnung — aber es macht die Listen
 * darunter **kürzer**, ohne zu sagen warum. Ein Betreiber, der gestern
 * sieben Zimmer in „Am Limit" sah und heute keines, muss erfahren, dass
 * die Zimmer nicht repariert sind, sondern aus der Rechnung gefallen.
 *
 * **Warum nicht rot und nicht als Warnung.** Es ist kein Fehler dieser
 * Seite, und der Befund selbst steht schon auf der Geräte-Seite — dort
 * mit Pille, Zimmer und Grund. Hier genügt der Hinweis, dass die Zahlen
 * darunter diese Geräte nicht enthalten, plus der Weg dorthin.
 *
 * Bei `0` steht nichts. Das gilt für ein vollständiges Haus ebenso wie
 * für einen leeren Zeitraum: in beiden Fällen fehlt nichts, was jemand
 * suchen müsste.
 */
function OhneGueltigeWerte({ anzahl }: { anzahl: number }) {
  if (anzahl === 0) return null;
  return (
    <p
      className="text-text-secondary mt-4 text-sm"
      data-testid="analyse-ventile-ohne-werte"
    >
      {anzahl === 1
        ? "1 Gerät ohne gültige Ventilwerte im Zeitraum."
        : `${anzahl} Geräte ohne gültige Ventilwerte im Zeitraum.`}{" "}
      <InfoHinweis
        beschriftung="Warum ein Ventilwert nicht gilt"
        testId="analyse-ventile-ohne-werte-info"
      >
        Ein Thermostat meldet seine Ventilstellung auch dann, wenn der Motor
        nichts bewegt hat: wenn es nicht mehr an der Rückplatte hängt, wenn es
        nie eingemessen wurde, oder wenn der Motor ins Leere läuft. Die Zahl ist
        dann nicht falsch, sondern ohne Gegenstand — ein Ventil, von dem das
        Thermostat abgefallen ist, ist weder offen noch zu. Solche Werte zählen
        in diesem Reiter nirgends mit: nicht in den Listen hier, nicht im
        Heizbedarf, nicht im Vergleich und in keiner Auffälligkeit mit
        Ventilbezug. Welches Gerät betroffen ist und warum, steht unter Geräte.
      </InfoHinweis>
    </p>
  );
}

export function AnalyseVentile({ bereich }: { bereich: AnalyseBereich }) {
  const { data, isLoading, isError, refetch } = useQuery({
    queryKey: ["analyse", "ventile", bereich],
    queryFn: () => fetchVentile(bereich),
  });

  return (
    <section data-testid="analyse-ventile">
      <header>
        <h2 className="text-text-primary text-lg font-medium">
          Ventile und Heizkörper
        </h2>
        <p className="text-text-secondary mt-1 text-sm">
          Welcher Heizkörper am Anschlag arbeitet — und welches Zimmer warm
          wird, ohne zu heizen.
        </p>
      </header>

      {isLoading ? (
        <AnalyseSkelett hoehe="h-72" />
      ) : isError || data === undefined ? (
        <AnalyseFehler
          gegenstand="Die Ventil-Listen"
          onWiederholen={() => void refetch()}
        />
      ) : (
        <>
          <OhneGueltigeWerte anzahl={data.geraete_ohne_ventilwerte} />
          <AmLimit daten={data} />
          <ZuWarm daten={data} />
          <p className="text-text-tertiary mt-6 text-xs">
            Zeitraum {formatCalendarDate(data.von)} bis{" "}
            {formatCalendarDate(data.bis)}. Ein Gerät steht in einer Liste, wenn
            es mindestens {data.schwelle_anteil_pct} % des Zeitraums in diesem
            Zustand war. Die Belegung ist hier <strong>nicht</strong> gefiltert
            — ein Ventil am Anschlag ist auch in einem leeren Zimmer ein Befund;
            wie viele Messwerte aus belegter Zeit stammen, steht in der Zeile.
          </p>
        </>
      )}
    </section>
  );
}

function AmLimit({ daten }: { daten: Ventile }) {
  const [sortierung, setSortierung] = useState<SortZustand>({
    spalte: "anteil",
    absteigend: true,
  });
  const zeilen = useMemo(
    () => sortiere(daten.am_limit, sortierung, "anteil_limit_pct"),
    [daten.am_limit, sortierung],
  );

  return (
    <div className="mt-6">
      <h3 className="text-text-primary text-base font-medium">
        Am Limit ({daten.am_limit.length})
      </h3>
      <p className="text-text-secondary mt-1 text-sm">
        Ventil ≥ {daten.limit_pct} % offen. „Soll am Limit" sagt, ob das Zimmer
        dabei seine Wunschtemperatur gehalten hat — <strong>nein</strong> heißt
        entlüften oder Heizkörper prüfen, <strong>ja</strong> heißt knapp
        bemessen, aber es reicht. Als gehalten gilt es ab{" "}
        {daten.schwelle_soll_pct} % der Messwerte am Limit; die Zahl in Klammern
        sagt, wie viele es waren.
      </p>
      {daten.am_limit.length === 0 ? (
        <p
          className="text-text-secondary mt-3 text-sm"
          data-testid="analyse-ventile-limit-leer"
        >
          Kein Heizkörper war in diesem Zeitraum anhaltend am Anschlag.
        </p>
      ) : (
        <div className="mt-3 overflow-x-auto">
          <table
            className="w-full min-w-[52rem] text-sm"
            data-testid="analyse-ventile-limit"
          >
            <thead>
              <tr className="text-text-tertiary border-border border-b text-left text-xs">
                <SortKopf
                  spalte="zimmer"
                  zustand={sortierung}
                  setzen={setSortierung}
                >
                  Zimmer
                </SortKopf>
                <th scope="col" className="py-2 pr-3 font-medium">
                  Zone / Gerät
                </th>
                <SortKopf
                  spalte="anteil"
                  zustand={sortierung}
                  setzen={setSortierung}
                >
                  Anteil am Limit
                </SortKopf>
                <SortKopf
                  spalte="oeffnung"
                  zustand={sortierung}
                  setzen={setSortierung}
                >
                  Öffnung im Mittel
                </SortKopf>
                <th scope="col" className="py-2 pr-3 font-medium">
                  Soll am Limit
                </th>
                <SortKopf
                  spalte="messwerte"
                  zustand={sortierung}
                  setzen={setSortierung}
                >
                  Messwerte
                </SortKopf>
              </tr>
            </thead>
            <tbody>
              {zeilen.map((z) => (
                <tr
                  key={z.device_id}
                  className="border-border/60 border-b last:border-0"
                >
                  <ZimmerZelle zeile={z} />
                  <ZoneZelle zeile={z} />
                  <td className="py-2 pr-3 tabular-nums">
                    {prozent(z.anteil_limit_pct)}
                  </td>
                  <td className="py-2 pr-3 tabular-nums">
                    {prozent(z.oeffnung_mittel_pct)}
                  </td>
                  <td className="py-2 pr-3">
                    <SollAmLimit zeile={z} />
                  </td>
                  <MesswerteZelle zeile={z} />
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

function ZuWarm({ daten }: { daten: Ventile }) {
  const [sortierung, setSortierung] = useState<SortZustand>({
    spalte: "anteil",
    absteigend: true,
  });
  const zeilen = useMemo(
    () => sortiere(daten.zu_warm, sortierung, "anteil_zu_warm_pct"),
    [daten.zu_warm, sortierung],
  );

  return (
    <div className="mt-8">
      <h3 className="text-text-primary text-base font-medium">
        Zu warm ohne Heizen ({daten.zu_warm.length})
      </h3>
      <p className="text-text-secondary mt-1 text-sm">
        Ventil ≤ {daten.zu_pct} % offen und das Zimmer trotzdem mehr als{" "}
        {daten.zu_warm_delta_k.toFixed(1).replace(".", ",")} K über seinem Soll.
        In Frage kommt: {daten.zu_warm_ursachen.join(", ")} — welche davon, sagt
        diese Liste <strong>nicht</strong>; das sieht man im Zimmer.
      </p>
      {daten.zu_warm.length === 0 ? (
        <p
          className="text-text-secondary mt-3 text-sm"
          data-testid="analyse-ventile-warm-leer"
        >
          Kein Zimmer wurde in diesem Zeitraum anhaltend warm, ohne zu heizen.
        </p>
      ) : (
        <div className="mt-3 overflow-x-auto">
          <table
            className="w-full min-w-[52rem] text-sm"
            data-testid="analyse-ventile-warm"
          >
            <thead>
              <tr className="text-text-tertiary border-border border-b text-left text-xs">
                <SortKopf
                  spalte="zimmer"
                  zustand={sortierung}
                  setzen={setSortierung}
                >
                  Zimmer
                </SortKopf>
                <th scope="col" className="py-2 pr-3 font-medium">
                  Zone / Gerät
                </th>
                <SortKopf
                  spalte="anteil"
                  zustand={sortierung}
                  setzen={setSortierung}
                >
                  Anteil zu warm
                </SortKopf>
                <th scope="col" className="py-2 pr-3 font-medium">
                  über Soll im Mittel
                </th>
                <SortKopf
                  spalte="oeffnung"
                  zustand={sortierung}
                  setzen={setSortierung}
                >
                  Öffnung im Mittel
                </SortKopf>
                <SortKopf
                  spalte="messwerte"
                  zustand={sortierung}
                  setzen={setSortierung}
                >
                  Messwerte
                </SortKopf>
              </tr>
            </thead>
            <tbody>
              {zeilen.map((z) => (
                <tr
                  key={z.device_id}
                  className="border-border/60 border-b last:border-0"
                >
                  <ZimmerZelle zeile={z} />
                  <ZoneZelle zeile={z} />
                  <td className="py-2 pr-3 tabular-nums">
                    {prozent(z.anteil_zu_warm_pct)}
                  </td>
                  <td className="py-2 pr-3 tabular-nums">
                    {kelvin(z.zu_warm_delta_k)}
                  </td>
                  <td className="py-2 pr-3 tabular-nums">
                    {prozent(z.oeffnung_mittel_pct)}
                  </td>
                  <MesswerteZelle zeile={z} />
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

/**
 * Ein Spaltenkopf, der sortiert — mit `aria-sort`.
 *
 * Der Kopf trägt sichtbaren Text (§5.57); das Zeichen daneben sagt die
 * Richtung, und `aria-sort` sagt sie der Vorlesefunktion.
 */
function SortKopf({
  spalte,
  zustand,
  setzen,
  children,
}: {
  spalte: SortSpalte;
  zustand: SortZustand;
  setzen: (wert: SortZustand) => void;
  children: React.ReactNode;
}) {
  const aktiv = zustand.spalte === spalte;
  return (
    <th
      scope="col"
      className="py-2 pr-3 font-medium"
      aria-sort={
        aktiv ? (zustand.absteigend ? "descending" : "ascending") : "none"
      }
    >
      <button
        type="button"
        className="text-text-tertiary hover:text-text-primary inline-flex items-center gap-1"
        onClick={() =>
          setzen({ spalte, absteigend: aktiv ? !zustand.absteigend : true })
        }
      >
        {children}
        <span aria-hidden="true" className="text-[10px]">
          {aktiv ? (zustand.absteigend ? "▼" : "▲") : "↕"}
        </span>
      </button>
    </th>
  );
}

/** Das Zimmer mit Weg dorthin — von der Liste in den Fall (§5.16). */
function ZimmerZelle({ zeile }: { zeile: Ventilzeile }) {
  return (
    <td className="py-2 pr-3 whitespace-nowrap">
      <Link
        href={`/zimmer/${zeile.room_id}` as never}
        className="text-primary hover:underline"
      >
        {zeile.zimmer}
      </Link>
    </td>
  );
}

function ZoneZelle({ zeile }: { zeile: Ventilzeile }) {
  return (
    <td className="py-2 pr-3">
      <span className="text-text-primary">{zeile.zone}</span>
      <span className="text-text-tertiary"> · {zeile.etikett}</span>
    </td>
  );
}

function MesswerteZelle({ zeile }: { zeile: Ventilzeile }) {
  return (
    <td className="text-text-tertiary py-2 pr-3 tabular-nums">
      {zeile.messwerte}
      <span className="text-text-tertiary">
        {" "}
        ({zeile.messwerte_belegt} belegt)
      </span>
    </td>
  );
}

/**
 * „ja" / „nein" / „–".
 *
 * Das „–" ist der Punkt: `null` heißt „war nie am Limit" und ist kein
 * verfehltes Soll. Der Anteil steht daneben, damit „ja" nicht aus zwei
 * Messwerten kommt, ohne dass man es sieht.
 */
function SollAmLimit({ zeile }: { zeile: Ventilzeile }) {
  if (zeile.soll_erreicht === null) {
    return <span className="text-text-tertiary">–</span>;
  }
  return (
    <span className={zeile.soll_erreicht ? "text-success" : "text-error"}>
      {zeile.soll_erreicht ? "ja" : "nein"}
      <span className="text-text-tertiary tabular-nums">
        {" "}
        ({prozent(zeile.soll_anteil_am_limit_pct)})
      </span>
    </span>
  );
}

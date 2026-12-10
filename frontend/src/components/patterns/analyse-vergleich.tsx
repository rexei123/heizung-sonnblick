"use client";

/**
 * Unterreiter „Vergleich" des Reiters Analyse (05.12.2026).
 *
 * Dieselbe Frage dreimal gestellt: nach Etage, nach Himmelsrichtung, nach
 * Raumtyp. Antwort ist jedes Mal eine Gruppe, die auffällt — und von der
 * aus man ins Zimmer schauen kann.
 *
 * **Der Vorbehalt steht neben den Zahlen und kommt aus der Antwort.**
 * Verglichen wird nur, was belegt war, und nur im selben Zeitraum — also
 * beim selben Wetter. Eine hier getippte Fußnote würde von der Zahl
 * weglaufen, sobald das Backend die Bedingung ändert (§5.77).
 *
 * **Heizbedarf als mittlere Ventilöffnung in Prozent** (08.12.2026).
 * Vorher stand hier die Rohzahl „Ventilstunden-% je Zimmer". Sie war
 * schon durch die Zimmerzahl geteilt — eine Etage mit zwanzig Zimmern
 * hatte also nicht automatisch den höchsten Wert —, hing aber weiter an
 * der Länge des Fensters: 26,6 % sind in sieben wie in dreißig Tagen
 * dieselbe Aussage, 464177 Ventilstunden-% nicht. Die Rohzahl bleibt in
 * der Antwort.
 *
 * **Drei Spalten für die Übersteuerungen, nicht zwei.** „Hoch", „runter"
 * und „ohne Richtung": war zum Zeitpunkt der Drehung kein Sollwert der
 * Steuerung auffindbar, ist die Richtung unbekannt. Sie zu raten hieße,
 * eine Zahl zu zeigen, die wie eine Messung aussieht.
 */

import { useQuery } from "@tanstack/react-query";
import { useMemo } from "react";
import {
  Bar,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { AnalyseFehler, AnalyseSkelett } from "@/components/patterns/analyse-zustand";
import { ChartContainer } from "@/components/patterns/chart-container";
import { ventilProzent } from "@/components/patterns/heizbedarf-kachel";
import { Button } from "@/components/ui/button";
import {
  fetchVergleich,
  GRUPPIERUNG_TEXT,
  GRUPPIERUNGEN,
  type AnalyseBereich,
  type Gruppierung,
  type Vergleich,
  type Vergleichsgruppe,
} from "@/lib/api/analyse";
import { formatCalendarDate } from "@/lib/format";

function zahl(wert: number | null, stellen = 1, einheit = ""): string {
  if (wert === null) return "–";
  return `${wert.toFixed(stellen).replace(".", ",")}${einheit}`;
}

function prozent(wert: number | null): string {
  return wert === null ? "–" : `${wert} %`;
}

export function AnalyseVergleich({
  bereich,
  gruppierung,
  onGruppierungChange,
}: {
  bereich: AnalyseBereich;
  gruppierung: Gruppierung;
  onGruppierungChange: (wert: Gruppierung) => void;
}) {
  const { data, isLoading, isError, refetch } = useQuery({
    queryKey: ["analyse", "vergleich", bereich, gruppierung],
    queryFn: () => fetchVergleich(bereich, gruppierung),
  });

  return (
    <section data-testid="analyse-vergleich">
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-text-primary text-lg font-medium">
            Vergleich der Gruppen
          </h2>
          <p className="text-text-secondary mt-1 text-sm">
            Welche Etage, welche Himmelsrichtung, welcher Raumtyp braucht mehr —
            bei gleicher Belegung und gleichem Wetter.
          </p>
        </div>
        <div
          className="flex flex-wrap items-center gap-2"
          role="group"
          aria-label="Gruppierung"
        >
          {GRUPPIERUNGEN.map((g) => (
            <Button
              key={g}
              size="sm"
              variant={gruppierung === g ? "primary" : "secondary"}
              onClick={() => onGruppierungChange(g)}
              aria-pressed={gruppierung === g}
              data-testid={`analyse-vergleich-${g}`}
            >
              {GRUPPIERUNG_TEXT[g]}
            </Button>
          ))}
        </div>
      </header>

      {isLoading ? (
        <AnalyseSkelett hoehe="h-72" />
      ) : isError || data === undefined ? (
        <AnalyseFehler
          gegenstand="Die Vergleichszahlen"
          onWiederholen={() => void refetch()}
        />
      ) : (
        <>
          {/* Der Satz steht über den Zahlen und nicht unter der Tabelle:
              wer die Zahlen liest, hat ihn gelesen. */}
          <p
            className="text-text-tertiary mt-4 text-xs"
            data-testid="analyse-vergleich-bedingung"
          >
            {data.bedingung}
          </p>
          {data.gruppen.length === 0 ? (
            <p
              className="text-text-secondary mt-4 text-sm"
              data-testid="analyse-vergleich-leer"
            >
              Für diese Gruppierung liegen keine Gruppen vor.
            </p>
          ) : (
            <>
              <Diagramm daten={data} />
              <Gruppentabelle daten={data} />
            </>
          )}
        </>
      )}
    </section>
  );
}

/**
 * Ventilöffnung als Balken, Innentemperatur als Linie.
 *
 * Zwei Achsen, weil zwei Größen. Gruppen ohne Daten bleiben als Lücke
 * stehen und werden nicht übersprungen: dass eine Etage keine Messwerte
 * hat, ist die Auskunft, nach der jemand sucht.
 *
 * Die Prozent-Achse ist auf 0 bis 100 festgelegt (wie im Unterreiter
 * Haus): bei einer Größe mit festem Dach sagt eine mitwachsende Achse
 * mehr über die Achse als über die Etage.
 */
function Diagramm({ daten }: { daten: Vergleich }) {
  const reihen = useMemo(
    () =>
      daten.gruppen.map((g) => ({
        label: g.bezeichnung,
        ventil: g.ventil_mittel_pct,
        innen: g.innen_mittel_c,
      })),
    [daten.gruppen],
  );

  return (
    <div className="mt-6">
      <ChartContainer testId="analyse-vergleich-chart">
        <ComposedChart
          data={reihen}
          margin={{ top: 8, right: 8, bottom: 8, left: 0 }}
        >
          <CartesianGrid stroke="var(--color-border)" strokeDasharray="3 3" />
          <XAxis
            dataKey="label"
            tick={{ fill: "var(--color-text-tertiary)", fontSize: 12 }}
            stroke="var(--color-border)"
          />
          <YAxis
            yAxisId="ventil"
            domain={[0, 100]}
            unit=" %"
            width={60}
            tick={{ fill: "var(--color-text-tertiary)", fontSize: 12 }}
            stroke="var(--color-border)"
          />
          <YAxis
            yAxisId="grad"
            orientation="right"
            unit=" °C"
            width={60}
            tick={{ fill: "var(--color-text-tertiary)", fontSize: 12 }}
            stroke="var(--color-border)"
          />
          <Tooltip
            contentStyle={{
              background: "var(--color-surface)",
              border: "1px solid var(--color-border)",
              borderRadius: 6,
              fontSize: 12,
            }}
          />
          <Legend wrapperStyle={{ fontSize: 12 }} />
          <Bar
            yAxisId="ventil"
            dataKey="ventil"
            name="Ventilöffnung (%)"
            fill="var(--color-primary)"
            fillOpacity={0.55}
          />
          <Line
            yAxisId="grad"
            type="monotone"
            dataKey="innen"
            name="Innen (belegt)"
            stroke="var(--color-info)"
            dot
            strokeWidth={2}
            connectNulls={false}
          />
        </ComposedChart>
      </ChartContainer>
    </div>
  );
}

function Gruppentabelle({ daten }: { daten: Vergleich }) {
  return (
    <div className="mt-6 overflow-x-auto">
      <table
        className="w-full min-w-[56rem] text-sm"
        data-testid="analyse-vergleich-tabelle"
      >
        <caption className="text-text-tertiary sr-only">
          Vergleich nach {GRUPPIERUNG_TEXT[daten.gruppierung]} von{" "}
          {formatCalendarDate(daten.von)} bis {formatCalendarDate(daten.bis)}
        </caption>
        <thead>
          <tr className="text-text-tertiary border-border border-b text-left text-xs">
            <th scope="col" className="py-2 pr-3 font-medium">
              {GRUPPIERUNG_TEXT[daten.gruppierung]}
            </th>
            <th scope="col" className="py-2 pr-3 font-medium">
              Zimmer
            </th>
            <th scope="col" className="py-2 pr-3 font-medium">
              Innen (belegt)
            </th>
            <th scope="col" className="py-2 pr-3 font-medium">
              Ventilöffnung
            </th>
            <th scope="col" className="py-2 pr-3 font-medium">
              Komfort
            </th>
            <th scope="col" className="py-2 pr-3 font-medium">
              Gast dreht hoch
            </th>
            <th scope="col" className="py-2 pr-3 font-medium">
              Gast dreht runter
            </th>
            <th scope="col" className="py-2 pr-3 font-medium">
              ohne Richtung
            </th>
            <th scope="col" className="py-2 pr-3 font-medium">
              Messwerte
            </th>
          </tr>
        </thead>
        <tbody>
          {daten.gruppen.map((g) => (
            <Gruppenzeile key={g.schluessel} gruppe={g} />
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Gruppenzeile({ gruppe }: { gruppe: Vergleichsgruppe }) {
  return (
    <tr className="border-border/60 border-b last:border-0">
      <td className="text-text-primary py-2 pr-3 whitespace-nowrap">
        {gruppe.bezeichnung}
      </td>
      <td className="py-2 pr-3 tabular-nums">
        {gruppe.zimmer}
        <span className="text-text-tertiary">
          {" "}
          ({gruppe.zimmer_mit_daten} mit Daten)
        </span>
      </td>
      <td className="py-2 pr-3 tabular-nums">
        {zahl(gruppe.innen_mittel_c, 1, " °C")}
      </td>
      <td className="py-2 pr-3 tabular-nums">
        {ventilProzent(gruppe.ventil_mittel_pct)}
        {gruppe.zimmer_mit_ventil > 0 &&
        gruppe.zimmer_mit_ventil < gruppe.zimmer_mit_daten ? (
          // Der Nenner weicht ab: ein Thermostat kann Temperatur melden
          // und die Ventilstellung nicht. Ohne diesen Hinweis sähe die
          // Zeile aus, als stünden alle Zimmer der Gruppe dahinter.
          <span className="text-text-tertiary">
            {" "}
            ({gruppe.zimmer_mit_ventil} mit Ventildaten)
          </span>
        ) : null}
      </td>
      <td className="py-2 pr-3 tabular-nums">
        {prozent(gruppe.komfortquote_pct)}
      </td>
      <td className="py-2 pr-3 tabular-nums">{gruppe.uebersteuerungen_hoch}</td>
      <td className="py-2 pr-3 tabular-nums">
        {gruppe.uebersteuerungen_runter}
      </td>
      <td className="text-text-tertiary py-2 pr-3 tabular-nums">
        {gruppe.ohne_richtung}
      </td>
      <td className="text-text-tertiary py-2 pr-3 tabular-nums">
        {gruppe.messwerte}
      </td>
    </tr>
  );
}

"use client";

/**
 * Unterreiter „Haus" des Reiters Analyse (05.12.2026).
 *
 * Eine Zeile je Ortszeit-Tag, als Diagramm und als Tabelle, dazu die CSV
 * zum Weitergeben.
 *
 * **Der Heizbedarf steht als Ventilöffnung in Prozent da** und nicht
 * mehr als Rohzahl in „Ventilstunden-%" (08.12.2026). Die Rohzahl war
 * eine Summe über Geräte und Zeit; auf Produktion stand `464177` in der
 * Kachel, und mit dieser Zahl kann niemand etwas anfangen. Sie bleibt in
 * der Antwort und in der CSV. Wo die Einheit noch auftaucht, kommt sie
 * weiter **aus der Antwort** und nie als getippter Text: sie heißt nie
 * kWh, und genau das nennt die Spezifikation unter Risiken.
 *
 * **Kein `new Date()` auf einen Kalendertag.** Die Tage kommen als
 * `YYYY-MM-DD`; `new Date("2026-12-05")` ist UTC-Mitternacht und westlich
 * von UTC der Vortag (§5.74). Beschriftet wird aus dem String.
 *
 * **Eine Lücke bleibt eine Lücke.** Fehlt ein Wert, steht „–" und nicht
 * 0: ein Tag ohne Meldungen ist nicht ein Tag ohne Heizen. Die Spalte
 * „Messwerte" sagt, wie viel hinter einer Zeile steht.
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
import {
  HeizbedarfKachel,
  ventilProzent,
} from "@/components/patterns/heizbedarf-kachel";
import { Button } from "@/components/ui/button";
import {
  fetchHausanalyse,
  hausanalyseCsvPfad,
  type AnalyseBereich,
  type Hausanalyse,
  type Haustag,
} from "@/lib/api/analyse";
import { formatCalendarDate } from "@/lib/format";

/** „05.12." — Tag und Monat reichen auf der Achse. */
function achsenLabel(tag: string): string {
  const teile = tag.split("-");
  return teile.length === 3 ? `${teile[2]}.${teile[1]}.` : tag;
}

function zahl(wert: number | null, stellen = 1, einheit = ""): string {
  if (wert === null) return "–";
  return `${wert.toFixed(stellen).replace(".", ",")}${einheit}`;
}

function prozent(wert: number | null): string {
  return wert === null ? "–" : `${wert} %`;
}

export function AnalyseHaus({ bereich }: { bereich: AnalyseBereich }) {
  const { data, isLoading, isError, refetch } = useQuery({
    queryKey: ["analyse", "haus", bereich],
    queryFn: () => fetchHausanalyse(bereich),
  });

  return (
    <section data-testid="analyse-haus">
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-text-primary text-lg font-medium">
            Tageswerte des Hauses
          </h2>
          <p className="text-text-secondary mt-1 text-sm">
            Innen gegen außen, Belegung, Heizbedarf und Komfort — Tag für Tag in
            Ortszeit.
          </p>
        </div>
        <Button size="sm" variant="secondary" icon="download" asChild>
          {/* Ein Link und kein Knopf: der Browser lädt die Datei selbst,
              mit dem Namen aus `Content-Disposition`. */}
          <a href={hausanalyseCsvPfad(bereich)} data-testid="analyse-haus-csv">
            CSV (Tageszeilen)
          </a>
        </Button>
      </header>

      {isLoading ? (
        <AnalyseSkelett hoehe="h-72" />
      ) : isError || data === undefined ? (
        <AnalyseFehler
          gegenstand="Die Tageswerte"
          onWiederholen={() => void refetch()}
        />
      ) : data.tage.length === 0 ? (
        <p
          className="text-text-secondary mt-4 text-sm"
          data-testid="analyse-haus-leer"
        >
          Für diesen Zeitraum liegen noch keine Tageswerte vor.
        </p>
      ) : (
        <>
          <Kennzahlen daten={data} />
          <Diagramm daten={data} />
          <Tagestabelle daten={data} />
        </>
      )}
    </section>
  );
}

/**
 * Die Mittel über das Fenster.
 *
 * **Die Tage werden mit ihren Messwerten gewichtet**, nicht als Mittel
 * der Tagesmittel: ein Tag mit drei Meldungen zählt sonst so schwer wie
 * einer mit dreihundert. Der Index ist eine **Summe** und wird summiert,
 * nicht gemittelt.
 *
 * Gewogen werden hier **Tage** — nicht Thermostate. Der Tageswert selbst
 * ist seit dem 06.12.2026 ein Mittel über die *Zimmer* (erst je Zimmer,
 * dann über die Zimmer, siehe `hausanalyse._INNEN_SQL`); diese Rechnung
 * legt die Tage zusammen und sagt dabei, wie gut ein Tag belegt war. Der
 * Hinweis unter der Zahl nennt deshalb ausdrücklich die Tage: „nach
 * Messwerten gewichtet" allein wäre nach der Korrektur zweideutig
 * geworden und hätte wie die alte, falsche Rechnung geklungen
 * (Paragraph 5.77).
 */
function Kennzahlen({ daten }: { daten: Hausanalyse }) {
  const k = useMemo(() => {
    let gewicht = 0;
    let innenSumme = 0;
    let komfortSumme = 0;
    let komfortTage = 0;
    let panelSumme = 0;
    let panelTage = 0;
    for (const t of daten.tage) {
      if (t.innen_mittel_c !== null && t.messwerte > 0) {
        innenSumme += t.innen_mittel_c * t.messwerte;
        gewicht += t.messwerte;
      }
      if (t.komfortquote_pct !== null) {
        komfortSumme += t.komfortquote_pct;
        komfortTage += 1;
      }
      if (t.panel_kwh !== null) {
        panelSumme += t.panel_kwh;
        panelTage += 1;
      }
    }
    return {
      innen: gewicht > 0 ? innenSumme / gewicht : null,
      komfort: komfortTage > 0 ? Math.round(komfortSumme / komfortTage) : null,
      panel: panelTage > 0 ? panelSumme : null,
    };
  }, [daten.tage]);

  return (
    <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
      <Kennzahl
        bezeichnung="Innen im Mittel"
        wert={zahl(k.innen, 1, " °C")}
        hinweis="Tage nach Messwerten gewichtet"
        testId="analyse-haus-innen"
      />
      {/* Die Hauptzahl kommt fertig aus der Antwort — samt Vergleich
          zum Vorzeitraum. Hier wird keine Summe mehr gebildet: eine
          Summe über Tage hätte denselben Mangel wie die Rohzahl. */}
      <HeizbedarfKachel heizbedarf={daten.heizbedarf} testId="analyse-haus-heizbedarf" />
      <Kennzahl
        bezeichnung="Komfortquote"
        wert={prozent(k.komfort)}
        hinweis="belegte Zimmer halten ihr Soll"
        testId="analyse-haus-komfort"
      />
      <Kennzahl
        bezeichnung="Infrarot-Panels"
        wert={zahl(k.panel, 2, " kWh")}
        hinweis="aus dem Gerätezähler"
        testId="analyse-haus-panel"
      />
    </div>
  );
}

function Kennzahl({
  bezeichnung,
  wert,
  hinweis,
  testId,
}: {
  bezeichnung: string;
  wert: string;
  hinweis?: string;
  testId?: string;
}) {
  return (
    <div className="bg-surface-alt rounded-md p-3" data-testid={testId}>
      <p className="text-text-tertiary text-xs">{bezeichnung}</p>
      <p className="text-text-primary mt-1 text-xl font-medium tabular-nums">
        {wert}
      </p>
      {hinweis ? (
        <p className="text-text-tertiary mt-1 text-xs">{hinweis}</p>
      ) : null}
    </div>
  );
}

/**
 * Ventilöffnung als Balken, Innen und Außen als Linien.
 *
 * Zwei Achsen, weil zwei Größen: links Prozent, rechts Grad Celsius.
 * Eine gemeinsame Achse würde die Temperaturkurven zu einem flachen
 * Strich am Boden machen.
 *
 * Die linke Achse ist seit dem 08.12.2026 **auf 0 bis 100 festgelegt**.
 * Eine mitwachsende Achse hätte aus einem milden Tag mit 4 Prozent
 * einen hohen Balken gemacht — bei einer Prozentzahl mit festem Dach ist
 * das irreführend, bei der alten Rohzahl ohne Dach war es
 * unvermeidlich.
 */
function Diagramm({ daten }: { daten: Hausanalyse }) {
  const reihen = useMemo(
    () =>
      daten.tage.map((t) => ({
        label: achsenLabel(t.tag),
        ventil: t.ventil_mittel_pct,
        innen: t.innen_mittel_c,
        aussen: t.aussen_mittel_c,
      })),
    [daten.tage],
  );
  // Bei dreißig oder mehr Tagen jede zweite Beschriftung — sonst
  // überlappen die Datumsangaben auf schmalen Fenstern.
  const abstand = reihen.length > 14 ? 1 : 0;

  return (
    <div className="mt-6">
      <ChartContainer testId="analyse-haus-chart">
        <ComposedChart
          data={reihen}
          margin={{ top: 8, right: 8, bottom: 8, left: 0 }}
        >
          <CartesianGrid stroke="var(--color-border)" strokeDasharray="3 3" />
          <XAxis
            dataKey="label"
            interval={abstand}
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
            name="Innen"
            stroke="var(--color-info)"
            dot={false}
            strokeWidth={2}
            connectNulls={false}
          />
          <Line
            yAxisId="grad"
            type="monotone"
            dataKey="aussen"
            name="Außen"
            stroke="var(--color-success)"
            dot={false}
            strokeWidth={2}
            strokeDasharray="5 3"
            connectNulls={false}
          />
        </ComposedChart>
      </ChartContainer>
    </div>
  );
}

function Tagestabelle({ daten }: { daten: Hausanalyse }) {
  return (
    <div className="mt-6 overflow-x-auto">
      <table
        className="w-full min-w-[56rem] text-sm"
        data-testid="analyse-haus-tabelle"
      >
        <caption className="text-text-tertiary sr-only">
          Tageswerte des Hauses von {formatCalendarDate(daten.von)} bis{" "}
          {formatCalendarDate(daten.bis)}
        </caption>
        <thead>
          <tr className="text-text-tertiary border-border border-b text-left text-xs">
            <th scope="col" className="py-2 pr-3 font-medium">
              Tag
            </th>
            <th scope="col" className="py-2 pr-3 font-medium">
              Innen
            </th>
            <th scope="col" className="py-2 pr-3 font-medium">
              Außen
            </th>
            <th scope="col" className="py-2 pr-3 font-medium">
              Belegung
            </th>
            <th scope="col" className="py-2 pr-3 font-medium">
              Ventilöffnung
            </th>
            <th scope="col" className="py-2 pr-3 font-medium">
              Komfort
            </th>
            <th scope="col" className="py-2 pr-3 font-medium">
              Absenkstunden
            </th>
            <th scope="col" className="py-2 pr-3 font-medium">
              Panels
            </th>
            <th scope="col" className="py-2 pr-3 font-medium">
              Messwerte
            </th>
          </tr>
        </thead>
        <tbody>
          {[...daten.tage].reverse().map((t) => (
            <Tageszeile key={t.tag} tag={t} />
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Tageszeile({ tag }: { tag: Haustag }) {
  return (
    <tr className="border-border/60 border-b last:border-0">
      <td className="text-text-primary py-2 pr-3 whitespace-nowrap">
        {formatCalendarDate(tag.tag)}
      </td>
      <td className="py-2 pr-3 tabular-nums">
        {zahl(tag.innen_mittel_c, 1, " °C")}
      </td>
      <td className="py-2 pr-3 tabular-nums">
        {zahl(tag.aussen_mittel_c, 1, " °C")}
      </td>
      <td className="py-2 pr-3 tabular-nums">
        {prozent(tag.belegungsquote_pct)}
        <span className="text-text-tertiary">
          {" "}
          ({tag.zimmer_belegt}/{tag.zimmer_gesamt})
        </span>
      </td>
      <td className="py-2 pr-3 tabular-nums">
        {ventilProzent(tag.ventil_mittel_pct)}
      </td>
      <td className="py-2 pr-3 tabular-nums">
        {prozent(tag.komfortquote_pct)}
      </td>
      <td className="py-2 pr-3 tabular-nums">
        {zahl(tag.absenkstunden_h, 1, " h")}
      </td>
      <td className="py-2 pr-3 tabular-nums">
        {zahl(tag.panel_kwh, 2, " kWh")}
      </td>
      <td className="text-text-tertiary py-2 pr-3 tabular-nums">
        {tag.messwerte}
      </td>
    </tr>
  );
}

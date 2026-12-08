"use client";

/**
 * Unterreiter „Wetter und Energie" (05.12.2026).
 *
 * Drei Dinge: der Wetterverlauf, die Heizgradtage und die Energiesignatur
 * — Heizbedarf je Tag über den Heizgradtagen, Ausreißer markiert.
 *
 * **Die Quellenangabe steht sichtbar auf der Seite.** Die Daten kommen
 * unter CC BY 4.0 vom GeoSphere Austria Data Hub; die Nennung ist
 * Lizenzpflicht und keine Höflichkeit. Der Text kommt aus der Antwort,
 * damit er an einer Stelle steht.
 *
 * **„Sammelt Daten" statt eines leeren Diagramms.** Solange weniger als
 * `min_tage` Wettertage vorliegen, gibt es keine Signatur — und dann
 * steht hier, wie viele Tage fehlen. Ein leeres Bild ohne Erklärung ist
 * der Fehler aus §5.76: die Wirkung muss sichtbar sein, nicht nur
 * abwesend.
 *
 * **Die Hauptzahl steht auch hier** (08.12.2026): mittlere
 * Ventilöffnung in Prozent, dieselbe Kachel wie im Unterreiter Haus und
 * aus derselben Antwort. Sie steht oben, weil dieser Reiter erklärt,
 * *warum* sie so ist — Kälte und Heizgradtage. Die **Rohzahl** in
 * „Ventilstunden-%" ist aus den Kacheln verschwunden; sie bleibt allein
 * auf der Achse der Energiesignatur, und dort steht, warum (siehe
 * `Signatur`).
 *
 * **HGT 20/12, österreichische Definition.** Heizgrenze 12 °C,
 * Norm-Raumtemperatur 20 °C. Die deutsche VDI 2067 rechnet mit 15 °C;
 * die Quellen stehen im Handbuch und im RUNBOOK §10bo.
 */

import { useQuery } from "@tanstack/react-query";
import { useMemo } from "react";
import {
  CartesianGrid,
  Cell,
  ComposedChart,
  Legend,
  Line,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { AnalyseFehler, AnalyseSkelett } from "@/components/patterns/analyse-zustand";
import { ChartContainer } from "@/components/patterns/chart-container";
import { HeizbedarfKachel } from "@/components/patterns/heizbedarf-kachel";
import {
  fetchWetterEnergie,
  type AnalyseBereich,
  type Energiesignatur,
  type WetterEnergie,
  type Wetterstand,
} from "@/lib/api/analyse";
import { formatCalendarDate, formatDateTime } from "@/lib/format";

function achsenLabel(tag: string): string {
  const teile = tag.split("-");
  return teile.length === 3 ? `${teile[2]}.${teile[1]}.` : tag;
}

function zahl(wert: number | null, stellen = 1, einheit = ""): string {
  if (wert === null) return "–";
  return `${wert.toFixed(stellen).replace(".", ",")}${einheit}`;
}

export function AnalyseWetterEnergie({ bereich }: { bereich: AnalyseBereich }) {
  const { data, isLoading, isError, refetch } = useQuery({
    queryKey: ["analyse", "wetter-energie", bereich],
    queryFn: () => fetchWetterEnergie(bereich),
  });

  return (
    <section data-testid="analyse-wetter">
      <header>
        <h2 className="text-text-primary text-lg font-medium">
          Wetter und Energie
        </h2>
        <p className="text-text-secondary mt-1 text-sm">
          Außenwetter, Heizgradtage (HGT 20/12) und der Heizbedarf über dem
          Wetter.
        </p>
      </header>

      {isLoading ? (
        <AnalyseSkelett hoehe="h-72" />
      ) : isError || data === undefined ? (
        <AnalyseFehler
          gegenstand="Die Wetterdaten"
          onWiederholen={() => void refetch()}
        />
      ) : (
        <>
          {/* Eine Kachel in einem Raster aus einer Spalte: dieselbe
              Fläche wie im Unterreiter Haus, damit die Zahl an beiden
              Stellen gleich aussieht und nicht wie zwei Zahlen. */}
          <div className="mt-4 grid grid-cols-1 gap-3 sm:max-w-xs">
            <HeizbedarfKachel
              heizbedarf={data.heizbedarf}
              testId="analyse-wetter-heizbedarf"
            />
          </div>
          <Stand stand={data.stand} />
          {data.wetter.length === 0 ? (
            <p
              className="text-text-secondary mt-4 text-sm"
              data-testid="analyse-wetter-leer"
            >
              Für diesen Zeitraum liegen noch keine Wetterwerte vor.
            </p>
          ) : (
            <Wetterdiagramm daten={data} />
          )}
          <Signatur
            signatur={data.signatur}
            stand={data.stand}
            einheit={data.index_einheit}
          />
          <p
            className="text-text-tertiary mt-6 text-xs"
            data-testid="analyse-wetter-quelle"
          >
            {data.quelle}
          </p>
        </>
      )}
    </section>
  );
}

/**
 * Welche Station, wie viele Tage, und ob es für die Regeln reicht.
 *
 * Die Station steht da, weil sie nicht am Haus steht: die nächstgelegene
 * ist ein paar Kilometer entfernt, die Globalstrahlung kommt von einer
 * zweiten. Wer eine Abweichung sieht, soll wissen, woher die Zahl kommt.
 */
function Stand({ stand }: { stand: Wetterstand }) {
  const fehlend = Math.max(0, stand.min_tage - stand.tage);
  return (
    <div
      className="bg-surface-alt mt-4 rounded-md p-3 text-sm"
      data-testid="analyse-wetter-stand"
    >
      <p className="text-text-primary">
        Station {stand.station_id}
        {stand.strahlung_station_id &&
        stand.strahlung_station_id !== stand.station_id ? (
          <> · Globalstrahlung von Station {stand.strahlung_station_id}</>
        ) : null}
      </p>
      <p className="text-text-secondary mt-1">
        {stand.tage} {stand.tage === 1 ? "Tag" : "Tage"} mit Messwerten (
        {stand.messwerte} Messungen)
        {stand.letzte ? <> · zuletzt {formatDateTime(stand.letzte)}</> : null}
      </p>
      {stand.reicht ? null : (
        <p
          className="text-text-secondary mt-1"
          data-testid="analyse-wetter-sammelt"
        >
          <strong>Sammelt Daten.</strong> Für die Energiesignatur und die
          wetterabhängigen Auffälligkeiten fehlen noch {fehlend}{" "}
          {fehlend === 1 ? "Tag" : "Tage"} (nötig: {stand.min_tage}).
        </p>
      )}
    </div>
  );
}

/** Temperatur als Band aus Min, Mittel und Max, Heizgradtage daneben. */
function Wetterdiagramm({ daten }: { daten: WetterEnergie }) {
  const reihen = useMemo(
    () =>
      daten.wetter.map((t) => ({
        label: achsenLabel(t.tag),
        mittel: t.mittel_c,
        min: t.min_c,
        max: t.max_c,
        hgt: t.hgt_kd,
        sonne: t.sonne_h,
      })),
    [daten.wetter],
  );
  const abstand = reihen.length > 14 ? 1 : 0;

  return (
    <div className="mt-6">
      <ChartContainer testId="analyse-wetter-chart">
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
            yAxisId="grad"
            unit=" °C"
            width={60}
            tick={{ fill: "var(--color-text-tertiary)", fontSize: 12 }}
            stroke="var(--color-border)"
          />
          <YAxis
            yAxisId="hgt"
            orientation="right"
            unit=" Kd"
            width={62}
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
          <Line
            yAxisId="grad"
            type="monotone"
            dataKey="max"
            name="Außen max"
            stroke="var(--color-warning)"
            dot={false}
            strokeWidth={1}
            connectNulls={false}
          />
          <Line
            yAxisId="grad"
            type="monotone"
            dataKey="mittel"
            name="Außen Mittel"
            stroke="var(--color-success)"
            dot={false}
            strokeWidth={2}
            connectNulls={false}
          />
          <Line
            yAxisId="grad"
            type="monotone"
            dataKey="min"
            name="Außen min"
            stroke="var(--color-info)"
            dot={false}
            strokeWidth={1}
            connectNulls={false}
          />
          {/* Stufenlinie: die Heizgradtage sind eine Tagesgröße und
              gelten für den ganzen Tag, nicht für einen Zeitpunkt. */}
          <Line
            yAxisId="hgt"
            type="stepAfter"
            dataKey="hgt"
            name="HGT 20/12"
            stroke="var(--color-primary)"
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

/**
 * Die Energiesignatur als Streubild: ein Punkt je Tag, die Gerade dazu.
 *
 * Ausreißer tragen eine andere Farbe. **Keine Rotfärbung des ganzen
 * Diagramms** — ein Punkt über der Linie ist eine Frage, keine Störung;
 * die Antwort steht später in den Auffälligkeiten (Regel 20).
 */
function Signatur({
  signatur,
  stand,
  einheit,
}: {
  signatur: Energiesignatur | null;
  stand: Wetterstand;
  einheit: string;
}) {
  if (signatur === null) {
    return (
      <div className="mt-6" data-testid="analyse-signatur-fehlt">
        <h3 className="text-text-primary text-base font-medium">
          Energiesignatur
        </h3>
        <p className="text-text-secondary mt-1 text-sm">
          {stand.reicht
            ? "Für diesen Zeitraum liegen keine Heiztage mit Messwerten vor — ohne Heiztage gibt es keine Gerade."
            : `Sammelt Daten: ${stand.tage} von ${stand.min_tage} Tagen.`}
        </p>
      </div>
    );
  }

  const punkte = signatur.punkte.map((p) => ({
    hgt: p.hgt,
    index: p.index,
    erwartet: p.erwartet,
    tag: p.tag,
    ausreisser: p.ausreisser,
  }));
  const ausreisser = signatur.punkte.filter((p) => p.ausreisser);

  return (
    <div className="mt-6" data-testid="analyse-signatur">
      <h3 className="text-text-primary text-base font-medium">
        Energiesignatur
      </h3>
      <p className="text-text-secondary mt-1 text-sm">
        Heizbedarf in {einheit} über den Heizgradtagen, {signatur.tage} Tage.
        Die Gerade steigt um {zahl(signatur.steigung, 2)} je Kelvintag.
      </p>
      {/* **Die einzige Stelle, an der die Rohzahl stehen bleibt.** Die
          Gerade ist auf den Index gelegt — Achsenabschnitt und Steigung
          sind in dieser Einheit —, und die Punkte danebenzulegen, aber
          die Achse in Prozent zu beschriften, wären zwei Einheiten in
          einem Bild. Die Signatur in Prozent zu rechnen ist eine andere
          Regression mit anderen Zahlen (der Nenner schwankt von Tag zu
          Tag mit der Zahl der Messwerte); das ist eine eigene
          Entscheidung und kein Nebeneffekt dieser Korrektur. */}
      <p className="text-text-tertiary mt-1 text-xs">
        Die Achse zeigt die interne Vergleichsgröße in {einheit} — die
        Gerade ist auf sie gelegt. Die Kachel oben nennt dieselbe Lage als
        mittlere Ventilöffnung.
      </p>
      <ChartContainer testId="analyse-signatur-chart">
        <ScatterChart margin={{ top: 8, right: 8, bottom: 8, left: 0 }}>
          <CartesianGrid stroke="var(--color-border)" strokeDasharray="3 3" />
          <XAxis
            type="number"
            dataKey="hgt"
            name="HGT"
            unit=" Kd"
            tick={{ fill: "var(--color-text-tertiary)", fontSize: 12 }}
            stroke="var(--color-border)"
          />
          <YAxis
            type="number"
            dataKey="index"
            name="Heizbedarf"
            width={64}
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
          <Scatter name="Tag" data={punkte} fill="var(--color-info)">
            {punkte.map((p) => (
              <Cell
                key={p.tag}
                fill={
                  p.ausreisser ? "var(--color-warning)" : "var(--color-info)"
                }
              />
            ))}
          </Scatter>
          {/* Die Gerade als zweite Reihe über denselben Punkten: ihre
              Y-Werte sind die erwarteten, und damit liegt sie genau da,
              wo das Backend sie gerechnet hat — nicht an einer zweiten,
              hier nachgerechneten Stelle (§5.53). */}
          <Scatter
            name="erwartet"
            data={[...punkte].sort((a, b) => a.hgt - b.hgt)}
            dataKey="erwartet"
            line={{
              stroke: "var(--color-text-tertiary)",
              strokeDasharray: "5 3",
            }}
            shape={() => <g />}
            legendType="line"
          />
        </ScatterChart>
      </ChartContainer>
      {ausreisser.length > 0 ? (
        <p
          className="text-text-secondary mt-2 text-sm"
          data-testid="analyse-signatur-ausreisser"
        >
          Über der Linie:{" "}
          {ausreisser.map((p) => formatCalendarDate(p.tag)).join(", ")}.
        </p>
      ) : (
        <p className="text-text-tertiary mt-2 text-sm">
          Kein Tag liegt deutlich über der Linie.
        </p>
      )}
    </div>
  );
}

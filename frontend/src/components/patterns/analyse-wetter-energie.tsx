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
 * „Ventilstunden-%" steht seit dem 09.12.2026 nirgends mehr in der
 * Oberfläche: auch die Achse der Energiesignatur zeigt Prozent (siehe
 * `Signatur`, feste Umrechnung über Thermostate × 24 h). In der Antwort
 * und in der CSV bleibt sie.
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
            thermostate={data.heizbedarf.thermostate}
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
  thermostate,
}: {
  signatur: Energiesignatur | null;
  stand: Wetterstand;
  thermostate: number;
}) {
  /**
   * Der Teiler: **Thermostate × 24 Stunden**.
   *
   * Er macht aus der internen Vergleichsgröße die mittlere
   * Ventilöffnung in Prozent — und zwar als **feste** Zahl für alle
   * Tage. Das ist der Grund, warum die Gerade mitgeht: eine lineare
   * Umrechnung verschiebt Punkte und Gerade gleich, die Regression
   * bleibt dieselbe, nur in anderer Einheit. Ein Teiler je Tag (etwa
   * die tatsächliche Zahl der Messwerte) wäre eine **andere**
   * Regression — die Gerade des Backends läge dann nicht mehr auf den
   * Punkten (§5.53: nicht an zweiter Stelle nachrechnen).
   */
  const teiler = thermostate * 24;

  if (signatur === null || teiler <= 0) {
    return (
      <div className="mt-6" data-testid="analyse-signatur-fehlt">
        <h3 className="text-text-primary text-base font-medium">
          Energiesignatur
        </h3>
        <p className="text-text-secondary mt-1 text-sm">
          {teiler <= 0
            ? "Kein Thermostat meldet — ohne Thermostate gibt es keine mittlere Ventilöffnung."
            : stand.reicht
              ? "Für diesen Zeitraum liegen keine Heiztage mit Messwerten vor — ohne Heiztage gibt es keine Gerade."
              : `Sammelt Daten: ${stand.tage} von ${stand.min_tage} Tagen.`}
        </p>
      </div>
    );
  }

  /** Auf eine Stelle gerundet — die Achse zeigt Prozent, nicht Nachkommastellen. */
  const pct = (wert: number) => Math.round((wert / teiler) * 10) / 10;
  const punkte = signatur.punkte.map((p) => ({
    hgt: p.hgt,
    ventil: pct(p.index),
    tag: p.tag,
    ausreisser: p.ausreisser,
  }));
  const ausreisser = signatur.punkte.filter((p) => p.ausreisser);

  /**
   * Die Gerade als **eigene Reihe mit zwei Punkten** — und mit dem
   * Schlüssel `ventil`, denselben, den die Y-Achse führt.
   *
   * **Hier lag ein Fehler, und er war unsichtbar** (gefunden am
   * 09.12.2026): Die Gerade stand als zweites `Scatter` mit
   * `dataKey="erwartet"` da. In recharts bestimmt aber die **Achse** die
   * Koordinaten eines `Scatter`; `dataKey` ist dort die Punktgröße. Der
   * gestrichelte Pfad lief deshalb exakt durch die Messpunkte — er war
   * die Verbindung der Punkte und nicht die Ausgleichsgerade. Beleg: der
   * Pfad `M632.75,22 L898.167,45.8` traf genau die zwei
   * Punktmittelpunkte. Bei zwei Tagen sieht das wie eine Gerade aus,
   * bei einundzwanzig wie ein Zickzack — und in beiden Fällen stand die
   * Linie nicht da, wo das Backend sie gerechnet hat.
   *
   * **Zwei Punkte, nicht einundzwanzig**, und sie sind nicht
   * nachgerechnet: die Regression ist eine Gerade, also genügen die
   * `erwartet`-Werte des kältesten und des mildesten Tages. Jeder
   * Zwischenpunkt läge auf derselben Linie (§5.53 — eine Wahrheit, vom
   * Backend).
   */
  const nachHgt = [...signatur.punkte].sort((a, b) => a.hgt - b.hgt);
  const erster = nachHgt[0];
  const letzter = nachHgt[nachHgt.length - 1];
  const gerade =
    erster === undefined || letzter === undefined || erster.hgt === letzter.hgt
      ? []
      : [
          { hgt: erster.hgt, ventil: pct(erster.erwartet) },
          { hgt: letzter.hgt, ventil: pct(letzter.erwartet) },
        ];

  return (
    <div className="mt-6" data-testid="analyse-signatur">
      <h3 className="text-text-primary text-base font-medium">
        Energiesignatur
      </h3>
      <p className="text-text-secondary mt-1 text-sm">
        Ø Ventilöffnung über den Heizgradtagen, {signatur.tage} Tage. Die
        Gerade steigt um {zahl(signatur.steigung / teiler, 2)} Prozentpunkte
        je Kelvintag.
      </p>
      {/* Bis zum 09.12.2026 stand hier die interne Vergleichsgröße
          („Ventilstunden-%"), mit der Begründung, die Gerade sei auf sie
          gelegt. Das stimmte und war trotzdem die falsche Antwort: die
          Achse blieb die einzige Stelle der Oberfläche mit einer Einheit,
          die niemand lesen kann. Der feste Teiler oben löst beides — die
          Gerade geht mit, und das Bild spricht dieselbe Sprache wie die
          Kachel darüber. */}
      <p className="text-text-tertiary mt-1 text-xs">
        Prozent heißt: so weit stand ein Ventil im Mittel offen, gerechnet
        über {thermostate} {thermostate === 1 ? "Thermostat" : "Thermostate"}{" "}
        und 24 Stunden. Dieselbe Größe wie in der Kachel oben.
      </p>
      <ChartContainer testId="analyse-signatur-chart">
        {/* `ComposedChart` und nicht `ScatterChart`: nur so darf eine
            `Line` mit **eigenen** Daten neben dem Streubild stehen, und
            nur so geht die Y-Achse über beide Reihen (siehe `gerade`). */}
        <ComposedChart margin={{ top: 8, right: 8, bottom: 8, left: 0 }}>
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
            dataKey="ventil"
            name="Ø Ventilöffnung"
            unit=" %"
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
          <Line
            name="erwartet"
            data={gerade}
            dataKey="ventil"
            type="linear"
            dot={false}
            activeDot={false}
            stroke="var(--color-text-tertiary)"
            strokeDasharray="5 3"
            strokeWidth={2}
            isAnimationActive={false}
            legendType="line"
          />
        </ComposedChart>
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

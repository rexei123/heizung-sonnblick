"use client";

/**
 * Reiter „Analyse" (05.12.2026).
 *
 * Der Menüpunkt hieß bis dahin „Temperaturverlauf" und zeigte eine leere
 * Seite; die Spezifikation vom 05.12.2026 macht daraus den Reiter mit
 * fünf Unterreitern. Sie stehen alle hier — „Haus", „Wetter und
 * Energie", „Vergleich", „Ventile" und „Auffälligkeiten". Die Liste steht
 * an einer Stelle (`UNTERREITER`) und wird dort ergänzt, nicht an drei.
 *
 * **Das Fenster gilt für alle Unterreiter.** Ein Zeitraum je Unterreiter
 * wäre die Sorte Bedienung, bei der man zweimal umschaltet und dann zwei
 * verschiedene Wochen nebeneinander vergleicht.
 *
 * **„Auffälligkeiten" nimmt das Fenster nicht an**, und das ist die eine
 * Ausnahme. Seine Schwellen sind auf sieben Tage geschrieben („an vier von
 * sieben Tagen"); mit einem Umschalter wäre es ein Regelwerk, dessen
 * Aussagen sich mit der Ansicht ändern. Der Unterreiter nennt sein Fenster
 * deshalb selbst, und die Knöpfe oben wirken dort nicht — sichtbar bleiben
 * sie, weil ein Knopf, der je Reiter erscheint und verschwindet, schlechter
 * zu bedienen ist als einer, der einmal nichts tut.
 *
 * **Die Gruppierung des Vergleichs liegt hier und nicht im Unterreiter.**
 * Aus demselben Grund: wer von „Etage" auf „Raumtyp" stellt, den Reiter
 * wechselt und zurückkommt, soll seine Auswahl wiederfinden.
 *
 * Kein `<AppShell>` hier — die Hülle sitzt im Layout (§5.8).
 */

import { useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";

import { AnalyseAuffaelligkeiten } from "@/components/patterns/analyse-auffaelligkeiten";
import { AnalyseHaus } from "@/components/patterns/analyse-haus";
import { AnalyseVentile } from "@/components/patterns/analyse-ventile";
import { AnalyseVergleich } from "@/components/patterns/analyse-vergleich";
import { AnalyseWetterEnergie } from "@/components/patterns/analyse-wetter-energie";
import { Button } from "@/components/ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import {
  ANALYSE_BEREICHE,
  BEREICH_TEXT,
  type AnalyseBereich,
  type Gruppierung,
} from "@/lib/api/analyse";

/**
 * Der Seitenrahmen des Hauses — dieselbe Klasse wie `/dashboard`,
 * `/devices` und `/einstellungen/temperaturen-zeiten` (08.12.2026).
 *
 * Hier stand nur `space-y-6`, und damit klebte der Inhalt des Reiters an
 * der Seitenleiste: `AppShell` gibt dem `<main>` **kein** Innenpolster,
 * jede Seite setzt es selbst. Eine Seite, die es vergisst, sieht aus wie
 * ein Darstellungsfehler — und war einer (Befund des Betreibers).
 *
 * Als Konstante und nicht als getippte Klasse an zwei Stellen: der
 * Rückfall der Suspense-Grenze braucht denselben Rahmen, sonst springt
 * der Inhalt beim Erscheinen um das Polster nach innen.
 */
const SEITENRAHMEN = "p-6 max-w-content mx-auto";

const UNTERREITER = [
  { wert: "haus", label: "Haus" },
  { wert: "wetter", label: "Wetter und Energie" },
  { wert: "vergleich", label: "Vergleich" },
  { wert: "ventile", label: "Ventile" },
  { wert: "auffaelligkeiten", label: "Auffälligkeiten" },
] as const;

export default function AnalysePage() {
  // `useSearchParams` braucht eine Suspense-Grenze (gleiche Form wie
  // `app/devices/page.tsx`).
  //
  // **Der Rückfall sagt, was er ist (08.12.2026).** Hier stand ein
  // namenloser grauer Kasten. Bleibt die Grenze stehen — ein Bündel, das
  // nicht lädt, ein Fehler beim Hydrieren —, dann mountet **keine**
  // Unterreiter-Komponente, es geht **keine** Abfrage hinaus, und zu
  // sehen ist ein graues Rechteck ohne Erklärung. Genau dieses Bild hat
  // der Betreiber am 08.12.2026 gemeldet. Ein Rückfall, den man von
  // einem Ladeskelett nicht unterscheiden kann, kostet die Diagnose
  // (Paragraph 5.79).
  return (
    <Suspense fallback={<AnalyseRueckfall />}>
      <AnalyseSeite />
    </Suspense>
  );
}

function AnalyseRueckfall() {
  return (
    <div className={SEITENRAHMEN}>
      <h1 className="text-text-primary text-2xl font-medium">Analyse</h1>
      <p className="text-text-secondary mt-2 text-sm" role="status">
        Analyse wird geladen …
      </p>
      <div
        className="bg-surface-alt mt-4 h-64 animate-pulse rounded-lg"
        aria-hidden
      />
    </div>
  );
}

function AnalyseSeite() {
  const [bereich, setBereich] = useState<AnalyseBereich>("7d");
  const [gruppierung, setGruppierung] = useState<Gruppierung>("etage");
  /**
   * Der Unterreiter kann aus der Adresse kommen.
   *
   * Anlass ist der Link „Details" in der Tipps-Kachel: die Spezifikation
   * verlangt, dass ein Klick dort zur Auffälligkeit im Reiter Analyse
   * führt. Ohne diesen Wert landete man auf „Haus" und müsste den
   * fünften Reiter selbst finden.
   *
   * Ein unbekannter Wert fällt auf „Haus" zurück — ein Tippfehler in der
   * Adresse soll die Seite nicht leer zeigen. `defaultValue`, nicht
   * `value`: wer danach umschaltet, schaltet um.
   */
  const params = useSearchParams();
  const start =
    UNTERREITER.find((u) => u.wert === params?.get("unterreiter"))?.wert ?? "haus";

  return (
    <div className={`${SEITENRAHMEN} space-y-6`}>
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-text-primary text-2xl font-medium">Analyse</h1>
          <p className="text-text-secondary mt-1 text-sm">
            Wie das Haus heizt — Tag für Tag, gegen Belegung und Wetter.
          </p>
        </div>
        <div
          className="flex items-center gap-2"
          role="group"
          aria-label="Zeitraum"
        >
          {ANALYSE_BEREICHE.map((b) => (
            <Button
              key={b}
              size="sm"
              variant={bereich === b ? "primary" : "secondary"}
              onClick={() => setBereich(b)}
              aria-pressed={bereich === b}
              data-testid={`analyse-bereich-${b}`}
            >
              {BEREICH_TEXT[b]}
            </Button>
          ))}
        </div>
      </header>

      <Tabs defaultValue={start}>
        <TabsList>
          {UNTERREITER.map((u) => (
            <TabsTrigger
              key={u.wert}
              value={u.wert}
              data-testid={`analyse-reiter-${u.wert}`}
            >
              {u.label}
            </TabsTrigger>
          ))}
        </TabsList>
        <TabsContent value="haus">
          <div className="bg-surface border-border rounded-lg border p-4 sm:p-6">
            <AnalyseHaus bereich={bereich} />
          </div>
        </TabsContent>
        <TabsContent value="wetter">
          <div className="bg-surface border-border rounded-lg border p-4 sm:p-6">
            <AnalyseWetterEnergie bereich={bereich} />
          </div>
        </TabsContent>
        <TabsContent value="vergleich">
          <div className="bg-surface border-border rounded-lg border p-4 sm:p-6">
            <AnalyseVergleich
              bereich={bereich}
              gruppierung={gruppierung}
              onGruppierungChange={setGruppierung}
            />
          </div>
        </TabsContent>
        <TabsContent value="ventile">
          <div className="bg-surface border-border rounded-lg border p-4 sm:p-6">
            <AnalyseVentile bereich={bereich} />
          </div>
        </TabsContent>
        <TabsContent value="auffaelligkeiten">
          <div className="bg-surface border-border rounded-lg border p-4 sm:p-6">
            {/* Ohne `bereich` — siehe den Kopf dieser Datei. */}
            <AnalyseAuffaelligkeiten />
          </div>
        </TabsContent>
      </Tabs>
    </div>
  );
}

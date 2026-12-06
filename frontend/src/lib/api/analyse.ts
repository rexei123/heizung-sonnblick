/**
 * Reiter „Analyse" (05.12.2026): Tageswerte, Wetter, Heizgradtage.
 *
 * Zod-Spiegel zu `HausanalyseRead` und `WetterEnergieRead` in
 * `backend/src/heizung/schemas/analyse.py` (§5.63).
 *
 * **Jedes Decimal-Feld geht durch `dezimalFeld`.** Pydantic schickt ein
 * `Decimal` ohne `field_serializer` als JSON-**String**; ein `z.number()`
 * darauf lässt `parse` werfen und nimmt die ganze Seite mit — das ist der
 * Vorfall vom 07.10.2026, und `zahlen.ts` steht deswegen da.
 *
 * **Die Einheit des Index kommt aus der Antwort**, nicht aus einer
 * Konstante hier. Der Index ist kein Verbrauch, und eine getippte Einheit
 * kann „kWh" heißen — genau das nennt die Spezifikation unter Risiken.
 */

import { z } from "zod";

import { apiClient } from "./client";
import { dezimalFeld as dezimal } from "./zahlen";

/** Die drei Fenster. Die Reihenfolge ist die der Knöpfe. */
export const ANALYSE_BEREICHE = ["7d", "30d", "saison"] as const;

export type AnalyseBereich = (typeof ANALYSE_BEREICHE)[number];

export const BEREICH_TEXT: Record<AnalyseBereich, string> = {
  "7d": "7 Tage",
  "30d": "30 Tage",
  saison: "Saison",
};

export const haustagSchema = z.object({
  /**
   * Kalendertag in **Ortszeit**, `YYYY-MM-DD`. Nie durch `new Date()` —
   * das parst als UTC-Mitternacht und kippt westlich von UTC auf den
   * Vortag (§5.74). `formatCalendarDate` ist der Weg.
   */
  tag: z.string(),
  innen_mittel_c: dezimal,
  aussen_mittel_c: dezimal,
  zimmer_gesamt: z.number(),
  zimmer_belegt: z.number(),
  belegungsquote_pct: z.number().nullable(),
  /** In `index_einheit` der Antwort — **nie** kWh. */
  heizbedarf_index: dezimal,
  komfortquote_pct: z.number().nullable(),
  absenkstunden_h: dezimal,
  /** `null` heißt „der Zähler sagt dazu nichts", nicht „null kWh". */
  panel_kwh: dezimal,
  /**
   * Zahl der Thermostat-Messwerte des Tages. Steht in der Tabelle, damit
   * ein Tag mit Funkausfall nicht wie ein sparsamer Tag aussieht.
   */
  messwerte: z.number(),
});

export const hausanalyseSchema = z.object({
  bereich: z.enum(ANALYSE_BEREICHE),
  von: z.string(),
  bis: z.string(),
  index_einheit: z.string(),
  tage: z.array(haustagSchema),
});

export const wettertagSchema = z.object({
  tag: z.string(),
  mittel_c: dezimal,
  min_c: dezimal,
  max_c: dezimal,
  sonne_h: dezimal,
  strahlung_mittel_wm2: z.number().nullable(),
  /**
   * HGT 20/12 in Kelvintagen. `null` heißt „kein Wetter für diesen Tag",
   * `0` heißt „kein Heiztag" — die Anzeige muss das trennen, sonst sieht
   * eine Lücke wie ein milder Tag aus.
   */
  hgt_kd: dezimal,
  messwerte: z.number(),
});

/**
 * Ein `Decimal`, das im Backend **nicht** optional ist.
 *
 * `dezimalFeld` erlaubt `null`, weil die meisten Zahlen fehlen können.
 * HGT, Index, Erwartungswert und die Geradenparameter können es nicht —
 * ein Punkt ohne Koordinate ist kein Punkt. Sie hier als `nullable` zu
 * führen hieße, in jeder Anzeige einen Fall zu behandeln, den das
 * Backend nicht erzeugt, und die Streu-Punkte müssten gefiltert werden,
 * bevor man sie sortieren darf.
 *
 * Die String-Variante bleibt erlaubt: Pydantic schickt ein `Decimal`
 * ohne `field_serializer` als JSON-String (der Vorfall vom 07.10.2026).
 */
const dezimalPflicht = z
  .union([z.number(), z.string()])
  .transform((wert) => Number(wert));

export const signaturpunktSchema = z.object({
  tag: z.string(),
  hgt: dezimalPflicht,
  index: dezimalPflicht,
  erwartet: dezimalPflicht,
  /** `null`, wenn der erwartete Wert 0 ist — dann gibt es keinen Anteil. */
  abweichung_pct: dezimal,
  ausreisser: z.boolean(),
});

export const energiesignaturSchema = z.object({
  achse: dezimalPflicht,
  steigung: dezimalPflicht,
  tage: z.number(),
  punkte: z.array(signaturpunktSchema),
});

export const wetterstandSchema = z.object({
  station_id: z.string(),
  strahlung_station_id: z.string().nullable(),
  tage: z.number(),
  min_tage: z.number(),
  /** `false` → die Seite zeigt „sammelt Daten" statt einer Signatur. */
  reicht: z.boolean(),
  erste: z.string().nullable(),
  letzte: z.string().nullable(),
  messwerte: z.number(),
});

export const wetterEnergieSchema = z.object({
  bereich: z.enum(ANALYSE_BEREICHE),
  von: z.string(),
  bis: z.string(),
  index_einheit: z.string(),
  /** Sichtbare Quellenangabe — Lizenzpflicht (CC BY 4.0). */
  quelle: z.string(),
  stand: wetterstandSchema,
  wetter: z.array(wettertagSchema),
  signatur: energiesignaturSchema.nullable(),
});

export type Hausanalyse = z.infer<typeof hausanalyseSchema>;
export type Haustag = z.infer<typeof haustagSchema>;
export type WetterEnergie = z.infer<typeof wetterEnergieSchema>;
export type Wettertag = z.infer<typeof wettertagSchema>;
export type Energiesignatur = z.infer<typeof energiesignaturSchema>;
export type Signaturpunkt = z.infer<typeof signaturpunktSchema>;
export type Wetterstand = z.infer<typeof wetterstandSchema>;

export async function fetchHausanalyse(
  bereich: AnalyseBereich,
): Promise<Hausanalyse> {
  const daten = await apiClient.get<unknown>(
    `/api/v1/analyse/haus?range=${bereich}`,
  );
  return hausanalyseSchema.parse(daten);
}

export async function fetchWetterEnergie(
  bereich: AnalyseBereich,
): Promise<WetterEnergie> {
  const daten = await apiClient.get<unknown>(
    `/api/v1/analyse/wetter-energie?range=${bereich}`,
  );
  return wetterEnergieSchema.parse(daten);
}

/**
 * Der Pfad der CSV-Datei — **kein** `fetch`.
 *
 * Die Datei geht als normaler Link an den Browser: der schickt das
 * Sitzungs-Cookie mit, kennt den Dateinamen aus `Content-Disposition` und
 * legt sie in die Downloads. Dieselbe Entscheidung wie beim
 * Relais-Verlauf.
 */
export function hausanalyseCsvPfad(bereich: AnalyseBereich): string {
  return `/api/v1/analyse/haus.csv?range=${bereich}`;
}

/* ------------------------------------------------------------------ *
 * Vergleich (Unterreiter 3)
 * ------------------------------------------------------------------ */

/** Die drei Gruppierungen. Die Reihenfolge ist die der Knöpfe. */
export const GRUPPIERUNGEN = ["etage", "himmelsrichtung", "raumtyp"] as const;

export type Gruppierung = (typeof GRUPPIERUNGEN)[number];

export const GRUPPIERUNG_TEXT: Record<Gruppierung, string> = {
  etage: "Etage",
  himmelsrichtung: "Himmelsrichtung",
  raumtyp: "Raumtyp",
};

export const vergleichsgruppeSchema = z.object({
  schluessel: z.string(),
  bezeichnung: z.string(),
  zimmer: z.number(),
  zimmer_mit_daten: z.number(),
  innen_mittel_c: dezimal,
  /** Ventilstunden-Prozent **je Zimmer**, nie als Summe. */
  heizbedarf_index_je_zimmer: dezimal,
  komfortquote_pct: z.number().nullable(),
  uebersteuerungen_hoch: z.number(),
  uebersteuerungen_runter: z.number(),
  /**
   * Übersteuerungen ohne auffindbaren damaligen Sollwert. Eigene Spalte,
   * weil sie weder „hoch" noch „runter" sind — eine Zuordnung wäre
   * geraten.
   */
  ohne_richtung: z.number(),
  messwerte: z.number(),
});

export const vergleichSchema = z.object({
  bereich: z.enum(ANALYSE_BEREICHE),
  von: z.string(),
  bis: z.string(),
  gruppierung: z.enum(GRUPPIERUNGEN),
  index_einheit: z.string(),
  /**
   * Der Vorbehalt zur Zahl, **aus der Antwort**. Nicht hier getippt: er
   * gehört zur Zahl und läuft von ihr weg, sobald sich die Bedingung im
   * Backend ändert (§5.77).
   */
  bedingung: z.string(),
  gruppen: z.array(vergleichsgruppeSchema),
});

/* ------------------------------------------------------------------ *
 * Ventile (Unterreiter 4)
 * ------------------------------------------------------------------ */

export const ventilzeileSchema = z.object({
  device_id: z.number(),
  dev_eui: z.string(),
  etikett: z.string(),
  room_id: z.number(),
  zimmer: z.string(),
  zone_id: z.number(),
  zone: z.string(),
  messwerte: z.number(),
  messwerte_belegt: z.number(),
  oeffnung_mittel_pct: z.number().nullable(),
  anteil_limit_pct: z.number().nullable(),
  anteil_zu_warm_pct: z.number().nullable(),
  soll_anteil_am_limit_pct: z.number().nullable(),
  /**
   * `null` heißt „war nie am Limit", nicht „verfehlt". Die Anzeige muss
   * das trennen — ein „verfehlt" wäre ein Befund, den es nicht gibt.
   */
  soll_erreicht: z.boolean().nullable(),
  zu_warm_delta_k: dezimal,
});

export const ventileSchema = z.object({
  bereich: z.enum(ANALYSE_BEREICHE),
  von: z.string(),
  bis: z.string(),
  /** Ab welchem Zeitanteil ein Gerät in einer Liste steht. */
  schwelle_anteil_pct: z.number(),
  /**
   * Ab welchem Anteil der Messwerte **am Limit** das Soll als dort
   * erreicht gilt. Eigene Zahl, obwohl sie beim selben Wert beginnt: die
   * eine entscheidet über die Liste, die andere über das Urteil in ihr.
   */
  schwelle_soll_pct: z.number(),
  limit_pct: z.number(),
  zu_pct: z.number(),
  zu_warm_delta_k: dezimalPflicht,
  am_limit: z.array(ventilzeileSchema),
  zu_warm: z.array(ventilzeileSchema),
  /** Alle vier Ursachen — eine Liste und keine Vermutung. */
  zu_warm_ursachen: z.array(z.string()),
});

export type Vergleich = z.infer<typeof vergleichSchema>;
export type Vergleichsgruppe = z.infer<typeof vergleichsgruppeSchema>;
export type Ventile = z.infer<typeof ventileSchema>;
export type Ventilzeile = z.infer<typeof ventilzeileSchema>;

export async function fetchVergleich(
  bereich: AnalyseBereich,
  gruppierung: Gruppierung,
): Promise<Vergleich> {
  const daten = await apiClient.get<unknown>(
    `/api/v1/analyse/vergleich?range=${bereich}&gruppierung=${gruppierung}`,
  );
  return vergleichSchema.parse(daten);
}

export async function fetchVentile(bereich: AnalyseBereich): Promise<Ventile> {
  const daten = await apiClient.get<unknown>(
    `/api/v1/analyse/ventile?range=${bereich}`,
  );
  return ventileSchema.parse(daten);
}

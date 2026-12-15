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
  /**
   * In `index_einheit` der Antwort — **nie** kWh. Steht seit dem
   * 08.12.2026 **nicht mehr in der Oberfläche**, nur noch in der CSV:
   * eine Summe über Geräte und Zeit hat keinen Bezug (der Betreiber sah
   * 464177). Das Feld bleibt im Spiegel, weil die Antwort es führt.
   */
  heizbedarf_index: dezimal,
  /**
   * Mittlere Ventilöffnung in Prozent, zweistufig wie `innen_mittel_c`
   * (erst je Thermostat, dann je Zimmer, dann über die Zimmer) — **die
   * Zahl, die in der Oberfläche steht**.
   */
  ventil_mittel_pct: dezimal,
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

/**
 * Die Hauptzahl eines Unterreiters und ihr Vergleich (08.12.2026).
 *
 * Spiegel zu `HeizbedarfRead`. **Alles Abgeleitete kommt von dort**:
 * Veränderung, Volllaststunden und die Zähler. Die Oberfläche rechnet
 * hier nichts nach — zwei Rechnungen derselben Zahl sind zwei Wahrheiten
 * (§5.53), und eine davon rundet anders.
 *
 * Was die Oberfläche **selbst** entscheidet, ist die Darstellung: Pfeil,
 * Farbe und Wortwahl. Weniger ist grün, mehr ist **grau** und nie rot —
 * weniger Ventilöffnung ist nicht immer besser (bei Funkausfall ist sie
 * auch kleiner), und die Zahl ist eine Beobachtung, kein Urteil.
 */
export const heizbedarfSchema = z.object({
  von: z.string(),
  bis: z.string(),
  /** Die Hauptzahl. `null` heißt „kein Zimmer mit Ventildaten". */
  ventil_mittel_pct: dezimal,
  /**
   * Derselbe Wert im Vorzeitraum gleicher Länge. `null` heißt „dafür
   * liegen keine Daten vor" — nicht „keine Veränderung".
   */
  ventil_mittel_pct_vorher: dezimal,
  von_vorher: z.string(),
  bis_vorher: z.string(),
  /** Relative Veränderung in Prozent. `null`, wenn ein Wert fehlt. */
  veraenderung_pct: dezimal,
  /** Dieselbe Veränderung in Prozentpunkten. */
  veraenderung_pct_punkte: dezimal,
  /**
   * `ventil_mittel_pct / 100 * 24` — die Tooltip-Zahl „≈ X h Volllast je
   * Zimmer und Tag". Ein **Vergleichswert**, kein Verbrauch.
   */
  volllast_h_je_zimmer_tag: dezimal,
  /** Die Rohzahl in `index_einheit`. Nur für die CSV, nie als Kachel. */
  ventilstunden_pct: dezimal,
  zimmer_mit_daten: z.number(),
  thermostate: z.number(),
  ventil_messwerte: z.number(),
  gemessene_thermostatstunden: dezimal,
  /**
   * `false` → die Energiesignatur sammelt noch Daten, und die Kachel
   * zeigt den Zusatz „normal / hoch für diese Kälte" **nicht**. Der
   * Zusatz ist vorbereitet und bleibt ausgeblendet, solange hier `false`
   * steht (Spezifikation vom 08.12.2026).
   */
  einordnung_moeglich: z.boolean(),
});

export const hausanalyseSchema = z.object({
  bereich: z.enum(ANALYSE_BEREICHE),
  von: z.string(),
  bis: z.string(),
  index_einheit: z.string(),
  heizbedarf: heizbedarfSchema,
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
  heizbedarf: heizbedarfSchema,
  /** Sichtbare Quellenangabe — Lizenzpflicht (CC BY 4.0). */
  quelle: z.string(),
  stand: wetterstandSchema,
  wetter: z.array(wettertagSchema),
  signatur: energiesignaturSchema.nullable(),
});

export type Hausanalyse = z.infer<typeof hausanalyseSchema>;
export type Heizbedarf = z.infer<typeof heizbedarfSchema>;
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
  /**
   * Ventilstunden-Prozent **je Zimmer**, nie als Summe. Bleibt in der
   * Antwort; die Oberfläche zeigt seit dem 08.12.2026
   * `ventil_mittel_pct`.
   */
  heizbedarf_index_je_zimmer: dezimal,
  /** Mittlere Ventilöffnung der Gruppe in Prozent, zweistufig. */
  ventil_mittel_pct: dezimal,
  /** Nenner dazu. Kann kleiner sein als `zimmer_mit_daten`. */
  zimmer_mit_ventil: z.number(),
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
  /**
   * Wie viele Thermostate im Zeitraum **keinen einzigen** gültigen
   * Ventilwert hatten (15.12.2026). `0` heißt „kein Hinweis".
   *
   * Steht hier, weil Zod unbekannte Felder **wegwirft** (§5.64): ein neues
   * Feld, das im Backend steht und hier fehlt, kommt in der Oberfläche
   * nicht an — und zwar ohne Fehlermeldung.
   */
  geraete_ohne_ventilwerte: z.number(),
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

/* ------------------------------------------------------------------ *
 * Auffälligkeiten (Unterreiter 5) und Tipps-Kachel
 * ------------------------------------------------------------------ */

export const vorschlagSchema = z.object({
  text: z.string(),
  /** `null` heißt: es gibt keine Einstellung dafür, nur einen Handgriff. */
  ziel: z.string().nullable(),
  /**
   * Wertepaar „alt → neu". Beide `null`, wenn die Regel kein neues Soll
   * nennen kann — dann zeigt die Oberfläche nur den Satz. Eine Zahl wäre
   * erfunden.
   */
  alt: dezimal,
  neu: dezimal,
  /**
   * Welche Seite der Knopf „Einstellung öffnen" öffnet, als Marke.
   * `null` heißt **kein Knopf** — und das ist die ehrliche Antwort für
   * die Vorschläge, die keine Einstellung meinen (Heizkurve am Kessel,
   * Vorlauf eines Strangs, ein Blick ins Diagramm).
   *
   * `string` und nicht `z.enum`: eine neue Marke im Backend soll diese
   * Seite nicht werfen lassen. `zielPfad` kennt sie dann nicht und gibt
   * `null` zurück — kein Knopf statt kein Reiter.
   */
  ziel_art: z.string().nullable(),
  /** Kennung zur Marke, wo sie eine braucht (`room_id`, `device_id`). */
  ziel_id: z.number().nullable(),
});

/** Ein Eintrag der Liste „betroffene": Anzeige und, wo es eine gibt, Kennung. */
export const betroffenSchema = z.object({
  /** Die Zimmernummer, wie sie an der Tür steht — das wird angezeigt. */
  text: z.string(),
  /**
   * `null` heißt „kein Zimmer dahinter": bei Regel 20 sind die Einträge
   * **Tage**, und ein umbenanntes Zimmer hat seine alte Nummer nicht
   * mehr. Dann steht der Text ohne Link da (§5.16).
   */
  room_id: z.number().nullable(),
});

/**
 * Ein Zimmer **innerhalb** einer Sammelkarte — mit seinen eigenen Zahlen.
 *
 * Seit dem 09.12.2026 fasst das Backend die Zimmer-Regeln je Regel zu
 * **einer** Karte zusammen („Frei, aber Ventil offen: 23 Zimmer"); die
 * Zimmer stehen als Posten darunter, nach Schwere geordnet, und jeder
 * trägt die Zahl, die ihn dorthin gebracht hat. Vorher waren das 23
 * eigene Karten mit demselben Satz.
 *
 * **Die Schwere steht nicht drin.** Sie ordnet die Liste im Backend und
 * ist zwischen Regeln nicht vergleichbar — „7" sind bei einer Regel
 * Stunden, bei der nächsten Kelvin. Eine Zahl ohne Einheit auf dem Schirm
 * wäre eine Einladung, sie zu vergleichen.
 */
export const postenSchema = z.object({
  /** Die Zimmernummer, wie sie an der Tür steht. */
  text: z.string(),
  /** `null` heißt „kein Zimmer dahinter" — dann bleibt der Text ein Text. */
  room_id: z.number().nullable(),
  /** Die Zahlen **dieses** Zimmers, nicht der Karte. */
  zahlen: z.record(z.string(), z.string()),
});

export const auffaelligkeitSchema = z.object({
  /** Schlüssel der **Regel** — das Wegklicken braucht ihn. */
  regel: z.string(),
  /** Schlüssel des **Falls**, inklusive Gruppe oder Zimmer. */
  schluessel: z.string(),
  nummer: z.number(),
  titel: z.string(),
  befund: z.string(),
  vorschlag: vorschlagSchema,
  kategorie: z.string(),
  /**
   * `gruppe` | `zimmer` | `geraet` | `haus`. Als `string` und nicht als
   * `z.enum`: ein neuer Umfang im Backend soll die Seite nicht werfen
   * lassen, sondern ungefiltert durchkommen. Die Anzeige liest ihn nur
   * für die Erklärung der Schranke.
   */
  umfang: z.string(),
  zimmer: z.number(),
  zimmer_gesamt: z.number().nullable(),
  anteil_pct: z.number().nullable(),
  /** `null` heißt „nicht ermittelt", nicht „null Tage". */
  tage_in_folge: z.number().nullable(),
  /**
   * Zimmernummern — oder Tage bei Regel 20. Die **Anzeige** ist die
   * Nummer („12a" ist keine Kennung), die `room_id` daneben macht sie
   * zum Link.
   */
  betroffene: z.array(betroffenSchema),
  /**
   * Die Zimmer einer Sammelkarte, nach Schwere geordnet. Leer bei
   * Gruppen- und Haus-Regeln — dort ist der Befund selbst die Aussage
   * über viele Zimmer, und eine Liste darunter wäre dieselbe Zahl
   * zweimal.
   */
  posten: z.array(postenSchema),
  /** Je Regel andere Zahlen, deshalb eine Abbildung und keine Felder. */
  zahlen: z.record(z.string(), z.string()),
  weggeklickt: z.boolean(),
  weggeklickt_am: z.string().nullable(),
  /** Gesetzt, wenn ein weggeklickter Fall deutlich gewachsen ist. */
  wieder_seit: z.string().nullable(),
  tipp_faehig: z.boolean(),
});

export const wartendeRegelSchema = z.object({
  schluessel: z.string(),
  nummer: z.number(),
  titel: z.string(),
  tage_vorhanden: z.number(),
  tage_noetig: z.number(),
  /**
   * Der Grund als fertiger Satz, wenn es **nicht** das Wetter ist —
   * seit S1 vom 10.12.2026 (Regel 7 schweigt). `null` heißt „wartet auf
   * Wetterdaten"; der Satz dazu entsteht hier, weil er die beiden Zahlen
   * braucht. Ein Satz, der ein Datum aus der Konfiguration nennt,
   * entsteht im Backend (§5.53).
   */
  grund: z.string().nullable().default(null),
});

export const auffaelligkeitenSchema = z.object({
  von: z.string(),
  bis: z.string(),
  /**
   * Das Fenster steht in der Konfiguration und ist Teil der Aussage.
   * Deshalb hat dieser Unterreiter **keinen** Bereichs-Umschalter: „vier
   * von sieben Tagen" heißt nichts mehr, wenn man auf dreißig zieht.
   */
  fenster_tage: z.number(),
  zimmer_gesamt: z.number(),
  /** Die Schranke **aus der Antwort**, nicht hier getippt (§5.77). */
  min_zimmer: z.number(),
  min_anteil_pct: dezimalPflicht,
  /**
   * S1 vom 10.12.2026: ab wann die Daten eine **gesteuerte** Anlage
   * beschreiben, und ob dieses Fenster noch davor beginnt. `daten_vor_
   * steuerung` ist BACKEND-berechnet — ein Datumsvergleich hier wäre die
   * zweite Stelle, an der dasselbe entschieden wird (§5.53).
   */
  steuerung_aktiv_ab: z.string(),
  daten_vor_steuerung: z.boolean().default(false),
  auffaelligkeiten: z.array(auffaelligkeitSchema),
  /**
   * Regeln ohne Wetterdaten. Eigene Liste und nicht stillschweigend
   * weggelassen: eine fehlende Regel sieht aus wie eine, die nichts
   * gefunden hat (§5.79).
   */
  wartend: z.array(wartendeRegelSchema),
  weggeklickt_gesamt: z.number(),
  /**
   * Wann gerechnet wurde — **nicht** wann abgerufen wurde.
   *
   * Der Durchgang läuft seit dem 09.12.2026 im Hintergrund (alle dreißig
   * Minuten), weil er auf dem Produktivstand 19,3 Sekunden braucht und
   * der Browser nach 15 abbricht. Die Oberfläche zeigt den Zeitpunkt
   * deshalb an: ohne ihn wäre eine zwei Tage alte Zahl von einer frischen
   * nicht zu unterscheiden (§5.76 — die Wirkung sichtbar machen, nicht
   * den Mechanismus).
   */
  berechnet_am: z.string(),
});

/**
 * Die Hülle um den Stand — `stand: null` heißt „wird gerade gerechnet".
 *
 * Eine leere Liste hieße „nichts gefunden", und das ist das Gegenteil
 * (§5.79). Den Fall gibt es genau zweimal: beim ersten Start, bevor der
 * Hintergrund-Auftrag einmal gelaufen ist, und wenn ein Stand in einem
 * Format liegt, das diese Fassung nicht liest.
 */
export const auffaelligkeitenAntwortSchema = z.object({
  stand: auffaelligkeitenSchema.nullable(),
});

export const tippSchema = z.object({
  regel: z.string(),
  schluessel: z.string(),
  nummer: z.number(),
  titel: z.string(),
  befund: z.string(),
  vorschlag: vorschlagSchema,
  kategorie: z.string(),
  zimmer: z.number(),
  anteil_pct: z.number().nullable(),
  tage_in_folge: z.number().nullable(),
});

export const tippsSchema = z.object({
  tipps: z.array(tippSchema),
  /** Die Höchstzahl kommt aus der Antwort — die Kachel tippt keine „3". */
  hoechstzahl: z.number(),
  min_tage_folge: z.number(),
  /** `null` heißt „noch nicht gerechnet" — siehe `auffaelligkeitenAntwortSchema`. */
  berechnet_am: z.string().nullable(),
});

export type Vorschlag = z.infer<typeof vorschlagSchema>;
export type Betroffen = z.infer<typeof betroffenSchema>;
export type Posten = z.infer<typeof postenSchema>;
export type Auffaelligkeit = z.infer<typeof auffaelligkeitSchema>;
export type WartendeRegel = z.infer<typeof wartendeRegelSchema>;
export type Auffaelligkeiten = z.infer<typeof auffaelligkeitenSchema>;
export type Tipp = z.infer<typeof tippSchema>;
export type Tipps = z.infer<typeof tippsSchema>;

/** `null` heißt „noch kein Stand", nicht „nichts gefunden". */
export async function fetchAuffaelligkeiten(
  mitWeggeklickten: boolean,
): Promise<Auffaelligkeiten | null> {
  const daten = await apiClient.get<unknown>(
    `/api/v1/analyse/auffaelligkeiten?weggeklickte=${mitWeggeklickten}`,
  );
  return auffaelligkeitenAntwortSchema.parse(daten).stand;
}

/**
 * Der Zahlenstand geht **mit**, aus der Anzeige.
 *
 * Nicht aus einem neuen Durchgang im Backend: zwischen Anzeige und Klick
 * könnte eine andere Zahl entstehen, und der Mensch hätte etwas anderes
 * weggeklickt als das, was er gesehen hat (`WegklickenRequest`).
 */
/**
 * Was zum Wegklicken reicht — und nicht mehr.
 *
 * Eine Auffälligkeit **und** ein Tipp erfüllen diesen Typ. Das ist der
 * Punkt: die Kachel klickt denselben Fall weg wie der Reiter, über
 * dieselbe Funktion und mit demselben Nutzlast-Aufbau. Zwei Funktionen
 * wären zwei Gelegenheiten, den Zahlenstand anders mitzuschicken — und
 * das Wiederkommen hängt an genau diesem Stand (§5.53).
 */
export type Wegklickbar = Pick<
  Auffaelligkeit,
  "regel" | "schluessel" | "zimmer" | "anteil_pct"
>;

export async function wegklicken(fall: Wegklickbar): Promise<void> {
  await apiClient.post<void>("/api/v1/analyse/auffaelligkeiten/wegklicken", {
    regel: fall.regel,
    schluessel: fall.schluessel,
    zimmer: fall.zimmer,
    anteil_pct: fall.anteil_pct,
  });
}

/** Die Gegenrichtung. Kein 404, wenn es kein Wegklicken gab. */
export async function zurueckholen(fall: Wegklickbar): Promise<void> {
  await apiClient.post<void>("/api/v1/analyse/auffaelligkeiten/zurueckholen", {
    regel: fall.regel,
    schluessel: fall.schluessel,
    zimmer: fall.zimmer,
    anteil_pct: fall.anteil_pct,
  });
}

export async function fetchTipps(): Promise<Tipps> {
  const daten = await apiClient.get<unknown>("/api/v1/analyse/tipps");
  return tippsSchema.parse(daten);
}

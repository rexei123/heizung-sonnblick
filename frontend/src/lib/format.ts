/**
 * Formatierungs-Helfer fuer die UI.
 *
 * Sprache: Deutsch, Sie-Form, sachlich.
 * Locale: de-AT (Hotel Sonnblick Kaprun).
 */

/**
 * Zeitzone des Hotels. Fest verdrahtet, NICHT die Zeitzone des Browsers.
 *
 * Bis zum 26.09.2026 fehlte diese Angabe. Intl nimmt dann die Zone des
 * anzeigenden Geraets — was in Kaprun meist richtig aussieht und beim
 * Zugriff aus einer anderen Zone (Reise, Server-Rendering, Monitoring von
 * ausserhalb) still falsche Uhrzeiten zeigt. Ein Betriebszeitstempel
 * bezieht sich auf die Uhr des Hotels, nicht auf die des Betrachters.
 *
 * Quelle der Wahrheit ist ``global_config.timezone``; hier steht sie als
 * Konstante, weil Intl einen Wert zum Modul-Ladezeitpunkt braucht und das
 * Hotel einen Standort hat. Zieht das Haus um, aendert sich beides.
 */
export const HOTEL_TIMEZONE = "Europe/Vienna";

const DT = new Intl.DateTimeFormat("de-AT", {
  day: "2-digit",
  month: "2-digit",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
  timeZone: HOTEL_TIMEZONE,
});

/** Wie DT, zusaetzlich mit Zeitzonen-Kuerzel ("26.09.2026, 10:38 MESZ"). */
const DT_TZ = new Intl.DateTimeFormat("de-AT", {
  day: "2-digit",
  month: "2-digit",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
  timeZone: HOTEL_TIMEZONE,
  timeZoneName: "short",
});

/** Nur die Uhrzeit, in Hotel-Zeit ("20:00"). */
const T = new Intl.DateTimeFormat("de-AT", {
  hour: "2-digit",
  minute: "2-digit",
  timeZone: HOTEL_TIMEZONE,
});

const RTF = new Intl.RelativeTimeFormat("de-AT", { numeric: "auto" });

/**
 * Nur die Uhrzeit, in **Hotel-Zeit** ("20:00").
 *
 * Fuer Beschriftungen, in denen das Datum nichts beitraegt, weil der
 * Zeitpunkt ohnehin heute oder morgen frueh liegt — „Boost bis 20:00".
 * Sobald eine solche Uhrzeit neben einer **anderen** Uhrzeit steht oder
 * mit einer Schwelle verglichen wird, ist ``formatDateTimeTz`` die
 * richtige Wahl: dort ist die fehlende Einheit kein Platzgewinn, sondern
 * die Falle vom 26.09.2026 (siehe dort).
 */
export function formatTime(iso: string | null | undefined): string {
  if (!iso) return "–";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "–";
  return T.format(d);
}

export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return "–";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "–";
  return DT.format(d);
}

/**
 * Zeitstempel MIT Zeitzonen-Kuerzel.
 *
 * Fuer Stellen, an denen die Uhrzeit neben einer anderen Uhrzeit steht oder
 * mit einer Schwelle verglichen wird. Dort ist die fehlende Einheit keine
 * Kosmetik: am 26.09.2026 stand ein UTC-Eingang ("08:38") neben einer
 * Ortszeit-Schwelle ("09:00 Uhr"), beide ohne Kennzeichnung — daraus wurde
 * eine falsch gesetzte Schwelle und ein Waechter, der 21 Tage zu frueh
 * anschlug.
 */
export function formatDateTimeTz(iso: string | null | undefined): string {
  if (!iso) return "–";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "–";
  return DT_TZ.format(d);
}

/**
 * Relative Zeitangabe ("vor 5 Min", "vor 2 Tagen").
 */
export function formatRelative(iso: string | null | undefined): string {
  if (!iso) return "–";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "–";
  const diffSec = Math.round((d.getTime() - Date.now()) / 1000);
  const abs = Math.abs(diffSec);

  if (abs < 60) return RTF.format(diffSec, "second");
  if (abs < 3600) return RTF.format(Math.round(diffSec / 60), "minute");
  if (abs < 86400) return RTF.format(Math.round(diffSec / 3600), "hour");
  return RTF.format(Math.round(diffSec / 86400), "day");
}

/**
 * Kalendertag-Formatter: "YYYY-MM-DD" -> "DD.MM.YYYY", rein als String,
 * OHNE Date/Timezone. ``new Date("2026-06-06")`` wäre UTC-Mitternacht und
 * würde in westlichen Zeitzonen auf den Vortag kippen (§5.65-Falle); ein
 * Kalendertag (``list_date``) darf nie durch die UTC-Pipeline.
 */
export function formatCalendarDate(value: string | null | undefined): string {
  if (!value) return "–";
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(value);
  if (!m) return "–";
  return `${m[3]}.${m[2]}.${m[1]}`;
}

/**
 * Eine Zahl **in einem Satz**: Dezimalkomma, keine leeren Stellen.
 *
 * Die zentrale Stelle für Zahlen, die im Deutschen gelesen werden —
 * Befund des Betreibers vom 10.12.2026: in der Oberfläche stand „8.00
 * Stunden" und „4.2-fache", also der Punkt der Programmiersprache und
 * eine Stelle, die nichts aussagt.
 *
 * `stellen` ist die **Obergrenze**, nicht die Vorschrift: 8 bleibt „8",
 * 0,85 bleibt „0,85". Wer eine feste Zahl von Nachkommastellen braucht —
 * eine Messreihe in einer Tabelle etwa, die untereinander stehen soll —
 * nimmt `formatDezimal`.
 *
 * **Spiegel zum Backend.** `auffaelligkeiten/helfer.zahl` macht dasselbe
 * für die Befundtexte, die dort entstehen. Zwei Stellen, eine Regel: wer
 * die eine ändert, ändert die andere mit (§5.53 gilt für die Regel, nicht
 * für den Code — eine gemeinsame Bibliothek für Python und TypeScript
 * wäre mehr Apparat als die Sache wert).
 */
export function formatZahl(
  v: number | null | undefined,
  stellen = 1,
): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return "–";
  // `toFixed` rundet, `parseFloat` wirft die leeren Stellen weg.
  return String(parseFloat(v.toFixed(stellen))).replace(".", ",");
}

/**
 * Eine Zahl mit **fester** Stellenzahl, Dezimalkomma.
 *
 * Für Messwerte, deren Genauigkeit zur Aussage gehört: „21,0 °C" ist ein
 * Sollwert auf einem halben Grad, „21 °C" wäre eine gerundete Angabe.
 * Für Zahlen in Fließtext ist `formatZahl` richtig.
 */
export function formatDezimal(
  v: number | null | undefined,
  stellen = 1,
): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return "–";
  return v.toFixed(stellen).replace(".", ",");
}

export function formatTemperature(v: number | null | undefined): string {
  if (v === null || v === undefined) return "–";
  return `${formatDezimal(v, 1)} °C`;
}

/** Eine Temperatur**differenz** in Kelvin, mit Vorzeichen. */
export function formatKelvin(v: number | null | undefined): string {
  if (v === null || v === undefined) return "–";
  return `${v > 0 ? "+" : ""}${formatZahl(v, 1)} K`;
}

export function formatPercent(v: number | null | undefined): string {
  if (v === null || v === undefined) return "–";
  return `${Math.round(v)} %`;
}

/**
 * Kurzes Alter für Badges: „gerade", „vor 35 min", „vor 2 h", „vor 3 d".
 *
 * Nicht `formatRelative`: das liefert über `Intl.RelativeTimeFormat` „vor
 * 2 Stunden", und das sprengt eine Pille in einer Tabellenzelle. Hier zählt
 * Kürze — die genaue Zeit steht im Tooltip.
 *
 * Die Stufen sind grob mit Absicht. „vor 2 h" statt „vor 127 min": bei einem
 * Wert, der ohnehin nur alle zehn Minuten kommt, ist die Minute keine
 * Information, sondern Scheinpräzision — derselbe Fehler wie zweistellige
 * Prozentzahlen bei 0,1-V-Auflösung (AE-72 §1).
 */
export function formatAgeShort(iso: string | null | undefined): string {
  if (!iso) return "–";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "–";
  const sek = Math.round((Date.now() - d.getTime()) / 1000);
  // Negativ = in der Zukunft. Kommt bei Uhr-Drift zwischen Server und
  // Browser vor; „gerade" ist dort die harmlose Antwort.
  if (sek < 90) return "gerade";
  if (sek < 3600) return `vor ${Math.round(sek / 60)} min`;
  if (sek < 86400) return `vor ${Math.round(sek / 3600)} h`;
  return `vor ${Math.round(sek / 86400)} d`;
}

/**
 * Geräte-Spannung in Volt, eine Dezimalstelle, Komma als Trennzeichen
 * (Sprint 20, AE-72).
 *
 * Eine Stelle, nicht zwei: der Codec liefert die Spannung in einem
 * 4-Bit-Nibble, also in 0,1-V-Schritten. Eine zweite Stelle wäre erfunden —
 * derselbe Fehler, den die Prozent-Anzeige gemacht hat.
 */
export function formatVolts(v: number | null | undefined): string {
  if (v === null || v === undefined) return "–";
  return `${v.toFixed(1).replace(".", ",")} V`;
}

export function formatRssi(v: number | null | undefined): string {
  if (v === null || v === undefined) return "–";
  return `${v} dBm`;
}

export function formatSnr(v: number | null | undefined): string {
  if (v === null || v === undefined) return "–";
  return `${v.toFixed(1)} dB`;
}

/**
 * Wohin „Einstellung öffnen" führt — **eine** Zuordnung für beide Stellen.
 *
 * Die Karte im Unterreiter „Auffälligkeiten" und die Tipps-Kachel auf dem
 * Dashboard zeigen denselben Vorschlag und brauchen denselben Knopf. Zwei
 * Abbildungen wären zwei Wahrheiten darüber, wo eine Einstellung steht —
 * und die zweite fällt beim ersten Verschieben einer Seite auseinander,
 * ohne dass ein Test es merkt (§5.53).
 *
 * **Das Backend kennt keine Pfade.** Es schickt eine Marke
 * (`vorschlag.ziel_art`) und, wo nötig, eine Kennung (`ziel_id`). Ein Pfad
 * ist eine Eigenschaft dieser Oberfläche; stünde er in der Antwort, müsste
 * man das Backend anfassen, um einen Menüpunkt umzubenennen.
 *
 * **Eine unbekannte Marke ergibt `null`, keinen Fehler.** Kommt im Backend
 * eine Regel mit einem neuen Ziel dazu, bevor diese Datei es kennt, fehlt
 * ein Knopf — die Seite bleibt vollständig. Das ist der richtige Rückfall;
 * ein geratener Pfad wäre ein Knopf, der irgendwohin führt (§5.79).
 */

import type { Vorschlag } from "@/lib/api/analyse";

/**
 * Der Pfad zur Einstellung, oder `null` für „kein Knopf".
 *
 * `null` heißt an drei Stellen dasselbe und ist jedes Mal richtig:
 *
 * - die Regel nennt keine Einstellung (Heizkurve, Vorlauf, ein Blick ins
 *   Diagramm) — dann ist `ziel_art` schon `null`;
 * - die Marke ist dieser Oberfläche unbekannt (siehe Modulkopf);
 * - die Marke braucht eine Kennung und hat keine. Das sichert das Backend
 *   zwar zu (`Vorschlag.__post_init__`), aber die Zusicherung steht dort
 *   und die Folge hier: ohne diese Zeile entstünde `/zimmer/null`, also
 *   ein Knopf, der aussieht wie einer.
 */
export function zielPfad(vorschlag: Vorschlag): string | null {
  const { ziel_art: art, ziel_id: id } = vorschlag;
  switch (art) {
    case "zimmer":
      return id === null ? null : `/zimmer/${id}`;
    case "geraet":
      return id === null ? null : `/devices/${id}`;
    case "geraete":
      return "/devices";
    case "raumtypen":
      return "/raumtypen";
    // Beide Marken führen auf dieselbe Seite, aber auf verschiedene
    // Reiter: die Nachtabsenkung und das Vorheizen stehen unter „Globale
    // Zeiten", die Sollwerte unter „Globale Temperaturen". Ohne den
    // Reiter landet man auf der Seite und sucht — und das ist genau die
    // Suche, die der Knopf abkürzen soll.
    case "zeiten":
      return "/einstellungen/temperaturen-zeiten?reiter=zeiten";
    case "temperaturen":
      return "/einstellungen/temperaturen-zeiten?reiter=temperaturen";
    default:
      return null;
  }
}

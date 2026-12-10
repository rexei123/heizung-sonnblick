import { test, expect } from "./fixtures";

import { parseMarkdown, type Block } from "../../src/lib/handbuch/markdown";

/**
 * Der Markdown-Parser des Handbuchs — Überschriften (08.12.2026).
 *
 * **Warum dieser Test hier und nicht bei den Unit-Tests steht:** das
 * Frontend hat keine. Es gibt `tsc`, `eslint` und Playwright, sonst
 * nichts. Dieser Test braucht keinen Browser — er ruft eine reine
 * Funktion auf —, läuft aber im selben Lauf mit, und das ist besser als
 * ein Prüfwerkzeug mehr für eine Datei.
 *
 * **Der Anlass.** Eine Zeile `#### Überschrift` in einem Artikel hat am
 * 08.12.2026 den Build aufgehängt:
 *
 * ```
 * FATAL ERROR: Ineffective mark-compacts near heap limit
 * Allocation failed - JavaScript heap out of memory
 *   (Stufe „Collecting page data")
 * ```
 *
 * Erkannt wurden `##|###`, abgebrochen wurde im Absatz-Zweig bei jedem
 * `#`. Die Zeile passte damit in keinen Zweig und wurde von keinem
 * verbraucht; die Schleife lief endlos. Kein Test hat das gesehen, weil
 * kein Artikel eine vierstufige Überschrift hatte — und ein Artikel ist
 * eine Datei, die jederzeit jemand schreibt.
 *
 * Geprüft wird deshalb beides: dass die Stufen stimmen **und** dass jede
 * Zeile verbraucht wird.
 */

function ueberschriften(blöcke: Block[]) {
  return blöcke.filter(
    (b): b is Extract<Block, { art: "ueberschrift" }> => b.art === "ueberschrift",
  );
}

test.describe("Handbuch-Markdown: Überschriften", () => {
  test("vier Rauten hängen den Parser nicht auf", async () => {
    // Die Zusicherung ist, dass dieser Aufruf **zurückkehrt**. Vor dem
    // 08.12.2026 kam er nicht zurück, sondern fraß Speicher, bis der
    // Prozess starb.
    const blöcke = parseMarkdown("#### Die alte Zahl\n");

    expect(blöcke).toHaveLength(1);
    expect(blöcke[0]).toEqual({
      art: "ueberschrift",
      stufe: 3,
      text: "Die alte Zahl",
      anker: "die-alte-zahl",
    });
  });

  test("ein bis zwei Rauten sind Stufe 2, drei und mehr Stufe 3", async () => {
    // Stufe 2 ist die Gliederung: sie steht im Verzeichnis und im
    // Suchindex (`artikel.ts`). Alles Tiefere ist eine
    // Zwischenüberschrift. Dargestellt werden nur diese zwei Stufen.
    const quelle = [
      "# Eins",
      "",
      "## Zwei",
      "",
      "### Drei",
      "",
      "#### Vier",
      "",
      "##### Fünf",
      "",
      "###### Sechs",
      "",
    ].join("\n");

    expect(ueberschriften(parseMarkdown(quelle)).map((b) => b.stufe)).toEqual([
      2, 2, 3, 3, 3, 3,
    ]);
  });

  test("eine Raute ohne Leerzeichen bleibt Text und geht nicht verloren", async () => {
    // Die wichtigste Eigenschaft des Parsers (Modulkopf): was nicht
    // erkannt wird, wird **gezeigt**. Verschwinden darf keine Zeile —
    // und hängen bleiben erst recht nicht.
    const blöcke = parseMarkdown("#kein-leerzeichen und weiter im Satz\n");

    expect(blöcke).toHaveLength(1);
    expect(blöcke[0].art).toBe("absatz");
    expect(blöcke[0]).toMatchObject({
      teile: [{ art: "text", text: "#kein-leerzeichen und weiter im Satz" }],
    });
  });

  test("eine Überschrift beendet den Absatz davor — auf jeder Stufe", async () => {
    // Erkennung und Absatz-Abbruch hängen an **derselben** Regel. Dass
    // sie auseinanderliefen, war die Ursache; dieser Test hält sie
    // zusammen: liefe der Abbruch wieder auf „beginnt mit #", bliebe er
    // grün — liefe die Erkennung enger als der Abbruch, nicht.
    const blöcke = parseMarkdown("Ein Satz.\n#### Danach\nNoch ein Satz.\n");

    expect(blöcke.map((b) => b.art)).toEqual([
      "absatz",
      "ueberschrift",
      "absatz",
    ]);
  });

  test("jede Zeile wird verbraucht — auch eine, die zu nichts passt", async () => {
    // Der Wächter am Schleifenende wirft, wenn ein Durchlauf keine Zeile
    // verbraucht. Hier wird die Zusicherung von der anderen Seite
    // geprüft: ein Gemisch aus allem, was der Parser kennt, und ein paar
    // Zeilen, die er nicht kennt, kommen vollständig und ohne Ausnahme
    // durch.
    const quelle = [
      "## Abschnitt",
      "Ein Satz mit **fett** und `code`.",
      "",
      "- Punkt eins",
      "- Punkt zwei",
      "",
      "> Ein Zitat.",
      "",
      "| a | b |",
      "| --- | --- |",
      "| 1 | 2 |",
      "",
      "---",
      "{{werte}}",
      "####",
      "#",
      "    ",
      "####### Sieben Rauten sind keine Überschrift mehr",
      "",
    ].join("\n");

    const blöcke = parseMarkdown(quelle);

    expect(blöcke.map((b) => b.art)).toEqual([
      "ueberschrift",
      "absatz",
      "liste",
      "zitat",
      "tabelle",
      "trenner",
      "marke",
      // `####` und `#` ohne Text stehen zusammen in einem Absatz (die
      // Leerzeile danach trennt), die sieben Rauten in einem zweiten:
      // alles sichtbar, nichts verschluckt, und keine Zeile, auf der die
      // Schleife stehen bleibt.
      "absatz",
      "absatz",
    ]);
  });
});

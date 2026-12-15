import { test, expect, type Page, type Route } from "./fixtures";

/**
 * Der Hinweis „N Geräte ohne gültige Ventilwerte im Zeitraum" (15.12.2026).
 *
 * Seit dem 15.12.2026 zählen Ventilwerte nur noch, wenn die Meldung eine
 * Rückplatte hatte, das Gerät eingemessen war und der Motor gegen etwas
 * gedrückt hat. Das macht die Listen im Unterreiter „Ventile" **kürzer**,
 * ohne dass man es ihnen ansieht — und genau das ist der Grund für den
 * Hinweis: wer gestern sieben Zimmer in „Am Limit" sah und heute keines,
 * soll nicht glauben, die Heizkörper seien repariert.
 *
 * Geprüft wird deshalb nicht die Rechnung (die steht in der Backend-Suite
 * gegen echtes Postgres), sondern **was der Mensch liest**:
 *
 * 1. Bei `0` steht **nichts**. Ein Hinweis, der immer da ist, wird nicht
 *    gelesen.
 * 2. Bei `1` steht „1 Gerät", nicht „1 Geräte".
 * 3. Die Erklärung ist zugeklappt und kommt auf Klick — derselbe ⓘ-Knopf
 *    wie in den Auffälligkeiten (§5.57: ein reiner Tooltip gäbe es auf
 *    dem Telefon nicht).
 * 4. Der Text nennt **alle drei** Gründe und verweist auf die
 *    Geräte-Seite, wo der Auftrag steht.
 *
 * **Die Mocks tragen Decimal-Felder als Strings**, weil Pydantic sie so
 * schickt (Vorfall vom 07.10.2026).
 */

const ZEILE = {
  device_id: 12,
  dev_eui: "aaaa000000000012",
  etikett: "Thermostat 101",
  room_id: 101,
  zimmer: "101",
  zone_id: 45,
  zone: "Wohnbereich",
  messwerte: 160,
  messwerte_belegt: 120,
  oeffnung_mittel_pct: 93,
  anteil_limit_pct: 94,
  anteil_zu_warm_pct: 0,
  soll_anteil_am_limit_pct: 12,
  soll_erreicht: false,
  zu_warm_delta_k: null,
};

function ventile(ohne: number) {
  return {
    bereich: "7d",
    von: "2026-12-08",
    bis: "2026-12-15",
    schwelle_anteil_pct: 50,
    schwelle_soll_pct: 50,
    limit_pct: 90,
    zu_pct: 5,
    zu_warm_delta_k: "1.0",
    am_limit: [ZEILE],
    zu_warm: [],
    zu_warm_ursachen: [
      "Sonne",
      "Nachbarwärme",
      "Steigleitung",
      "Ventil schließt nicht",
    ],
    geraete_ohne_ventilwerte: ohne,
  };
}

const HAUS_LEER = {
  bereich: "7d",
  von: "2026-12-08",
  bis: "2026-12-15",
  index_einheit: "Ventilstunden-%",
  tage: [],
};

function json(route: Route, body: unknown) {
  return route.fulfill({
    status: 200,
    contentType: "application/json",
    body: JSON.stringify(body),
  });
}

/** Regex statt Glob, weil der Zeitraum als Query-String hängt (§5.54). */
async function mock(page: Page, ohne: number) {
  await page.route(/.*\/api\/v1\/analyse\/haus(\?.*)?$/, (r: Route) =>
    json(r, HAUS_LEER),
  );
  await page.route(/.*\/api\/v1\/analyse\/ventile(\?.*)?$/, (r: Route) =>
    json(r, ventile(ohne)),
  );
}

async function zumReiter(page: Page) {
  await page.goto("/analyse");
  await page.getByTestId("analyse-reiter-ventile").click();
  await expect(page.getByTestId("analyse-ventile")).toBeVisible();
}

test.describe("Analyse: ungültige Ventilwerte", () => {
  test("bei null betroffenen Geräten steht kein Hinweis", async ({ page }) => {
    await mock(page, 0);
    await zumReiter(page);

    // Die Listen sind da — der Reiter lädt also wirklich.
    await expect(page.getByTestId("analyse-ventile-limit")).toBeVisible();
    await expect(page.getByTestId("analyse-ventile-ohne-werte")).toHaveCount(0);
  });

  test("bei einem Gerät steht die Einzahl", async ({ page }) => {
    await mock(page, 1);
    await zumReiter(page);

    const hinweis = page.getByTestId("analyse-ventile-ohne-werte");
    await expect(hinweis).toContainText("1 Gerät ohne gültige Ventilwerte");
    await expect(hinweis).not.toContainText("1 Geräte");
  });

  test("bei zehn Geräten steht die Mehrzahl", async ({ page }) => {
    await mock(page, 10);
    await zumReiter(page);

    await expect(page.getByTestId("analyse-ventile-ohne-werte")).toContainText(
      "10 Geräte ohne gültige Ventilwerte im Zeitraum.",
    );
  });

  test("die Erklärung ist zugeklappt und kommt auf Klick", async ({ page }) => {
    await mock(page, 10);
    await zumReiter(page);

    const knopf = page.getByTestId("analyse-ventile-ohne-werte-info");
    await expect(knopf).toHaveAttribute("aria-expanded", "false");
    await expect(
      page.getByTestId("analyse-ventile-ohne-werte-info-text"),
    ).toHaveCount(0);

    await knopf.click();
    await expect(knopf).toHaveAttribute("aria-expanded", "true");

    // Alle drei Gründe, und der Weg zum Auftrag.
    const text = page.getByTestId("analyse-ventile-ohne-werte-info-text");
    await expect(text).toContainText("Rückplatte");
    await expect(text).toContainText("eingemessen");
    await expect(text).toContainText("ins Leere");
    await expect(text).toContainText("unter Geräte");
  });

  test("die Erklärung sagt, dass es alle Unterreiter betrifft", async ({
    page,
  }) => {
    await mock(page, 3);
    await zumReiter(page);

    await page.getByTestId("analyse-ventile-ohne-werte-info").click();
    const text = page.getByTestId("analyse-ventile-ohne-werte-info-text");
    // Der Hinweis steht nur hier, gilt aber für den ganzen Reiter — das
    // muss im Text stehen, sonst sucht jemand im Heizbedarf nach einem
    // zweiten Hinweis, den es nicht gibt.
    await expect(text).toContainText("Heizbedarf");
    await expect(text).toContainText("Vergleich");
    await expect(text).toContainText("Auffälligkeit");
  });
});

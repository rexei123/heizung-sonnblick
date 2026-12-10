import { expect, test } from "./fixtures";

/**
 * Sprint 9.16 T10 — Warn-Banner auf /einstellungen/temperaturen-zeiten,
 * wenn ``summer_mode`` global aktiv ist.
 *
 * **Auf den geladenen Stand warten, nicht auf den Lade-Platzhalter
 * (08.12.2026).** Hier stand als erste Zusicherung „Inhalt der Page muss
 * da sein", und zwar die Überschrift `Temperaturen & Zeiten`. Die steht
 * aber **nur** im Lade- und im Fehlerzweig der Seite
 * (`einstellungen/temperaturen-zeiten/page.tsx`); sobald die Daten da
 * sind, heißt die H1 `Hausstandard — gilt nur, …`.
 *
 * Gemessen: der Platzhalter ist etwa 100 bis 170 ms nach `goto` zu sehen
 * und beim nächsten Abtasten schon weg, die geladene Überschrift kommt
 * bei 170 bis 200 ms. Das Fenster liegt unter der Auflösung von zwei
 * `count()`-Abfragen — ein paar Dutzend Millisekunden.
 *
 * **Zwei Folgen, und die zweite ist die schlimmere:**
 *
 * 1. Der Test ist einmal in einem vollen Lauf gefallen, weil die erste
 *    Abfrage das Fenster verpasste (`<element(s) not found>` nach fünf
 *    Sekunden). Das sah nach „Seite zu langsam" aus und war das
 *    Gegenteil: die Seite war **fertig**.
 * 2. Solange der Lade-Platzhalter stand, war auch die eigentliche
 *    Zusicherung — „kein Banner" — bedeutungslos: der Banner **kann**
 *    dort noch nicht stehen. Mit künstlich aktivem Sommermodus bestand
 *    der Test deshalb in 3 von 10 Läufen, obwohl der Banner erscheinen
 *    musste (Paragraph 5.55).
 *
 * Geprüft wird jetzt zuerst die **geladene** Überschrift. Erst danach ist
 * die Aussage „kein Banner" eine Aussage über die geladene Seite.
 *
 * **Der Schwestertest braucht das nicht:** er wartet auf den Banner, und
 * der steht erst im geladenen Zweig — die Zusicherung synchronisiert
 * sich selbst. Eine Zusicherung auf ein **Fehlen** tut das nie, und das
 * ist der Unterschied, der hier zählt.
 */

const RULE_CONFIG = {
  id: 1,
  t_occupied: "21.0",
  t_vacant: "18.0",
  t_night: "19.0",
  night_start: "00:00:00",
  night_end: "06:00:00",
  preheat_minutes_before_checkin: 90,
  created_at: new Date(Date.now() - 86400 * 1000).toISOString(),
  updated_at: new Date().toISOString(),
};

const SUMMER_SCENARIO_BASE = {
  id: 1,
  code: "summer_mode",
  name: "Sommermodus",
  description: "Heizthermostate funktionslos.",
  is_system: true,
  default_active: false,
  parameter_schema: null,
  default_parameters: null,
  created_at: new Date(Date.now() - 86400 * 1000).toISOString(),
  updated_at: new Date().toISOString(),
};

test.describe("Sprint 9.16 Warn-Banner Temperaturen+Zeiten", () => {

  test("Banner sichtbar bei aktivem Sommermodus", async ({ page }) => {
    // Wer den Hausstandard wirklich nimmt (Sprint 24d) — die Seite holt
    // es beim Laden, dieser Test prüft es nicht. Ohne Mock ginge die
    // Anfrage über den Rewrite an API_PROXY_TARGET (Rückhalt in
    // `fixtures.ts`).
    await page.route("**/api/v1/rule-configs/global/nutzung", (route) =>
      route.fulfill({ status: 200, contentType: "application/json", body: "[]" }),
    );
    await page.route("**/api/v1/rule-configs/global", (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(RULE_CONFIG),
      }),
    );
    await page.route("**/api/v1/scenarios", (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify([
          { ...SUMMER_SCENARIO_BASE, current_global_assignment_active: true },
        ]),
      }),
    );

    await page.goto("/einstellungen/temperaturen-zeiten");

    const banner = page.getByRole("alert").filter({ hasText: "Sommermodus aktiv" });
    await expect(banner).toBeVisible();
    await expect(banner.getByRole("link", { name: /Verwalten/ })).toHaveAttribute(
      "href",
      "/szenarien",
    );
  });

  test("Kein Banner bei inaktivem Sommermodus", async ({ page }) => {
    // Wer den Hausstandard wirklich nimmt (Sprint 24d) — die Seite holt
    // es beim Laden, dieser Test prüft es nicht. Ohne Mock ginge die
    // Anfrage über den Rewrite an API_PROXY_TARGET (Rückhalt in
    // `fixtures.ts`).
    await page.route("**/api/v1/rule-configs/global/nutzung", (route) =>
      route.fulfill({ status: 200, contentType: "application/json", body: "[]" }),
    );
    await page.route("**/api/v1/rule-configs/global", (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(RULE_CONFIG),
      }),
    );
    await page.route("**/api/v1/scenarios", (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify([
          { ...SUMMER_SCENARIO_BASE, current_global_assignment_active: false },
        ]),
      }),
    );

    await page.goto("/einstellungen/temperaturen-zeiten");

    // Der geladene Stand, nicht der Lade-Platzhalter (Modulkopf): diese
    // Überschrift kommt erst mit den Daten. Vorher wäre „kein Banner"
    // keine Aussage, denn der Banner kann noch nicht da sein.
    await expect(
      page.getByRole("heading", { level: 1, name: /^Hausstandard/ }),
    ).toBeVisible();
    // Kein Sommermodus-Banner
    await expect(page.getByText("Sommermodus aktiv.")).toHaveCount(0);
  });
});

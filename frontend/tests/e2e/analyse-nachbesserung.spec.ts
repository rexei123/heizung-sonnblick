import { test, expect, type Page, type Route } from "./fixtures";

/**
 * Reiter Analyse — Nachbesserung (Befund des Betreibers, 08.12.2026).
 *
 * Drei Befunde auf Produktion, drei Blöcke hier:
 *
 * 1. **Abstand.** `/analyse` hatte keinen Seitenrahmen — der Inhalt klebte
 *    an der Seitenleiste. Geprüft wird der linke Abstand gegen
 *    `/dashboard`, also gegen die Seite, die den Rahmen richtig hat. Eine
 *    getippte Pixelzahl wäre hier falsch: sie würde grün bleiben, wenn
 *    **beide** Seiten den Rahmen verlieren.
 * 2. **Heizbedarf.** In der Kachel stand `464177 Ventilstunden-%`. Jetzt
 *    steht die mittlere Ventilöffnung in Prozent da, darunter der
 *    Vergleich zum Vorzeitraum (weniger grün, mehr **grau**, nie rot) und
 *    der Vergleichswert „≈ X h Volllast je Zimmer und Tag".
 * 3. **Kein dauerhaftes Skelett.** Der Unterreiter „Auffälligkeiten" zeigte
 *    dauerhaft das graue Lade-Skelett. Geprüft wird, dass die Unterreiter
 *    ihre Anfrage **stellen** — genau das fehlte im API-Log des
 *    Betreibers — und dass ein Fehler als Meldung mit „Wiederholen"
 *    endet und nicht als Skelett.
 *
 * **Die Rolle kommt als echte `/auth/me`-Antwort** (Form aus der
 * Produktion, `STANDARD_ADMIN` in `fixtures.ts`) und nicht als gemockter
 * Wahrheitswert. Ein Test, der ein `darf`-Flag setzt, prüft seine eigene
 * Annahme über den Rollenwert — und genau diese Annahme war der Verdacht
 * des Betreibers.
 *
 * **Die Mocks tragen Decimal-Felder als Strings**, weil Pydantic sie so
 * schickt (der Vorfall vom 07.10.2026).
 */

/** Ein Fenster mit Hauptzahl: 26,6 % und 2,6 Punkte weniger als davor. */
const HEIZBEDARF_WENIGER = {
  von: "2026-12-01",
  bis: "2026-12-07",
  ventil_mittel_pct: "26.6",
  ventil_mittel_pct_vorher: "29.2",
  von_vorher: "2026-11-24",
  bis_vorher: "2026-11-30",
  // −8,9 % relativ, −2,6 Prozentpunkte. Beide Zahlen kommen aus der
  // Antwort; die Oberfläche rechnet nichts nach.
  veraenderung_pct: "-8.9",
  veraenderung_pct_punkte: "-2.6",
  volllast_h_je_zimmer_tag: "6.4",
  ventilstunden_pct: "464177.0",
  zimmer_mit_daten: 52,
  thermostate: 104,
  ventil_messwerte: 104832,
  gemessene_thermostatstunden: "17472.0",
  // Noch keine Gerade: der Zusatz „normal für diese Kälte" bleibt aus.
  einordnung_moeglich: false,
};

const HEIZBEDARF_MEHR = {
  ...HEIZBEDARF_WENIGER,
  ventil_mittel_pct: "31.0",
  ventil_mittel_pct_vorher: "29.2",
  veraenderung_pct: "6.2",
  veraenderung_pct_punkte: "1.8",
  volllast_h_je_zimmer_tag: "7.4",
};

const HAUS = {
  bereich: "7d",
  von: "2026-12-01",
  bis: "2026-12-07",
  index_einheit: "Ventilstunden-%",
  heizbedarf: HEIZBEDARF_WENIGER,
  tage: [
    {
      tag: "2026-12-07",
      innen_mittel_c: "21.4",
      aussen_mittel_c: "-2.0",
      zimmer_gesamt: 52,
      zimmer_belegt: 31,
      belegungsquote_pct: 60,
      heizbedarf_index: "66311.0",
      ventil_mittel_pct: "26.6",
      komfortquote_pct: 94,
      absenkstunden_h: "8.0",
      panel_kwh: null,
      messwerte: 14976,
    },
  ],
};

function json(route: Route, body: unknown) {
  return route.fulfill({
    status: 200,
    contentType: "application/json",
    body: JSON.stringify(body),
  });
}

/** Der Unterreiter „Haus" mit Zahlen, sonst nichts. */
async function mockHaus(page: Page, heizbedarf = HEIZBEDARF_WENIGER) {
  await page.route(/.*\/api\/v1\/analyse\/haus(\?.*)?$/, (r: Route) =>
    json(r, { ...HAUS, heizbedarf }),
  );
}

/**
 * Das Dashboard, so weit es für den Abstand nötig ist.
 *
 * Die beiden Kacheln antworten mit 500 — der Abstand hängt nicht an
 * ihrem Inhalt, und eine erfundene Kennzahl wäre eine Annahme über das
 * Backend. Die Tipps-Kachel kommt aus der Hülle (`tippsStandard`).
 */
async function mockDashboard(page: Page) {
  await page.route("**/api/v1/dashboard/kpi", (r: Route) =>
    r.fulfill({ status: 500, body: "" }),
  );
  await page.route("**/api/v1/integrations/occupancy-import/log", (r: Route) =>
    r.fulfill({ status: 500, body: "" }),
  );
}

/** Der linke Rand der Überschrift — der Abstand zur Seitenleiste. */
async function linkerRand(page: Page): Promise<number> {
  const h1 = page.getByRole("heading", { level: 1 });
  await expect(h1).toBeVisible();
  const kasten = await h1.boundingBox();
  expect(kasten, "die Überschrift hat einen Kasten").not.toBeNull();
  return kasten!.x;
}

test.describe("Analyse: Seitenrahmen", () => {
  test("der linke Abstand ist derselbe wie auf dem Dashboard", async ({
    page,
  }) => {
    // **Gegen das Dashboard und nicht gegen eine Pixelzahl.** Der
    // Befund war „Inhalt klebt an der Seitenleiste", und die Frage ist
    // „gleich wie überall", nicht „24 Pixel". Verlieren beide Seiten den
    // Rahmen, fällt dieser Test nicht um — dafür steht die Probe unten.
    await mockDashboard(page);
    await page.goto("/");
    const dashboard = await linkerRand(page);

    await mockHaus(page);
    await page.goto("/analyse");
    const analyse = await linkerRand(page);

    expect(analyse).toBe(dashboard);
    // Und der Abstand ist nicht null: sonst wäre „gleich" auch dann
    // erfüllt, wenn beide Seiten am Rand kleben (§5.55 — eine
    // Zusicherung, die ihr eigenes Gegenteil durchlässt).
    expect(analyse).toBeGreaterThan(0);
  });

  test("der Rahmen steht schon, während die Seite lädt", async ({ page }) => {
    // Der Rückfall der Suspense-Grenze trägt denselben Rahmen. Ohne das
    // springt der Inhalt um die Polsterung, sobald die Seite fertig ist
    // — und bleibt die Grenze stehen, klebt ein grauer Kasten an der
    // Seitenleiste. Genau das hat der Betreiber gesehen.
    await mockHaus(page);
    await page.goto("/analyse");
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("Analyse");
    expect(await linkerRand(page)).toBeGreaterThan(0);
  });
});

test.describe("Analyse: Heizbedarf", () => {
  test("die Hauptzahl ist die Ventilöffnung in Prozent", async ({ page }) => {
    await mockHaus(page);
    await page.goto("/analyse");

    const kachel = page.getByTestId("analyse-haus-heizbedarf");
    await expect(kachel.getByTestId("analyse-haus-heizbedarf-wert")).toHaveText(
      "26,6 %",
    );
    // Die Rohzahl steht nicht mehr da — weder die Zahl noch die Einheit.
    await expect(kachel).not.toContainText("464177");
    await expect(page.getByTestId("analyse-haus")).not.toContainText(
      "Ventilstunden",
    );
  });

  test("weniger ist grün, mit Pfeil nach unten", async ({ page }) => {
    await mockHaus(page, HEIZBEDARF_WENIGER);
    await page.goto("/analyse");

    const zeile = page.getByTestId("analyse-haus-heizbedarf-veraenderung");
    await expect(zeile).toHaveAttribute("data-richtung", "weniger");
    await expect(zeile).toContainText("8,9 % weniger");
    // Der Vorzeitraum steht dabei: „weniger" ohne „als was" ist keine
    // Aussage.
    await expect(zeile).toContainText("24.11.2026");
    await expect(zeile).toContainText("arrow_downward");
    // `--color-success`.
    await expect(zeile).toHaveCSS("color", "rgb(22, 163, 74)");
  });

  test("mehr ist grau und nie rot", async ({ page }) => {
    await mockHaus(page, HEIZBEDARF_MEHR);
    await page.goto("/analyse");

    const zeile = page.getByTestId("analyse-haus-heizbedarf-veraenderung");
    await expect(zeile).toHaveAttribute("data-richtung", "mehr");
    await expect(zeile).toContainText("6,2 % mehr");
    await expect(zeile).toContainText("arrow_upward");
    // `--color-text-secondary` — und ausdrücklich **nicht**
    // `--color-error` (rgb(224, 82, 82)). Mehr Ventilöffnung bei Kälte
    // ist richtig; rot wäre ein Urteil über eine Beobachtung.
    await expect(zeile).toHaveCSS("color", "rgb(74, 82, 94)");
  });

  test("der Vergleichswert steht da und sagt, was er nicht ist", async ({
    page,
  }) => {
    await mockHaus(page);
    await page.goto("/analyse");

    const volllast = page.getByTestId("analyse-haus-heizbedarf-volllast");
    await expect(volllast).toContainText("6,4 h Volllast je Zimmer und Tag");
    // Der eine Satz Erklärung hängt am Element und sagt zuerst, was die
    // Zahl nicht ist: ein Verbrauch.
    await expect(volllast).toHaveAttribute(
      "title",
      /Vergleichswert, kein Verbrauch/,
    );
  });

  test("die Einordnung bleibt aus, solange sie nicht möglich ist", async ({
    page,
  }) => {
    await mockHaus(page);
    await page.goto("/analyse");

    // Vorbereitet, nicht gezeigt: ohne Energiesignatur gibt es kein
    // „normal für diese Kälte", nur eine Vermutung. Statt der Einordnung
    // steht der Stand da — „sammelt Daten" ist eine Auskunft, eine leere
    // Stelle nicht (§5.76).
    await expect(
      page.getByTestId("analyse-haus-heizbedarf-sammelt-daten"),
    ).toContainText("sammelt noch Daten");
    await expect(
      page.getByTestId("analyse-haus-heizbedarf"),
    ).not.toContainText("hoch für diese Kälte");
  });
});

test.describe("Analyse: kein dauerhaftes Skelett", () => {
  /**
   * Ein Unterreiter, der erst scheitert und beim zweiten Mal antwortet.
   *
   * Der Zähler ist der Kern dieses Blocks: im API-Log des Betreibers kam
   * **keine** Anfrage an. Ein Test, der nur die Fehlermeldung prüft,
   * wäre auch dann grün, wenn die Abfrage abgeschaltet bliebe — er sähe
   * ja ebenfalls kein Skelett.
   */
  function zaehleUndScheitere(page: Page, muster: RegExp) {
    const anfragen: string[] = [];
    void page.route(muster, (r: Route) => {
      anfragen.push(new URL(r.request().url()).pathname);
      return r.fulfill({ status: 500, body: "" });
    });
    return anfragen;
  }

  test("Auffälligkeiten fragt an und zeigt bei Fehler einen Knopf", async ({
    page,
  }) => {
    await mockHaus(page);
    const anfragen = zaehleUndScheitere(
      page,
      /.*\/api\/v1\/analyse\/auffaelligkeiten(\?.*)?$/,
    );
    await page.goto("/analyse");
    await page.getByTestId("analyse-reiter-auffaelligkeiten").click();

    // 1. Die Anfrage geht hinaus. Das fehlte auf Produktion.
    await expect
      .poll(() => anfragen.length, {
        message: "GET /api/v1/analyse/auffaelligkeiten muss hinausgehen",
      })
      .toBeGreaterThan(0);
    // 2. Der Fehler endet als Meldung mit Knopf, nicht als Skelett.
    await expect(page.getByTestId("analyse-fehler")).toContainText(
      "Auffälligkeiten sind gerade nicht abrufbar",
    );
    await expect(page.getByTestId("analyse-wiederholen")).toBeVisible();
    await expect(page.getByTestId("analyse-skelett")).toHaveCount(0);

    // 3. „Wiederholen" holt wirklich neu.
    const vorher = anfragen.length;
    await page.getByTestId("analyse-wiederholen").click();
    await expect.poll(() => anfragen.length).toBeGreaterThan(vorher);
  });

  test("Ventile fragt an und zeigt bei Fehler einen Knopf", async ({
    page,
  }) => {
    // Der Betreiber hat auch hier keine Anfrage im Log gesehen — derselbe
    // Verdacht, dieselbe Prüfung.
    await mockHaus(page);
    const anfragen = zaehleUndScheitere(
      page,
      /.*\/api\/v1\/analyse\/ventile(\?.*)?$/,
    );
    await page.goto("/analyse");
    await page.getByTestId("analyse-reiter-ventile").click();

    await expect
      .poll(() => anfragen.length, {
        message: "GET /api/v1/analyse/ventile muss hinausgehen",
      })
      .toBeGreaterThan(0);
    await expect(page.getByTestId("analyse-fehler")).toContainText(
      "Ventil-Listen sind gerade nicht abrufbar",
    );
    await expect(page.getByTestId("analyse-wiederholen")).toBeVisible();
    await expect(page.getByTestId("analyse-skelett")).toHaveCount(0);
  });

  test("die Tipps-Kachel zeigt den Fehler mit Knopf", async ({ page }) => {
    // Bis zum 08.12.2026 verschwand die Kachel bei einem Fehler ganz —
    // nicht zu unterscheiden von „es gibt nichts vorzuschlagen".
    await mockDashboard(page);
    const anfragen = zaehleUndScheitere(
      page,
      /.*\/api\/v1\/analyse\/tipps(\?.*)?$/,
    );
    await page.goto("/");

    await expect
      .poll(() => anfragen.length, {
        message: "der Administrator fragt die Tipps ab",
      })
      .toBeGreaterThan(0);
    await expect(page.getByTestId("analyse-wiederholen")).toBeVisible();
    await expect(page.getByTestId("analyse-skelett")).toHaveCount(0);
  });
});

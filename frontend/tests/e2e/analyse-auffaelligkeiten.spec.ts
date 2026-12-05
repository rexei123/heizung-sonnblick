import { test, expect, type Page, type Route } from "./fixtures";

/**
 * Der Unterreiter „Auffälligkeiten" und die Tipps-Kachel (05.12.2026).
 *
 * Geprüft wird, was ein Mensch von dieser Ansicht erwartet — und die
 * Stellen, an denen sie etwas Falsches sagen könnte:
 *
 * 1. Die **Schranke** („ab fünf Zimmern oder 20 Prozent") kommt aus der
 *    Antwort und ist nicht getippt (§5.77). Dasselbe für das Fenster und
 *    für die beiden Zahlen der Kachel.
 * 2. Eine wartende Regel steht mit **Namen** und Tagesstand da —
 *    „sammelt Daten" ist nicht „alles in Ordnung" (§5.79).
 * 3. **Wegklicken** schickt den Zahlenstand mit, den die Anzeige gezeigt
 *    hat, und holt danach neu. Eine von Hand gepflegte Liste wäre eine
 *    zweite Wahrheit neben der Antwort.
 * 4. Ein Fall **ohne Wertepaar** zeigt keines — eine Zahl wäre erfunden.
 * 5. Die Kachel ist **admin-only** und verschwindet beim Mitarbeiter
 *    ganz, statt leer dazustehen. Beide Rollen ausdrücklich, nicht über
 *    den Standard der Hülle (`fixtures.ts`).
 *
 * **Die Mocks tragen Decimal-Felder als Strings**, weil Pydantic sie so
 * schickt — der Vorfall vom 07.10.2026. Zahlen wären meine Annahme über
 * das Backend statt dessen Ausgabe.
 */

const FALL_MIT_PAAR = {
  regel: "tags_hoch",
  schluessel: "tags_hoch:Suite",
  nummer: 1,
  titel: "Suite wird tagsüber hochgedreht",
  befund:
    "In 2 von 2 belegten Suiten haben Gäste tagsüber hochgedreht, " +
    "zusammen 6 Mal, im Median um 1,0 K.",
  vorschlag: {
    text: "Komforttemperatur der Suite anheben.",
    ziel: "Raumtyp Suite",
    alt: "22.0",
    neu: "23.0",
  },
  kategorie: "komfort",
  umfang: "gruppe",
  zimmer: 2,
  zimmer_gesamt: 2,
  anteil_pct: 100,
  tage_in_folge: 4,
  betroffene: ["201", "202"],
  zahlen: { drehungen: "6", dominanz_pct: "100", median_delta_k: "1.0" },
  weggeklickt: false,
  weggeklickt_am: null,
  wieder_seit: null,
  tipp_faehig: true,
};

/** Eine Regel ohne Wertepaar: „pruefen", kein neues Soll. */
const FALL_OHNE_PAAR = {
  regel: "ventil_am_limit",
  schluessel: "ventil_am_limit:11",
  nummer: 13,
  titel: "Thermostat 204 steht am Limit",
  befund: "Das Ventil war 62 % der Zeit ganz offen und hielt das Soll nicht.",
  vorschlag: {
    text: "Heizkörper entlüften, Vorlauf prüfen.",
    ziel: null,
    alt: null,
    neu: null,
  },
  kategorie: "technik",
  umfang: "geraet",
  zimmer: 1,
  zimmer_gesamt: null,
  anteil_pct: null,
  tage_in_folge: null,
  betroffene: ["204"],
  zahlen: { anteil_limit_pct: "62" },
  weggeklickt: false,
  weggeklickt_am: null,
  wieder_seit: null,
  tipp_faehig: false,
};

const FALL_WEGGEKLICKT = {
  ...FALL_OHNE_PAAR,
  regel: "frei_zu_warm",
  schluessel: "frei_zu_warm:310",
  nummer: 11,
  titel: "Zimmer 310 ist frei und zu warm",
  weggeklickt: true,
  weggeklickt_am: "2026-12-03T09:15:00Z",
};

/**
 * **Keine Vorgabewerte in den Zahlen.** Fenster, Schranke, Höchstzahl und
 * Tagesgrenze stehen hier auf Werten, die die Konfiguration **nicht** als
 * Vorgabe hat (9 Tage statt 7, 6 Zimmer statt 5, 25 statt 20 Prozent, 4
 * statt 3 Tipps, 5 statt 3 Tage). Mit den Vorgaben wäre eine getippte
 * Zahl in der Oberfläche nicht von einer gelesenen zu unterscheiden, und
 * der Test würde §5.77 behaupten, ohne es zu prüfen — dieselbe Probe wie
 * „einmal mit einem anderen Wert" in §5.59.
 */
const AUFFAELLIG = {
  von: "2026-11-26",
  bis: "2026-12-05",
  fenster_tage: 9,
  zimmer_gesamt: 30,
  min_zimmer: 6,
  min_anteil_pct: "25",
  auffaelligkeiten: [FALL_MIT_PAAR, FALL_OHNE_PAAR],
  wartend: [
    {
      schluessel: "kaelte_hoch",
      nummer: 6,
      titel: "Eine Kältewelle wird überdreht",
      tage_vorhanden: 11,
      tage_noetig: 30,
    },
  ],
  weggeklickt_gesamt: 1,
};

const AUFFAELLIG_MIT_WEGGEKLICKTEN = {
  ...AUFFAELLIG,
  auffaelligkeiten: [FALL_MIT_PAAR, FALL_OHNE_PAAR, FALL_WEGGEKLICKT],
};

const TIPPS = {
  tipps: [
    {
      regel: FALL_MIT_PAAR.regel,
      schluessel: FALL_MIT_PAAR.schluessel,
      nummer: 1,
      titel: FALL_MIT_PAAR.titel,
      befund: FALL_MIT_PAAR.befund,
      vorschlag: FALL_MIT_PAAR.vorschlag,
      kategorie: "komfort",
      zimmer: 2,
      anteil_pct: 100,
      tage_in_folge: 4,
    },
  ],
  hoechstzahl: 4,
  min_tage_folge: 5,
};

const HAUS_LEER = {
  bereich: "7d",
  von: "2026-11-28",
  bis: "2026-12-05",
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

/**
 * Regex statt Glob, weil `?weggeklickte=` dranhängt (§5.54).
 *
 * Gibt die beobachteten Rümpfe der POST-Aufrufe zurück: der Test prüft
 * damit, **was** weggeklickt wurde, und nicht nur, dass geklickt wurde.
 */
async function mock(page: Page): Promise<{ posts: unknown[] }> {
  const posts: unknown[] = [];
  await page.route(/.*\/api\/v1\/analyse\/haus(\?.*)?$/, (r: Route) =>
    json(r, HAUS_LEER),
  );
  await page.route(
    /.*\/api\/v1\/analyse\/auffaelligkeiten\/(wegklicken|zurueckholen)$/,
    (r: Route) => {
      posts.push(r.request().postDataJSON());
      return r.fulfill({ status: 204, body: "" });
    },
  );
  await page.route(
    /.*\/api\/v1\/analyse\/auffaelligkeiten(\?.*)?$/,
    (r: Route) => {
      const mit =
        new URL(r.request().url()).searchParams.get("weggeklickte") === "true";
      return json(r, mit ? AUFFAELLIG_MIT_WEGGEKLICKTEN : AUFFAELLIG);
    },
  );
  return { posts };
}

async function oeffne(page: Page) {
  await page.goto("/analyse");
  await page.getByTestId("analyse-reiter-auffaelligkeiten").click();
}

test.describe("Analyse: Auffälligkeiten", () => {
  test("Fenster und Schranke kommen aus der Antwort", async ({ page }) => {
    await mock(page);
    await oeffne(page);

    await expect(page.getByTestId("auffaelligkeiten-fenster")).toContainText(
      "9 Tage",
    );
    const schranke = page.getByTestId("auffaelligkeiten-schranke");
    await expect(schranke).toContainText("6 Zimmern");
    await expect(schranke).toContainText("25 %");
    // Die drei Umfänge ohne Schranke werden genannt — sonst sieht die
    // Einzelzimmer-Regel wie ein Verstoß gegen die Schranke aus.
    await expect(schranke).toContainText("Einzelne Zimmer");
  });

  test("eine wartende Regel steht mit Namen da", async ({ page }) => {
    await mock(page);
    await oeffne(page);

    const wartend = page.getByTestId("auffaelligkeiten-wartend");
    await expect(wartend).toContainText("Eine Kältewelle wird überdreht");
    await expect(wartend).toContainText("11 von 30 Tagen");
    // Der Unterschied, um den es geht.
    await expect(wartend).toContainText("sagen nichts");
  });

  test("ein Fall ohne Wertepaar zeigt keines", async ({ page }) => {
    await mock(page);
    await oeffne(page);

    const mitPaar = page
      .getByTestId("auffaelligkeit")
      .filter({ hasText: "Suite wird tagsüber hochgedreht" });
    await expect(mitPaar.getByTestId("auffaelligkeit-wertepaar")).toContainText(
      "22,0 °C → 23,0 °C",
    );
    await expect(mitPaar.getByTestId("auffaelligkeit-seit")).toContainText(
      "seit 4 Tagen",
    );

    const ohnePaar = page
      .getByTestId("auffaelligkeit")
      .filter({ hasText: "Thermostat 204 steht am Limit" });
    await expect(ohnePaar.getByTestId("auffaelligkeit-wertepaar")).toHaveCount(
      0,
    );
    // Keine Tageszählung heißt keine Zeile — und nicht „seit 0 Tagen".
    await expect(ohnePaar.getByTestId("auffaelligkeit-seit")).toHaveCount(0);
  });

  test("Wegklicken schickt den gezeigten Zahlenstand mit", async ({ page }) => {
    const { posts } = await mock(page);
    await oeffne(page);

    await page
      .getByTestId("auffaelligkeit")
      .filter({ hasText: "Suite wird tagsüber hochgedreht" })
      .getByTestId("auffaelligkeit-wegklicken")
      .click();

    await expect.poll(() => posts.length).toBe(1);
    expect(posts[0]).toEqual({
      regel: "tags_hoch",
      schluessel: "tags_hoch:Suite",
      zimmer: 2,
      anteil_pct: 100,
    });
  });

  test("der Filter holt die weggeklickten zurück", async ({ page }) => {
    await mock(page);
    await oeffne(page);

    // Ausgeblendet, aber gezählt: der Hinweis sagt, dass etwas fehlt.
    await expect(
      page.getByTestId("auffaelligkeiten-weggeklickt-hinweis"),
    ).toContainText("1 weggeklickt");
    await expect(page.getByTestId("auffaelligkeit")).toHaveCount(2);

    await page.getByTestId("auffaelligkeiten-filter-weggeklickt").click();

    await expect(page.getByTestId("auffaelligkeit")).toHaveCount(3);
    const zeile = page
      .getByTestId("auffaelligkeit")
      .filter({ hasText: "Zimmer 310 ist frei und zu warm" });
    await expect(zeile).toHaveAttribute("data-weggeklickt", "ja");
    // Der Rückweg steht an der Zeile — ein Fehlklick ist keine Sackgasse.
    await expect(
      zeile.getByTestId("auffaelligkeit-zurueckholen"),
    ).toBeVisible();
    await expect(zeile.getByTestId("auffaelligkeit-wegklicken")).toHaveCount(0);
    // Und der Hinweis „1 weggeklickt und deshalb ausgeblendet" ist weg:
    // er stünde sonst über einer Liste, die den Fall gerade zeigt.
    await expect(
      page.getByTestId("auffaelligkeiten-weggeklickt-hinweis"),
    ).toHaveCount(0);
  });
});

test.describe("Tipps-Kachel", () => {
  /**
   * Dashboard-Nachbarn, damit der Rückhalt der Hülle nicht greift.
   *
   * Gibt einen Zähler der Abrufe von `/analyse/tipps` zurück. Der ist für
   * den Mitarbeiter-Fall der eigentliche Nachweis: das Gate heißt, dass
   * die Anfrage **gar nicht** hinausgeht — und „die Kachel ist nicht da"
   * allein wäre, wie eine Mutationsprobe am 05.12.2026 gezeigt hat, nur
   * ein Rennen. Mit entferntem Gate blieb der Test grün, weil er die
   * Abwesenheit prüfte, **bevor** die Antwort eintraf: ein grüner Lauf,
   * der nichts geprüft hat (§5.55-Familie).
   */
  function mockDashboard(page: Page): { abrufe: number } {
    const zaehler = { abrufe: 0 };
    void page.route("**/api/v1/dashboard/kpi", (r: Route) =>
      r.fulfill({ status: 500, body: "" }),
    );
    void page.route("**/api/v1/integrations/occupancy-import/log", (r: Route) =>
      r.fulfill({ status: 500, body: "" }),
    );
    void page.route(/.*\/api\/v1\/analyse\/tipps$/, (r: Route) => {
      zaehler.abrufe += 1;
      return json(r, TIPPS);
    });
    return zaehler;
  }

  test("der Betreiber sieht drei Angaben und keinen Schalter", async ({
    page,
  }) => {
    const zaehler = mockDashboard(page);
    await page.route("**/api/v1/auth/me", (r: Route) =>
      json(r, {
        id: 1,
        email: "chef@hotel.example.com",
        role: "admin",
        is_active: true,
        must_change_password: false,
        created_at: "2026-05-01T10:00:00Z",
        updated_at: "2026-12-01T06:00:00Z",
        last_login_at: "2026-12-05T06:00:00Z",
      }),
    );
    await page.goto("/");

    const kachel = page.getByTestId("tipps-kachel");
    // Höchstzahl und Tagesgrenze aus der Antwort, nicht getippt.
    await expect(kachel).toContainText("Höchstens 4");
    await expect(kachel).toContainText("mindestens 5 Tagen");
    await expect(kachel).toContainText("Suite wird tagsüber hochgedreht");
    await expect(kachel.getByTestId("tipps-kachel-wertepaar")).toContainText(
      "22,0 °C → 23,0 °C",
    );
    // Der Weg führt in den Reiter, die Kachel selbst ändert nichts.
    await expect(kachel.getByTestId("tipps-kachel-alle")).toHaveAttribute(
      "href",
      "/analyse",
    );
    await expect(kachel.getByRole("button")).toHaveCount(0);
    // Die Gegenprobe zum Mitarbeiter-Fall: hier geht die Anfrage hinaus.
    expect(zaehler.abrufe).toBeGreaterThan(0);
  });

  test("der Mitarbeiter sieht die Kachel nicht", async ({ page }) => {
    const zaehler = mockDashboard(page);
    await page.route("**/api/v1/auth/me", (r: Route) =>
      json(r, {
        id: 2,
        email: "rezeption@hotel.example.com",
        role: "mitarbeiter",
        is_active: true,
        must_change_password: false,
        created_at: "2026-05-01T10:00:00Z",
        updated_at: "2026-12-01T06:00:00Z",
        last_login_at: "2026-12-05T06:00:00Z",
      }),
    );
    await page.goto("/");

    // Die Seite steht, die Kachel fehlt ganz — nicht leer, nicht rot.
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    // **Erst warten, dann die Abwesenheit behaupten.** `networkidle` ist
    // hier richtig und nicht bequem: geprüft wird, dass etwas **nicht**
    // passiert, und das ist erst entschieden, wenn die Seite still ist.
    await page.waitForLoadState("networkidle");
    await expect(page.getByTestId("tipps-kachel")).toHaveCount(0);
    // Das Gate wirkt vor dem Abruf: die Anfrage geht nicht hinaus.
    expect(zaehler.abrufe).toBe(0);
  });
});

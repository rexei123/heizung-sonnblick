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

/**
 * Die Achse der Energiesignatur (Nachtrag vom 09.12.2026).
 *
 * Bis dahin war sie die **letzte** Stelle der Oberfläche mit der
 * internen Vergleichsgröße („Ventilstunden-%"), und das mit Begründung:
 * die Gerade des Backends ist auf diese Größe gelegt. Der Betreiber hat
 * die Umstellung verlangt, und sie ist gefahrlos, weil der Teiler
 * **fest** ist — Thermostate × 24 h. Punkte und Gerade werden mit
 * demselben Teiler umgerechnet, die Regression bleibt dieselbe.
 *
 * Geprüft wird deshalb nicht nur der Text, sondern die **Achse**: jede
 * Teilung muss ≤ 100 sein. Das ist die Zusicherung, die rot wird, wenn
 * jemand die Punkte umrechnet und die Gerade vergisst (oder umgekehrt) —
 * dann sprengt die vergessene Reihe die Skala auf Zehntausender.
 */
const SIGNATUR = {
  achse: "1200.0",
  // 3744 / (104 × 24) = 1,50 Prozentpunkte je Kelvintag.
  steigung: "3744.0",
  tage: 21,
  punkte: [
    {
      tag: "2026-12-07",
      hgt: "22.0",
      // 66311 / 2496 = 26,6 %
      index: "66311.0",
      // 62400 / 2496 = 25,0 %
      erwartet: "62400.0",
      abweichung_pct: "6.3",
      ausreisser: false,
    },
    {
      tag: "2026-12-06",
      hgt: "15.0",
      // 74880 / 2496 = 30,0 % gegen 49920 / 2496 = 20,0 % erwartet
      index: "74880.0",
      erwartet: "49920.0",
      abweichung_pct: "50.0",
      ausreisser: true,
    },
  ],
};

const WETTER_ENERGIE = {
  bereich: "7d",
  von: "2026-12-01",
  bis: "2026-12-07",
  index_einheit: "Ventilstunden-%",
  heizbedarf: HEIZBEDARF_WENIGER,
  quelle: "Quelle: GeoSphere Austria Data Hub, CC BY 4.0",
  stand: {
    station_id: "11803",
    strahlung_station_id: null,
    tage: 21,
    min_tage: 14,
    reicht: true,
    erste: "2026-11-17T00:00:00Z",
    letzte: "2026-12-07T23:00:00Z",
    messwerte: 504,
  },
  wetter: [
    {
      tag: "2026-12-07",
      mittel_c: "-2.0",
      min_c: "-6.0",
      max_c: "1.0",
      sonne_h: "2.0",
      strahlung_mittel_wm2: null,
      hgt_kd: "22.0",
      messwerte: 24,
    },
  ],
  signatur: SIGNATUR,
};

test.describe("Analyse: Energiesignatur in Prozent", () => {
  async function mockWetter(page: Page, signatur: unknown = SIGNATUR) {
    await mockHaus(page);
    await page.route(/.*\/api\/v1\/analyse\/wetter-energie(\?.*)?$/, (r: Route) =>
      json(r, { ...WETTER_ENERGIE, signatur }),
    );
  }

  test("die Achse zeigt Prozent, nicht die Rohzahl", async ({ page }) => {
    await mockWetter(page);
    await page.goto("/analyse");
    await page.getByTestId("analyse-reiter-wetter").click();

    const block = page.getByTestId("analyse-signatur");
    await expect(block).toContainText("Ø Ventilöffnung");
    // Die Steigung ist durch denselben Teiler geteilt: 3744 / 2496.
    await expect(block).toContainText("1,50 Prozentpunkte je Kelvintag");
    // Der Nenner steht da, damit die Zahl nachrechenbar ist.
    await expect(block).toContainText("104 Thermostate");
    // Nirgends mehr die interne Größe — und auch nicht ihr Zahlenwert.
    await expect(block).not.toContainText("Ventilstunden");
    await expect(block).not.toContainText("66311");
  });

  test("jede Teilung der Achse ist ein Prozentwert", async ({ page }) => {
    await mockWetter(page);
    await page.goto("/analyse");
    await page.getByTestId("analyse-reiter-wetter").click();
    await expect(page.getByTestId("analyse-signatur-chart")).toBeVisible();

    // Über das `name` der Achse und nicht über eine recharts-Klasse: die
    // Teilungs-Texte liegen in einer eigenen Ebene neben der Achse
    // (recharts v3), und `name` ist unser eigener Code.
    const teilungen = page
      .getByTestId("analyse-signatur-chart")
      .locator('text[name="Ø Ventilöffnung"]');
    await expect.poll(() => teilungen.count()).toBeGreaterThan(1);
    // `allTextContents` und nicht `allInnerTexts`: ein SVG-`text` hat
    // kein `innerText`, die Liste käme als `undefined` zurück.
    for (const text of await teilungen.allTextContents()) {
      const wert = Number(text.replace(/[^\d.,-]/g, "").replace(",", "."));
      expect(
        wert,
        `Teilung „${text}" ist keine Ventilöffnung — eine der beiden ` +
          "Reihen (Punkte, Gerade) ist nicht umgerechnet",
      ).toBeLessThanOrEqual(100);
    }
  });

  test("die Gerade ist die Gerade und nicht die Verbindung der Punkte", async ({
    page,
  }) => {
    /**
     * Der Nachweis zum Fehler vom 09.12.2026.
     *
     * Vorher stand die Gerade als zweites `Scatter` mit
     * `dataKey="erwartet"` da — und recharts nimmt für ein `Scatter` die
     * Koordinaten der **Achse**, nicht diesen Schlüssel. Der
     * gestrichelte Pfad lief deshalb genau durch die Messpunkte.
     *
     * Geprüft wird darum die **Geometrie**: der Ausreißer (30,0 %) muss
     * über der Linie liegen, die an seiner Stelle bei 20,0 % verläuft.
     * Lief die Linie durch die Punkte, wäre der Abstand null.
     */
    await mockWetter(page);
    await page.goto("/analyse");
    await page.getByTestId("analyse-reiter-wetter").click();
    const chart = page.getByTestId("analyse-signatur-chart");
    await expect(chart).toBeVisible();

    const d =
      (await chart.locator("path.recharts-line-curve").getAttribute("d")) ?? "";
    const enden = [...d.matchAll(/(-?[\d.]+),(-?[\d.]+)/g)]
      .map((m) => ({ x: Number(m[1]), y: Number(m[2]) }))
      .sort((a, b) => a.x - b.x);
    expect(enden, `Linie mit zwei Enden erwartet, d="${d}"`).toHaveLength(2);
    const [links, rechts] = enden;
    if (links === undefined || rechts === undefined) throw new Error("kein Ende");

    // Der Ausreißer trägt die Warnfarbe — das ist der Tag mit 30,0 %.
    const punkt = chart.locator('path[fill="var(--color-warning)"]');
    const px = Number(await punkt.getAttribute("cx"));
    const py = Number(await punkt.getAttribute("cy"));
    const yAufLinie =
      links.y + ((px - links.x) / (rechts.x - links.x)) * (rechts.y - links.y);

    // Größeres y heißt weiter unten: die Linie liegt unter dem Punkt.
    // 10 Prozentpunkte sind bei dieser Skala rund 70 Pixel; 20 Pixel
    // Abstand zu fordern ist also reichlich konservativ — und null wäre
    // genau der alte Fehler.
    expect(
      yAufLinie - py,
      "der Ausreißer muss über der Geraden liegen",
    ).toBeGreaterThan(20);
  });

  test("ohne Thermostate steht ein Satz statt eines Bildes", async ({
    page,
  }) => {
    // Teiler 0: die Umrechnung gibt es dann nicht, und eine erfundene
    // Zahl wäre schlimmer als keine.
    await mockHaus(page);
    await page.route(/.*\/api\/v1\/analyse\/wetter-energie(\?.*)?$/, (r: Route) =>
      json(r, {
        ...WETTER_ENERGIE,
        heizbedarf: { ...HEIZBEDARF_WENIGER, thermostate: 0 },
      }),
    );
    await page.goto("/analyse");
    await page.getByTestId("analyse-reiter-wetter").click();

    await expect(page.getByTestId("analyse-signatur-fehlt")).toContainText(
      "Kein Thermostat meldet",
    );
    await expect(page.getByTestId("analyse-signatur-chart")).toHaveCount(0);
  });
});

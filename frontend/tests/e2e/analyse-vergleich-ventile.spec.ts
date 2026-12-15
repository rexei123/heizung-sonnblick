import { test, expect, type Page, type Route } from "./fixtures";

/**
 * Die Unterreiter „Vergleich" und „Ventile" (05.12.2026).
 *
 * Geprüft wird, was ein Mensch von diesen zwei Ansichten erwartet — und
 * die drei Stellen, an denen eine Zahl hier falsch gelesen werden könnte:
 *
 * 1. Der **Vorbehalt** („nur belegte Zimmer, gleicher Zeitraum") steht
 *    sichtbar bei den Zahlen, und er kommt aus der Antwort.
 * 2. Der Heizbedarf steht als **mittlere Ventilöffnung in Prozent**
 *    (08.12.2026) und nicht mehr als Rohzahl in „Ventilstunden-%": die
 *    Etage mit zwei Zimmern und die mit einem haben bei gleicher Öffnung
 *    denselben Wert, und die Zahl hängt nicht an der Fensterlänge. Weicht
 *    der Nenner ab — ein Thermostat ohne Ventilmeldung —, sagt die Zeile
 *    das.
 * 3. Die Umschaltung der Gruppierung **holt neu** (`gruppierung=...`) und
 *    zeigt nicht die alten Zahlen unter der neuen Beschriftung.
 * 4. „Soll am Limit" ist **„–"**, wenn das Gerät nie am Limit war — kein
 *    „nein". Ein Befund, den es nicht gibt, kostet einen Gang ins Haus.
 * 5. Die Schwellen in den Hinweistexten kommen aus der Antwort, nicht aus
 *    der Oberfläche (§5.77), und die vier Ursachen stehen **alle** da.
 * 6. Die Listen sind sortierbar, und der Spaltenkopf sagt per `aria-sort`,
 *    wonach gerade sortiert ist (§5.57).
 *
 * **Die Mocks tragen Decimal-Felder als Strings**, weil Pydantic sie so
 * schickt — der Vorfall vom 07.10.2026. Zahlen in den Mocks wären meine
 * Annahme über das Backend statt dessen Ausgabe (§5.79).
 */

const VERGLEICH_ETAGE = {
  bereich: "7d",
  von: "2026-11-28",
  bis: "2026-12-05",
  gruppierung: "etage",
  index_einheit: "Ventilstunden-%",
  bedingung:
    "Nur Messwerte aus belegten Zimmern, alle Gruppen im selben Zeitraum " +
    "und damit beim selben Wetter. Heizbedarf je Zimmer mit Daten.",
  gruppen: [
    {
      schluessel: "2",
      bezeichnung: "2. Etage",
      zimmer: 4,
      zimmer_mit_daten: 2,
      innen_mittel_c: "21.4",
      heizbedarf_index_je_zimmer: "8.3",
      ventil_mittel_pct: "26.6",
      zimmer_mit_ventil: 2,
      komfortquote_pct: 91,
      uebersteuerungen_hoch: 7,
      uebersteuerungen_runter: 1,
      ohne_richtung: 2,
      messwerte: 540,
    },
    {
      schluessel: "3",
      bezeichnung: "3. Etage",
      zimmer: 2,
      zimmer_mit_daten: 1,
      innen_mittel_c: "22.6",
      heizbedarf_index_je_zimmer: "8.3",
      ventil_mittel_pct: "26.6",
      zimmer_mit_ventil: 1,
      komfortquote_pct: 99,
      uebersteuerungen_hoch: 0,
      uebersteuerungen_runter: 3,
      ohne_richtung: 0,
      messwerte: 270,
    },
  ],
};

const VERGLEICH_RICHTUNG = {
  ...VERGLEICH_ETAGE,
  gruppierung: "himmelsrichtung",
  gruppen: [
    {
      schluessel: "N",
      bezeichnung: "Nord",
      zimmer: 5,
      zimmer_mit_daten: 3,
      innen_mittel_c: "20.9",
      heizbedarf_index_je_zimmer: "14.2",
      ventil_mittel_pct: "41.0",
      // Drei Zimmer mit Daten, nur zwei melden die Ventilstellung.
      zimmer_mit_ventil: 2,
      komfortquote_pct: 78,
      uebersteuerungen_hoch: 11,
      uebersteuerungen_runter: 0,
      ohne_richtung: 1,
      messwerte: 810,
    },
  ],
};

/** Ein Gerät, das nie am Limit war: `soll_erreicht` ist `null`. */
const ZEILE_OHNE_LIMIT = {
  device_id: 11,
  dev_eui: "aaaa000000000011",
  etikett: "Thermostat 204",
  room_id: 204,
  zimmer: "204",
  zone_id: 44,
  zone: "Schlafbereich",
  messwerte: 300,
  messwerte_belegt: 120,
  oeffnung_mittel_pct: 71,
  anteil_limit_pct: 62,
  anteil_zu_warm_pct: 0,
  soll_anteil_am_limit_pct: null,
  soll_erreicht: null,
  zu_warm_delta_k: null,
};

const ZEILE_SOLL_VERFEHLT = {
  ...ZEILE_OHNE_LIMIT,
  device_id: 12,
  dev_eui: "aaaa000000000012",
  etikett: "Thermostat 101",
  room_id: 101,
  zimmer: "101",
  zone_id: 45,
  zone: "Wohnbereich",
  anteil_limit_pct: 94,
  soll_anteil_am_limit_pct: 12,
  soll_erreicht: false,
};

const ZEILE_ZU_WARM = {
  ...ZEILE_OHNE_LIMIT,
  device_id: 13,
  dev_eui: "aaaa000000000013",
  etikett: "Thermostat 310",
  room_id: 310,
  zimmer: "310",
  zone_id: 46,
  zone: "Südzimmer",
  anteil_limit_pct: 0,
  anteil_zu_warm_pct: 58,
  soll_anteil_am_limit_pct: null,
  soll_erreicht: null,
  oeffnung_mittel_pct: 2,
  zu_warm_delta_k: "2.4",
};

const VENTILE = {
  bereich: "7d",
  von: "2026-11-28",
  bis: "2026-12-05",
  schwelle_anteil_pct: 50,
  schwelle_soll_pct: 50,
  limit_pct: 90,
  zu_pct: 5,
  zu_warm_delta_k: "1.0",
  am_limit: [ZEILE_SOLL_VERFEHLT, ZEILE_OHNE_LIMIT],
  zu_warm: [ZEILE_ZU_WARM],
  // 15.12.2026: Pflichtfeld. Ohne diese Zeile wirft Zod beim Prüfen,
  // und der Reiter zeigt statt der Listen die Fehlermeldung.
  geraete_ohne_ventilwerte: 0,
  zu_warm_ursachen: [
    "Sonne",
    "Nachbarwärme",
    "Steigleitung",
    "Ventil schließt nicht",
  ],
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
 * Regex statt Glob für jede URL mit Query-String (§5.54).
 *
 * Die Unterreiter hängen ihren Zeitraum und ihre Gruppierung an; ein
 * Glob-Muster matcht dort nicht zuverlässig, und der Test fällt dann auf
 * eine frühere Route zurück.
 */
async function mock(page: Page): Promise<string[]> {
  const gesehen: string[] = [];
  await page.route(/.*\/api\/v1\/analyse\/haus(\?.*)?$/, (r: Route) =>
    json(r, HAUS_LEER),
  );
  await page.route(/.*\/api\/v1\/analyse\/vergleich(\?.*)?$/, (r: Route) => {
    const gruppierung =
      new URL(r.request().url()).searchParams.get("gruppierung") ?? "";
    gesehen.push(gruppierung);
    return json(
      r,
      gruppierung === "himmelsrichtung" ? VERGLEICH_RICHTUNG : VERGLEICH_ETAGE,
    );
  });
  await page.route(/.*\/api\/v1\/analyse\/ventile(\?.*)?$/, (r: Route) =>
    json(r, VENTILE),
  );
  return gesehen;
}

test.describe("Analyse: Vergleich", () => {
  test("der Vorbehalt steht bei den Zahlen, und der Bedarf je Zimmer", async ({
    page,
  }) => {
    await mock(page);
    await page.goto("/analyse");
    await page.getByTestId("analyse-reiter-vergleich").click();

    await expect(page.getByTestId("analyse-vergleich-bedingung")).toContainText(
      "belegten Zimmern",
    );
    await expect(page.getByTestId("analyse-vergleich-bedingung")).toContainText(
      "je Zimmer",
    );

    const tabelle = page.getByTestId("analyse-vergleich-tabelle");
    const zweite = tabelle.locator("tbody tr").first();
    // Vier Zimmer in der Gruppe, zwei davon mit Daten — beide Zahlen
    // sichtbar, damit „je Zimmer" nachrechenbar bleibt.
    await expect(zweite).toContainText("4");
    await expect(zweite).toContainText("2 mit Daten");
    // Gleicher Wert in beiden Etagen: je Zimmer, nicht als Summe. Und
    // in Prozent — die Rohzahl „8,3" steht nicht mehr in der Tabelle.
    for (const zeile of await tabelle.locator("tbody tr").all()) {
      await expect(zeile).toContainText("26,6 %");
    }
    await expect(tabelle).not.toContainText("Ventilstunden");
  });

  test("ein abweichender Nenner steht in der Zeile", async ({ page }) => {
    // Drei Zimmer mit Daten, zwei mit Ventildaten: ohne den Hinweis
    // sähe die Zahl aus, als stünden alle drei dahinter. Ein Thermostat
    // kann Temperatur melden und die Ventilstellung nicht.
    await mock(page);
    await page.goto("/analyse");
    await page.getByTestId("analyse-reiter-vergleich").click();
    await page.getByTestId("analyse-vergleich-himmelsrichtung").click();

    const zeile = page
      .getByTestId("analyse-vergleich-tabelle")
      .locator("tbody tr")
      .first();
    await expect(zeile).toContainText("41,0 %");
    await expect(zeile).toContainText("2 mit Ventildaten");
  });

  test("die drei Spalten der Gäste stehen getrennt", async ({ page }) => {
    await mock(page);
    await page.goto("/analyse");
    await page.getByTestId("analyse-reiter-vergleich").click();

    const tabelle = page.getByTestId("analyse-vergleich-tabelle");
    await expect(tabelle).toContainText("Gast dreht hoch");
    await expect(tabelle).toContainText("Gast dreht runter");
    // „ohne Richtung" ist eine eigene Spalte und keine Null in einer der
    // beiden anderen — geraten wird hier nicht.
    await expect(tabelle).toContainText("ohne Richtung");
  });

  test("die Umschaltung der Gruppierung holt neu", async ({ page }) => {
    const gesehen = await mock(page);
    await page.goto("/analyse");
    await page.getByTestId("analyse-reiter-vergleich").click();
    await expect(page.getByTestId("analyse-vergleich-tabelle")).toContainText(
      "2. Etage",
    );

    await page.getByTestId("analyse-vergleich-himmelsrichtung").click();

    await expect(page.getByTestId("analyse-vergleich-tabelle")).toContainText(
      "Nord",
    );
    await expect(
      page.getByTestId("analyse-vergleich-tabelle"),
    ).not.toContainText("2. Etage");
    expect(gesehen).toContain("etage");
    expect(gesehen).toContain("himmelsrichtung");
  });
});

test.describe("Analyse: Ventile", () => {
  test("die Schwellen und die Ursachen kommen aus der Antwort", async ({
    page,
  }) => {
    await mock(page);
    await page.goto("/analyse");
    await page.getByTestId("analyse-reiter-ventile").click();

    const abschnitt = page.getByTestId("analyse-ventile");
    await expect(abschnitt).toContainText("≥ 90 % offen");
    await expect(abschnitt).toContainText("≤ 5 % offen");
    await expect(abschnitt).toContainText("1,0 K über seinem Soll");
    await expect(abschnitt).toContainText("mindestens 50 %");
    await expect(abschnitt).toContainText("ab 50 % der Messwerte am Limit");
    for (const ursache of VENTILE.zu_warm_ursachen) {
      await expect(abschnitt).toContainText(ursache);
    }
  });

  test("nie am Limit zeigt einen Strich und kein Nein", async ({ page }) => {
    await mock(page);
    await page.goto("/analyse");
    await page.getByTestId("analyse-reiter-ventile").click();

    const zeilen = page
      .getByTestId("analyse-ventile-limit")
      .locator("tbody tr");
    // Vorsortiert nach Anteil: 94 % vor 62 %.
    await expect(zeilen.nth(0)).toContainText("101");
    await expect(zeilen.nth(0)).toContainText("nein");
    await expect(zeilen.nth(0)).toContainText("12 %");
    // Das zweite Gerät war nie am Limit: kein Urteil, ein Strich.
    await expect(zeilen.nth(1)).toContainText("204");
    await expect(zeilen.nth(1)).not.toContainText("nein");
  });

  test("die zweite Liste zeigt Abstand und Zone", async ({ page }) => {
    await mock(page);
    await page.goto("/analyse");
    await page.getByTestId("analyse-reiter-ventile").click();

    const zeile = page
      .getByTestId("analyse-ventile-warm")
      .locator("tbody tr")
      .first();
    await expect(zeile).toContainText("310");
    await expect(zeile).toContainText("Südzimmer");
    await expect(zeile).toContainText("+2,4 K");
    // Der Weg von der Liste in den Fall.
    await expect(zeile.getByRole("link", { name: "310" })).toHaveAttribute(
      "href",
      "/zimmer/310",
    );
  });

  test("die Liste ist sortierbar, und der Kopf sagt es", async ({ page }) => {
    await mock(page);
    await page.goto("/analyse");
    await page.getByTestId("analyse-reiter-ventile").click();

    const tabelle = page.getByTestId("analyse-ventile-limit");
    const kopf = tabelle.getByRole("columnheader", { name: /Zimmer/ });
    await expect(
      tabelle.getByRole("columnheader", { name: /Anteil am Limit/ }),
    ).toHaveAttribute("aria-sort", "descending");

    await kopf.getByRole("button").click();

    await expect(kopf).toHaveAttribute("aria-sort", "descending");
    // Absteigend nach Zimmernummer: 204 vor 101.
    await expect(tabelle.locator("tbody tr").first()).toContainText("204");
  });
});

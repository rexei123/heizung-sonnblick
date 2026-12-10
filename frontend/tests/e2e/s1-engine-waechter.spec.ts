/**
 * Die Kachel „Engine sendet nicht" und der Hinweis über den Auffälligkeiten
 * (S1 vom 10.12.2026).
 *
 * **Der Anlass.** Vom 28.11. bis zum 10.12.2026 hat die Steuerung hausweit
 * keinen einzigen Sollwert an ein Thermostat gesendet. 69 Geräte in 39
 * Zimmern standen am Ende mehr als 1 K neben ihrem Soll — und das
 * Dashboard war grün. Keine Kachel war für diese Frage zuständig, und die
 * Analyse hat aus denselben Tagen Befunde gezogen, als wäre geregelt
 * worden.
 *
 * Geprüft wird hier die **sichtbare** Seite der beiden Antworten darauf:
 *
 * 1. Die Kachel zeigt die Zahl und wird rot, **wenn** der Wächter warnt —
 *    und bleibt grün, wenn Geräte kurz nach einem Wechsel neben ihrem
 *    Soll stehen. Beide Fälle stehen hier, denn nur im Alarmzustand zu
 *    prüfen hieße, nicht zeigen zu können, dass die Regel greift (§5.55).
 * 2. Der Hinweis über der Befundliste erscheint, solange das Fenster in
 *    die ungeregelten Tage reicht, und verschwindet danach.
 * 3. Die stumme Regel 7 nennt **ihren** Grund und nicht den der
 *    Wetter-Regeln.
 *
 * `data-tone` statt Tailwind-Klasse: die Klasse ist die Umsetzung, der
 * Ton die Entscheidung (dieselbe Begründung wie in
 * `ok-kacheln-gruen.spec.ts`).
 */

import { expect, test, type Page, type Route } from "./fixtures";

/** Der gesunde Grundzustand der Kacheln. Nur `engine_*` ist hier Thema. */
const KPI_GESUND = {
  rooms_occupied: 12,
  rooms_total: 47,
  avg_temperature_celsius: 21.4,
  devices_online: 103,
  devices_assigned: 103,
  devices_pool: 3,
  active_overrides: 0,
  zones_window_open: 0,
  last_engine_tick: new Date(Date.now() - 60_000).toISOString(),
  battery_low_count: 0,
  valve_check_count: 0,
  room_too_warm_count: 0,
  funkempfang_stufe: "online",
  funkempfang_letzte_meldung: new Date(Date.now() - 60_000).toISOString(),
  funkempfang_alter_min: 1,
  funkempfang_meldungen_10min: 104,
  fenstererkennung_aktiv: true,
  befehle_nicht_angenommen: 0,
  relais_zonen_stumm: 0,
  relais_zonen_stille_min: null,
  platte_prozent: 66,
  platte_frei_gb: 25.0,
  platte_warnt: false,
  engine_abweichende_geraete: 0,
  engine_geraete_ohne_befehl: 0,
  engine_stille_min: 3,
  engine_warnt: false,
};

function json(route: Route, body: unknown) {
  return route.fulfill({
    status: 200,
    contentType: "application/json",
    body: JSON.stringify(body),
  });
}

async function mockKpi(page: Page, zusatz: Record<string, unknown>) {
  await page.route("**/api/v1/dashboard/kpi", (r: Route) =>
    json(r, { ...KPI_GESUND, ...zusatz }),
  );
  await page.route(
    "**/api/v1/integrations/occupancy-import/log",
    (r: Route) =>
      json(r, {
        status: "green",
        last_success_at: new Date(Date.now() - 3_600_000).toISOString(),
        expected_by_local: "12:00",
        expected_by_local_label: "12:00 MEZ",
        today_received: true,
        imports: [],
      }),
  );
}

async function kachel(page: Page) {
  const karte = page
    .getByTestId("kpi-card")
    .filter({ hasText: "Engine sendet nicht" });
  await expect(karte).toBeVisible();
  return karte;
}

test.describe("Kachel: Engine sendet nicht", () => {
  test("der Alarmzustand nennt Zahl und Dauer und wird rot", async ({
    page,
  }) => {
    // Der echte Befund vom 10.12.2026: 69 Geräte, seit dem 28.11. still.
    await mockKpi(page, {
      engine_abweichende_geraete: 69,
      engine_geraete_ohne_befehl: 68,
      engine_stille_min: 17_400,
      engine_warnt: true,
    });
    await page.goto("/");

    const karte = await kachel(page);
    await expect(karte).toContainText("69");
    // 17 400 min sind 290 h. Die Kachel rechnet in Stunden — Minuten
    // wären bei zwölf Tagen eine Zahl, die niemand liest.
    await expect(karte).toContainText("seit 290 h kein Befehl");
    expect(await karte.getAttribute("data-tone")).toBe("danger-soft");
  });

  test("nie gesendet ist nicht „seit 0 h“, sondern wird benannt", async ({
    page,
  }) => {
    // `null` heißt: zu diesem Gerät gibt es überhaupt keinen Befehl. Das
    // ist der **schärfere** Fall, nicht der mildere — eine 0 davor wäre
    // eine Dauer, die niemand gemessen hat.
    await mockKpi(page, {
      engine_abweichende_geraete: 4,
      engine_geraete_ohne_befehl: 4,
      engine_stille_min: null,
      engine_warnt: true,
    });
    await page.goto("/");

    const karte = await kachel(page);
    await expect(karte).toContainText("noch kein Befehl gesendet");
    await expect(karte).not.toContainText("seit 0 h");
  });

  test("Abweichung kurz nach einem Wechsel bleibt grün", async ({ page }) => {
    // Die Mutationsprobe zur ersten Zusicherung: dieselbe Kachel, dieselbe
    // Zahl größer null — aber der Wächter warnt nicht, weil gerade
    // gesendet wurde. Wäre die Kachel an der Zahl allein rot, wäre sie
    // nach jedem Sollwert-Wechsel rot und damit wertlos (§5.79).
    await mockKpi(page, {
      engine_abweichende_geraete: 3,
      engine_geraete_ohne_befehl: 0,
      engine_stille_min: 2,
      engine_warnt: false,
    });
    await page.goto("/");

    const karte = await kachel(page);
    await expect(karte).toContainText("kurz nach einem Wechsel");
    expect(await karte.getAttribute("data-tone")).not.toBe("danger-soft");
  });
});

// ---------------------------------------------------------------------------
// Der Hinweis im Reiter Analyse
// ---------------------------------------------------------------------------

const WARTEND_WETTER = {
  schluessel: "kaelte_hoch",
  nummer: 6,
  titel: "Bei Kälte wird mehr hochgedreht",
  tage_vorhanden: 5,
  tage_noetig: 14,
  grund: null,
};

const WARTEND_REGEL7 = {
  schluessel: "zu_frueh_vorgeheizt",
  nummer: 7,
  titel: "Zu früh vorgeheizt",
  tage_vorhanden: 0,
  tage_noetig: 0,
  grund:
    "urteilt wieder ab 24.12.2026. Bis dahin reicht der Zeitraum in die " +
    "Tage hinein, in denen die Steuerung keine Sollwerte gesendet hat.",
};

function stand(zusatz: Record<string, unknown>) {
  return {
    stand: {
      berechnet_am: "2026-12-10T06:00:00Z",
      von: "2026-12-03",
      bis: "2026-12-10",
      fenster_tage: 7,
      zimmer_gesamt: 30,
      min_zimmer: 5,
      min_anteil_pct: "20",
      auffaelligkeiten: [],
      wartend: [WARTEND_WETTER, WARTEND_REGEL7],
      weggeklickt_gesamt: 0,
      steuerung_aktiv_ab: "2026-12-10",
      daten_vor_steuerung: true,
      ...zusatz,
    },
  };
}

async function oeffneAnalyse(page: Page, zusatz: Record<string, unknown> = {}) {
  await page.route("**/api/v1/auth/me", (r: Route) =>
    json(r, {
      id: 1,
      email: "chef@hotel.example.com",
      role: "admin",
      is_active: true,
      must_change_password: false,
      created_at: "2026-05-01T10:00:00Z",
      updated_at: "2026-12-01T06:00:00Z",
      last_login_at: "2026-12-10T06:00:00Z",
    }),
  );
  await page.route(/.*\/api\/v1\/analyse\/haus(\?.*)?$/, (r: Route) =>
    json(r, {
      bereich: "7d",
      von: "2026-12-03",
      bis: "2026-12-10",
      index_einheit: "Ventilstunden-%",
      tage: [],
    }),
  );
  await page.route(/.*\/api\/v1\/analyse\/tipps(\?.*)?$/, (r: Route) =>
    json(r, {
      tipps: [],
      hoechstzahl: 3,
      min_tage_folge: 3,
      berechnet_am: "2026-12-10T06:00:00Z",
    }),
  );
  await page.route("**/api/v1/dashboard/kpi", (r: Route) =>
    r.fulfill({ status: 500, body: "" }),
  );
  await page.route(
    "**/api/v1/integrations/occupancy-import/log",
    (r: Route) => r.fulfill({ status: 500, body: "" }),
  );
  await page.route(
    /.*\/api\/v1\/analyse\/auffaelligkeiten(\?.*)?$/,
    (r: Route) => json(r, stand(zusatz)),
  );
  await page.goto("/analyse");
  await page.getByTestId("analyse-reiter-auffaelligkeiten").click();
}

test.describe("Analyse: Hinweis auf die ungeregelten Tage", () => {
  test("der Hinweis nennt das Datum aus der Konfiguration", async ({
    page,
  }) => {
    await oeffneAnalyse(page);

    const hinweis = page.getByTestId("auffaelligkeiten-steuerungs-hinweis");
    await expect(hinweis).toBeVisible();
    // Deutsches Datumsformat, aus der Antwort und nicht im Text getippt.
    await expect(hinweis).toContainText("10.12.2026");
    await expect(hinweis).toContainText("eingeschränkt aussagekräftig");
  });

  test("ohne betroffene Tage erscheint er nicht", async ({ page }) => {
    // Die Mutationsprobe: derselbe Aufbau, nur `daten_vor_steuerung`
    // falsch. Ein Hinweis, der stehen bleibt, nachdem er nicht mehr
    // stimmt, wird beim nächsten Lesen als Befund genommen (§5.77).
    await oeffneAnalyse(page, { daten_vor_steuerung: false });
    await expect(page.getByTestId("auffaelligkeiten-wartend")).toBeVisible();
    await expect(
      page.getByTestId("auffaelligkeiten-steuerungs-hinweis"),
    ).toHaveCount(0);
  });

  test("Regel 7 nennt ihren eigenen Grund, nicht das Wetter", async ({
    page,
  }) => {
    await oeffneAnalyse(page);

    const wartend = page.getByTestId("auffaelligkeiten-wartend");
    await expect(wartend).toContainText("urteilt wieder ab 24.12.2026");
    // Die Wetter-Regel daneben behält ihre Zahlen — beide Gründe stehen
    // in einer Liste, und der Unterschied ist der Satz.
    await expect(wartend).toContainText("5 von 14 Tagen");
  });
});

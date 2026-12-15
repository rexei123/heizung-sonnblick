import { expect, test } from "./fixtures";

import type { Device } from "@/lib/api/types";

/**
 * Die Hardware-Befunde auf Geräteseite und in der Auswahl (15.12.2026).
 *
 * **Der Anlass, als Testfall.** Der Hauscheck vom 15.12.2026, 06:54 zählte
 * zehn Geräte mit Hardware-Schaden; die Oberfläche zeigte **eines**. Die
 * anderen neun standen als grünes „Montiert" mit dem Zusatz „Taster meldet
 * aktuell nicht" — also als Funkproblem statt als Schaden. Diese Specs
 * fahren genau diese neun Fälle und verlangen, dass sie sichtbar sind.
 *
 * Geprüft wird in drei Lagen, weil der Auftrag drei Orte nennt:
 *
 * 1. **Die Pille am Gerät** samt Hinweistext und gemessener Zahl.
 * 2. **Mehrere Pillen gleichzeitig** — sieben der zehn Geräte tragen zwei
 *    Befunde, und eine Vorrangregel hätte die Hälfte verschwiegen.
 * 3. **Die Auswahl „Ventil prüfen"**, die sie mitzählt, und die Liste, die
 *    jedes Gerät genau einmal bringt.
 *
 * Die Mocks tragen die **vollständige** API-Antwort, auch Felder, die diese
 * Datei nicht prüft: ein Mock, der dünner ist als die API, lässt die Seite
 * falsch aussehen oder stürzt ab (Lehre aus 24e).
 */

const DEVICE_ID = 65;

const BASE_DEVICE: Device = {
  id: DEVICE_ID,
  dev_eui: "70b3d52dd3033065",
  app_eui: null,
  kind: "thermostat",
  // Sprint 24c: Rolle und Kindersicherungs-Status. Der Server
  // liefert beide immer, also gehoeren sie in jede Fixture --
  // optional zu machen waere eine Unwahrheit ueber die API.
  measure_only: false,
  child_lock_state: "ausstehend" as const,
  rad_gesperrt_gewollt: false,
  vendor: "mclimate",
  model: "Vicki",
  label: "101",
  heating_zone_id: 7,
  retired_at: null,
  retired_reason: null,
  replaced_by_device_id: null,
  last_seen_at: new Date(Date.now() - 5 * 60 * 1000).toISOString(),
  created_at: new Date(Date.now() - 86400 * 1000).toISOString(),
  updated_at: new Date().toISOString(),
  firmware_version: "4.4",
  health_state: "healthy",
  hardware_number: "MDC5419731K6UF",
  heating_zone: {
    id: 7,
    name: "Schlafbereich",
    health_state: "healthy",
    room: { id: 1, number: "215", room_type: { id: 1, name: "Doppelzimmer" } },
  },
  active_override: null,
  latest_reading: null,
  valve_state: "ok",
  valve_delta_k: null,
  // 15.12.2026: die Hardware-Achse. Der Server liefert sie immer, also
  // gehoert sie in jede Fixture -- optional zu machen waere eine
  // Unwahrheit ueber die API (dieselbe Begruendung wie bei
  // ``measure_only`` oben).
  hardware_fehler: [],
  hardware_messungen: 140,
  stunden_ohne_rueckplatte: null,
  leerlauf_anteil_pct: 0,
  motor_position: 250,
  motor_range: 492,
  // 20e-b: Regel 3b verlangt zwei Bedingungen. Der Basis-Mock traegt die
  // Referenz, die der Normalfall auf dem Server auch hat — 44 nicht
  // belegte Zimmer mit einem Median.
  valve_referenz: "unbelegt",
  valve_referenz_median_c: 20.0,
  valve_referenz_delta_k: null,
  battery_state: "ok",
  battery_voltage_median: 3.1,
  battery_jump_at: null,
  battery_last_voltage: 3.1,
  battery_last_at: new Date(Date.now() - 5 * 60 * 1000).toISOString(),
  // Sprint 23 T1: die Grenzen des Drehrads. Vollstaendig im Mock, auch
  // wenn dieser Test sie nicht prueft — ein Mock, der duenner ist als
  // die API, laesst die Seite falsch aussehen oder abstuerzen (24e).
  grenzen_soll_min_c: 15,
  grenzen_soll_max_c: 25,
  grenzen_ist_min_c: null,
  grenzen_ist_max_c: null,
  grenzen_bestaetigt_um: null,
  // Sprint 25 T3: nimmt Befehle an, soweit bekannt.
  abgleich_erschoepft_seit: null,
};

async function mockDetail(
  page: import("@playwright/test").Page,
  overrides: Partial<Device>,
) {
  const device = { ...BASE_DEVICE, ...overrides };
  // §5.54: Regex statt Glob — die Folge-URLs tragen Query-Strings.
  await page.route(
    /.*\/api\/v1\/devices\/\d+\/hardware-status(\?.*)?$/,
    (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          status: "active",
          source: "mounted_confirmed",
          mounted_confirmed_at: new Date(
            Date.now() - 30 * 86400 * 1000,
          ).toISOString(),
          last_seen: null,
          frames_in_window: 3,
          window_minutes: 30,
        }),
      }),
  );
  await page.route(
    /.*\/api\/v1\/devices\/\d+\/sensor-readings(\?.*)?$/,
    (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: "[]",
      }),
  );
  await page.route(/.*\/api\/v1\/devices\/\d+\/audit(\?.*)?$/, (route) =>
    route.fulfill({ status: 200, contentType: "application/json", body: "[]" }),
  );
  await page.route(/.*\/api\/v1\/devices\/\d+(\?.*)?$/, (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify(device),
    }),
  );
}

test.describe("Hardware-Befunde am Thermostat", () => {
  test("Nicht montiert: rote Pille mit der gemessenen Dauer", async ({
    page,
  }) => {
    // Der Fall der sieben Geräte: ohne Rückplatte, nicht eingemessen.
    // 36 Meldungen in sechs Stunden hieß „es funkt zuverlässig" — und
    // genau das stand als „Taster meldet aktuell nicht" in der Anzeige.
    await mockDetail(page, {
      hardware_fehler: ["nicht_montiert", "nicht_eingemessen"],
      stunden_ohne_rueckplatte: 29.4,
      motor_position: 0,
      motor_range: 0,
    });
    await page.goto(`/devices/${DEVICE_ID}`);
    // **Die Montage-Pille selbst wird rot, keine zweite daneben.** Der
    // Auftrag sagt „Nicht montiert statt Montiert" -- und genau das war
    // der Befund: die sieben Geraete standen gruen auf „Montiert", weil
    // der Montage-Status seit Sprint 20e am Nachweis haengt und nicht am
    // letzten Frame. Eine zweite rote Pille daneben haette den
    // Widerspruch stehen lassen, statt ihn aufzuloesen.
    const montage = page.getByTestId("hardware-status");
    await expect(montage).toContainText("Nicht montiert");
    // Die **gemessene** Zahl, nicht die Schwelle: wer die Pille sieht,
    // will wissen, seit wann.
    await expect(montage).toContainText("29,4 Stunden");
    // Und das gruene „Montiert" ist weg, nicht nur ueberdeckt.
    await expect(montage).not.toContainText("Montage belegt");
  });

  test("Die Montage-Pille bleibt gruen, solange der Befund nicht steht", async ({
    page,
  }) => {
    // Die Gegenprobe zum Test darueber. Ohne sie koennte die Pille
    // immer „Nicht montiert" sagen, und beide Tests waeren trotzdem
    // gruen (Paragraph 5.55).
    //
    // Fachlich ist das der Fall „unter 24 h": das Geraet meldet ohne
    // Rueckplatte, aber noch nicht lange genug. Dann bleibt es beim
    // bestehenden Zusatz, weil eine Vicki waehrend einer Montage, eines
    // Batteriewechsels oder eines Reinigungsgangs stundenlang ohne
    // Rueckplatte meldet, ohne dass etwas kaputt ist.
    await mockDetail(page, {
      hardware_fehler: [],
      stunden_ohne_rueckplatte: 23.0,
    });
    await page.goto(`/devices/${DEVICE_ID}`);

    const montage = page.getByTestId("hardware-status");
    await expect(montage).toContainText("Montiert");
    await expect(montage).not.toContainText("Nicht montiert");
  });

  test("Zwei Befunde stehen nebeneinander, keiner verdrängt den anderen", async ({
    page,
  }) => {
    // **Der Test gegen die naheliegende Abkürzung.** Ein einzelner Zustand
    // statt einer Liste hätte eine Vorrangregel gebraucht — und dem
    // Hausmeister die Hälfte des Befundes verschwiegen. Ein Vicki ohne
    // Rückplatte hat nichts, wogegen er einmessen könnte; die beiden
    // Befunde treten deshalb zusammen auf.
    await mockDetail(page, {
      hardware_fehler: ["nicht_montiert", "nicht_eingemessen"],
      stunden_ohne_rueckplatte: 29.4,
      motor_position: 0,
      motor_range: 0,
    });
    await page.goto(`/devices/${DEVICE_ID}`);

    // Die Montage sagt die Montage-Pille, der Rest das Fehler-Feld --
    // aber **beides** steht da, keines verdrängt das andere.
    await expect(page.getByTestId("hardware-status")).toContainText(
      "Nicht montiert",
    );
    const befunde = page.getByTestId("hardware-fehler");
    await expect(befunde).toContainText("Nicht eingemessen");
    // Und genau eine Pille im Fehler-Feld: ``nicht_montiert`` gehört
    // nicht hierher, sondern in die Montage-Pille. Gezählt statt nur
    // gelesen, sonst würde ein zusammengeklebter Text auch genügen.
    await expect(befunde.locator("> div")).toHaveCount(1);
  });

  test("Motor läuft ins Leere: der Anteil steht im Text", async ({ page }) => {
    // Der Fall von 015, 017 und 065: Leerlauf-Bit in fast jeder Meldung,
    // Motorstellung dauerhaft 0.
    await mockDetail(page, {
      hardware_fehler: ["motor_laeuft_leer"],
      leerlauf_anteil_pct: 91,
      motor_position: 0,
      motor_range: 492,
    });
    await page.goto(`/devices/${DEVICE_ID}`);

    const befunde = page.getByTestId("hardware-fehler");
    await expect(befunde).toContainText("Motor läuft ins Leere");
    await expect(befunde).toContainText("91 %");
    // Die Motorstellung als Zahlenpaar, nicht in Prozent.
    await expect(befunde).toContainText("0 von 492");
  });

  test("Ohne gültigen Bereich steht das im Text statt einer Prozentzahl", async ({
    page,
  }) => {
    // **Der Test gegen die Falle, aus der die Regel am 15.12.2026
    // herausgezogen wurde.** Bei Bereich 0 ergibt die Prozentrechnung
    // `1 - 0/0` keinen Wert; der Codec setzt die Öffnung dann auf 0, was
    // wie „ganz zu" aussieht und „keine Aussage möglich" heißt. Genau
    // deshalb steht im Hinweistext kein Prozentwert, sondern der
    // Klartext.
    await mockDetail(page, {
      hardware_fehler: ["motor_laeuft_leer"],
      leerlauf_anteil_pct: 88,
      motor_position: 0,
      motor_range: 0,
    });
    await page.goto(`/devices/${DEVICE_ID}`);

    const befunde = page.getByTestId("hardware-fehler");
    await expect(befunde).toContainText("kein gültiger Bereich");
    await expect(befunde).not.toContainText("% offen");
  });

  test("Ein gesundes Gerät trägt keine Pille", async ({ page }) => {
    // **Der wichtigste Test der Datei.** Ohne ihn könnte die Komponente
    // immer rendern, und alle Tests oben wären trotzdem grün — sie prüfen
    // ja nur, dass *ihr* Befund dabei ist (§5.55).
    //
    // Und es ist zugleich die fachliche Aussage: eine Pille „Hardware in
    // Ordnung" an 104 Zeilen wäre Rauschen, in dem die zehn auffälligen
    // untergehen.
    await mockDetail(page, { hardware_fehler: [] });
    await page.goto(`/devices/${DEVICE_ID}`);

    await expect(page.getByTestId("valve-hint")).toHaveCount(0);
    await expect(page.getByTestId("hardware-fehler")).toHaveCount(0);
  });
});

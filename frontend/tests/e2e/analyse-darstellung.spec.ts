import { test, expect, type Page, type Route } from "./fixtures";

/**
 * Darstellung im Reiter Analyse und in der Tipps-Kachel (10.12.2026).
 *
 * Der Betreiber hat die Produktion durchgesehen und acht Punkte
 * gemeldet. Dieser Test prüft die sichtbare Seite davon — also genau
 * das, was ein Mensch dort liest:
 *
 * 1. **Echte Umlaute.** Geprüft am **gerenderten Text**, nicht an der
 *    Quelle: in `.tsx` stehen Bezeichner (`auffaelligkeiten`,
 *    `zurueckholen`, `hoechstzahl`), und ein Wächter über die Datei
 *    müsste sie alle ausnehmen. Der DOM-Text enthält nur, was sichtbar
 *    ist — das ist die richtige Stelle für diese Frage. Den Wächter über
 *    die **Befundtexte** (Backend) und das **Handbuch** hat
 *    `backend/tests/test_analyse_darstellung.py`.
 * 2. **Dezimalkomma.** Dieselbe Prüfung auf dem gerenderten Text: eine
 *    Ziffer, ein Punkt, eine Ziffer ist ein Fehlschlag. Datumsangaben
 *    sind über die Form ausgenommen (zwei Punkte).
 * 3. **Keine technischen Feldzeilen.** Die Antwort trägt `zahlen`
 *    weiter (CSV und API brauchen sie); die Karte zeigt sie nicht. Der
 *    Mock schickt deshalb ausdrücklich `faktor` und `median_vorlauf_h`
 *    mit — ein Test mit leerem `zahlen` wäre grün, ohne etwas zu prüfen
 *    (§5.55).
 * 4. **Das × oben rechts**, mit Tooltip, und **kein** Knopf mit dem Wort
 *    „Wegklicken" mehr zwischen Befund und Vorschlag.
 * 5. **Die Erklärtexte hinter dem ⓘ**, in Karte und Kachel — und sie
 *    müssen sich öffnen lassen. Ein Hinweis, der nur die Maus kennt,
 *    war der Befund aus §5.57.
 * 6. **„Sammelt Daten"** sagt, worauf gewartet wird.
 * 7. **Zahl und Liste stimmen überein.** Der Mock bildet den gemeldeten
 *    Fall nach: elf Zimmer als Grundmenge, zwei in der Liste.
 *
 * **Die Mocks tragen Decimal-Felder als Strings**, weil Pydantic sie so
 * schickt (der Vorfall vom 07.10.2026).
 */

/**
 * `ae`/`oe`/`ue` als Umlaut-Ersatz — dieselbe Einschränkung wie im
 * Backend-Wächter: nicht hinter einem Vokal und nicht hinter `q`, sonst
 * trifft das Muster „Quelle", „neuer", „teuer" und „Steuerung".
 */
const UMLAUT_ERSATZ =
  /[A-Za-zÄÖÜäöüß]*(?:(?<![A-Za-zÄÖÜäöüß])[AOU]e|(?<![aeiouqAEIOUQ])(?:ae|oe|ue))[A-Za-zÄÖÜäöüß]*/g;

/** `ss` statt `ß` braucht eine Wortliste (die Vokallänge entscheidet). */
const SS_ERSATZ =
  /\b(?:gross\w*|groess\w*|schliess\w*|heiss\w*|Mass|Masse|Strasse\w*|aussen\w*|Aussen\w*|draussen|weiss\w*|Fuss\w*|fliess\w*)\b/g;

/** Datumsangaben: „05.12.", „01.12.2026". Werden vor der Prüfung entfernt. */
const DATUM = /\b\d{1,2}\.\d{1,2}\.(?:\d{2,4})?/g;

/** Eine Ziffer, ein Punkt, eine Ziffer — nachdem die Daten heraus sind. */
const DEZIMALPUNKT = /\d\.\d/;

/**
 * Ob im Text ein Dezimalpunkt steht.
 *
 * Die Datumsangaben müssen **vorher** heraus und nicht per Blick nach
 * vorn ausgenommen werden: „01.12.2026" enthält mit „2.2" eine Gruppe,
 * die von einer Dezimalzahl nicht zu unterscheiden ist, solange man nur
 * drei Zeichen ansieht. Die erste Fassung dieses Tests ist genau daran
 * falsch angeschlagen.
 */
function hatDezimalpunkt(text: string): boolean {
  return DEZIMALPUNKT.test(text.replace(DATUM, " "));
}

const ECHTE_WOERTER = new Set([
  "aktuell",
  "aktuelle",
  "aktuellen",
  "aktueller",
  "aktuelles",
  "manuell",
  "manuelle",
  "manuellen",
  "manueller",
  "zuerst",
]);

function ersatzschreibungen(text: string): string[] {
  const treffer = [
    ...(text.match(UMLAUT_ERSATZ) ?? []),
    ...(text.match(SS_ERSATZ) ?? []),
  ];
  return [...new Set(treffer.filter((w) => !ECHTE_WOERTER.has(w.toLowerCase())))];
}

/**
 * Eine Gruppen-Karte mit Zahlen-Dict und dem gemeldeten Zahl/Liste-Fall.
 *
 * `zimmer_gesamt: 11` bei zwei Einträgen in `betroffene`: genau die
 * Konstellation, die auf Produktion „11 Zimmer" sagte und acht listete.
 */
const FALL_GRUPPE = {
  regel: "richtung_friert",
  schluessel: "richtung_friert:N",
  nummer: 5,
  titel: "Nordseite friert",
  befund:
    "Auf der Nordseite haben Gäste in 2 von 11 belegten Zimmern " +
    "hochgedreht, zusammen 23 Mal; auf der Südseite in 1 von 9 Zimmern " +
    "5 Mal — das 4,2-fache je Zimmer.",
  vorschlag: {
    text:
      "Soll der betroffenen Zimmer anheben — sie stehen unten als Links. " +
      "Nicht den hausweiten Wert: sonst wird die Südseite mitgeheizt, " +
      "die ihn nicht braucht.",
    ziel: "Soll je Zimmer",
    alt: null,
    neu: null,
    ziel_art: null,
    ziel_id: null,
  },
  kategorie: "komfort",
  umfang: "gruppe",
  zimmer: 2,
  zimmer_gesamt: 11,
  anteil_pct: 18,
  tage_in_folge: 4,
  betroffene: [
    { text: "101", room_id: 7 },
    { text: "102", room_id: 8 },
  ],
  // **Bleibt in der Antwort und darf nicht in der Karte stehen.**
  zahlen: { faktor: "4.2", rate_hier: "2.00", median_vorlauf_h: "8.00" },
  posten: [],
  weggeklickt: false,
  weggeklickt_am: null,
  wieder_seit: null,
  tipp_faehig: true,
};

const AUFFAELLIG = {
  von: "2026-12-01",
  bis: "2026-12-07",
  fenster_tage: 7,
  zimmer_gesamt: 30,
  min_zimmer: 5,
  min_anteil_pct: "20",
  // S1 vom 10.12.2026: Pflichtfeld im Zod-Schema. Hier bewusst ein
  // Datum **vor** `von`, damit der Hinweis in diesen Mocks nicht
  // erscheint und die Zusicherungen dieser Dateien unberuehrt bleiben.
  steuerung_aktiv_ab: "2026-01-01",
  daten_vor_steuerung: false,
  auffaelligkeiten: [FALL_GRUPPE],
  wartend: [
    {
      schluessel: "kaelte_hoch",
      nummer: 6,
      titel: "Bei Kälte wird mehr hochgedreht",
      tage_vorhanden: 5,
      tage_noetig: 14,
    },
  ],
  weggeklickt_gesamt: 0,
  berechnet_am: "2026-12-07T13:37:00Z",
};

const TIPPS = {
  tipps: [
    {
      regel: FALL_GRUPPE.regel,
      schluessel: FALL_GRUPPE.schluessel,
      nummer: 5,
      titel: FALL_GRUPPE.titel,
      befund: FALL_GRUPPE.befund,
      vorschlag: FALL_GRUPPE.vorschlag,
      kategorie: "komfort",
      zimmer: 2,
      anteil_pct: 18,
      tage_in_folge: 4,
    },
  ],
  hoechstzahl: 3,
  min_tage_folge: 3,
  berechnet_am: "2026-12-07T13:37:00Z",
};

const HAUS_LEER = {
  bereich: "7d",
  von: "2026-12-01",
  bis: "2026-12-07",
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

async function mock(page: Page) {
  await page.route(/.*\/api\/v1\/analyse\/haus(\?.*)?$/, (r: Route) =>
    json(r, HAUS_LEER),
  );
  // Die Kacheln des Dashboards, die hier nicht geprueft werden: 500 statt
  // Durchlass. Eine ungemockte Anfrage laeuft sonst in das Proxy-Ziel
  // (`tests/proxy-ziel.ts`) und der Fehlschlag sieht wie ein Netzfehler
  // aus, nicht wie ein fehlender Mock.
  await page.route("**/api/v1/dashboard/kpi", (r: Route) =>
    r.fulfill({ status: 500, body: "" }),
  );
  await page.route(
    "**/api/v1/integrations/occupancy-import/log",
    (r: Route) => r.fulfill({ status: 500, body: "" }),
  );
  await page.route(/.*\/api\/v1\/analyse\/tipps(\?.*)?$/, (r: Route) =>
    json(r, TIPPS),
  );
  await page.route(
    /.*\/api\/v1\/analyse\/auffaelligkeiten\/(wegklicken|zurueckholen)$/,
    (r: Route) => r.fulfill({ status: 204, body: "" }),
  );
  await page.route(
    /.*\/api\/v1\/analyse\/auffaelligkeiten(\?.*)?$/,
    (r: Route) => json(r, { stand: AUFFAELLIG }),
  );
}

/**
 * Die Rolle als echte `/auth/me`-Antwort.
 *
 * Die Kachel ist `require_admin` und prueft das Recht **vor** dem Abruf.
 * Ein gesetztes Flag waere meine Annahme ueber den Rollenwert statt
 * dessen Ausgabe (dieselbe Begruendung wie in
 * `analyse-auffaelligkeiten.spec.ts`).
 */
async function alsBetreiber(page: Page) {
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
}

async function oeffneReiter(page: Page) {
  await mock(page);
  await page.goto("/analyse");
  await page.getByTestId("analyse-reiter-auffaelligkeiten").click();
  await expect(page.getByTestId("auffaelligkeit")).toHaveCount(1);
}

test.describe("Analyse: Darstellung", () => {
  test("der sichtbare Text trägt Umlaute und Dezimalkomma", async ({
    page,
  }) => {
    await oeffneReiter(page);

    const text =
      (await page.getByTestId("analyse-auffaelligkeiten").innerText()) ?? "";
    expect(ersatzschreibungen(text), text).toEqual([]);
    expect(hatDezimalpunkt(text), text).toBe(false);
    // Die Gegenprobe zum Wächter selbst: er muss anschlagen können.
    expect(ersatzschreibungen("Gaeste auf der Suedseite")).toEqual([
      "Gaeste",
      "Suedseite",
    ]);
  });

  test("die Karte zeigt keine technischen Feldzeilen", async ({ page }) => {
    await oeffneReiter(page);

    const karte = page.getByTestId("auffaelligkeit");
    await expect(page.getByTestId("auffaelligkeit-zahlen")).toHaveCount(0);
    // Die drei Schlüssel, die der Betreiber aufgezählt hat — sie stehen
    // in der Antwort (siehe `FALL_GRUPPE.zahlen`) und dürfen hier nicht
    // ankommen.
    for (const feld of ["faktor", "rate hier", "median vorlauf h"]) {
      await expect(karte).not.toContainText(feld);
    }
    // Was wichtig ist, steht im Befundtext — auch die 4,2.
    await expect(karte).toContainText("das 4,2-fache");
  });

  test("das × klickt weg, und der große Knopf ist weg", async ({ page }) => {
    await oeffneReiter(page);

    const karte = page.getByTestId("auffaelligkeit");
    const kreuz = karte.getByTestId("auffaelligkeit-wegklicken");
    await expect(kreuz).toHaveAttribute("title", "Wegklicken");
    await expect(kreuz).toHaveAttribute(
      "aria-label",
      `„${FALL_GRUPPE.titel}“ wegklicken`,
    );
    // Mutationsprobe: der alte Knopf trug das Wort als sichtbaren Text.
    // Ohne diese Zeile bliebe der Test grün, wenn ihn jemand wieder
    // einbaut.
    await expect(kreuz).toHaveText("close");
    await expect(karte).not.toContainText("Wegklicken");

    await kreuz.click();
    // Der Fall verschwindet, weil die Antwort danach neu gelesen wird;
    // geprüft ist hier nur, dass der Klick ankommt und nichts bricht.
    await expect(page.getByTestId("auffaelligkeiten-stand")).toBeVisible();
  });

  test("die Schranke steht hinter dem ⓘ und lässt sich öffnen", async ({
    page,
  }) => {
    await oeffneReiter(page);

    const knopf = page.getByTestId("auffaelligkeiten-schranke");
    await expect(knopf).toHaveAttribute("aria-expanded", "false");
    await expect(knopf).toHaveAttribute(
      "title",
      "Ab wann eine Gruppen-Regel meldet",
    );
    await expect(page.getByTestId("auffaelligkeiten-schranke-text")).toHaveCount(
      0,
    );

    await knopf.click();
    await expect(knopf).toHaveAttribute("aria-expanded", "true");
    const text = page.getByTestId("auffaelligkeiten-schranke-text");
    // Die Zahlen kommen aus der Antwort, nicht aus dem Text (§5.77).
    await expect(text).toContainText("5 Zimmern");
    await expect(text).toContainText("20 %");

    // Und wieder zu: ein Hinweis, der sich nicht schließen lässt, ist ein
    // Absatz mit Zwischenschritt.
    await knopf.click();
    await expect(page.getByTestId("auffaelligkeiten-schranke-text")).toHaveCount(
      0,
    );
  });

  test("Sammelt Daten sagt, worauf gewartet wird", async ({ page }) => {
    await oeffneReiter(page);

    const wartend = page.getByTestId("auffaelligkeiten-wartend");
    await expect(wartend).toContainText(
      "Bei Kälte wird mehr hochgedreht — wartet auf Wetterdaten: 5 von 14 Tagen",
    );
    // Der gestrichene Satz.
    await expect(wartend).not.toContainText("alles in Ordnung");
    await expect(wartend).not.toContainText("sagen nichts");
  });

  test("Zahl und Liste widersprechen sich nicht", async ({ page }) => {
    await oeffneReiter(page);

    const betroffene = page.getByTestId("auffaelligkeit-betroffene");
    // Zwei Einträge, zwei im Text. Die 11 ist die Grundmenge und steht
    // im Befundsatz, nicht neben der Liste.
    await expect(betroffene).toContainText("Betrifft (2 Zimmer)");
    await expect(betroffene).toContainText("101");
    await expect(betroffene).toContainText("102");
    await expect(betroffene).not.toContainText("von 11");
    await expect(page.getByTestId("auffaelligkeit")).toContainText(
      "2 von 11 belegten Zimmern",
    );
  });

  test("die Kachel trägt dasselbe × und denselben ⓘ", async ({ page }) => {
    await mock(page);
    await alsBetreiber(page);
    await page.goto("/");

    const kachel = page.getByTestId("tipps-kachel");
    await expect(kachel).toBeVisible();

    const kreuz = kachel.getByTestId("tipps-kachel-wegklicken");
    await expect(kreuz).toHaveAttribute("title", "Wegklicken");
    await expect(kachel).not.toContainText("Wegklicken");

    const knopf = kachel.getByTestId("tipps-kachel-erklaerung");
    await expect(
      page.getByTestId("tipps-kachel-erklaerung-text"),
    ).toHaveCount(0);
    await knopf.click();
    const text = page.getByTestId("tipps-kachel-erklaerung-text");
    await expect(text).toContainText("Höchstens 3");
    await expect(text).toContainText("3 Tagen in Folge");

    const sichtbar = (await kachel.innerText()) ?? "";
    expect(ersatzschreibungen(sichtbar), sichtbar).toEqual([]);
    expect(hatDezimalpunkt(sichtbar), sichtbar).toBe(false);
  });

  /**
   * Bilder zum Ansehen — kein Pixelvergleich.
   *
   * `toHaveScreenshot` waere die naheliegende Form und hier die falsche:
   * ein Pixelvergleich braucht ein eingechecktes Vorbild, und das ist auf
   * einem anderen Rechner mit anderen Schriften rot, ohne dass sich etwas
   * geaendert hat. Was der Betreiber hier wollte, ist **sehen**, wie es
   * aussieht; dafuer reichen die Bilder im Bericht (und als Datei unter
   * `test-results/screens/`, die der Lauf selbst schreibt).
   */
  test("Bilder von Karte und Kachel", async ({ page }, testInfo) => {
    const bild = async (ort: ReturnType<Page["getByTestId"]>, name: string) => {
      const body = await ort.screenshot({
        path: `test-results/screens/${name}.png`,
      });
      await testInfo.attach(name, { body, contentType: "image/png" });
    };

    await oeffneReiter(page);
    // Aufgeklappt, damit das Bild auch den Hinweis zeigt.
    await page.getByTestId("auffaelligkeiten-schranke").click();
    await bild(page.getByTestId("auffaelligkeit"), "analyse-karte");
    await bild(page.getByTestId("analyse-auffaelligkeiten"), "analyse-liste");

    await alsBetreiber(page);
    await page.goto("/");
    const kachel = page.getByTestId("tipps-kachel");
    await expect(kachel).toBeVisible();
    await kachel.getByTestId("tipps-kachel-erklaerung").click();
    await bild(kachel, "tipps-kachel");
  });
});

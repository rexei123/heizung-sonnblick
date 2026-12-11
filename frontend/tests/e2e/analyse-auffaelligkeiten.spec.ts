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
 * 5. Die Kachel ist **admin-only**: beim Mitarbeiter ist sie **gar nicht
 *    da** — kein Rahmen, keine Überschrift, kein Hinweis —, und die
 *    Anfrage geht nicht hinaus. Am 08.12.2026 stand hier kurz ein
 *    Hinweis „Tipps sehen nur Administratoren"; der Betreiber hat ihn am
 *    09.12.2026 gestrichen, die Entscheidung vom 05.12. steht. Geprüft
 *    wird deshalb auch, dass dieser Satz **nicht** erscheint — sonst
 *    bliebe der Test grün, wenn ihn jemand wieder einbaut. Beide Rollen
 *    ausdrücklich, nicht über den Standard der Hülle (`fixtures.ts`).
 * 6. **„Einstellung öffnen" führt auf die Seite, die die Antwort nennt** —
 *    geprüft am `href`, nicht am Text. Ein Knopf mit richtiger
 *    Beschriftung und falschem Ziel sieht gut aus und ist der Fehler.
 *    Ohne Marke gibt es **keinen** Knopf, nicht einen tauben.
 * 7. Die **betroffenen Zimmer** sind Links, wo die Antwort eine `room_id`
 *    mitschickt, und bleiben Text, wo nicht. Angezeigt wird in beiden
 *    Fällen die Nummer.
 * 8. Die Kachel klickt **denselben Zahlenstand** weg wie der Reiter — eine
 *    zweite Nutzlast wäre ein zweites Wiederkommen.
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
    // Eine Gruppen-Regel zeigt auf die Raumtypen-Seite, ohne Kennung.
    ziel_art: "raumtypen",
    ziel_id: null,
  },
  kategorie: "komfort",
  umfang: "gruppe",
  zimmer: 2,
  zimmer_gesamt: 2,
  anteil_pct: 100,
  tage_in_folge: 4,
  /**
   * Mit Absicht gemischt: 201 hat eine Kennung, 202 nicht.
   *
   * Beides kommt im Betrieb vor — ein Zimmer, das seit dem Messen
   * umbenannt wurde, steht in den Messwerten noch unter der alten Nummer
   * und ist in der Zimmerliste des Fensters nicht mehr zu finden. Der Test
   * prüft damit beide Zweige in einer Karte.
   */
  betroffene: [
    { text: "201", room_id: 7 },
    { text: "202", room_id: null },
  ],
  zahlen: { drehungen: "6", dominanz_pct: "100", median_delta_k: "1.0" },
  // Eine Gruppen-Regel hat keine Posten: der Befund ist selbst die
  // Aussage ueber viele Zimmer (09.12.2026).
  posten: [],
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
    // Ein verstopfter Heizkörper ist ein **Gerät**, mit Kennung.
    ziel_art: "geraet",
    ziel_id: 11,
  },
  kategorie: "technik",
  umfang: "geraet",
  zimmer: 1,
  zimmer_gesamt: null,
  anteil_pct: null,
  tage_in_folge: null,
  betroffene: [{ text: "204", room_id: 12 }],
  zahlen: { anteil_limit_pct: "62" },
  posten: [],
  weggeklickt: false,
  weggeklickt_am: null,
  wieder_seit: null,
  tipp_faehig: false,
};

/**
 * Eine Regel, die keine Einstellung meint: die Heizkurve steht am Kessel.
 *
 * Der Fall gehört in die Liste, weil er der einzige ist, der die
 * **Abwesenheit** des Knopfes prüfbar macht. Ohne ihn wäre „es gibt
 * keinen Knopf ohne Marke" eine Behauptung über Code, den kein Test
 * ausführt.
 */
const FALL_OHNE_KNOPF = {
  ...FALL_OHNE_PAAR,
  regel: "ventile_zu_warm",
  schluessel: "ventile_zu_warm:haus",
  nummer: 16,
  titel: "Ventile sind zu, Zimmer trotzdem zu warm",
  vorschlag: {
    text: "Heizkurve senken (Installateur).",
    ziel: "Heizkurve",
    alt: null,
    neu: null,
    ziel_art: null,
    ziel_id: null,
  },
  betroffene: [{ text: "301", room_id: null }],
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
/**
 * Die Sammelkarte: **eine** Karte, sieben Zimmer darunter (09.12.2026).
 *
 * Am Produktivstand standen hier 23 solche Karten mit demselben Satz.
 * Geprueft wird deshalb beides: dass der Titel die Zahl nennt, und dass
 * die Zimmer aufklappbar darunter stehen — mit ihren eigenen Zahlen und
 * in der Reihenfolge, die das Backend geschickt hat.
 *
 * Das letzte Zimmer hat **keine** Kennung. Auch eine Sammelkarte kann ein
 * umbenanntes Zimmer enthalten, und dann ist der Text ein Text.
 */
const FALL_SAMMEL = {
  regel: "frei_ventil_offen",
  schluessel: "frei_ventil_offen:alle",
  nummer: 12,
  titel: "Frei, aber Ventil offen: 7 Zimmer",
  befund:
    "7 von 30 Zimmern im Haus. Am deutlichsten: 104 war 31 Stunden frei, " +
    "das Ventil stand dabei offen.",
  vorschlag: {
    text: "Abreise-Nachlauf pruefen.",
    ziel: null,
    alt: null,
    neu: null,
    ziel_art: null,
    ziel_id: null,
  },
  kategorie: "sparen",
  umfang: "zimmer",
  zimmer: 7,
  zimmer_gesamt: 30,
  anteil_pct: 23,
  tage_in_folge: 3,
  // Leer, weil die Zimmer in `posten` stehen — nicht zweimal.
  betroffene: [],
  zahlen: {},
  posten: [
    { text: "104", room_id: 41, zahlen: { stunden: "31" } },
    { text: "103", room_id: 42, zahlen: { stunden: "22" } },
    { text: "310", room_id: 43, zahlen: { stunden: "19" } },
    { text: "205", room_id: 44, zahlen: { stunden: "14" } },
    { text: "206", room_id: 45, zahlen: { stunden: "12" } },
    { text: "207", room_id: 46, zahlen: { stunden: "9" } },
    { text: "12a", room_id: null, zahlen: { stunden: "8" } },
  ],
  weggeklickt: false,
  weggeklickt_am: null,
  wieder_seit: null,
  tipp_faehig: false,
};

const AUFFAELLIG = {
  von: "2026-11-26",
  bis: "2026-12-05",
  fenster_tage: 9,
  zimmer_gesamt: 30,
  min_zimmer: 6,
  min_anteil_pct: "25",
  // S1 vom 10.12.2026: Pflichtfeld im Zod-Schema. Hier bewusst ein
  // Datum **vor** `von`, damit der Hinweis in diesen Mocks nicht
  // erscheint und die Zusicherungen dieser Dateien unberuehrt bleiben.
  steuerung_aktiv_ab: "2026-01-01",
  daten_vor_steuerung: false,
  auffaelligkeiten: [
    FALL_MIT_PAAR,
    FALL_OHNE_PAAR,
    FALL_OHNE_KNOPF,
    FALL_SAMMEL,
  ],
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
  // Nicht rund und nicht jetzt: eine getippte Uhrzeit in der Oberflaeche
  // waere von einer gelesenen nicht zu unterscheiden.
  berechnet_am: "2026-12-05T13:37:00Z",
};

const AUFFAELLIG_MIT_WEGGEKLICKTEN = {
  ...AUFFAELLIG,
  auffaelligkeiten: [
    FALL_MIT_PAAR,
    FALL_OHNE_PAAR,
    FALL_OHNE_KNOPF,
    FALL_SAMMEL,
    FALL_WEGGEKLICKT,
  ],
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
  berechnet_am: "2026-12-05T13:37:00Z",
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
      // Die Huelle: `{ stand: ... }`. `stand: null` heisst „wird noch
      // gerechnet" und hat seinen eigenen Test weiter unten.
      return json(r, {
        stand: mit ? AUFFAELLIG_MIT_WEGGEKLICKTEN : AUFFAELLIG,
      });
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
    // **Hinter dem ⓘ** seit dem 10.12.2026: zugeklappt steht der Satz
    // nicht da, ein Klick holt ihn. Geprüft wird beides — ein Hinweis,
    // der sich nicht öffnen lässt, wäre schlimmer als ein langer Absatz.
    const schranke = page.getByTestId("auffaelligkeiten-schranke");
    await expect(schranke).toHaveAttribute("aria-expanded", "false");
    await expect(page.getByTestId("auffaelligkeiten-schranke-text")).toHaveCount(
      0,
    );

    await schranke.click();

    const text = page.getByTestId("auffaelligkeiten-schranke-text");
    await expect(text).toContainText("6 Zimmern");
    await expect(text).toContainText("25 %");
    // Die drei Umfänge ohne Schranke werden genannt — sonst sieht die
    // Einzelzimmer-Regel wie ein Verstoß gegen die Schranke aus.
    await expect(text).toContainText("Einzelne Zimmer");
  });

  test("der Stand der Rechnung steht über der Liste", async ({ page }) => {
    await mock(page);
    await oeffne(page);

    // 13:37 UTC ist 14:37 in Europe/Vienna (Winterzeit) — die Oberfläche
    // rechnet um, und der Test prüft das mit, statt die UTC-Zahl zu
    // erwarten (§5.65).
    await expect(page.getByTestId("auffaelligkeiten-stand")).toContainText(
      "Stand: 14:37",
    );
  });

  test("ohne Stand steht da, dass gerechnet wird — nicht, dass nichts ist", async ({
    page,
  }) => {
    await page.route(/.*\/api\/v1\/analyse\/haus(\?.*)?$/, (r: Route) =>
      json(r, HAUS_LEER),
    );
    await page.route(
      /.*\/api\/v1\/analyse\/auffaelligkeiten(\?.*)?$/,
      (r: Route) => json(r, { stand: null }),
    );
    await oeffne(page);

    await expect(
      page.getByTestId("auffaelligkeiten-wird-berechnet"),
    ).toContainText("werden gerade berechnet");
    // Und **nicht** der Satz, der eine Aussage über das Haus macht.
    await expect(page.getByTestId("auffaelligkeiten-leer")).toHaveCount(0);
    await expect(page.getByTestId("auffaelligkeit")).toHaveCount(0);
  });

  test("eine Sammelkarte nennt die Zahl und klappt die Zimmer auf", async ({
    page,
  }) => {
    await mock(page);
    await oeffne(page);

    const sammel = karte(page, "frei_ventil_offen");
    await expect(sammel).toHaveCount(1);
    await expect(sammel).toContainText("Frei, aber Ventil offen: 7 Zimmer");

    // **Zugeklappt als Vorgabe.** Die Zeilen sind im Markup, aber nicht
    // sichtbar — sieben Zeilen im Normalfall wären dasselbe Problem wie
    // sieben Karten.
    const zeilen = sammel.getByTestId("auffaelligkeit-posten-zeile");
    await expect(zeilen.first()).toBeHidden();

    await sammel
      .getByTestId("auffaelligkeit-posten")
      .locator("summary")
      .click();

    await expect(zeilen).toHaveCount(7);
    await expect(zeilen.first()).toBeVisible();
    // Die Reihenfolge kommt aus der Antwort: 31 Stunden oben, 8 unten.
    await expect(zeilen.first()).toContainText("104");
    await expect(zeilen.first()).toContainText("stunden: 31");
    await expect(zeilen.last()).toContainText("12a");

    // Sechs Links, nicht sieben: „12a" hat keine Kennung und bleibt Text.
    await expect(sammel.getByTestId("auffaelligkeit-posten-link")).toHaveCount(
      6,
    );
    await expect(
      sammel.getByTestId("auffaelligkeit-posten-link").first(),
    ).toHaveAttribute("href", "/zimmer/41");
  });

  test("eine Sammelkarte wird als Ganzes weggeklickt", async ({ page }) => {
    const { posts } = await mock(page);
    await oeffne(page);

    await karte(page, "frei_ventil_offen")
      .getByTestId("auffaelligkeit-wegklicken")
      .click();

    await expect.poll(() => posts.length).toBe(1);
    // Der Schlüssel der **Karte**, und der Zimmerstand, der sie
    // wiederkommen lässt — nicht ein einzelnes Zimmer.
    expect(posts[0]).toEqual({
      regel: "frei_ventil_offen",
      schluessel: "frei_ventil_offen:alle",
      zimmer: 7,
      anteil_pct: 23,
    });
  });

  test("eine wartende Regel steht mit Namen da", async ({ page }) => {
    await mock(page);
    await oeffne(page);

    const wartend = page.getByTestId("auffaelligkeiten-wartend");
    await expect(wartend).toContainText("Eine Kältewelle wird überdreht");
    await expect(wartend).toContainText("11 von 30 Tagen");
    // Der Unterschied, um den es geht — seit dem 10.12.2026 in der Zeile
    // selbst und nicht mehr als Absatz darüber („Sie sagen nicht, dass
    // alles in Ordnung ist" hat der Betreiber gestrichen).
    await expect(wartend).toContainText("wartet auf Wetterdaten");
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

  /** Eine Karte über ihre Regel — `data-regel` sitzt auf der Karte selbst. */
  function karte(page: Page, regel: string) {
    return page.locator(
      `[data-testid="auffaelligkeit"][data-regel="${regel}"]`,
    );
  }

  test("der Knopf führt auf die Seite, die die Antwort nennt", async ({
    page,
  }) => {
    /**
     * Geprüft wird das **Ziel**, nicht die Beschriftung.
     *
     * Eine Zuordnung, die „raumtypen" auf `/devices` legt, hat an jeder
     * Karte einen schön benannten Knopf — und führt jedes Mal falsch. Die
     * Marke kommt aus der Antwort, der Pfad aus `lib/analyse/ziel.ts`, und
     * nur der `href` zeigt, dass beide zusammenpassen.
     *
     * Zwei Marken in einem Test, weil die Zuordnung eine Verzweigung ist:
     * eine ohne Kennung (`raumtypen`) und eine mit (`geraet`).
     */
    await mock(page);
    await oeffne(page);

    await expect(
      karte(page, "tags_hoch").getByTestId("auffaelligkeit-einstellung"),
    ).toHaveAttribute("href", "/raumtypen");
    await expect(
      karte(page, "ventil_am_limit").getByTestId("auffaelligkeit-einstellung"),
    ).toHaveAttribute("href", "/devices/11");
  });

  test("ohne Marke in der Antwort gibt es keinen Knopf", async ({ page }) => {
    /**
     * Die Heizkurve steht am Kessel — ein Knopf dorthin ginge ins Leere.
     *
     * Ein tauber oder ausgegrauter Knopf wäre schlimmer als keiner: er
     * sieht aus wie ein Weg (§5.79).
     */
    await mock(page);
    await oeffne(page);

    const ohne = karte(page, "ventile_zu_warm");
    await expect(ohne).toContainText("Ventile sind zu");
    await expect(ohne.getByTestId("auffaelligkeit-einstellung")).toHaveCount(0);
    // Gegenprobe: in derselben Liste gibt es Knöpfe — die Marke
    // entscheidet, nicht die Seite.
    await expect(page.getByTestId("auffaelligkeit-einstellung")).toHaveCount(2);
  });

  test("betroffene Zimmer sind Links, wo die Antwort eine Kennung hat", async ({
    page,
  }) => {
    /**
     * Angezeigt wird die **Nummer**, verlinkt wird die Kennung.
     *
     * 201 hat eine, 202 nicht — und beide stehen in derselben Zeile. Ein
     * Test mit nur einem Zimmer könnte nicht zeigen, dass die Entscheidung
     * je Eintrag fällt und nicht je Karte.
     */
    await mock(page);
    await oeffne(page);

    const betroffene = karte(page, "tags_hoch").getByTestId(
      "auffaelligkeit-betroffene",
    );
    await expect(betroffene).toContainText("201");
    await expect(betroffene).toContainText("202");
    const links = betroffene.getByTestId("auffaelligkeit-zimmer-link");
    await expect(links).toHaveCount(1);
    await expect(links).toHaveText("201");
    await expect(links).toHaveAttribute("href", "/zimmer/7");
  });

  test("der Filter holt die weggeklickten zurück", async ({ page }) => {
    await mock(page);
    await oeffne(page);

    // Ausgeblendet, aber gezählt: der Hinweis sagt, dass etwas fehlt.
    await expect(
      page.getByTestId("auffaelligkeiten-weggeklickt-hinweis"),
    ).toContainText("1 weggeklickt");
    await expect(page.getByTestId("auffaelligkeit")).toHaveCount(4);

    await page.getByTestId("auffaelligkeiten-filter-weggeklickt").click();

    await expect(page.getByTestId("auffaelligkeit")).toHaveCount(5);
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
  function mockDashboard(page: Page): { abrufe: number; posts: unknown[] } {
    const zaehler: { abrufe: number; posts: unknown[] } = {
      abrufe: 0,
      posts: [],
    };
    void page.route("**/api/v1/dashboard/kpi", (r: Route) =>
      r.fulfill({ status: 500, body: "" }),
    );
    void page.route("**/api/v1/integrations/occupancy-import/log", (r: Route) =>
      r.fulfill({ status: 500, body: "" }),
    );
    void page.route(
      /.*\/api\/v1\/analyse\/auffaelligkeiten\/wegklicken$/,
      (r: Route) => {
        zaehler.posts.push(r.request().postDataJSON());
        return r.fulfill({ status: 204, body: "" });
      },
    );
    void page.route(/.*\/api\/v1\/analyse\/tipps$/, (r: Route) => {
      zaehler.abrufe += 1;
      return json(r, TIPPS);
    });
    return zaehler;
  }

  /** Als Betreiber anmelden — die Kachel ist admin-only. */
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

  test("der Betreiber sieht die Angaben und die drei Wege", async ({
    page,
  }) => {
    const zaehler = mockDashboard(page);
    await alsBetreiber(page);
    await page.goto("/");

    const kachel = page.getByTestId("tipps-kachel");
    // Höchstzahl und Tagesgrenze aus der Antwort, nicht getippt — und
    // seit dem 10.12.2026 hinter dem ⓘ (der Absatz war länger als die
    // Tipps darunter).
    await kachel.getByTestId("tipps-kachel-erklaerung").click();
    const erklaerung = page.getByTestId("tipps-kachel-erklaerung-text");
    await expect(erklaerung).toContainText("Höchstens 4");
    await expect(erklaerung).toContainText("mindestens 5 Tagen");
    await expect(kachel).toContainText("Suite wird tagsüber hochgedreht");
    await expect(kachel.getByTestId("tipps-kachel-wertepaar")).toContainText(
      "22,0 °C → 23,0 °C",
    );
    // Die drei Wege der Spezifikation D: Einstellung, Details, Wegklicken.
    await expect(
      kachel.getByTestId("tipps-kachel-einstellung"),
    ).toHaveAttribute("href", "/raumtypen");
    await expect(kachel.getByTestId("tipps-kachel-details")).toHaveAttribute(
      "href",
      "/analyse?unterreiter=auffaelligkeiten",
    );
    await expect(kachel.getByTestId("tipps-kachel-alle")).toHaveAttribute(
      "href",
      "/analyse?unterreiter=auffaelligkeiten",
    );
    /**
     * **Zwei Knöpfe, und keiner von beiden stellt etwas.**
     *
     * Die Spezifikation verbietet die Änderung aus der Kachel. „Kein
     * Knopf" wäre dafür die einfache Prüfung gewesen und ist seit dem
     * 06.12.2026 falsch — es gibt das Wegklicken. Seit dem 10.12.2026 gibt
     * es zusätzlich das ⓘ am Kopf. Gezählt wird deshalb weiter, und zwar
     * genau: zwei, und beide namentlich. Ein Sollwert-Steller würde als
     * dritter auffallen.
     */
    await expect(kachel.getByRole("button")).toHaveCount(2);
    await expect(kachel.getByTestId("tipps-kachel-wegklicken")).toHaveCount(1);
    await expect(kachel.getByTestId("tipps-kachel-erklaerung")).toHaveCount(1);
    // Die Gegenprobe zum Mitarbeiter-Fall: hier geht die Anfrage hinaus.
    expect(zaehler.abrufe).toBeGreaterThan(0);
  });

  test("die Kachel klickt denselben Zahlenstand weg wie der Reiter", async ({
    page,
  }) => {
    /**
     * Dieselbe Nutzlast, derselbe Audit-Eintrag, dasselbe Wiederkommen.
     *
     * Das Wiederkommen hängt am gespeicherten Zahlenstand („+50 Prozent
     * Zimmer oder +20 Punkte Anteil"). Schickte die Kachel andere Zahlen
     * als der Reiter — etwa `zimmer: 0`, weil sie das Feld nicht kennt —,
     * käme derselbe Fall je nach Klickort verschieden wieder. Geprüft wird
     * deshalb der Rumpf und nicht, dass geklickt wurde.
     */
    const zaehler = mockDashboard(page);
    await alsBetreiber(page);
    await page.goto("/");

    await page.getByTestId("tipps-kachel-wegklicken").click();

    await expect.poll(() => zaehler.posts.length).toBe(1);
    expect(zaehler.posts[0]).toEqual({
      regel: "tags_hoch",
      schluessel: "tags_hoch:Suite",
      zimmer: 2,
      anteil_pct: 100,
    });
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

    // Die Seite steht — die Kachel fehlt, nicht das Dashboard.
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    // **Erst warten, dann die Abwesenheit behaupten.** `networkidle` ist
    // hier richtig und nicht bequem: geprüft wird, dass etwas **nicht**
    // passiert, und das ist erst entschieden, wenn die Seite still ist.
    await page.waitForLoadState("networkidle");
    // Gar nichts: kein Rahmen, keine Überschrift, kein Hinweis, keine Zeile.
    await expect(page.getByTestId("tipps-kachel")).toHaveCount(0);
    await expect(page.getByTestId("tipps-kachel-zeile")).toHaveCount(0);
    await expect(page.getByText("nur Administratoren")).toHaveCount(0);
    // Das Gate wirkt vor dem Abruf: die Anfrage geht nicht hinaus.
    expect(zaehler.abrufe).toBe(0);
  });
});

# 08.12.2026 — Ein Hover-Test, der ohne Hover bestand

**Migration additiv:** keine Migration.

**Handbuch: nicht nötig**, weil nur eine Testdatei geändert ist. Am
Verhalten der Oberfläche ändert sich nichts.

**Stand:** PR offen, nichts gemergt.

## Der Befund

Aufgefallen beim Stabilisieren des flatternden Hover-Tests (PR #460, 06.12.):
der Nachbar `zimmerseite-knopffarbe.spec.ts` („beim Überfahren bleibt die
Farbe stehen — bei jeder der drei") überfuhr jeden der drei Geräte-Knöpfe
und prüfte danach

```ts
await expect(knopf).toHaveCSS("color", schwarz);
```

**Diese Farbe ist im Ruhezustand dieselbe.** Der Test konnte deshalb nicht
flattern — er bestand auch dann, wenn der Zeiger den Knopf nie erreichte.
Er prüfte nicht, was sein Name sagt (§5.55).

Das ist die unangenehmere Hälfte des Fundes vom 06.12.: dort fiel ein Test
und hatte recht; hier war einer grün und sagte nichts.

## Beides gemessen, nicht geschlossen

Zwei Proben, jeweils mit vollständig ausgefallenem Überfahren — `hover()`
durch `page.mouse.move(0, 0)` ersetzt, der Zeiger landet also in der Ecke:

| Fassung | Überfahren | Ergebnis |
| --- | --- | --- |
| **alt** (nur `color`) | ausgefallen | **grün** — 1 passed (25,0 s) |
| **neu** (Unterstreichung zuerst) | ausgefallen | **rot** — `Timeout 10000ms exceeded while waiting on the predicate` |

Die erste Zeile ist der Beleg für den Befund: der Test war grün, obwohl der
Hover nachweislich nie stattfand. Die zweite ist der Beleg dafür, dass die
neue Fassung daran hängt.

## Was geändert ist

Den Nachweis trägt jetzt die **Unterstreichung** — sie kommt nur im
Hover-Zustand, und alle drei Knöpfe teilen dafür eine Klasse
(`GERAETE_AKTION_KLASSEN` mit `hover:underline`, `zimmer/[id]/page.tsx`).
Erst danach wird die Farbe geprüft:

```ts
// Ausgangszustand: keine Unterstreichung. Ohne diese Schleife wäre der
// Nachweis unten wertlos.
for (const name of AKTIONEN) {
  const knopf = page.getByRole("button", { name, exact: true });
  await expect(knopf).toHaveCSS("text-decoration-line", "none");
}

for (const name of AKTIONEN) {
  const knopf = page.getByRole("button", { name, exact: true });

  await expect(async () => {
    await knopf.hover();
    await expect(knopf).toHaveCSS("text-decoration-line", "underline", { timeout: 1_000 });
  }).toPass({ timeout: 10_000, intervals: [250, 500, 1_000] });

  await expect(knopf).toHaveCSS("color", schwarz);
}
```

**Der Ausgangszustand ist nicht Zierde.** Eine Unterstreichung, die immer
sichtbar wäre, würde ein Überfahren „belegen", das nie stattfand — also
derselbe Fehler eine Ebene tiefer. Die Schleife läuft vor jedem `hover()`,
der Zeiger liegt da noch auf dem Reiter.

**Die alte Aussage ist nicht verloren:** geprüft wird weiter die Schriftfarbe
jedes einzelnen der drei Knöpfe gegen das Token aus `globals.css` — einzeln
und nicht stellvertretend, weil vorher jeder seine eigene Hover-Farbe hatte.
Dazu kommt jetzt die Zusicherung, dass dabei wirklich überfahren wurde.

## Die `toPass`-Form ist hier Pflicht, nicht Geschmack

Diese Knöpfe tragen Material-Symbole, und deren Schrift hat
`font-display: block`. Beim Schriftwechsel wandert der Kasten unter dem
Zeiger weg, und Chromium rechnet `:hover` an Mausbewegungen neu, nicht an
Layout-Änderungen (Messung: `docs/status/2026-12-06-hover-test-zeiger-daneben.md`).
Eine neue hover-abhängige Zusicherung **ohne** den Wiederholungslauf hätte
genau den Flatterfall aus PR #460 neu eingebaut — an einer Stelle, die
vorher nicht flattern konnte, weil sie nichts prüfte.

## Geprüft

| Was | Ergebnis |
| --- | --- |
| `tsc --noEmit` | grün |
| `eslint` auf der Datei | grün |
| Mutationsprobe neue Form (Hover aus) | **rot** |
| Mutationsprobe alte Form (Hover aus) | **grün** — der Befund |
| volle Suite, dreimal hintereinander | **458, 458, 458 von 458** (1,9 / 1,8 / 2,0 min) |

Die Läufe sind die **volle** Suite, nicht die Datei allein, mit eigenem
Build auf Port 3123 statt des geerbten Servers auf 3000 (Goldene Regel 12).

## Nicht angefasst

`prettier` ist in diesem Repo **kein** Gate — es gibt keine Konfiguration
und kein CI-Schritt, der es ruft. Ein `prettier --write` auf diese Datei
formatiert deshalb mit den Vorgaben des Werkzeugs (Zeilenbreite 80) und
hätte vier unbeteiligte Stellen umgebrochen. Zurückgenommen; die Änderung
ist von Hand im Stil der Datei gesetzt (§5.1 — ein Thema je PR).

## Ein fremder Fehlschlag auf dem Weg — gemeldet, nicht angefasst

Der **erste** volle Lauf mit dieser Änderung war 457 von 458. Gefallen ist
nicht diese Datei, sondern

```
temperaturen-zeiten-warn-banner.spec.ts:70 › Kein Banner bei inaktivem Sommermodus

  Locator: getByRole('heading', { name: 'Temperaturen & Zeiten', level: 1 })
  Expected: visible
  Received: <element(s) not found>
  - expect.toBeVisible with timeout 5000ms
```

Gezählt, nicht geschlossen:

| Stand | Läufe | Ergebnis |
| --- | --- | --- |
| unveränderter `develop` (87a3872) | 1 | 458 von 458 |
| mit dieser Änderung | 4 | einmal 457, dreimal 458 |
| die fremde Datei allein | 1 | 2 von 2, in 1,7 s |

Die Stelle ist ein `toBeVisible()` mit der Vorgabefrist von fünf Sekunden
**direkt nach** `page.goto` — sie hängt daran, wie schnell die Seite unter
sechs gleichzeitigen Arbeitern rendert. Allein ist sie in 1,7 s fertig.

**Was ich nicht behaupte:** dass meine Änderung unbeteiligt ist. Sie macht
einen Test geringfügig langsamer (drei Wiederholungsläufe statt drei
Abfragen), und mehr Last verschiebt die Verteilung. Sie kann den fremden
Test aber nicht inhaltlich berühren — andere Seite, andere Datei, eigener
Browser-Kontext, kein gemeinsamer Zustand außer Server und CPU. Und sie
war danach dreimal grün.

**Nicht in diesem PR behoben** (§5.1): die Frist dort zu erhöhen oder auf
`networkidle` zu warten ist eine Aussage über einen anderen Test. Als
eigener Vorgang vorgemerkt.

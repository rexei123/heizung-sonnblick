# 08.12.2026 — Der Banner-Test prüfte den Lade-Platzhalter

**Migration additiv:** keine Migration.

**Handbuch: nicht nötig**, weil nur eine Testdatei geändert ist. Am
Verhalten der Oberfläche ändert sich nichts.

**Stand:** PR offen, nichts gemergt.

## Die gemeldete Ursache war falsch — und zwar in die andere Richtung

Notiert war: `temperaturen-zeiten-warn-banner.spec.ts:70` fällt, weil die
Seite unter sechs gleichzeitigen Arbeitern länger als die fünf Sekunden
Vorgabefrist bis zur H1 braucht. Die Aufgabe nannte als Verdacht eine zu
kurze Frist.

**Die Seite war nicht zu langsam, sie war fertig.** Die geprüfte
Überschrift

```tsx
page.getByRole("heading", { level: 1, name: "Temperaturen & Zeiten" })
```

steht nur im **Lade-** und im **Fehlerzweig** von
`einstellungen/temperaturen-zeiten/page.tsx`. Sobald die Daten da sind,
heißt die H1 `Hausstandard — gilt nur, wenn Zimmer oder Raumtyp nichts
vorgeben`. Der Test wartete also nicht auf die Seite, sondern auf ihr
Skelett — und verlor, wenn die Seite schon geladen war.

## Gemessen

Abgetastet in 10-ms-Schritten, drei Läufe (eigene Sonde, danach gelöscht):

| Lauf | `goto` fertig | Platzhalter sichtbar | geladene H1 |
| --- | --- | --- | --- |
| 1 | 97 ms | 168 ms | 168 ms |
| 2 | 124 ms | 124 ms | 199 ms |
| 3 | 102 ms | 102 ms | 185 ms |

Der Platzhalter war in **genau einer** Abtastung zu sehen und bei der
nächsten weg. Zwei `count()`-Abfragen kosten mehr Zeit als das Fenster
dauert — es liegt bei einigen Dutzend Millisekunden. `toBeVisible` fragt
sofort und dann etwa alle 100 ms; der erste Griff landete meist im
Fenster, und genau deshalb war der Test fast immer grün.

**Deterministisch nachgestellt:** ein `waitForLoadState("networkidle")`
vor die Zusicherung gesetzt — also warten, bis das Fenster vorbei ist —
und der alte Test fällt **5 von 5 Mal** mit
`<element(s) not found>`.

## Die schlimmere Hälfte: die Zusicherung war bedeutungslos

Solange der Lade-Platzhalter stand, war auch die **eigentliche** Aussage
des Tests — „kein Sommermodus-Banner" — ohne Gehalt: der Banner **kann**
in diesem Moment noch nicht da sein. Geprüft wurde also, dass etwas fehlt,
das noch gar nicht existieren konnte.

Probe, mit künstlich **aktivem** Sommermodus (der Banner musste also
erscheinen), zehn Läufe über vier Arbeiter:

| Fassung | Ergebnis bei aktivem Sommermodus |
| --- | --- |
| **alt** | **3 von 10 grün** — blind für genau die Regression, die der Test abfangen soll |
| **neu** | **10 von 10 rot** |

Das ist der eigentliche Befund. Der Fehlschlag im vollen Lauf war nur die
sichtbare Hälfte derselben Ursache (Paragraph 5.55).

## Was geändert ist

Gewartet wird auf den **geladenen** Stand:

```ts
await expect(
  page.getByRole("heading", { level: 1, name: /^Hausstandard/ }),
).toBeVisible();
// Kein Sommermodus-Banner
await expect(page.getByText("Sommermodus aktiv.")).toHaveCount(0);
```

**Keine Frist wurde erhöht.** Eine längere Frist hätte hier gar nicht
geholfen — der Platzhalter kommt nicht später, er ist schon weg. Sie hätte
den Test nur länger auf etwas warten lassen, das nie wieder erscheint.

**Der Schwestertest („Banner sichtbar bei aktivem Sommermodus") bleibt
unverändert** und braucht die Behandlung nicht: er wartet auf den Banner,
und der steht erst im geladenen Zweig — die Zusicherung synchronisiert
sich selbst. Eine Zusicherung auf ein **Fehlen** tut das nie, und das ist
der Unterschied, der hier zählt.

## Die Klasse, geprüft

Sieben Zusicherungen auf eine Überschrift der Ebene 1 stehen in den
e2e-Tests. Keine davon zielt auf einen Text, der im Quellcode **nur** in
einem Lade- oder Fehlerzweig steht. Nur eine Seite im Frontend rendert
überhaupt eine H1 im Ladezweig, und das ist diese.

**Grenze dieser Prüfung** (Paragraph 5.79 — ein Audit gilt für den Stand,
den es gesehen hat): vier der sieben Namen sind zur Laufzeit gebaut
(`Zimmer 101`, `Vicki 101`), die lassen sich nicht aus dem Quelltext
auflösen. Geprüft ist also die statisch prüfbare Hälfte.

## Geprüft

| Was | Ergebnis |
| --- | --- |
| `tsc --noEmit` | grün |
| `eslint` auf der Datei | grün |
| die Datei, 10× über 4 Arbeiter | **20 von 20** (10,5 s) |
| Mutationsprobe neue Fassung (Sommermodus aktiv) | **10 von 10 rot** |
| Mutationsprobe alte Fassung (Sommermodus aktiv) | **3 von 10 grün** — der Befund |
| alte Fassung nach `networkidle` | **5 von 5 rot** |
| volle Suite, dreimal hintereinander | **458, 458, 458 von 458** (je 1,8 min) |

Eigener Build auf Port 3123 statt des geerbten Servers auf 3000 (Goldene
Regel 12). `prettier` ist in diesem Repo kein Gate — von Hand im Stil der
Datei formatiert.

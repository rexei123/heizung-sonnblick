# 01.12.2026 — Der Hinweis „Abreise überschritten" ist wieder weg

**Migration dabei:** keine Migration.

**Stand:** PR offen, nichts gemergt. Entfernt wird der Hinweis vom
27.11.2026 (#438) **vollständig**: Dashboard-Kasten, Feld im Endpunkt,
Zod-Spiegel, Typ, Tests und Handbuch.

## Der Anlass

Entscheidung des Betreibers vom 30.11.2026. Der Maßstab, den er dabei
für das Dashboard gesetzt hat, ist der Grund — und er gilt über diesen
einen Hinweis hinaus:

> Es bleibt nur, was eine konkrete Handlung verlangt und nicht doppelt
> gemeldet wird. Reine Info gehört auf Detailseiten, nicht aufs
> Dashboard.

Der Hinweis zeigte **die Abreisen des Vormittags**: jedes Zimmer, dessen
Abreise in den letzten 24 Stunden verstrichen war und für das keine neue
Belegung lief. An einem normalen Tag war das eine Handvoll Zimmer, und
in fast allen Fällen war daran nichts zu tun — der Gast war abgereist,
das Zimmer stand richtig auf frei. Ein Kasten, der an jedem normalen
Vormittag steht, ist nach einer Woche Teil des Hintergrunds; er nimmt
dann die Aufmerksamkeit, die der Melder daneben braucht (§5.79: ein
Melder, dem niemand glaubt, überwacht nichts).

Das war schon beim Bauen die schwache Stelle, und sie steht im
Statuseintrag vom 27.11.2026 ausgeschrieben: gebaut wurde Lesart **A**
(alle verstrichenen Abreisen) mit der Spur aus **B** als Zusatz je
Zeile, weil die Anlage „noch belegt" nicht wissen kann. Die Liste war
also bewusst zu lang — mit der Begründung, eine kurze Liste würde die
stillen Fälle verschweigen. Der Betreiber hat jetzt entschieden, dass
eine zu lange Liste auf dieser Seite teurer ist.

## Was entfernt ist

| Ort | Was |
|---|---|
| `backend/src/heizung/services/abreise_hinweis.py` | gelöscht (216 Zeilen) |
| `backend/src/heizung/schemas/dashboard.py` | `AbreiseZimmerRead` und das Feld `abreise_zimmer` |
| `backend/src/heizung/api/v1/dashboard.py` | Aufruf, Feld und die Importe, die danach unbenutzt waren |
| `backend/tests/test_abreise_hinweis.py` | gelöscht |
| `backend/tests/test_api_dashboard.py` | `abreise_zimmer` aus der Feldliste |
| `frontend/src/components/patterns/abreise-hinweis.tsx` | gelöscht |
| `frontend/src/app/page.tsx` | der Kasten über dem Raster |
| `frontend/src/lib/api/dashboard.ts`, `types.ts` | Zod-Feld, Typ `AbreiseZimmer` |
| `frontend/tests/e2e/abreise-hinweis.spec.ts` | gelöscht |
| Handbuch `seite-dashboard.md` | der Abschnitt, das Stichwort, `stand` |
| Handbuch `ablauf-abreise-aendert-sich.md` | der Absatz „Seit dem 27.11.2026 erinnert das Dashboard daran", das Stichwort, `stand` |

**Das Feld verschwindet aus der Antwort von `GET /dashboard/kpi`.** Der
Zod-Spiegel im Frontend hatte `.default([])`, ein alter Browser mit
neuem Server läuft also weiter; umgekehrt — neuer Browser, alter Server —
gibt es hier nicht, weil beide aus demselben Image kommen. Die Feldliste
in `test_api_dashboard.py` hält die Antwort **genau**: ohne die
Streichung dort wäre der Test rot, und das ist der Zweck dieser Liste.

**Die `manual_override_blocked`-Zeilen im `event_log` bleiben**, wie sie
vor dem 27.11. waren: ein Diagnosepfad (§5.52). Der Hinweis hat sie
gelesen, nicht erzeugt.

## Was mit dem Hinweis verschwindet — offen benannt

Der Fall, für den er gebaut war, bleibt: ein Gast bleibt länger, niemand
zieht das Datum nach, und die Steuerung setzt das Zimmer am
ursprünglichen Abreisetag auf frei. **Es erinnert jetzt nichts mehr
daran** — der Handbuch-Artikel „Abreise verschiebt sich" sagt weiter,
*was* zu tun ist, aber niemand liest ihn an dem Tag, an dem es nötig
wäre. Genau diese Lücke war die Begründung von #438.

Falls der Betreiber dafür wieder etwas haben will, wäre die Stelle nach
seinem eigenen Maßstab **nicht** das Dashboard, sondern die Seite
**Belegungen**: dort steht die Liste, in der die Korrektur gemacht wird,
und eine verstrichene Abreise ohne Nachfolger ist dort eine Eigenschaft
der Zeile und kein zweiter Melder. Das ist eine eigene Entscheidung und
ein eigener PR; hier steht sie nur als Notiz, damit die Lücke nicht
unbemerkt bleibt.

## Geprüft

* Backend: `ruff`, `ruff format`, `mypy`, Gesamtlauf gegen echtes
  Postgres.
* Frontend: `npm run type-check`, `npm run lint`, `npm run build`.
* Die Gegenprobe, dass nichts hängen bleibt: `grep` über
  `abreise_hinweis`, `AbreiseHinweis`, `abreise-hinweis`,
  `AbreiseZimmer`, `abreise_zimmer`, `lies_abreisen` findet im Quellcode
  und in den Tests **nichts** mehr.
* Die Statuseinträge vom 27.11.2026 bleiben stehen. Sie sind Geschichte
  und keine Beschreibung des heutigen Stands — wer sie liest, findet den
  Verweis hierher.

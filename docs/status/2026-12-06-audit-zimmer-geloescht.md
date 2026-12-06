# 06.12.2026 — Die Protokollzeile zur Zimmerlöschung nennt den Vorgang

**Migration additiv:** keine Migration.

**Handbuch: nicht nötig**, weil `seite-zimmer-detail.md` den Abschnitt
„Ein Zimmer löschen" führt, aber den **Inhalt** der Protokollzeile nicht
beschreibt. Am Verhalten der Oberfläche ändert sich nichts.

**Stand:** PR offen, nichts gemergt.

## Der Anlass, und er ist nicht der, der notiert war

Im Status-Eintrag zu PR #457 stand ein Befund im Bestand: `rooms.py:950`
rufe den Audit-Dienst mit `new_value=None` auf, `business_audit.new_value`
sei seit Migration 0014 `NOT NULL`, und das Löschen eines Zimmers ende
deshalb mit **500**. Dafür war dieser `fix/`-Branch vorgesehen.

**Der Befund ist zurückgenommen** (06.12.2026, Einzelheiten im
Nachtrag zu `docs/status/2026-12-05-analyse-auffaelligkeiten.md`). Die
Spalte ist `JSONB`, und SQLAlchemy schreibt Python-`None` dort als
**JSON-null**, nicht als SQL-NULL (`JSON.none_as_null` ist
standardmäßig `False`). Gemessen gegen die Testdatenbank:

```
INSERT über record_business_action(..., new_value=None)
-> new_value IS NULL = false,  jsonb_typeof(new_value) = 'null'
```

Und `backend/tests/test_room_loeschen_audit.py` ist **8 von 8** grün,
darunter ein `DELETE /api/v1/rooms/{id}` mit erwarteten **204**. Der
Test lief die ganze Zeit mit; hätte der Commit eine
Integritätsverletzung ausgelöst, wäre er nie grün gewesen.

## Was wirklich dort stand

Zwei kleine Dinge, und nur das erste ist hier geändert:

1. **Die Zeile sagt nichts.** `new_value` ist JSON-null — die Zeile
   entsteht, trägt aber keinen Wert. Jede andere Stelle im Haus schreibt
   dort einen Vorgang; `users.py:249` nennt beim Löschen eines Benutzers
   `{"deleted": True}`.
2. **Die Annotation stimmt nicht.** `BusinessAudit.new_value`
   (`models/business_audit.py:56`) schließt `None` aus, obwohl JSON-null
   speicherbar ist. `record_business_action` nimmt `Any`, deshalb fällt
   es mypy nicht auf.

**Geändert ist (1)**, an der einzigen Stelle im Haus, die `None`
übergab — `grep -rn "new_value=None" backend/src/` findet genau eine.
Damit erfüllt jeder Aufrufer die Annotation, und (2) ist keine Drift
mehr, sondern nur noch eine Annotation, die strenger ist als die Spalte.
Sie zu erweitern (`| None`) wäre die Gegenrichtung: sie würde einen
Aufruf erlauben, den es nicht mehr gibt.

## Geändert

| Datei | Was |
| --- | --- |
| `backend/src/heizung/api/v1/rooms.py:950` | `new_value={"deleted": True}` statt `None`, mit dem Mechanismus als Kommentar |
| `backend/tests/test_room_loeschen_audit.py` | der bestehende Test liest `new_value` jetzt mit |

Die Zusicherung prüft **zwei** Dinge: `isinstance(neu, dict)` und den
Wert. Ein Rückfall auf `None` fällt am `isinstance` auf — ein
Gleichheitsvergleich allein wäre gegen JSON-null grün geblieben, wenn
jemand den Wert später wegnimmt.

## Was bewusst nicht dabei ist

**Kein Backfill.** Bestehende `ROOM_DELETED`-Zeilen behalten ihre
JSON-null. Sie sagen weiter, **dass** ein Zimmer gelöscht wurde, und das
war schon vorher die Aussage — `old_value` trägt die Zahlen. Ein
`UPDATE` auf Protokollzeilen wäre eine Änderung an der Historie, und
genau die soll das Protokoll nicht zulassen.

**Keine Änderung an der Annotation.** Siehe oben: mit diesem PR ist sie
richtig.

## Geprüft

| Was | Ergebnis |
| --- | --- |
| `ruff check` / `ruff format --check` | grün |
| `mypy --strict src` | grün |
| `pytest tests/test_room_loeschen_audit.py` | 8 von 8 grün, inkl. der neuen Zusicherung |
| Mutationsprobe `new_value=None` | rot (`new_value ist keine Abbildung: None`) |

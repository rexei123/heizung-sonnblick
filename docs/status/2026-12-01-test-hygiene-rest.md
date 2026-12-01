# 01.12.2026 — Test-Hygiene: ein stabiles DevEUI-Präfix für die letzten sechs Dateien

**Migration dabei:** keine Migration. Nur Tests und ein Test-Helfer, kein
Produktionscode.

**Stand:** PR offen, nichts gemergt. Sammelauftrag 3, Punkt 5 — der Rest
aus dem Eintrag vom 27.11.2026.

## Der Befund, gemessen und nicht übernommen

Lokale Test-Datenbank, Stand nach einem Gesamtlauf am 01.12.2026:

| | |
|---|---|
| Geräte ohne Etikett | **5** |
| davon ohne Heizzone | **4** |
| gemeinsames Präfix | **keines** — fünf verschiedene Zufalls-Hex |

Genau die Zahl, die der Eintrag vom 27.11.2026 als offenen Rest benannt
hat („Fünf Geräte je Lauf bleiben liegen"). Die Prämisse war also richtig
— nachgeprüft, bevor darauf aufgesetzt wurde (§5.77).

**Warum sie liegen bleiben.** Sechs Dateien bauten ihre DevEUI
vollständig aus einem `uuid4`. Damit gibt es kein Muster, auf das ein
Aufräumen passen könnte, und der `rollback()` im Fixture erreicht nur,
was die Test-Session offen hat — nicht, was ein Skript oder ein Endpunkt
unterwegs committet hat.

**Warum das in einer anderen Datei weh tut.** `test_funkempfang` fragt
eine **hausweite** Zahl ab; die Reste zählen mit. In CI ist nichts zu
sehen, dort ist die Datenbank frisch — ein Fehlerbild, das nur auf dem
Rechner des Entwicklers auftritt und dort doppelt kostet: beim Suchen und
beim Nicht-Glauben (§5.39).

## Die Präfixe

| Datei | Präfix |
|---|---|
| `test_seed_rooms` | `5eed0000` |
| `test_sprint14e_hygiene_rest` | `14e00000` |
| `test_assign` | `a5519000` |
| `test_device_adapter` | `adab7e00` |
| `test_fcnt_reboot_drift` | `fc470000` |
| `test_pair_devices_cli` | `c11a0000` |

Acht Zeichen Präfix plus acht Zufallszeichen sind genau die 16 von
`device.dev_eui` (VARCHAR(16), §5.18).

**Je Datei ein eigenes, nicht ein gemeinsames.** Ein gemeinsames Präfix
wäre ein Muster, mit dem das Aufräumen einer Datei die Geräte einer
anderen mitnimmt, während die noch läuft — dieselbe Klasse von
Nachbarschaftsschaden, gegen die §5.39 geschrieben ist, nur in der
Gegenrichtung.

## Der Helfer

Der Geräte-Teil von `purge_test_data_by_prefix` steht jetzt für sich:
**`purge_devices_by_eui(session, muster)`**. Die sechs Dateien benennen
ihre Zimmer nicht mit einem Präfix und brauchen deshalb nur dieses Stück;
der große Helfer ruft den kleinen, damit dieselbe Arbeit nicht an zwei
Stellen steht (§5.53). Er committet nicht — der Aufrufer besitzt die
Transaktion (§5.61), und genau das hält eine der zwei neuen Zusicherungen
fest.

**In `test_sprint14e_hygiene_rest` schließt das eine Lücke**, nicht nur
eine Schreibweise. Dort stand im Aufräumen:

> Filter über den FK statt dev_eui-Prefix, weil dev_eui ein uuid4-Hex ist.

Ein Gerät **ohne** Zone hängt an keinem Raum, und der FK-Weg erreicht es
nicht. Vier der fünf gemessenen Reste waren genau diese Sorte.

## Die Abnahme ist die Messung, nicht ein Test

Ein Test „nach dem Lauf steht nichts mehr da" wäre von der
Ausführungsreihenfolge abhängig und würde rot, sobald jemand eine
einzelne Datei laufen lässt. So steht es im Eintrag vom 27.11., und das
gilt weiter. Gemessen, von null ausgehend:

| | Geräte ohne Etikett |
|---|---|
| vorher, je Gesamtlauf | 5 |
| nachher | **0** |

Dazu zwei Zusicherungen für den neuen Helfer in `test_aufraeumen`: er
löscht Gerät und Messwerte, und er lässt ein fremdes Gerät stehen. Die
zweite ist die wichtigere — ein Helfer, der zu viel löscht, ist schlimmer
als keiner, und ein Muster wie `%` wäre ohne sie grün.

Gesamtlauf grün (2455 Zusicherungen), `ruff`, `ruff format`, `mypy`.

## Was offen bleibt

**Dateien ohne Gerätemuster räumen weiter keine Geräte auf.** Der Helfer
kann nur löschen, was ein Aufrufer ihm nennt — das ist eine Eigenschaft
und kein Mangel, und eine Zusicherung in `test_aufraeumen` hält sie fest,
damit sie nicht wieder für einen Cascade gehalten wird.

**Ein Wächter gegen Reste gibt es weiterhin nicht**, aus demselben Grund
wie am 27.11. Die Messung oben ist der Ersatz; sie gehört in den
Durchgang, nicht in die Suite.

---
titel: Dashboard
kategorie: Die Seiten
stichworte: Übersicht, Kacheln, Melder, Algorithmen-Lauf, Belegungsliste, Relais, Tipps, Vorschläge, Einstellung öffnen
rollen: alle
stand: 2026-12-11
route: /
---

Die Startseite. Sie beantwortet eine Frage: **muss ich jetzt etwas tun?**
Alles andere steht auf den Seiten darunter.

## Die Kacheln

**Belegte Zimmer** und **Ø Raumtemperatur** sind Lagebilder, keine
Melder. Sie sagen, wie das Haus gerade dasteht.

Der Mittelwert nimmt je Gerät den **jüngsten Messwert**. Fragt jemand
die Geräte etwas ab — etwa ihren Betriebsmodus —, kommt deren Antwort
als Funkspruch ohne Temperatur an. Solche Antworten übergeht die
Kachel seit dem 11.12.2026; vorher hätte sie das betroffene Gerät bis
zur nächsten Messung nicht mitgezählt, und bei einer Abfrage an alle
Geräte wäre für einige Minuten ein zu dünner Mittelwert dagestanden.

**Geräte online** zählt die Thermostate, von denen in der jüngsten Zeit
etwas gekommen ist. Eine Zahl, die unter der Gesamtzahl liegt, ist nicht
sofort ein Fehler — Funkstille von einer Stunde kommt vor. Dauerhaft
niedrig ist ein Fall für die Seite „Thermostate".

**Schwache Batterie** zählt die Geräte, deren Spannung über die letzten
24 Stunden niedrig liegt. Das ist eine **Information**, kein Auftrag:
getauscht wird, wenn ein Gerät drei Stunden nicht mehr funkt, nicht wenn
eine Spannung einen Wert unterschreitet. Ein Einbruch unter Motorlast
sieht wie ein Lebensende aus und ist keines — Gerät 102 lag am 04.10.2026
zwei Tage bei 2,6 V und war danach wieder bei 3,5 V, ohne Tausch.

**Ventil prüfen** und **Zimmer zu warm** sind die beiden echten Melder.
„Zimmer zu warm" vergleicht nicht gegen eine feste Grenze, sondern gegen
**vergleichbare Zimmer**: Räume, die gerade frei sind. Nur so ist der
Melder im Oktober und im Jänner derselbe. Was er sucht, ist ein
abgefallener Kopf — ein Ventil ohne Kopf steht offen.

**Aktive Übersteuerungen** ist ein Zustandszähler. Eine Übersteuerung,
die seit Tagen läuft, ist der häufigste Grund für „das Zimmer reagiert
nicht auf die Automatik".

**Fenster offen** zeigt **„inaktiv"** statt einer Zahl, mit dem Grund
in der Zeile darunter („Erkennung im Gerät ausgeschaltet"),
solange kein Thermostat zurückgemeldet hat, dass seine Fenstererkennung
eingeschaltet ist. Die Geräte liefern sie ab Werk ausgeschaltet.

Bis zum 07.11.2026 stand dort eine **0**, und das war die gefährlichere
Anzeige: eine 0 liest sich als „es ist kein Fenster offen", richtig war
„niemand hat gemessen". Hausweit gab es zu diesem Zeitpunkt keine
einzige Meldung über ein offenes Fenster — bei 49 belegten
Temperatureinbrüchen allein in einem Zimmer.

**Funk-Empfang** ist die Kachel, die einen Ausfall zeigt, während alle
anderen Zahlen noch harmlos aussehen.

| Anzeige | Bedeutung |
|---|---|
| **online** | die letzte Meldung ist höchstens fünf Minuten alt |
| **verzögert** | fünf bis fünfzehn Minuten — einmal nachsehen |
| **keine Meldungen** | über fünfzehn Minuten. **Es kommen keine Messwerte mehr an** |

**Die Mail kommt später als die rote Kachel**, und das ist seit dem
28.11.2026 ein deutlicher Abstand: rot wird die Kachel nach einer
Viertelstunde, geschrieben wird nach **drei Stunden** — so lange wie bei
den anderen Ausfall-Meldungen auch (Entscheidung des Betreibers). In der
Zeit dazwischen zeigt diese Seite den Ausfall, und niemand wird geweckt.
Wer morgens hier hereinschaut, sieht also eine Lücke, zu der kein Brief
im Postfach liegt.

Darunter stehen zwei Zeilen: wann die letzte Meldung kam, und wie viele
in den letzten zehn Minuten eintrafen. Die zweite Zahl beantwortet eine
andere Frage als die erste — bricht die Menge ein, während die jüngste
Meldung frisch ist, ist etwas im Gange, das die erste Zahl nicht sieht.
Normal sind rund hundert.

**Warum diese Kachel nicht den Gateway-Status zeigt.** Am 07.11.2026 war
das Gateway in Ordnung und meldete sich als verbunden — und es kam
**31 Minuten** lang kein einziger Messwert an, weil eine Firewall-Regel
den Weg dahinter blockierte. Ein Gateway-Status hätte grün gezeigt. Diese
Kachel liest deshalb das **Ende** der Kette: was nicht ankommt, ist weg,
ganz gleich welches Glied es verloren hat.

**Befehle nicht angenommen** zählt die Geräte, die einen gesendeten
Sollwert nicht übernehmen. Die Steuerung hat dreimal nachgesendet, das
Gerät meldet weiter seinen eigenen Wert, und danach wird **nicht weiter
gesendet** — jeder Funkbefehl ist eine Motorbewegung und kostet Batterie.

Ein Klick auf die Kachel zeigt die betroffenen Geräte. Zusätzlich geht
eine Mail hinaus, einmal je Vorfall.

**Was zu tun ist.** Am Gerät nachsehen: sitzt der Kopf fest auf dem
Ventil, ist die Batterie frisch. Danach den Funk prüfen. Von Hand muss
nichts gesetzt werden — sobald das Gerät wieder annimmt, zieht die
Steuerung den Wert selbst nach.

**Das Zimmer ist dabei nicht kalt.** Das Gerät heizt, nur nach seinem
eigenen Wert. Liegt der höher als der gewünschte, ist das Zimmer zu warm
statt zu kalt. Deshalb ist die Kachel gelb und nicht rot.

**Warum die Zahl stehen bleibt, bis das Gerät antwortet.** Sie
verschwindet ausdrücklich **nicht** dadurch, dass die Steuerung
inzwischen etwas anderes will. Bis zum 08.11.2026 war genau das der Fall:
verschob die Steuerung ihr Ziel auf den Wert, den das Gerät ohnehin
hielt, sah die Lage behoben aus — und das Gerät hatte nie einen Befehl
angenommen. Der Befund kam beim nächsten Zielwechsel wieder, jedes Mal
mit drei weiteren Funkbefehlen, und war jedes Mal wieder weg, bevor ihn
jemand sah.

**Relais-Zone stumm** ist der ernsteste Melder dieser Seite, und
deshalb ist er rot und nicht gelb. Er zählt die Bereiche, die über ein
**Relais** geheizt werden — heute die Rezeption und die Bar — und in
denen das **Thermostat oder das Relais** nicht mehr meldet.

(Bis zum 14.11.2026 hieß die Kachel „Fühler Relais-Zone" und sah nur
auf das Thermostat. Ein Relais, das schwieg, blieb unbemerkt.)

**Warum das schwerer ist als ein stummes Thermostat im Zimmer.** Ein
Thermostat am Heizkörper regelt bei Funkstille nach seinem eigenen
Fühler weiter; das Zimmer wird ungenau, aber nicht kalt. Ein Relais hat
keinen eigenen Fühler. Fehlt der Wert des Bereichs, schaltet die
Steuerung **bewusst ab** — das ist der sichere Zustand, und solange er
gilt, wird dort nicht geheizt.

**Schweigt dagegen das Relais**, sind Soll- und Ist-Wert da und
unbekannt ist nur, ob das Panel gerade heizt. Die Steuerung fragt den
Zustand dann von selbst nach und schaltet bis zur Antwort nicht ein. Die
Mail sagt, welcher der beiden Fälle vorliegt, und nennt das Gerät.

Die Zusatzzeile nennt die längste Stille. Steht dort „kein Fühler
zugeordnet", ist es keine Funkstörung, sondern eine fehlende Zuordnung:
dem Bereich ist kein Thermostat zugewiesen, und dann heizt er nie.

Nach einer halben Stunde ohne Meldung geht eine Mail hinaus, einmal je
Vorfall, und eine zweite, wenn wieder beide zu hören sind. **Schweigen
beide gleichzeitig**, steht das in derselben Mail — und spricht eher für
den Weg (Gateway, Netz, Strom) als für die Geräte.

**Warum es diesen Melder gibt.** Am 12.11.2026 schwieg der Fühler der
Rezeption von 14:41 bis 04:44 — **vierzehn Stunden**, und die Rezeption
wurde in dieser Zeit nicht geheizt. Die Steuerung hat richtig gehandelt;
nur stand es nirgends. „Geräte online" zeigte 102 von 103, und daraus
liest niemand heraus, dass ein Bereich blind ist. Was zu tun ist, steht
unter [Thermostat meldet nicht](/handbuch/ablauf-thermostat-still).

**Engine sendet nicht** zählt die Thermostate, die mehr als ein Grad
neben dem Wert stehen, den die Steuerung für sie vorgesehen hat — und
für die es keine Erklärung dafür gibt. Nicht mitgezählt werden Zimmer
mit laufender Übersteuerung, Geräte mit Kindersicherung und Geräte, die
nur messen und nicht regeln; dort ist „kein Befehl" richtig.

Die Zahl allein macht die Kachel **nicht** rot. Nach jedem Wechsel des
Sollwerts stehen für einige Minuten Geräte neben ihrem Ziel — das ist der
normale Weg eines Befehls, und die Zusatzzeile sagt dann „kurz nach einem
Wechsel". Rot wird sie erst, wenn über **Stunden** kein Befehl mehr
hinausgegangen ist, obwohl mindestens ein Gerät neben seinem Ziel steht —
wie viele, ist eine Einstellung der Anlage und steht bewusst nicht hier
(eine Zahl im Text wäre beim ersten Nachjustieren falsch). Dann nennt die Zusatzzeile die Dauer, und eine Mail
geht an die Alarmadresse — mit einer Entwarnung, wenn es vorbei ist.

Steht dort „noch kein Befehl gesendet", ist es der schärfere Fall: zu
diesen Geräten gibt es überhaupt keinen Befehl in der Geschichte des
Hauses, nicht nur länger keinen.

**Warum es diese Kachel gibt.** Vom 28.11. bis zum 10.12.2026 hat die
Steuerung im ganzen Haus keinen einzigen Sollwert mehr an ein Thermostat
geschickt. Die Zimmer heizten nach dem Wert, der zuletzt im Gerät stand;
69 Geräte in 39 Zimmern standen am Ende neben ihrem Ziel. Gefunden hat
es der Betreiber, indem er die Temperaturen nachgerechnet hat — **das
Dashboard war grün.** Jede Kachel hier prüfte einen Mechanismus (Takt,
Funk, Meldealter), und jeder Mechanismus war in Ordnung. Keine prüfte,
ob am Ende etwas ankommt. Was zu tun ist, steht unter
[Zimmer zu kalt](/handbuch/ablauf-zimmer-zu-kalt).

## Plattenplatz

Zeigt, wie voll die Festplatte des Servers ist — dieselbe Zahl, die
`df -h /` auf dem Server nennt.

**Warum eine Festplatte auf diese Seite gehört.** Läuft sie voll, nimmt
die Datenbank keine Schreibvorgänge mehr an. Dann gibt es keine
Messwerte, keine Berechnung und keine Rückmeldung von den Relais — die
Steuerung steht, und zwar nicht teilweise. Es ist der einzige Wert
dieser Seite, der die ganze Anlage auf einmal stilllegt.

Die zweite Zeile nennt die freien Gigabyte. Prozent allein sagt nicht,
wie dringend es ist: derselbe Prozentsatz bedeutet auf einer kleinen
Platte wenige Gigabyte und auf einer großen viele.

**Rot heißt: über der Grenze, und dann geht eine Mail hinaus** — einmal
je Vorfall, nicht stündlich, und eine zweite, wenn wieder Platz da ist.
Die Grenze ist einstellbar und steht nicht in diesem Text, weil sie sich
ändern kann.

**Aufgeräumt wird von selbst.** Nach jedem Deploy löscht der Server die
alten Programmabbilder, die älter als eine Woche sind; der laufende Stand
und ein gesetzter Rückfallpunkt bleiben immer. Kommt die Mail trotzdem,
sind es nicht die Abbilder — dann hilft die Checkliste im Betriebshandbuch.

**Warum es diese Kachel gibt.** Am 13.11.2026 war die Platte zu 94 %
belegt, und gefunden wurde das beim Nachsehen nach etwas anderem. Es
waren noch 4,1 GB frei, also etwa zehn Programm-Aktualisierungen.
Gewarnt hat nichts.

## Letzter Algorithmen-Lauf

Die wichtigste Zeile der Seite. Die Steuerung rechnet alle fünf Minuten;
steht hier eine Zeit, die weiter zurückliegt, rechnet gerade **nichts**,
und dann ist jede andere Zahl auf dieser Seite ein Standbild.

Steht „Noch nie", ist die Steuerung seit dem letzten Start nicht
durchgelaufen.

## Belegungsliste

Zeigt, wann die Liste von heute eingegangen ist. Kommt sie nicht, geht
nach acht Stunden eine Mail an die hinterlegte Adresse — der
**Listen-Wächter**. Was dann zu tun ist, steht unter
[Belegungsliste fehlt](/handbuch/ablauf-liste-fehlt).

## Tipps

Unter den Kacheln, und **nur für den Betreiber**: höchstens ein paar
Vorschläge aus den Auffälligkeiten, und nur solche, die seit mehreren
Tagen in Folge bestehen. Beide Zahlen stehen in der Kachel selbst —
seit dem 10.12.2026 hinter dem **ⓘ** neben der Überschrift. Ein Klick
zeigt den Satz, ein zweiter nimmt ihn weg.

Das ist **keine Warnung** — nichts Rotes, und die Kachel verschwindet
ganz, wenn es nichts zu sagen gibt. Die ganze Liste steht im Reiter
[Analyse](/handbuch/seite-analyse), samt Begründung und Verlauf.

Jeder Tipp hat **drei Wege** und keinen vierten: „Einstellung öffnen"
führt auf die Seite der betroffenen Einstellung, „Details" in den
Unterreiter „Auffälligkeiten" zu Begründung und Verlauf, und
das **×** oben rechts in der Zeile nimmt den Tipp aus der Kachel — mit
derselben Wirkung und demselben Protokoll-Eintrag wie im Reiter, also auch mit dem
Wiederkommen, wenn der Fall deutlich wächst. **Zurückgeholt wird im
Reiter**, nicht hier; eine Kachel mit höchstens einer Handvoll Zeilen
ist nicht der Ort für eine Liste des Ausgeblendeten.

**Geändert wird von hier aus nichts.** Kein Knopf in der Kachel verstellt
einen Sollwert; die beiden Links öffnen nur eine Seite.

Warum nur für den Betreiber: ein Tipp schlägt vor, eine Einstellung des
**Hauses** zu ändern. Ein Mitarbeiter würde dort einen Auftrag lesen, den
er nicht geben kann.

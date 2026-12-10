---
titel: Ein Zimmer im Detail
kategorie: Die Seiten
stichworte: Stammdaten, Heizzonen, Geräte, Verlauf, Engine, Übersteuerung, Betriebszeit, Tagesplan, Zeitfenster, Temperatur ändern, Zimmer löschen
rollen: alle
stand: 2026-12-09
route: /zimmer/[id]
---

Alles zu einem Zimmer, in sechs Tabs. Oben stehen Nummer, Status und die
beiden Knöpfe, die etwas bewirken: **Temperatur ändern** und die Sperre
für Übersteuerungen.

## Temperatur ändern

Setzt eine Wunschtemperatur mit Ablauf — das ist Schicht 3 der
Heizlogik. Bei einem Gästezimmer geht das **nur bei belegtem Zimmer**;
der Hinweis steht unter dem Knopf, wenn er nicht nutzbar ist. Bei einem
Allgemeinbereich geht es immer, dafür ist der Ablauf Pflicht
(Vorschlag vier Stunden, höchstens 24).

Die Eingabe wird auf die Grenzen des Raumtyps gekappt, und zwar beim
Speichern. Wer 28 °C einträgt und 24 °C zurückbekommt, hat nicht
falsch geklickt — die Grenze des Raumtyps liegt bei 24.

## Die sechs Tabs

**Stammdaten.** Nummer, Etage, Raumtyp, Orientierung. Bei einem
Allgemeinbereich stehen hier zusätzlich zwei Zeitangaben:

Die **Betriebszeit** — Beginn und Ende der Nutzung. „24:00" als Ende ist
erlaubt und heißt Mitternacht. Ein halbes Fenster — nur Beginn oder nur
Ende — wird abgelehnt. Innerhalb gilt der Wert „Betrieb" des Raumtyps,
außerhalb „Absenkung".

Der **Tagesplan** — mehrere Zeitfenster am Tag, jedes mit eigenem
Sollwert. Für einen Bereich, der morgens wärmer sein soll als mittags.
Was kein Fenster abdeckt, ist Absenkung; der Balken unter der Tabelle
zeigt es: gefüllt ist Fenster, schraffiert ist Absenkung.

> **Steht ein Tagesplan, gilt die Betriebszeit nicht.** Sie bleibt
> stehen und wirkt wieder, sobald der Plan gelöscht ist — das Formular
> sagt es, solange ein Plan steht. Beides gleichzeitig wäre zweimal
> dieselbe Frage mit zwei Antworten.

Ein Fenster über Mitternacht gibt es nicht. Wer die Nacht überbrücken
will, trägt zwei Zeilen ein: eine bis 24:00 und eine ab 00:00.
Überschneiden dürfen sich Fenster nicht — aneinander stoßen schon: endet
eines um 08:00, darf das nächste dort beginnen, und 08:00 gehört dann
zum nächsten.

Beides dürfen nur Administratoren speichern.

**Heizzonen.** Die Heizgruppen des Zimmers, etwa Schlafzimmer und Bad.
Jede Zone bekommt ihren eigenen Sollwert. Die Zonenart sagt, was die
Zone zum Stellen hat: Thermostate, kein Stellglied, oder beides.

**Geräte.** Die Thermostate je Zone, mit Batteriestand, letzter Meldung
und dem Schalter **nur messen**. Hier wird auch getauscht: ein Gerät aus
dem Reserve-Pool nimmt den Platz des alten ein, das alte wird
ausgemustert.

**Verlauf.** Die gemessenen Temperaturen als Kurve, mit dem Sollwert als
Linie. Zeigt, **ob** geheizt wurde.

**Engine.** Die sechs Schichten der letzten Auswertung, mit Eingangs-
und Ausgangswert und einer Begründung je Schicht. Zeigt, **warum** der
Sollwert so ist. Das ist die Seite für jede Frage, die mit „warum" anfängt.

**Übersteuerung.** Die laufenden und abgelaufenen Wunschtemperaturen des
Zimmers, mit Quelle (Rezeption oder Gast am Thermostat) und Ablauf. Hier
wird eine Übersteuerung auch vorzeitig beendet.

Steht dort **„30 °C → begrenzt auf 25 °C"**, hat die Kappung des Raumtyps
gegriffen: eingetragen sind 30, wirksam 25. Bis zum 26.10.2026 stand an
dieser Stelle nur „30 °C" — also eine Zahl, die nicht galt.

Und der Grund, warum eine Übersteuerung endete, steht dahinter:

| Text | Heißt |
|---|---|
| ersetzt (neue Drehung) | der Gast hat nochmal gedreht |
| mit der Abreise beendet | Check-out |
| durch Sperre beendet | jemand hat die Übersteuerung des Zimmers gesperrt |
| abgelaufen | die Dauer war um |
| manuell aufgehoben | über die Oberfläche beendet, ohne Grund |
| irgendein anderer Text | genau das, was jemand beim Aufheben notiert hat |

## Ein Zimmer löschen

Der Knopf sitzt bei den Stammdaten. **Ein Zimmer, in dem schon geheizt
wurde, lässt sich nicht löschen** — die Steuerung weist es ab und nennt,
was daran hängt: die Verlaufszeilen der Steuerung, die Belegungen und die
Übersteuerungen.

**Warum das so ist.** Diese Daten hängen am Zimmer und würden mit ihm
verschwinden, für alle vergangenen Tage. Danach ist die Frage „warum war
das Zimmer im Februar kalt" nicht mehr beantwortbar, und eine Belegung,
die nicht mehr da ist, fehlt auch in der Abrechnung.

**Was stattdessen geht.** Ein Zimmer, das nicht mehr genutzt wird, bleibt
stehen; ohne Belegung heizt es auf den Frostschutz-Wert und kostet nichts.
Umbenennen, einem anderen Raumtyp zuordnen oder die Zonen ändern geht
jederzeit — nur das Löschen nicht.

**Ein versehentlich angelegtes Zimmer**, das ein paar Stunden mitgelaufen
ist, kann Ihr Administrator mit einem Handgriff am Server freimachen. Der
steht im RUNBOOK; er sichert vorher und löscht den Verlauf bewusst.

## Die Sperre für Übersteuerungen

Der Schalter oben rechts verhindert, dass eine Drehung am Thermostat
übernommen wird. Gedacht für Zimmer, in denen Gäste die Einstellung
verstellen und sich danach beschweren. Er sperrt **nicht** die
Wunschtemperatur von der Rezeption.

Beim Sperren wird gefragt, **wie lange**:

| Form | Gilt | Wann richtig |
|---|---|---|
| Bis Check-out | endet mit der Abreise von selbst, solange danach nichts gebucht ist | der Regelfall: es geht um **diesen** Gast |
| Dauerhaft | bleibt, bis jemand sie aufhebt | das Zimmer selbst soll kein bedienbares Rad haben |

**Warum die Frage gestellt wird.** Eine dauerhafte Sperre, die niemand
zurücknimmt, trifft den **nächsten** Gast: er dreht am Rad, nichts
passiert, und an der Rezeption gibt es keine Erklärung dafür — die
Ursache ist eine Entscheidung von vorletzter Woche. „Bis Check-out"
nimmt diese Sorge weg; der Belegungsabgleich löst die Sperre mit der
Abreise.

**Eine Einschränkung, die man kennen muss (Stand 09.12.2026).** Der
Abgleich löst die Sperre heute nur, wenn das Zimmer nach der Abreise
auch wirklich auf **„frei"** wechselt. Steht für dasselbe Zimmer schon
die nächste Buchung — am selben Tag der Normalfall —, lautet der Status
„reserviert", und die Sperre **bleibt stehen**. Dann trifft sie doch den
nächsten Gast, genau wie bei der dauerhaften Form.

Bis das behoben ist, gilt der Handgriff: wer eine Sperre „bis Check-out"
setzt und das Zimmer am Abreisetag wieder vergeben ist, hebt sie **von
Hand** auf. Die Zeile unter dem Knopf sagt, ob sie noch steht. Dasselbe
gilt für eine laufende Wunschtemperatur — siehe „Abreise verschiebt
sich".

Ist gesperrt, steht unter dem Knopf, **welche Form** gilt. Das ist die
Zeile, die sagt, ob sich jemand später darum kümmern muss.

**Im Allgemeinbereich gibt es nur „dauerhaft".** Eine Bar hat keine
Abreise — eine Sperre „bis Check-out" würde dort nie enden, und ein
Versprechen ohne Einlösung ist schlechter als keines. Die Auswahl sagt
das an der Stelle, an der man sie sucht.

Beim Sperren werden laufende Wunschtemperaturen des Zimmers aufgehoben;
die Auswahl nennt ihre Anzahl, bevor man sich entscheidet.

**Was am Gerät passiert, wenn der Gast trotzdem dreht.** Das Rad lässt
sich bewegen — die Sperre liegt in der Steuerung und nicht im Knopf. Die
Drehung wird nicht übernommen, und die Steuerung schickt den gültigen
Wert beim nächsten Lauf an den Heizkörper zurück. Bis das Gerät den
Befehl abholt, kann noch eine Funkperiode vergehen: ein Thermostat
empfängt nur im Fenster nach einer eigenen Meldung.

Am Gerät steht in dieser Zeit der gedrehte Wert, und das Zimmer heizt
kurz danach. Im **Verlauf** ist dieser Ausschlag sichtbar — das ist
Absicht, dort wird gezeigt, was am Heizkörper tatsächlich galt.

Dauerte es früher deutlich länger, war das ein Fehler und ist behoben
(30.10.2026): die Steuerung merkte die Abweichung erst nach Stunden, weil
sie gegen den zuletzt **selbst gesendeten** Wert verglich und der
unverändert richtig war. Wird es wieder lang, gehört das gemeldet und
nicht abgewartet.

## Einen Wert setzen und gleich festhalten

Im Reiter **Übersteuerung** steht beim Eintragen einer Wunschtemperatur
ein Häkchen: **„Gast kann bis Check-out nicht ändern"**. Es ist aus, und
es ist nur mit der Dauer **„Bis Check-out"** wählbar — bei jeder anderen
Dauer läuft die Wunschtemperatur ab, während der Gast noch im Haus ist,
und die Sperre bliebe für einen Wert stehen, den niemand mehr gesetzt
hat.

Mit dem Häkchen passiert beides in einem Schritt: die Wunschtemperatur
wird gesetzt **und** das Rad im Zimmer stillgelegt. Beides endet mit der
Abreise.

**Das ist nicht derselbe Weg wie der Schalter oben rechts.** Der hebt
beim Sperren laufende Wunschtemperaturen auf — er ist für „hier soll
niemand mehr drehen" gebaut. Wer damit einen gerade eingetragenen Wert
festhalten wollte, löschte ihn: erst sperren hebt die Wunschtemperatur
auf, erst eintragen und dann sperren ebenso. Das Häkchen hebt nichts
auf, weil es den Wert gerade selbst anlegt.

**Die Rezeption bleibt handlungsfähig.** Während dieser Sperre kann
Personal die Wunschtemperatur weiter ändern — nur das Rad im Zimmer
bleibt ohne Wirkung. Sonst bräuchte eine Korrektur drei Handgriffe
(aufheben, neu setzen, wieder sperren), und beim mittleren wäre das Rad
kurz frei.

**Im Allgemeinbereich gibt es das Häkchen nicht** — dieselbe Begründung
wie oben: keine Abreise, kein Ende.

Die dauerhafte Sperre bleibt unverändert: sie sperrt alles, auch die
Eingabe von der Rezeption, und ihr Weg zurück ist der Schalter oben
rechts.

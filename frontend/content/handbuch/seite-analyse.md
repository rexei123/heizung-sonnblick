---
titel: Analyse
kategorie: Die Seiten
stichworte: Analyse, Auswertung, Heizbedarf, Komfortquote, Heizgradtage, Wetter, Energiesignatur, Vergleich, Etage, Himmelsrichtung, Raumtyp, Ventile, Heizkörper, entlüften, Verlauf, Historie, CSV, Auffälligkeiten, Regeln, Befund, Vorschlag, Tipps, Wegklicken, Einstellung öffnen, sammelt Daten, ungültige Ventilwerte, ohne Rückplatte, nicht eingemessen, Motor läuft ins Leere, unbekannt
rollen: alle
stand: 2026-12-15
route: /analyse
---

Diese Seite beantwortet eine Frage, die auf keiner Zimmerseite steht:
**wie heizt das Haus als Ganzes** — gegen die Belegung und gegen das
Wetter.

Der Menüpunkt hieß bis zum 05.12.2026 „Temperaturverlauf" und war leer.

## Der Zeitraum gilt für alle Unterreiter

Oben rechts: **7 Tage**, **30 Tage**, **Saison** (ab 1. September). Die
Tage sind Ortszeit-Tage des Hauses, und der **laufende Tag ist dabei** —
er ist noch unvollständig, und die Spalte „Messwerte" sagt, wie viel
hinter ihm steht.

## Wenn ein Unterreiter nichts zeigt

Ein **grauer, pulsierender Kasten** heißt „wird geladen" und steht höchstens
ein paar Sekunden. Bleibt er länger stehen, ist das ein Fehler und kein
Zustand — melden Sie ihn.

Geht der Abruf schief, steht seit dem 08.12.2026 ein **Satz** da, welche
Zahlen fehlen, und daneben der Knopf **Wiederholen**. Ein Klick holt nur
diesen einen Unterreiter neu; die Seite muss nicht neu geladen werden.

## Unterreiter „Haus"

Eine Zeile je Tag:

- **Innen** — die mittlere Zimmertemperatur, in zwei Stufen gerechnet:
  erst je Zimmer über seine Thermostate, dann über die Zimmer. **Jedes
  Zimmer zählt einmal**, auch wenn zwei oder drei Fühler darin hängen —
  wie viele es sind, ist eine Frage der Montage und keine Aussage über
  das Haus. Innerhalb eines Zimmers wird nach der Zahl der Meldungen
  gewichtet: ein halb ausgefallener Fühler zieht das Zimmermittel damit
  nicht so stark wie ein vollständiger. Ein Thermostat **ohne Zimmer**
  (im Vorrat) zählt nicht mit.
- **Außen** — aus den Wetterdaten derselben Quelle wie im zweiten
  Unterreiter.
- **Belegung** — Anteil der belegten Zimmer, mit den Zahlen dahinter.
- **Ventilöffnung** — die mittlere Ventilstellung des Tages in Prozent,
  in denselben zwei Stufen gerechnet wie „Innen". Siehe unten, der am
  leichtesten missverstandene Wert.
- **Komfort** — Anteil der Zeit, in der belegte Zimmer ihren Sollwert
  halten. Toleriert wird nur nach unten: ein Zimmer, das **zu warm** ist,
  hat kein Komfortproblem.
- **Absenkstunden** — Stunden, in denen ein freies Zimmer unter der
  Komforttemperatur seines Raumtyps stand.
- **Panels** — echte Kilowattstunden, aus dem Zähler der Infrarot-Panels.

**CSV (Tageszeilen)** gibt dieselben Zahlen als Datei: Semikolon als
Trenner, Komma als Dezimaltrenner, Datum in Ortszeit. Sie öffnet sich in
Excel ohne Nacharbeit.

### Der Heizbedarf ist kein Verbrauch

Das Haus heizt mit Gas und hat **keinen Zähler je Zimmer**. Messbar ist
nur, wie weit die Ventile offen standen. Genau das steht in der Kachel:
die **mittlere Ventilöffnung in Prozent** über den gewählten Zeitraum.
0 Prozent heißt „alle Ventile zu", 100 Prozent „alle ganz offen".

Gerechnet wird in zwei Stufen, wie bei der Innentemperatur: erst je
Thermostat, dann je Zimmer, dann über die Zimmer. **Jedes Zimmer zählt
einmal**, auch wenn drei Heizkörper darin hängen.

**Die Zahl ist kein Verbrauch.** Zwei Zimmer mit gleicher Ventilöffnung
können verschieden viel Wärme aufgenommen haben, weil Heizkörpergröße
und Vorlauftemperatur nicht eingehen. Sie taugt zum **Vergleich** —
dieses Zimmer gegen jenes, diese Woche gegen die vorige — und nicht als
Rechnung. Wer sie gegen die Gasrechnung hält, vergleicht zwei
verschiedene Dinge.

**Darunter steht die Veränderung** gegenüber dem Vorzeitraum gleicher
Länge: bei 7 Tagen gegen die 7 Tage davor. Weniger steht grün, mehr
steht grau — und nie rot. Mehr Ventilöffnung ist bei Kälte richtig, und
weniger ist nicht immer gut: fällt ein Thermostat aus, wird die Zahl
ebenfalls kleiner, weil nur gezählt wird, was gemeldet wurde. Deshalb
steht die Zahl der Messwerte daneben.

**„≈ 6,4 h Volllast je Zimmer und Tag"** ist dieselbe Zahl, anders
aufgeschrieben: so lange müsste ein Ventil ganz offen stehen, um über
den Tag auf dieselbe mittlere Öffnung zu kommen. Auch das ist ein
Vergleichswert und keine Betriebsstunde der Heizung.

**„Normal für diese Kälte"** kommt später. Die Einordnung braucht die
Energiesignatur; solange die noch Daten sammelt, steht das auch so da.

### Die alte Zahl „Ventilstunden-%"

Bis zum 08.12.2026 stand in der Kachel der **Heizbedarf-Index** in der
Einheit „Ventilstunden-%" — Ventilöffnung mal Dauer, über alle
Thermostate summiert. Auf dem Haus waren das über sieben Tage rund
**464 177**, und mit dieser Zahl kann niemand etwas anfangen: sie wächst
mit jedem zusätzlichen Thermostat und mit jedem Tag Zeitraum, zwei
Zeiträume verschiedener Länge sind damit nicht vergleichbar.

Sie ist nicht verschwunden, nur nicht mehr auf der Seite: In der
**CSV-Datei** steht sie weiter als eigene Spalte, neben der neuen
Prozentspalte. Die Umrechnung ist eine Division durch die gemessenen
Thermostatstunden — 464 177 geteilt durch rund 17 472 Stunden sind
knapp 27 Prozent. Auch sie hieß nie kWh.

Auf der **Achse der Energiesignatur** stand sie bis zum 09.12.2026
ebenfalls weiter, mit der Begründung, die Ausgleichsgerade sei auf diese
Größe gelegt. Auch dort steht jetzt die mittlere Ventilöffnung in
Prozent: der Teiler ist für alle Tage **derselbe** (Zahl der Thermostate
mal 24 Stunden), und damit werden Punkte und Gerade gleich verschoben —
die Gerade bleibt die Gerade, nur in lesbarer Einheit. In der Oberfläche
kommt „Ventilstunden-%" damit **nicht mehr vor**.

## Unterreiter „Wetter und Energie"

**Woher die Wetterdaten kommen.** Vom GeoSphere Austria Data Hub, der
Quellenhinweis steht unten auf der Seite. Die nächstgelegene Messstation
ist ein paar Kilometer entfernt; sie misst **keine Globalstrahlung**, die
kommt deshalb von einer zweiten Station. Welche Stationen es sind, steht
oben im Kasten.

**Heizgradtage (HGT 20/12)** sind die österreichische Rechengröße für
„wie kalt war es, gemessen am Heizbedarf": ein **Heiztag** ist ein Tag mit
Außen-Tagesmittel unter 12 °C, und die Heizgradtage eines solchen Tages
sind 20 °C minus das Tagesmittel. Einheit: Kelvintage (Kd). An milden
Tagen null.

> Die **deutsche** Rechnung (VDI 2067) nimmt 15 °C als Heizgrenze und
> ergibt andere Zahlen. Wer Werte aus deutschen Quellen vergleicht, muss
> das wissen.

**Die Energiesignatur** legt eine Gerade durch die Tage: mittlere
Ventilöffnung über Heizgradtagen. Je kälter, je mehr — die Gerade sagt,
wie viel mehr, und zwar in Prozentpunkten je Kelvintag. Tage
**über** der Linie sind die interessanten: dort wurde mehr geheizt, als
das Wetter erklärt. Sie sind im Streubild farblich abgesetzt und unter
dem Bild aufgezählt.

**„Sammelt Daten".** Solange zu wenige Tage mit Wetterdaten vorliegen,
gibt es keine Signatur — eine Gerade durch drei Punkte ist keine
Aussage. Der Kasten oben sagt dann, wie viele Tage noch fehlen. Dasselbe
Gate gilt für die wetterabhängigen Auffälligkeiten.

## Unterreiter „Vergleich"

Dieselbe Frage dreimal: **Etage**, **Himmelsrichtung**, **Raumtyp**. Die
Knöpfe oben rechts schalten um; die Auswahl bleibt, wenn Sie den Reiter
wechseln und zurückkommen.

**Verglichen wird nur, was belegt war** — und immer im selben Zeitraum,
also beim selben Wetter. Der Satz dazu steht über der Tabelle, weil er
zur Zahl gehört: ein freies Zimmer auf 18 °C würde eine Etage sonst
sparsam aussehen lassen, ohne dass dort jemand sparsam geheizt hat.

**Auch die Innentemperatur zählt Zimmer und nicht Fühler**: erst das
Mittel je Zimmer, dann über die Zimmer der Gruppe. Ein Zimmer mit zwei
Thermostaten bringt doppelt so viele Messwerte mit wie eines mit einem —
es wäre sonst doppelt so laut.

**Die Ventilöffnung zählt ebenfalls Zimmer**, in denselben zwei Stufen,
und steht auch hier in Prozent (seit 08.12.2026 statt der Rohzahl in
„Ventilstunden-%"). Sonst hätte die Etage mit den meisten Zimmern den
höchsten Wert, und der Vergleich würde die Größe der Gruppe messen.
Gerechnet wird je Zimmer **mit Daten** — die Zahl steht in der Spalte
„Zimmer" in Klammern. Melden nicht alle davon eine Ventilstellung, sagt
die Zelle das („2 mit Ventildaten").

**Die Himmelsrichtungen sind zu vieren zusammengefasst**: Nord und
Nordost zu **Nord**, Ost und Südost zu **Ost**, Süd und Südwest zu
**Süd**, West und Nordwest zu **West**. Acht Gruppen mit je zwei Zimmern
ergeben keinen Vergleich.

### Die drei Spalten für die Gäste

- **Gast dreht hoch** — der Gast hat am Drehring einen Wert gewählt, der
  **über** dem lag, den die Steuerung in diesem Moment gesetzt hatte.
  Viele davon in einer Gruppe heißen: dort ist es zu kalt.
- **Gast dreht runter** — das Gegenteil.
- **ohne Richtung** — es war nicht auffindbar, was die Steuerung damals
  gesetzt hatte. Diese Drehungen werden **nicht** geraten; sie stehen in
  einer eigenen Spalte.

Entscheidend ist der Vergleich mit dem **damaligen** Sollwert, nicht mit
der Komforttemperatur: war nachts abgesenkt, ist eine Drehung auf 20 °C
ein „hoch", auch wenn 20 unter der Komforttemperatur liegt.

Was die Rezeption über die Oberfläche setzt, zählt hier **nicht** mit.
Das ist kein Hinweis auf ein kaltes Zimmer, sondern unser eigener
Eingriff.

## Unterreiter „Ventile"

Zwei Listen, zwei verschiedene Fragen. Beide sind sortierbar — ein Klick
auf den Spaltenkopf.

**Am Limit.** Das Ventil stand lange ganz offen. Die Spalte „Soll am
Limit" trennt die zwei Fälle:

- **ja** — der Heizkörper ist knapp bemessen, aber das Zimmer hält seine
  Temperatur. Eine Beobachtung, kein Auftrag.
- **nein** — jetzt ist es ein Befund: entlüften, Heizkörper oder Vorlauf
  prüfen.

Beurteilt wird das **an den Messwerten am Limit**, nicht am Tagesmittel.
Ein Zimmer, das nachts abgesenkt sein Soll hält und tagsüber am Anschlag
scheitert, steht deshalb als „nein" da — und das ist richtig.

Ein **„–"** heißt: war nie am Limit. Das ist kein verfehltes Soll.

**Zu warm ohne Heizen.** Das Ventil ist zu und das Zimmer ist trotzdem
wärmer als sein Sollwert. Die Wärme kommt von woanders, und **woher,
sagen die Daten nicht**. In Frage kommen vier Dinge: Sonne,
Nachbarwärme, eine Steigleitung in der Wand, ein Ventil, das nicht
schließt. Die Liste nennt alle vier und wählt keines aus — das sieht man
im Zimmer.

> Hier wird **nicht** auf Belegung gefiltert, anders als im Vergleich:
> ein Ventil am Anschlag ist auch in einem leeren Zimmer ein Befund. Wie
> viele Messwerte aus belegter Zeit stammen, steht in der Spalte
> „Messwerte" in Klammern.

**Je Gerät, nicht je Zone.** Eine Zone mit zwei Thermostaten hat zwei
Heizkörper; ein Mittelwert würde den einen hinter dem anderen
verstecken. Zimmer und Zone stehen in jeder Zeile, und das Zimmer ist
ein Link.

Die Grenzen stehen über jeder Liste: ab wann „offen", ab wann „zu", ab
wie viel Grad „zu warm", ab welchem Zeitanteil eine Zeile überhaupt in
der Liste steht, und ab welchem Anteil das Soll am Limit als gehalten
gilt. Die letzten zwei sind **zwei** Zahlen, auch wenn beide bei 50 %
beginnen: die eine entscheidet, ob ein Gerät in der Liste steht, die
andere, wie es dort beurteilt wird. Wer die Liste kürzer haben will,
verschärft damit nicht nebenbei das Urteil.

Alle Grenzen sind einstellbar, und die Texte lesen sie aus der
Einstellung — deshalb stimmen sie auch nach einem Nachjustieren.

## Wann ein Ventilwert nicht gilt

**Seit 15.12.2026.** Ein Thermostat meldet seine Ventilstellung in jeder
Messung — auch dann, wenn der Motor gar nichts bewegt hat. Drei Fälle:

- Das Gerät hängt **nicht mehr an der Rückplatte**. Der Motor hat sie
  beim Schließen abgedrückt; das Gerät sitzt noch am Heizkörper, aber
  ohne Verbindung zum Ventil.
- Das Gerät ist **nie eingemessen** worden. Es kennt seinen Weg zwischen
  „ganz zu" und „ganz offen" nicht, und meldet dann rechnerisch 0 %.
- Der **Motor läuft ins Leere**. Er bewegt sich, ohne gegen etwas zu
  drücken.

In allen drei Fällen ist die gemeldete Zahl nicht falsch, sondern **ohne
Gegenstand**: ein Ventil, von dem das Thermostat abgefallen ist, ist
weder offen noch zu. Solche Werte gelten deshalb als **unbekannt** und
zählen in diesem Reiter **nirgends** mit:

| Wo | Was das heißt |
|---|---|
| Unterreiter „Ventile" | Das Gerät steht in keiner der beiden Listen |
| Heizbedarf (Unterreiter „Haus") | Seine Ventilstellung geht nicht in die Hauptzahl ein |
| Unterreiter „Vergleich" | Weder in das Zimmer- noch in das Gruppenmittel |
| Auffälligkeiten mit Ventilbezug | Sechs Regeln, siehe unten |

Betroffen sind die Regeln **„Ventil am Limit"**, **„Zu warm ohne
Heizen"**, **„Frei und Ventil offen"**, **„Kühlt schnell aus"**, **„Nach
Abreise warm"** und **„Thermostate gegeneinander"**. Alle anderen Regeln
sind unberührt — und das gilt auch für die **Temperatur** dieser Geräte:
ein Thermostat ohne Rückplatte misst den Raum weiter richtig, nur sein
Ventil sagt nichts. Die Innentemperatur des Hauses verschiebt sich
dadurch also nicht.

**Über den Listen steht, wie viele Geräte betroffen sind** — „N Geräte
ohne gültige Ventilwerte im Zeitraum", mit einem ⓘ daneben. Gezählt wird
dort, wer im ganzen Zeitraum **keinen einzigen** gültigen Wert hatte. Ein
Gerät, das gestern abgefallen war und heute wieder hängt, steht nicht in
der Zahl; seine Werte von gestern bleiben trotzdem draußen.

Welches Gerät betroffen ist und warum, steht auf der Seite
**[Thermostate](/handbuch/seite-thermostate)** — dort mit Pille, Zimmer und
Grund.

> **Warum die Listen dadurch kürzer werden.** Wer vor dem 15.12.2026 sieben
> Zimmer in „Am Limit" gesehen hat und heute keines, liest nicht, dass die
> Heizkörper repariert wurden. Die Geräte sind aus der Rechnung gefallen,
> weil ihre Zahlen nie welche waren. Der Auftrag steht jetzt unter
> Thermostate, und er heißt „Rückplatte" und nicht „entlüften".

## Unterreiter „Auffälligkeiten"

Zwanzig Regeln sehen die letzten Tage durch und melden, was auffällt.
Jede Zeile sagt drei Dinge: **was gemessen wurde**, **wie groß es ist**
und **was zu tun wäre** — mit Ziel und, wo die Regel einen Wert nennen
kann, mit dem Paar „alt → neu".

**Eine Karte je Regel, nicht je Zimmer** (seit 09.12.2026). Was viele
Zimmer gleichzeitig betrifft, steht als **eine** Karte da, mit der Zahl
im Titel: „Frei, aber Ventil offen: 23 Zimmer". Darunter klappt die
Liste der Zimmer auf — nach Dringlichkeit geordnet, das deutlichste
oben, jedes mit seiner eigenen Zahl und als Link auf die Zimmerseite.

Vorher war jedes Zimmer eine eigene Karte mit demselben Satz. Am
09.12.2026 waren das **93 Karten**, davon 84 aus neun Regeln; die Liste
war damit so lang, dass das Einzelne darin nicht mehr auffiel. Es sind
jetzt rund zwölf.

**Weggeklickt wird die Karte**, nicht ein Zimmer darin: „die
Abreise-Nachläufe habe ich gesehen" ist die Entscheidung, die jemand
hier trifft. Sie kommt von selbst zurück, wenn die Zahl der Zimmer um
die Hälfte wächst — das stand schon immer so im Handbuch und wirkt bei
diesen Regeln erst jetzt, weil eine Einzelkarte immer bei einem Zimmer
blieb.

**Gerechnet wird im Hintergrund, etwa halbstündlich.** Über der Liste
steht **„Stand: 14:37"** mit dem Abstand zu jetzt. Der Durchgang über
alle zwanzig Regeln braucht rund zwanzig Sekunden — länger, als ein
Browser auf eine Antwort wartet. Bis zum 09.12.2026 lief er beim
Öffnen der Seite, und die Seite lud deshalb **nie fertig**. Jetzt liest
sie einen fertigen Stand und ist sofort da.

Steht statt der Liste **„Die Auffälligkeiten werden gerade
berechnet"**, ist der erste Durchgang noch nicht fertig — nach einem
Neustart des Systems etwa. Das ist kein Fehler und in höchstens einer
halben Stunde vorbei; der Knopf daneben sieht erneut nach. Dasselbe
sagt die Tipps-Kachel auf dem Dashboard in diesem Fall.

**Wegklicken und Zurückholen wirken sofort**, auch wenn der Stand
älter ist: die Entscheidung des Menschen wird bei jedem Aufruf frisch
dazugelesen und wartet nicht auf den nächsten Durchgang.

**Dieser Unterreiter hat keinen Zeitraum-Umschalter**, und das ist
Absicht. Die Schwellen der Regeln sind auf das Fenster geschrieben, das
in der Einstellung steht („an vier von sieben Tagen"); mit einem
Umschalter wären es Aussagen, die sich mit der Ansicht ändern. Das
Fenster steht deshalb oben im Text der Seite. Die Knöpfe oben rechts
bleiben sichtbar und wirken hier nicht.

**Die Schranke steht hinter dem ⓘ über der Liste** (seit 10.12.2026).
Ein Klick auf das Zeichen zeigt den Satz, ein zweiter nimmt ihn wieder
weg. Vorher stand er als Absatz da und war zusammen mit dem Fenster und
dem Rechenstand länger als die Liste darunter. Eine Regel, die eine
**Gruppe** betrifft, meldet erst ab einer Mindestzahl betroffener Zimmer
oder einem Mindestanteil der Gruppe. Beides ist einstellbar, und die Seite liest es
aus der Einstellung. Für ein **einzelnes Zimmer**, ein **einzelnes Gerät**
und für das **ganze Haus** gilt die Schranke nicht — sonst würde genau
der Einzelfall verschwinden, um den es geht.

**Allgemeinbereiche kommen in den Gast-Regeln nicht vor** (seit
09.12.2026). Rezeption, Flur und Speisesaal sind immer „frei" — sie
haben keinen Gast. Vier Regeln sehen deshalb nur Gästezimmer: „frei und
zu warm", „frei, aber Ventil offen", „heizt nach der Abreise weiter"
und „zu früh vorgeheizt". Die Rezeption stand bis dahin als Befund in
der Liste.

**Zwei Thermostate in einem Zimmer laufen nicht gegeneinander, wenn
sie verschiedene Ziele haben.** Die Regel vergleicht seit dem
09.12.2026 nur Geräte **derselben Heizzone** und nur Stunden, in denen
sie denselben Sollwert gemeldet haben. Eine Suite mit Bad-Thermostat
ist sonst ein Dauerbefund: das Bad steht höher, sein Ventil ist offen,
das Zimmer ist warm und schließt — zwei Regelkreise, die beide richtig
arbeiten.

**„Die Etage war morgens kalt" braucht mehrere Morgen.** Ein einzelner
kalter Morgen ist Wetter, kein Muster; die Regel meldet erst ab einer
Mindestzahl von Morgen im Fenster (einstellbar, Vorgabe drei von
sieben).

**Wird in beide Richtungen gedreht, gibt es keinen Befund.** Wenn die
Gäste eines Raumtyps in derselben Woche hoch **und** runter drehen,
sagt das über den Sollwert nichts — ein Vorschlag daraus wäre geraten.
Bis zum 09.12.2026 stand der Befund da, mit dem Zusatz „kein
Vorschlag"; das war eine Zeile, die nichts zu tun gab.

**„Sammelt Daten" ist nicht „alles in Ordnung".** Zwei Regeln brauchen
eine Wetterreihe. Solange die zu kurz ist, stehen sie in einer eigenen
Liste unten — seit dem 10.12.2026 mit einer Zeile je Regel, die sagt,
worauf gewartet wird: „wartet auf Wetterdaten: 5 von 14 Tagen". Sie
werden nicht weggelassen — eine fehlende Regel sähe aus wie eine, die
nichts gefunden hat.

**Der Hinweis über der Liste: „Daten vor dem … nur eingeschränkt
aussagekräftig".** Vom 28.11. bis zum 10.12.2026 hat die Steuerung keine
Sollwerte an die Thermostate geschickt — die Zimmer heizten nach dem
Wert, der zuletzt im Gerät stand, und sind nie abgekühlt. Reicht der
gewählte Zeitraum in diese Tage hinein, steht der Hinweis über der
Befundliste und nennt den Tag, ab dem wieder gesteuert wurde. Die Befunde
darunter sind richtig gerechnet; sie beschreiben nur eine Anlage, die
nicht geregelt wurde. Der Hinweis verschwindet von selbst, sobald der
Zeitraum ganz hinter diesem Tag liegt.

**Die Regel „Zu früh vorgeheizt" schweigt bis zwei Wochen danach** und
steht in der Liste der wartenden Regeln, mit dem Tag, ab dem sie wieder
urteilt. Sie vergleicht, wann ein Zimmer anfängt zu heizen, mit dem
Zeitpunkt, zu dem es warm sein muss — und in ungeregelten Tagen war
jedes Zimmer von Anfang an warm. Ein Befund daraus würde zum Späterlegen
der Vorheizzeit auffordern und damit kalte Zimmer bei der Anreise
erzeugen. Zwei Wochen, weil das Auswertungsfenster selbst eine Woche
lang ist: erst danach liegen die vollen sieben Tage im geregelten
Betrieb.


**In der Karte stehen keine Messfelder mehr** (seit 10.12.2026).
Darunter standen Zeilen wie „faktor: 4.2" und „median vorlauf h: 8.00" —
die Zwischenwerte, mit denen die Regel gerechnet hat. Was davon zählt,
steht im Befundtext; die vollständigen Zahlen stehen weiterhin in der
CSV-Ausgabe und in der Schnittstelle. In der **aufklappbaren
Zimmerliste** einer Sammelkarte bleibt der Wert je Zimmer stehen: dort
ist er die Antwort auf „welches Zimmer wie weit".

**Zahlen sind deutsch geschrieben** (seit 10.12.2026): Komma statt
Punkt, und keine Nachkommastelle, die nichts sagt. „8 Stunden" statt
„8.00 Stunden", „0,85 Grad je Stunde", „das 4,2-fache".

**Wegklicken blendet aus, es löscht nicht.** Das × **oben rechts** in
der Karte nimmt sie aus der Liste (seit 10.12.2026 steht es dort, mit
dem Hinweis „Wegklicken" beim Überfahren; vorher war es ein Knopf
zwischen Befund und Vorschlag, also mitten im Satz); der Knopf „Weggeklickte zeigen" holt sie zurück, und
dort nimmt „Zurückholen" das Wegklicken wieder auf. Wer wegklickt,
klickt den **Zahlenstand** weg, den er gesehen hat: wächst der Fall
deutlich, erscheint er von selbst wieder, und die Zeile sagt dann, seit
wann. Endet der Fall, verliert er seine Markierung — kommt er Wochen
später zurück, ist er ein neuer Fall und keine alte Entscheidung.

Jedes Wegklicken steht im Änderungsprotokoll, mit den Zahlen des
Befunds. Nachvollziehbar ist damit nicht nur, **dass** jemand geklickt
hat, sondern **was** er weggeklickt hat.

**Betroffene Zimmer sind Links** — in der aufklappbaren Liste einer
Sammelkarte wie in der Zeile „Betrifft (2 Zimmer):" einer Gruppen-Regel
—, wo die Antwort eine Kennung dazu hat:
die Anzeige bleibt die Zimmernummer („12a" bleibt „12a"), der Link führt
auf die Zimmerseite. Fehlt die Kennung, steht die Nummer als Text —
lieber kein Link als einer, der ins Leere führt. Die Zahl in der
Klammer ist die Länge **dieser Liste** und seit dem 10.12.2026 dort:
vorher stand daneben die Grundmenge der Gruppe („8 von 11"), und wer
nachzählte, fand acht Namen neben einer Elf. Wie viele Zimmer die Gruppe
hat, sagt der Befundsatz. Bei der Haus-Regel zum
Heizbedarf stehen an derselben Stelle **Tage** — die, die im Streubild
des Unterreiters „Wetter und Energie" abgesetzt sind; die bekommen
keinen Link.

**„Einstellung öffnen" führt dorthin, wo der Vorschlag gilt** — auf den
Raumtyp, das Zimmer, den Tagesplan, die Nachtabsenkung oder das Gerät.
Der Knopf **öffnet** die Seite, er stellt nichts: wer dort etwas ändert,
tut es mit dem Vorschlag im Kopf und hinterlässt eine Spur, die sich
später erklären lässt. Nennt eine Regel keine Einstellung — Heizkurve am
Kessel, Vorlauf eines Strangs, ein Blick ins Diagramm —, steht **kein**
Knopf da. Ein Knopf, der auf eine Seite führt, auf der nichts von der
Sache steht, wäre schlimmer als keiner.

**Die Seite ändert nichts.** Kein Knopf hier verstellt einen Sollwert.
Der Vorschlag ist ein Vorschlag; umgesetzt wird er an der Stelle, die
dafür da ist.

## Die Tipps-Kachel auf dem Dashboard

Dieselben Regeln, auf das Wichtigste gekürzt: höchstens ein paar
Vorschläge, und nur solche, die seit mehreren Tagen in Folge bestehen.
Beide Zahlen stehen in der Kachel und kommen aus der Einstellung.

Die Tipps sind **nur für den Betreiber**. Ein Tipp schlägt vor, eine
Einstellung des **Hauses** zu ändern; das ist eine Entscheidung des
Betreibers, und ein Mitarbeiter würde dort einen Auftrag lesen, den er
nicht geben kann. Auf seinem Dashboard ist die Kachel deshalb **gar
nicht vorhanden** — kein Rahmen, kein Hinweis auf etwas, das er nicht
sehen darf. Die Liste im Reiter Analyse sieht er weiterhin, vollständig.

Sie ist **keine Warnung**: nichts Rotes, kein Alarm. Gibt es nichts
vorzuschlagen, steht das als Satz da; ist der Abruf gescheitert, steht
das ebenfalls da, mit einem Knopf „Wiederholen". Bis zum 08.12.2026 war
beides dasselbe Bild — nämlich keines —, und ein Ausfall sah aus wie
„alles in Ordnung". Jeder Tipp hat dieselben drei Wege
wie eine Zeile hier: „Einstellung öffnen", „Details" in diesen
Unterreiter, und „Wegklicken" mit derselben Wirkung und demselben
Protokoll-Eintrag. **Zurückgeholt wird hier**, nicht in der Kachel.
**Geändert wird von dort aus nichts** — die Knöpfe öffnen nur eine
Seite.

## Was noch nicht da ist

Die **Wetterprognose** wird seit dem 05.12.2026 aufgezeichnet, aber noch
nicht angezeigt: sie ist die Grundlage für die wettergeführte Steuerung,
und die kommt erst, wenn genug Daten vorliegen. Die Heizung läuft heute
**unabhängig** von diesen Daten — fällt die Wetterquelle aus, ändert sich
an der Steuerung nichts.

## Der Verlauf je Zimmer steht weiter auf der Zimmerseite

**Im Tab „Verlauf"** der Zimmer-Detailseite, und dort gehört er hin:

- die gemessenen Temperaturen der Zonen als Kurve,
- den Sollwert als gestrichelte Linie darüber — also die Antwort auf „hat
  die Steuerung das gewollt oder ist es ihr passiert",
- eine **gepunktete** Linie, wenn das Thermostat etwas anderes meldet als
  den Sollwert,
- die Belegungszeiten als Hintergrund,
- das Nachtfenster als Band.

Der Sollwert in dieser Kurve ist der **errechnete** Wert der Steuerung
für diese Zone, nicht der am Gerät gemeldete.

---
titel: Thermostate
kategorie: Die Seiten
stichworte: Geräte, Vicki, Batterie, Funkstille, nur messen, Reserve-Pool, Ventil prüfen, sortieren, Relais, Knopf am Relais, Wächter, Timer, Paketverlust, Funk, montiert, Fühler, Verlauf, Heizdauer, Einschaltanteil, kWh, Energie, CSV, Gehäusetemperatur, Rückplatte, nicht montiert, Motor läuft ins Leere, nicht eingemessen, Ventil öffnet nicht, Ventil schließt nicht, Motorstellung, einmessen
rollen: alle
stand: 2026-12-15
route: /devices
---

Alle Thermostate des Hauses in einer Liste: Bezeichnung, Zone, Zustand,
Batterie und letzte Meldung. Rund hundert Zeilen — deshalb ist die
Sortierung das wichtigste Bedienelement der Seite.

## Sortieren

Zwei Reihenfolgen: **Fehlerstatus** (Vorgabe) stellt die Geräte nach
oben, bei denen etwas nicht stimmt; **Bezeichnung** sortiert alphabetisch
und ist der Weg, ein bestimmtes Gerät zu finden.

## Die Zustände

**Nicht online (Funkstille).** Seit Längerem keine Meldung. Das ist der
Zustand, der einen Handgriff verlangt: **getauscht wird bei etwa drei
Stunden Funkstille.**

**Ventil prüfen.** Die Rückmeldung passt nicht zum Befehl — der Kopf
sitzt möglicherweise nicht richtig oder das Ventil klemmt.

**Zimmer zu warm.** Der Raum liegt deutlich über vergleichbaren, gerade
freien Zimmern. Der typische Grund ist ein abgefallener Kopf auf einem
offenen Ventil.

**Batterie niedrig / schwach.** Die Spannung über 24 Stunden liegt tief.
Eine **Information**, kein Auftrag — siehe oben, der Auftrag heißt
Funkstille. Daneben steht die Spannung in Volt; bei „unbekannt" steht
bewusst keine Zahl, weil unter drei Messwerten keine Aussage möglich ist.

**Befehle nicht angenommen.** Das Gerät übernimmt den gesendeten
Sollwert nicht. Dreimal nachgesendet, dann ist Schluss — jeder
Funkbefehl ist eine Motorbewegung. Das Gerät **funkt dabei weiter**; es
ist nicht offline, es gehorcht nur nicht. Deshalb ist das eine eigene
Auswahl und nicht Teil von „Nicht online".

Die Lage bleibt stehen, bis das Gerät einen gesendeten Wert
**bestätigt** — nicht schon dann, wenn die Steuerung ihr Ziel zufällig
auf den Wert verschiebt, den das Gerät ohnehin hält. Was zu tun ist,
steht auf der Übersichtsseite bei der gleichnamigen Kachel.

**Im Lager.** Keiner Zone zugeordnet. Reserve für einen Tausch.

### Die Montage-Pille sagt nur etwas, wenn die Frage passt

Neben jedem Gerät steht, ob es **montiert** ist. Die Frage trifft aber
nicht jedes Gerät, und seit dem 02.11.2026 sagt die Pille das auch:

| Pille | Bedeutung |
|---|---|
| **Montiert** | sitzt auf der Halterung |
| **Nicht montiert** (rot) | sitzt nicht, obwohl es regeln soll — ein Mangel (siehe unten: seit dem 15.12.2026 auch bei einem Tag ohne Rückplatte) |
| **Im Lager** (grau) | meldet sich, ist keiner Zone zugeordnet |
| **Keine Daten (30 Min)** (grau) | kein Frame, der die Montage überhaupt melden würde |
| **Fühler** (grau) | Gerät auf „nur messen". Ob es auf einem Ventil sitzt, ist für seine Aufgabe ohne Belang |
| **Relais** (grau) | ein Relais hat keine Halterung. Die Montage wird dort nicht gemeldet |

Die letzten zwei sind neu, und beide gehen auf Befunde zurück: Gerät 056
(nur messen) stand auf „Nicht montiert" in **Rot**, obwohl ein Fühler
genau das tun darf; Relais 109 stand auf „Keine Daten", obwohl es sendet
— die Montage-Meldung kommt von Thermostaten, und ein Relais hat keine.

### Wann „Nicht montiert" erscheint, und wann noch nicht

Seit dem 15.12.2026 steht **Nicht montiert** dort, wenn die letzte
Meldung **mit** Rückplatte länger als 24 Stunden zurückliegt. Darunter
bleibt es bei dem bisherigen Zusatz „Taster meldet aktuell nicht".

**Es ist dieselbe Pille, die rot wird — keine zweite daneben.** Vorher
richtete sie sich allein nach dem Montage-Nachweis: einmal belegt, blieb
sie grün, auch wenn das Gerät seither ohne Rückplatte meldete. Genau das
hat am 15.12.2026 sieben beschädigte Geräte verdeckt. Der Nachweis sagt
„es war einmal montiert", die Meldungen des letzten Tages sagen „es ist
es gerade nicht" — und das Jüngere gilt.

Der Unterschied hat einen Grund: eine Vicki kann während einer Montage,
eines Batteriewechsels oder eines Reinigungsgangs stundenlang ohne
Rückplatte melden, ohne dass etwas kaputt ist. Nach einem Tag ist das
anders.

**Umgekehrt geht es sofort.** Die erste Meldung, die die Rückplatte
wieder meldet, lässt die rote Pille verschwinden — wer aufsteckt, soll
das sehen und nicht einen Tag warten. Ein Häkchen zum Quittieren gibt es
nicht und soll es nicht geben: was von selbst verschwindet, kann man
nicht vergessen abzuhaken.

Geräte mit älterer Firmware, die die Rückplatte gar nicht melden,
bekommen diese Pille **nie**. Keine Meldung ist keine Aussage, und ein
roter Hinweis wegen eines Feldes, das ein Gerät nicht führt, hätte den
Hausmeister wegen nichts durchs Haus geschickt.

## Was am Ventil nicht stimmt

Neben der Montage können an einem Thermostat bis zu vier weitere
Befunde stehen. Sie kommen aus den Meldungen der **letzten 24 Stunden**
und verschwinden von selbst, sobald die Lage sich ändert.

Die Montage steht dabei weiter in **ihrer** Pille (siehe oben); hier
stehen die vier Befunde am Ventil:

| Pille | Heißt | Handgriff |
|---|---|---|
| **Motor läuft ins Leere** (rot) | der Motor meldet in über der Hälfte der Meldungen zu geringe Last — er fährt gegen nichts | Sitz auf dem Ventil prüfen, Adapter kontrollieren |
| **Nicht eingemessen** (gelb) | das Gerät meldet keinen gültigen Motorbereich | meist Folge einer fehlenden Rückplatte; sonst neu einmessen lassen |
| **Ventil öffnet nicht** (gelb) | Motor steht einen Tag lang ganz zu, das Zimmer bleibt trotzdem zu kalt | Ventilstift prüfen, er klemmt vermutlich |
| **Ventil schließt nicht** (rot) | Motor steht einen Tag lang ganz offen, das Zimmer ist trotzdem zu warm | Ventil prüfen — Energie läuft gegen das Fenster |

**Mehrere Pillen gleichzeitig sind normal.** Ein Gerät ohne Rückplatte
hat nichts, wogegen es einmessen könnte — „Nicht montiert" und „Nicht
eingemessen" treten deshalb meist zusammen auf, die eine an der
Montage-Pille, die andere hier. Die Reihenfolge ist die, in der man am
Heizkörper vorgeht: erst sitzt das Gerät, dann ist es eingemessen, dann
fährt der Motor gegen etwas, dann stimmt die Richtung.

**Alle fünf zählen in die Auswahl „Ventil prüfen"** und in die
gleichnamige Kachel auf der Übersichtsseite. Ein Gerät mit mehreren
Befunden zählt dort **einmal** — es ist ein Gang zum Heizkörper, nicht
zwei.

**Geräte auf „nur messen", Relais und Geräte im Lager bekommen diese
Befunde nicht.** Ein Fühler liegt im Raum und hat keinen Heizkörper, ein
Relais hat keinen Motor, ein Gerät im Lager keine Zone. Dort wäre „nicht
montiert" kein Mangel, sondern die Rolle.

**Woher die Zahlen im Hinweistext kommen.** Was dort steht — „seit 29,4
Stunden", „in 91 % der Meldungen", „0 von 492" — sind **gemessene**
Werte. Die Grenzen, ab denen ein Befund erscheint, stehen nicht im Text:
sie sind pro Haus einstellbar, und eine Zahl im Handbuch wäre nach dem
ersten Nachjustieren falsch.

**Die Motorstellung steht als Zahlenpaar da, nicht in Prozent.** „0 von
492" heißt ganz offen, „492 von 492" ganz zu. Das ist Absicht: meldet
ein Gerät keinen gültigen Bereich, ergibt die Prozentrechnung 0 — also
denselben Wert wie „ganz zu", obwohl in Wahrheit nichts darüber bekannt
ist. Genau diese Verwechslung hat dazu geführt, dass am 15.12.2026 von
zehn beschädigten Geräten nur eines in der Anzeige auffiel.

## Grenzen am Gerät

Auf der Detailseite eines Thermostats steht die Karte **Grenzen am
Gerät**. Sie sagt, in welchem Bereich das **Drehrad** verstellen darf —
im Haus 15–25 °C im Zimmer und 18–25 °C im Bad.

**Die Zahl kommt vom Gerät, nicht von uns.** Das ist der Punkt: was die
Steuerung gesendet hat, ist eine Absicht; was dort steht, ist die Antwort
des Geräts. Deshalb gibt es drei Zustände:

| Anzeige | Heißt |
|---|---|
| 15–25 °C, bestätigt vor … | das Gerät hat es gemeldet. Gültig. |
| nicht bestätigt | es hat noch nicht geantwortet. **Kein Fehler** — es meldet sich von selbst. |
| 5–30 °C, „Soll wäre 15–25 °C" | Werkseinstellung am Gerät. Der Gast kann auf 30 drehen. |

**Die Grenze gilt nur für das Rad.** Die Steuerung darf darüber hinaus
stellen: Frostschutz und Fenster-Sicherheit bleiben wirksam, ein Bad mit
Untergrenze 18 fällt im Sommerbetrieb trotzdem auf 10.

Gesetzt werden die Grenzen nicht aus der Oberfläche, sondern mit einem
Werkzeug auf dem Server — der Weg steht im Betriebshandbuch
(RUNBOOK §10ap). **Eine Änderung der Grenzen am Raumtyp wirkt also nicht
von selbst am Gerät.** Das ist Absicht: ein Klick würde sonst bis zu
45 Funkbefehle auslösen.

## Paketverlust

Auf der Detailseite eines Geräts steht neben **Signal** die Kachel
**Paketverlust**. Sie sagt, wie viel von dem, was das Gerät gesendet hat,
überhaupt angekommen ist — und zwar gemessen, nicht geschätzt: jede
Meldung trägt eine laufende Nummer, auch die verlorenen. Fehlen Nummern,
fehlen Meldungen.

**Was ein hoher Wert bedeutet.** Die Temperaturen werden lückenhaft, und
Schaltbefehle bleiben unbestätigt — bei einem Relais wiederholt die
Steuerung dann, mit wachsendem Abstand. Über **10 %** ist der Bereich, in
dem das regelmäßig passiert; der Wert steht dann in Gelb, über 25 % in
Rot.

**Ein Strich ist nicht null.** Liegen weniger als zwei Meldungen im
Fenster, gibt es keine Lücke, die man sehen könnte. Die Kachel schreibt
dann einen Strich und sagt im Hinweis, warum — eine Null würde einen
Funk behaupten, der nicht gemessen wurde.

**Ein Neustart ist kein Verlust.** Nach einem Batteriewechsel oder einem
Stromausfall beginnt die Nummernfolge von vorn. Die Kachel erkennt das,
rechnet beide Teile getrennt und weist den Neustart eigens aus.

**Was die Kachel nicht beantwortet, ist die Richtung.** Eine verlorene
Meldung kann am Funkweg, am Gateway oder am Netz dahinter liegen.

**Seit dem 27.11.2026 senden die Geräte langsamer und dafür robuster.**
Zwölf Geräte am Rand des Funkbereichs haben zuvor bis zu ein Viertel
ihrer Meldungen verloren — sie sendeten so schnell, dass das Gateway sie
kaum noch verstand. Die Umstellung gilt für das ganze Haus und kostet
jedes Gerät ein paar Hundertstel Prozent Sendezeit; zu bemerken ist sie
nur an dieser Kachel, deren Werte sinken sollten. **Ein Handgriff am
Gerät war dafür nicht nötig** und ist auch künftig keiner — die Geräte
haben die Umstellung über Funk bekommen.

## nur messen

Der Schalter sitzt auf der Zimmer-Detailseite im Tab „Geräte". Ein Gerät
auf „nur messen" liefert weiter Werte, bekommt aber keinen Sollwert
geschickt. Der Sollwert der Zone wird trotzdem errechnet und angezeigt.

Derzeit gesetzt bei **027** und **056**. Gerät **100** liegt im
Reserve-Pool.

**Beim Setzen wird das Rad am Gerät gesperrt**, beim Zurücknehmen wieder
freigegeben — ein Fühler, der unmontiert im Raum liegt, soll nicht
verstellbar sein.

**Mit einer Ausnahme seit 29.10.2026:** steht auf dem Zimmer eine
Gast-Sperre, bleibt das Rad beim Zurücknehmen der Rolle **gesperrt**. Die
Sperre hat dann einen zweiten Grund, und der gilt weiter. In diesem Fall
wird kein Funkbefehl gesendet — es gibt nichts zu ändern —, und der
Hinweis unter dem Schalter sagt es.

## Relais

Für die Infrarot-Heizkörper gibt es den Relais-Pfad im Programm. **Zwei
Relais sind in Betrieb** und schalten echte Panels: „108" an der
Rezeption und „109 Panel" an der Bar.

Hier stand bis zum 17.11.2026, es sei „ein Panel noch nicht
angeschlossen, und geschaltet wird noch nichts". Das galt bis Anfang
November.

Die Messung, von der das abhing, ist durch: der Relais-Test **T3.0** hat
am 01.11.2026 ergeben, dass ein abgelaufener Timer das Relais abfallen
lässt. Damit trägt die Grundregel des Pfades — **ein Relais wird nie
dauerhaft eingeschaltet, sondern immer nur auf Zeit.** Fällt die
Steuerung aus, geht das Panel von selbst aus.

### Der Knopf am Relais

**Zweimal kurz auf den Knopf schaltet ein Relais von Hand um.** Das ist
eine Eigenschaft des Geräts, kein Handgriff des Programms — und das
Relais **meldet den Druck von selbst**, die Steuerung erfährt es also
ohne Nachfragen.

Was dann passiert, hängt davon ab, ob das Relais **in Betrieb genommen**
ist:

| Zustand des Relais | Von Hand eingeschaltet |
|---|---|
| in Betrieb genommen | die Steuerung schaltet es wieder ab, sobald die Meldung da ist — sie will AUS, und AUS hat Vorrang |
| nur angelegt (Eingangstest) | es **bleibt an**. Vor der Inbetriebnahme schickt die Steuerung bewusst keinen Befehl |

**Für Sie heißt das:** während des Eingangstests nimmt nur derselbe
Knopf das Einschalten zurück — noch einmal zweimal kurz drücken. Im
Betrieb braucht es den Knopf nicht; wer ein Panel warm haben will,
nimmt die Übersteuerung im Programm, weil die ein Ende hat.

### Der Wächter: zwei Verfahren, ein Knopf

Ein Relais wird **nie dauerhaft eingeschaltet**, sondern immer nur auf
Zeit. Wer dafür sorgt, dass es nicht zwischendurch ausgeht, ist der
**Wächter** — und für ihn gibt es zwei Verfahren. Die Zeile „Wächter"
auf der Relais-Karte sagt, welches gerade läuft:

| Zeile | Was passiert |
|---|---|
| **Timer läuft ab, dann neu** | Das Panel geht aus, wenn die Zeit um ist, und die Steuerung schaltet es im nächsten Lauf wieder ein. Dazwischen ist es kalt. |
| **Timer wird nachgesetzt** | Die Steuerung verlängert die Zeit, solange geheizt werden soll. Das Panel bleibt durchgehend an. |

**Umgestellt wird mit dem Knopf darunter** — er heißt nach dem, was er
tut: „Timer nachsetzen lassen" oder „Timer ablaufen lassen". Nur ein
Verwalter sieht ihn, und nur bei einem Relais, das **in Betrieb
genommen** ist; vorher hat der Wächter nichts zu tun.

**Der Knopf sendet keinen Funkbefehl.** Er stellt das Verfahren um; zu
spüren ist es beim nächsten Lauf der Steuerung, also binnen einer
Minute. Die Meldung danach nennt die Zeiten in Sekunden.

**Wann man umstellt.** „Timer läuft ab, dann neu" ist die Vorgabe und
für die meisten Fälle richtig. Erreicht ein Raum sein Soll trotz
laufender Heizung **nie**, lohnt der Blick auf die Einschaltdauer: liegt
sie deutlich unter 100 Prozent, während es zu kalt ist, bremst nicht das
Panel, sondern die Totzeit nach jedem Ablauf. Dann ist „Timer wird
nachgesetzt" das passende Verfahren — zum Preis von mehr Funkverkehr zu
diesem einen Gerät.

### Zwei Zeilen auf der Relais-Karte, die leicht falsch gelesen werden

**„Einschaltungen (gemeldet)"** zählt, wie oft das Relais **gemeldet
hat**, dass es angelaufen ist — jede beobachtete Einschaltung, auch über
den Knopf am Gerät oder nach einer Stromrückkehr.

Die Zeile hieß bis zum 13.11.2026 „Schaltzyklen der Steuerung" und
zählte nur Befehle, die die Steuerung gesendet und das Gerät bestätigt
hat. Das war genauer gemeint, als es trug: am 12.11. hat das Panel an
der Rezeption zweimal eingeschaltet und die Zeile zeigte **eine**. Der
Grund war Buchführung, nicht Funk — der Wunsch der Steuerung kippte,
bevor die Bestätigung eintraf, und danach ließ sich die Bestätigung
keinem Befehl mehr zuordnen.

Was die Zahl **nicht** sagt: wie oft geschaltet wurde, während das Gerät
nicht gefunkt hat. Gezählt wird, was ankommt.

**„Unbestätigter Befehl"** steht nur da, wenn gerade ein Schaltbefehl
offen ist: das Relais hat ihn noch nicht bestätigt. Das ist für sich
genommen normal — ein Befehl braucht einen Uplink, bis er bestätigt
ist. Interessant wird die Zeile, wenn dort viele Versuche stehen:

| Was dort steht | Was es heißt |
|---|---|
| „EIN, ein Versuch seit 10:42" | normal. Die Bestätigung ist unterwegs |
| „AUS, 3 Versuche seit 10:20" | der Funk trägt schlecht. Die Steuerung wartet zwischen den Versuchen immer länger |
| „… — gemeldet, wird nur noch gedrosselt wiederholt" | die Steuerung hat das im Protokoll gemeldet und versucht es nur noch alle halbe Stunde. **Hier lohnt ein Blick**, erst recht wenn es stundenlang so steht |

**Dass die Versuche seltener werden, ist Absicht.** Jeder Funkbefehl
kostet Sendezeit, und ein Gerät, das nicht antwortet, würde sonst jede
Minute angefunkt. Aufgegeben wird aber nicht: sobald das Relais wieder
zu hören ist, geht es weiter.

**Ein Versuch, der ein paar Minuten alt ist, ist kein Befund.** Ein
Relais meldet seinen Zustand nur alle zehn Minuten — eine Bestätigung
kann also frühestens dann da sein, und oft erst beim Übernächsten.
Deshalb wartet die Steuerung seit dem 13.11.2026 ein ganzes
Meldeintervall, bevor sie einen Schaltbefehl wiederholt.

Vorher wartete sie **eine Minute**, und das war die Zahl aus dem
falschen Vorgang: der Befehl ist sofort beim Gerät, die Antwort kommt
viel später. Am 12.11. sind deshalb zehn Funkbefehle für vier
Schaltungen hinausgegangen, und um 10:06 stand ein Hinweis im Protokoll
für ein Relais, das seit einer Minute aus war.

Die Kehrseite: der Hinweis „gemeldet" kommt jetzt nach rund **einer
Stunde** statt nach sieben Minuten. Schneller lässt sich nicht
unterscheiden, ob ein Relais schweigt oder nur noch nicht gefunkt hat.

### Der Verlauf der Heizzone

Auf der Seite eines Relais steht seit dem 17.11.2026 ein eigener
Abschnitt: **wie lange hat das Panel geheizt, und ist der Raum dabei warm
geworden?** Umschaltbar auf 24 Stunden, 7 Tage und 30 Tage.

Oben vier Zahlen über den gewählten Zeitraum:

| Zahl | Was sie sagt |
|---|---|
| **Heizdauer** | wie lange das Relais eingeschaltet war, in Stunden und Minuten |
| **Einschaltanteil** | derselbe Wert in Prozent der Zeit, über die Meldungen vorliegen |
| **Einschaltungen** | wie oft das Panel angelaufen ist — gemeldet, also einschließlich Knopf und Stromrückkehr |
| **Energie** | Verbrauch in kWh aus dem Zähler im Relais |

Darunter das Diagramm: **Balken** sind der Einschaltanteil je Stunde
(linke Achse, Prozent), die **Linien** sind Ist und Soll (rechte Achse,
Grad). Der Sollwert ist eine Treppe, weil er genau das ist — er gilt bis
zur nächsten Änderung.

**Dieses Nebeneinander ist der Zweck des Abschnitts.** Läuft das Panel
nahe 100 Prozent und bleibt der Raum trotzdem unter dem Soll, ist es zu
schwach — das ist die Zahl, an der die Frage nach einem zweiten Panel
hängt. Bleibt der Anteil deutlich darunter, sagt das nichts über das
Panel, sondern über die Steuerung: dann bremst sie, und die Frage ist
noch nicht reif.

Ganz unten **eine Zeile je Tag** mit Heizdauer, Anteil, Einschaltungen,
kWh, Ist-Mittel samt Spanne, Soll — und seit dem 27.11.2026 zwei Spalten
zur **Gehäusetemperatur** des Relais. Der Tag ist der Kalendertag nach
unserer Uhr, nicht nach der des Servers.

**Die beiden Gehäuse-Spalten, und warum es zwei sind.** Die erste nennt
Mittel und größten Wert über **alle** Meldungen des Tages, die zweite nur
über die, in denen das Relais **eingeschaltet** war. Steht in der zweiten
deutlich mehr als in der ersten, kommt die Wärme vom Schalten. Stehen
beide gleich hoch, ist es im Schrank warm — und dann hilft kein
Schaltverhalten, sondern Luft.

Die Zahl hat **keine Einheit**. Der Hersteller-Dekoder liest ein Byte und
nennt keine; ein „°C" dahinter wäre eine Behauptung, die niemand geprüft
hat. Für die Frage, die sie beantworten soll — *wird das Gerät über die
Tage wärmer* —, braucht man die Einheit nicht, sondern zwei Tage zum
Vergleichen. Die Mail „Relais wird warm" hängt an derselben Zahl.

Wer die Werte **je Stunde** braucht, nimmt die CSV-Datei: dort stehen die
vier Spalten in jeder Stundenzeile.

**Was die Zahlen nicht sagen:**

- Das Relais meldet **alle zehn Minuten**. Ein Wechsel wird frühestens
  zehn Minuten später sichtbar; die Dauern stimmen im Mittel, die
  Phasengrenzen liegen bis zu zehn Minuten daneben.
- Eine Stunde **ohne jede Meldung** ist eine Lücke im Diagramm und keine
  Null. Eine Null wäre eine Behauptung über ein Gerät, von dem nichts
  angekommen ist — und sie würde den Anteil nach unten ziehen, also genau
  in die Richtung, die eine Fehlentscheidung begründen würde.
- Das **Ist** ist der Mittelwert der Fühler **dieser Zone**, nicht der des
  ganzen Zimmers. In der Rezeption und in der Bar ist das je ein Vicki;
  fällt er aus, steht ein Strich, und die Steuerung schaltet in dieser
  Lage ohnehin ab.
- Die Zahlen gelten für die **Zone**, nicht für ein Gerät. Hängen zwei
  Panels in einem Raum, heizen sie gemeinsam, und zwei Prozentwerte
  nebeneinander würden zum Addieren verleiten.

**Steht dort „1 Zählerrücksprung — Verbrauch davor fehlt"**, hat der
Zähler im Gerät neu angefangen: er läuft nach etwa 4,3 Millionen
Kilowattstunden über, ein Werksbefehl setzt ihn auf null, und ein
Gerätetausch beginnt bei null. Die kWh-Zahl ist dann **zu klein**, und
zwar um den Verbrauch vor dem Rücksprung. Nachgezählt wird nichts — der
Hinweis steht da, damit die zu kleine Zahl erklärbar ist. In diesem Haus
ist das bisher nie vorgekommen; der Zähler hat am 17.11.2026 sogar den
Stromstoß beim Neustart von 108 unverändert überlebt.

**CSV (Stundenzeilen)** lädt den Zeitraum als Datei herunter — eine Zeile
je Stunde, mit Ortszeit **und** UTC, Semikolon und Dezimalkomma. Excel
öffnet sie ohne Nachfrage. Die Datei enthält die Stunden und nicht die
Tage: Tage lassen sich daraus bilden, umgekehrt nicht.

## Bezeichnung ändern

Die Bezeichnung lässt sich in der Liste direkt bearbeiten; mit Escape
wird abgebrochen. Alles andere — Zone, Tausch, nur messen — läuft über
die Zimmer-Detailseite, damit ein Gerät nicht ohne seinen Raum geändert
wird.

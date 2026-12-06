---
titel: Analyse
kategorie: Die Seiten
stichworte: Analyse, Auswertung, Heizbedarf, Komfortquote, Heizgradtage, Wetter, Energiesignatur, Vergleich, Etage, Himmelsrichtung, Raumtyp, Ventile, Heizkörper, entlüften, Verlauf, Historie, CSV
rollen: alle
stand: 2026-12-06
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
- **Heizbedarf** — siehe unten, der wichtigste und der am leichtesten
  missverstandene Wert.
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
die Ventilöffnung, und der Heizbedarf-Index ist genau das: Ventilöffnung
in Prozent, mal der Dauer, über alle Thermostate summiert. Ein Ventil,
das eine Stunde zu 50 Prozent offen war, trägt 50 bei.

**Die Einheit heißt „Ventilstunden-%" und nie kWh.** Zwei Zimmer mit
gleichem Index können verschieden viel Wärme aufgenommen haben, weil
Heizkörpergröße und Vorlauftemperatur nicht eingehen. Der Wert taugt zum
**Vergleich** — dieses Zimmer gegen jenes, diese Woche gegen die vorige —
und nicht als Verbrauch. Wer ihn gegen die Gasrechnung hält, vergleicht
zwei verschiedene Dinge.

Fällt ein Thermostat aus, wird der Index **kleiner**, weil nur gezählt
wird, was gemeldet wurde. Deshalb steht die Zahl der Messwerte daneben.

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

**Die Energiesignatur** legt eine Gerade durch die Tage: Heizbedarf über
Heizgradtagen. Je kälter, je mehr — die Gerade sagt, wie viel mehr. Tage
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

**Heizbedarf je Zimmer, nicht als Summe.** Sonst hätte die Etage mit den
meisten Zimmern immer den höchsten Wert, und der Vergleich würde die
Größe der Gruppe messen. Gerechnet wird je Zimmer **mit Daten** — die
Zahl steht in der Spalte „Zimmer" in Klammern.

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

## Was noch nicht da ist

**Auffälligkeiten** — die Liste der zwanzig Regeln mit Begründung und
Vorschlag — ist vorgesehen und kommt als eigener Unterreiter. Bis dahin
fehlt er in der Reiterzeile, nicht als leere Seite.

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

---
titel: Analyse
kategorie: Die Seiten
stichworte: Analyse, Auswertung, Heizbedarf, Komfortquote, Heizgradtage, Wetter, Energiesignatur, Verlauf, Historie, CSV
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

## Was noch nicht da ist

**Vergleich** (nach Etage, Himmelsrichtung, Raumtyp), **Ventile** (am
Limit, zu warm ohne Heizen) und **Auffälligkeiten** sind vorgesehen und
kommen als eigene Unterreiter. Bis dahin fehlen sie in der Reiterzeile —
nicht als leere Seite.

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

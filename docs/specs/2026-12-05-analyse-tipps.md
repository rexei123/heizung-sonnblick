# Analyse, Wetter, Auffälligkeiten, Tipps — Spezifikation

**Diese Datei ist die Spezifikation vom 05.12.2026, vom Betreiber
freigegeben und hier unverändert übernommen.** Sie ist die Vorgabe, gegen
die PR-A, PR-B und PR-C gelesen werden; Abweichungen stehen nicht hier,
sondern in den Statuseinträgen und PR-Texten der drei PRs.

---

ZIEL: Tiefe Einblicke ins ganze Haus im Reiter "Analyse"; auf dem Dashboard nur wenige wichtige Tipps; Wetterdaten ab sofort aufzeichnen (Grundlage für späteren Algorithmus).

RAHMEN: Heizung Gas (Kessel, Heizkurve stellt Installateur ein). Kein Energiezähler -> Heizbedarf-Index als Ersatz. Check-in ab 14:00, Check-out bis 11:00. Reinigung 10:00–13:00 mit Lüften. Freie Zimmer Untergrenze 18 °C. Tipps nur für Admins sichtbar. Menüpunkt "Temperaturverlauf" heißt künftig "Analyse".

A WETTER: GeoSphere Austria Data Hub (dataset.api.hub.geosphere.at), keyless, CC BY 4.0 kommerziell erlaubt. Sichtbare Quellenangabe: "Datenquelle: GeoSphere Austria - https://data.hub.geosphere.at". Messwerte: nächstgelegene TAWES-Station (Kandidat Zell am See, per API ermitteln und begründen), 10-min: Temperatur, Feuchte, Wind, Globalstrahlung, Sonnenscheindauer. Prognose: NWP v2 1 km (C-LAEF) am Hotelstandort, alle 3 h; v1-Endpunkte sind abgeschaltet. Eigene Zeitreihentabellen (weather_observation Hypertable, weather_forecast mit ref_time/valid_time). Lücken nachladen. Ausfall der Wetterquelle bricht nichts, Heizung unabhängig. Open-Meteo NICHT verwenden (Free-Tier nur nicht-kommerziell). Eigener Adapter (httpx, Pydantic), keine Schwergewicht-Bibliothek.

B REITER "ANALYSE", 5 Unterreiter:
1 Haus: Tageswerte (7 Tage / 30 Tage / Saison): innen vs. außen, Belegungsquote, Heizbedarf-Index, Komfortquote, Absenkstunden freier Zimmer, kWh Infrarot-Panels. CSV-Export (Semikolon, Dezimalkomma, Ortszeit).
2 Wetter und Energie: Wetterverlauf, Heizgradtage (österreichische Definition, Quelle belegen), Energiesignatur (Heizbedarf-Index je Tag über HGT, Ausreißer markiert).
3 Vergleich: nach Etage, Himmelsrichtung N/O/S/W, Raumtyp: Temperatur, Heizbedarf, Übersteuerungen (hoch/runter getrennt).
4 Ventile: Liste "Am Limit" (Anteil Zeit Ventil >= 90 %, Ø Öffnung, Soll erreicht ja/nein); Liste "Zu warm ohne Heizen" (Anteil Zeit Ventil <= 5 % UND Ist >= Soll + 1 °C, Ursachen-Hinweis: Sonne, Nachbarwärme, Steigleitung, Ventil schließt nicht). 7/30 Tage, sortierbar.
5 Auffälligkeiten: alle 20 (Teil C) mit Zahlen, betroffenen Zimmern, "seit wann"; wegklickbar; weggeklickte über Filter sichtbar.
KENNZAHLEN: Heizbedarf-Index = Ventilöffnung % x Dauer je Thermostat, summiert (Vergleichswert, NIE als kWh bezeichnen). Komfortquote = Anteil Zeit, in der belegte Zimmer Soll halten (Toleranz -0,5 °C). Absenkstunden = Stunden freier Zimmer abgesenkt. Vergleiche nur unter gleichen Bedingungen (belegt mit belegt, ähnliche Außentemperatur). Tageswerte als continuous aggregate.

C 20 AUFFÄLLIGKEITEN. Allgemein: Fenster 7 Tage; mind. 5 Zimmer oder 20 % einer Gruppe (außer Einzelzimmer-Regeln); alle Schwellen zentral in config.py (Decimal); nur Gast-Übersteuerungen (Quelle Thermostat), getrennt nach Richtung (hoch/runter rel. zum damaligen Soll) und Tageszeit (Tag/Abend vs. Nachtabsenkungsfenster); eine Richtung muss >= 70 % überwiegen, sonst kein Tipp. Regel-Registry (eine Datei je Regel, später Wetter-Regeln leicht ergänzbar).
 1 Gäste drehen tagsüber hoch: >= 30 % belegter Zimmer einer Gruppe, >= 70 % hoch -> Soll der Gruppe + Median-Delta (0,5-°C-Schritte).
 2 Gäste drehen tagsüber runter: wie 1, runter -> Soll senken (Energiespar-Tipp).
 3 Gäste drehen nachts runter: wie 1 im Nachtabsenkungsfenster -> Nachtabsenkung tiefer.
 4 Ein Zimmer immer hochgedreht: >= 3 verschiedene Gäste nacheinander -> Zimmer prüfen.
 5 Nordzimmer frieren: N-Zimmer übersteuern >= 2x so oft hoch wie S-Zimmer -> eigenes Soll je Himmelsrichtung.
 6 Bei Kälte mehr hochgedreht: Rate bei < -5 °C >= 2x Rate bei > 0 °C -> Soll bei Frost höher (braucht Wetter).
 7 Zu früh vorgeheizt: Soll im Median > 2 h vor Check-in 14:00 erreicht -> Vorheizen kürzen.
 8 Bei Anreise zu kalt: Soll bei >= 30 % der Anreisen um 14:00 nicht erreicht -> Vorheizen verlängern.
 9 Heizt nach Abreise weiter: Ventil > 20 % mehr als 2 h nach Check-out 11:00 -> Belegungsliste/Absenkung prüfen.
 10 Freies Zimmer zu warm: frei >= 2 Tage und Ø > 19 °C (18 + 1) -> Ursache (Übersteuerung, Sperre, Gerät).
 11 Frei, aber Ventil offen: Ventil > 30 % über > 4 h -> Ursache klären.
 12 Lüften zur Reinigung: Sturz >= 1,5 °C zwischen 10–13 Uhr an >= 4 von 7 Tagen -> während Reinigung nicht heizen / Hinweis Housekeeping.
 13 Kühlt schnell aus: Abkühlrate >= 2x Median vergleichbarer Zimmer -> Fenster/Dämmung prüfen.
 14 Ventil am Limit, Soll verfehlt: >= 50 % der Zeit >= 90 % offen und Soll verfehlt -> Heizkörper entlüften/prüfen.
 15 Etage morgens kalt: >= 50 % belegter Zimmer einer Etage erreichen Soll bis 8 Uhr nicht -> Vorlauf prüfen (Installateur).
 16 Viele Ventile zu, Räume warm: >= 40 % belegter Zimmer >= 50 % der Zeit Ventil <= 5 % und >= Soll + 1 °C -> Heizkurve senken (Installateur).
 17 Zwei Thermostate gegeneinander: gleiches Zimmer, eines >= 80 %, anderes <= 10 % über > 50 % der Zeit -> Platzierung prüfen.
 18 Batterien gleichzeitig schwach: >= 5 Geräte 24-h-Median <= 2,9 V -> Sammeltausch einplanen.
 19 Panel dauernd 100 %: Relais im Betrieb >= 90 % ein und Soll verfehlt -> Soll senken / mehr Leistung.
 20 Heizbedarf ungewöhnlich hoch: Tageswert > Energiesignatur + 20 % an >= 3 Tagen -> Ursache suchen (braucht Wetter).
Regeln mit "braucht Wetter" erst aktiv, wenn genug Wetterdaten vorliegen (Mindestmenge in config, Anzeige "sammelt Daten").
WEGKLICKEN: X je Auffälligkeit; Zahlenstand beim Wegklicken speichern (Audit). Wiederkommen nur bei deutlicher Änderung: betroffene Zimmer +50 % ODER Anteil +20 Prozentpunkte gegenüber gespeichertem Stand (Startwerte config). Endet die Auffälligkeit und tritt später neu auf = neuer Fall.

D TIPPS-KACHEL (Dashboard): max. 3; ausgeblendet, wenn keiner. Nur "wichtig" = ALLE: (1) Wirkung: Gast-Komfort (1,4,5,8) oder großer Spareffekt (3,7,16); (2) >= 5 Zimmer bzw. 20 % einer Gruppe, bei 4 mehrere Gäste nacheinander; (3) >= 3 Tage in Folge. Keine Mail, keine Rotfärbung. Wegklicken wie C. Klick führt zur Auffälligkeit im Reiter Analyse. Vorschlag nennt Ziel + alt -> neu, Knopf "Einstellung öffnen" (Deep-Link). KEINE Änderung aus der Kachel.

E SPÄTER (nicht bauen): Algorithmus nach ~6 Wochen Wetterdaten; zuerst lernendes Vorheizen je Zimmer, dann wettergeführte Absenkung, Sonnen-Ausgleich, vorzeitiges Abschalten. Kein KI/MPC.

NICHT IM UMFANG: Gaszähler; Einstellungsänderung aus der Kachel; Mails zu Auffälligkeiten.
RISIKEN: Station nicht genau am Hotel (Steuerung später über Prognosepunkt). Index ist kein Verbrauch (nie kWh nennen). Abstumpfung -> strenge Filter, Startwerte nach 2 Wochen prüfen.

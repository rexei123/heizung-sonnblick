"use client";

/**
 * Startseite / Dashboard (Sprint 14c).
 *
 * Begruessung (tageszeit-aware, Browser-Lokalzeit — R3: KEIN SSR-Zeitwert)
 * + 7 KPI-Kacheln aus ``GET /api/v1/dashboard/kpi`` (60-s-Refresh via
 * ``useDashboardKpi``; Sprint 15d ergänzt „Schwache Batterie"). Ersetzt den
 * frueheren ``redirect("/devices")``.
 *
 * Wording: „Thermostat"/„Geraete" generisch, nicht „Vicki" (§5.20);
 * „Algorithmen-Lauf" konsistent zum Sidebar-Eintrag „Algorithmenverlauf".
 * Zeit-Anzeige lokalisiert (de-AT), Backend liefert UTC (§5.65).
 */

import type { Route } from "next";
import Link from "next/link";

import { KpiCard, type KpiTone } from "@/components/patterns/kpi-card";
import { TippsKachel } from "@/components/patterns/tipps-kachel";
import { useAuth } from "@/contexts/auth-context";
import { useDashboardKpi } from "@/lib/api/hooks-dashboard";
import { useOccupancyImportLog } from "@/lib/api/hooks-occupancy-import";
import type { DashboardKpi, OccupancyImportStatus } from "@/lib/api/types";
import {
  formatDateTime,
  formatRelative,
  formatTemperature,
} from "@/lib/format";

/** Engine-Tick gilt als „alt", wenn aelter als 10 Minuten (T0-Erwartung < 10 min). */
const TICK_STALE_MS = 10 * 60 * 1000;

/**
 * Das Lade-Skelett. **Die Reihenfolge und die Zahl muessen zu
 * ``buildCards`` passen**, sonst springt die Seite in dem Moment, in dem
 * die Daten eintreffen.
 *
 * Diese Liste stand bis zum 07.11.2026 auf **acht** Eintraegen, waehrend
 * ``buildCards`` **zehn** Karten baute: „Ventil pruefen" und „Zimmer zu
 * warm" sind mit Sprint 20e dazugekommen und hier nie eingetragen
 * worden. Der Kommentar daneben behauptete dabei ausdruecklich, beide
 * Listen seien synchron (CLAUDE.md Paragraph 5.77 — ein Vermerk, der
 * das Gegenteil des Codes sagt).
 *
 * **Eine Ausnahme bleibt, und sie ist beabsichtigt:** die Kachel
 * „Belegungsliste" entsteht nur, wenn der Import eingerichtet ist. Sie
 * gehoert nicht hierher — ein Skelett fuer eine Karte, die es in diesem
 * Haus nie geben wird, waere ein Platzhalter fuer nichts.
 *
 * Wer eine Karte in ``buildCards`` ergaenzt, ergaenzt sie hier an
 * derselben Stelle.
 */
const CARD_META: { label: string; icon: string }[] = [
  { label: "Belegte Zimmer", icon: "bed" },
  { label: "Ø Raumtemperatur", icon: "thermostat" },
  { label: "Geräte online", icon: "device_thermostat" },
  { label: "Aktive Übersteuerungen", icon: "tune" },
  { label: "Fenster offen", icon: "sensor_window" },
  // Sprint 25 T8
  { label: "Funk-Empfang", icon: "settings_input_antenna" },
  { label: "Letzter Algorithmen-Lauf", icon: "history" },
  // Sprint 15d (AE-65)
  { label: "Schwache Batterie", icon: "battery_alert" },
  // Sprint 20e (T7/T10) — nachgetragen am 07.11.2026, siehe oben.
  { label: "Ventil prüfen", icon: "build" },
  { label: "Zimmer zu warm", icon: "local_fire_department" },
  // Sprint 25 T3
  { label: "Befehle nicht angenommen", icon: "sync_problem" },
  // S1 vom 10.12.2026 — an derselben Stelle wie in ``buildCards``,
  // also **vor** „Relais-Zone stumm". Dass diese Zeile hier fehlte, hat
  // der Test ``kacheln-gleiche-hoehe`` gemeldet: 14 Karten beim Laden,
  // 15 danach. Genau dafür ist er da.
  { label: "Engine sendet nicht", icon: "cloud_off" },
  // 13.11.2026, auf beide Geräte erweitert am 14.11.2026
  { label: "Relais-Zone stumm", icon: "sensors_off" },
  // 14.11.2026
  { label: "Plattenplatz", icon: "storage" },
];

// Sprint 15f (AE-66): Ampel-Status -> KpiCard-Tone. tone kommt AUSSCHLIESSLICH
// aus dem backend-berechneten ``status`` — keine Schwellen im Frontend.
const IMPORT_STATUS_TONE: Record<OccupancyImportStatus, KpiTone> = {
  green: "success-soft",
  yellow: "warning-soft",
  red: "danger-soft",
};

function greetingPrefix(now: Date): string {
  const h = now.getHours();
  if (h >= 5 && h <= 11) return "Guten Morgen";
  if (h >= 12 && h <= 17) return "Guten Tag";
  return "Guten Abend";
}

interface CardConfig {
  label: string;
  value: string | number;
  subValue?: string;
  /**
   * Zweite, kleinere Zeile (Sprint 21, B-21-2) — heute „N im Lager".
   *
   * Muss unten an `KpiCard` weitergereicht werden. Ein deklariertes Feld,
   * das niemand übergibt, ist genau B-18-3: typseitig erlaubt, wortlos
   * verworfen, und der Compiler kann es nicht melden.
   */
  note?: string;
  icon: string;
  tone: KpiTone;
  /**
   * Ziel, wenn die Kachel anklickbar sein soll (Sprint 21 A3).
   *
   * Gerendert wird das wie bei der Belegungsliste-Kachel weiter unten: ein
   * `Link` **um** die Karte. Mein Brief (§4.3) hatte dafuer eine neue
   * `href`-Eigenschaft an `KpiCard` vorgesehen — das waere ein zweiter
   * Mechanismus fuer etwas, das das Repo seit Sprint 15f schon kann.
   *
   * Nicht jede Kachel bekommt ein Ziel: „Belegte Zimmer", „Ø
   * Raumtemperatur", „Aktive Übersteuerungen", „Fenster offen" und
   * „Letzter Algorithmen-Lauf" fuehren nirgends hin, wo die Zahl sich
   * aufloest. Eine Karte, die manchmal klickbar ist, muss das sichtbar
   * unterscheiden — dafuer steht die Hover-Umrandung unten.
   */
  href?: string;
}

/**
 * Beschriftung und Farbe der Kachel „Funk-Empfang" (Sprint 25 T8).
 *
 * Die **Stufe** entscheidet das Backend (die Schwellen stehen in den
 * Settings), hier steht nur, wie sie heißt und welchen Ton sie bekommt.
 *
 * `unbekannt` ist bewusst **neutral** und nicht rot: es heißt „noch keine
 * einzige Meldung", also ein frisch aufgesetztes Haus. Rot zu zeigen wäre
 * eine Behauptung über eine Anlage, die es noch nicht gibt.
 */
const FUNK_TEXT: Record<DashboardKpi["funkempfang_stufe"], string> = {
  online: "online",
  verzoegert: "verzögert",
  keine_meldungen: "keine Meldungen",
  unbekannt: "—",
};

const FUNK_TON: Record<DashboardKpi["funkempfang_stufe"], KpiTone> = {
  // Seit dem 16.11.2026 gruen: „online" ist ein **belegter** Ok-Zustand —
  // es gibt frische Meldungen, und die Kachel liest das Ende der Kette.
  online: "success-soft",
  verzoegert: "warning-soft",
  keine_meldungen: "danger-soft",
  unbekannt: "neutral",
};

/**
 * Der Ton einer Kachel, die einen Zustand **beurteilt** — in drei Stufen.
 *
 * **Vorgabe des Betreibers, 16.11.2026:** grün nur, wenn der Zustand
 * **belegt** in Ordnung ist. Unbekannt oder inaktiv bleibt grau. Ein
 * Problem bleibt orange oder rot wie bisher.
 *
 * Deshalb drei Werte und nicht zwei:
 *
 * * `true`  → `success-soft` — wir haben gemessen, und es ist gut.
 * * `false` → der Ton des Problems, den die Kachel mitgibt.
 * * `null`  → `neutral` — **wir wissen es nicht.**
 *
 * **Der dritte Fall ist der Grund für diese Funktion.** „Fenster offen"
 * zeigt 0, wenn die Erkennung im Gerät ausgeschaltet ist — und 0 sieht
 * aus wie ein Befund, ist aber keiner (§5.77, der Fall vom 07.11.2026:
 * hausweit keine einzige Zeile `open_window = true` bei 49 belegten
 * Temperatureinbrüchen in einem Zimmer). Diese Kachel grün zu färben
 * hieße, eine ausgeschaltete Messung als Entwarnung zu zeigen. Ein
 * boolescher Schalter hätte genau diesen Fehler gemacht, weil er
 * „niemand hat gemessen" und „nichts gefunden" nicht unterscheiden kann.
 *
 * **Welche Kachel hier hineingeht, ist eine Entscheidung und steht an
 * einer Stelle.** Kacheln ohne Ok-/Fehler-Bedeutung rufen die Funktion
 * nicht — „Belegte Zimmer", „Ø Raumtemperatur" und „Aktive
 * Übersteuerungen" sind Zahlen, nicht Urteile. 47 belegte Zimmer sind
 * nicht besser als 0.
 */
function ton(ok: boolean | null, problem: KpiTone): KpiTone {
  if (ok === null) return "neutral";
  return ok ? "success-soft" : problem;
}

function buildCards(data: DashboardKpi): CardConfig[] {
  const tick = data.last_engine_tick;
  const tickStale =
    tick === null || Date.now() - new Date(tick).getTime() > TICK_STALE_MS;
  return [
    {
      label: "Belegte Zimmer",
      value: data.rooms_occupied,
      subValue: `von ${data.rooms_total}`,
      icon: "bed",
      tone: "neutral",
    },
    {
      label: "Ø Raumtemperatur",
      value: formatTemperature(data.avg_temperature_celsius),
      icon: "thermostat",
      tone: "neutral",
    },
    {
      // Sprint 21 (B-21-2): Zähler und Nenner über **zugeordnete** Geräte.
      // Vorher zählte der Nenner Pool und Lager mit — die Kachel stand
      // damit dauerhaft auf Gelb, weil ein Ersatzteil ohne Batterie
      // korrekt "nicht online" ist. Eine Warnung, die immer leuchtet,
      // warnt nicht (§5.79).
      //
      // Das Lager steht als eigene, kleinere Zeile darunter und färbt
      // nichts. Es erscheint nur, wenn es etwas zu sagen hat: eine Zeile
      // "0 im Lager" ist Platz ohne Inhalt.
      label: "Geräte online",
      value: data.devices_online,
      subValue: `von ${data.devices_assigned}`,
      note: data.devices_pool > 0 ? `${data.devices_pool} im Lager` : undefined,
      icon: "device_thermostat",
      // Grün heisst: **alle zugeordneten** Geräte sind online. Das Lager
      // zählt hier nicht mit — ein Ersatzteil ohne Batterie ist korrekt
      // nicht online und darf die Kachel nicht aus dem Grünen holen.
      tone: ton(data.devices_online >= data.devices_assigned, "warning-soft"),
      // Das Gegenteil dessen, was diese Kachel zaehlt: zugeordnet und
      // nicht healthy/degraded. Die Auswahl dort heisst entsprechend.
      href: "/devices?zeige=nicht-online",
    },
    {
      label: "Aktive Übersteuerungen",
      value: data.active_overrides,
      icon: "tune",
      tone: "neutral",
    },
    {
      // Sprint 25 T8: solange **kein** Gerät bestätigt hat, dass die
      // Fenstererkennung bei ihm eingeschaltet ist, steht hier
      // „Erkennung inaktiv" und **keine Zahl**.
      //
      // Eine 0 an dieser Stelle liest sich als „es ist kein Fenster
      // offen". Richtig ist „niemand hat gemessen": am 07.11.2026 stand
      // hausweit keine einzige Zeile mit `open_window = true` — bei
      // 604.694 Zeilen `false` und 49 belegten Temperatureinbrüchen
      // allein in Zimmer 306. Die 0 ist hier die gefährlichere Zahl,
      // weil sie wie ein Befund aussieht (§5.77).
      // Vorgabe des Betreibers (10.11.2026): der **Wert** ist kurz, der
      // Grund steht in der Zusatzzeile. „Erkennung inaktiv" stand bis
      // dahin als Wert und war mit 17 Zeichen die längste Zeichenkette
      // im Raster — sie hat die Karte umbrechen lassen und damit, seit
      // alle Zeilen gleich hoch sind, das ganze Raster höher gemacht.
      //
      // Ist die Erkennung aktiv, steht hier wieder die **Zahl**.
      label: "Fenster offen",
      value: data.fenstererkennung_aktiv ? data.zones_window_open : "inaktiv",
      subValue: data.fenstererkennung_aktiv
        ? undefined
        : "Erkennung im Gerät ausgeschaltet",
      icon: "sensor_window",
      // **Bleibt grau, solange die Erkennung aus ist** — ausdrückliche
      // Vorgabe des Betreibers. Eine ausgeschaltete Messung ist kein
      // Ok-Zustand, und 0 ist hier die gefährlichere Zahl.
      tone: ton(
        data.fenstererkennung_aktiv ? data.zones_window_open === 0 : null,
        "warning-soft",
      ),
    },
    {
      // Sprint 25 T8: die Kachel, die den Ausfall vom 07.11.2026 gezeigt
      // hätte. Sie liest das **Ende** der Kette (`sensor_reading`) und
      // bewusst nicht den ChirpStack-Gateway-Status: an diesem Tag war
      // das Gateway in Ordnung, Port 1883 gesperrt und die Zahl der
      // Meldungen null. Ein Gateway-Status hätte grün gezeigt.
      //
      // Die **Stufe** kommt aus dem Backend, weil die Schwellen in den
      // Settings stehen. Sie hier zu rechnen hieße, sie zu wiederholen —
      // eine zweite Wahrheit (§5.53).
      label: "Funk-Empfang",
      value: FUNK_TEXT[data.funkempfang_stufe],
      subValue:
        data.funkempfang_alter_min !== null
          ? `letzte Meldung vor ${data.funkempfang_alter_min} min`
          : undefined,
      note: `${data.funkempfang_meldungen_10min} Meldungen in 10 min`,
      icon: "settings_input_antenna",
      tone: FUNK_TON[data.funkempfang_stufe],
    },
    {
      label: "Letzter Algorithmen-Lauf",
      value: tick ? formatRelative(tick) : "—",
      subValue: tick ? formatDateTime(tick) : undefined,
      icon: "history",
      // Grün, solange der Lauf jünger als die Schwelle ist. Ohne jeden
      // Lauf (`tick === null`) bleibt es orange: das ist kein „unbekannt",
      // sondern „hat nie gelaufen".
      tone: ton(!tickStale, "warning-soft"),
    },
    {
      // Sprint 15d (AE-65): aktive Geräte mit schwacher Batterie (warn∪kritisch),
      // dieselbe Achse wie die BatteryBadges — warning-soft sobald > 0.
      label: "Schwache Batterie",
      value: data.battery_low_count,
      icon: "battery_alert",
      tone: ton(data.battery_low_count === 0, "warning-soft"),
      href: "/devices?zeige=batterie",
    },
    {
      // Sprint 20e (T7): dieselbe Achse wie der gelbe ValveHintBadge.
      //
      // **15.12.2026: die Kachel zählt seither aus zwei Quellen** — das
      // 2-h-Urteil „Ventil klemmt zu" und die vier Hardware-Befunde aus
      // dem 24-h-Fenster (`HardwareFehlerBadge`). Das Zählen erledigt
      // weiter das Backend (`count_valve_alerts`), und ein Gerät mit
      // mehreren Befunden zählt dort **einmal**: ein Vicki ohne
      // Rückplatte, dessen Zimmer zugleich zu warm ist, ist ein Gang zum
      // Heizkörper und nicht zwei. Die Kachel bleibt damit so groß wie
      // die Liste, auf die sie verweist — eine Zahl, die größer ist als
      // ihre eigene Liste, verliert den Leser beim ersten Klick.
      label: "Ventil prüfen",
      value: data.valve_check_count,
      icon: "build",
      // **Nicht in der Liste des Betreibers, trotzdem gruen** — und das
      // ist eine Entscheidung, keine Nachlaessigkeit. Die Vorgabe nannte
      // „Schwache Batterie, Befehle nicht angenommen, Relais-Zone stumm:
      // gruen bei 0"; diese Kachel ist dieselbe Familie, nur nicht
      // aufgezaehlt.
      //
      // Das Bild entscheidet: drei Kacheln nebeneinander, alle mit einer
      // 0, zwei grau und eine gruen — das liest sich als Fehler in der
      // Anzeige, nicht als Unterschied in der Sache. Wer es anders will,
      // aendert diese Zeile und die darunter auf `"neutral"`.
      tone: ton(data.valve_check_count === 0, "warning-soft"),
      href: "/devices?zeige=ventil",
    },
    {
      // Sprint 20e (T10): der Ersatz-Melder für Layer 4 Detached. Rot, nicht
      // gelb — ein offenes Ventil ohne Kopf heizt gegen das Fenster,
      // solange es niemand sieht. Dieselbe Achse wie der rote
      // ValveHintBadge; die Kachel zählt genau die Geräte, die ihn tragen.
      label: "Zimmer zu warm",
      value: data.room_too_warm_count,
      icon: "local_fire_department",
      tone: ton(data.room_too_warm_count === 0, "danger-soft"),
      href: "/devices?zeige=zu-warm",
    },
    {
      // Sprint 25 T3: Geräte, bei denen der Abgleich aufgegeben hat.
      //
      // **Eigene Kachel und nicht Teil von „Geräte online".** So ein Gerät
      // funkt — es meldet nur einen anderen Wert als den gesendeten und ist
      // auf der Offline-Achse `healthy`. Beides nebeneinander ist gewollt,
      // derselbe Grund wie bei der Batterie (§5.73): zwei Fragen, zwei
      // Achsen.
      //
      // **Gelb, nicht rot.** Das Zimmer heizt — nach dem eigenen Wert des
      // Geräts, nicht nach dem der Steuerung. Liegt dieser Wert höher, ist
      // es zu warm statt zu kalt, und das ist kein Notfall. Rot steht hier
      // daneben für „Zimmer zu warm", wo der Kopf vom Ventil ist.
      label: "Befehle nicht angenommen",
      value: data.befehle_nicht_angenommen,
      icon: "sync_problem",
      tone: ton(data.befehle_nicht_angenommen === 0, "warning-soft"),
      href: "/devices?zeige=befehle-abgelehnt",
    },
    {
      // S1 vom 10.12.2026: steht ein Gerät neben seinem Soll, ohne dass
      // es jemand so wollte — und wann ist zuletzt ein Befehl hinaus?
      //
      // **Warum diese Kachel existiert.** Vom 28.11. bis zum 10.12.2026
      // hat die Engine im ganzen Haus keinen Sollwert gesendet. Am Ende
      // standen 69 Geräte in 39 Zimmern mehr als ein Grad neben ihrem
      // Soll. Gefunden hat es der Betreiber, indem er die
      // Zimmertemperaturen nachgerechnet hat — **keine** Kachel dieser
      // Seite zeigte etwas: „Geräte online" stand voll, „Letzte
      // Auswertung" war aktuell, „Funk-Empfang" grün. Alle drei hatten
      // recht; sie fragen nach Mechanik, und die war in Ordnung (§5.76).
      //
      // **Rot, nicht gelb.** Die Zimmer heizen nach dem Wert, der
      // zuletzt im Gerät stand — bei einer Nachtabsenkung, die nicht
      // ankommt, ist das zu warm, bei einem Check-in, der nicht ankommt,
      // zu kalt. Zwölf Tage lang war es beides. Das ist kein
      // Genauigkeitsproblem.
      //
      // **Die Zahl ist nicht die Warnung.** Rot wird die Kachel an
      // `engine_warnt` — eine Abweichung unmittelbar nach einem
      // Sollwert-Wechsel ist normal und wäre als Alarm wertlos (§5.79).
      // Die Fristen stehen im Backend und werden hier nicht nachgebaut.
      label: "Engine sendet nicht",
      value: data.engine_abweichende_geraete,
      icon: "cloud_off",
      tone: ton(!data.engine_warnt, "danger-soft"),
      // Die Zusatzzeile nennt die Stille, denn das ist die Größe, an der
      // man erkennt, ob es gerade passiert oder schon lange läuft.
      // `null` heißt „es steht kein Engine-Befehl in der Datenbank" —
      // mit einer 0 wäre das als „gerade eben" beschrieben.
      subValue: data.engine_warnt
        ? data.engine_stille_min === null
          ? "noch kein Befehl gesendet"
          : `seit ${Math.floor(data.engine_stille_min / 60)} h kein Befehl`
        : data.engine_abweichende_geraete > 0
          ? "kurz nach einem Wechsel — normal"
          : undefined,
      // **Kein `href`.** Dieselbe Regel wie bei „Relais-Zone stumm":
      // ein Ziel bekommt nur eine Kachel, auf deren Seite sich die Zahl
      // auflöst. Welche Geräte betroffen sind, steht heute nirgends in
      // der Oberfläche — die Liste kommt aus der Betriebsabfrage
      // (`docs/sql/2026-12-10-geraete-soll-abweichung.sql`). Sobald es
      // eine Ansicht dafür gibt, gehört sie hierher.
    },
    {
      // 13.11.2026: Zonen mit einem Relais in Betrieb, die keinen
      // aktuellen Fühlerwert mehr haben.
      //
      // **Rot, nicht gelb** — anders als „Befehle nicht angenommen"
      // daneben. Dort heizt das Zimmer weiter, nur nach dem eigenen Wert
      // des Geräts. Hier heizt die Zone **gar nicht**: ein Relais hat
      // keinen eigenen Fühler, und ohne Zonenwert schaltet der Regler
      // bewusst ab. Im Winter ist das kalt und nicht ungenau.
      //
      // **Die Zahl steht nicht in „Geräte online".** Fühler 056 war am
      // 12./13.11. vierzehn Stunden stumm und dabei `degraded` — die
      // Kachel daneben zeigte 102 von 103, und niemand liest daraus,
      // dass die Rezeption blind ist (§5.73: zwei Fragen, zwei Achsen).
      //
      // **Der Name nennt seit 14.11.2026 die Zone, nicht den Fühler.**
      // Gezählt wird, wenn der Fühler **oder** das Relais seit mehr als
      // einer halben Stunde nichts gemeldet hat. Eine Kachel „Fühler
      // Relais-Zone", die auch bei einem stummen Relais hochgeht, wäre
      // genau die Sorte Beschriftung, die man später für einen Befund
      // liest (§5.77).
      label: "Relais-Zone stumm",
      value: data.relais_zonen_stumm,
      icon: "sensors_off",
      tone: ton(data.relais_zonen_stumm === 0, "danger-soft"),
      // Die Zusatzzeile nennt die **längste** Stille, nicht die
      // Gesamtzahl der Minuten: bei mehreren Zonen ist die schlimmste die
      // handlungsrelevante. `null` heißt hier „kein Alter vorhanden" —
      // entweder ist keine Zone stumm, oder der stummen Zone ist gar kein
      // Fühler zugeordnet. Beides wäre mit einer 0 falsch beschrieben.
      subValue:
        data.relais_zonen_stumm > 0 && data.relais_zonen_stille_min !== null
          ? `längste Stille ${data.relais_zonen_stille_min} min`
          : data.relais_zonen_stumm > 0
            ? "kein Fühler zugeordnet"
            : undefined,
      // **Kein `href`**, und das ist die Regel dieser Datei und keine
      // Lücke: ein Ziel bekommt nur eine Kachel, auf deren Seite sich die
      // Zahl auflöst. Eine Liste aller Zimmer tut das nicht — welche Zone
      // blind ist, stünde dort nirgends. Sobald es eine Ansicht der
      // Relais-Zonen gibt, gehört sie hierher.
    },
    {
      // 14.11.2026: wie voll die Platte des Servers ist.
      //
      // **Warum das auf diese Seite gehört, obwohl es keine Heizung ist.**
      // Am 13.11. war die Platte zu 94 % belegt, und gefunden wurde es
      // beim Nachsehen nach etwas anderem. Bei 100 % nimmt Postgres keine
      // Schreibvorgänge mehr an — keine Messwerte, keine
      // Engine-Auswertung, keine Relais-Bestätigungen. Das ist der
      // einzige Wert auf dieser Seite, der die **ganze** Anlage auf
      // einmal stilllegt.
      //
      // **`tone` kommt aus dem Backend** (`platte_warnt`), nicht aus
      // einem Vergleich hier. Die Grenze steht in den Einstellungen; sie
      // im Frontend zu wiederholen wäre eine zweite Schwelle, die beim
      // ersten Nachjustieren driftet (§5.53) — derselbe Fehler, den die
      // Batterie-Kacheln einmal hatten (§5.73).
      label: "Plattenplatz",
      value: `${data.platte_prozent} %`,
      icon: "storage",
      // Die Schwelle (`platte_warn_prozent`) steht in den Settings, und
      // `platte_warnt` ist das Urteil des Backends dazu. Hier noch einmal
      // gegen 85 zu vergleichen wäre eine zweite Wahrheit (§5.73).
      tone: ton(!data.platte_warnt, "danger-soft"),
      // Prozent allein sagt nicht, wie dringend es ist: 85 % von 75 GB
      // sind 11 GB frei, 85 % von 500 GB wären 75 GB. Die Zusatzzeile
      // nennt deshalb immer die Gigabyte.
      subValue: `${data.platte_frei_gb} GB frei`,
      // **Kein `href`** — es gibt keine Seite, auf der sich diese Zahl
      // auflöst. Der Handgriff steht im RUNBOOK §10az und in der Mail.
    },
  ];
}

export default function Home() {
  const { user } = useAuth();
  const kpiQ = useDashboardKpi();
  const importQ = useOccupancyImportLog();

  const name = user?.email ?? null;
  const heading = name ? `${greetingPrefix(new Date())}, ${name}!` : "Hallo!";

  return (
    <div className="p-6 max-w-content mx-auto">
      <header className="mb-6">
        <h1 className="text-2xl font-medium text-text-primary">{heading}</h1>
        <p className="text-sm text-text-secondary mt-1">
          Hier ist die Übersicht für Ihre Heizung.
        </p>
      </header>

      {/* `auto-rows-fr` macht **alle** Zeilen gleich hoch, nicht nur die
          Karten innerhalb einer Zeile: `1fr` verteilt die Höhe gleich,
          also richtet sich jede Zeile nach der höchsten Karte des
          **ganzen** Rasters. Maßstab ist damit die Kachel mit Wert und
          zwei Zusatzzeilen — heute „Geräte online" und „Funk-Empfang".
          Dazu `h-full` **an der Karte** (`KpiCard`), sonst dehnt sich nur
          die Rasterzelle und die Karte bleibt klein.

          An den Hüllen dazwischen steht bewusst **kein** `h-full`: ein
          Rasterkind wird ohnehin auf die Zeilenhöhe gedehnt
          (`align-items: stretch` ist die Vorgabe), und damit hat die
          Hülle eine feste Höhe, gegen die das `h-full` der Karte rechnet.
          Eine Mutationsprobe am 10.11.2026 hat das belegt: `h-full` an
          der Hülle entfernt → alle sieben Layout-Tests blieben grün. Eine
          Klasse, die nichts tut, ist keine Absicherung, sondern eine
          Behauptung (§0 S6). */}
      <div className="grid auto-rows-fr grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {kpiQ.isLoading
          ? CARD_META.map((m) => (
              <KpiCard
                key={m.label}
                loading
                label={m.label}
                value=""
                icon={m.icon}
              />
            ))
          : kpiQ.isError || !kpiQ.data
            ? CARD_META.map((m) => (
                <KpiCard
                  key={m.label}
                  error
                  label={m.label}
                  value=""
                  icon={m.icon}
                />
              ))
            : buildCards(kpiQ.data).map((c) => {
                const karte = (
                  <KpiCard
                    label={c.label}
                    value={c.value}
                    subValue={c.subValue}
                    note={c.note}
                    icon={c.icon}
                    tone={c.tone}
                  />
                );
                // Sprint 21 A3: dieselbe Form wie die Belegungsliste-Kachel
                // unten — ein Link um die Karte, kein zweiter Mechanismus.
                // Die Hover-Umrandung ist die sichtbare Unterscheidung
                // zwischen klickbar und nicht (§5.57: Semantik, die nur beim
                // Darueberfahren existiert, ist keine).
                return c.href ? (
                  <Link
                    key={c.label}
                    href={c.href as Route}
                    className="block rounded-lg ring-offset-background transition-shadow hover:shadow-md focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
                  >
                    {karte}
                  </Link>
                ) : (
                  <div key={c.label}>{karte}</div>
                );
              })}

        {/* Sprint 15f (AE-66): Belegungsliste-Kachel — eigene Datenquelle
            (GET .../occupancy-import/log), klickbar zur Detailseite. */}
        <Link href="/einstellungen/api" className="block">
          {importQ.isLoading ? (
            <KpiCard
              loading
              label="Belegungsliste"
              value=""
              icon="event_available"
            />
          ) : importQ.isError || !importQ.data ? (
            <KpiCard
              error
              label="Belegungsliste"
              value=""
              icon="event_available"
            />
          ) : (
            <KpiCard
              label="Belegungsliste"
              value={
                importQ.data.last_success_at
                  ? formatRelative(importQ.data.last_success_at)
                  : "Noch nie"
              }
              subValue={
                importQ.data.last_success_at
                  ? formatDateTime(importQ.data.last_success_at)
                  : undefined
              }
              icon="event_available"
              tone={IMPORT_STATUS_TONE[importQ.data.status]}
            />
          )}
        </Link>
      </div>

      {/* **Unter dem Kachel-Raster und nicht darin.** Eine Kachel, die je
          nach Rolle und Datenlage fehlt, würde im Raster eine Lücke
          hinterlassen und die Reihenfolge der übrigen verschieben. Sie
          blendet sich selbst aus (Rolle, leer, Abruf gescheitert) —
          deshalb steht hier keine Bedingung. */}
      <TippsKachel />
    </div>
  );
}

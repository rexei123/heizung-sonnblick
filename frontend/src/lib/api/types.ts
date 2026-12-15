/**
 * Domain-Typen aus dem Backend.
 *
 * Spiegeln direkt die Pydantic-Schemas in
 *   backend/src/heizung/schemas/device.py
 *   backend/src/heizung/schemas/sensor_reading.py
 *
 * Sollten Backend und Frontend auseinanderlaufen, generieren wir spaeter
 * via openapi-typescript automatisch.
 */

/**
 * Spiegel zu ``DeviceKind`` in ``backend/src/heizung/models/enums.py``.
 *
 * ``relay`` kam mit Sprint 24 und hat hier gefehlt — §5.63, derselbe
 * Fall wie ``device_manual`` in Sprint 20f. Diesmal hat der Typ es
 * gefangen: die Relais-Karte verglich gegen ``"relay"``, und ``tsc``
 * meldete „types have no overlap". Ohne diesen Vergleich wäre die Lücke
 * stumm geblieben — ein Relais hätte auf der Geräteseite die
 * Vicki-Kacheln gezeigt (Ist, Soll, Ventil), die bei ihm alle leer sind.
 *
 * ``sensor`` hat bis heute **keinen Konsumenten** im Backend (AE-78
 * §9.5): es ist kein Raumfühler integriert.
 */
export type DeviceKind = "thermostat" | "sensor" | "relay";

export type DeviceVendor = "mclimate" | "milesight" | "manual";

/** Device-Health (AE-53): aus Uplink-Latenz + Plausibilitaet abgeleitet. */
export type DeviceHealthState =
  "healthy" | "degraded" | "silent" | "suspicious";

// Sprint 15d (AE-65): Batterie als orthogonale dritte Health-Achse neben
// DeviceHealthState (offline/implausible). Seit Sprint 20 (AE-72) abgeleitet
// aus dem 24-h-Median der Geraete-Spannung, nicht mehr aus einem Prozentwert;
// Spiegel zu DeviceRead.battery_state.
export type BatteryHealthState = "ok" | "warn" | "kritisch" | "unbekannt";

/**
 * Ventil-Hinweis (Sprint 20e, T7/T10). Spiegel zu ``ValveState`` in
 * ``services/valve_health.py``.
 *
 * Read-time abgeleitet aus dem 2-h-Fenster über ``sensor_reading`` — keine
 * Spalte, kein Beat-Task. Das Urteil kommt vollständig aus dem Backend; das
 * Frontend baut die Schwellen NICHT nach (sie stehen in den Settings und
 * sind pro Haus verstellbar).
 *
 * ``ok`` heißt „im Fenster nichts auffällig", ``unbekannt`` heißt „zu wenige
 * Messwerte". Die beiden sind nicht dasselbe: ein Gerät, das schweigt, ist
 * kein Gerät, dessen Ventil in Ordnung ist.
 */
export type ValveState =
  | "ok"
  | "ventil_klemmt_zu"
  | "zimmer_zu_warm"
  | "unbekannt";

/**
 * Hardware-Fehler am Thermostat (15.12.2026). Spiegel zu ``GeraeteFehler``
 * in ``services/geraete_fehler.py``.
 *
 * Read-time abgeleitet aus einem **24-h**-Fenster über ``sensor_reading`` —
 * das ist der Unterschied zu `ValveState`, der über zwei Stunden urteilt.
 * Eine abgefallene Rückplatte soll nach einem Tag auffallen, ein zu warmes
 * Zimmer nach zwei Stunden.
 *
 * `ventil_schliesst_nicht` stand bis zum 15.12.2026 in `ValveState`. Die
 * Regel urteilt seither über die **Motorstellung** statt über die
 * Ventilöffnung: Letztere ist eine Ableitung, die der Codec bei
 * `motor_range = 0` auf 0 setzt — also ausgerechnet bei den Geräten ohne
 * Rückplatte, die den Hinweis am nötigsten brauchen.
 *
 * Ein Gerät kann **mehrere** dieser Fehler gleichzeitig tragen; deshalb ist
 * das Feld eine Liste und kein Zustand. Eine leere Liste heißt nicht
 * „gesund" — dafür ist `hardware_messungen` da.
 */
export type GeraeteFehler =
  /** Letzte Meldung **mit** Rückplatte liegt länger als 24 h zurück. */
  | "nicht_montiert"
  /** `lowMotorConsumption` in über der Hälfte der Messmeldungen: der Motor
   * fährt gegen nichts. */
  | "motor_laeuft_leer"
  /** `motor_range = 0` in allen Messmeldungen — kein gültiger Bereich, und
   * damit auch keine verwertbare Ventilöffnung. */
  | "nicht_eingemessen"
  /** Motor steht 24 h auf dem Anschlag „ganz zu", und das Zimmer ist zu
   * kalt. */
  | "ventil_oeffnet_nicht"
  /** Motor steht 24 h auf „ganz offen", und das Zimmer ist zu warm. */
  | "ventil_schliesst_nicht";

/**
 * Worauf das relative Urteil von Regel 3b fußt (Sprint 20e-b). Spiegel zu
 * ``ValveReferenz`` in ``services/valve_health.py``.
 *
 * Seit 20e-b verlangt 3b zwei Bedingungen (UND): Ist über dem Sollwert UND
 * Ist über vergleichbaren Zimmern. Welche Zimmer „vergleichbar" sind, wählt
 * eine Rückfallkette je nach Belegung — und der Hinweistext muss es nennen,
 * sonst müsste ein Hausmeister raten, womit sein Zimmer verglichen wurde.
 *
 * | Wert | Referenzmenge |
 * |---|---|
 * | ``unbelegt`` | die nicht belegten Zimmer (der Normalfall) |
 * | ``alle`` | alle Zimmer — Rückfall in der Hochsaison, mit größerem Delta |
 * | ``keine`` | zu wenige Zimmer: **kein** 3b-Urteil |
 *
 * ``keine`` ist eine Aussage und kein Fehler. Deshalb ein eigener Wert und
 * nicht ``null``.
 */
export type ValveReferenz = "unbelegt" | "alle" | "keine";

/** Zone-Health (AE-53): aus den Devices der Zone aggregiert (no_device statt suspicious). */
export type ZoneHealthState = "healthy" | "degraded" | "silent" | "no_device";

// ---------------------------------------------------------------------------
// Sprint 14a (D2/D9): Nested-Zuordnung + Diagnose-Felder im Device-Response.
// Spiegelt schemas/device.py (DeviceZoneRead / DeviceRoomRead /
// DeviceRoomTypeRead / DeviceActiveOverrideRead / DeviceLatestReadingRead).
// ---------------------------------------------------------------------------

export interface DeviceRoomType {
  id: number;
  name: string;
}

export interface DeviceRoom {
  id: number;
  number: string;
  room_type: DeviceRoomType;
}

export interface DeviceZone {
  id: number;
  name: string;
  health_state: ZoneHealthState;
  room: DeviceRoom;
}

/**
 * Aktiver Override fuer die Zone des Geraets (read-only Diagnose, AE-61).
 * `setpoint_celsius` kommt als JSON-Number (Backend-field_serializer
 * Decimal->float). `expires_at` ist non-null (Backend-Model NOT NULL).
 */
export interface DeviceActiveOverride {
  source: OverrideSource;
  setpoint_celsius: number;
  started_at: string;
  expires_at: string;
  /**
   * Sprint 23 T1.7: der wirksame Wert, falls Layer 5 kappt — sonst
   * `null`/fehlend. Die Zonen-Karte zeigt sonst den Gastwunsch und
   * behauptet eine Wirkung, die es nicht gibt.
   */
  wirksam_gekappt_c?: number | null;
}

/** Juengster SensorReading-Frame fuer die Diagnose-Kacheln (D5). */
/**
 * Sprint 23 T1: die Grenzen des Drehrads, Soll und Ist getrennt.
 *
 * `soll` kommt aus dem Raumtyp (Bad-Zonen aus dem der Vorlage), `ist` aus
 * der Antwort des Geräts auf `0x15`. Fehlt `ist`, heißt das **nicht**
 * „falsch", sondern „nicht bestätigt" — bei einem Class-A-Gerät ist das
 * normal, solange es nicht gesendet hat.
 */
export interface DeviceLatestReading {
  valve_position: number | null;
  open_window: boolean | null;
  attached_backplate: boolean | null;
  // Sprint 14b: temperature (Backend field_serializer Decimal->float => number)
  // fuer Thermostat-Bubbles.
  temperature: number | null;
  // Sprint 20 (AE-72): die Spannung des LETZTEN Frames, in Volt. Nicht die
  // Grundlage des Badges — dafuer ist Device.battery_voltage_median da. Hier
  // steht ein Einzelwert, der unter Motorlast einbrechen kann.
  battery_voltage: number | null;
  recorded_at: string;
}

export interface Device {
  id: number;
  dev_eui: string;
  app_eui: string | null;
  kind: DeviceKind;
  vendor: DeviceVendor;
  model: string;
  label: string | null;
  heating_zone_id: number | null;
  /**
   * Sprint 13b.1 (AE-57): Lifecycle-Marker. `null` = aktiv, Timestamp =
   * stillgelegt. Listen-Endpoint blendet retired Rows per Default aus
   * (Opt-in via `?include_retired=true`). Frueheres `is_active` wurde
   * in Migration 0018 gedroppt.
   */
  retired_at: string | null;
  retired_reason: string | null;
  replaced_by_device_id: number | null;
  last_seen_at: string | null;
  /** Sprint 9.11x.b: vom MQTT-Subscriber aus FW-Reply gepflegt. */
  firmware_version: string | null;
  /** Sprint 11 (AE-53): Device-Health-Aggregat (offline/implausible). */
  health_state: DeviceHealthState;
  /**
   * Sprint 15d (AE-65): Batterie-Health-Achse, orthogonal zu health_state.
   * Sprint 20 (AE-72): read-time abgeleitet aus dem 24-h-Median der
   * Geraete-Spannung.
   * Sprint 20b (AE-73): die Schwellen stehen in den Backend-Settings
   * (BATTERY_OK_MIN_V / BATTERY_CRITICAL_MAX_V, Vorgabe 2,9 / 2,6 V) und
   * sind pro Haus verstellbar. Hier steht deshalb bewusst KEINE Zahl —
   * das Frontend kennt nur die Stufe, nicht die Grenze, die sie erzeugt
   * hat. Wer eine Zahl braucht, nimmt battery_voltage_median.
   */
  battery_state: BatteryHealthState;
  // Sprint 20e (T7/T10): Ventil-Hinweis plus der gemessene Abstand in
  // Kelvin, der zum Urteil gehört (knappster Wert des Fensters).
  /**
   * Sprint 24c: Rolle „nur messen". Spiegel zu ``device.measure_only``.
   *
   * Ein Gerät mit dieser Rolle misst und stellt nicht: es bekommt keine
   * Sollwerte, eine Drehung am Rad erzeugt keine Übersteuerung, und es
   * zählt nicht für die Geräte-Sicherheit.
   */
  measure_only: boolean;
  /**
   * Zustand der Kindersicherung, read-time abgeleitet
   * (``services/child_lock``). Vergleicht den **gewollten** mit dem
   * **gemeldeten** Zustand.
   *
   * ``ausstehend`` ist kein Fehler — die Bestätigung kommt mit dem
   * nächsten Keepalive. Nur ``fehlgeschlagen`` ist ein Befund.
   */
  child_lock_state: "bestaetigt" | "ausstehend" | "fehlgeschlagen";
  /**
   * Soll das Rad dieses Geräts gesperrt sein? (Sprint 23 T4-B)
   *
   * „Rolle nur messen **oder** Gast-Sperre des Zimmers" — die Ausgabe von
   * `soll_kindersicherung`. Kommt fertig vom Server, weil der Wert dort
   * schon für das Urteil gerechnet wird; ihn hier aus zwei Gründen ein
   * zweites Mal zusammenzusetzen wäre die zweite Wahrheit aus §5.53.
   */
  rad_gesperrt_gewollt: boolean;
  valve_state: ValveState;
  valve_delta_k: number | null;

  // --- Hardware-Fehler (15.12.2026) -----------------------------------
  /**
   * Alle zutreffenden Hardware-Fehler, in der Reihenfolge der Diagnose:
   * erst sitzt das Gerät, dann ist es eingemessen, dann fährt der Motor
   * gegen etwas, dann stimmt die Richtung. Keine Rangfolge — wer die
   * Liste von oben liest, liest sie in der Reihenfolge, in der er am
   * Heizkörper vorgeht.
   */
  hardware_fehler: GeraeteFehler[];
  /**
   * Messmeldungen im 24-h-Fenster. Unterscheidet „keine Fehler" von
   * „nicht beurteilt": unter sechs Messwerten urteilt das Backend nicht,
   * und die Liste ist dann aus einem anderen Grund leer.
   */
  hardware_messungen: number;
  /** Stunden seit der letzten Meldung **mit** Rückplatte. `null`, wenn das
   * Gerät das Feld nicht führt (alte Firmware) oder durchgehend montiert
   * gemeldet hat. */
  stunden_ohne_rueckplatte: number | null;
  /** Anteil der Messmeldungen mit Motor-Leerlauf, in Prozent. */
  leerlauf_anteil_pct: number | null;
  /** Zuletzt gemeldete Motorstellung. 0 = ganz offen. */
  motor_position: number | null;
  /** Zuletzt gemeldeter Motorbereich. 0 = nicht eingemessen; dann ist jede
   * Aussage über „ganz zu" oder „ganz offen" leer. */
  motor_range: number | null;
  /**
   * Sprint 25 T3: seit wann nimmt dieses Gerät den gesendeten Sollwert
   * nicht an? UTC ISO-8601, `null` heißt „nimmt an, soweit bekannt".
   *
   * `null` ist ausdrücklich **nicht** „geprüft und in Ordnung": ein Gerät,
   * das noch nie einen Downlink bekommen hat, steht ebenfalls auf `null`.
   *
   * Echtes Feld der Tabelle (Migration 0039) und kein abgeleiteter Wert —
   * die Zahl der Versuche lebt in Redis mit vier Stunden Frist, und genau
   * ihr Verfallen war der Befund, den T3 behebt.
   */
  abgleich_erschoepft_seit: string | null;
  // Sprint 20e-b: gegen was Regel 3b verglichen hat — Referenzmenge, deren
  // Median in °C und der knappste Abstand dazu in Kelvin. Der Hinweistext
  // nennt beide Abstände, damit „zu warm" nicht nach Wetter aussieht.
  valve_referenz: ValveReferenz;
  valve_referenz_median_c: number | null;
  valve_referenz_delta_k: number | null;
  /**
   * Der Median, aus dem battery_state entstanden ist — in Volt. Die Zahl, die
   * neben die Stufe gehoert („OK · 3,1 V"). NICHT
   * latest_reading.battery_voltage nehmen: ein einzelner Frame kann unter
   * Motorlast einbrechen, dann widerspricht der Badge sich selbst.
   * null, wenn die Mindest-Stichprobe im Fenster nicht erreicht ist.
   */
  battery_voltage_median: number | null;
  /**
   * Sprint 23 T1: die Grenzen des Drehrads.
   *
   * `soll` kommt aus dem Raumtyp (Bad-Zonen aus dem der Vorlage), `ist`
   * aus der Antwort des Geräts auf `0x15` samt Zeitpunkt. Fehlt `ist`,
   * heißt das **nicht** „falsch", sondern „nicht bestätigt" — bei einem
   * Class-A-Gerät ist das normal, solange es nicht gesendet hat.
   *
   * Ein Gerät ohne Zone (Reserve-Pool) hat kein `soll`: ohne Einsatzort
   * gibt es keine Grenzen, und das ist eine Aussage, kein fehlender Wert.
   */
  grenzen_soll_min_c: number | null;
  grenzen_soll_max_c: number | null;
  grenzen_ist_min_c: number | null;
  grenzen_ist_max_c: number | null;
  grenzen_bestaetigt_um: string | null;
  /**
   * Gesetzt, wenn im Fenster ein Batteriewechsel erkannt wurde (Sprung
   * >= 0,3 V nach oben). Dann zaehlen nur Messwerte ab diesem Zeitpunkt, und
   * solange es davon weniger als drei gibt, ist battery_state "unbekannt" —
   * rund eine halbe Stunde. Mit diesem Feld kann die Oberflaeche den Grund
   * nennen statt einen Fehler zu suggerieren.
   */
  battery_jump_at: string | null;
  /**
   * Letzter bekannter Spannungswert in Volt und sein Zeitpunkt —
   * unabhängig vom Bewertungs-Fenster und davon, ob eine Stufe zustande kam.
   *
   * Regel aus dem Befund vom 30.09.2026: nie ein Badge ohne Spannung, wenn
   * irgendeine bekannt ist. Beide null heißt: nie eine gemeldet (oder die
   * letzte liegt länger als 30 Tage zurück).
   */
  battery_last_voltage: number | null;
  battery_last_at: string | null;
  created_at: string;
  updated_at: string;
  // Sprint 14a (D1/D2): Cross-Sicht-Felder.
  hardware_number: string | null;
  heating_zone: DeviceZone | null;
  active_override: DeviceActiveOverride | null;
  latest_reading: DeviceLatestReading | null;
}

export interface DeviceCreate {
  dev_eui: string;
  app_eui?: string | null;
  kind: DeviceKind;
  vendor: DeviceVendor;
  model: string;
  label?: string | null;
  heating_zone_id?: number | null;
}

export interface DeviceUpdate {
  app_eui?: string | null;
  kind?: DeviceKind;
  vendor?: DeviceVendor;
  model?: string;
  label?: string | null;
  /** Sprint 14a (D1/D5): Hardware-Nummer per Inline-Edit (Detail-Seite). */
  hardware_number?: string | null;
  heating_zone_id?: number | null;
}

export interface SensorReading {
  time: string;
  fcnt: number | null;
  temperature: number | null;
  setpoint: number | null;
  valve_position: number | null;
  // Sprint 20 (AE-72): Spannung statt Prozent. Bestandszeilen von vor
  // Migration 0024 haben null — die Tabelle zeigt dort einen Strich.
  battery_voltage: number | null;
  rssi_dbm: number | null;
  snr_db: number | null;
  // Sprint 14a (D9): Codec-Felder, vom Backend in SensorReadingRead
  // gespiegelt (NULL wenn das Feld im Frame fehlte / alter Codec).
  open_window: boolean | null;
  attached_backplate: boolean | null;
}

export interface SensorReadingsQuery {
  from?: string;
  to?: string;
  limit?: number;
}

/**
 * Filter für die Geräteliste.
 *
 * `limit` und `offset` stehen hier **nicht** (Sprint 20c, B-20c-1):
 * `devicesApi.list` holt immer alle Seiten und setzt beide selbst. Ein Feld,
 * das der Aufrufer setzen kann und das dann überschrieben wird, wäre ein
 * Schalter ohne Wirkung — und genau die Sorte, die jemand für eine
 * Begrenzung hält, die es nicht gibt.
 */
export interface DeviceListQuery {
  vendor?: DeviceVendor;
}

export interface DeviceAssignZoneRequest {
  heating_zone_id: number;
}

export interface DeviceAssignZoneResponse {
  device_id: number;
  dev_eui: string;
  heating_zone_id: number | null;
  label: string | null;
  updated_at: string;
}

/**
 * Sprint 13b.1 (AE-57): atomarer Pool-Reassign-Tausch. Body fuer
 * POST /api/v1/devices/{device_id}/replace/from-pool.
 */
export interface DeviceReplaceFromPoolRequest {
  new_pool_device_id: number;
}

/**
 * Sprint 13b.1 (AE-57): Stilllegung ohne Ersatz. Body fuer
 * POST /api/v1/devices/{device_id}/retire. ``reason`` ist Backend-
 * Freitext (1-255 chars); Frontend-Dropdown sendet einen der vier
 * Strings "Defekt" / "Batterie leer" / "Verlust" / "Wartung".
 */
export interface DeviceRetireRequest {
  reason: string;
}

/**
 * Hardware-Status-Snapshot (Sprint 9.13c). Spiegelt
 * ``HardwareStatusResponse`` aus ``schemas/device.py``.
 *
 * **Sprint 20e (T5): zwei Quellen, und ``source`` sagt welche.** Für ein
 * zugeordnetes Gerät mit Montage-Nachweis urteilt der Nachweis
 * (``mounted_confirmed``), sonst wie bisher das ``window_minutes``-Fenster
 * über ``sensor_reading.attached_backplate`` (``window``).
 *
 * ``last_seen`` und ``frames_in_window`` beschreiben in beiden Fällen das
 * Fenster, nicht das Urteil — bei einem belegt montierten Gerät sind sie
 * die Diagnose („Urteil montiert, Taster meldet trotzdem false").
 */
export interface HardwareStatusResponse {
  status: "active" | "inactive";
  source: "mounted_confirmed" | "window";
  mounted_confirmed_at: string | null;
  last_seen: string | null;
  frames_in_window: number;
  window_minutes: number;
}

/**
 * ``PaketverlustAntwort`` aus ``schemas/device.py`` (02.11.2026).
 *
 * **Eine Messung, keine Schätzung.** Der LoRaWAN-Zähler läuft lückenlos
 * hoch, auch über die Frames, die niemand gehört hat.
 *
 * ``anteil_prozent`` ist ``null``, wenn im Fenster weniger als zwei
 * Frames liegen — das ist **nicht** 0 %. Wer hier eine Null anzeigt,
 * behauptet einen gemessenen Funk, den es nicht gibt.
 *
 * ``neustarts`` sind Rücksetzungen des Zählers (Neustart, Rejoin) und
 * kein Verlust; ``doppelt`` ist Mehrfachempfang über zwei Gateways.
 */
export interface PaketverlustAntwort {
  empfangen: number;
  erwartet: number;
  verloren: number;
  anteil_prozent: number | null;
  neustarts: number;
  doppelt: number;
  ohne_zaehler: number;
  stunden: number;
  von: string | null;
  bis: string | null;
}

/**
 * API-Fehler-Schema (FastAPI default: { detail: string | object[] }).
 *
 * Sprint 13b.2 B-Sprint13b2-4 (AE-59): optionales ``error_code``-Feld
 * aus dem Backend-Body. Heute ausschliesslich von Lifecycle-Endpoints
 * gesetzt (4 Codes, siehe ``lib/api/error-codes.ts``). FastAPI-
 * Default-Pfade (ValidationError, generische ``HTTPException``-Aufrufe
 * ohne unseren App-weiten Handler) liefern das Feld NICHT;
 * ``undefined`` ist der Normalfall fuer andere Endpoint-Familien.
 */
export interface ApiError {
  status: number;
  detail: string | unknown;
  error_code?: string;
}

// ---------------------------------------------------------------------------
// Sprint 8 Stammdaten — Spiegel zu backend/src/heizung/schemas/*.py
// ---------------------------------------------------------------------------

/**
 * Raumtyp (Sprint 8.4). Hotelzimmer oder andere Einheiten (Tagungsraum, etc.).
 * Default-Sollwerte werden in der Engine als Layer-1-Basis verwendet.
 */
export interface RoomType {
  id: number;
  name: string;
  description: string | null;
  is_bookable: boolean;
  default_t_occupied: number;
  default_t_vacant: number;
  default_t_night: number;
  max_temp_celsius: number | null;
  min_temp_celsius: number | null;
  treat_unoccupied_as_vacant_after_hours: number | null;
  created_at: string;
  updated_at: string;
}

export interface RoomTypeCreate {
  name: string;
  description?: string | null;
  is_bookable?: boolean;
  default_t_occupied?: number;
  default_t_vacant?: number;
  default_t_night?: number;
  max_temp_celsius?: number | null;
  min_temp_celsius?: number | null;
  treat_unoccupied_as_vacant_after_hours?: number | null;
}

export interface RoomTypeUpdate {
  /**
   * Sprint 24e (§5.63): **Echo** der bearbeiteten Raumtyp-ID, kein Feld,
   * das etwas ändert. Der Server weist die Anfrage ab, wenn sie nicht zur
   * Pfad-ID passt — eine zweite Sicherung gegen den Befund vom
   * 25.10.2026, bei dem das Formular einen fremden Datensatz zeigte.
   */
  id?: number;
  name?: string;
  description?: string | null;
  is_bookable?: boolean;
  default_t_occupied?: number;
  default_t_vacant?: number;
  default_t_night?: number;
  max_temp_celsius?: number | null;
  min_temp_celsius?: number | null;
  treat_unoccupied_as_vacant_after_hours?: number | null;
}

/**
 * Sprint 20d (B-20c-2): **kein** `limit`/`offset` mehr. `roomTypesApi.list`
 * holt alle Seiten selbst; ein Aufrufer, der hier eine Zahl setzen koennte,
 * koennte die Liste still abschneiden.
 */
export interface RoomTypeListQuery {
  is_bookable?: boolean;
}

// ---------------------------------------------------------------------------
// Zimmer (Sprint 8.4)
// ---------------------------------------------------------------------------

export type Orientation = "N" | "NE" | "E" | "SE" | "S" | "SW" | "W" | "NW";

export type RoomStatus =
  "vacant" | "occupied" | "reserved" | "cleaning" | "blocked";

export interface Room {
  id: number;
  number: string;
  display_name: string | null;
  room_type_id: number;
  floor: number | null;
  orientation: Orientation | null;
  status: RoomStatus;
  guest_override_blocked: boolean;
  /**
   * Sprint 23 T4-A: endet die Sperre mit der Abreise? Die Oberfläche
   * braucht beide Felder — „gesperrt" allein sagt nicht, ob sich jemand
   * nach dem Check-out darum kümmern muss.
   */
  guest_block_bis_checkout: boolean;
  notes: string | null;
  created_at: string;
  updated_at: string;
  // Sprint 14d (R-A, §5.63): Bool-Indikator „>= 1 aktive Übersteuerung".
  // Backend RoomRead befüllt es nur im Listen-Endpoint (sonst false).
  has_active_override: boolean;

  // Welche Übersteuerung gilt, und ob ein Boost ginge (02.11.2026, §5.63).
  // Wie `has_active_override` befüllt **nur** der Listen-Endpoint diese
  // Felder.
  //
  // `has_active_override` sagt „eine läuft" und verschweigt **welche** —
  // für die Kennzeichnung eines Boosts (Flammen-Zeichen, „Boost bis
  // HH:MM") braucht die Zeile die Quelle.
  uebersteuerung_quelle: OverrideSource | null;
  uebersteuerung_ende: string | null;

  /** Ob ein Boost gerade möglich wäre. */
  boost_moeglich: boolean;
  /**
   * Maschinenlesbare Marke des Grundes (`services/boost`). Der
   * Diskriminator gehört ins Feld und nicht in den Satz (§5.64).
   */
  boost_grund: string | null;
  /**
   * Der Satz für den Menschen. Er steht am Knopf als Tooltip **und** als
   * `sr-only`-Text — kein Knopf ohne sichtbaren Grund (§5.57).
   */
  boost_hinweis: string | null;
  /**
   * Das Ende, das ein Boost **hätte**. Steht in der Beschriftung des
   * Knopfes, damit er vorher sagt, was er tut.
   */
  boost_ende: string | null;

  // Ist und Soll der Referenzzone (15.10.2026, §5.63). Wie
  // `has_active_override` befüllt **nur** der Listen-Endpoint diese drei
  // Felder; Einzel-Responses liefern `null`.
  //
  // Welche Zone ein Zimmer vertritt, entscheidet das Backend
  // (`services/referenzzone`: Schlafzimmer, bei zwei das linke, nie das
  // Kinderzimmer) — hier wird nichts geraten, auch nicht aus den Namen.
  /**
   * Zone, aus der `mean_temperature_c` stammt.
   *
   * `null` heißt seit dem 16.11.2026 nicht mehr „kein Schlafzimmer",
   * sondern „mehrere Zonen und keine davon eindeutig": bei **genau einer**
   * Zone vertritt sie sich selbst. Vorher stand bei Bar und Rezeption
   * kein Ist, weil ihre Zonen „Barbereich" und „Eingang" heißen.
   */
  reference_zone_id: number | null;
  /** Ist: Zonen-Mittelwert über die gesunden Vickis der Referenzzone. */
  mean_temperature_c: number | null;
  /** Soll: jüngster HARD_CLAMP-Setpoint des Zimmers (1-h-Fenster). */
  engine_setpoint_c: number | null;
  /**
   * Aktive Geräte in den Zonen dieses Zimmers (16.11.2026).
   *
   * `0` heißt „kein Gerät", `null` heißt „nicht ermittelt" — nur der
   * Listen-Endpoint füllt das Feld. Die Unterscheidung ist der Punkt: bei
   * einem leeren Ist war die nächste Frage jedes Mal „hängt da überhaupt
   * etwas?", und die Antwort stand nur auf der Zimmerseite.
   */
  geraete_anzahl: number | null;

  /**
   * Sprint 24d (§5.63): Zimmer mit **nicht buchbarem** Raumtyp — Bar,
   * Rezeption, Spa. Es hat keine Belegung, und die Anzeige nennt es
   * „Allgemeinbereich" statt „Frei"; ein Bereich ist nicht leer, er hat
   * Betrieb.
   *
   * Backend leitet das read-time aus `room_type.is_bookable` ab (keine
   * Spalte, kein neuer `RoomStatus`-Wert). Liste und Einzel-Response
   * befüllen es, die Write-Antworten lassen es auf `false` — dort liest
   * es niemand.
   */
  ist_allgemeinbereich: boolean;
  /**
   * Sprint 24d (§5.63): Betriebszeit **dieses** Zimmers, als `HH:MM:SS`.
   * Nur für Allgemeinbereiche gefüllt; `null` = nicht festgelegt, dann
   * greift Raumtyp oder Haus.
   *
   * Intern sind es die Grenzen des Nacht-Fensters mit getauschter
   * Bedeutung — außerhalb der Betriebszeit ist bei einem Bereich genau
   * das, was bei einem Gästezimmer die Nacht ist.
   */
  betriebszeit_von: string | null;
  betriebszeit_bis: string | null;
}

// Sprint 12c (AE-58): Body fuer PATCH /rooms/{id}/override-block-state.
// Eigener Endpoint, NICHT Teil von RoomUpdate.
export interface RoomOverrideBlockUpdate {
  blocked: boolean;
}

export interface RoomCreate {
  number: string;
  display_name?: string | null;
  room_type_id: number;
  floor?: number | null;
  orientation?: Orientation | null;
  notes?: string | null;
}

export interface RoomUpdate {
  number?: string;
  display_name?: string | null;
  room_type_id?: number;
  floor?: number | null;
  orientation?: Orientation | null;
  status?: RoomStatus;
  notes?: string | null;
}

/**
 * Sprint 20d (B-20c-2): **kein** `limit`/`offset` mehr — siehe
 * `RoomTypeListQuery`. Die vier Aufrufer hatten zuvor 1000, 1000, 200 und
 * nichts; jetzt entscheidet das keiner von ihnen mehr.
 */
export interface RoomListQuery {
  room_type_id?: number;
  status?: RoomStatus;
  floor?: number;
}

// ---------------------------------------------------------------------------
// Heizzonen (Sprint 8.4)
// ---------------------------------------------------------------------------

export type HeatingZoneKind =
  "bedroom" | "bathroom" | "living" | "hallway" | "common_area" | "other";

/**
 * Was einer Zone fehlt, falls ihr etwas fehlt (Sprint 24d, §5.63).
 *
 * `null` heißt: nichts fehlt. Ein Fühler mit der Rolle „nur messen" zählt
 * als Fühler und nicht als Stellglied — messen kann er, heizen nicht.
 */
export type ZonenGeraeteLuecke = "kein_fuehler" | "kein_stellglied" | "beides";

export interface HeatingZone {
  id: number;
  room_id: number;
  kind: HeatingZoneKind;
  name: string;
  is_towel_warmer: boolean;
  // Sprint 14b (§5.63): Backend HeatingZoneRead liefert health_state seit
  // Sprint 11 (AE-53); Frontend-Type-Spiegel war bislang lückenhaft.
  health_state: ZoneHealthState;
  created_at: string;
  updated_at: string;
  // Sprint 14d FU-5 (§5.63): aktiver Zone-Override read-only. Gleiche Form wie
  // DeviceActiveOverride. Ersetzt den useZoneOverride-Roundtrip in ZoneCard.
  active_override: DeviceActiveOverride | null;
  // Sprint 14e FU-1 (§5.63): Zone-Aggregat-Ist-Temperatur (arithm. Mittel ueber
  // healthy + aktive Vickis, AE-51 §4.1). Backend serialisiert Decimal->number.
  // null = keine healthy Vicki mit Temperatur in der Zone.
  mean_temperature_c: number | null;
  // Sprint 14e FU-2 (§5.63): zuletzt von der Engine als HARD_CLAMP gesetzter
  // Setpoint des Zimmers (AE-55 P1). Alle Zonen eines Zimmers teilen den Wert
  // (AE-51 §4.2). null = kein HARD_CLAMP-Eval im 1h-Fenster.
  engine_setpoint_c: number | null;
  /**
   * Sprint 24d (§5.63): **wann** `mean_temperature_c` gemessen wurde.
   *
   * Der Anlass ist ein Befund vom 24.10.2026: die Karte zeigte „—", weil
   * die Abfrage die jüngste Zeile je Gerät nahm — und eine Befehlsantwort
   * führt keine Temperatur. Der Filter sitzt jetzt in der Abfrage; der
   * Zeitstempel steht daneben, damit ein alter Messwert als alter zu
   * erkennen ist.
   */
  mean_temperature_at: string | null;
  /**
   * Sprint 24d (§5.63): was der Zone fehlt. `null` = nichts.
   *
   * „Kein Gerät" stand auch dort, wo ein Fühler zugeordnet ist und nur
   * das Stellglied fehlt. Das Kennzeichen hatte recht und sagte das
   * Falsche.
   */
  geraete_luecke: ZonenGeraeteLuecke | null;
}

export interface HeatingZoneCreate {
  kind: HeatingZoneKind;
  name: string;
  is_towel_warmer?: boolean;
}

export interface HeatingZoneUpdate {
  kind?: HeatingZoneKind;
  name?: string;
  is_towel_warmer?: boolean;
}

// ---------------------------------------------------------------------------
// Belegungen (Sprint 8.5)
// ---------------------------------------------------------------------------

export type OccupancySource = "manual" | "pms";

export interface Occupancy {
  id: number;
  room_id: number;
  check_in: string;
  check_out: string;
  guest_count: number | null;
  source: OccupancySource;
  external_id: string | null;
  is_active: boolean;
  cancelled_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface OccupancyCreate {
  room_id: number;
  check_in: string;
  check_out: string;
  guest_count?: number | null;
  source?: OccupancySource;
  external_id?: string | null;
}

/**
 * Belegungen werden **echt** paginiert (Sprint 20d Entscheidung B), also
 * behaelt diese Abfrage `limit` und `offset` — im Gegensatz zu Zimmern und
 * Raumtypen. `order` steuert die Richtung der Sortierung nach
 * `(check_in, id)`.
 */
/**
 * Zimmer-Verlauf (Sprint 21 A1) — Spiegel zu `schemas/room_history.py`.
 *
 * `temperature` und `setpoint` sind **Zahlen**, nicht Zeichenketten: das
 * Backend serialisiert `Decimal` per `field_serializer` auf `float`. Wer
 * hier `string` schreibt, bekommt ein Diagramm, das auf 0 zeichnet (der
 * Hotfix #272 war genau das) — und `null` heisst "in diesem Eimer kein
 * Wert" und darf nicht zu 0 werden.
 */
export type RoomHistoryRange = "24h" | "7d";

export interface RoomHistoryPoint {
  /** Beginn des Eimers, UTC-ISO. */
  t: string;
  temperature: number | null;
  /** Der Sollwert, der **gilt** — der der Engine für diese Zone. */
  setpoint: number | null;
  /**
   * Was das Gerät meldet, **nur wenn es abweicht** — sonst `null`.
   *
   * Zwei Felder und nicht eines, weil die Frage zwei ist: „worauf soll es
   * stehen" und „worauf steht es". Bis zum 31.10.2026 trug `setpoint` den
   * Geräte-Wert und beantwortete damit die zweite, während die
   * Beschriftung im Diagramm die erste versprach.
   */
  geraet_setpoint: number | null;
}

export interface RoomHistoryZone {
  zone_id: number;
  name: string;
  kind: HeatingZoneKind;
  /** Leer heisst: Zone existiert, hat im Fenster aber nichts gemeldet. */
  points: RoomHistoryPoint[];
}

/** Aufgeloestes Nachtfenster in Ortszeit (`timezone`), `HH:MM:SS`. */
export interface RoomHistoryNightWindow {
  start: string;
  end: string;
}

/**
 * Eine Absenkungs-Phase als **Zeitspanne** (UTC-ISO), vom Server schon auf
 * das Fenster zugeschnitten.
 *
 * Der Unterschied zu `RoomHistoryNightWindow`: dort steht die
 * Konfiguration (`22:00:00`), hier die tatsächlichen Phasen. Die
 * Umrechnung Ortszeit → UTC samt Sommerzeit macht der Server mit
 * `zoneinfo`, dieselbe Bibliothek wie die Engine (§5.65) — im Browser
 * stünde sie ohne Testlauf.
 */
export interface RoomHistoryNightBand {
  start: string;
  end: string;
}

export interface RoomHistory {
  room_id: number;
  range: RoomHistoryRange;
  bucket_minutes: number;
  /** Halboffen: `>= range_from`, `< range_to`. UTC-ISO. */
  range_from: string;
  range_to: string;
  /** Zone der `night_window`-Zeiten — ohne sie ist eine Uhrzeit nichts (§5.79). */
  timezone: string;
  night_window: RoomHistoryNightWindow | null;
  night_bands: RoomHistoryNightBand[];
  zones: RoomHistoryZone[];
}

export interface OccupancyListQuery {
  from?: string;
  to?: string;
  room_id?: number;
  active?: boolean;
  order?: "asc" | "desc";
  limit?: number;
  offset?: number;
}

/**
 * Antwort von `GET /api/v1/occupancies` — Envelope, keine nackte Liste.
 *
 * Spiegel zu `OccupancyListResponse` in
 * `backend/src/heizung/schemas/occupancy.py`. `total` ist die Gesamtzahl zu
 * **denselben** Filtern, nicht die Laenge von `items`; daraus baut die
 * Oberflaeche „N von M".
 */
export interface OccupancyListResponse {
  items: Occupancy[];
  total: number;
  limit: number;
  offset: number;
}

// ---------------------------------------------------------------------------
// global_config (Sprint 8.6 — Singleton)
// ---------------------------------------------------------------------------

export interface GlobalConfig {
  id: number;
  hotel_name: string;
  timezone: string;
  default_checkin_time: string;
  default_checkout_time: string;
  summer_mode_active: boolean;
  summer_mode_starts_on: string | null;
  summer_mode_ends_on: string | null;
  alert_email: string | null;
  // Ortszeit "HH:MM:SS" (§5.65). Schwelle des Belegungs-Import-Watchdogs.
  occupancy_import_expected_by_local: string;
  // Laufzeit-Felder zum Mailversand (Sprint 18, T4). Read-only — sie stehen
  // NICHT in GlobalConfigUpdate, weil sie das System schreibt, nicht der
  // Hotelier. Spiegel zu schemas/global_config.py (§5.63).
  last_mail_attempt_at: string | null;
  last_mail_ok_at: string | null;
  last_mail_error: string | null;
  created_at: string;
  updated_at: string;
}

// ---------------------------------------------------------------------------
// Auth + User (Sprint 9.17, AE-50)
// ---------------------------------------------------------------------------

export type UserRole = "admin" | "mitarbeiter";

export interface User {
  id: number;
  email: string;
  role: UserRole;
  is_active: boolean;
  must_change_password: boolean;
  created_at: string;
  updated_at: string;
  last_login_at: string | null;
}

export interface LoginRequest {
  email: string;
  password: string;
}

export interface LoginResponse {
  user: User;
}

export interface ChangePasswordRequest {
  current_password: string;
  new_password: string;
}

export interface UserCreate {
  email: string;
  role: UserRole;
  initial_password: string;
}

export interface UserUpdate {
  role?: UserRole;
  is_active?: boolean;
}

export interface UserPasswordReset {
  new_password: string;
}

// ---------------------------------------------------------------------------
// Szenarien (Sprint 9.16, AE-48)
// ---------------------------------------------------------------------------

/**
 * Szenario-Listen-Item mit aktuellem GLOBAL-Aktivierungs-Status.
 * Spiegelt `ScenarioListItem` aus `backend/src/heizung/api/v1/scenarios.py`.
 */
export interface Scenario {
  id: number;
  code: string;
  name: string;
  description: string | null;
  is_system: boolean;
  default_active: boolean;
  parameter_schema: Record<string, unknown> | null;
  default_parameters: Record<string, unknown> | null;
  created_at: string;
  updated_at: string;
  current_global_assignment_active: boolean;
}

export type ScenarioScopeApi = "global";

export interface ScenarioToggleRequest {
  scope: ScenarioScopeApi;
}

/**
 * Globale RuleConfig — die 6 Engine-gelesenen Felder (Sprint 9.14, AE-46).
 * Spiegelt `RuleConfigGlobalRead` aus
 * `backend/src/heizung/schemas/rule_config.py`.
 *
 * Decimal-Werte kommen als String (volle Praezision aus Pydantic-Serialisierung).
 * Time-Werte kommen als ISO-String `HH:MM:SS`.
 */
export interface RuleConfigGlobal {
  id: number;
  t_occupied: string | null;
  t_vacant: string | null;
  t_night: string | null;
  /**
   * Zieltemperatur eines Boosts (02.11.2026, AE-83). Wie die drei
   * darüber ein `Decimal` aus dem Backend — als String, damit nichts
   * unterwegs gerundet wird.
   */
  boost_temperature: string | null;
  night_start: string | null;
  night_end: string | null;
  preheat_minutes_before_checkin: number | null;
  created_at: string;
  updated_at: string;
}

export interface RuleConfigGlobalUpdate {
  t_occupied?: string;
  t_vacant?: string;
  t_night?: string;
  /** Bereich 18–25 °C, geprüft in Zod **und** in Pydantic. */
  boost_temperature?: string;
  night_start?: string;
  night_end?: string;
  preheat_minutes_before_checkin?: number;
}

export interface GlobalConfigUpdate {
  hotel_name?: string;
  timezone?: string;
  default_checkin_time?: string;
  default_checkout_time?: string;
  summer_mode_active?: boolean;
  summer_mode_starts_on?: string | null;
  summer_mode_ends_on?: string | null;
  alert_email?: string | null;
  occupancy_import_expected_by_local?: string;
}

// ---------------------------------------------------------------------------
// event_log (Sprint 9.5 — Engine-Audit-Trace pro Layer)
// ---------------------------------------------------------------------------

export type EventLogLayer =
  | "summer_mode_fast_path"
  | "base_target"
  | "temporal_override"
  | "manual_override"
  // Sprint 12a T4 (AE-58): Off-Pipeline-Audit fuer device_adapter
  // Pre-Insert-Skip (VACANT-Raum oder Fenster offen). Eigene
  // synthetische ``evaluation_id``, gehoert keiner Engine-Tick-Eval.
  | "manual_override_blocked"
  | "guest_override"
  | "window_safety"
  | "device_detached"
  | "hard_clamp";

export type CommandReason =
  | "occupied_setpoint"
  | "vacant_setpoint"
  | "night_setback"
  | "day_setback"
  | "preheat_checkin"
  | "checkout_setback"
  | "window_open"
  | "device_detached"
  | "guest_override"
  | "long_vacant"
  | "frost_protection"
  | "summer_mode"
  | "manual"
  | "manual_event"
  // Sprint 12a T4 (AE-58): Reasons fuer MANUAL_OVERRIDE_BLOCKED-Layer-
  // Rows. Beide nur im Device-Adapter-Off-Pipeline-Pfad geschrieben.
  | "device_blocked_vacant"
  | "device_blocked_window"
  // Sprint 12c (AE-58): Uebersteuerungs-Sperre aktiv -> Vicki-Drehring
  // silent geskippt.
  | "device_blocked_room_blocked";

// ---------------------------------------------------------------------------
// Manual Override (Sprint 9.9 - Engine Layer 3)
// ---------------------------------------------------------------------------

/**
 * Spiegel zu ``OverrideSource`` in ``backend/src/heizung/models/enums.py``.
 *
 * ``device_manual`` kam mit Sprint 20f T2 und hat hier gefehlt (§5.63 — der
 * Frontend-Type-Spiegel gehoert in denselben PR wie die Schema-Aenderung).
 * Die Folge war sichtbar: `sourceRaw in SOURCE_LABEL` traf nicht zu, und
 * Badge wie Historie blieben **leer** statt die Quelle zu nennen.
 *
 * ``device`` wird seit Sprint 20f-b nicht mehr neu angelegt — der
 * abgeleitete Erkennungspfad hat Phantom-Overrides erzeugt. Der Wert bleibt,
 * weil Bestandszeilen ihn tragen.
 */
export type OverrideSource =
  | "device"
  | "device_manual"
  | "frontend_24h"
  | "frontend_checkout"
  /** Sprint 24d: Allgemeinbereich, Dauer frei gewählt (bis 24 h). */
  | "frontend_bereich"
  /**
   * 02.11.2026: ein Klick, Wert und Ende kommen vom Server. Das Ende ist
   * der nächste Wechsel des Nachtfensters **des Zimmers** — der Knopf
   * trägt es in seiner Beschriftung (Boost bis 20:00 im Haus).
   *
   * Steht **nicht** in `FrontendOverrideSource`: der Boost ist keine
   * Dauer-Auswahl, er hat seinen eigenen Weg
   * (`POST /rooms/[id]/boost`, ohne Rumpf).
   *
   * In diesem Kommentar steht bewusst weder ein Semikolon noch ein
   * einzelnes Anführungszeichen: der Spiegel-Test in
   * `test_override_quellen_spiegel._ts_union` liest die Union mit zwei
   * Regexen — bis zum Ende der Anweisung und dann paarweise über die
   * Anführungszeichen. Ein Semikolon schneidet die halbe Union ab, ein
   * einzelnes Anführungszeichen verschiebt die Paarbildung und
   * verschluckt die Werte danach. Beide Fehler sind beim Schreiben
   * dieses Kommentars passiert.
   */
  | "frontend_boost"
  /** Historisch, seit Fix A (20.10.2026) nicht mehr wählbar. */
  | "frontend_4h"
  /** Historisch, seit Fix A (20.10.2026) nicht mehr wählbar. */
  | "frontend_midnight";

/**
 * Quellen, die das Frontend selbst anlegen darf. ``device``-Overrides
 * werden ausschliesslich vom Backend ``device_adapter`` aus Vicki-
 * Uplinks erzeugt.
 */
export type FrontendOverrideSource =
  "frontend_24h" | "frontend_checkout" | "frontend_bereich";

/**
 * Spiegelt ``ManualOverrideResponse`` aus
 * ``backend/src/heizung/schemas/manual_override.py``. ``setpoint`` kommt
 * als String aus Pydantic-Decimal-Serialisierung — bewusst nicht in
 * Number umwandeln (Float-Rundungsfreiheit).
 *
 * Sprint 12a T3 (AE-58): ``heating_zone_id`` traegt optionalen Zone-
 * Scope. ``null`` = Room-Scope-Override (Backward-Compat fuer
 * Bestandsrows aus Lazy-Migration 0016).
 */
export interface ManualOverride {
  id: number;
  room_id: number;
  heating_zone_id: number | null;
  setpoint: string;
  source: OverrideSource;
  expires_at: string;
  reason: string | null;
  created_at: string;
  created_by: string | null;
  revoked_at: string | null;
  revoked_reason: string | null;
  /**
   * Sprint 23 T1.7: der **wirksame** Wert, falls Layer 5 kappt — sonst
   * `null`. Nur bei aktiven Zeilen gesetzt: eine abgelaufene gegen die
   * heutigen Grenzen zu rechnen würde eine Vergangenheit behaupten, die
   * so nicht war.
   */
  wirksam_gekappt_c: number | null;
}

export interface ManualOverrideCreate {
  setpoint: string;
  source: FrontendOverrideSource;
  reason?: string | null;
  /**
   * Sprint 24d: Dauer in Minuten, **Pflicht** fuer `frontend_bereich` und
   * bei jeder anderen Quelle verboten (der Server weist beides mit 422 ab).
   * Hoechstmass 1440 — 24 Stunden.
   *
   * Bei allen anderen Quellen steckt die Dauer im Namen; ein Feld, das
   * daneben wirkungslos mitfaehrt, waere genau der Schalter ohne Wirkung,
   * aus dem dieser Sprint entstanden ist.
   */
  dauer_minuten?: number;
  /**
   * Sprint 23 T4-A2: setzt zusätzlich die Gast-Sperre „bis Check-out" auf
   * dem **Zimmer** — der Gast kann den eingestellten Wert dann nicht mehr
   * verstellen, das Personal schon.
   *
   * Nur mit `source: "frontend_checkout"` erlaubt und nicht in einem
   * Allgemeinbereich; beides weist der Server mit 422 ab. Die Sperre endet
   * mit der Abreise, zusammen mit dieser Übersteuerung.
   */
  gast_sperre_bis_checkout?: boolean;
  /**
   * Sprint 12a T3 (AE-58): optionaler Zone-Scope. ``undefined`` /
   * weggelassen = Room-Scope-Override (Backward-Compat). Gesetzt =
   * Zone-Match (Backend FK-404-Check verifiziert, dass Zone zum Pfad-
   * Room gehoert).
   */
  heating_zone_id?: number;
}

export interface ManualOverrideListQuery {
  limit?: number;
  include_expired?: boolean;
  /**
   * Sprint 12a T3 (AE-58): optionaler Zone-Filter. Wenn gesetzt liefert
   * Backend Zone-Match + Room-Scope-Fallback (Zone > Room sortiert).
   * Ohne Param: alle Overrides des Raums (Backward-Compat).
   */
  zone_id?: number;
}

export interface EventLogEntry {
  time: string;
  room_id: number;
  evaluation_id: string;
  layer: EventLogLayer;
  device_id: number | null;
  setpoint_in: string | null; // Decimal — Backend liefert string
  setpoint_out: string | null;
  reason: CommandReason | null;
  details: Record<string, unknown> | null;
}

/**
 * Sprint 14c: Aggregierte Dashboard-KPIs (GET /api/v1/dashboard/kpi).
 * Spiegel zu ``schemas/dashboard.DashboardKpiRead`` (§5.63). Zod-Validierung
 * in ``lib/api/dashboard.ts``. ``avg_temperature_celsius`` ist eine Zahl
 * (Backend field_serializer->float), ``last_engine_tick`` UTC ISO-8601.
 */
export interface DashboardKpi {
  rooms_occupied: number;
  rooms_total: number;
  avg_temperature_celsius: number | null;
  // Sprint 21 (B-21-2): beide Zahlen über **zugeordnete** Geräte, das
  // Lager steht getrennt daneben. Hieß bis dahin `devices_total` und
  // zählte Pool und Lager mit — ein Nenner, der nicht mehr sagte, ob ein
  // Zimmer unversorgt ist.
  devices_online: number;
  devices_assigned: number;
  devices_pool: number;
  active_overrides: number;
  zones_window_open: number;
  last_engine_tick: string | null;
  // Sprint 15d (AE-65): aktive Geräte mit schwacher Batterie (warn∪kritisch).
  battery_low_count: number;
  /**
   * Sprint 25 T8: Zustand der Empfangskette, gelesen am **Ende** der
   * Kette (`sensor_reading`) und bewusst nicht am ChirpStack-
   * Gateway-Status — am 07.11.2026 war das Gateway in Ordnung, Port 1883
   * gesperrt und die Zahl der Meldungen null.
   *
   * Die Stufe bildet das Backend, weil die Schwellen in den Settings
   * stehen (`FUNKEMPFANG_GRUEN_MAX_MIN` / `_GELB_MAX_MIN`).
   */
  funkempfang_stufe: "online" | "verzoegert" | "keine_meldungen" | "unbekannt";
  funkempfang_letzte_meldung: string | null;
  funkempfang_alter_min: number | null;
  funkempfang_meldungen_10min: number;
  /**
   * Ob überhaupt ein Gerät die Fenstererkennung als eingeschaltet
   * gemeldet hat (letzte 7 Tage). Steuert, ob „Fenster offen" eine Zahl
   * oder „Erkennung inaktiv" zeigt.
   */
  fenstererkennung_aktiv: boolean;
  /**
   * Sprint 25 T3: aktive Geräte, bei denen der Abgleich nach drei
   * Versuchen aufgegeben hat und die seither **keinen** gesendeten
   * Sollwert bestätigt haben (`device.abgleich_erschoepft_seit`).
   *
   * Eigene Achse, kein Teil von „Geräte online": so ein Gerät **funkt**,
   * es meldet nur einen anderen Wert als den gesendeten.
   */
  befehle_nicht_angenommen: number;
  // Sprint 20e (T7/T10): die beiden Ventil-Hinweise, getrennt gezählt.
  // Getrennt, weil sie verschiedene Handgriffe bedeuten — eine gemeinsame
  // Zahl hätte den Hausmeister losgeschickt, ohne ihm zu sagen, was er
  // mitnehmen soll.
  valve_check_count: number;
  room_too_warm_count: number;
  /**
   * 13.11.2026: Zonen, in denen ein Relais **in Betrieb** ist und kein
   * aktueller Fühlerwert mehr ankommt.
   *
   * Eigene Achse, kein Teil von „Geräte online". Ein Relais hat keinen
   * eigenen Fühler: fehlt der Zonenwert, schaltet der Regler bewusst ab
   * (Zwangs-AUS) und die Zone heizt **nicht mehr**. Fühler 056 war am
   * 12./13.11. vierzehn Stunden stumm und dabei `health_state =
   * degraded` — auf der Offline-Achse also unauffällig.
   */
  relais_zonen_stumm: number;
  /**
   * Alter der jüngsten Meldung in der am längsten stummen Zone, in
   * Minuten. `null`, wenn keine Zone stumm ist **oder** wenn der Zone
   * gar kein Fühler zugeordnet ist — dort gibt es kein Alter.
   */
  relais_zonen_stille_min: number | null;
  platte_prozent: number;
  platte_frei_gb: number;
  platte_warnt: boolean;
  /**
   * S1 vom 10.12.2026 — Geräte, die ohne Erklärung neben ihrem Soll
   * stehen. Vom 28.11. bis zum 10.12.2026 hat die Engine hausweit keinen
   * Sollwert gesendet; 69 Geräte in 39 Zimmern wichen am Ende um mehr
   * als ein Grad ab, und **keine** Kachel dieser Seite hat es gezeigt.
   *
   * Eigene Achse, kein Teil von „Geräte online" und auch nicht von
   * „Befehle nicht angenommen": dort hat der Abgleich nach drei
   * Versuchen aufgegeben, es wurde also gesendet. Hier wurde **nicht
   * gesendet** (§5.73: zwei Fragen, zwei Achsen).
   *
   * Geräte mit laufender Übersteuerung, Kindersicherung oder gesperrter
   * Gast-Übersteuerung sind nicht gezählt — dort ist „kein Befehl" der
   * richtige Zustand.
   */
  engine_abweichende_geraete: number;
  /** Davon die, bei denen die Geräte-Frist überschritten ist (Vorgabe 6 h). */
  engine_geraete_ohne_befehl: number;
  /**
   * Alter des jüngsten Engine-Befehls im Haus, in Minuten. `null` heißt
   * „es steht keiner in der Datenbank" — und das ist nicht 0.
   */
  engine_stille_min: number | null;
  /**
   * Ob die hausweite Frist überschritten ist. **Das** ist die Zahl, an
   * der die Kachel rot wird — die Gerätezahl allein wäre es nicht, weil
   * eine Abweichung kurz nach einem Sollwert-Wechsel normal ist. Die
   * Fristen stehen in den Backend-Settings und werden hier **nicht**
   * nachgerechnet (§5.53).
   */
  engine_warnt: boolean;
}

// ---------------------------------------------------------------------------
// Sprint 15f — Belegungs-Import-Sichtbarkeit. Spiegel zu
// ``schemas/occupancy_import.OccupancyImportLogResponse`` (AE-66, §5.63).
// Zod-Validierung in ``lib/api/occupancy-import.ts``. ``status`` ist
// BACKEND-berechnet — das Frontend zeigt nur an, baut die Schwellen NICHT nach.
// ---------------------------------------------------------------------------

export type OccupancyImportStatus = "green" | "yellow" | "red";
export type OccupancyImportResult = "applied" | "rejected";

export interface OccupancyImportLogRow {
  received_at: string; // UTC ISO-8601 (Anzeige -> Europe/Vienna, §5.65)
  list_date: string; // YYYY-MM-DD — Kalendertag, NICHT durch die UTC-Pipeline
  external_id: string;
  rooms_occupied: number;
  rooms_closed: number;
  conflicts: number;
  /** Laufende Belegungen, deren Abreise die Liste geaendert hat (seit 19.10.2026). */
  checkouts_changed: number;
  result: OccupancyImportResult;
}

export interface OccupancyImportLog {
  status: OccupancyImportStatus;
  last_success_at: string | null; // UTC ISO-8601 oder null ("noch nie")
  expected_by_local: string; // "HH:MM" (Ortszeit, ohne Einheit — fuer Formulare)
  expected_by_local_label: string; // "12:00 MESZ" — fuer die Anzeige
  /**
   * Früheste Tageszeit, zu der in den letzten sieben Tagen eine Liste kam,
   * mit Zeitzonen-Kürzel ("08:30 MESZ"). `null` = in sieben Tagen keine.
   * Gemessen, nicht konfiguriert — siehe Backend-Schema.
   */
  first_list_local_label: string | null;
  today_received: boolean;
  imports: OccupancyImportLogRow[]; // letzte 30, neueste zuerst
}

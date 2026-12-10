-- 10.12.2026 -- Ventil offen, obwohl das Zimmer waermer ist als sein Soll.
--
-- NUR LESEN. Die erste Zeile stellt die Sitzung auf read-only; ein
-- UPDATE, INSERT oder DELETE in dieser Datei wuerde von Postgres
-- abgewiesen, nicht ausgefuehrt. Das ist keine Zusage, sondern eine
-- Sperre. Es geht **kein Funkbefehl** hinaus; psql kann das nicht.
--
-- Die Frage. Ein Vicki im Zielwert-Modus regelt gegen seinen **eigenen**
-- gemeldeten Sollwert. Ist der Istwert deutlich darueber, muss das
-- Ventil schliessen. Tut es das nicht, stimmt eine der Annahmen nicht:
-- entweder regelt das Geraet nicht selbst (Handmodus, siehe Block C),
-- oder der Motor erreicht die Zielstellung nicht.
--
-- Zweck, je Block:
--   A  HAUSWEIT: Geraete mit Ventil >= 90 % bei Ist > Geraete-Soll + 3 K
--      in mindestens der Haelfte ihrer Messwerte der letzten 7 Tage
--   B  dieselben Geraete im Tagesverlauf -- ein Dauerzustand sieht
--      anders aus als ein Nachheizen nach einem Sollwert-Sprung
--   C  Zimmer 103 Bad (70b3d52dd30347ca): Betriebsmodus und die
--      Motor-Rohwerte, soweit ueberhaupt vorhanden
--
-- Zum Betriebsmodus, vorweg und damit es nicht gesucht wird: er steht
-- in **keinem** Uplink. Die Hersteller-Doku
-- (``docs/vendor/mclimate-vicki/02-operational-modes.md``) nennt ihn als
-- Antwort auf einen ``0x18``-Downlink; die Periodic-Meldung traegt ihn
-- nicht, und der Codec kann ihn deshalb auch nicht dekodieren. Block C
-- holt das Naechstbeste: die Motor-Rohwerte aus ``raw_payload``.

SET default_transaction_read_only = on;
\pset pager off
\timing off

\echo
\echo ===== A  Hausweit: Ventil >= 90 Prozent bei Ist ueber Soll + 3 K =====
\echo

WITH messwerte AS (
    SELECT s.device_id,
           s.valve_position,
           s.temperature,
           s.setpoint
      FROM sensor_reading s
      JOIN device d ON d.id = s.device_id
     WHERE s.time >= now() - interval '7 days'
       AND d.retired_at IS NULL
       AND d.kind = 'thermostat'
       -- Nur-Messen-Geraete haben kein Ventil, das offen sein koennte.
       AND d.measure_only IS NOT TRUE
       AND s.valve_position IS NOT NULL
       AND s.temperature IS NOT NULL
       AND s.setpoint IS NOT NULL
), bewertet AS (
    SELECT device_id,
           count(*)                                        AS messwerte,
           count(*) FILTER (
             WHERE valve_position >= 90
               AND temperature > setpoint + 3.0
           )                                               AS auffaellig,
           round(avg(temperature), 1)                      AS ist_c,
           round(avg(setpoint), 1)                         AS geraete_soll_c,
           round(avg(valve_position), 0)                   AS ventil_pct
      FROM messwerte
     GROUP BY device_id
)
SELECT r.number                                            AS zimmer,
       coalesce(d.label, '(ohne Etikett)')                 AS etikett,
       coalesce(z.kind::text, '(ohne Zone)')               AS zone_art,
       coalesce(z.name, '-')                               AS zone,
       b.ist_c,
       b.geraete_soll_c,
       b.ventil_pct,
       b.auffaellig,
       b.messwerte,
       round(100.0 * b.auffaellig / b.messwerte, 1)        AS anteil_pct,
       d.firmware_version                                  AS firmware,
       d.dev_eui
  FROM bewertet b
  JOIN device d ON d.id = b.device_id
  LEFT JOIN heating_zone z ON z.id = d.heating_zone_id
  LEFT JOIN room r ON r.id = z.room_id
 WHERE b.messwerte >= 10
   AND b.auffaellig * 2 >= b.messwerte
 ORDER BY anteil_pct DESC, zimmer;

\echo
\echo ===== B  Dieselben Geraete im Tagesverlauf (7 Tage, 6-Stunden-Schritte) =====
\echo

WITH messwerte AS (
    SELECT s.device_id,
           s.time,
           s.valve_position,
           s.temperature,
           s.setpoint
      FROM sensor_reading s
      JOIN device d ON d.id = s.device_id
     WHERE s.time >= now() - interval '7 days'
       AND d.retired_at IS NULL
       AND d.kind = 'thermostat'
       AND d.measure_only IS NOT TRUE
       AND s.valve_position IS NOT NULL
       AND s.temperature IS NOT NULL
       AND s.setpoint IS NOT NULL
), auffaellige AS (
    SELECT device_id
      FROM messwerte
     GROUP BY device_id
    HAVING count(*) >= 10
       AND count(*) FILTER (
             WHERE valve_position >= 90 AND temperature > setpoint + 3.0
           ) * 2 >= count(*)
)
SELECT r.number                                              AS zimmer,
       coalesce(z.name, '-')                                 AS zone,
       date_trunc('hour', m.time AT TIME ZONE 'Europe/Vienna')
         - make_interval(hours => extract(hour FROM m.time AT TIME ZONE 'Europe/Vienna')::int % 6)
                                                             AS fenster_ort,
       count(*)                                              AS messwerte,
       round(avg(m.temperature), 1)                          AS ist_c,
       round(avg(m.setpoint), 1)                             AS geraete_soll_c,
       round(avg(m.valve_position), 0)                       AS ventil_pct,
       min(m.valve_position)                                 AS ventil_min,
       max(m.valve_position)                                 AS ventil_max
  FROM messwerte m
  JOIN auffaellige a ON a.device_id = m.device_id
  JOIN device d ON d.id = m.device_id
  LEFT JOIN heating_zone z ON z.id = d.heating_zone_id
  LEFT JOIN room r ON r.id = z.room_id
 GROUP BY 1, 2, 3
 ORDER BY 1, 2, 3;

\echo
\echo ===== C  Zimmer 103 Bad: Betriebsmodus und Motor-Rohwerte =====
\echo
\echo Betriebsmodus: in keinem Uplink enthalten -- nur ueber einen
\echo 0x18-Downlink lesbar, und der ist ein Funkbefehl. Hier steht
\echo deshalb, was die Rohmeldung hergibt.
\echo
\echo Rechnung aus dem Codec (infra/chirpstack/codecs/mclimate-vicki.js
\echo Zeilen 199-203): motor_range = (byte6 & 0x0f) << 8 | byte5,
\echo motor_position = (byte6 >> 4) << 8 | byte4. Ventil = (1 -
\echo position/range) * 100, geklemmt auf 0..100.
\echo

SELECT s.time AT TIME ZONE 'Europe/Vienna'                   AS zeit_ort,
       s.temperature                                         AS ist_c,
       s.setpoint                                            AS geraete_soll_c,
       s.valve_position                                      AS ventil_pct,
       s.calibration_failed                                  AS kalibrierung_fehler,
       s.broken_sensor                                       AS fuehler_defekt,
       s.child_lock                                          AS kindersicherung,
       s.open_window                                         AS fenster,
       -- Die Rohwerte. ``raw_payload`` ist base64; die Bytes stehen
       -- also sehr wohl in der Datenbank, nur nicht als eigene Spalte.
       ((get_byte(decode(s.raw_payload, 'base64'), 6) & 15) << 8)
         | get_byte(decode(s.raw_payload, 'base64'), 5)       AS motor_range,
       (((get_byte(decode(s.raw_payload, 'base64'), 6) >> 4) & 15) << 8)
         | get_byte(decode(s.raw_payload, 'base64'), 4)       AS motor_position,
       s.fcnt,
       d.firmware_version                                     AS firmware
  FROM sensor_reading s
  JOIN device d ON d.id = s.device_id
 WHERE lower(d.dev_eui) = '70b3d52dd30347ca'
   AND s.time >= now() - interval '7 days'
   AND s.raw_payload IS NOT NULL
   -- Nur die Periodic-Meldungen tragen die Motor-Bytes. Der Command-Code
   -- steht im ersten Byte; 0x01 und 0x81 sind die beiden Formen
   -- (``mclimate-vicki.js``, Cmd-Byte-Routing, Paragraph 5.21).
   AND get_byte(decode(s.raw_payload, 'base64'), 0) IN (1, 129)
 ORDER BY s.time DESC
 LIMIT 40;

-- Gegenabfrage: Ventil ZU, obwohl es kalt ist (11.12.2026)
--
-- NUR LESEN. Kein Funkbefehl, keine Aenderung.
--
-- Warum diese Abfrage. Der Befund vom 11.12.2026 nennt vier Geraete mit
-- dauerhaft OFFENEM Ventil bei zu warmem Raum. Das ist die eine Haelfte
-- des Handbetrieb-Verdachts: steht der Motor dort, wo er beim
-- Einschalten stand, dann gibt es zwangslaeufig auch die andere Haelfte
-- -- Geraete, deren Motor ZU stehen blieb, und die seither nicht heizen,
-- obwohl der Raum kalt ist. Die faellt niemandem auf, weil ein kaltes
-- Zimmer erst beim Gast auffaellt und nicht in einem Melder.
--
-- Dieselbe Ursache, das umgekehrte Bild, das groessere Risiko.
--
-- Zum Zeitfenster: nach dem Ausrollen von PR #469 (11.12.2026, 07:47)
-- aendern sich die Sollwerte wieder, weil die Engine erstmals seit dem
-- 28.11. sendet. Die Abfrage schaut trotzdem 7 Tage zurueck -- sie
-- zielt auf festgefahrene Motoren, und ein Motor, der sieben Tage
-- stillstand, ist unabhaengig davon auffaellig, welcher Sollwert in
-- dieser Zeit galt. Entscheidung des Betreibers.
--
-- Aufruf auf dem Server (eine Zeile, read-only):
--   git show origin/develop:docs/sql/2026-12-11-ventil-zu-trotz-kalt.sql \
--     | docker exec -i deploy-db-1 psql -U heizung -d heizung

SET default_transaction_read_only = on;
SET lock_timeout = '5s';
SET statement_timeout = '300s';

\echo ''
\echo '=== Block A: Ventil <= 5 % in >= 90 % der Messwerte UND Ist <= Soll - 2 K ==='
\echo '(7 Tage, nur steuerbare Thermostate. Das ist das Gegenstueck zum'
\echo ' Befund vom 11.12.: Motor zu stehengeblieben, Zimmer wird nicht warm.)'
\echo ''

WITH fenster AS (
    SELECT s.device_id,
           s.temperature,
           s.setpoint,
           s.valve_position,
           decode(s.raw_payload, 'base64') AS bytes
      FROM sensor_reading s
     WHERE s.time > now() - interval '7 days'
       AND s.temperature IS NOT NULL
       AND s.setpoint IS NOT NULL
       AND s.valve_position IS NOT NULL
), motor AS (
    -- Nur Mess-Frames 0x01/0x81 tragen die Motorbytes (Lesson 5.21).
    SELECT f.device_id,
           CASE WHEN length(f.bytes) >= 9 AND get_byte(f.bytes, 0) IN (1, 129)
                THEN ((get_byte(f.bytes, 6) >> 4) & 15) * 256 + get_byte(f.bytes, 4)
           END AS motor_position,
           CASE WHEN length(f.bytes) >= 9 AND get_byte(f.bytes, 0) IN (1, 129)
                THEN (get_byte(f.bytes, 6) & 15) * 256 + get_byte(f.bytes, 5)
           END AS motor_range
      FROM fenster f
), je_geraet AS (
    SELECT f.device_id,
           count(*)                                              AS messwerte,
           round(avg(f.temperature), 1)                          AS ist_mittel,
           round(avg(f.setpoint), 1)                             AS soll_mittel,
           round(avg(f.valve_position), 1)                       AS ventil_mittel,
           round(avg(f.setpoint - f.temperature), 1)             AS fehlt_mittel,
           count(*) FILTER (WHERE f.valve_position <= 5)          AS zu_frames,
           round(100.0 * count(*) FILTER (WHERE f.valve_position <= 5)
                 / count(*), 1)                                  AS zu_anteil_pct
      FROM fenster f
     GROUP BY f.device_id
    HAVING count(*) >= 20
)
SELECT rm.number                     AS zimmer,
       d.label                       AS etikett,
       hz.kind                       AS zone_art,
       coalesce(rm.orientation::text, '-') AS himmelsrichtung,
       d.firmware_version            AS firmware,
       g.messwerte,
       g.ist_mittel                  AS ist_o,
       g.soll_mittel                 AS soll_o,
       g.fehlt_mittel                AS fehlt_k,
       g.ventil_mittel               AS ventil_o,
       g.zu_anteil_pct               AS ventil_zu_pct,
       min(m.motor_position)         AS pos_min,
       max(m.motor_position)         AS pos_max,
       min(m.motor_range)            AS bereich_min,
       max(m.motor_range)            AS bereich_max
  FROM je_geraet g
  JOIN device d             ON d.id = g.device_id
  LEFT JOIN motor m         ON m.device_id = g.device_id
  LEFT JOIN heating_zone hz ON hz.id = d.heating_zone_id
  LEFT JOIN room rm         ON rm.id = hz.room_id
 WHERE d.retired_at IS NULL
   AND d.kind = 'thermostat'
   AND d.measure_only IS NOT TRUE
   AND d.heating_zone_id IS NOT NULL
   AND g.zu_anteil_pct >= 90.0
   AND g.fehlt_mittel >= 2.0
 GROUP BY rm.number, d.label, hz.kind, rm.orientation, d.firmware_version,
          g.messwerte, g.ist_mittel, g.soll_mittel, g.fehlt_mittel,
          g.ventil_mittel, g.zu_anteil_pct
 ORDER BY g.fehlt_mittel DESC, rm.number;

\echo ''
\echo '=== Block B: hausweit -- Motorstellung in 7 Tagen NIE geaendert ==='
\echo '(min = max, unabhaengig von der Temperatur. Das ist die eigentliche'
\echo ' Frage: ein Motor, der sich nie bewegt, regelt nicht -- egal in'
\echo ' welche Richtung er steht und wie warm es gerade ist.)'
\echo ''

WITH mess AS (
    SELECT s.device_id,
           ((get_byte(decode(s.raw_payload, 'base64'), 6) >> 4) & 15) * 256
             + get_byte(decode(s.raw_payload, 'base64'), 4) AS motor_position,
           (get_byte(decode(s.raw_payload, 'base64'), 6) & 15) * 256
             + get_byte(decode(s.raw_payload, 'base64'), 5)  AS motor_range,
           s.valve_position,
           s.temperature,
           s.setpoint
      FROM sensor_reading s
     WHERE s.time > now() - interval '7 days'
       AND s.raw_payload IS NOT NULL
       AND length(decode(s.raw_payload, 'base64')) >= 9
       AND get_byte(decode(s.raw_payload, 'base64'), 0) IN (1, 129)
), je_geraet AS (
    SELECT device_id,
           count(*)                   AS frames,
           min(motor_position)        AS pos_min,
           max(motor_position)        AS pos_max,
           min(motor_range)           AS bereich_min,
           max(motor_range)           AS bereich_max,
           round(avg(valve_position), 1) AS ventil_mittel,
           round(avg(temperature), 1)    AS ist_mittel,
           round(avg(setpoint), 1)       AS soll_mittel
      FROM mess
     GROUP BY device_id
    HAVING count(*) >= 20
)
SELECT rm.number                            AS zimmer,
       d.label                              AS etikett,
       hz.kind                              AS zone_art,
       coalesce(rm.orientation::text, '-')  AS himmelsrichtung,
       d.firmware_version                   AS firmware,
       g.frames,
       g.pos_min                            AS motor_position,
       g.bereich_min                        AS motor_range,
       g.bereich_max - g.bereich_min        AS bereich_spanne,
       g.ventil_mittel                      AS ventil_o,
       g.ist_mittel                         AS ist_o,
       g.soll_mittel                        AS soll_o,
       CASE WHEN g.pos_min = 0 THEN 'ganz offen'
            WHEN g.pos_min >= g.bereich_min THEN 'ganz zu'
            ELSE 'mittig festgefahren'
       END                                  AS stellung
  FROM je_geraet g
  JOIN device d             ON d.id = g.device_id
  LEFT JOIN heating_zone hz ON hz.id = d.heating_zone_id
  LEFT JOIN room rm         ON rm.id = hz.room_id
 WHERE d.retired_at IS NULL
   AND d.kind = 'thermostat'
   AND g.pos_min = g.pos_max            -- nie bewegt
 ORDER BY g.ventil_mittel DESC, rm.number, d.label;

\echo ''
\echo '=== Block C: Gegenprobe -- wie viele bewegen sich normal? ==='
\echo '(Ohne diese Zahl ist Block B nicht zu lesen: 60 unbewegte von 69'
\echo ' heisst etwas anderes als 4 von 69.)'
\echo ''

WITH mess AS (
    SELECT s.device_id,
           ((get_byte(decode(s.raw_payload, 'base64'), 6) >> 4) & 15) * 256
             + get_byte(decode(s.raw_payload, 'base64'), 4) AS motor_position
      FROM sensor_reading s
     WHERE s.time > now() - interval '7 days'
       AND s.raw_payload IS NOT NULL
       AND length(decode(s.raw_payload, 'base64')) >= 9
       AND get_byte(decode(s.raw_payload, 'base64'), 0) IN (1, 129)
), je_geraet AS (
    SELECT device_id, min(motor_position) AS p_min, max(motor_position) AS p_max
      FROM mess GROUP BY device_id HAVING count(*) >= 20
)
SELECT count(*)                                              AS geraete_mit_daten,
       count(*) FILTER (WHERE p_min = p_max)                 AS nie_bewegt,
       count(*) FILTER (WHERE p_max - p_min BETWEEN 1 AND 20) AS kaum_bewegt,
       count(*) FILTER (WHERE p_max - p_min > 20)            AS bewegt_sich
  FROM je_geraet g
  JOIN device d ON d.id = g.device_id
 WHERE d.retired_at IS NULL AND d.kind = 'thermostat';

\echo ''
\echo 'Ende. Nichts geaendert (default_transaction_read_only = on).'
\echo ''

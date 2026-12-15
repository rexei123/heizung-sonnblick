-- Die Antworten auf 0x18 auslesen (11.12.2026)
--
-- NUR LESEN. Kein Funkbefehl, keine Aenderung.
--
-- Vorgeschichte: Befund "Ventil dauerhaft offen" (vier Geraete melden
-- 100 % Ventiloeffnung bei Ist > Soll + 4..15 K). Verdacht: die Geraete
-- stehen im Handbetrieb (Werkseinstellung unter Firmware 3.5), in dem
-- der Server die Motorstellung vorgibt -- und dieses Repo hat sie nie
-- vorgegeben. Siehe docs/status/2026-12-11-ventil-dauerhaft-offen.md.
--
-- WIE DIE ANTWORT HIERHIN KOMMT, und warum das nicht selbstverstaendlich
-- ist. 0x18 ist ein Lesebefehl; die Vicki antwortet asynchron, indem sie
-- "18 XX" an einen ihrer naechsten Uplinks haengt (Class A, also wenn sie
-- selbst sendet -- Minuten bis zu einer Stunde). Der Subscriber legt
-- dafuer eine sensor_reading-Zeile an, die ausser raw_payload und fcnt
-- leer ist: 'operational_mode_reply' steht BEWUSST NICHT in
-- REPLY_REPORT_TYPES, denn genau dieser Insert ist der einzige Weg, auf
-- dem die Antwort in unsere Datenbank kommt. Es gibt keine Spalte fuer
-- den Betriebsmodus.
--
-- Das zweite Byte des Rohframes ist der Modus:
--   00 = Handbetrieb        -- der Server gibt die Motorstellung vor
--   01 = Zielwert           -- das Geraet regelt selbst  <-- gewollt
--   02 = Zielwert mit externem Fuehler
--
-- Aufruf auf dem Server (eine Zeile, read-only):
--   git show origin/develop:docs/sql/2026-12-11-betriebsmodus-antworten.sql \
--     | docker exec -i deploy-db-1 psql -U heizung -d heizung

SET default_transaction_read_only = on;
SET lock_timeout = '5s';
SET statement_timeout = '120s';

\echo ''
\echo '=== Block A: die Antworten auf 0x18, je Geraet die jueungste ==='
\echo '(leer = noch keine Antwort eingetroffen; Class A braucht Zeit)'
\echo ''

WITH roh AS (
    SELECT s.device_id,
           s.time,
           decode(s.raw_payload, 'base64') AS bytes
      FROM sensor_reading s
     WHERE s.time > now() - interval '48 hours'
       AND s.raw_payload IS NOT NULL
), antwort AS (
    SELECT DISTINCT ON (r.device_id)
           r.device_id,
           r.time,
           get_byte(r.bytes, 1) AS modus
      FROM roh r
     WHERE length(r.bytes) >= 2
       AND get_byte(r.bytes, 0) = 24          -- 0x18
     ORDER BY r.device_id, r.time DESC
)
SELECT rm.number                                   AS zimmer,
       d.label                                     AS etikett,
       d.dev_eui,
       d.firmware_version                          AS firmware,
       a.modus,
       CASE a.modus
            WHEN 0 THEN 'Handbetrieb (Server gibt Motorstellung) -- FALSCH'
            WHEN 1 THEN 'Zielwert (Geraet regelt selbst) -- richtig'
            WHEN 2 THEN 'Zielwert mit externem Fuehler'
            ELSE 'undokumentiert'
       END                                         AS bedeutung,
       to_char(a.time AT TIME ZONE 'Europe/Vienna', 'DD.MM. HH24:MI:SS') AS antwort_um
  FROM antwort a
  JOIN device d       ON d.id = a.device_id
  LEFT JOIN heating_zone hz ON hz.id = d.heating_zone_id
  LEFT JOIN room rm         ON rm.id = hz.room_id
 ORDER BY a.modus, rm.number, d.label;

\echo ''
\echo '=== Block B: wer noch nicht geantwortet hat ==='
\echo '(steuerbare Thermostate ohne 0x18-Antwort in den letzten 48 h,'
\echo ' mit dem Zeitpunkt ihres letzten Uplinks ueberhaupt)'
\echo ''

WITH roh AS (
    SELECT s.device_id, s.time, decode(s.raw_payload, 'base64') AS bytes
      FROM sensor_reading s
     WHERE s.time > now() - interval '48 hours'
       AND s.raw_payload IS NOT NULL
), hat_geantwortet AS (
    SELECT DISTINCT device_id
      FROM roh
     WHERE length(bytes) >= 2 AND get_byte(bytes, 0) = 24
)
SELECT rm.number    AS zimmer,
       d.label      AS etikett,
       d.dev_eui,
       d.firmware_version AS firmware,
       d.health_state,
       to_char(d.last_seen_at AT TIME ZONE 'Europe/Vienna',
               'DD.MM. HH24:MI') AS zuletzt_gehoert
  FROM device d
  LEFT JOIN heating_zone hz ON hz.id = d.heating_zone_id
  LEFT JOIN room rm         ON rm.id = hz.room_id
 WHERE d.retired_at IS NULL
   AND d.kind = 'thermostat'
   AND d.measure_only IS NOT TRUE
   AND d.heating_zone_id IS NOT NULL
   AND d.id NOT IN (SELECT device_id FROM hat_geantwortet)
 ORDER BY d.last_seen_at NULLS FIRST, rm.number, d.label;

\echo ''
\echo '=== Block C: Wirkung -- hat sich das Ventil nach dem Eingriff bewegt? ==='
\echo '(Motorstellung je Geraet und Stunde, nur Mess-Frames 0x01/0x81.'
\echo ' Vor dem Eingriff min = max; danach muss sich max - min oeffnen.)'
\echo ''

WITH roh AS (
    SELECT s.device_id,
           s.time,
           decode(s.raw_payload, 'base64') AS bytes
      FROM sensor_reading s
     WHERE s.time > now() - interval '24 hours'
       AND s.raw_payload IS NOT NULL
), mess AS (
    SELECT r.device_id,
           date_trunc('hour', r.time AT TIME ZONE 'Europe/Vienna') AS stunde,
           ((get_byte(r.bytes, 6) >> 4) & 15) * 256 + get_byte(r.bytes, 4) AS motor_position,
           (get_byte(r.bytes, 6) & 15) * 256 + get_byte(r.bytes, 5)        AS motor_range
      FROM roh r
     WHERE length(r.bytes) >= 9
       AND get_byte(r.bytes, 0) IN (1, 129)
)
SELECT rm.number AS zimmer,
       d.label   AS etikett,
       to_char(m.stunde, 'DD.MM. HH24') || ' Uhr' AS stunde,
       count(*)              AS frames,
       min(m.motor_position) AS pos_min,
       max(m.motor_position) AS pos_max,
       max(m.motor_position) - min(m.motor_position) AS bewegung,
       min(m.motor_range)    AS bereich_min,
       max(m.motor_range)    AS bereich_max
  FROM mess m
  JOIN device d       ON d.id = m.device_id
  LEFT JOIN heating_zone hz ON hz.id = d.heating_zone_id
  LEFT JOIN room rm         ON rm.id = hz.room_id
 WHERE (rm.number, d.label) IN (
           ('215', '065'), ('306', '080'), ('404', '098'), ('103', '015')
       )
 GROUP BY rm.number, d.label, m.stunde
 ORDER BY rm.number, d.label, m.stunde;

\echo ''
\echo 'Ende. Nichts geaendert (default_transaction_read_only = on).'
\echo ''

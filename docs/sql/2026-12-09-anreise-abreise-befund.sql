-- 09.12.2026 -- Befund-Abfrage zu Punkt 10 des Sammelauftrags.
--
-- NUR LESEN. Die erste Zeile stellt die Sitzung auf read-only; ein
-- UPDATE, INSERT oder DELETE in dieser Datei wuerde von Postgres
-- abgewiesen, nicht ausgefuehrt. Das ist keine Zusage, sondern eine
-- Sperre.
--
-- Zweck, je Block:
--   0  die eingestellten Zeiten und die wirksame Vorheizzeit
--   1  Belegungen der Zimmer 104/103/310, mit der Luecke davor
--   2  Uebersteuerungen derselben Zimmer, mit Blick auf die Abreise
--   3  Stundenbild: Ist, Soll am Geraet, Ventil
--   4  je Anreise: ab wann das Zimmer warm war, getrennt nach Vorgast
--   5  Zimmer 104: die zweite Ursache sichtbar machen
--
-- Gelesen wird mit den Augen der Regeln: Geraete mit kind='thermostat'
-- und ohne retired_at, Stundeneimer wie in ``datenlage``, Toleranz 0,5 K
-- wie ``komfort_toleranz_k``. Alle Zeiten in Ortszeit.
--
-- Aufruf siehe docs/status/2026-12-09-anreise-abreise-untersuchung.md.

SET default_transaction_read_only = on;
\pset pager off
\timing off

\echo
\echo ===== 0  Zeiten, Zeitzone, wirksame Vorheizzeit =====
SELECT timezone,
       default_checkin_time  AS anreise_uhrzeit,
       default_checkout_time AS abreise_uhrzeit
  FROM global_config;

WITH z AS (
    SELECT id, number, room_type_id
      FROM room
     WHERE number IN ('104', '103', '310')
)
SELECT z.number,
       (SELECT rc.preheat_minutes_before_checkin
          FROM rule_config rc
         WHERE rc.preheat_minutes_before_checkin IS NOT NULL
           AND (  (rc.scope = 'room'      AND rc.room_id = z.id)
               OR (rc.scope = 'room_type' AND rc.room_type_id = z.room_type_id)
               OR  rc.scope = 'global')
         ORDER BY CASE rc.scope WHEN 'room' THEN 1 WHEN 'room_type' THEN 2 ELSE 3 END,
                  rc.id
         LIMIT 1) AS vorheiz_min_wirksam,
       (SELECT rc.scope
          FROM rule_config rc
         WHERE rc.preheat_minutes_before_checkin IS NOT NULL
           AND (  (rc.scope = 'room'      AND rc.room_id = z.id)
               OR (rc.scope = 'room_type' AND rc.room_type_id = z.room_type_id)
               OR  rc.scope = 'global')
         ORDER BY CASE rc.scope WHEN 'room' THEN 1 WHEN 'room_type' THEN 2 ELSE 3 END,
                  rc.id
         LIMIT 1) AS gilt_ab_ebene,
       (SELECT count(*)
          FROM rule_config rc
         WHERE rc.preheat_minutes_before_checkin IS NOT NULL
           AND (  (rc.scope = 'room'      AND rc.room_id = z.id)
               OR (rc.scope = 'room_type' AND rc.room_type_id = z.room_type_id)
               OR  rc.scope = 'global')) AS eintraege_in_der_kette
  FROM z
 ORDER BY z.number;

\echo
\echo ===== 1  Belegungen, letzte 7 Tage, mit der Luecke davor =====
WITH zone AS (SELECT coalesce(max(timezone), 'Europe/Vienna') AS tz FROM global_config)
SELECT r.number,
       o.id,
       o.check_in  AT TIME ZONE (SELECT tz FROM zone) AS anreise_ort,
       o.check_out AT TIME ZONE (SELECT tz FROM zone) AS abreise_ort,
       round(extract(epoch FROM (o.check_out - o.check_in)) / 3600.0, 1) AS dauer_h,
       round(extract(epoch FROM (o.check_in - (
           SELECT max(p.check_out) FROM occupancy p
            WHERE p.room_id = o.room_id AND p.is_active AND p.cancelled_at IS NULL
              AND p.check_out <= o.check_in))) / 3600.0, 1) AS frei_h_davor,
       o.is_active,
       o.source
  FROM occupancy o
  JOIN room r ON r.id = o.room_id
 WHERE r.number IN ('104', '103', '310')
   AND o.check_out > now() - interval '7 days'
 ORDER BY r.number, o.check_in;

\echo
\echo ===== 2  Uebersteuerungen, letzte 7 Tage, mit Blick auf die Abreise =====
WITH zone AS (SELECT coalesce(max(timezone), 'Europe/Vienna') AS tz FROM global_config)
SELECT r.number,
       m.id,
       m.source,
       m.setpoint,
       m.created_at AT TIME ZONE (SELECT tz FROM zone) AS angelegt_ort,
       m.expires_at AT TIME ZONE (SELECT tz FROM zone) AS laeuft_ab_ort,
       m.revoked_at AT TIME ZONE (SELECT tz FROM zone) AS widerrufen_ort,
       m.revoked_reason,
       -- Die Frage aus 10a in einer Spalte: lag zwischen dem Anlegen und
       -- dem Ablauf eine Abreise, und stand die Uebersteuerung da noch?
       (SELECT max(o.check_out) AT TIME ZONE (SELECT tz FROM zone)
          FROM occupancy o
         WHERE o.room_id = m.room_id AND o.is_active AND o.cancelled_at IS NULL
           AND o.check_out >  m.created_at
           AND o.check_out <= coalesce(m.revoked_at, m.expires_at)) AS abreise_dazwischen_ort,
       round(extract(epoch FROM (coalesce(m.revoked_at, m.expires_at) - (
           SELECT max(o.check_out) FROM occupancy o
            WHERE o.room_id = m.room_id AND o.is_active AND o.cancelled_at IS NULL
              AND o.check_out >  m.created_at
              AND o.check_out <= coalesce(m.revoked_at, m.expires_at)))) / 3600.0, 1)
           AS stunden_nach_der_abreise
  FROM manual_override m
  JOIN room r ON r.id = m.room_id
 WHERE r.number IN ('104', '103', '310')
   AND m.created_at > now() - interval '8 days'
 ORDER BY r.number, m.created_at;

\echo
\echo ===== 3  Stundenbild: Ist, Soll am Geraet, Ventil =====
WITH zone AS (SELECT coalesce(max(timezone), 'Europe/Vienna') AS tz FROM global_config)
SELECT r.number,
       time_bucket('1 hour', s.time) AT TIME ZONE (SELECT tz FROM zone) AS stunde_ort,
       round(avg(s.temperature)::numeric, 1)    AS ist,
       round(avg(s.setpoint)::numeric, 1)       AS soll_geraet,
       round(avg(s.valve_position)::numeric)    AS ventil_pct,
       count(*)                                 AS messwerte,
       count(*) FILTER (WHERE EXISTS (
           SELECT 1 FROM occupancy o
            WHERE o.room_id = r.id AND o.is_active AND o.cancelled_at IS NULL
              AND s.time >= o.check_in AND s.time < o.check_out)) AS davon_belegt
  FROM sensor_reading s
  JOIN device d        ON d.id  = s.device_id AND d.kind = 'thermostat' AND d.retired_at IS NULL
  JOIN heating_zone hz ON hz.id = d.heating_zone_id
  JOIN room r          ON r.id  = hz.room_id
 WHERE r.number IN ('104', '103', '310')
   AND s.time > now() - interval '7 days'
 GROUP BY r.id, r.number, 2
 ORDER BY r.number, 2;

\echo
\echo ===== 4  Je Anreise: ab wann warm, getrennt nach Vorgast =====
-- Nachgebaut ist die Kette aus ``zu_frueh_vorgeheizt._vorlauf_h``:
-- rueckwaerts von der Anreise, Abbruch bei der ersten Stunde, in der das
-- Ist mehr als 0,5 K unter dem Soll lag -- oder in der nichts gemeldet
-- wurde. Zwoelf Stunden ist das Suchfenster der Regel; eine 12 in der
-- Spalte ``warm_seit_h`` heisst deshalb "mindestens 12", nicht "genau".
WITH zone AS (SELECT coalesce(max(timezone), 'Europe/Vienna') AS tz FROM global_config),
z AS (
    SELECT id, number FROM room WHERE number IN ('104', '103', '310')
),
ank AS (
    SELECT z.id AS room_id, z.number, o.id AS occ_id, o.check_in,
           (SELECT max(p.check_out) FROM occupancy p
             WHERE p.room_id = z.id AND p.is_active AND p.cancelled_at IS NULL
               AND p.check_out <= o.check_in) AS vorab
      FROM occupancy o
      JOIN z ON z.id = o.room_id
     WHERE o.is_active AND o.cancelled_at IS NULL
       AND o.check_in > now() - interval '7 days'
       AND o.check_in <= now()
),
std AS (
    SELECT hz.room_id,
           time_bucket('1 hour', s.time) AS stunde,
           round(avg(s.temperature)::numeric, 1) AS ist,
           round(avg(s.setpoint)::numeric, 1)    AS soll
      FROM sensor_reading s
      JOIN device d        ON d.id  = s.device_id AND d.kind = 'thermostat' AND d.retired_at IS NULL
      JOIN heating_zone hz ON hz.id = d.heating_zone_id
     WHERE s.time > now() - interval '9 days'
       AND hz.room_id IN (SELECT id FROM z)
     GROUP BY 1, 2
),
reihe AS (
    SELECT a.occ_id, a.number, a.check_in, a.vorab, s.stunde, s.ist, s.soll,
           row_number() OVER (PARTITION BY a.occ_id ORDER BY s.stunde DESC) AS rn,
           first_value(s.stunde) OVER (PARTITION BY a.occ_id ORDER BY s.stunde DESC) AS letzte
      FROM ank a
      JOIN std s ON s.room_id = a.room_id
                AND s.stunde >= a.check_in - interval '12 hours'
                AND s.stunde <  a.check_in
),
bewertet AS (
    SELECT reihe.*,
           (stunde = letzte - ((rn - 1) || ' hours')::interval)
             AND ist IS NOT NULL AND soll IS NOT NULL
             AND (ist - soll) >= -0.5 AS zaehlt
      FROM reihe
),
kette AS (
    SELECT occ_id, number, check_in, vorab, max(letzte) AS letzte,
           coalesce(min(rn) FILTER (WHERE NOT zaehlt) - 1, max(rn)) AS warm_seit_h
      FROM bewertet
     GROUP BY occ_id, number, check_in, vorab
)
SELECT number,
       occ_id,
       check_in AT TIME ZONE (SELECT tz FROM zone) AS anreise_ort,
       warm_seit_h,
       CASE WHEN warm_seit_h > 0
            THEN (letzte - ((warm_seit_h - 1) || ' hours')::interval)
                 AT TIME ZONE (SELECT tz FROM zone) END AS warm_ab_ort,
       vorab AT TIME ZONE (SELECT tz FROM zone) AS vorgast_abreise_ort,
       round(extract(epoch FROM (check_in - vorab)) / 3600.0, 1) AS frei_h_davor,
       CASE
         WHEN vorab IS NULL THEN 'kein Vorgast bekannt'
         WHEN (vorab AT TIME ZONE (SELECT tz FROM zone))::date
            = (check_in AT TIME ZONE (SELECT tz FROM zone))::date
              THEN 'Vorgast bis zum selben Tag'
         WHEN check_in - vorab < interval '12 hours' THEN 'Vorgast im Suchfenster'
         ELSE 'Zimmer davor frei'
       END AS lage
  FROM kette
 ORDER BY number, check_in;

\echo
\echo ===== 5a  Zimmer 104: was die Engine wollte, was das Geraet fuhr =====
-- Die Uebersteuerung aus 10a laeuft nach 24 Stunden ab. Steht das Ventil
-- 100 Stunden offen, erklaert sie allenfalls den Anfang. Diese drei
-- Bloecke trennen die drei moeglichen Fortsetzungen:
--   * die Engine wollte selbst einen warmen Wert  -> Spalte engine_soll
--   * sie wollte abssenken, sendete aber nicht     -> Spalte hysterese
--   * sie sendete, das Geraet uebernahm nicht      -> Block 5b
WITH zone AS (SELECT coalesce(max(timezone), 'Europe/Vienna') AS tz FROM global_config),
r104 AS (SELECT id FROM room WHERE number = '104'),
spur AS (
    SELECT time_bucket('1 hour', e.time) AS stunde, e.setpoint_out, e.reason, e.details
      FROM event_log e
     WHERE e.room_id = (SELECT id FROM r104)
       AND e.layer = 'hard_clamp'
       AND e.time > now() - interval '7 days'
),
posten AS (
    SELECT s.stunde, x->>'status' AS status
      FROM spur s
      CROSS JOIN LATERAL jsonb_array_elements(
          coalesce(s.details->'downlink_per_device', '[]'::jsonb)) AS x
)
SELECT s.stunde AT TIME ZONE (SELECT tz FROM zone) AS stunde_ort,
       round(avg(s.setpoint_out)::numeric, 1) AS engine_soll,
       count(*) AS auswertungen,
       mode() WITHIN GROUP (ORDER BY s.reason) AS haeufigster_grund,
       (SELECT count(*) FROM posten p WHERE p.stunde = s.stunde AND p.status = 'sent')               AS gesendet,
       (SELECT count(*) FROM posten p WHERE p.stunde = s.stunde AND p.status = 'skipped_hysteresis') AS hysterese,
       (SELECT count(*) FROM posten p WHERE p.stunde = s.stunde AND p.status = 'failed')             AS fehlgeschlagen
  FROM spur s
 GROUP BY s.stunde
 ORDER BY s.stunde;

\echo
\echo ===== 5b  Zimmer 104: gesendete Befehle und ihre Bestaetigung =====
WITH zone AS (SELECT coalesce(max(timezone), 'Europe/Vienna') AS tz FROM global_config)
SELECT cc.issued_at AT TIME ZONE (SELECT tz FROM zone) AS befohlen_ort,
       d.dev_eui,
       cc.target_setpoint,
       cc.reason,
       cc.sent_to_gateway_at  AT TIME ZONE (SELECT tz FROM zone) AS raus_ort,
       cc.acknowledged_at     AT TIME ZONE (SELECT tz FROM zone) AS bestaetigt_ort
  FROM control_command cc
  JOIN device d        ON d.id  = cc.device_id
  JOIN heating_zone hz ON hz.id = d.heating_zone_id
  JOIN room r          ON r.id  = hz.room_id
 WHERE r.number = '104'
   AND cc.issued_at > now() - interval '7 days'
 ORDER BY cc.issued_at;

\echo
\echo ===== 5c  Zimmer 104: die wirksamen Sollwerte fuer ein freies Zimmer =====
-- Wenn ``t_vacant`` selbst warm eingestellt ist, braucht es keine
-- Uebersteuerung, damit ein freies Zimmer heizt. Dieselbe Kette wie
-- Block 0: Zimmer schlaegt Raumtyp schlaegt Haus.
WITH z AS (
    SELECT r.id, r.number, r.room_type_id, rt.default_t_occupied, rt.default_t_vacant
      FROM room r LEFT JOIN room_type rt ON rt.id = r.room_type_id
     WHERE r.number = '104'
)
SELECT z.number,
       feld.name AS einstellung,
       (SELECT CASE feld.name
                 WHEN 't_vacant'          THEN rc.t_vacant::text
                 WHEN 't_occupied'        THEN rc.t_occupied::text
                 WHEN 't_long_vacant'     THEN rc.t_long_vacant::text
                 WHEN 'long_vacant_hours' THEN rc.long_vacant_hours::text
                 WHEN 'guest_override_max' THEN rc.guest_override_max::text
               END
          FROM rule_config rc
         WHERE (  (rc.scope = 'room'      AND rc.room_id = z.id)
               OR (rc.scope = 'room_type' AND rc.room_type_id = z.room_type_id)
               OR  rc.scope = 'global')
           AND CASE feld.name
                 WHEN 't_vacant'           THEN rc.t_vacant
                 WHEN 't_occupied'         THEN rc.t_occupied
                 WHEN 't_long_vacant'      THEN rc.t_long_vacant
                 WHEN 'long_vacant_hours'  THEN rc.long_vacant_hours::numeric
                 WHEN 'guest_override_max' THEN rc.guest_override_max
               END IS NOT NULL
         ORDER BY CASE rc.scope WHEN 'room' THEN 1 WHEN 'room_type' THEN 2 ELSE 3 END, rc.id
         LIMIT 1) AS wirksam,
       CASE feld.name
         WHEN 't_vacant'   THEN z.default_t_vacant::text
         WHEN 't_occupied' THEN z.default_t_occupied::text
       END AS rueckfall_raumtyp
  FROM z
  CROSS JOIN (VALUES ('t_occupied'), ('t_vacant'), ('t_long_vacant'),
                     ('long_vacant_hours'), ('guest_override_max')) AS feld(name)
 ORDER BY feld.name;

\echo
\echo ===== fertig. Nichts geschrieben. =====

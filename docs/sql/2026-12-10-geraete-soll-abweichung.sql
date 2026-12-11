-- 10.12.2026 -- Geraete, die dem Engine-Soll nicht folgen.
--
-- NUR LESEN. Die erste Zeile stellt die Sitzung auf read-only; ein
-- UPDATE, INSERT oder DELETE in dieser Datei wuerde von Postgres
-- abgewiesen, nicht ausgefuehrt. Das ist keine Zusage, sondern eine
-- Sperre.
--
-- Zweck, je Block:
--   1  Zimmer 104: der Trace an den beiden Zeitpunkten, die der
--      Betreiber genannt hat -- woertlich, nicht gezaehlt
--   2  die Geraete der drei Zimmer: Zustand, Rolle, Zone
--   3  HAUSWEIT: jedes Thermostat, dessen gemeldeter Sollwert mehr als
--      1,0 K vom Engine-Soll abweicht, laenger als 30 min, ohne
--      laufende Uebersteuerung
--
-- Warum Block 1 woertlich gelesen wird: ``downlink_per_device`` kennt
-- genau vier Zustaende -- ``sent``, ``skipped_hysteresis``, ``failed``
-- und ``entprellt`` (``tasks/engine_tasks.py`` Zeilen 1195, 1256, 1349,
-- 1374). Die Abfrage vom 09.12. hat die ersten drei gezaehlt und fuer
-- jede Stunde 0 gefunden. Damit bleiben genau zwei Moeglichkeiten, und
-- sie sehen in einer Zaehlung gleich aus:
--
--   a) die Liste ist **leer** -- die Zone hatte kein ansteuerbares
--      Geraet (``_get_zone_devices``, Zeile 465: nur ``health_state =
--      'healthy'``, nicht ``measure_only``, kein Relais). Dann steht in
--      ``downlink_zone_status`` der Grund: ``no_healthy_active_devices``
--      oder ``relais_zone_ohne_sollwertgeraet``.
--   b) jeder Eintrag heisst **entprellt** -- der Sollwert-Puffer aus
--      Sprint 25 (27.11.2026) haelt ihn zurueck. Dann steht dort
--      ``all_hysteresis_skipped`` mit ``count_skipped > 0``.
--
-- Beides ist eine andere Ursache und ein anderer Fix. Deshalb wird hier
-- nicht gezaehlt, sondern der Trace ausgedruckt.

SET default_transaction_read_only = on;
\pset pager off
\timing off

\echo
\echo ===== 0  Hausweit: wie viele Geraete darf die Engine ueberhaupt ansteuern =====
-- ``_get_zone_devices`` (engine_tasks.py:465) laesst genau die durch:
-- ``health_state = 'healthy'``, nicht ``measure_only``, kein Relais, nicht
-- ausgemustert, und mit einer Zone. Alles andere bekommt **nie** einen
-- Sollwert -- ohne Eintrag im Trace und ohne Meldung.
SELECT d.kind                              AS geraete_art,
       d.health_state,
       d.measure_only,
       d.heating_zone_id IS NULL           AS ohne_zone,
       count(*)                            AS anzahl
  FROM device d
 WHERE d.retired_at IS NULL
 GROUP BY 1, 2, 3, 4
 ORDER BY 1, 2, 3, 4;

\echo
\echo ===== 1  Zimmer 104: der Trace am 05.12. 20:00 und 08.12. 11:00 =====
WITH zone AS (SELECT coalesce(max(timezone), 'Europe/Vienna') AS tz FROM global_config),
r104 AS (SELECT id FROM room WHERE number = '104'),
fenster AS (
    SELECT (timestamp '2026-12-05 20:00' AT TIME ZONE (SELECT tz FROM zone)) AS von,
           (timestamp '2026-12-05 20:04' AT TIME ZONE (SELECT tz FROM zone)) AS bis
    UNION ALL
    SELECT (timestamp '2026-12-08 11:00' AT TIME ZONE (SELECT tz FROM zone)),
           (timestamp '2026-12-08 11:04' AT TIME ZONE (SELECT tz FROM zone))
)
SELECT e.time AT TIME ZONE (SELECT tz FROM zone) AS zeit_ort,
       e.setpoint_in,
       e.setpoint_out,
       e.reason,
       e.details->>'detail' AS detail,
       jsonb_pretty(coalesce(e.details->'downlink_per_device', 'null'::jsonb)) AS je_geraet,
       jsonb_pretty(coalesce(e.details->'downlink_zone_status', 'null'::jsonb)) AS je_zone
  FROM event_log e
  JOIN fenster f ON e.time >= f.von AND e.time <= f.bis
 WHERE e.room_id = (SELECT id FROM r104)
   AND e.layer = 'hard_clamp'
 ORDER BY e.time;

\echo
\echo ===== 2  Die Geraete der drei Zimmer: Zustand, Rolle, Zone =====
WITH zone AS (SELECT coalesce(max(timezone), 'Europe/Vienna') AS tz FROM global_config)
SELECT r.number,
       hz.id   AS zone_id,
       hz.kind AS zone_art,
       d.id    AS device_id,
       d.dev_eui,
       d.label AS etikett,
       d.kind  AS geraete_art,
       d.health_state,
       d.measure_only,
       d.retired_at IS NOT NULL AS ausgemustert,
       d.firmware_version,
       d.last_seen_at            AT TIME ZONE (SELECT tz FROM zone) AS zuletzt_gesehen_ort,
       d.abgleich_erschoepft_seit AT TIME ZONE (SELECT tz FROM zone) AS abgleich_erschoepft_seit_ort
  FROM device d
  JOIN heating_zone hz ON hz.id = d.heating_zone_id
  JOIN room r          ON r.id  = hz.room_id
 WHERE r.number IN ('104', '103', '310')
 ORDER BY r.number, d.id;

\echo
\echo ===== 3  HAUSWEIT: Geraet-Soll weicht > 1,0 K vom Engine-Soll ab =====
-- Gelesen wird mit den Augen des Dispatch:
--   Geraet-Soll  = letzter gemeldeter ``sensor_reading.setpoint``
--   Engine-Soll  = Sollwert **dieser Zone** aus dem juengsten
--                  ``hard_clamp``-Eintrag des Zimmers; fehlt der
--                  Zonen-Posten, ersatzweise ``setpoint_out`` des Zimmers
--   seit wann    = letzter Zeitpunkt, an dem das Geraet einen **anderen**
--                  Sollwert gemeldet hat (14-Tage-Fenster)
-- Ohne laufende Uebersteuerung: weder zimmerweit noch fuer die Zone.
WITH zone AS (SELECT coalesce(max(timezone), 'Europe/Vienna') AS tz FROM global_config),
letzte AS (
    SELECT DISTINCT ON (s.device_id)
           s.device_id, s.setpoint AS geraet_soll, s.time AS gemeldet_um
      FROM sensor_reading s
     WHERE s.time > now() - interval '3 days'
       AND s.setpoint IS NOT NULL
     ORDER BY s.device_id, s.time DESC
),
eng AS (
    SELECT DISTINCT ON (e.room_id)
           e.room_id, e.setpoint_out, e.time AS gerechnet_um, e.details
      FROM event_log e
     WHERE e.layer = 'hard_clamp'
       AND e.time > now() - interval '1 day'
     ORDER BY e.room_id, e.time DESC
)
SELECT r.number                                   AS zimmer,
       d.label                                    AS etikett,
       d.dev_eui,
       l.geraet_soll,
       coalesce(zs.zone_soll, eng.setpoint_out)   AS engine_soll,
       round((l.geraet_soll - coalesce(zs.zone_soll, eng.setpoint_out))::numeric, 1) AS abweichung_k,
       p.letzte_aenderung AT TIME ZONE (SELECT tz FROM zone) AS geraet_soll_seit_ort,
       round(extract(epoch FROM (now() - p.letzte_aenderung)) / 3600.0, 1) AS seit_stunden,
       cc.zuletzt_gesendet_ort,
       cc.zuletzt_gesendet_wert,
       d.health_state,
       d.measure_only,
       d.abgleich_erschoepft_seit IS NOT NULL AS abgleich_erschoepft
  FROM letzte l
  JOIN device d        ON d.id  = l.device_id
                      AND d.kind = 'thermostat'
                      AND d.retired_at IS NULL
                      -- Nachtrag 10.12.2026 (Punkt 7 des Auftrags): nur
                      -- messende Geraete bekommen bewusst keinen Sollwert.
                      -- Sie standen in der ersten Fassung mit in der Liste
                      -- und waren zwei der gemeldeten Zeilen -- eine
                      -- Abweichung, die niemand beheben kann, in einer
                      -- Liste, die zum Handeln auffordert.
                      AND d.measure_only IS NOT TRUE
  JOIN heating_zone hz ON hz.id = d.heating_zone_id
  JOIN room r          ON r.id  = hz.room_id
  JOIN eng             ON eng.room_id = r.id
  LEFT JOIN LATERAL (
      SELECT (x->>'setpoint_c')::numeric AS zone_soll
        FROM jsonb_array_elements(coalesce(eng.details->'downlink_zone_status', '[]'::jsonb)) AS x
       WHERE (x->>'zone_id')::int = hz.id
       LIMIT 1
  ) zs ON true
  LEFT JOIN LATERAL (
      SELECT max(s2.time) AS letzte_aenderung
        FROM sensor_reading s2
       WHERE s2.device_id = d.id
         AND s2.setpoint IS NOT NULL
         AND s2.setpoint <> l.geraet_soll
         AND s2.time > now() - interval '14 days'
  ) p ON true
  LEFT JOIN LATERAL (
      SELECT c.sent_to_gateway_at AT TIME ZONE (SELECT tz FROM zone) AS zuletzt_gesendet_ort,
             c.target_setpoint AS zuletzt_gesendet_wert
        FROM control_command c
       WHERE c.device_id = d.id AND c.sent_to_gateway_at IS NOT NULL
       ORDER BY c.sent_to_gateway_at DESC
       LIMIT 1
  ) cc ON true
 WHERE abs(l.geraet_soll - coalesce(zs.zone_soll, eng.setpoint_out)) > 1.0
   AND (p.letzte_aenderung IS NULL OR p.letzte_aenderung < now() - interval '30 minutes')
   AND NOT EXISTS (
       SELECT 1 FROM manual_override m
        WHERE m.room_id = r.id
          AND m.revoked_at IS NULL
          AND m.expires_at > now()
          AND (m.heating_zone_id IS NULL OR m.heating_zone_id = hz.id))
 ORDER BY abs(l.geraet_soll - coalesce(zs.zone_soll, eng.setpoint_out)) DESC, r.number;

\echo
\echo ===== 3b  Dieselbe Menge, nur die Zahl =====
WITH letzte AS (
    SELECT DISTINCT ON (s.device_id)
           s.device_id, s.setpoint AS geraet_soll
      FROM sensor_reading s
     WHERE s.time > now() - interval '3 days'
       AND s.setpoint IS NOT NULL
     ORDER BY s.device_id, s.time DESC
),
eng AS (
    SELECT DISTINCT ON (e.room_id)
           e.room_id, e.setpoint_out, e.details
      FROM event_log e
     WHERE e.layer = 'hard_clamp'
       AND e.time > now() - interval '1 day'
     ORDER BY e.room_id, e.time DESC
)
SELECT count(*) AS geraete_ohne_abgleich,
       count(DISTINCT r.id) AS zimmer
  FROM letzte l
  JOIN device d        ON d.id  = l.device_id
                      AND d.kind = 'thermostat'
                      AND d.retired_at IS NULL
                      -- Nachtrag 10.12.2026 (Punkt 7 des Auftrags): nur
                      -- messende Geraete bekommen bewusst keinen Sollwert.
                      -- Sie standen in der ersten Fassung mit in der Liste
                      -- und waren zwei der gemeldeten Zeilen -- eine
                      -- Abweichung, die niemand beheben kann, in einer
                      -- Liste, die zum Handeln auffordert.
                      AND d.measure_only IS NOT TRUE
  JOIN heating_zone hz ON hz.id = d.heating_zone_id
  JOIN room r          ON r.id  = hz.room_id
  JOIN eng             ON eng.room_id = r.id
  LEFT JOIN LATERAL (
      SELECT (x->>'setpoint_c')::numeric AS zone_soll
        FROM jsonb_array_elements(coalesce(eng.details->'downlink_zone_status', '[]'::jsonb)) AS x
       WHERE (x->>'zone_id')::int = hz.id
       LIMIT 1
  ) zs ON true
  LEFT JOIN LATERAL (
      SELECT max(s2.time) AS letzte_aenderung
        FROM sensor_reading s2
       WHERE s2.device_id = d.id
         AND s2.setpoint IS NOT NULL
         AND s2.setpoint <> l.geraet_soll
         AND s2.time > now() - interval '14 days'
  ) p ON true
 WHERE abs(l.geraet_soll - coalesce(zs.zone_soll, eng.setpoint_out)) > 1.0
   AND (p.letzte_aenderung IS NULL OR p.letzte_aenderung < now() - interval '30 minutes')
   AND NOT EXISTS (
       SELECT 1 FROM manual_override m
        WHERE m.room_id = r.id
          AND m.revoked_at IS NULL
          AND m.expires_at > now()
          AND (m.heating_zone_id IS NULL OR m.heating_zone_id = hz.id));

\echo
\echo ===== 4  Zimmer 103: warum steht das Ventil offen, obwohl es zu warm ist =====
-- Der Nebenbefund. In Betriebsart ``01`` (Automatik, Vorgabe ab f.w. 3.5)
-- regelt der Vicki selbst gegen seinen Sollwert: Ist ueber Soll heisst
-- Ventil zu. Steht es trotzdem offen, kommen drei Ursachen in Frage, und
-- zwei davon stehen in den Messwerten:
--   * ``calibration_failed`` -- der Motor hat den Ventilsitz nie gefunden.
--     Dann ist auch die Prozentzahl bedeutungslos: sie wird aus
--     ``motorPosition`` und ``motorRange`` gerechnet (Codec Zeile 219),
--     und ein falscher ``motorRange`` macht daraus eine Zufallszahl.
--   * ``broken_sensor`` -- der Temperaturfuehler meldet Unsinn.
--   * Betriebsart ``00`` (Handsteuerung, Vorgabe bis f.w. 3.4): der Server
--     muesste die Motorstellung selbst vorgeben, und er tut es nicht.
--     **Diese Groesse steht in keinem Uplink.** Sie ist nur ueber ein
--     ``0x18`` abzufragen -- ein Funkbefehl, und der braucht Freigabe.
WITH zone AS (SELECT coalesce(max(timezone), 'Europe/Vienna') AS tz FROM global_config)
SELECT time_bucket('6 hours', s.time) AT TIME ZONE (SELECT tz FROM zone) AS fenster_ort,
       d.dev_eui,
       d.firmware_version,
       round(avg(s.temperature)::numeric, 1)    AS ist,
       round(avg(s.setpoint)::numeric, 1)       AS geraet_soll,
       round(avg(s.valve_position)::numeric)    AS ventil_pct,
       bool_or(s.calibration_failed)            AS kalibrierung_fehlgeschlagen,
       bool_or(s.broken_sensor)                 AS fuehler_defekt,
       bool_or(s.child_lock)                    AS kindersicherung,
       bool_or(s.open_window)                   AS fenster_erkannt,
       count(*)                                 AS messwerte
  FROM sensor_reading s
  JOIN device d        ON d.id  = s.device_id AND d.kind = 'thermostat'
  JOIN heating_zone hz ON hz.id = d.heating_zone_id
  JOIN room r          ON r.id  = hz.room_id
 WHERE r.number = '103'
   AND s.time > now() - interval '7 days'
 GROUP BY 1, d.dev_eui, d.firmware_version
 ORDER BY 1;

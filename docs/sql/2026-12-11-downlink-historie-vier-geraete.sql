-- 11.12.2026 -- Befehlshistorie der vier Geraete mit dauerhaft offenem Ventil.
--
-- NUR LESEN. Die erste Anweisung stellt die Sitzung auf read-only; ein
-- UPDATE, INSERT oder DELETE in dieser Datei wuerde von Postgres
-- abgewiesen, nicht ausgefuehrt. Es geht **kein Funkbefehl** hinaus;
-- psql kann das nicht.
--
-- WAS DIESE DATEI NICHT LIEFERN KANN, UND WARUM NICHT:
--
-- Der Auftrag fragt nach "jeder control_command bzw. ChirpStack-Downlink
-- mit Zeit, Quelle, Befehls-Byte und Payload in Hex". Das Befehls-Byte und
-- die Payload stehen in **keiner** Tabelle dieser Datenbank.
--
--   * ``control_command`` hat genau diese Spalten: id, issued_at,
--     device_id, target_setpoint, reason, rule_context,
--     sent_to_gateway_at, acknowledged_at. Ein Sollwert in Grad, kein
--     Byte. Geschrieben wird die Zeile an genau einer Stelle
--     (``tasks/engine_tasks.py``), und nur fuer Sollwerte.
--   * Die Payload entsteht erst in
--     ``services/downlink_adapter.send_setpoint`` und geht per MQTT an
--     ChirpStack. Sie wird nirgends abgelegt.
--   * Die Downlink-Historie fuehrt ChirpStack in seiner **eigenen**
--     Datenbank (Dienst ``chirpstack-postgres``), nicht in dieser.
--
-- Die Frage nach 0D / 2D / 31 / 4E / 4F ist deshalb **am Code zu
-- beantworten, nicht an der Datenbank** -- und die Antwort steht im
-- Bericht: das Repo kann diese Bytes nicht senden. Der einzige Ort, der
-- auf ``command/down`` publiziert, ist ``downlink_adapter``, und seine
-- vollstaendige Befehlsliste ist 0x51 (Sollwert), 0x04 (Firmware),
-- 0x45/0x46 (Fenstererkennung), 0x08/0x15 (Temperaturgrenzen) und
-- 0x07/0x14 (Kindersicherung). Kein Modus, keine Motorstellung, keine
-- Ventiloeffnung, keine Rekalibrierung.
--
-- Was diese Datei liefert, ist deshalb das, was wirklich da ist:
--   A  jeder Sollwert-Befehl der vier Geraete seit Inbetriebnahme, mit
--      Zeit, Quelle, Quittung und dem Byte, das er erzeugt hat
--   B  wie viele Befehle je Quelle, je Geraet -- die Frage "war ueberhaupt
--      jemand von Hand dran" in einer Zeile
--   C  die Motor-Rohwerte der vier Geraete aus ``raw_payload``, erste und
--      letzte Meldung je Geraet und Tag: bewegt sich der Motor jemals?
--   D  Firmware und Inbetriebnahme der vier Geraete -- die Hersteller-Doku
--      nennt Handmodus (00) als **Werkseinstellung bis Firmware 3.4**
--
-- Die vier Geraete sind die aus dem Befund vom 11.12.2026:
--   215/065 Kinderzimmer, 306/080 Kinderzimmer, 404/098 Schlafzimmer,
--   103/015 Bad. Die Auswahl erfolgt ueber Zimmernummer und Etikett,
--   damit kein DevEUI von Hand getippt werden muss.

SET default_transaction_read_only = on;
\pset pager off

\echo ''
\echo '=== A: jeder Sollwert-Befehl der vier Geraete, aelteste zuerst ==='
\echo ''

WITH ziel AS (
    SELECT d.id, d.dev_eui, r.number AS zimmer, d.label AS etikett,
           hz.name AS zone, d.firmware_version, d.created_at AS angelegt
    FROM device d
    JOIN heating_zone hz ON hz.id = d.heating_zone_id
    JOIN room r ON r.id = hz.room_id
    WHERE (r.number, d.label) IN (
        ('215', '065'), ('306', '080'), ('404', '098'), ('103', '015')
    )
)
SELECT z.zimmer,
       z.etikett,
       z.zone,
       cc.issued_at AT TIME ZONE 'Europe/Vienna' AS befehl_ortszeit,
       cc.target_setpoint AS soll_c,
       cc.reason AS quelle,
       -- Das Byte, das aus diesem Sollwert geworden ist. Nachgerechnet
       -- nach ``downlink_adapter._build_setpoint_payload``: 0x51 und
       -- der Sollwert mal zehn als 16 Bit, hoeherwertiges Byte zuerst.
       -- Nicht gespeichert, sondern aus dem gespeicherten Grad-Wert
       -- hergeleitet -- die Rechnung steht im Code und ist seit Sprint
       -- 9.2 unveraendert.
       '51'
         || lpad(to_hex((round(cc.target_setpoint * 10)::int >> 8) & 255), 2, '0')
         || lpad(to_hex(round(cc.target_setpoint * 10)::int & 255), 2, '0') AS payload_hex,
       CASE WHEN cc.sent_to_gateway_at IS NULL THEN 'nie an das Gateway'
            ELSE 'an das Gateway' END AS gateway,
       CASE WHEN cc.acknowledged_at IS NULL THEN 'ohne Quittung'
            ELSE 'quittiert' END AS quittung,
       cc.rule_context
FROM ziel z
JOIN control_command cc ON cc.device_id = z.id
ORDER BY z.zimmer, z.etikett, cc.issued_at;

\echo ''
\echo '=== B: Befehle je Geraet und Quelle -- war jemand von Hand dran? ==='
\echo ''

WITH ziel AS (
    SELECT d.id, d.dev_eui, r.number AS zimmer, d.label AS etikett
    FROM device d
    JOIN heating_zone hz ON hz.id = d.heating_zone_id
    JOIN room r ON r.id = hz.room_id
    WHERE (r.number, d.label) IN (
        ('215', '065'), ('306', '080'), ('404', '098'), ('103', '015')
    )
)
SELECT z.zimmer,
       z.etikett,
       cc.reason AS quelle,
       count(*) AS befehle,
       min(cc.issued_at AT TIME ZONE 'Europe/Vienna') AS erster,
       max(cc.issued_at AT TIME ZONE 'Europe/Vienna') AS letzter,
       min(cc.target_setpoint) AS kleinster_soll_c,
       max(cc.target_setpoint) AS groesster_soll_c
FROM ziel z
LEFT JOIN control_command cc ON cc.device_id = z.id
GROUP BY z.zimmer, z.etikett, cc.reason
ORDER BY z.zimmer, z.etikett, cc.reason;

\echo ''
\echo '=== C: bewegt sich der Motor jemals? Rohwerte je Geraet und Tag ==='
\echo ''
\echo 'motor_range und motor_position aus raw_payload, nach dem Codec:'
\echo '  motor_range    = (Byte 6 & 0x0f) << 8 | Byte 5'
\echo '  motor_position = ((Byte 6 >> 4) & 0x0f) << 8 | Byte 4'
\echo 'Ventil = (1 - position/range) * 100. position = 0 heisst also:'
\echo 'ganz offen. Steht range konstant und position konstant auf 0,'
\echo 'hat der Motor in diesem Zeitraum nichts getan.'
\echo ''

WITH ziel AS (
    SELECT d.id, d.dev_eui, r.number AS zimmer, d.label AS etikett
    FROM device d
    JOIN heating_zone hz ON hz.id = d.heating_zone_id
    JOIN room r ON r.id = hz.room_id
    WHERE (r.number, d.label) IN (
        ('215', '065'), ('306', '080'), ('404', '098'), ('103', '015')
    )
), roh AS (
    SELECT z.zimmer, z.etikett,
           (sr.time AT TIME ZONE 'Europe/Vienna')::date AS tag,
           sr.temperature, sr.setpoint, sr.valve_position,
           sr.calibration_failed, sr.broken_sensor, sr.child_lock,
           get_byte(decode(sr.raw_payload, 'base64'), 0) AS cmd_byte,
           ((get_byte(decode(sr.raw_payload, 'base64'), 6) & 15) << 8)
             | get_byte(decode(sr.raw_payload, 'base64'), 5) AS motor_range,
           (((get_byte(decode(sr.raw_payload, 'base64'), 6) >> 4) & 15) << 8)
             | get_byte(decode(sr.raw_payload, 'base64'), 4) AS motor_position
    FROM ziel z
    JOIN sensor_reading sr ON sr.device_id = z.id
    WHERE sr.time >= now() - interval '14 days'
      AND sr.raw_payload IS NOT NULL
      AND octet_length(decode(sr.raw_payload, 'base64')) >= 7
      -- Nur periodische Meldungen: nur die tragen die Motor-Bytes an
      -- dieser Stelle (Paragraph 5.21, Routing ueber das Befehls-Byte).
      AND get_byte(decode(sr.raw_payload, 'base64'), 0) IN (1, 129)
)
SELECT zimmer, etikett, tag,
       count(*) AS meldungen,
       min(motor_range) AS range_min, max(motor_range) AS range_max,
       min(motor_position) AS pos_min, max(motor_position) AS pos_max,
       min(valve_position) AS ventil_min, max(valve_position) AS ventil_max,
       round(avg(temperature), 1) AS ist_mittel_c,
       min(setpoint) AS soll_min_c, max(setpoint) AS soll_max_c,
       bool_or(calibration_failed) AS kalibrierung_fehler,
       bool_or(broken_sensor) AS sensor_fehler,
       bool_or(child_lock) AS kindersicherung
FROM roh
GROUP BY zimmer, etikett, tag
ORDER BY zimmer, etikett, tag;

\echo ''
\echo '=== D: Firmware und Inbetriebnahme -- Handmodus ist Werk bis 3.4 ==='
\echo ''

SELECT r.number AS zimmer,
       d.label AS etikett,
       hz.name AS zone,
       d.dev_eui,
       d.firmware_version AS firmware,
       d.created_at AT TIME ZONE 'Europe/Vienna' AS angelegt,
       -- ``commissioned_at`` und ``mounted_confirmed_at`` statt eines
       -- Paarungsdatums: eine Spalte ``paired_at`` gibt es nicht
       -- (geprueft am 11.12.2026 gegen das Schema, Paragraph 5.62).
       d.commissioned_at AT TIME ZONE 'Europe/Vienna' AS in_betrieb,
       d.mounted_confirmed_at AT TIME ZONE 'Europe/Vienna' AS montage_bestaetigt,
       d.hardware_number AS hardware_nr,
       d.health_state,
       d.measure_only,
       d.retired_at,
       (SELECT min(sr.time) AT TIME ZONE 'Europe/Vienna'
          FROM sensor_reading sr WHERE sr.device_id = d.id) AS erste_meldung,
       (SELECT count(*) FROM control_command cc WHERE cc.device_id = d.id)
         AS befehle_gesamt
FROM device d
JOIN heating_zone hz ON hz.id = d.heating_zone_id
JOIN room r ON r.id = hz.room_id
WHERE (r.number, d.label) IN (
    ('215', '065'), ('306', '080'), ('404', '098'), ('103', '015')
)
ORDER BY r.number, d.label;

\echo ''
\echo '=== E: zum Vergleich -- Firmware aller Thermostate im Haus ==='
\echo ''
\echo 'Die Herstellerdoku nennt Handmodus (00) als Werkseinstellung bis'
\echo 'Firmware 3.4 und Zielwert-Modus (01) ab 3.5. Stehen die vier'
\echo 'auffaelligen Geraete auf einer anderen Firmware als die uebrigen,'
\echo 'ist das der Befund. Stehen sie auf derselben, ist es keiner --'
\echo 'dann ist die Firmware nicht die Erklaerung.'
\echo ''

SELECT coalesce(d.firmware_version, '(nicht gemeldet)') AS firmware,
       count(*) AS geraete,
       count(*) FILTER (
           WHERE (r.number, d.label) IN (
               ('215', '065'), ('306', '080'), ('404', '098'), ('103', '015')
           )
       ) AS davon_auffaellig,
       string_agg(r.number || '/' || d.label, ', ' ORDER BY r.number) AS zimmer
FROM device d
JOIN heating_zone hz ON hz.id = d.heating_zone_id
JOIN room r ON r.id = hz.room_id
WHERE d.kind = 'thermostat'
  AND d.retired_at IS NULL
GROUP BY d.firmware_version
ORDER BY geraete DESC;

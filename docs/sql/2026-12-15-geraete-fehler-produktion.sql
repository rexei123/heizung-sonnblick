-- Hardware-Befunde der Thermostate, dieselbe Logik wie
-- ``services/geraete_fehler.py``, als eine Abfrage gegen die Produktion.
--
-- NUR LESEN. Kein INSERT, kein UPDATE, kein Funkbefehl.
--
-- Anlass: Hauscheck vom 15.12.2026, 06:54. Zehn Geraete mit Schaden, die
-- Oberflaeche zeigte eines. Diese Abfrage ist die Gegenprobe zum Code:
-- sie muss dieselben Geraete finden, soweit sie nicht inzwischen
-- repariert sind.
--
-- **Warum es diese Abfrage ueberhaupt gibt.** Der Code urteilt in Python
-- auf Werten, die eine Aggregat-Abfrage liefert. Diese Datei dreht das
-- um: sie urteilt in SQL. Stimmen beide ueberein, ist nicht nur das
-- Ergebnis geprueft, sondern die Uebersetzung der Regel in zwei
-- unabhaengige Formen. Weichen sie ab, ist eine von beiden falsch -- und
-- das ist ein Befund, kein Schoenheitsfehler.
--
-- Die Schwellen stehen hier als Literale (24 h, 50 %, 2.0 K). Im Code
-- sind sie Konfiguration (``montage_fehlt_h``, ``motor_fenster_h``,
-- ``ventil_kalt_k``, ``valve_not_closing_delta_k``). Wer sie auf dem
-- Server verstellt hat, setzt hier dieselben Werte ein -- sonst
-- vergleicht er zwei verschiedene Regeln und nennt das eine Abweichung.
--
-- Aufruf:
--   docker exec -i deploy-db-1 psql -U heizung -d heizung \
--     -f - < docs/sql/2026-12-15-geraete-fehler-produktion.sql
-- oder, wenn die Datei nicht auf dem Server liegt, ihren Inhalt in
--   docker exec -it deploy-db-1 psql -U heizung -d heizung
-- einfuegen.

WITH jetzt AS (
    -- Der Zeitanker, als **eine** Zeile und bewusst ganz oben.
    --
    -- Im Betrieb ist das die Uhr des Servers. Der Beleg-Test
    -- ``test_sql_und_python_urteilen_gleich`` ersetzt genau diese Zeile
    -- durch einen festen Zeitpunkt -- sonst haengt er am Kalender und
    -- wird ueber Nacht rot, ohne dass jemand etwas geaendert hat
    -- (Paragraph 5.59). Wer hier etwas umformuliert, bricht den Test:
    -- das ist Absicht, denn dann vergleicht er nicht mehr diese Datei.
    SELECT now() AS jetzt
),
grenzen AS (
    SELECT
        24::int           AS montage_fehlt_h,
        24::int           AS motor_fenster_h,
        50::int           AS leerlauf_min_pct,
        2.0::numeric      AS ventil_kalt_k,
        2.0::numeric      AS ventil_warm_k,
        6::int            AS min_messungen
),
fenster AS (
    -- Das Fenster ist das groessere der beiden (``fenster_h`` im Code).
    SELECT j.jetzt - make_interval(hours => GREATEST(g.montage_fehlt_h, g.motor_fenster_h))
               AS seit,
           j.jetzt,
           g.*
    FROM grenzen g CROSS JOIN jetzt j
),
geprueft AS (
    -- ``wird_geprueft``: nur montierte Regel-Thermostate einer Zone.
    -- Nur messen, Reserve-Pool (keine Zone) und Relais bleiben draussen.
    SELECT d.id, d.label, d.dev_eui, hz.name AS zone, r.number AS zimmer
    FROM device d
    JOIN heating_zone hz ON hz.id = d.heating_zone_id
    JOIN room r          ON r.id = hz.room_id
    WHERE d.retired_at IS NULL
      AND d.kind = 'thermostat'
      AND d.measure_only IS NOT TRUE
),
lage AS (
    -- Genau die Werte, die ``_sammle`` holt. ``motor_range IS NOT NULL``
    -- ist der Messmeldungs-Filter: Befehlsantworten tragen keine
    -- Motorwerte, und Zeilen von vor Migration 0048 auch nicht.
    SELECT
        g.id,
        g.label,
        g.zimmer,
        g.zone,
        count(*)                                                       AS messungen,
        bool_or(sr.attached_backplate IS NOT NULL)                     AS meldet_rueckplatte,
        max(sr.time) FILTER (WHERE sr.attached_backplate IS TRUE)       AS letzte_mit_rueckplatte,
        count(*) FILTER (WHERE sr.low_motor_consumption IS TRUE)        AS leerlauf_meldungen,
        bool_and(sr.motor_range = 0)                                   AS range_immer_null,
        min(sr.motor_position)                                         AS position_min,
        max(sr.motor_position)                                         AS position_max,
        (array_agg(sr.motor_position ORDER BY sr.time DESC))[1]        AS position_zuletzt,
        (array_agg(sr.motor_range    ORDER BY sr.time DESC))[1]        AS range_zuletzt,
        avg(sr.temperature)                                            AS ist_mittel,
        avg(sr.setpoint)                                               AS soll_mittel
    FROM geprueft g
    JOIN sensor_reading sr ON sr.device_id = g.id
    CROSS JOIN fenster f
    WHERE sr.time >= f.seit
      AND sr.motor_range IS NOT NULL
    GROUP BY g.id, g.label, g.zimmer, g.zone
),
urteil AS (
    SELECT
        l.*,
        -- Regel 1. Fehlt das Feld ganz (alte Firmware), gibt es kein
        -- Urteil: keine Meldung ist keine Aussage (S5).
        l.meldet_rueckplatte
            AND (
                l.letzte_mit_rueckplatte IS NULL
                OR EXTRACT(EPOCH FROM (f.jetzt - l.letzte_mit_rueckplatte)) / 3600
                   > f.montage_fehlt_h
            )                                                      AS nicht_montiert,
        -- Regel 3.
        l.range_immer_null                                         AS nicht_eingemessen,
        -- Regel 2. ``round`` wie im Code, damit genau 50 % nicht zaehlt.
        round(100.0 * l.leerlauf_meldungen / l.messungen) > f.leerlauf_min_pct
                                                                   AS motor_laeuft_leer,
        -- Regeln 4 und 5 teilen sich drei Vorbedingungen.
        (
            l.position_min IS NOT NULL
            AND l.position_min = l.position_max
            AND l.range_zuletzt > 0
            AND l.ist_mittel IS NOT NULL
            AND l.soll_mittel IS NOT NULL
            AND l.position_min >= l.range_zuletzt
            AND l.ist_mittel < l.soll_mittel - f.ventil_kalt_k
        )                                                          AS ventil_oeffnet_nicht,
        (
            l.position_min IS NOT NULL
            AND l.position_min = l.position_max
            AND l.range_zuletzt > 0
            AND l.ist_mittel IS NOT NULL
            AND l.soll_mittel IS NOT NULL
            AND l.position_min = 0
            AND l.ist_mittel > l.soll_mittel + f.ventil_warm_k
        )                                                          AS ventil_schliesst_nicht,
        f.min_messungen
    FROM lage l
    CROSS JOIN fenster f
)
SELECT
    label                                   AS "Geraet",
    zimmer                                  AS "Zimmer",
    zone                                    AS "Zone",
    array_to_string(
        array_remove(ARRAY[
            CASE WHEN nicht_montiert         THEN 'nicht_montiert'         END,
            CASE WHEN nicht_eingemessen      THEN 'nicht_eingemessen'      END,
            CASE WHEN motor_laeuft_leer      THEN 'motor_laeuft_leer'      END,
            CASE WHEN ventil_oeffnet_nicht   THEN 'ventil_oeffnet_nicht'   END,
            CASE WHEN ventil_schliesst_nicht THEN 'ventil_schliesst_nicht' END
        ], NULL), ', ')                     AS "Fehler",
    messungen                               AS "Messungen",
    round(100.0 * leerlauf_meldungen / messungen)  AS "Leerlauf %",
    position_zuletzt                        AS "Stellung",
    range_zuletzt                           AS "Bereich",
    round(ist_mittel, 1)                    AS "Ist O",
    round(soll_mittel, 1)                   AS "Soll O",
    to_char(letzte_mit_rueckplatte, 'DD.MM. HH24:MI') AS "letzte mit Rueckplatte"
FROM urteil
WHERE messungen >= min_messungen
  AND (nicht_montiert OR nicht_eingemessen OR motor_laeuft_leer
       OR ventil_oeffnet_nicht OR ventil_schliesst_nicht)
ORDER BY zimmer, label;

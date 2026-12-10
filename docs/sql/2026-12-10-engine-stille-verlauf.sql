-- 10.12.2026 -- Hat die Engine ueberhaupt noch Befehle geschickt?
--
-- NUR LESEN. Die erste Zeile stellt die Sitzung auf read-only; ein
-- UPDATE, INSERT oder DELETE in dieser Datei wuerde von Postgres
-- abgewiesen, nicht ausgefuehrt. Das ist keine Zusage, sondern eine
-- Sperre.
--
-- Zweck: zwei Zeitreihen vom 20.11.2026 bis heute, Tag fuer Tag.
--
--   A  gesendete Sollwert-Befehle je Tag, getrennt nach Quelle:
--      Engine gegen Mensch. Die Trennung laeuft ueber
--      ``control_command.reason``: ``manual`` und ``manual_event``
--      sind Menschen, alles andere ist die Engine. Dieselbe Trennung
--      benutzt der neue Waechter (``services/engine_waechter``), damit
--      Abfrage und Melder nicht auseinanderlaufen.
--   B  Anteil ``entprellt`` an allen Eintraegen in
--      ``downlink_per_device`` je Tag. Das ist die Gegenprobe zu A:
--      wenn die Engine nicht gesendet hat, muss hier zu sehen sein,
--      **warum** sie nicht gesendet hat.
--
-- Was die Erwartung ist, wenn die Diagnose stimmt: in A faellt die
-- Engine-Spalte Ende November auf 0 und bleibt dort, waehrend die
-- Mensch-Spalte weiterlaeuft. In B steigt der Anteil ``entprellt`` im
-- selben Moment auf 100 Prozent. Der Tag, an dem beides kippt, ist der
-- Tag, an dem #441 ausgerollt wurde.

SET default_transaction_read_only = on;
\pset pager off
\timing off

\echo
\echo ===== A  Gesendete Sollwert-Befehle je Tag, Engine gegen Mensch =====
\echo

SELECT (c.issued_at AT TIME ZONE 'Europe/Vienna')::date       AS tag,
       count(*)                                               AS befehle_gesamt,
       count(*) FILTER (
         WHERE c.reason NOT IN ('manual', 'manual_event')
       )                                                      AS von_der_engine,
       count(*) FILTER (
         WHERE c.reason IN ('manual', 'manual_event')
       )                                                      AS von_hand,
       -- Quittiert heisst: das Geraet hat den Wert gemeldet
       -- (``acknowledged_at``, siehe ``models/control_command``). Ein
       -- Befehl ohne Quittung ist hinausgegangen und nicht angekommen
       -- -- eine andere Lage als "nicht gesendet".
       count(*) FILTER (WHERE c.acknowledged_at IS NOT NULL)   AS davon_quittiert,
       count(DISTINCT c.device_id)                             AS geraete
  FROM control_command c
 WHERE c.sent_to_gateway_at IS NOT NULL
   AND c.issued_at >= timestamptz '2026-11-20 00:00+01'
 GROUP BY 1
 ORDER BY 1;

\echo
\echo ===== B  Anteil "entprellt" an allen downlink_per_device-Eintraegen je Tag =====
\echo

WITH eintraege AS (
    SELECT (e.time AT TIME ZONE 'Europe/Vienna')::date AS tag,
           x->>'status'                                AS status
      FROM event_log e
      CROSS JOIN LATERAL jsonb_array_elements(
             coalesce(e.details->'downlink_per_device', '[]'::jsonb)
           ) AS x
     WHERE e.layer = 'hard_clamp'
       AND e.time >= timestamptz '2026-11-20 00:00+01'
)
SELECT tag,
       count(*)                                              AS eintraege,
       count(*) FILTER (WHERE status = 'sent')               AS gesendet,
       count(*) FILTER (WHERE status = 'entprellt')          AS entprellt,
       count(*) FILTER (WHERE status = 'skipped_hysteresis') AS hysterese,
       count(*) FILTER (WHERE status = 'failed')             AS fehlgeschlagen,
       round(
         100.0 * count(*) FILTER (WHERE status = 'entprellt') / nullif(count(*), 0),
         1
       )                                                     AS anteil_entprellt_pct
  FROM eintraege
 GROUP BY 1
 ORDER BY 1;

\echo
\echo ===== C  Ausrolldatum von #441: was der Server tatsaechlich hat =====
\echo
\echo (Diese Frage beantwortet nicht die Datenbank, sondern das Repo auf
\echo  dem Server. Der Befehl dazu steht in der Begleitmeldung und laeuft
\echo  ausserhalb von psql -- er liest nur, er holt nichts.)

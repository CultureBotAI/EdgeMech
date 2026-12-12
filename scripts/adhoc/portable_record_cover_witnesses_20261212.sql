-- Bind a solved supplemental DOI cover to physical release witnesses, 2026-12-12.
-- EdgeMech citation coverage. Inputs are the caller's edges, works, case_records,
-- required and remainder (after_census mode), solver_graph, solution, requested_keys,
-- record_witnesses, and bridge. Output is one dated record witness per requested key.
-- Derive required and remainder across the full source roster before filtering requests.
-- The caller authenticates the frozen work-to-record pairs, membership rows, eligible
-- physical witnesses and solver evidence. This export checks that the residual
-- pair multiset and the solver's per-key choice apply to those supplied inputs.
-- Record IDs break ties between required records. The earliest reviewed ordinal
-- wins between reached records. Outside records carry the frozen record witness.

CREATE TEMP VIEW residual_pairs AS
SELECT doi, record_id FROM remainder WHERE mode = 'after_census';

SELECT CASE WHEN
    NOT EXISTS (
        SELECT 1 FROM edges e ANTI JOIN record_witnesses n
        ON n.bacdive_id = e.record_id AND n.record_index = e.raw_record_index
    ) AND
    NOT EXISTS (SELECT bacdive_id FROM record_witnesses GROUP BY bacdive_id HAVING count(*) <> 1) AND
    NOT EXISTS (SELECT 1 FROM case_records WHERE bacdive_id IS NULL OR ordinal IS NULL
                OR occurrence_id IS NULL OR row_sha256 IS NULL)
    THEN 'verified' ELSE error('Missing or ambiguous record identity') END AS record_inputs;

SELECT CASE WHEN
    NOT EXISTS (FROM residual_pairs EXCEPT ALL FROM solver_graph) AND
    NOT EXISTS (FROM solver_graph EXCEPT ALL FROM residual_pairs) AND
    NOT EXISTS (SELECT doi FROM residual_pairs EXCEPT SELECT doi FROM solution) AND
    NOT EXISTS (FROM solution EXCEPT FROM residual_pairs) AND
    NOT EXISTS (SELECT doi FROM solution GROUP BY doi HAVING count(*) <> 1)
    THEN 'verified' ELSE error('Residual graph or supplied selection differs') END AS residual_solution;

CREATE TEMP VIEW first_case AS
SELECT bacdive_id, ordinal, occurrence_id, row_sha256 FROM case_records
QUALIFY row_number() OVER (PARTITION BY bacdive_id ORDER BY ordinal) = 1;

CREATE TEMP TABLE selected_cover AS
SELECT e.doi, e.record_id AS bacdive_id, e.raw_record_index, e.source_roles,
       w.bacdive_records, CASE WHEN c.ordinal IS NOT NULL THEN 'in_census'
          WHEN r.record_id IS NOT NULL THEN 'required_record' ELSE 'supplemental_record' END AS route,
       coalesce(c.ordinal, n.release_ordinal) AS physical_ordinal,
       coalesce(c.occurrence_id, n.occurrence_id) AS occurrence_id,
       coalesce(c.row_sha256, n.row_sha256) AS row_sha256
FROM requested_keys q JOIN edges e USING (doi) JOIN works w USING (doi)
JOIN record_witnesses n ON n.bacdive_id = e.record_id AND n.record_index = e.raw_record_index
LEFT JOIN first_case c ON c.bacdive_id = e.record_id
LEFT JOIN required r ON r.mode = 'after_census' AND r.record_id = e.record_id
LEFT JOIN solution s ON s.doi = e.doi AND s.record_id = e.record_id
WHERE c.ordinal IS NOT NULL OR r.record_id IS NOT NULL OR s.record_id IS NOT NULL
QUALIFY row_number() OVER (
    PARTITION BY e.doi
    ORDER BY CASE WHEN c.ordinal IS NOT NULL THEN 1 WHEN r.record_id IS NOT NULL THEN 2 ELSE 3 END,
             c.ordinal NULLS LAST, e.record_id
) = 1;

SELECT CASE WHEN NOT EXISTS (
    SELECT 1 FROM solution s JOIN requested_keys q USING (doi)
    LEFT JOIN selected_cover c ON c.doi = s.doi
    WHERE c.route IS DISTINCT FROM 'supplemental_record' OR c.bacdive_id IS DISTINCT FROM s.record_id
) THEN 'verified' ELSE error('Exported solver witness differs from supplied selection') END AS exported_solution;

SELECT CASE WHEN
    NOT EXISTS (SELECT doi FROM requested_keys EXCEPT ALL SELECT doi FROM selected_cover) AND
    NOT EXISTS (SELECT doi FROM selected_cover EXCEPT ALL SELECT doi FROM requested_keys) AND
    NOT EXISTS (
        SELECT 1 FROM selected_cover s
        WHERE s.source_roles IS NULL OR s.source_roles = '' OR s.row_sha256 IS NULL OR
              length(s.row_sha256) <> 64 OR NOT EXISTS (
                  SELECT 1 FROM bridge b WHERE b.bacdive_id = s.bacdive_id
                    AND b.row_number = s.physical_ordinal AND b.occurrence_id = s.occurrence_id
              )
    )
    THEN 'verified' ELSE error('Missing selected key, role or physical witness') END AS physical_witnesses;

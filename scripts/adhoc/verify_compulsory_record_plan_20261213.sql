-- Check persisted all-original/record coverage outputs, EdgeMech, 2026-12-13.
-- Run in the output directory with DuckDB. Supply the census as view ledger
-- (ordinal, occurrence_id, row_sha256) and the sealed native record TSV as native.
-- Emit a single counts row. Rejects overlap, stale identities and inconsistent totals.
CREATE TEMP VIEW fields AS
SELECT * FROM read_csv_auto('compulsory.tsv.gz', delim='\t', header=true);
CREATE TEMP VIEW representatives AS
SELECT * FROM read_csv_auto('records.tsv', delim='\t', header=true);
CREATE TEMP VIEW needed AS
SELECT * FROM native WHERE route IN ('planned_field_record', 'additional_record_witness');
CREATE TEMP VIEW combined AS
SELECT ordinal, occurrence_id, row_sha256 FROM fields
UNION ALL
SELECT ordinal, occurrence_id, row_sha256 FROM representatives WHERE role='additional';
CREATE TEMP VIEW checks AS
SELECT
    (SELECT count(*) FROM fields) AS compulsory,
    (SELECT count(DISTINCT bacdive_id) FROM fields JOIN needed USING (bacdive_id)) AS reached,
    (SELECT count(*) FROM representatives WHERE role='additional') AS extras,
    (SELECT count(*) FROM needed) AS expected_records,
    (SELECT count(*) FROM combined) AS combined,
    (SELECT count(DISTINCT ordinal) FROM combined) AS distinct_ordinals,
    (SELECT count(DISTINCT occurrence_id) FROM combined) AS distinct_occurrences,
    (SELECT count(*) FROM combined JOIN ledger USING (ordinal)) AS census_ordinal_hits,
    (SELECT count(*) FROM combined JOIN ledger USING (occurrence_id)) AS census_occurrence_hits,
    (SELECT count(*) FROM representatives WHERE role='compulsory') AS compulsory_reps,
    (SELECT count(*) FROM representatives WHERE role IS NULL OR role NOT IN ('compulsory','additional')) AS bad_roles,
    (SELECT count(*) FROM representatives) AS records,
    (SELECT count(DISTINCT bacdive_id) FROM representatives) AS distinct_records,
    (SELECT count(*) FROM representatives ANTI JOIN needed USING (bacdive_id)) AS bad_records,
    (SELECT count(*) FROM representatives r ANTI JOIN fields f
     USING (ordinal, occurrence_id, row_sha256, bacdive_id) WHERE r.role='compulsory') AS bad_field_reps,
    (SELECT count(*) FROM representatives r ANTI JOIN needed n
     ON (r.ordinal,r.occurrence_id,r.row_sha256,r.bacdive_id)=
        (n.representative_ordinal,n.occurrence_id,n.row_sha256,n.bacdive_id)
     WHERE r.role='additional') AS bad_extra_reps;
SELECT c.*, CASE WHEN reached=compulsory_reps AND reached+extras=expected_records
    AND records=distinct_records AND records=expected_records
    AND combined=distinct_ordinals AND combined=distinct_occurrences
    AND combined=compulsory+extras AND census_ordinal_hits+census_occurrence_hits=0
    AND bad_roles+bad_records+bad_field_reps+bad_extra_reps=0
    AND c.compulsory=s.selected_compulsory_originals AND c.extras=s.extra_originals_for_unreached_records
    AND c.reached=s.missing_records_with_compulsory_witness AND c.combined=s.constructive_originals
    THEN 'verified' ELSE error('Persisted physical coverage plan fails readback') END AS result
FROM checks c, read_json_auto('summary.json') s;

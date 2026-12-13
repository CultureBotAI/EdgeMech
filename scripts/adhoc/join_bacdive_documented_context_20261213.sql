-- Project documented non-subclass originals onto the field/release DOI table.
-- EdgeMech coverage, 2026-12-13. All seven input paths and optional pilot_doi
-- are DuckDB variables. The final relation carries every input DOI column.
CREATE TEMP VIEW mixed AS
SELECT * FROM read_csv(getvariable('physical_census'), delim='\t', header=false, quote='',
    columns={'ordinal':'BIGINT','occurrence':'VARCHAR','sha':'VARCHAR','role':'VARCHAR',
             'predicate':'VARCHAR','source':'VARCHAR'});

CREATE TEMP MACRO cohort(path) AS TABLE
SELECT * FROM read_csv(path, delim='\t', header=false, quote='',
    columns={'ordinal':'BIGINT','occurrence':'VARCHAR','sha':'VARCHAR','role':'VARCHAR'});

CREATE TEMP TABLE public_cases AS SELECT * FROM cohort(getvariable('public_census'));
CREATE TEMP TABLE registered_cases AS SELECT * FROM cohort(getvariable('registered_census'));

SELECT CASE WHEN EXISTS (
    SELECT cohort_name FROM (
        SELECT 'mixed' AS cohort_name, ordinal, occurrence, sha FROM mixed
        UNION ALL SELECT 'public', ordinal, occurrence, sha FROM public_cases
        UNION ALL SELECT 'registered', ordinal, occurrence, sha FROM registered_cases
    ) c GROUP BY cohort_name
    HAVING count(*)!=count(DISTINCT ordinal) OR count(*)!=count(DISTINCT occurrence)
        OR count(*)!=count(sha)
) THEN error('Missing or repeated census identity') END;
SELECT CASE WHEN EXISTS (SELECT 1 FROM mixed WHERE predicate IS NULL)
       THEN error('Missing census predicate') END;

SELECT CASE WHEN EXISTS (
    SELECT ordinal, occurrence, sha FROM registered_cases
    EXCEPT SELECT ordinal, occurrence, sha FROM public_cases
) OR EXISTS (
    SELECT ordinal, occurrence, sha FROM public_cases
    EXCEPT SELECT ordinal, occurrence, sha FROM mixed
) THEN error('Census cohorts are not nested by physical identity') END;

CREATE TEMP TABLE evidence AS
SELECT * FROM read_csv_auto(getvariable('field_release'), delim='\t', header=true, quote='')
WHERE getvariable('pilot_doi') IS NULL OR doi=getvariable('pilot_doi');
SELECT CASE WHEN EXISTS (
    SELECT 1 FROM duckdb_columns() WHERE table_name='evidence' AND lower(column_name) IN (
        'context_mixed_documented','context_public_m5_documented','context_registered_m5_documented'
    )
) THEN error('Input contains reserved documented-context columns') END;
SELECT CASE WHEN getvariable('pilot_doi') IS NOT NULL AND NOT EXISTS (SELECT 1 FROM evidence)
       THEN error('Pilot DOI absent from the field/release table') END;

CREATE TEMP TABLE record_keys AS
SELECT DISTINCT doi, bacdive_id
FROM read_csv(getvariable('record_dois'), delim='\t', header=true, quote='',
              columns={'doi':'VARCHAR','bacdive_id':'BIGINT'})
WHERE getvariable('pilot_doi') IS NULL OR doi=getvariable('pilot_doi');

SELECT CASE WHEN EXISTS (
    SELECT doi FROM record_keys EXCEPT SELECT doi FROM evidence
) OR EXISTS (
    SELECT doi FROM evidence GROUP BY doi HAVING count(*)!=1
) THEN error('Unmatched or repeated DOI in the key roster') END;

CREATE TEMP TABLE record_sizes AS
SELECT bacdive_id, retained_count FROM read_csv_auto(getvariable('record_populations'),
                                                     delim='\t', header=true, quote='');
SELECT CASE WHEN EXISTS (
    SELECT bacdive_id FROM record_keys EXCEPT SELECT bacdive_id FROM record_sizes
) OR EXISTS (
    SELECT bacdive_id FROM record_sizes GROUP BY bacdive_id
    HAVING count(*)!=1 OR count(retained_count)!=1 OR min(retained_count)<0
) THEN error('Missing or repeated record population') END;
CREATE TEMP TABLE physical_totals AS
SELECT k.doi, countif(s.retained_count>0) AS records, sum(s.retained_count) AS originals
FROM record_keys k JOIN record_sizes s USING(bacdive_id) GROUP BY k.doi;
SELECT CASE WHEN EXISTS (
    SELECT e.doi FROM evidence e LEFT JOIN physical_totals t USING(doi)
    WHERE coalesce(e.context_records,0)!=coalesce(t.records,0)
       OR coalesce(e.context_originals,0)!=coalesce(t.originals,0)
) THEN error('DOI record or original population disagrees with the verified index') END;

CREATE TEMP VIEW bridge AS SELECT row_number, occurrence_id, bacdive_id
FROM read_parquet(getvariable('locator_bridge'));
SELECT CASE WHEN EXISTS (
    SELECT 1 FROM bridge b JOIN mixed m ON b.occurrence_id=m.occurrence
    WHERE b.row_number IS DISTINCT FROM m.ordinal
) THEN error('Bridge ordinal mismatch for enrolled occurrence') END;
CREATE TEMP TABLE bridge_cases AS
SELECT DISTINCT m.ordinal, m.occurrence, b.bacdive_id, m.predicate,
       p.ordinal IS NOT NULL AS public_m5, r.ordinal IS NOT NULL AS registered_m5
FROM mixed m
JOIN bridge b ON b.row_number=m.ordinal
LEFT JOIN public_cases p USING (ordinal, occurrence, sha)
LEFT JOIN registered_cases r USING (ordinal, occurrence, sha)
WHERE CASE WHEN b.occurrence_id IS DISTINCT FROM m.occurrence THEN error('Bridge occurrence mismatch')
           WHEN b.bacdive_id IS NULL OR b.bacdive_id<=0 THEN error('Missing or invalid BacDive record')
           ELSE true END;
SELECT CASE WHEN EXISTS (
    SELECT ordinal FROM bridge_cases GROUP BY ordinal HAVING count(DISTINCT bacdive_id)>1
) THEN error('One census original has multiple BacDive records') END;
SELECT CASE WHEN EXISTS (
    SELECT b.bacdive_id FROM bridge_cases b JOIN record_sizes s USING(bacdive_id)
    WHERE b.predicate!='biolink:subclass_of' AND b.bacdive_id IN (SELECT bacdive_id FROM record_keys)
    GROUP BY b.bacdive_id, s.retained_count HAVING count(DISTINCT b.ordinal)>s.retained_count
) THEN error('Documented originals exceed the retained population of a BacDive record') END;

CREATE TEMP TABLE contextual_pairs AS
SELECT DISTINCT k.doi, b.ordinal, b.occurrence, b.public_m5, b.registered_m5
FROM record_keys k JOIN bridge_cases b USING(bacdive_id)
WHERE b.predicate!='biolink:subclass_of';

CREATE TEMP TABLE coverage AS
WITH counts AS (
    SELECT doi, count(*) AS n, countif(public_m5) AS p, countif(registered_m5) AS r
    FROM contextual_pairs GROUP BY doi
)
SELECT e.*, coalesce(c.n,0) AS context_mixed_documented,
       coalesce(c.p,0) AS context_public_m5_documented,
       coalesce(c.r,0) AS context_registered_m5_documented
FROM evidence e LEFT JOIN counts c USING(doi);

SELECT CASE WHEN EXISTS (
    SELECT doi FROM coverage WHERE context_mixed_documented > coalesce(context_originals,0)
) THEN error('Documented contexts exceed the physical population') END;

-- Independently verify BacDive DOI-to-record cover arithmetic for EdgeMech, 2026-12-12.
-- Inputs are the corrected v10 tables, explicit-locator bridge, exact-773, and saved
-- pilot, witness table, two disjoint-key certificates, and summary in the verified packet.
-- From doi-and-scope-20261209, run the following with W set to this checkout.
-- (cd bacdive-work-occurrence-index-20261212/verified && shasum -a 256 -c HANDOFF.sha256)
-- (cd task169-census-282-20261212 && shasum -a 256 -c HANDOFF.sha256)
-- shasum -a 256 -c bacdive-work-occurrence-index-20261212/verified/SOURCES.sha256
-- duckdb -bail -csv :memory: < "$W/scripts/adhoc/verify_doi_record_cover_773_20261212.sql"
-- Output goes to stdout. Results count contextual DOI keys and records, before and after
-- crediting every indexed record explicitly linked to a census original. A greedy result
-- supplies an upper bound. Singleton records plus each mode's disjoint-key certificate
-- supply its lower bound.

CREATE TEMP VIEW key_rows AS
SELECT doi, bacdive_records, eligible_originals, first_outside_bacdive_id, first_outside_ordinal
FROM 'bacdive-work-occurrence-index-20261212/verified/works.tsv.gz';

CREATE TEMP VIEW record_rows AS
SELECT doi, bacdive_id::BIGINT AS record_id, eligible_originals, first_outside_ordinal, source_roles
FROM 'bacdive-work-occurrence-index-20261212/verified/work-records.tsv.gz';

CREATE TEMP VIEW census AS
SELECT ordinal, occurrence_id FROM read_csv(
    'task169-census-282-20261212/handoff/exact-773.tsv',
    header=false, delim='\t',
    columns={'ordinal': 'BIGINT', 'occurrence_id': 'VARCHAR', 'row_sha256': 'VARCHAR', 'role': 'VARCHAR'}
);
CREATE TEMP VIEW bridge AS SELECT * FROM 'bridge-full/locators.parquet';
CREATE TEMP VIEW reported_pilot AS SELECT * FROM 'citation-record-cover-773-20261212/verified/pilot.tsv';

-- Single named singleton control precedes either population calculation.
WITH pilot AS (
    SELECT k.doi, k.bacdive_records, k.eligible_originals AS from_key,
           r.eligible_originals AS from_record, r.record_id, b.row_number, b.occurrence_id,
           c.ordinal AS in_census, r.source_roles
    FROM key_rows k JOIN record_rows r USING (doi)
    LEFT JOIN bridge b ON b.row_number=k.first_outside_ordinal AND b.bacdive_id=k.first_outside_bacdive_id
    LEFT JOIN census c ON c.ordinal=b.row_number
    WHERE k.doi='10.1001/archinte.159.13.1437' AND r.first_outside_ordinal=k.first_outside_ordinal
)
SELECT CASE WHEN (SELECT count(*) FROM reported_pilot)=1 AND count(*)=1 AND count(*) FILTER (
    WHERE bacdive_records=1 AND record_id=14488 AND row_number=321927 AND in_census IS NULL
      AND from_key=10 AND from_record=10)=1 THEN 'verified' ELSE error('Singleton pilot mismatch') END AS pilot
FROM pilot p JOIN reported_pilot s ON p.doi=s.doi AND p.record_id=s.bacdive_id
    AND p.row_number=s.eligible_ordinal AND p.occurrence_id=s.occurrence_id
    AND s.record_status='required' AND p.source_roles=s.source_roles
    AND p.bacdive_records=s.distinct_native_records_for_key;

CREATE TEMP TABLE edges AS SELECT doi, record_id, first_outside_ordinal, source_roles FROM record_rows;
WITH distinct_counts AS (
    SELECT doi, count(*) AS rows_per_key, count(DISTINCT record_id) AS n FROM edges GROUP BY doi
)
SELECT CASE WHEN count(*)=85133 AND count(DISTINCT k.doi)=85133 AND count(*) FILTER (
    WHERE d.n IS DISTINCT FROM k.bacdive_records OR d.n<>d.rows_per_key)=0
    THEN 'verified' ELSE error('DOI identity, cardinality or declared record count mismatch') END AS work_tables
FROM distinct_counts d FULL JOIN key_rows k USING (doi);

-- Ordinal and occurrence ID must both agree, regardless of duplicate locator roles.
CREATE TEMP TABLE reached AS
SELECT DISTINCT c.ordinal, e.record_id
FROM census c JOIN bridge b ON c.ordinal=b.row_number AND c.occurrence_id=b.occurrence_id
JOIN (SELECT DISTINCT record_id FROM edges) e ON e.record_id=b.bacdive_id;
CREATE TEMP TABLE reached_keys AS
SELECT DISTINCT e.doi FROM edges e JOIN (SELECT DISTINCT record_id FROM reached) r USING (record_id);
SELECT (SELECT count(*) FROM census) AS cutoff, count(DISTINCT ordinal) AS originals_with_keys,
       count(DISTINCT record_id) AS records_with_keys, (SELECT count(*) FROM reached_keys) AS covered_keys
FROM reached;

CREATE TEMP TABLE target AS
SELECT 'all' AS mode, doi, record_id FROM edges
UNION ALL
SELECT 'after_census' AS mode, e.doi, e.record_id FROM edges e ANTI JOIN reached_keys k USING (doi);

CREATE TEMP TABLE singleton AS
SELECT mode, doi, min(record_id) AS record_id FROM target GROUP BY mode,doi HAVING count(*)=1;
CREATE TEMP TABLE required AS SELECT DISTINCT mode, record_id FROM singleton;
CREATE TEMP TABLE forced_coverage AS
SELECT DISTINCT t.mode,t.doi FROM target t JOIN required USING (mode,record_id);
CREATE TEMP TABLE remainder AS SELECT t.* FROM target t ANTI JOIN forced_coverage USING (mode,doi);
CREATE TEMP TABLE options AS
SELECT mode, record_id, list(doi ORDER BY doi) AS keys FROM remainder GROUP BY mode,record_id;

-- Re-evaluate every remaining record's gain after each pick; numeric ID breaks exact ties.
CREATE TEMP TABLE selections AS
WITH RECURSIVE greedy(mode,step,chosen,gain,left_keys) AS (
    SELECT mode, 0, NULL::BIGINT, 0::BIGINT, list(DISTINCT doi ORDER BY doi)
    FROM remainder GROUP BY mode
    UNION ALL
    SELECT mode, step+1, record_id, new_gain, list_filter(left_keys, k -> NOT list_contains(record_keys,k))
    FROM (
        SELECT g.mode,g.step,g.left_keys,o.record_id,o.keys AS record_keys,
               len(list_intersect(o.keys,g.left_keys)) AS new_gain
        FROM greedy g JOIN options o ON o.mode=g.mode WHERE len(g.left_keys)>0
    ) scored
    WHERE new_gain>0
    QUALIFY row_number() OVER (PARTITION BY mode,step ORDER BY new_gain DESC,record_id ASC)=1
)
SELECT mode,step,chosen,gain,len(left_keys) AS count_left FROM greedy;

SELECT CASE WHEN count(DISTINCT mode)=2 AND count(*) FILTER (WHERE count_left=0)=2
    THEN 'verified' ELSE error('Incomplete residual cover') END AS greedy_completion FROM selections;

CREATE TEMP TABLE cover_totals AS SELECT t.mode, count(DISTINCT t.doi) AS target_keys,
       (SELECT count(*) FROM singleton s WHERE s.mode=t.mode) AS singleton_keys,
       (SELECT count(*) FROM required r WHERE r.mode=t.mode) AS required_records,
       (SELECT count(*) FROM forced_coverage f WHERE f.mode=t.mode) AS keys_on_required_records,
       (SELECT count(DISTINCT doi) FROM remainder r WHERE r.mode=t.mode) AS residual_keys,
       (SELECT max(step) FROM selections s WHERE s.mode=t.mode) AS greedy_extra_records,
       (SELECT count(*) FROM required r WHERE r.mode=t.mode)
         + (SELECT max(step) FROM selections s WHERE s.mode=t.mode) AS total_selected_records
FROM target t GROUP BY t.mode;
SELECT * FROM cover_totals ORDER BY mode;

-- Ordered trace permits comparison of every tie break and gain independently of counts.
SELECT mode, sha256(string_agg(chosen::VARCHAR || ':' || gain::VARCHAR, ',' ORDER BY step)) AS ordered_id_gain_sha256
FROM selections WHERE step>0 GROUP BY mode ORDER BY mode;

SELECT s.mode,s.chosen AS first_greedy_record,s.gain,min(e.first_outside_ordinal) AS expected_outside_ordinal
FROM selections s JOIN edges e ON e.record_id=s.chosen WHERE s.step=1 GROUP BY s.mode,s.chosen,s.gain ORDER BY s.mode;

-- Reconstruct the chosen record for every v10 DOI key and the corresponding physical
-- occurrence using the bridge itself. Each external table has a single named role.
CREATE TEMP TABLE chosen_records AS
SELECT record_id, 'census' AS status, 1 AS priority, min(ordinal) AS tie_rank FROM reached GROUP BY record_id
UNION ALL SELECT record_id, 'required', 2, record_id FROM required WHERE mode='after_census'
UNION ALL SELECT chosen, 'greedy', 3, step FROM selections WHERE mode='after_census' AND step>0;

CREATE TEMP TABLE first_ordinals AS
SELECT r.record_id, r.status, r.priority, r.tie_rank, min(b.row_number) AS ordinal
FROM chosen_records r JOIN bridge b ON r.record_id=b.bacdive_id
LEFT JOIN census c ON c.ordinal=b.row_number
WHERE (r.status='census' AND c.occurrence_id=b.occurrence_id)
   OR (r.status<>'census' AND c.ordinal IS NULL)
GROUP BY r.record_id,r.status,r.priority,r.tie_rank;

CREATE TEMP TABLE locations AS
SELECT DISTINCT f.*, b.occurrence_id FROM first_ordinals f JOIN bridge b
    ON f.record_id=b.bacdive_id AND f.ordinal=b.row_number;
SELECT CASE WHEN (SELECT count(*) FROM locations)=count(*) AND count(*)=count(DISTINCT record_id)
    AND (SELECT count(DISTINCT record_id) FROM locations)=count(*)
    AND (SELECT count(DISTINCT ordinal) FROM locations)=count(*)
    THEN 'verified' ELSE error('Missing or ambiguous selected record or occurrence') END AS selected_records
FROM chosen_records;

CREATE TEMP TABLE expected_witnesses AS
SELECT e.doi,l.status AS record_status,l.record_id AS bacdive_id,l.ordinal AS eligible_ordinal,
       l.occurrence_id,k.bacdive_records AS distinct_native_records_for_key,e.source_roles
FROM edges e JOIN locations l USING (record_id) JOIN key_rows k USING (doi)
QUALIFY row_number() OVER (PARTITION BY e.doi ORDER BY l.priority,l.tie_rank,l.record_id)=1;

CREATE TEMP TABLE reported_witnesses AS
SELECT doi,record_status,bacdive_id,eligible_ordinal,occurrence_id,distinct_native_records_for_key,source_roles
FROM 'citation-record-cover-773-20261212/verified/doi-record-witnesses.tsv.gz';
SELECT CASE WHEN count(*)=85133 AND count(DISTINCT doi)=85133
    AND (SELECT count(*) FROM expected_witnesses)=85133
    AND NOT EXISTS (SELECT * FROM expected_witnesses EXCEPT SELECT * FROM reported_witnesses)
    AND NOT EXISTS (SELECT * FROM reported_witnesses EXCEPT SELECT * FROM expected_witnesses)
    THEN 'verified' ELSE error('Published DOI witness identity, class, physical occurrence or role differs') END AS witnesses,
    count(*) AS published_rows,
    count(*) FILTER (WHERE record_status='census') AS census_keys,
    count(*) FILTER (WHERE record_status='required') AS required_keys,
    count(*) FILTER (WHERE record_status='greedy') AS greedy_keys
FROM reported_witnesses;

-- A disjoint certificate contributes one unavoidable extra record for every key it
-- contains. Include all native records for each key or the bound could be overstated.
CREATE TEMP TABLE certificate AS SELECT 'after_census' AS mode,doi,bacdive_id::BIGINT AS record_id
FROM 'citation-record-cover-773-20261212/verified/disjoint-residual-records.tsv.gz'
UNION ALL SELECT 'all',doi,bacdive_id::BIGINT
FROM 'citation-record-cover-773-20261212/verified/all-keys-disjoint-residual-records.tsv.gz';
CREATE TEMP TABLE certificate_expected AS SELECT k.mode,e.doi,e.record_id FROM edges e
JOIN (SELECT DISTINCT mode,doi FROM certificate) k USING (doi);
CREATE TEMP TABLE packing AS
SELECT mode,count(*) AS rows_read,count(DISTINCT doi) AS disjoint_keys,
       count(DISTINCT record_id) AS disjoint_native_records
FROM certificate GROUP BY mode;
SELECT CASE WHEN count(*)=2 AND bool_and(rows_read=disjoint_native_records)
    AND min(disjoint_keys) FILTER (WHERE mode='after_census')=340
    AND min(disjoint_keys) FILTER (WHERE mode='all')=344
    AND NOT EXISTS (SELECT * FROM certificate_expected EXCEPT SELECT * FROM certificate)
    AND NOT EXISTS (SELECT * FROM certificate EXCEPT SELECT * FROM certificate_expected)
    AND NOT EXISTS (SELECT 1 FROM certificate ANTI JOIN remainder USING (mode,doi,record_id))
    THEN 'verified' ELSE error('Incomplete, overlapping, or nonresidual certificate record set') END AS both_certificates
FROM packing;
SELECT c.mode,p.disjoint_keys,p.disjoint_native_records,
       c.required_records+p.disjoint_keys AS lower_bound,c.total_selected_records AS upper_bound
FROM cover_totals c JOIN packing p USING (mode) ORDER BY mode;

-- Rebuild the saved summary from independent arithmetic. JSON containment in both
-- directions allows a different field order while enforcing integer types and values.
CREATE TEMP TABLE mode_counts AS
SELECT c.mode,struct_pack(
    additional_greedy_records_beyond_required := c.greedy_extra_records,
    additional_record_lower_bound := c.required_records+p.disjoint_keys,
    constructive_additional_record_upper_bound := c.total_selected_records,
    disjoint_residual_keys := p.disjoint_keys,
    keys_already_represented := (SELECT count(*) FROM key_rows)-c.target_keys,
    keys_without_existing_record := c.target_keys,
    remaining_keys_after_required_records := c.residual_keys,
    required_additional_records := c.required_records,
    single_record_keys_still_outside := c.singleton_keys) AS counts
FROM cover_totals c JOIN packing p USING (mode);

WITH expected AS (
    SELECT to_json(struct_pack(
        all_keys_with_no_prior_credit := (SELECT counts FROM mode_counts WHERE mode='all'),
        after_773_census_credit := (SELECT counts FROM mode_counts WHERE mode='after_census'),
        census_originals := (SELECT count(*) FROM census),
        cited_records_in_census := (SELECT count(DISTINCT record_id) FROM reached),
        doi_keys := (SELECT count(*) FROM key_rows),
        doi_record_links := (SELECT count(*) FROM edges),
        native_records := (SELECT count(DISTINCT record_id) FROM edges),
        witness_keys_by_status := struct_pack(
            census := count(*) FILTER (WHERE record_status='census'),
            required := count(*) FILTER (WHERE record_status='required'),
            greedy := count(*) FILTER (WHERE record_status='greedy')),
        input_sha256 := struct_pack(
            keys := '3f51a4758997e7d8d78238db14c57c0bb93664e4d69dc7035db2b47cb254a652',
            records := '7838f9dee02536ab9b6a80574209e07fb10b909533c3aad1d94ba4a959d69dba',
            bridge := '802ffc64ff19a39f94a0dfc0a1294f0e708be6f85360f0d2319b4c48baffda1b',
            census := '7d558783949bac2514f71cc1cfad3758e3ed98ce012143b886c32772f7d25013'))) AS document
    FROM expected_witnesses
), reported AS (
    SELECT json AS document FROM read_json_objects(
        'citation-record-cover-773-20261212/verified/summary.json',format='unstructured')
)
SELECT CASE WHEN count(*)=1 AND bool_and(json_contains(r.document,e.document) AND json_contains(e.document,r.document))
    THEN 'verified' ELSE error('Saved summary differs from independently verified counts or input pins') END AS saved_summary
FROM expected e CROSS JOIN reported r;

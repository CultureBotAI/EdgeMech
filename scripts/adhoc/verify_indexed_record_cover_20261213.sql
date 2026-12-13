-- Check physical work/record choices and their minimum-cover certificate for PR 1635 (2026-12-13).
-- Run DuckDB in one output directory. Set expected_unit, pilot_key ('' for a full plan),
-- fields_path (sealed compulsory TSV), native_path (census native records), counts_path
-- (headerless literal candidate/qualified/enrolled table), aliases_path, ledger_path and
-- classifications_path. Supply the independently verified census_sha256, plan_sha256,
-- coverage_sha256 and alias_sha256. Authenticate the member input files first.
CREATE TEMP TABLE fields AS FROM read_csv(getvariable('fields_path'), delim='\t', header=true);
CREATE TEMP TABLE native AS FROM read_csv(getvariable('native_path'), delim='\t', header=true);
CREATE TEMP TABLE counts AS FROM read_csv(getvariable('counts_path'), delim='\t',
    header=false, columns={'doi':'VARCHAR','candidate':'BIGINT','qualified':'BIGINT','enrolled':'BIGINT'});
CREATE TEMP TABLE aliases AS FROM read_csv(getvariable('aliases_path'), delim='\t', header=true);
CREATE TEMP TABLE ledger AS FROM read_csv(getvariable('ledger_path'), delim='\t', header=false,
    columns={'ordinal':'BIGINT','occurrence_id':'VARCHAR','row_sha256':'VARCHAR','status':'VARCHAR'});
CREATE TEMP TABLE cases AS FROM read_csv(getvariable('classifications_path'), delim='\t', header=false,
    columns={'ordinal':'BIGINT','doi':'VARCHAR','work':'VARCHAR','occurrence_id':'VARCHAR',
             'row_sha256':'VARCHAR','source':'VARCHAR','label':'VARCHAR','strict':'VARCHAR'});
CREATE TEMP TABLE report AS FROM read_json('summary.json', columns={
    'unit':'VARCHAR','only':'VARCHAR','census':'BIGINT','census_sha256':'VARCHAR',
    'plan_sha256':'VARCHAR','coverage_sha256':'VARCHAR','alias_sha256':'VARCHAR',
    'obligations':'BIGINT','missing_records':'BIGINT','eligible_work_record_links':'BIGINT',
    'maximum_overlap':'BIGINT','minimum_originals':'BIGINT'});
CREATE TEMP VIEW qualifications(label,flag) AS VALUES
    ('all_matching_bactotraits_fields',1), ('all_matching_fields',1), ('common_to_all_matching_fields',1),
    ('matched_all_alternative_positions',1), ('matched_unique_position',1), ('own_name_reference',1),
    ('qualified_owner',1), ('reconstructed_single_generating_field',1), ('single_matching_bactotraits_field',1),
    ('single_matching_field',1), ('unique_source_field',1), ('matched_some_alternative_positions',0),
    ('outside_physically_mapped_population',0), ('possible_owner_only',0), ('some_matching_bactotraits_fields',0),
    ('some_matching_fields',0), ('some_matching_fields_only',0), ('unresolved_source_position',0),
    ('alternative_fields_different_numbered_sources',0);
CREATE TEMP MACRO work_id(literal, canonical) AS
    CASE WHEN getvariable('expected_unit')='doi-key' THEN literal ELSE coalesce(canonical,literal) END;
CREATE TEMP TABLE qualified AS
SELECT f.ordinal, f.occurrence_id, f.row_sha256, f.bacdive_id, k.doi,
       work_id(k.doi,a.acquisition_work) AS identifier
FROM fields f, unnest(string_split(f.strict_dois,'|')) k(doi)
LEFT JOIN aliases a ON a.literal_key=k.doi;
CREATE TEMP TABLE required_work AS
WITH by_identifier AS (
    SELECT work_id(c.doi,a.acquisition_work) AS identifier, sum(qualified) AS total,
           sum(enrolled) AS covered FROM counts c LEFT JOIN aliases a ON c.doi=a.literal_key GROUP BY 1
)
SELECT identifier FROM by_identifier WHERE total>0 AND covered=0
  AND (getvariable('pilot_key')='' OR identifier=getvariable('pilot_key'))
  AND (getvariable('expected_unit')!='case-supported-work'
       OR identifier NOT IN (SELECT work FROM cases WHERE strict='1'));
CREATE TEMP TABLE outstanding AS SELECT * FROM qualified JOIN required_work USING (identifier);
CREATE TEMP TABLE missing_native AS
    SELECT * FROM native WHERE route IN ('planned_field_record','additional_record_witness');
-- Include every native fallback, even when the solver selected another original.
CREATE TEMP TABLE legal_records AS SELECT bacdive_id,ordinal,occurrence_id,row_sha256 FROM fields
    UNION SELECT bacdive_id,representative_ordinal,occurrence_id,row_sha256 FROM missing_native;
CREATE TEMP TABLE graph AS SELECT DISTINCT identifier,bacdive_id FROM outstanding
    JOIN missing_native USING (bacdive_id);
CREATE TEMP TABLE required_record AS SELECT * FROM missing_native
    WHERE getvariable('pilot_key')='' OR bacdive_id IN (SELECT bacdive_id FROM graph);

CREATE TEMP TABLE selected_work AS FROM read_csv('work-witnesses.tsv', delim='\t', header=true,
    columns={'identifier':'VARCHAR','ordinal':'BIGINT','occurrence_id':'VARCHAR','row_sha256':'VARCHAR'});
CREATE TEMP TABLE selected_record AS FROM read_csv('record-witnesses.tsv', delim='\t', header=true,
    columns={'bacdive_id':'BIGINT','ordinal':'BIGINT','occurrence_id':'VARCHAR','row_sha256':'VARCHAR'});
CREATE TEMP TABLE paired AS FROM read_csv('matching.tsv', delim='\t', header=true,
    columns={'identifier':'VARCHAR','bacdive_id':'BIGINT','ordinal':'BIGINT'});
CREATE TEMP TABLE cover AS FROM read_csv('cover.tsv', delim='\t', header=true,
    columns={'side':'VARCHAR','identifier':'VARCHAR'});
CREATE TEMP TABLE choices AS SELECT ordinal,occurrence_id,row_sha256 FROM selected_work
    UNION SELECT ordinal,occurrence_id,row_sha256 FROM selected_record;

-- Check that each physical original can fulfil at most one outstanding work and one record.
CREATE TEMP VIEW source_errors AS
SELECT count(*) AS n FROM fields WHERE bacdive_id IS NULL OR nullif(accepted_routes,'') IS NULL
    OR nullif(alternative_record_ids,'') IS NOT NULL
UNION ALL SELECT count(*)-count(DISTINCT ordinal) FROM fields
UNION ALL SELECT count(*)-count(DISTINCT occurrence_id) FROM fields
UNION ALL SELECT count(*) FROM fields JOIN ledger USING (ordinal)
UNION ALL SELECT count(*) FROM fields JOIN ledger USING (occurrence_id)
UNION ALL SELECT count(*) FROM (SELECT ordinal FROM outstanding GROUP BY ordinal
    HAVING count(DISTINCT identifier)>1)
UNION ALL SELECT count(*) FROM (SELECT bacdive_id FROM missing_native GROUP BY bacdive_id
    HAVING count(*)>1)
UNION ALL SELECT count(*) FROM cases ANTI JOIN ledger USING (ordinal,occurrence_id,row_sha256)
UNION ALL SELECT count(*) FROM cases ANTI JOIN qualifications ON cases.label=qualifications.label
    AND cases.strict=CAST(qualifications.flag AS VARCHAR)
UNION ALL SELECT count(*) FROM cases ANTI JOIN counts USING (doi)
UNION ALL SELECT count(*) FROM (SELECT ordinal,doi FROM cases GROUP BY ordinal,doi HAVING count(*)>1)
UNION ALL SELECT count(*)-count(DISTINCT ordinal) FROM legal_records
UNION ALL SELECT count(*)-count(DISTINCT occurrence_id) FROM legal_records
UNION ALL SELECT count(*) FROM legal_records JOIN ledger USING (ordinal)
UNION ALL SELECT count(*) FROM legal_records JOIN ledger USING (occurrence_id)
UNION ALL SELECT count(*) FROM cases c LEFT JOIN aliases a ON c.doi=a.literal_key
    WHERE c.work IS DISTINCT FROM coalesce(a.acquisition_work,c.doi)
UNION ALL SELECT count(*) FROM (SELECT doi,count(*) AS actual FROM qualified GROUP BY doi) q
    FULL OUTER JOIN counts c USING (doi)
    WHERE coalesce(q.actual,0) IS DISTINCT FROM (c.qualified-c.enrolled)
UNION ALL SELECT count(*) FROM (SELECT ordinal,doi FROM qualified GROUP BY ordinal,doi HAVING count(*)>1);

-- Certify every chosen triple against a physical field source or the dated native-record witness.
CREATE TEMP VIEW selection_errors AS
SELECT count(*) AS n FROM selected_work ANTI JOIN outstanding USING (identifier,ordinal,occurrence_id,row_sha256)
UNION ALL SELECT count(*) FROM required_work ANTI JOIN selected_work USING (identifier)
UNION ALL SELECT count(*)-count(DISTINCT identifier) FROM selected_work
UNION ALL SELECT count(*) FROM required_record ANTI JOIN selected_record USING (bacdive_id)
UNION ALL SELECT count(*) FROM selected_record ANTI JOIN required_record USING (bacdive_id)
UNION ALL SELECT count(*)-count(DISTINCT bacdive_id) FROM selected_record
UNION ALL SELECT count(*) FROM selected_record ANTI JOIN legal_records USING (bacdive_id,ordinal,occurrence_id,row_sha256)
UNION ALL SELECT count(*) FROM choices JOIN ledger USING (ordinal)
UNION ALL SELECT count(*) FROM choices JOIN ledger USING (occurrence_id)
UNION ALL SELECT count(*)-count(DISTINCT ordinal) FROM choices
UNION ALL SELECT count(*)-count(DISTINCT occurrence_id) FROM choices;

-- A matching and a vertex cover of the same size prove optimality on the independently built graph.
CREATE TEMP VIEW certificate_errors AS
SELECT count(*) AS n FROM paired ANTI JOIN outstanding USING (identifier,bacdive_id,ordinal)
UNION ALL SELECT count(*) FROM paired ANTI JOIN selected_work USING (identifier,ordinal)
UNION ALL SELECT count(*) FROM paired ANTI JOIN selected_record USING (bacdive_id,ordinal)
UNION ALL SELECT count(*)-count(DISTINCT identifier) FROM paired
UNION ALL SELECT count(*)-count(DISTINCT bacdive_id) FROM paired
UNION ALL SELECT count(*)-count(DISTINCT (side,identifier)) FROM cover
UNION ALL SELECT count(*) FROM cover WHERE side IS NULL OR side NOT IN ('work','record')
UNION ALL SELECT count(*) FROM cover c ANTI JOIN required_work w USING(identifier) WHERE c.side='work'
UNION ALL SELECT count(*) FROM cover c ANTI JOIN required_record r ON c.identifier=CAST(r.bacdive_id AS VARCHAR)
    WHERE c.side='record'
UNION ALL SELECT count(*) FROM graph g
    WHERE NOT EXISTS (SELECT 1 FROM cover c WHERE c.side='work' AND c.identifier=g.identifier)
      AND NOT EXISTS (SELECT 1 FROM cover c WHERE c.side='record' AND c.identifier=CAST(g.bacdive_id AS VARCHAR));

WITH independent AS (SELECT getvariable('expected_unit') AS unit, getvariable('pilot_key') AS pilot_key,
    (SELECT count(*) FROM required_work) AS obligations, (SELECT count(*) FROM required_record) AS missing_records,
    (SELECT count(*) FROM graph) AS links, (SELECT count(*) FROM paired) AS matching,
    (SELECT count(*) FROM cover WHERE side='work') AS work_cover,
    (SELECT count(*) FROM cover WHERE side='record') AS record_cover, (SELECT count(*) FROM choices) AS originals,
    (SELECT sum(n) FROM source_errors) AS source_errors, (SELECT sum(n) FROM selection_errors) AS selection_errors,
    (SELECT sum(n) FROM certificate_errors) AS certificate_errors)
SELECT i.*, CASE WHEN i.unit IN ('doi-key','indexed-work','case-supported-work') AND r.unit=i.unit
    AND regexp_full_match(r.census_sha256,'[a-f0-9]{64}') AND r.census_sha256=getvariable('census_sha256')
    AND regexp_full_match(r.plan_sha256,'[a-f0-9]{64}') AND r.plan_sha256=getvariable('plan_sha256')
    AND regexp_full_match(r.coverage_sha256,'[a-f0-9]{64}') AND r.coverage_sha256=getvariable('coverage_sha256')
    AND regexp_full_match(r.alias_sha256,'[a-f0-9]{64}') AND r.alias_sha256=getvariable('alias_sha256')
    AND coalesce(CAST(r.only AS VARCHAR),'')=i.pilot_key AND (i.pilot_key='' OR i.obligations=1)
    AND (SELECT count(*) FROM report)=1 AND r.census=(SELECT count(*) FROM ledger) AND i.source_errors+i.selection_errors+i.certificate_errors=0
    AND i.matching=i.work_cover+i.record_cover AND i.originals=i.obligations+i.missing_records-i.matching
    AND (i.obligations,i.missing_records,i.links,i.matching,i.originals) IS NOT DISTINCT FROM
        (r.obligations,r.missing_records,r.eligible_work_record_links,r.maximum_overlap,r.minimum_originals)
    THEN 'verified' ELSE error('Work/record evidence, construction, summary, or optimality certificate differs') END AS result
FROM independent i LEFT JOIN report r ON true;

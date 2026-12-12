-- Build the portable BacDive v10 record-level citation table for EdgeMech, 2026-12-12.
-- Inputs are the frozen PMID-only native source crosswalk, v10 DOI lookup and
-- item sidecar, and the three no-identifier numbered-title source records.
-- From the evidence root run: python "$S/export_occurrence_v10_items_20261212.py" prepare
-- Output is seven metadata columns, one row per source item. No census or bridge is used.
SELECT CASE WHEN getvariable('export_stage') IS NULL
            THEN error('Run export_occurrence_v10_items_20261212.py to stage the outputs')
            ELSE 'verified' END AS staging_directory;
SET threads = 2;
SET memory_limit = '768MB';

CREATE TEMP VIEW native_pmids AS
SELECT (item->>'bacdive_id')::BIGINT AS bacdive_id,
       item->>'raw_record_pointer' AS record_pointer,
       item->>'item_pointer' AS item_pointer, item->>'source_role' AS source_role,
       item->'native_pmid_fields' AS native_pmid_fields, item->>'pmid' AS pmid
FROM (SELECT unnest(json_extract(src.json, '$.rows[*]')) AS item
      FROM read_json_objects('pmid-only-item-source-crosswalk-20261211/full.json.gz', format='auto') src);

CREATE TEMP VIEW work_lookup AS
SELECT * FROM read_csv('portable-journal-issue-v10-20261212/doi-lookup-v10.tsv.gz',
                       delim='\t', header=true, all_varchar=true);

CREATE TEMP VIEW early_works AS
SELECT external_pmid AS pmid, doi FROM work_lookup
WHERE external_pmid IS NOT NULL;

CREATE TEMP VIEW later_items AS
SELECT record_pointer, item_pointer, native_role, pmid, v10_confirmed_doi AS doi
FROM read_csv('portable-journal-issue-v10-20261212/item-attributions-v10.tsv.gz',
              delim='\t', header=true, all_varchar=true);

CREATE TEMP VIEW title_items AS
SELECT json_extract(src.json, concat('$.details."', t.numbered_title_pointer, '"')) AS witness,
       t.numbered_title_pointer AS item_pointer, t.numbered_title_reference_id AS reference_id,
       t.numbered_title_attributed_pmid AS attributed_pmid, t.doi
FROM read_json_objects('native-noid-citation-title-inventory-20261211/singleton-full.json',
                       format='auto') src,
     work_lookup t
WHERE t.numbered_title_items='1';

CREATE TEMP VIEW source_items AS
WITH decisions AS (
    SELECT n.*, coalesce(e.doi, l.doi) AS attributed_doi
    FROM native_pmids n LEFT JOIN early_works e USING (pmid)
    LEFT JOIN later_items l ON n.item_pointer=l.item_pointer AND n.record_pointer=l.record_pointer
                           AND n.pmid=l.pmid AND n.source_role=l.native_role
)
SELECT bacdive_id, record_pointer, item_pointer, 'record_pmid_only_' || source_role AS role,
       native_pmid_fields, CASE WHEN attributed_doi IS NOT NULL THEN pmid END AS attributed_pmid,
       attributed_doi, NULL::VARCHAR AS reference_id,
       CASE WHEN attributed_doi IS NULL THEN 2 ELSE 1 END AS role_bit
FROM decisions
UNION ALL
SELECT (witness->>'record_id')::BIGINT, '/' || (witness->>'record_index'), item_pointer,
       'record_numbered_title', '{}'::JSON, attributed_pmid, doi, reference_id, 4
FROM title_items
WHERE (witness->>'item')=item_pointer AND (witness->>'reference_number')=reference_id;

-- Check an actual citation against the portable source columns before the full projection.
SELECT CASE WHEN count(*)=1 AND count_if(bacdive_id=5118 AND (native_pmid_fields->>'Pubmed-ID')='16335227'
                 AND attributed_pmid='16335227' AND attributed_doi='10.37527/2005.55.2.009')=1
            THEN 'verified' ELSE error('Native item pilot differs') END AS source_pilot
FROM source_items WHERE item_pointer='/5080/External links/literature/3';

CREATE TEMP TABLE verified_items AS
SELECT * FROM source_items;

SELECT CASE WHEN count(*)=1830 AND count(DISTINCT item_pointer)=1830
                 AND count_if(role_bit=1)=604 AND count_if(role_bit=2)=1223
                 AND count_if(role_bit=4)=3
                 AND count_if(bacdive_id IS NULL OR record_pointer IS DISTINCT FROM
                              regexp_extract(item_pointer,'^/[0-9]+'))=0
            THEN 'verified' ELSE error('Native item identity or decision counts differ') END AS native_items
FROM verified_items;

COPY (SELECT bacdive_id, item_pointer, role AS route,
             CASE WHEN role_bit<>4 THEN native_pmid_fields END AS native_pmid_fields,
             attributed_pmid, attributed_doi AS doi, reference_id
      FROM verified_items ORDER BY bacdive_id, item_pointer)
TO (getvariable('export_stage') || '/portable-items.tsv') (HEADER, DELIMITER '\t');

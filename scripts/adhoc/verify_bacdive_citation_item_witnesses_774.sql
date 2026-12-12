-- Verify every v10 native citation position and its physical release witness (#321, 2026-12-12).
-- Inputs are the frozen literal, PMID-only, title, work, cover, bridge and exact-774 tables
-- and the published positions file. Run from doi-and-scope-20261209 with this checkout in W:
-- duckdb -bail -csv :memory: < "$W/scripts/adhoc/verify_bacdive_citation_item_witnesses_774.sql"
-- Output is a control, position and role counts, and physical membership checks on stdout.

CREATE TEMP VIEW literals AS SELECT * FROM 'all-bacdive-doi-locators/full/mentions.parquet';
CREATE TEMP TABLE default_witness AS SELECT record_index,bacdive_id,release_ordinal,occurrence_id,locator_role
FROM 'all-bacdive-doi-locators/full/witnesses.parquet';
CREATE TEMP TABLE cover AS SELECT * FROM 'citation-record-cover-773-20261212/verified/doi-record-witnesses.tsv.gz';
CREATE TEMP VIEW bridge AS SELECT * FROM 'bridge-full/locators.parquet';
CREATE TEMP VIEW exact_census AS SELECT * FROM read_csv('task170-census-283-20261212/handoff/exact-774.tsv',
    header=false,delim='\t',columns={'ordinal':'BIGINT','occurrence_id':'VARCHAR','row_sha256':'VARCHAR','role':'VARCHAR'});
CREATE TEMP TABLE lookup AS SELECT * FROM read_csv_auto(
    'portable-journal-issue-v10-20261212/doi-lookup-v10.tsv.gz',header=true,delim='\t',all_varchar=true);
CREATE TEMP TABLE overlay AS SELECT * FROM read_csv_auto(
    'portable-journal-issue-v10-20261212/item-attributions-v10.tsv.gz',header=true,delim='\t',all_varchar=true);
CREATE TEMP TABLE native_pmids AS
SELECT item->>'item_pointer' AS item_pointer, item->>'raw_record_pointer' AS record_pointer,
       (item->>'bacdive_id')::BIGINT AS bacdive_id, item->>'source_role' AS native_role,
       item->>'pmid' AS pmid, json(item->'native_pmid_fields')::VARCHAR AS native_pmid_fields
FROM (SELECT unnest(from_json(json->'rows','["JSON"]')) AS item FROM read_json_objects(
    'pmid-only-item-source-crosswalk-20261211/full.json.gz',format='unstructured')) items;
-- Verify the producer's saved one-position control before the full output is read.
WITH control AS (
    SELECT * FROM read_csv_auto('bacdive-citation-item-witnesses-774-20261212/verified/pilot.tsv',
        header=true,delim='\t',all_varchar=true)
)
SELECT CASE WHEN (SELECT count(*) FROM control)=1 AND count(*)=1
    THEN 'verified' ELSE error('Saved literal control differs') END AS literal_pilot
FROM control p JOIN literals l ON p.doi=l.normalized_doi AND p.route=l.role AND p.doi_pointer=l.pointer
    AND p.bacdive_id=l.bacdive_id::VARCHAR AND p.item_pointer=regexp_replace(l.pointer,'/[^/]+$','')
    AND p.raw_doi_token=l.raw_token AND p.start_char=l.start_char::VARCHAR AND p.end_char=l.end_char::VARCHAR
JOIN cover c ON c.doi=p.doi AND c.bacdive_id=l.bacdive_id AND c.eligible_ordinal::VARCHAR=p.eligible_ordinal
    AND c.occurrence_id=p.occurrence_id AND c.record_status=p.cover_status
WHERE p.doi='10.1001/archinte.159.13.1437' AND p.route='bibliography_doi' AND p.bacdive_id='14488'
    AND p.doi_pointer='/14241/External links/literature/13/DOI' AND p.eligible_ordinal='321927'
    AND l.release_ordinal=4658198 AND p.attributed_pmid IS NULL AND p.native_pmid_fields IS NULL AND p.reference_id IS NULL;

CREATE TEMP TABLE positions AS SELECT * FROM read_csv_auto(
    'bacdive-citation-item-witnesses-774-20261212/verified/positions.tsv.gz',
    header=true,delim='\t',all_varchar=true);

-- Check the actual chosen ALAN record, its typed PMID and the external decision on that
-- item. The default record witness has a different ordinal, which exercises the override.
WITH pilot AS (
    SELECT p.* FROM positions p JOIN cover c ON p.doi=c.doi AND p.bacdive_id=c.bacdive_id::VARCHAR
    JOIN native_pmids n ON n.bacdive_id=c.bacdive_id AND n.item_pointer=p.item_pointer
    JOIN overlay a ON a.item_pointer=n.item_pointer AND a.record_pointer=n.record_pointer
        AND a.native_role=n.native_role AND a.pmid=n.pmid AND a.v10_confirmed_doi=p.doi
    JOIN default_witness d ON d.bacdive_id=n.bacdive_id
    WHERE p.doi='10.37527/2005.55.2.009' AND p.bacdive_id='5118' AND n.record_pointer='/5080'
      AND p.item_pointer='/5080/External links/literature/3' AND n.pmid='16335227'
      AND p.native_pmid_fields=n.native_pmid_fields AND p.attributed_pmid=n.pmid
      AND p.cover_status=c.record_status AND c.record_status='required'
      AND p.route='record_pmid_only_bibliography' AND p.doi_pointer IS NULL
      AND p.eligible_ordinal=c.eligible_ordinal::VARCHAR AND c.eligible_ordinal=1643043
      AND p.occurrence_id=c.occurrence_id AND d.release_ordinal=6867392
      AND EXISTS (SELECT 1 FROM bridge b WHERE b.row_number=c.eligible_ordinal
          AND b.bacdive_id=c.bacdive_id AND b.occurrence_id=c.occurrence_id)
)
SELECT CASE WHEN count(*)=1 THEN 'verified' ELSE error('ALAN item/physical pilot differs') END AS pilot FROM pilot;

-- The early PMID assignments are keyed by PMID in the work table. The later overlay
-- covers only 1,321 of the 1,827 native items; it includes the 1,223 unresolved items.
SELECT CASE WHEN
    (SELECT count(*)=85133 AND count(DISTINCT doi)=85133 FROM lookup)
    AND (SELECT count(*)=1827 AND count(DISTINCT item_pointer)=1827 FROM native_pmids)
    AND (SELECT count(*)=1321 AND count(DISTINCT item_pointer)=1321 FROM overlay)
    AND (SELECT count(*)=count(DISTINCT external_pmid) FROM lookup WHERE external_pmid IS NOT NULL)
    AND NOT EXISTS (SELECT 1 FROM overlay a ANTI JOIN native_pmids n
        ON a.item_pointer=n.item_pointer AND a.record_pointer=n.record_pointer AND a.native_role=n.native_role AND a.pmid=n.pmid)
    AND NOT EXISTS (SELECT 1 FROM native_pmids n LEFT JOIN overlay a USING (item_pointer)
        LEFT JOIN lookup w ON w.external_pmid=n.pmid WHERE (a.item_pointer IS NULL)=(w.doi IS NULL))
    THEN 'verified' ELSE error('PMID source population or early/later identity differs') END AS external_sources;

CREATE TEMP TABLE titles AS
WITH doc AS (SELECT json->'details' AS details FROM read_json_objects(
    'native-noid-citation-title-inventory-20261211/singleton-full.json',format='unstructured')),
items AS (SELECT details,unnest(json_keys(details)) AS pointer FROM doc)
SELECT pointer,json_extract(details,'$."' || pointer || '"') AS item FROM items;

CREATE TEMP TABLE source_positions AS
SELECT l.normalized_doi AS doi,l.role AS route,l.bacdive_id,l.record_index,
       regexp_replace(l.pointer,'/[^/]+$','') AS item_pointer,l.pointer AS doi_pointer,
       l.raw_token AS raw_doi_token,l.start_char::VARCHAR AS start_char,l.end_char::VARCHAR AS end_char,
       NULL::VARCHAR AS native_pmid_fields,NULL::VARCHAR AS attributed_pmid,l.reference_id
FROM literals l
UNION ALL
SELECT coalesce(a.v10_confirmed_doi,w.doi),'record_pmid_only_' || n.native_role,n.bacdive_id,
       substr(n.record_pointer,2)::BIGINT,n.item_pointer,NULL,NULL,NULL,NULL,n.native_pmid_fields,
       CASE WHEN coalesce(a.v10_confirmed_doi,w.doi) IS NOT NULL THEN n.pmid END,NULL
FROM native_pmids n LEFT JOIN overlay a USING (item_pointer)
LEFT JOIN lookup w ON w.external_pmid=n.pmid
UNION ALL
SELECT w.doi,'record_numbered_title',(t.item->>'record_id')::BIGINT,(t.item->>'record_index')::BIGINT,
       t.pointer,NULL,NULL,NULL,NULL,NULL,w.numbered_title_attributed_pmid,t.item->>'reference_number'
FROM lookup w JOIN titles t ON w.numbered_title_pointer=t.pointer AND t.pointer=(t.item->>'item')
    AND w.numbered_title_reference_id=(t.item->>'reference_number')
WHERE w.numbered_title_items='1';

SELECT CASE WHEN NOT EXISTS (
    SELECT attributed_pmid FROM source_positions WHERE attributed_pmid IS NOT NULL
    GROUP BY attributed_pmid HAVING count(DISTINCT doi)>1
) THEN 'verified' ELSE error('PMID refers to multiple assigned works') END AS one_work_per_pmid;

SELECT CASE WHEN count(*)=233185 AND count(DISTINCT doi)=85133
    AND count(*) FILTER (WHERE route='reference_doi')=173899
    AND count(*) FILTER (WHERE route='bibliography_doi')=57456
    AND count(*) FILTER (WHERE route='record_pmid_only_reference' AND doi IS NOT NULL)=1
    AND count(*) FILTER (WHERE route='record_pmid_only_bibliography' AND doi IS NOT NULL)=603
    AND count(*) FILTER (WHERE route='record_pmid_only_bibliography' AND doi IS NULL)=1223
    AND count(*) FILTER (WHERE route='record_numbered_title')=3
    THEN 'verified' ELSE error('Native role or DOI attribution cardinality differs') END AS native_roles
FROM source_positions;

CREATE TEMP TABLE expected AS
SELECT s.doi,s.route,s.bacdive_id::VARCHAR AS bacdive_id,s.item_pointer,s.doi_pointer,s.raw_doi_token,
       s.start_char,s.end_char,s.native_pmid_fields,s.attributed_pmid,s.reference_id,
       CASE WHEN c.bacdive_id=s.bacdive_id THEN c.record_status WHEN s.doi IS NULL THEN 'unresolved'
            ELSE 'other_record' END AS cover_status,
       (CASE WHEN c.bacdive_id=s.bacdive_id THEN c.eligible_ordinal ELSE d.release_ordinal END)::VARCHAR AS eligible_ordinal,
       CASE WHEN c.bacdive_id=s.bacdive_id THEN c.occurrence_id ELSE d.occurrence_id END AS occurrence_id
FROM source_positions s JOIN default_witness d USING (bacdive_id,record_index) LEFT JOIN cover c USING (doi);

-- Compare both directions with multiplicity, including nullable fields and all
-- occurrences of the same DOI on the same native record.
SELECT CASE WHEN (SELECT count(*) FROM expected)=233185
    AND (SELECT count(*) FROM positions)=233185
    AND NOT EXISTS (SELECT * FROM expected EXCEPT ALL SELECT * FROM positions)
    AND NOT EXISTS (SELECT * FROM positions EXCEPT ALL SELECT * FROM expected)
    THEN 'verified' ELSE error('Native source position, DOI attribution or physical witness differs') END AS exact_positions;

CREATE TEMP TABLE selected_roles AS SELECT DISTINCT doi,route FROM positions
WHERE cover_status IN ('census','required','greedy');
CREATE TEMP TABLE cover_roles AS SELECT doi,unnest(string_split(source_roles,'|')) AS route FROM cover;
SELECT CASE WHEN (SELECT count(DISTINCT doi) FROM selected_roles)=85133
    AND NOT EXISTS (SELECT * FROM selected_roles EXCEPT SELECT * FROM cover_roles)
    AND NOT EXISTS (SELECT * FROM cover_roles EXCEPT SELECT * FROM selected_roles)
    THEN 'verified' ELSE error('Selected-record DOI/role coverage differs') END AS cover_role_membership;

CREATE TEMP TABLE physical AS SELECT DISTINCT bacdive_id::BIGINT AS bacdive_id,
    eligible_ordinal::BIGINT AS ordinal,occurrence_id FROM positions;
SELECT CASE WHEN (SELECT count(*)=99392 AND count(DISTINCT bacdive_id)=99392 AND
                         count(DISTINCT record_index)=99392 AND count(*) FILTER (WHERE locator_role='subject')=99392 FROM default_witness)
    AND NOT EXISTS (SELECT 1 FROM physical p ANTI JOIN bridge b ON p.ordinal=b.row_number
        AND p.bacdive_id=b.bacdive_id AND p.occurrence_id=b.occurrence_id)
    AND (SELECT count(*) FROM exact_census)=774
    AND NOT EXISTS (SELECT 1 FROM cover c LEFT JOIN exact_census e ON e.ordinal=c.eligible_ordinal
        WHERE (c.record_status='census') IS DISTINCT FROM (e.ordinal IS NOT NULL)
           OR (e.ordinal IS NOT NULL AND e.occurrence_id IS DISTINCT FROM c.occurrence_id))
    THEN 'verified' ELSE error('Physical bridge or dated census membership differs') END AS physical_membership;

SELECT cover_status,route,count(*) AS native_positions,count(DISTINCT doi) AS assigned_keys
FROM positions GROUP BY cover_status,route ORDER BY cover_status,route;

WITH expected_summary AS (
    SELECT to_json(struct_pack(
        rows := count(*),doi_keys := count(DISTINCT doi),unassigned_pmid_items := count(*) FILTER (WHERE doi IS NULL),
        prior_cover_census := 773,current_census := (SELECT count(*) FROM exact_census),
        rows_by_route := struct_pack(
            reference_doi := count(*) FILTER (WHERE route='reference_doi'),
            bibliography_doi := count(*) FILTER (WHERE route='bibliography_doi'),
            record_numbered_title := count(*) FILTER (WHERE route='record_numbered_title'),
            record_pmid_only_reference := count(*) FILTER (WHERE route='record_pmid_only_reference'),
            record_pmid_only_bibliography := count(*) FILTER (WHERE route='record_pmid_only_bibliography')),
        rows_by_cover_status := struct_pack(
            census := count(*) FILTER (WHERE cover_status='census'),required := count(*) FILTER (WHERE cover_status='required'),
            greedy := count(*) FILTER (WHERE cover_status='greedy'),other_record := count(*) FILTER (WHERE cover_status='other_record'),
            unresolved := count(*) FILTER (WHERE cover_status='unresolved'))
    )) AS document FROM expected
), reported AS (
    SELECT json AS document FROM read_json_objects(
        'bacdive-citation-item-witnesses-774-20261212/verified/summary.json',format='unstructured')
)
SELECT CASE WHEN count(*)=1 AND bool_and(json_contains(e.document,r.document) AND json_contains(r.document,e.document))
    THEN 'verified' ELSE error('Published status or route summary differs') END AS saved_summary
FROM expected_summary e CROSS JOIN reported r;

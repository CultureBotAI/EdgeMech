-- Read from the dated private evidence root, after the full source partition has verified.
-- Emit the original PMID/position, inherited v10 evidence and earlier comparison roles.
-- Local source accounting for EdgeMech #321, 2026-12-12.
WITH complement AS (
    SELECT item_pointer, record_pointer, pmid FROM read_csv(
        'v10-unresolved-position-source-partition-20261212/positions.tsv', header=true, all_varchar=true)
    WHERE pii_state = 'outside_retained_scope' AND pmc_state = 'outside_retained_scope'
      AND recurrent_state = 'outside_retained_scope' AND pubmed_state = 'outside_retained_scope'
), native AS (
    SELECT * FROM read_csv('portable-journal-issue-v10-20261212/item-attributions-v10.tsv.gz',
                           header=true, all_varchar=true)
), earlier_titles AS (
    SELECT pmid, json_array_length(doc, '$.by_pmid.' || pmid || '.registry_leads') AS registry_title_leads,
           json_extract_string(doc, '$.by_pmid.' || pmid || '.pubmed_response_sha256') AS title_check_pubmed_sha256
    FROM (SELECT json AS doc, unnest(json_keys(json, '$.by_pmid')) AS pmid
          FROM read_json_objects('retained-registry-unresolved-titles-20261211/handoff/full.json', format='auto')) t
), case_plan AS (
    SELECT item.pmid, item.record_pointer, item.item_pointer, item.status AS case_plan_scope
    FROM (SELECT unnest(inventory) AS item FROM read_json(
        'case-linked-bibliographic-query-plan-43-20261212/verified/query-plan-full.json',
        format='auto', columns={inventory: 'STRUCT(pmid VARCHAR, record_pointer VARCHAR, item_pointer VARCHAR, status VARCHAR)[]'})) t
)
SELECT c.pmid, c.record_pointer, c.item_pointer, n.med_status, n.pubmed_status, n.pubmed_response_sha256,
       n.openalex_status, n.openalex_work, n.openalex_candidate_doi, n.openalex_page_sha256,
       n.disposition, n.registry_agency, n.registered_object_role, n.primary_edition_status,
       n.registry_source_sha256, e.field_difference, e.personal_metadata_readback,
       t.registry_title_leads, t.title_check_pubmed_sha256,
       coalesce(p.case_plan_scope, 'outside_43_position_plan') AS case_plan_scope,
       a.dated_followup, a.source_locator
FROM complement c JOIN native n USING (item_pointer, record_pointer, pmid)
JOIN earlier_titles t USING (pmid)
LEFT JOIN case_plan p USING (pmid, record_pointer, item_pointer)
LEFT JOIN read_csv('residual-openalex-esummary-comparison-20261211/EXCEPTIONS.tsv',
                   header=true, all_varchar=true) e USING (pmid)
JOIN read_csv('v10-unresolved-position-source-partition-20261212/dated-followups.tsv',
              header=true, all_varchar=true) a USING (pmid)
WHERE n.v10_confirmed_doi IS NULL
ORDER BY cast(c.pmid AS BIGINT), c.item_pointer;

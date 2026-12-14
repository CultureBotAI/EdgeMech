-- Task157, 2026-12-12. Summarize the saved Madin compendium crosswalk and
-- independently check every DOI's two mention counts against native_mentions.
-- Inputs: crosswalk, native_mentions, unissued (one column named ordinal).
WITH native_counts AS (
    SELECT normalized_doi AS doi,
           count(*) FILTER (WHERE role = 'reference_doi') AS numbered,
           count(*) FILTER (WHERE role = 'bibliography_doi') AS bibliography,
           count(*) AS mentions
    FROM native_mentions
    GROUP BY normalized_doi
), checked AS (
    SELECT c.*, CASE
        WHEN c.bacdive_numbered_mentions IS DISTINCT FROM coalesce(n.numbered, 0)
          OR c.bacdive_bibliography_mentions IS DISTINCT FROM coalesce(n.bibliography, 0)
          OR (c.work_comparison = 'literal_bacdive') IS DISTINCT FROM (n.doi IS NOT NULL)
          OR n.mentions <> n.numbered + n.bibliography
        THEN error('Crosswalk disagrees with native DOI positions')
        ELSE true END AS matches_native
    FROM crosswalk AS c LEFT JOIN native_counts AS n ON c.doi_key = n.doi
), scoped AS (
    SELECT 'all_selected' AS scope, * FROM checked
    UNION ALL
    SELECT 'listed_unissued' AS scope, * FROM checked
    WHERE ordinal IN (SELECT ordinal FROM unissued)
), reference_summary AS (
    SELECT scope, count(DISTINCT ordinal) AS originals,
           count(*) AS compendium_groups,
           sum(matching_records) AS case_record_incidences,
           count(*) FILTER (WHERE ref_type = 'doi') AS doi_groups,
           count(*) FILTER (WHERE work_comparison = 'other_identifier') AS other_identifier_groups,
           count(*) FILTER (WHERE work_comparison = 'missing_reference_entry') AS missing_groups,
           count(*) FILTER (WHERE work_comparison = 'unparsed_doi') AS unparsed_doi_groups,
           count(DISTINCT nullif(doi_key, '')) AS distinct_dois,
           count(*) FILTER (WHERE work_comparison = 'literal_bacdive') AS shared_groups,
           count(DISTINCT doi_key) FILTER (WHERE work_comparison = 'external_only') AS external_only_dois,
           bool_and(matches_native) AS all_native_counts_match
    FROM scoped GROUP BY scope
), shared_works AS (
    SELECT DISTINCT scope, doi_key, bacdive_numbered_mentions, bacdive_bibliography_mentions
    FROM scoped WHERE work_comparison = 'literal_bacdive'
), shared_summary AS (
    SELECT scope, count(*) AS shared_dois,
           sum(bacdive_numbered_mentions) AS native_numbered_mentions,
           sum(bacdive_bibliography_mentions) AS native_bibliography_mentions
    FROM shared_works GROUP BY scope
)
SELECT r.*, coalesce(s.shared_dois, 0) AS shared_dois,
       coalesce(s.native_numbered_mentions, 0) AS native_numbered_mentions,
       coalesce(s.native_bibliography_mentions, 0) AS native_bibliography_mentions
FROM reference_summary AS r LEFT JOIN shared_summary AS s USING (scope)
ORDER BY scope;

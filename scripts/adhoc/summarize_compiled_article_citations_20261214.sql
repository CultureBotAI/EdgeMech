-- EdgeMech, 2026-12-14. Group the compiled citation worksheet by article DOI.
-- Run in the directory containing originals.tsv. Returns counts on stdout.
WITH worksheet AS (
    SELECT * FROM read_csv('originals.tsv', delim = '\t', header = true, all_varchar = true)
), roles AS (
    SELECT ordinal, dataset_row, dataset_citation_work AS work, 'cited' AS role,
           citation_native_lines AS native_lines, citation_prior_compiler_routes AS prior_routes,
           citation_field_qualified AS field_qualified FROM worksheet
    UNION ALL
    SELECT ordinal, dataset_row, independently_identified_article_work, 'identified',
           identified_native_lines, identified_prior_compiler_routes, identified_field_qualified
    FROM worksheet
    UNION ALL
    SELECT ordinal, dataset_row, candidate_only, 'candidate', NULL, NULL, NULL FROM worksheet
)
SELECT work,
       count(DISTINCT ordinal) FILTER (WHERE role <> 'candidate') AS cited_or_identified_originals,
       count(DISTINCT dataset_row) FILTER (WHERE role <> 'candidate') AS cited_or_identified_dataset_rows,
       count(*) FILTER (WHERE role = 'cited') AS cited_originals,
       count(*) FILTER (WHERE role = 'cited' AND native_lines IS NOT NULL) AS cited_with_native_record,
       count(*) FILTER (WHERE role = 'cited' AND prior_routes IS NOT NULL) AS cited_with_prior_compiler,
       count(*) FILTER (WHERE role = 'cited' AND field_qualified = '1') AS cited_with_qualified_field,
       count(*) FILTER (WHERE role = 'identified') AS independently_identified_originals,
       count(*) FILTER (WHERE role = 'identified' AND native_lines IS NOT NULL) AS identified_with_native_record,
       count(*) FILTER (WHERE role = 'identified' AND prior_routes IS NOT NULL) AS identified_with_prior_compiler,
       count(*) FILTER (WHERE role = 'identified' AND field_qualified = '1') AS identified_with_qualified_field,
       count(*) FILTER (WHERE role = 'candidate') AS candidate_only_originals
FROM roles WHERE work IS NOT NULL AND work <> '' GROUP BY work ORDER BY work;

-- Summarize the exported DOI-to-field comparison by selected and alternate
-- evidence scope, EdgeMech #321, 2026-12-12. Import its TSV as comparison.
SELECT route,
       CASE WHEN exact_source='' THEN 'no indexed pair'
            WHEN exact_qualification IN ('outside_physically_mapped_population','unresolved_source_position')
                THEN 'release DOI only'
            WHEN exact_sole_or_all='1' THEN 'sole or all'
            ELSE 'partial or possible' END AS selected_scope,
       CASE WHEN alternative_ordinal='' THEN 'no indexed alternative'
            WHEN alternative_sole_or_all='1' THEN 'sole or all'
            ELSE 'partial or possible' END AS alternative_scope,
       count(*) AS doi_keys
FROM comparison GROUP BY 1,2,3 ORDER BY 1,2,3;

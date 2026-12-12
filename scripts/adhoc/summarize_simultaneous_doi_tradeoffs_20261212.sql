-- Compare per-key availability with one realized occurrence per record (EdgeMech #321, 2026-12-12).
-- Supply a DuckDB view choices containing doi-choices.tsv. Output the records losing keys to either constraint.
SELECT record, route,
       sum(CAST(prior_independently_strong AS INTEGER)) AS old_independent_keys,
       sum(CAST(permitted_independently_strong AS INTEGER)) AS permitted_independent_keys,
       sum(CAST(best_strong AS INTEGER)) AS simultaneous_keys,
       string_agg(CASE WHEN CAST(prior_independently_strong AS INTEGER) = 1
                       AND CAST(permitted_independently_strong AS INTEGER) = 0
                       THEN doi END, ' ' ORDER BY doi) AS excluded_by_census,
       string_agg(CASE WHEN CAST(permitted_independently_strong AS INTEGER) = 1
                       AND CAST(best_strong AS INTEGER) = 0
                       THEN doi END, ' ' ORDER BY doi) AS conflicting_with_selected_ordinal
FROM choices
GROUP BY record, route
HAVING count(*) FILTER (WHERE CAST(prior_independently_strong AS INTEGER)
                           <> CAST(permitted_independently_strong AS INTEGER)) > 0
    OR count(*) FILTER (WHERE CAST(permitted_independently_strong AS INTEGER)
                           <> CAST(best_strong AS INTEGER)) > 0
ORDER BY CAST(record AS BIGINT);

-- Compare the same September originals using merged and producer node names.
-- Inputs are two private positions TSVs. Output is one count per outcome.
-- EdgeMech GTDB–MetaTraits review, 2026-12-13.
CREATE TEMP VIEW released AS
    SELECT * FROM read_csv('full-positions.tsv', delim = '\t', header = true, all_varchar = true);
CREATE TEMP VIEW supplied AS
    SELECT * FROM read_csv('supplier-nodes/full-positions.tsv', delim = '\t', header = true, all_varchar = true);

SELECT CASE WHEN count(*) = count(DISTINCT ordinal) AND count(*) > 0
            THEN 'passed' ELSE error('Empty or duplicate release ordinals') END AS release_check
FROM released;
SELECT CASE WHEN count(*) = count(DISTINCT ordinal) AND count(*) > 0
            THEN 'passed' ELSE error('Empty or duplicate supplier ordinals') END AS supplier_check
FROM supplied;

SELECT CASE
           WHEN r.ordinal IS NULL OR s.ordinal IS NULL OR r.positive_percentage IS DISTINCT FROM s.positive_percentage
               THEN error('Different ordinal sets or percentages')
           WHEN r.comparison = 'corroborated' AND s.comparison = 'corroborated'
               THEN CASE WHEN r.native_line = s.native_line AND r.native_summary_index = s.native_summary_index
                         THEN 'both_same_item' ELSE 'both_different_items' END
           WHEN r.comparison = 'corroborated' THEN 'release_names_only'
           WHEN s.comparison = 'corroborated' THEN 'supplier_names_only'
           ELSE 'neither'
       END AS outcome, count(*) AS physical_originals
FROM released r FULL OUTER JOIN supplied s ON r.ordinal = s.ordinal
GROUP BY outcome ORDER BY outcome;

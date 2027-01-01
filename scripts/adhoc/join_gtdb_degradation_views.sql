-- Compare the same September originals using merged and producer node names.
-- Inputs are two private positions TSVs. Output is one count per outcome.
-- EdgeMech GTDB–MetaTraits review, 2026-12-13.
-- Materialize exactly the verified bytes. A second filesystem read could
-- otherwise pick up a replacement after verification.
CREATE TEMP TABLE verified_tables AS
SELECT 'release' AS role,
       CASE WHEN sha256(content) = '9d962839ffcfd31c3fd5c4f16fa173c21147a7e80973595011346ca00a483842'
            THEN content ELSE error('Full release-name positions digest differs') END AS payload
FROM read_text('full-positions.tsv')
UNION ALL
SELECT 'supplier' AS role,
       CASE WHEN sha256(content) = '5ba07889ffb2707b73b29c1dd768d1d37ff995eb23dafcc69487da222d968d24'
            THEN content ELSE error('Full supplier-name positions digest differs') END AS payload
FROM read_text('supplier-nodes/full-positions.tsv');

-- Both files are emitted by check_gtdb_degradation_sources.py, with one header
-- and five unquoted numeric or controlled-vocabulary fields on each data line.
CREATE TEMP TABLE positions AS
WITH lines AS (
    SELECT role, unnest(string_split(rtrim(payload, chr(10)), chr(10))[2:]) AS line
    FROM verified_tables
), fields AS (
    SELECT role, string_split(line, chr(9)) AS f FROM lines
)
SELECT role, f[1] AS ordinal, f[2] AS positive_percentage, f[3] AS comparison,
       f[4] AS native_line, f[5] AS native_summary_index FROM fields;
CREATE TEMP VIEW released AS SELECT * FROM positions WHERE role = 'release';
CREATE TEMP VIEW supplied AS SELECT * FROM positions WHERE role = 'supplier';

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

-- Measure unique physical originals and dataset/edge pairs for EdgeMech, 2026-12-12.
-- Run from the private evidence root with scalar macros census_path() and selected_doi().
-- An empty selected_doi includes the complete native StrainInfo citation cohort.
WITH dataset_mentions AS (
    SELECT normalized_doi AS doi, bacdive_id
    FROM read_parquet('all-bacdive-doi-locators/full/mentions.parquet')
    WHERE role = 'reference_doi'
      AND regexp_full_match(normalized_doi, '10\.60712/si-id[1-9][0-9]*\.[0-9]+')
      AND (selected_doi() = '' OR normalized_doi = selected_doi())
),
census AS (
    SELECT * FROM read_csv(census_path(), delim = '\t', header = FALSE,
         columns = {'ordinal':'BIGINT', 'urn':'VARCHAR','row_sha':'VARCHAR','role':'VARCHAR'})
),
record_originals AS (
    SELECT DISTINCT l.bacdive_id, l.row_number, l.occurrence_id
    FROM read_parquet('bridge-full/locators.parquet') AS l
    SEMI JOIN dataset_mentions USING (bacdive_id)
),
context AS (
    SELECT m.doi, o.row_number, o.occurrence_id, c.role
    FROM dataset_mentions AS m
    JOIN record_originals AS o USING (bacdive_id)
    LEFT JOIN census AS c ON c.ordinal = o.row_number AND c.urn = o.occurrence_id
)
SELECT (SELECT count(*) FROM census) AS census_size,
       (SELECT count(DISTINCT bacdive_id) FROM dataset_mentions) AS bacdive_records,
       count(DISTINCT doi) AS datasets, count(*) AS dataset_original_pairs,
       count(DISTINCT row_number) AS distinct_originals,
       count(DISTINCT doi) FILTER (WHERE role IS NOT NULL) AS datasets_in_census,
       count(*) FILTER (WHERE role IS NOT NULL) AS pairs_in_census,
       count(DISTINCT row_number) FILTER (WHERE role IS NOT NULL) AS census_originals,
       count(DISTINCT row_number) FILTER (WHERE role IN ('authored','authored_and_historical')) AS authored_originals,
       count(DISTINCT row_number) FILTER (WHERE role = 'historical_only') AS historical_only_originals,
       count(DISTINCT row_number) FILTER (WHERE role = 'reported_only') AS public_only_originals
FROM context;

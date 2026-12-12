-- Reconcile verified text availability with the frozen seven-map evidence (#321,
-- 2026-12-12). Start sqlite3 :memory:, attach the full lookup.sqlite using
-- a file URI with mode=ro, set .mode tabs, then
-- import reader-index.tsv as reader_index, works.tsv as publisher_text, and
-- indexed-doi-abstracts.tsv as alias_abstracts in the in-memory database. Use the
-- three sealed TSVs with their headers; authenticate the input manifests first.
-- Query key_text_routes for all literal keys or text_coverage for totals.
.bail on
CREATE TEMP TABLE input_check (
    valid INTEGER NOT NULL CONSTRAINT expected_frozen_inputs CHECK (valid = 1)
);
INSERT INTO input_check SELECT
    (SELECT count(*) FROM pairs) = 372312 AND
    (SELECT count(*) FROM originals) = 371453 AND
    (SELECT count(DISTINCT doi) FROM reader_index) = 3390 AND
    (SELECT count(*) FROM reader_index) = 3390 AND
    NOT EXISTS (SELECT doi FROM pairs EXCEPT SELECT doi FROM reader_index) AND
    NOT EXISTS (SELECT doi FROM reader_index EXCEPT SELECT doi FROM pairs) AND
    (SELECT count(*) FROM publisher_text) = 40 AND
    (SELECT count(DISTINCT doi) FROM publisher_text) = 40 AND
    (SELECT count(*) FROM alias_abstracts) = 4 AND
    (SELECT count(DISTINCT literal_key) FROM alias_abstracts) = 4 AND
    NOT EXISTS (SELECT doi FROM publisher_text EXCEPT SELECT doi FROM reader_index) AND
    NOT EXISTS (SELECT literal_key FROM alias_abstracts EXCEPT SELECT doi FROM reader_index);

CREATE TEMP TABLE key_text_routes (
    doi TEXT PRIMARY KEY,
    acquisition_doi TEXT NOT NULL,
    text_route TEXT NOT NULL,
    covered INTEGER NOT NULL CHECK (covered IN (0,1))
);
INSERT INTO key_text_routes
WITH routes AS (
    SELECT r.doi, coalesce(a.acquisition_doi, r.doi) AS acquisition_doi,
           CASE WHEN r.archived_med_status = 'verified_exact_abstract'
                     OR cast(r.m1_pdf_records AS INTEGER) + cast(r.m1_fulltext_records AS INTEGER)
                      + cast(r.m5_pdf_records AS INTEGER) + cast(r.m5_fulltext_records AS INTEGER) > 0
                    THEN 'exact_med_or_host_body'
                WHEN p.doi IS NOT NULL THEN p.text_source
                WHEN a.literal_key IS NOT NULL THEN 'verified_med_under_article_alias'
                ELSE 'outside_verified_text'
           END AS text_route
    FROM reader_index AS r
    LEFT JOIN publisher_text AS p ON p.doi = r.doi
    LEFT JOIN alias_abstracts AS a ON a.literal_key = r.doi
)
SELECT doi, acquisition_doi, text_route, text_route <> 'outside_verified_text'
FROM routes;

-- For these frozen inputs all additional routes fall in the baseline gap.
-- This also catches coincident keys and an unexpected publisher classification.
INSERT INTO input_check SELECT
    count(*) FILTER (WHERE text_route = 'exact_med_or_host_body') = 3326 AND
    count(*) FILTER (WHERE text_route = 'verified_med_under_article_alias') = 4 AND
    count(*) FILTER (WHERE text_route IN ('publisher_article_abstract',
        'publisher_issue_abstract', 'publisher_first_page_summary',
        'indexed_text_with_publisher_concordance')) = 40 AND
    count(DISTINCT acquisition_doi) = 3389
FROM key_text_routes;

-- Each row counts its distinct originals independently. An original may have
-- different field citations on both sides of this coverage comparison.
CREATE TEMP VIEW text_coverage AS
SELECT k.covered, count(DISTINCT k.doi) AS literal_keys,
       count(DISTINCT k.acquisition_doi) AS indexed_works, count(*) AS original_doi_pairs,
       count(DISTINCT l.ordinal) AS originals, sum(l.sole_or_all) AS qualified_pairs,
       count(DISTINCT l.ordinal) FILTER (WHERE l.sole_or_all = 1) AS qualified_originals,
       count(l.census_role) AS census_pairs,
       count(DISTINCT l.ordinal) FILTER (WHERE l.census_role IS NOT NULL) AS census_originals,
       count(*) FILTER (WHERE l.sole_or_all = 1 AND l.census_role IS NOT NULL) AS qualified_census_pairs
FROM lookup AS l JOIN key_text_routes AS k ON k.doi = l.doi
GROUP BY k.covered;

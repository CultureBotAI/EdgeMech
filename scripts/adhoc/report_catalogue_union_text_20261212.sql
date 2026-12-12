-- Task197 follow-up, 2026-12-12. Read-only SQLite report for available text.
-- Authenticate the seven-map DB, works-3390.tsv and the preceding overlap TSV
-- first. Import the TSVs with headers into temp.works and temp.additions.
-- :mode=pilot reports the single addition. Full includes all seven old maps.
.bail on
CREATE UNIQUE INDEX temp.work_doi ON works(doi);
CREATE UNIQUE INDEX temp.added_ordinal ON additions(ordinal);
CREATE TEMP TABLE checked(ok INTEGER NOT NULL CHECK(ok=1));
INSERT INTO checked VALUES (
  (SELECT count(*)=3390 FROM works)
  AND NOT EXISTS (SELECT 1 FROM works WHERE acquisition_doi IS NULL OR acquisition_doi=''
                  OR text_route IS NULL OR text_route NOT IN
                  ('exact_med_or_host_body','indexed_text_with_publisher_concordance',
                   'publisher_article_abstract','publisher_deposited_crossref_abstract',
                   'publisher_first_page_summary','publisher_issue_abstract',
                   'verified_med_under_article_alias','outside_verified_text'))
  AND NOT EXISTS (SELECT 1 FROM works GROUP BY acquisition_doi
                  HAVING min(text_route='outside_verified_text')!=max(text_route='outside_verified_text'))
  AND (SELECT count(*)=1 FROM additions WHERE ordinal='5978058'
       AND doi='10.1099/ijsem.0.004332' AND attribution='unique_source_field'
       AND row_sha256='f267f9300531dd01948e8f181a05fe804a9a8d43c91be4aa3f08aa6c0e5f5f07')
  AND (SELECT CASE :mode WHEN 'pilot' THEN count(*)=1 WHEN 'full' THEN count(*)=833
              AND sum(attribution='unique_source_field')=817
              AND sum(attribution='alternative_fields_different_numbered_sources')=16
              ELSE 0 END FROM additions)
  AND NOT EXISTS (SELECT 1 FROM additions AS a LEFT JOIN works AS w USING(doi)
                  LEFT JOIN main.originals AS o ON o.ordinal=CAST(a.ordinal AS INTEGER)
                  WHERE w.doi IS NULL OR o.ordinal IS NOT NULL
                  OR a.census_role_791 IS NOT '' OR a.pair_in_seven IS NOT '0'
                  OR a.original_in_seven IS NOT '0' OR a.key_in_seven IS NOT '1')
);
CREATE TEMP TABLE combined AS
SELECT p.ordinal,p.doi,q.sole_or_all AS qualified
FROM main.pairs AS p JOIN main.qualities AS q USING(quality_id) WHERE :mode='full'
UNION ALL
SELECT CAST(ordinal AS INTEGER),doi,attribution='unique_source_field' FROM additions;
CREATE UNIQUE INDEX temp.combined_pair ON combined(ordinal,doi);
INSERT INTO checked VALUES (
  (SELECT CASE :mode WHEN 'full' THEN count(*)=373145 ELSE count(*)=1 END FROM combined)
  AND NOT EXISTS (SELECT 1 FROM combined AS c LEFT JOIN works AS w USING(doi) WHERE w.doi IS NULL)
);
SELECT text_route!='outside_verified_text' AS has_text,count(DISTINCT c.doi) AS literal_keys,
       count(DISTINCT w.acquisition_doi) AS acquisition_works,count(*) AS original_doi_pairs,
       count(DISTINCT c.ordinal) AS originals,sum(c.qualified) AS qualified_pairs,
       count(DISTINCT CASE WHEN c.qualified THEN c.ordinal END) AS qualified_originals
FROM combined AS c JOIN works AS w USING(doi)
GROUP BY has_text ORDER BY has_text DESC;

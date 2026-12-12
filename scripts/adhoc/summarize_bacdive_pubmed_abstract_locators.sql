-- EdgeMech BacDive bibliography, 2026-12-12. Run from the private output directory.
-- Join the generated locators to the frozen v10 residual and report the measured units.
CREATE TEMP TABLE verified_sources AS SELECT CASE
    WHEN (SELECT sha256(content) FROM read_text('locators.tsv')) =
        '7f78d7652f00aec75c7e29ba71fd7fe40f35eb9566635312bb5590c8eb82d9f2'
    AND (SELECT sha256(content) FROM read_text(
        '../v10-unresolved-position-source-partition-20261212/positions.tsv')) =
        'bab2215a34108fc5ce92ba1561e3fc7e286a58e0bcb1ec13d3ba01896e5c90bf'
    THEN true ELSE error('Expected the complete verified locator and v10 residual files')
END AS verified;
CREATE TEMP VIEW locators AS
SELECT * FROM read_csv('locators.tsv', delim = '\t', header = true, all_varchar = true);
CREATE TEMP VIEW residual AS
SELECT pmid, record_pointer, item_pointer FROM read_csv(
    '../v10-unresolved-position-source-partition-20261212/positions.tsv',
    delim = '\t', header = true, all_varchar = true
);
CREATE TEMP VIEW located AS
SELECT * FROM locators WHERE abstract_nonblank = '1';
CREATE TEMP VIEW located_residual AS
SELECT located.* FROM located SEMI JOIN residual USING (pmid, record_pointer, item_pointer);
CREATE TEMP VIEW outside_archive AS
SELECT residual.* FROM residual ANTI JOIN locators USING (pmid, record_pointer, item_pointer);
CREATE TEMP VIEW case_pairs AS
SELECT pmid, item_pointer, unnest(string_split(case_ordinals_in_saved_779_comparison, ',')) AS ordinal
FROM located;
SELECT
    (SELECT count(DISTINCT pmid) FROM located) AS pmids_with_abstract_fields,
    (SELECT count(*) FROM located) AS native_positions,
    (SELECT count(DISTINCT pmid) FROM located_residual) AS v10_unresolved_pmids_with_abstracts,
    (SELECT count(*) FROM located_residual) AS v10_unresolved_positions_with_abstracts,
    (SELECT count(DISTINCT pmid) FROM outside_archive) AS v10_residual_pmids_outside_archive,
    (SELECT count(*) FROM outside_archive) AS v10_residual_positions_outside_archive,
    (SELECT count(DISTINCT ordinal) FROM case_pairs) AS cases_in_saved_779_comparison,
    (SELECT count(DISTINCT item_pointer) FROM case_pairs) AS same_record_items_at_779,
    (SELECT count(*) FROM case_pairs) AS same_record_case_item_pairs_at_779
FROM verified_sources WHERE verified;

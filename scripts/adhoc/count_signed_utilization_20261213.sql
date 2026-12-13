-- Count paired, opposing release assay calls, source roles and dated case coverage.
-- Used by count_signed_utilization_20261213.py. All physical projections stay local.
CREATE INDEX signed_by_assay ON signed(s,c,a,sign);
CREATE INDEX cites_by_original ON cites(o,doi);
CREATE TABLE conflict AS
    SELECT s,c,a FROM signed GROUP BY s,c,a HAVING min(sign)<>max(sign);
CREATE UNIQUE INDEX conflict_key ON conflict(s,c,a);
CREATE TABLE opposed AS
    SELECT signed.* FROM conflict JOIN signed USING(s,c,a);
CREATE UNIQUE INDEX opposed_ordinal ON opposed(o);
CREATE TABLE cited AS
    SELECT cites.* FROM opposed JOIN cites USING(o);
CREATE TABLE work_pair AS
    SELECT DISTINCT o,doi FROM cited;
CREATE UNIQUE INDEX work_pair_key ON work_pair(o,doi);
CREATE TABLE field_pair AS
    SELECT v.ordinal AS o, v.doi, v.sole_or_all AS qualified, v.qualification
    FROM opposed JOIN field.lookup v ON opposed.o=v.ordinal;
CREATE UNIQUE INDEX field_pair_key ON field_pair(o,doi);
CREATE TEMP VIEW population AS SELECT
    (SELECT count(*) FROM signed) AS eligible_originals,
    (SELECT count(*) FROM conflict) AS opposed_combinations,
    (SELECT count(DISTINCT s) FROM conflict) AS affected_strain_ids,
    (SELECT count(DISTINCT c) FROM conflict) AS affected_chemical_ids,
    count(*) AS opposed_physical_originals,
    count(*) FILTER (WHERE sign='+') AS positive_originals,
    count(*) FILTER (WHERE sign='-') AS negative_originals
    FROM opposed;
CREATE TEMP VIEW citation AS SELECT
    count(*) AS literal_doi_mentions,
    count(*) FILTER(WHERE form='typed') AS typed_mentions,
    count(*) FILTER(WHERE form='resolver') AS resolver_mentions,
    count(*) FILTER(WHERE form='bare') AS bare_mentions,
    count(DISTINCT o) AS originals_with_literal_doi,
    count(DISTINCT literal) AS distinct_literal_spellings,
    count(DISTINCT doi) AS distinct_lowercase_keys,
    (SELECT count(*) FROM work_pair) AS distinct_original_key_pairs
    FROM cited;
CREATE TEMP VIEW field_role AS
    SELECT 'release_literal_and_qualified' AS role, count(*) AS pairs,
           count(DISTINCT w.o) AS originals, count(DISTINCT w.doi) AS keys
    FROM work_pair w JOIN field_pair f USING(o,doi) WHERE qualified=1
    UNION ALL
    SELECT 'release_literal_and_nonqualifying', count(*), count(DISTINCT w.o), count(DISTINCT w.doi)
    FROM work_pair w JOIN field_pair f USING(o,doi) WHERE qualified=0
    UNION ALL
    SELECT 'release_literal_without_map_pair', count(*), count(DISTINCT w.o), count(DISTINCT w.doi)
    FROM work_pair w LEFT JOIN field_pair f USING(o,doi) WHERE f.o IS NULL
    UNION ALL
    SELECT 'qualified_field_without_release_literal', count(*), count(DISTINCT f.o), count(DISTINCT f.doi)
    FROM field_pair f LEFT JOIN work_pair w USING(o,doi) WHERE w.o IS NULL AND qualified=1
    UNION ALL
    SELECT 'nonqualifying_field_without_release_literal', count(*), count(DISTINCT f.o), count(DISTINCT f.doi)
    FROM field_pair f LEFT JOIN work_pair w USING(o,doi) WHERE w.o IS NULL AND qualified=0;
CREATE TEMP VIEW qualifications AS
    SELECT qualification, qualified, w.o IS NOT NULL AS release_literal, count(*) AS pairs,
           count(DISTINCT f.o) AS originals, count(DISTINCT f.doi) AS keys
    FROM field_pair f LEFT JOIN work_pair w USING(o,doi)
    GROUP BY qualification,qualified,w.o IS NOT NULL ORDER BY qualification,qualified,release_literal;
CREATE TEMP VIEW review AS
    WITH cohorts AS (SELECT DISTINCT cutoff FROM ledger),
         joined AS (SELECT ledger.*,s,c,a,sign FROM opposed JOIN ledger USING(o)),
         groups AS (
             SELECT cutoff,s,c,a,max(authored) AS any_author,
                    count(DISTINCT CASE WHEN authored THEN sign END) AS authored_signs
             FROM joined GROUP BY cutoff,s,c,a
         )
    SELECT cutoff, (SELECT count(*) FROM ledger l WHERE l.cutoff=cohorts.cutoff) AS ledger_total,
           (SELECT sum(authored) FROM ledger l WHERE l.cutoff=cohorts.cutoff) AS ledger_authored,
           (SELECT count(*) FROM joined j WHERE j.cutoff=cohorts.cutoff) AS documented_originals,
           (SELECT count(*) FROM joined j WHERE j.cutoff=cohorts.cutoff AND authored) AS authored_originals,
           (SELECT count(*) FROM groups g WHERE g.cutoff=cohorts.cutoff) AS documented_combinations,
           (SELECT count(*) FROM groups g WHERE g.cutoff=cohorts.cutoff AND any_author) AS authored_combinations,
           (SELECT count(*) FROM groups g WHERE g.cutoff=cohorts.cutoff AND authored_signs=2)
              AS both_signs_individually_authored
    FROM cohorts ORDER BY cutoff;
CREATE TEMP VIEW assay_counts AS
    SELECT a AS assay, (SELECT count(*) FROM conflict c WHERE c.a=opposed.a) AS combinations,
           count(*) AS physical_originals FROM opposed GROUP BY a ORDER BY a;

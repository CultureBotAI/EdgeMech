-- Independently compare emitted pairs against the source joins for EdgeMech #321, 2026-12-12.
-- Run sqlite3 :memory: on this file from a private directory containing the named inputs.
-- holdings.tsv and catalogue.tsv have headers; the four-column census.tsv has none.
.bail on
.mode tabs
ATTACH DATABASE 'file:source.sqlite?mode=ro' AS src;
.import holdings.tsv holding
.import catalogue.tsv cat
.import pairs.tsv returned
CREATE TABLE census(ordinal INTEGER PRIMARY KEY, occurrence_id TEXT, row_sha256 TEXT, role TEXT);
.import census.tsv census

CREATE TEMP TABLE held AS
SELECT doi FROM holding WHERE measurement IN ('native','native_and_external') AND
                              (m1_body='1' OR m5_body='1');
CREATE UNIQUE INDEX held_doi ON held(doi);
CREATE TEMP TABLE expected AS
WITH eligible AS (
    SELECT p.doi, p.ordinal, p.occurrence_id, p.row_sha256, p.family, p.qualification
      FROM src.lookup AS p JOIN held USING (doi) WHERE p.sole_or_all=1
    UNION ALL
    SELECT c.doi, CAST(c.ordinal AS INTEGER), c.occurrence_id, c.row_sha256,
           'catalogue level one', c.attribution
      FROM cat AS c JOIN held USING (doi) WHERE c.attribution='unique_source_field'
)
SELECT e.doi, CAST(e.ordinal AS TEXT) AS ordinal, e.occurrence_id, e.row_sha256,
       e.family, e.qualification, coalesce(c.role,'outside') AS census
  FROM eligible AS e LEFT JOIN census AS c USING(ordinal,occurrence_id,row_sha256);
CREATE UNIQUE INDEX expected_record ON expected(doi,ordinal);
CREATE UNIQUE INDEX returned_record ON returned(doi,ordinal);
CREATE TEMP TABLE missing AS SELECT * FROM expected EXCEPT SELECT * FROM returned;
CREATE TEMP TABLE extra AS SELECT * FROM returned EXCEPT SELECT * FROM expected;
CREATE TEMP TABLE result(value INTEGER CHECK (value=0));
INSERT INTO result VALUES ((SELECT count(*) FROM missing)), ((SELECT count(*) FROM extra));
.headers on
SELECT (SELECT count(*) FROM held) AS held, count(DISTINCT doi) AS qualified_dois,
       count(*) AS qualified_pairs, count(DISTINCT ordinal) AS originals,
       count(DISTINCT CASE WHEN census != 'outside' THEN ordinal END) AS enrolled,
       (SELECT count(*) FROM missing) AS missing, (SELECT count(*) FROM extra) AS extra
  FROM expected;

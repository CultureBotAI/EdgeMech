-- Count shared release identities and same-record deposit citation context.
-- Inputs: the caller's residual TSV table and an attached deposit lookup.
-- Output: aggregate counts for one control or the complete residual. 2026-12-12.
-- Run with sqlite3 -bail :memory:. Import a header-bearing TSV as "residual"
-- and attach the read-only lookup as "deposit". For a control, bind both
-- :residual_ordinal and :deposit_ordinal. Leave both NULL for the full join.
-- The lookup's witnesses are authenticated by the caller before loading.
CREATE TEMP TABLE context_mode (paired INTEGER NOT NULL CHECK(paired = 1));
INSERT INTO context_mode VALUES (
    (:residual_ordinal IS NULL) = (:deposit_ordinal IS NULL)
);
CREATE TEMP TABLE residual_rows (
    ordinal INTEGER NOT NULL UNIQUE CHECK (ordinal > 0),
    input_ordinal TEXT NOT NULL CHECK (input_ordinal = CAST(ordinal AS TEXT)),
    occurrence_id TEXT, release_row_sha256 TEXT, record_id TEXT, pointer TEXT
);
INSERT INTO residual_rows
SELECT CAST(ordinal AS INTEGER), ordinal, occurrence_id, release_row_sha256,
       CAST(bacdive_record_id AS TEXT) AS record_id, raw_record_pointer AS pointer
FROM residual
WHERE disposition = 'residual'
  AND (:residual_ordinal IS NULL OR CAST(ordinal AS INTEGER) = :residual_ordinal);
CREATE INDEX residual_record ON residual_rows(record_id, pointer);

CREATE TEMP TABLE qualified_deposits AS
WITH candidates AS (
    SELECT f.ordinal, f.doi,
           CAST(json_extract(j.value,'$.bacdive_id') AS TEXT) AS record_id,
           json_extract(j.value,'$.field') AS field
    FROM deposit.deposit_fields AS f JOIN deposit.originals AS o USING (ordinal)
    JOIN json_each(f.witnesses) AS j
    WHERE f.qualified = 1 AND json_extract(j.value,'$.qualified') = 1
      AND typeof(f.doi) = 'text' AND length(trim(f.doi)) > 0
      AND (:deposit_ordinal IS NULL OR f.ordinal = :deposit_ordinal)
)
SELECT DISTINCT ordinal, doi, record_id,
       substr(field,1,instr(substr(field,2),'/')) AS pointer
FROM candidates
WHERE substr(field,1,1) = '/' AND instr(substr(field,2),'/') > 1;
CREATE INDEX qualified_record ON qualified_deposits(record_id, pointer);

CREATE TEMP TABLE matched_witnesses AS
SELECT DISTINCT d.ordinal, d.record_id, d.pointer, d.doi FROM qualified_deposits AS d
JOIN (SELECT DISTINCT record_id, pointer FROM residual_rows) AS r USING(record_id, pointer);
CREATE TEMP TABLE contextual_pairs AS
SELECT DISTINCT r.ordinal, r.record_id, m.doi FROM residual_rows AS r
JOIN (SELECT DISTINCT record_id, pointer, doi FROM matched_witnesses) AS m
    USING(record_id, pointer);

SELECT (SELECT count(*) FROM residual_rows) AS residual_originals,
       (SELECT count(*) FROM deposit.originals
        WHERE :deposit_ordinal IS NULL OR ordinal = :deposit_ordinal) AS deposit_originals,
       (SELECT count(*) FROM residual_rows AS r JOIN deposit.originals AS o USING(ordinal)
        WHERE :deposit_ordinal IS NULL OR o.ordinal = :deposit_ordinal) AS shared_ordinals,
       (SELECT count(*) FROM residual_rows AS r JOIN deposit.originals AS o
          ON r.ordinal = o.ordinal AND r.occurrence_id = o.occurrence_id
         AND r.release_row_sha256 = o.row_sha256
        WHERE :deposit_ordinal IS NULL OR o.ordinal = :deposit_ordinal) AS shared_triples,
       (SELECT count(DISTINCT ordinal) FROM matched_witnesses) AS contributing_deposit_originals,
       count(*) AS same_record_pairs, count(DISTINCT ordinal) AS same_record_originals,
       count(DISTINCT record_id) AS same_record_ids, count(DISTINCT doi) AS deposit_dois
FROM contextual_pairs;

-- Task197 follow-up, 2026-12-12. Run read-only on the pinned seven-map SQLite.
-- Bind :family to the pilot or full JSON, :cases to the 791 index and :mode
-- to pilot or full. Authenticate their bytes separately. Output is one row
-- per physical original and possible work, including held alternatives.
.bail on
CREATE TEMP TABLE family_document AS SELECT json(CAST(readfile(:family) AS TEXT)) AS doc;
CREATE TEMP TABLE field_cases AS
SELECT json_extract(r.value,'$.ordinal') AS ordinal,
       json_extract(r.value,'$.occurrence_id') AS occurrence_id,
       json_extract(r.value,'$.row_sha256') AS row_sha256,
       json_extract(r.value,'$.source_status') AS attribution,
       r.value AS witness
FROM family_document, json_each(doc,'$.rows') AS r;
CREATE UNIQUE INDEX temp.field_case_ordinal ON field_cases(ordinal);
CREATE TEMP TABLE field_pairs AS
SELECT f.ordinal, d.value AS doi
FROM field_cases AS f, json_each(f.witness,'$.doi_keys') AS d;
CREATE UNIQUE INDEX temp.field_pair ON field_pairs(ordinal,doi);
CREATE TEMP TABLE current_cases AS
SELECT json_extract(value,'$.ordinal') AS ordinal,
       json_extract(value,'$.occurrence_id') AS occurrence_id,
       json_extract(value,'$.row_sha256') AS row_sha256,
       json_extract(value,'$.census_role') AS census_role
FROM json_each(CAST(readfile(:cases) AS TEXT),'$.originals');
CREATE UNIQUE INDEX temp.current_case_ordinal ON current_cases(ordinal);
CREATE TEMP TABLE verified(ok INTEGER NOT NULL CHECK(ok=1));
INSERT INTO verified VALUES (
  (SELECT count(*)=791 FROM current_cases)
  AND (SELECT count(*)=372312 FROM main.pairs)
  AND (SELECT count(*)=1 FROM field_cases WHERE ordinal=5978058
       AND row_sha256='f267f9300531dd01948e8f181a05fe804a9a8d43c91be4aa3f08aa6c0e5f5f07'
       AND attribution='unique_source_field')
  AND (SELECT count(*)=1 FROM field_pairs WHERE ordinal=5978058 AND doi='10.1099/ijsem.0.004332')
  AND (SELECT CASE :mode WHEN 'pilot' THEN json_extract(doc,'$.original_count')=1
                  AND (SELECT count(*) FROM field_cases)=1
              WHEN 'full' THEN json_extract(doc,'$.original_count')=24229
                  AND (SELECT count(*) FROM field_cases WHERE attribution='unique_source_field')=817
                  AND (SELECT count(*) FROM field_cases WHERE attribution='alternative_fields_different_numbered_sources')=16
                  AND (SELECT count(*) FROM field_cases)=833
              ELSE 0 END FROM family_document)
  AND NOT EXISTS (SELECT 1 FROM field_cases AS f JOIN main.originals AS o USING(ordinal)
                  WHERE f.occurrence_id IS NOT o.occurrence_id OR f.row_sha256 IS NOT o.row_sha256)
  AND NOT EXISTS (SELECT 1 FROM field_cases AS f JOIN current_cases AS c USING(ordinal)
                  WHERE f.occurrence_id IS NOT c.occurrence_id OR f.row_sha256 IS NOT c.row_sha256)
);
SELECT f.ordinal,f.occurrence_id,f.row_sha256,p.doi,f.attribution,
       EXISTS(SELECT 1 FROM main.originals AS o WHERE o.ordinal=f.ordinal) AS original_in_seven,
       EXISTS(SELECT 1 FROM main.pairs AS m WHERE m.ordinal=p.ordinal AND m.doi=p.doi) AS pair_in_seven,
       EXISTS(SELECT 1 FROM main.pairs AS m WHERE m.doi=p.doi) AS key_in_seven,
       COALESCE(c.census_role,'') AS census_role_791
FROM field_cases AS f JOIN field_pairs AS p USING(ordinal)
LEFT JOIN current_cases AS c USING(ordinal)
ORDER BY f.ordinal,p.doi;

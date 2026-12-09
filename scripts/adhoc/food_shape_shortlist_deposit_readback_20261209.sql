-- Verify six previously selected records' deposit identifiers, 2026-12-09.
-- Input is the authenticated #383 accession projection; parameter 1 is a JSON
-- array of the selected raw record indices. The result contains identity data only.
SELECT record_index, encoded AS raw_collection_identifier_encoded
FROM tokens
WHERE record_index IN (SELECT value FROM json_each(?1))
ORDER BY record_index, encoded;

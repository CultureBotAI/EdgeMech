-- Read a named corroborating BacDive record's original DOI spans for GTDB review.
-- Input is the December 9 read-only catalog and one :bacdive_id parameter.
-- Output preserves the source field and occurrence offsets for every typed role.
SELECT r.bacdive_id, d.record_index, d.pointer, d.role, d.raw_token,
       d.start_char, d.end_char, d.normalized_doi, d.reference_pointer, d.reference_id
FROM records AS r
JOIN doi_occurrences AS d USING (record_index)
WHERE r.bacdive_id = :bacdive_id
ORDER BY d.record_index, d.pointer, d.start_char, d.end_char;

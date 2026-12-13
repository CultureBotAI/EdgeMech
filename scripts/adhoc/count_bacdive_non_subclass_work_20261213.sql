-- Report literal DOI-key coverage after excluding the exact subclass predicate.
-- EdgeMech, 2026-12-13. Inputs are contract-bound by the calling evidence packet:
-- work_keys(doi, eligible_originals, enrolled), work_record(doi, bacdive_id,
-- eligible_originals, enrolled), bridge(bacdive_id, ordinal, occurrence_id),
-- census(ordinal, occurrence_id) and excluded(ordinal). For a one-work pilot
-- select the same DOI in both key and record inputs. The bridge may contain
-- multiple source locators for a single physical original. Excluded ordinals
-- come from the actual release predicate, independently of the source of a row.
-- Read by_work, by_record and physical_counts after successful validation.
CREATE TEMP TABLE physical AS
SELECT DISTINCT b.bacdive_id, b.ordinal, b.occurrence_id
FROM bridge b SEMI JOIN work_record w USING (bacdive_id);

SELECT CASE WHEN
    (SELECT count(doi) = count(*) AND count(DISTINCT doi) = count(*) FROM work_keys)
    AND (SELECT count(*) = count(DISTINCT (doi, bacdive_id))
         AND count(doi) = count(*) AND count(bacdive_id) = count(*) FROM work_record)
    AND NOT EXISTS (SELECT doi FROM work_record EXCEPT SELECT doi FROM work_keys)
    AND (SELECT count(*) = count(DISTINCT ordinal) FROM excluded)
    AND (SELECT count(*) = count(DISTINCT ordinal)
         AND count(*) = count(DISTINCT occurrence_id) FROM census)
    AND (SELECT count(*) = count(DISTINCT ordinal)
         AND count(*) = count(DISTINCT occurrence_id) FROM physical)
    AND NOT EXISTS (SELECT 1 FROM physical p JOIN census c USING (ordinal)
                    WHERE p.occurrence_id <> c.occurrence_id)
    AND NOT EXISTS (SELECT 1 FROM physical p JOIN census c USING (occurrence_id)
                    WHERE p.ordinal <> c.ordinal)
THEN true ELSE error('Inconsistent work, record, ordinal or occurrence identity') END;

CREATE TEMP TABLE counted AS
SELECT p.*, e.ordinal IS NULL AS retained, c.ordinal IS NOT NULL AS documented
FROM physical p LEFT JOIN excluded e USING (ordinal) LEFT JOIN census c USING (ordinal);

CREATE TEMP TABLE by_record AS
SELECT bacdive_id, count(*) AS original_count,
       count(*) FILTER (WHERE documented) AS documented_count,
       count(*) FILTER (WHERE retained) AS retained_count,
       count(*) FILTER (WHERE retained AND documented) AS retained_documented
FROM counted GROUP BY bacdive_id;

SELECT CASE WHEN NOT EXISTS (
    SELECT 1 FROM work_record w LEFT JOIN by_record r USING (bacdive_id)
    WHERE r.bacdive_id IS NULL
       OR w.eligible_originals IS DISTINCT FROM r.original_count
       OR w.enrolled IS DISTINCT FROM r.documented_count
) THEN true ELSE error('Unfiltered work-record population differs from the source index') END;

CREATE TEMP TABLE by_work AS
SELECT k.doi, count(w.bacdive_id) AS all_records,
       count(w.bacdive_id) FILTER (WHERE r.retained_count > 0) AS retained_records,
       coalesce(sum(r.original_count), 0)::BIGINT AS all_originals,
       coalesce(sum(r.retained_count), 0)::BIGINT AS retained_originals,
       coalesce(sum(r.documented_count), 0)::BIGINT AS all_documented,
       coalesce(sum(r.retained_documented), 0)::BIGINT AS retained_documented
FROM work_keys k LEFT JOIN work_record w USING (doi) LEFT JOIN by_record r USING (bacdive_id)
GROUP BY k.doi;

SELECT CASE WHEN NOT EXISTS (
    SELECT 1 FROM by_work w JOIN work_keys k USING (doi)
    WHERE w.all_originals IS DISTINCT FROM k.eligible_originals
       OR w.all_documented IS DISTINCT FROM k.enrolled
) THEN true ELSE error('Unfiltered work count differs from the source index') END;

CREATE TEMP TABLE physical_counts AS
SELECT count(*) AS linked_originals, count(DISTINCT ordinal) AS distinct_ordinals,
       count(DISTINCT occurrence_id) AS distinct_occurrence_ids,
       count(*) FILTER (WHERE retained) AS retained_originals,
       count(*) FILTER (WHERE documented) AS linked_census_originals,
       count(*) FILTER (WHERE retained AND documented) AS retained_census_originals
FROM counted;

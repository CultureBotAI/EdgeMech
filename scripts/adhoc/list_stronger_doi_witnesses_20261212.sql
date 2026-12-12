-- Select same-record alternatives for DOIs whose existing witness has less
-- than sole/all source-position support. EdgeMech #321, 2026-12-12.
SELECT doi, bacdive_id, raw_record_index, route, selected_ordinal, exact_source,
       exact_qualification, alternative_ordinal, alternative_occurrence_id,
       alternative_row_sha256, alternative_qualification
FROM comparison
WHERE alternative_sole_or_all='1' AND coalesce(exact_sole_or_all,'') <> '1'
ORDER BY doi;

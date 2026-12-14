-- September 2026 BacDive lookup, built 2026-12-14 from the sealed tables.
-- Membership and citation evidence retain their separate dated units.
CREATE VIEW record_position_context AS
SELECT l.ordinal,l.occurrence_id,l.locator_roles,p.*
FROM record_locators l JOIN native_positions p USING(bacdive_id);

CREATE VIEW unresolved_context AS
SELECT * FROM record_position_context WHERE doi IS NULL;

CREATE TEMP TABLE invalid AS
SELECT 'unresolved position identity' AS reason WHERE EXISTS (
    (SELECT data_line,bacdive_id,pointer,native_role,pmid FROM native_positions WHERE doi IS NULL
     EXCEPT ALL
     SELECT native_data_line::BIGINT,bacdive_id::BIGINT,item_pointer,native_role,pmid
     FROM unresolved_source_reports)
    UNION ALL
    (SELECT native_data_line::BIGINT,bacdive_id::BIGINT,item_pointer,native_role,pmid
     FROM unresolved_source_reports EXCEPT ALL
     SELECT data_line,bacdive_id,pointer,native_role,pmid FROM native_positions WHERE doi IS NULL)
)
UNION ALL
SELECT 'one ordinal maps to multiple occurrences' WHERE EXISTS (
    SELECT ordinal FROM (
       SELECT ordinal,occurrence_id FROM record_locators UNION
       SELECT ordinal,occurrence_id FROM field_citations
    ) GROUP BY ordinal HAVING count(*)>1)
UNION ALL
SELECT 'duplicated field pair' WHERE EXISTS (
    SELECT ordinal,literal_doi FROM field_citations GROUP BY ALL HAVING count(*)>1)
UNION ALL
SELECT 'missing indexed article' WHERE EXISTS (
    SELECT 1 FROM native_positions WHERE doi IS NOT NULL AND indexed_work IS NULL);
SELECT CASE WHEN count(*)=0 THEN true ELSE error(string_agg(reason,', ')) END FROM invalid;

CREATE VIEW coverage_summary AS
WITH per_record AS (
    SELECT bacdive_id, count(*) AS n_positions, count(doi) AS n_assigned,
           count(*)-count(doi) AS n_unresolved FROM native_positions GROUP BY bacdive_id
), per_original AS (
    SELECT ordinal,sum(coalesce(n_assigned,0)) AS n_assigned,
           sum(coalesce(n_unresolved,0)) AS n_unresolved
    FROM record_locators LEFT JOIN per_record USING(bacdive_id) GROUP BY ordinal
)
SELECT (SELECT count(*) FROM ordinal_status) AS physical_ordinals,
       (SELECT count(*) FROM ordinal_status WHERE (status & 3)=3) AS eligible_non_subclass,
       (SELECT count(*) FROM native_positions) AS native_positions,
       (SELECT count(DISTINCT doi) FROM native_positions WHERE raw_doi_spelling IS NOT NULL)
           AS native_literal_doi_keys,
       (SELECT count(DISTINCT doi) FROM native_positions) AS effective_doi_keys,
       (SELECT count(DISTINCT indexed_work) FROM native_positions) AS indexed_works,
       (SELECT count(*) FROM native_positions WHERE doi IS NULL) AS unresolved_positions,
       (SELECT count(*) FROM field_citations) AS qualified_field_pairs,
       count(*) AS originals_with_locator,
       count(*) FILTER (WHERE n_assigned>0) AS originals_with_assigned_positions,
       count(*) FILTER (WHERE n_unresolved>0) AS originals_with_unresolved_positions,
       count(*) FILTER (WHERE n_unresolved>0 AND n_assigned=0) AS originals_with_only_unresolved_positions,
       coalesce(sum(n_assigned),0)::BIGINT AS assigned_position_original_pairs,
       coalesce(sum(n_unresolved),0)::BIGINT AS unresolved_position_original_pairs
FROM per_original;

-- Independently check issue #36's affected occurrences against exact ontology tuples, 2026-12-10.
-- Inputs: views inventory_parts and ontology_keys over the pinned inventory and tuple Parquet.
-- Output: two aggregate rows. Uses raw endpoint metadata and tuple membership.
WITH affected AS (
    SELECT subject, predicate, object, primary_knowledge_source,
        (coalesce(trim(subject_label), '') = '' OR coalesce(trim(subject_category), '') = '') AS subject_gap,
        (coalesce(trim(object_label), '') = '' OR coalesce(trim(object_category), '') = '') AS object_gap
    FROM inventory_parts
    WHERE subject_present_in_nodes AND object_present_in_nodes
        AND (subject_gap OR object_gap)
), classified AS (
    SELECT affected.*, NOT EXISTS (
        SELECT 1 FROM ontology_keys AS k
        WHERE k.subject = affected.subject AND k.predicate = affected.predicate
          AND k.object = affected.object AND k.primary_knowledge_source = affected.primary_knowledge_source
    ) AS eligible
    FROM affected
), by_scope AS (
    SELECT eligible, count(*) AS affected_occurrences, count(*) FILTER (WHERE subject_gap) AS subject_roles,
        count(*) FILTER (WHERE object_gap) AS object_roles FROM classified GROUP BY eligible
), ids AS (
    SELECT eligible, subject AS id FROM classified WHERE subject_gap
    UNION
    SELECT eligible, object AS id FROM classified WHERE object_gap
), distinct_counts AS (
    SELECT eligible, count(*) AS node_count FROM ids GROUP BY eligible
)
SELECT population.eligible, coalesce(affected_occurrences, 0) AS affected_occurrences,
    coalesce(subject_roles, 0) AS subject_roles, coalesce(object_roles, 0) AS object_roles,
    coalesce(node_count, 0) AS distinct_incomplete_node_ids
FROM (VALUES (true), (false)) AS population(eligible)
LEFT JOIN by_scope USING (eligible) LEFT JOIN distinct_counts USING (eligible)
ORDER BY population.eligible DESC;

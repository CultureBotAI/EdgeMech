-- Reproduce the 2026-12-14 compiler-origin / standard indexed-work reading comparison.
-- Inputs are authenticated TSVs loaded as the named relations below. This SQL creates
-- views only. Filter the final view by publication_work for the identical pilot path.
-- The native measure is preserved under its original work spelling for exact rollback.

CREATE TEMP VIEW origin_works AS
SELECT DISTINCT ordinal, occurrence_id, row_sha256, publication_work
FROM origin_sources
WHERE publication_work IS NOT NULL;

CREATE TEMP VIEW indexed_decisions AS
SELECT d.*, coalesce(p.publication_work, d.work) AS reconciled_work
FROM decisions d LEFT JOIN publication_roster p ON p.standard_indexed_members = d.work;

CREATE TEMP VIEW origin_reading_counts AS
SELECT p.publication_work,
    count(DISTINCT p.ordinal) FILTER (WHERE r.flag = 1) AS strict_own,
    count(DISTINCT p.ordinal) FILTER (WHERE r.flag = 0) AS partial_own,
    count(DISTINCT p.ordinal) FILTER (WHERE q.flag = 1) AS strict_anchor,
    count(DISTINCT p.ordinal) FILTER (WHERE q.flag = 0) AS partial_anchor,
    count(DISTINCT p.ordinal) FILTER (WHERE q.abst = 'CONFIRMED_COMPLETE') AS abstract_anchor,
    count(DISTINCT p.ordinal) FILTER (WHERE q.body = 'CONFIRMED_SELECTED_TEXT') AS body_anchor
FROM origin_works p
JOIN compiled_fields a USING (ordinal, occurrence_id, row_sha256)
LEFT JOIN indexed_decisions r ON r.cohort = 'combined' AND r.o = p.ordinal
    AND r.occ = p.occurrence_id AND r.h = p.row_sha256
    AND r.reconciled_work = p.publication_work
LEFT JOIN decisions q ON q.cohort = 'combined' AND q.o = p.ordinal
    AND q.occ = p.occurrence_id AND q.h = p.row_sha256 AND q.work = a.compiler_doi
GROUP BY p.publication_work;

CREATE TEMP VIEW origin_conditional_counts AS
SELECT p.publication_work, count(DISTINCT p.ordinal) AS originals
FROM origin_works p
JOIN conditional_pairs f USING (ordinal, occurrence_id, row_sha256, publication_work)
WHERE f.conditional_1135 = 1 AND f.conditional_type = 'some_matching_fields'
GROUP BY p.publication_work;

CREATE TEMP VIEW compiler_work_reading AS
SELECT p.publication_work,
    s.work,
    coalesce(s.literal_keys, 0) AS literal_keys,
    coalesce(s.registered_keys, 0) AS registered_keys,
    s.literal_dois,
    coalesce(s.direct_field_pairs, 0) AS direct_field_pairs,
    coalesce(s.direct_originals, 0) AS direct_originals,
    coalesce(s.field_literal_keys, 0) AS field_literal_keys,
    coalesce(s.bacdive_originals, 0) AS bacdive_originals,
    coalesce(s.bactotraits_originals, 0) AS bactotraits_originals,
    coalesce(s.cohort, 'combined') AS cohort,
    coalesce(s.reviewed_mapped_pairs, 0) AS reviewed_mapped_pairs,
    coalesce(s.strict_pairs, 0) AS strict_pairs,
    coalesce(s.strict_exact_mapped, 0) AS strict_exact_mapped,
    coalesce(s.strict_complete_abstract, 0) AS strict_complete_abstract,
    coalesce(s.strict_selected_body, 0) AS strict_selected_body,
    coalesce(s.strict_either, 0) AS strict_either,
    coalesce(s.strict_both, 0) AS strict_both,
    coalesce(s.strict_complete_abstract_exact_mapped, 0) AS strict_complete_abstract_exact_mapped,
    coalesce(s.strict_selected_body_exact_mapped, 0) AS strict_selected_body_exact_mapped,
    coalesce(s.partial_pairs, 0) AS partial_pairs,
    coalesce(s.partial_exact_mapped, 0) AS partial_exact_mapped,
    coalesce(s.partial_complete_abstract, 0) AS partial_complete_abstract,
    coalesce(s.partial_selected_body, 0) AS partial_selected_body,
    coalesce(s.dated_strict_complete_abstract, 0) AS dated_strict_complete_abstract,
    coalesce(s.dated_strict_selected_body, 0) AS dated_strict_selected_body,
    coalesce(s.bacdive_strict_pairs, 0) AS bacdive_strict_pairs,
    coalesce(s.bacdive_strict_complete_abstract, 0) AS bacdive_strict_complete_abstract,
    coalesce(s.bacdive_strict_selected_body, 0) AS bacdive_strict_selected_body,
    coalesce(s.separate_mapped_cases, 0) AS separate_mapped_cases,
    coalesce(s.separate_complete_abstract, 0) AS separate_complete_abstract,
    coalesce(s.separate_selected_body, 0) AS separate_selected_body,
    coalesce(s.all_mapped_complete_abstract, 0) AS all_mapped_complete_abstract,
    coalesce(s.all_mapped_selected_body, 0) AS all_mapped_selected_body,
    coalesce(n.eligible_context_originals, 0) AS native_eligible_record_context_originals,
    p.secondary_source_spellings AS compiler_origin_source_spellings,
    p.distinct_compiler_originals AS compiler_origin_originals,
    p.dated_dsmz_number AS compiler_origins_dated_dsmz_number,
    p.dataset_strict AS compiler_origins_dataset_strain_trait_article,
    p.dataset_named_movement_mode AS compiler_origins_dataset_named_movement_mode,
    p.dataset_structure_only AS compiler_origins_dataset_structure_only,
    p.frozen_bibliography AS compiler_origins_same_record_literal_bibliography,
    p.frozen_same_record_number AS compiler_origins_same_record_number,
    p.other_record_number_only AS compiler_origins_other_record_number_only,
    p.separate_strain_bibliography AS compiler_origins_separate_strain_bibliography,
    p.lpsn_dataset_publication AS compiler_origins_lpsn_dataset_publication,
    p.publisher_identity AS compiler_origins_publisher_identity,
    p.exact_MED_abstract AS compiler_origins_with_saved_med_abstract,
    coalesce(f.originals, 0) AS compiler_origins_conditional_same_work,
    coalesce(r.strict_own, 0) AS compiler_origins_strict_same_work,
    coalesce(r.partial_own, 0) AS compiler_origins_partial_same_work,
    coalesce(r.strict_anchor, 0) AS compiler_origins_strict_compilation_review,
    coalesce(r.partial_anchor, 0) AS compiler_origins_partial_compilation_review,
    coalesce(r.abstract_anchor, 0) AS compiler_origins_complete_compilation_abstract,
    coalesce(r.body_anchor, 0) AS compiler_origins_selected_compilation_body
FROM publication_roster p
LEFT JOIN standard_reading s ON s.work = p.standard_indexed_members
LEFT JOIN native_reach n ON n.work = s.work
LEFT JOIN origin_conditional_counts f USING (publication_work)
LEFT JOIN origin_reading_counts r USING (publication_work);

CREATE TEMP VIEW uncertain_compiler_strings AS
SELECT u.ordinal, u.occurrence_id, u.row_sha256, u.source_literal AS unresolved_dsmz_literal,
    u.target_ids AS dsmz_number, b.publication_work AS separate_bibliography_work,
    b.source_pmids AS separate_bibliography_pmid, b.same_record_literal_pointers AS bibliography_pointer
FROM origin_sources u
JOIN origin_sources b USING (ordinal, occurrence_id, row_sha256)
WHERE u.publication_work IS NULL AND u.routes = 'dated_dsmz_number'
    AND b.routes = 'separate_strain_bibliography' AND b.publication_work IS NOT NULL;

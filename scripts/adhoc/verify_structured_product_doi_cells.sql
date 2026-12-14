-- Compare the five appended measures for every cohort and DOI. 2026-12-14.
-- Count candidate overlaps on the physical row and work before aggregating.
CREATE TEMP MACRO tsv(path) AS TABLE SELECT * FROM read_csv(path,header=true,delim='\t');
CREATE TEMP TABLE supplemental AS FROM tsv('{{independent_work_totals}}');
CREATE TEMP TABLE baseline AS FROM tsv('{{signed_roster}}');
CREATE TEMP TABLE extended AS FROM tsv('{{extended_roster}}');
CREATE TEMP TABLE known_candidates AS
 SELECT DISTINCT ordinal,occurrence_id,row_sha256,doi FROM tsv('{{source_candidates}}');

SELECT CASE WHEN EXISTS(SELECT doi FROM baseline EXCEPT SELECT doi FROM extended)
 OR EXISTS(SELECT doi FROM extended EXCEPT SELECT doi FROM baseline)
 OR EXISTS(SELECT doi FROM supplemental EXCEPT SELECT doi FROM baseline)
 OR (SELECT count(*)!=count(DISTINCT doi) FROM baseline)
 OR (SELECT count(*)!=count(DISTINCT doi) FROM supplemental)
 OR (SELECT count(*)!=count(DISTINCT doi) FROM extended)
 THEN error('complete roster keys do not agree') ELSE true END;

CREATE TEMP TABLE adjustments AS
 SELECT p.doi,
  count(*) FILTER (WHERE true AND p.outside_signed=1) AS add_eligible,
  count(*) FILTER (WHERE true AND p.outside_signed=1 AND c.doi IS NOT NULL) AS candidates_eligible,
  count(*) FILTER (WHERE p.mixed=1 AND p.outside_signed=1) AS add_mixed,
  count(*) FILTER (WHERE p.mixed=1 AND p.outside_signed=1 AND c.doi IS NOT NULL) AS candidates_mixed,
  count(*) FILTER (WHERE p.public_m5=1 AND p.outside_signed=1) AS add_public_m5,
  count(*) FILTER (WHERE p.public_m5=1 AND p.outside_signed=1 AND c.doi IS NOT NULL) AS candidates_public_m5,
  count(*) FILTER (WHERE p.registered_m5=1 AND p.outside_signed=1) AS add_registered_m5,
  count(*) FILTER (WHERE p.registered_m5=1 AND p.outside_signed=1 AND c.doi IS NOT NULL) AS candidates_registered_m5
 FROM tsv('{{product_pairs}}') p LEFT JOIN known_candidates c USING (ordinal,occurrence_id,row_sha256,doi)
 GROUP BY p.doi;

CREATE TEMP TABLE comparisons AS
 SELECT e.doi,'eligible' AS cohort,
  e.structured_product_field_agreement_eligible AS reported_total,coalesce(i.structured_pairs,0) AS source_total,
  e.structured_product_additional_to_signed_eligible AS reported_addition,
  coalesce(i.outstanding_additional,0) AS source_addition,
  e.signed_union_with_all_structured_products_eligible AS signed_total,
  b.signed_union_with_ketogluconates_eligible AS previous_signed,
  e.structured_product_additional_to_signed_and_li_candidates_eligible AS inclusive_addition,
  coalesce(a.candidates_eligible,0) AS candidate_overlap,
  e.union_with_all_structured_products_and_li_candidates_eligible AS inclusive_total,
  b.union_with_ketogluconates_and_li_source_candidates_eligible AS previous_inclusive
 FROM extended e JOIN baseline b USING (doi)
 LEFT JOIN supplemental i USING (doi) LEFT JOIN adjustments a USING (doi)
 UNION ALL
 SELECT e.doi,'mixed' AS cohort,
  e.structured_product_field_agreement_mixed AS reported_total,coalesce(i.documented,0) AS source_total,
  e.structured_product_additional_to_signed_mixed AS reported_addition,
  coalesce(a.add_mixed,0) AS source_addition,
  e.signed_union_with_all_structured_products_mixed AS signed_total,
  b.signed_union_with_ketogluconates_mixed AS previous_signed,
  e.structured_product_additional_to_signed_and_li_candidates_mixed AS inclusive_addition,
  coalesce(a.candidates_mixed,0) AS candidate_overlap,
  e.union_with_all_structured_products_and_li_candidates_mixed AS inclusive_total,
  b.union_with_ketogluconates_and_li_source_candidates_mixed AS previous_inclusive
 FROM extended e JOIN baseline b USING (doi)
 LEFT JOIN supplemental i USING (doi) LEFT JOIN adjustments a USING (doi)
 UNION ALL
 SELECT e.doi,'public_m5' AS cohort,
  e.structured_product_field_agreement_public_m5 AS reported_total,coalesce(i.public_m5,0) AS source_total,
  e.structured_product_additional_to_signed_public_m5 AS reported_addition,
  coalesce(a.add_public_m5,0) AS source_addition,
  e.signed_union_with_all_structured_products_public_m5 AS signed_total,
  b.signed_union_with_ketogluconates_public_m5 AS previous_signed,
  e.structured_product_additional_to_signed_and_li_candidates_public_m5 AS inclusive_addition,
  coalesce(a.candidates_public_m5,0) AS candidate_overlap,
  e.union_with_all_structured_products_and_li_candidates_public_m5 AS inclusive_total,
  b.union_with_ketogluconates_and_li_source_candidates_public_m5 AS previous_inclusive
 FROM extended e JOIN baseline b USING (doi)
 LEFT JOIN supplemental i USING (doi) LEFT JOIN adjustments a USING (doi)
 UNION ALL
 SELECT e.doi,'registered_m5' AS cohort,
  e.structured_product_field_agreement_registered_m5 AS reported_total,coalesce(i.registered_m5,0) AS source_total,
  e.structured_product_additional_to_signed_registered_m5 AS reported_addition,
  coalesce(a.add_registered_m5,0) AS source_addition,
  e.signed_union_with_all_structured_products_registered_m5 AS signed_total,
  b.signed_union_with_ketogluconates_registered_m5 AS previous_signed,
  e.structured_product_additional_to_signed_and_li_candidates_registered_m5 AS inclusive_addition,
  coalesce(a.candidates_registered_m5,0) AS candidate_overlap,
  e.union_with_all_structured_products_and_li_candidates_registered_m5 AS inclusive_total,
  b.union_with_ketogluconates_and_li_source_candidates_registered_m5 AS previous_inclusive
 FROM extended e JOIN baseline b USING (doi)
 LEFT JOIN supplemental i USING (doi) LEFT JOIN adjustments a USING (doi);

COPY (WITH checked AS (
 SELECT doi,
  (reported_total IS DISTINCT FROM source_total)::INTEGER
  +(reported_addition IS DISTINCT FROM source_addition)::INTEGER
  +(signed_total IS DISTINCT FROM previous_signed+source_addition)::INTEGER
  +(inclusive_addition IS DISTINCT FROM source_addition-candidate_overlap)::INTEGER
  +(inclusive_total IS DISTINCT FROM previous_inclusive+source_addition-candidate_overlap)::INTEGER
  AS differences
 FROM comparisons
)
SELECT count(DISTINCT doi) AS rows_verified,count(*)*5 AS new_cells_verified,sum(differences) AS unequal_cells,
 CASE WHEN count(*)>0 AND sum(differences)=0 THEN 'PASS' ELSE error('appended source counts differ') END AS verdict
FROM checked) TO '{{outdir}}/verification.tsv' (FORMAT CSV,HEADER,DELIMITER '\t');

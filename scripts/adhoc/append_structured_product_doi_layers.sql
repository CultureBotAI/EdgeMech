-- Extend a complete signed roster with full structured-product evidence and explicit candidate overlaps.
-- Input names are resolved against the digested manifest by run_signed_field_doi_sql.py. 2026-12-14.
CREATE TEMP MACRO tsv(path) AS TABLE SELECT * FROM read_csv(path,header=true,delim='\t');
CREATE TEMP TABLE parent AS SELECT row_number() OVER () AS source_position,* FROM tsv('{{signed_roster}}');
CREATE TEMP TABLE pairs AS SELECT * FROM tsv('{{product_pairs}}');
CREATE TEMP TABLE source_identities AS SELECT * FROM read_csv('{{source_identities}}',header=false,delim='\t',columns={'ordinal':'BIGINT','occurrence_id':'VARCHAR','row_sha256':'VARCHAR','doi':'VARCHAR'});
CREATE TEMP TABLE ph AS FROM tsv('{{memberships}}');
CREATE TEMP TABLE input_checks AS SELECT
 (SELECT count(*) FROM parent) AS full_roster_keys,(SELECT count(DISTINCT doi) FROM parent) AS distinct_keys,
 (SELECT count(*) FROM pairs) AS source_pairs,
 (SELECT count(*) FROM source_identities) AS source_identity_rows,
 (SELECT count(*) FROM (SELECT * FROM source_identities EXCEPT SELECT ordinal,occurrence_id,row_sha256,doi FROM pairs)) AS missing_identities,
 (SELECT count(*) FROM (SELECT ordinal,occurrence_id,row_sha256,doi FROM pairs EXCEPT SELECT * FROM source_identities)) AS extra_identities,
 (SELECT count(*) FROM (SELECT ordinal,doi FROM pairs GROUP BY ALL HAVING count(*)!=1)) AS duplicate_physical_pairs,
 (SELECT count(*) FROM pairs LEFT JOIN parent USING(doi) WHERE parent.doi IS NULL) AS missing_roster_keys,
 (SELECT count(*) FROM pairs p LEFT JOIN ph m ON m.o=p.ordinal AND m.occ=p.occurrence_id AND m.h=p.row_sha256
  WHERE p.mixed IS DISTINCT FROM CAST(m.o IS NOT NULL AS INTEGER)
     OR p.public_m5 IS DISTINCT FROM CASE WHEN m.o IS NULL THEN 0 ELSE m.public_m5 END
     OR p.registered_m5 IS DISTINCT FROM CASE WHEN m.o IS NULL THEN 0 ELSE m.registered_m5 END
     OR (m.o IS NOT NULL AND
         (m.public_m5 IS NULL OR m.public_m5 NOT IN (0,1)
          OR m.registered_m5 IS NULL OR m.registered_m5 NOT IN (0,1)))) AS physical_membership_discrepancies,
 (SELECT count(*) FROM pairs
  WHERE outside_signed IS DISTINCT FROM CAST(prior_signed_layers IS NULL AS INTEGER)
     OR outside_signed_and_li IS DISTINCT FROM CAST(prior_signed_layers IS NULL AND prior_li_role IS NULL AS INTEGER)) AS overlap_discrepancies;
SELECT CASE WHEN full_roster_keys=distinct_keys AND source_pairs=source_identity_rows AND missing_identities+extra_identities+duplicate_physical_pairs+missing_roster_keys+physical_membership_discrepancies+overlap_discrepancies=0 THEN 'verified' ELSE error('input and identity reconciliation failed') END FROM input_checks;
CREATE TEMP TABLE increments AS SELECT doi,
 count(*) FILTER (WHERE true) AS product_eligible,
 count(*) FILTER (WHERE true AND outside_signed=1) AS add_signed_eligible,
 count(*) FILTER (WHERE true AND outside_signed_and_li=1) AS add_signed_and_li_eligible,
 count(*) FILTER (WHERE mixed = 1) AS product_mixed,
 count(*) FILTER (WHERE mixed = 1 AND outside_signed=1) AS add_signed_mixed,
 count(*) FILTER (WHERE mixed = 1 AND outside_signed_and_li=1) AS add_signed_and_li_mixed,
 count(*) FILTER (WHERE public_m5 = 1) AS product_public_m5,
 count(*) FILTER (WHERE public_m5 = 1 AND outside_signed=1) AS add_signed_public_m5,
 count(*) FILTER (WHERE public_m5 = 1 AND outside_signed_and_li=1) AS add_signed_and_li_public_m5,
 count(*) FILTER (WHERE registered_m5 = 1) AS product_registered_m5,
 count(*) FILTER (WHERE registered_m5 = 1 AND outside_signed=1) AS add_signed_registered_m5,
 count(*) FILTER (WHERE registered_m5 = 1 AND outside_signed_and_li=1) AS add_signed_and_li_registered_m5
 FROM pairs GROUP BY doi;
CREATE TEMP TABLE result AS SELECT p.* EXCLUDE(source_position),
 coalesce(product_eligible,0) AS structured_product_field_agreement_eligible,
 coalesce(add_signed_eligible,0) AS structured_product_additional_to_signed_eligible,
 signed_union_with_ketogluconates_eligible+coalesce(add_signed_eligible,0) AS signed_union_with_all_structured_products_eligible,
 coalesce(add_signed_and_li_eligible,0) AS structured_product_additional_to_signed_and_li_candidates_eligible,
 union_with_ketogluconates_and_li_source_candidates_eligible+coalesce(add_signed_and_li_eligible,0) AS union_with_all_structured_products_and_li_candidates_eligible,
 coalesce(product_mixed,0) AS structured_product_field_agreement_mixed,
 coalesce(add_signed_mixed,0) AS structured_product_additional_to_signed_mixed,
 signed_union_with_ketogluconates_mixed+coalesce(add_signed_mixed,0) AS signed_union_with_all_structured_products_mixed,
 coalesce(add_signed_and_li_mixed,0) AS structured_product_additional_to_signed_and_li_candidates_mixed,
 union_with_ketogluconates_and_li_source_candidates_mixed+coalesce(add_signed_and_li_mixed,0) AS union_with_all_structured_products_and_li_candidates_mixed,
 coalesce(product_public_m5,0) AS structured_product_field_agreement_public_m5,
 coalesce(add_signed_public_m5,0) AS structured_product_additional_to_signed_public_m5,
 signed_union_with_ketogluconates_public_m5+coalesce(add_signed_public_m5,0) AS signed_union_with_all_structured_products_public_m5,
 coalesce(add_signed_and_li_public_m5,0) AS structured_product_additional_to_signed_and_li_candidates_public_m5,
 union_with_ketogluconates_and_li_source_candidates_public_m5+coalesce(add_signed_and_li_public_m5,0) AS union_with_all_structured_products_and_li_candidates_public_m5,
 coalesce(product_registered_m5,0) AS structured_product_field_agreement_registered_m5,
 coalesce(add_signed_registered_m5,0) AS structured_product_additional_to_signed_registered_m5,
 signed_union_with_ketogluconates_registered_m5+coalesce(add_signed_registered_m5,0) AS signed_union_with_all_structured_products_registered_m5,
 coalesce(add_signed_and_li_registered_m5,0) AS structured_product_additional_to_signed_and_li_candidates_registered_m5,
 union_with_ketogluconates_and_li_source_candidates_registered_m5+coalesce(add_signed_and_li_registered_m5,0) AS union_with_all_structured_products_and_li_candidates_registered_m5
 FROM parent p LEFT JOIN increments USING(doi) WHERE selected_work()='' OR p.doi=selected_work()
 ORDER BY p.source_position;
SELECT CASE WHEN selected_work()='' OR (SELECT count(*) FROM result)=1 THEN true ELSE error('pilot DOI absent from roster') END;
COPY result TO '{{outdir}}/by-doi.tsv' (FORMAT CSV,HEADER,DELIMITER '\t');
COPY input_checks TO '{{outdir}}/input-checks.tsv' (FORMAT CSV,HEADER,DELIMITER '\t');
COPY (SELECT 'eligible' AS cohort, count(*) AS roster_keys,
 sum(structured_product_field_agreement_eligible) AS structured_pairs,count(*) FILTER(WHERE structured_product_field_agreement_eligible>0) AS structured_keys,
 sum(structured_product_additional_to_signed_eligible) AS added_to_signed_pairs,count(*) FILTER(WHERE structured_product_additional_to_signed_eligible>0) AS added_to_signed_keys,
 sum(signed_union_with_all_structured_products_eligible) AS signed_union_pairs,count(*) FILTER(WHERE signed_union_with_all_structured_products_eligible>0) AS signed_union_keys,
 sum(structured_product_additional_to_signed_and_li_candidates_eligible) AS added_to_candidate_inclusive_pairs,count(*) FILTER(WHERE structured_product_additional_to_signed_and_li_candidates_eligible>0) AS added_to_candidate_inclusive_keys,
 sum(union_with_all_structured_products_and_li_candidates_eligible) AS candidate_inclusive_pairs,count(*) FILTER(WHERE union_with_all_structured_products_and_li_candidates_eligible>0) AS candidate_inclusive_keys
 FROM result
 UNION ALL SELECT 'mixed' AS cohort, count(*) AS roster_keys,
 sum(structured_product_field_agreement_mixed) AS structured_pairs,count(*) FILTER(WHERE structured_product_field_agreement_mixed>0) AS structured_keys,
 sum(structured_product_additional_to_signed_mixed) AS added_to_signed_pairs,count(*) FILTER(WHERE structured_product_additional_to_signed_mixed>0) AS added_to_signed_keys,
 sum(signed_union_with_all_structured_products_mixed) AS signed_union_pairs,count(*) FILTER(WHERE signed_union_with_all_structured_products_mixed>0) AS signed_union_keys,
 sum(structured_product_additional_to_signed_and_li_candidates_mixed) AS added_to_candidate_inclusive_pairs,count(*) FILTER(WHERE structured_product_additional_to_signed_and_li_candidates_mixed>0) AS added_to_candidate_inclusive_keys,
 sum(union_with_all_structured_products_and_li_candidates_mixed) AS candidate_inclusive_pairs,count(*) FILTER(WHERE union_with_all_structured_products_and_li_candidates_mixed>0) AS candidate_inclusive_keys
 FROM result
 UNION ALL SELECT 'public_m5' AS cohort, count(*) AS roster_keys,
 sum(structured_product_field_agreement_public_m5) AS structured_pairs,count(*) FILTER(WHERE structured_product_field_agreement_public_m5>0) AS structured_keys,
 sum(structured_product_additional_to_signed_public_m5) AS added_to_signed_pairs,count(*) FILTER(WHERE structured_product_additional_to_signed_public_m5>0) AS added_to_signed_keys,
 sum(signed_union_with_all_structured_products_public_m5) AS signed_union_pairs,count(*) FILTER(WHERE signed_union_with_all_structured_products_public_m5>0) AS signed_union_keys,
 sum(structured_product_additional_to_signed_and_li_candidates_public_m5) AS added_to_candidate_inclusive_pairs,count(*) FILTER(WHERE structured_product_additional_to_signed_and_li_candidates_public_m5>0) AS added_to_candidate_inclusive_keys,
 sum(union_with_all_structured_products_and_li_candidates_public_m5) AS candidate_inclusive_pairs,count(*) FILTER(WHERE union_with_all_structured_products_and_li_candidates_public_m5>0) AS candidate_inclusive_keys
 FROM result
 UNION ALL SELECT 'registered_m5' AS cohort, count(*) AS roster_keys,
 sum(structured_product_field_agreement_registered_m5) AS structured_pairs,count(*) FILTER(WHERE structured_product_field_agreement_registered_m5>0) AS structured_keys,
 sum(structured_product_additional_to_signed_registered_m5) AS added_to_signed_pairs,count(*) FILTER(WHERE structured_product_additional_to_signed_registered_m5>0) AS added_to_signed_keys,
 sum(signed_union_with_all_structured_products_registered_m5) AS signed_union_pairs,count(*) FILTER(WHERE signed_union_with_all_structured_products_registered_m5>0) AS signed_union_keys,
 sum(structured_product_additional_to_signed_and_li_candidates_registered_m5) AS added_to_candidate_inclusive_pairs,count(*) FILTER(WHERE structured_product_additional_to_signed_and_li_candidates_registered_m5>0) AS added_to_candidate_inclusive_keys,
 sum(union_with_all_structured_products_and_li_candidates_registered_m5) AS candidate_inclusive_pairs,count(*) FILTER(WHERE union_with_all_structured_products_and_li_candidates_registered_m5>0) AS candidate_inclusive_keys
 FROM result )
 TO '{{outdir}}/totals.tsv' (FORMAT CSV,HEADER,DELIMITER '\t');

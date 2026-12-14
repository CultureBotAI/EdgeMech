-- Compare indexed work holdings, corrected reading, physical coverage and article gaps.
-- Input names are resolved against the digested manifest by run_signed_field_doi_sql.py. 2026-12-14.
CREATE TEMP TABLE exact_counts AS SELECT literal,work,count(*) AS eligible,count_if(mixed) AS mixed,count_if(pub) AS pub,count_if(reg) AS reg,
 count_if(exact_strict) AS mixed_strict,count_if(pub_strict) AS pub_strict,count_if(reg_strict) AS reg_strict
 FROM pairs GROUP BY ALL;
CREATE TEMP TABLE wp AS SELECT work,count(DISTINCT literal) AS literal_keys,count(*) AS eligible,count_if(mixed) AS mixed,count_if(pub) AS pub,count_if(reg) AS reg,
 count_if(exact_strict) AS mixed_strict,count_if(pub_strict) AS pub_strict,count_if(reg_strict) AS reg_strict FROM pairs GROUP BY work;
CREATE TEMP TABLE literal_review AS SELECT field_doi AS literal,count_if(strict=1) AS mixed,
 count_if(strict=1 AND public_m5=1) AS pub,count_if(strict=1 AND registered_m5=1) AS reg FROM retained GROUP BY field_doi;
CREATE TEMP TABLE reviews AS SELECT indexed_work,CAST(COLUMNS(* EXCLUDE (indexed_work)) AS BIGINT)
 FROM tsv('{{read_works}}');
CREATE TEMP TABLE physical_readings AS SELECT indexed_work,
 count(*) FILTER (WHERE true AND strict=1 AND true) AS mixed_strict_pairs,
 count(*) FILTER (WHERE true AND strict=1 AND complete_abstract) AS mixed_strict_complete_abstract,
 count(*) FILTER (WHERE true AND strict=1 AND selected_body) AS mixed_strict_selected_body,
 count(*) FILTER (WHERE true AND strict=1 AND (complete_abstract OR selected_body)) AS mixed_strict_either,
 count(*) FILTER (WHERE true AND strict=0 AND true) AS mixed_partial_pairs,
 count(*) FILTER (WHERE true AND strict=0 AND complete_abstract) AS mixed_partial_complete_abstract,
 count(*) FILTER (WHERE true AND strict=0 AND selected_body) AS mixed_partial_selected_body,
 count(*) FILTER (WHERE true AND strict=0 AND (complete_abstract OR selected_body)) AS mixed_partial_either,
 count(*) FILTER (WHERE public_m5=1 AND strict=1 AND true) AS public_m5_strict_pairs,
 count(*) FILTER (WHERE public_m5=1 AND strict=1 AND complete_abstract) AS public_m5_strict_complete_abstract,
 count(*) FILTER (WHERE public_m5=1 AND strict=1 AND selected_body) AS public_m5_strict_selected_body,
 count(*) FILTER (WHERE public_m5=1 AND strict=1 AND (complete_abstract OR selected_body)) AS public_m5_strict_either,
 count(*) FILTER (WHERE public_m5=1 AND strict=0 AND true) AS public_m5_partial_pairs,
 count(*) FILTER (WHERE public_m5=1 AND strict=0 AND complete_abstract) AS public_m5_partial_complete_abstract,
 count(*) FILTER (WHERE public_m5=1 AND strict=0 AND selected_body) AS public_m5_partial_selected_body,
 count(*) FILTER (WHERE public_m5=1 AND strict=0 AND (complete_abstract OR selected_body)) AS public_m5_partial_either,
 count(*) FILTER (WHERE registered_m5=1 AND strict=1 AND true) AS registered_m5_strict_pairs,
 count(*) FILTER (WHERE registered_m5=1 AND strict=1 AND complete_abstract) AS registered_m5_strict_complete_abstract,
 count(*) FILTER (WHERE registered_m5=1 AND strict=1 AND selected_body) AS registered_m5_strict_selected_body,
 count(*) FILTER (WHERE registered_m5=1 AND strict=1 AND (complete_abstract OR selected_body)) AS registered_m5_strict_either,
 count(*) FILTER (WHERE registered_m5=1 AND strict=0 AND true) AS registered_m5_partial_pairs,
 count(*) FILTER (WHERE registered_m5=1 AND strict=0 AND complete_abstract) AS registered_m5_partial_complete_abstract,
 count(*) FILTER (WHERE registered_m5=1 AND strict=0 AND selected_body) AS registered_m5_partial_selected_body,
 count(*) FILTER (WHERE registered_m5=1 AND strict=0 AND (complete_abstract OR selected_body)) AS registered_m5_partial_either
 FROM retained GROUP BY indexed_work;
CREATE TEMP TABLE measured AS UNPIVOT physical_readings ON COLUMNS(* EXCLUDE(indexed_work)) INTO NAME metric VALUE n;
CREATE TEMP TABLE supplied AS UNPIVOT reviews ON COLUMNS(* EXCLUDE(indexed_work)) INTO NAME metric VALUE n;
SELECT CASE WHEN EXISTS (SELECT * FROM measured EXCEPT SELECT * FROM supplied)
 OR EXISTS (SELECT * FROM supplied EXCEPT SELECT * FROM measured)
 OR EXISTS (SELECT indexed_work FROM reviews GROUP BY indexed_work HAVING count(*)!=1)
 THEN error('indexed reading summaries differ from physical reading evidence') ELSE true END;
CREATE TEMP TABLE scope AS SELECT column0 AS doi FROM read_csv('{{native_keys}}',delim='\t',header=false,columns={'column0':'VARCHAR'});
CREATE TEMP TABLE held AS SELECT doi,
 count(DISTINCT object_sha256) FILTER(WHERE host='m5' AND kind IN ('fulltext','pdf')) AS m5_body,
 count(DISTINCT object_sha256) FILTER(WHERE host='m5' AND kind='abstract') AS m5_abstract,
 count(DISTINCT object_sha256) FILTER(WHERE host='m1' AND kind IN ('fulltext','pdf')) AS m1_body,
 count(DISTINCT object_sha256) FILTER(WHERE host='m1' AND kind='abstract') AS m1_abstract
 FROM tsv('{{holdings}}') WHERE state='verified_local_bytes' GROUP BY doi;
CREATE TEMP TABLE lookup AS SELECT c.literal AS literal_doi,c.work AS indexed_doi,wp.literal_keys AS eligible_literal_keys_on_article,
 c.eligible AS literal_eligible_pairs,c.mixed AS literal_pairs_in_mixed,c.pub AS literal_pairs_in_public_m5,c.reg AS literal_pairs_in_registered_m5,
 c.eligible-c.mixed AS literal_pairs_outside_mixed,c.eligible-c.pub AS literal_pairs_outside_public_m5,
 c.mixed_strict AS literal_mapped_strict_mixed,c.pub_strict AS literal_mapped_strict_public_m5,c.reg_strict AS literal_mapped_strict_registered_m5,
 coalesce(lr.mixed,0) AS literal_all_strict_mixed,coalesce(lr.pub,0) AS literal_all_strict_public_m5,coalesce(lr.reg,0) AS literal_all_strict_registered_m5,
 wp.eligible AS article_eligible_pairs,wp.eligible-wp.mixed AS article_pairs_outside_mixed,wp.eligible-wp.pub AS article_pairs_outside_public_m5,
 wp.eligible-wp.mixed_strict AS article_pairs_without_exact_mixed_strict,wp.eligible-wp.pub_strict AS article_pairs_without_exact_public_strict,
 coalesce(r.mixed_strict_pairs,0) AS article_all_strict_mixed,coalesce(r.public_m5_strict_pairs,0) AS article_all_strict_public_m5,
 coalesce(r.registered_m5_strict_pairs,0) AS article_all_strict_registered_m5,
 coalesce(r.mixed_strict_complete_abstract,0) AS article_strict_mixed_read_complete_abstract,coalesce(r.mixed_strict_selected_body,0) AS article_strict_mixed_read_selected_body,
 coalesce(r.public_m5_strict_complete_abstract,0) AS article_strict_public_read_complete_abstract,coalesce(r.public_m5_strict_selected_body,0) AS article_strict_public_read_selected_body,
 coalesce(r.registered_m5_strict_complete_abstract,0) AS article_strict_registered_read_complete_abstract,coalesce(r.registered_m5_strict_selected_body,0) AS article_strict_registered_read_selected_body,
 lit_scope.doi IS NOT NULL AS literal_in_native_host_audit, idx_scope.doi IS NOT NULL AS article_in_native_host_audit,
 coalesce(lh.m1_body,0) AS literal_m1_body_objects,coalesce(ih.m1_body,0) AS article_m1_body_objects,
 coalesce(lh.m5_body,0) AS literal_m5_body_objects,coalesce(ih.m5_body,0) AS article_m5_body_objects,
 coalesce(lh.m1_abstract,0) AS literal_m1_abstract_objects,coalesce(ih.m1_abstract,0) AS article_m1_abstract_objects,
 coalesce(lh.m5_abstract,0) AS literal_m5_abstract_objects,coalesce(ih.m5_abstract,0) AS article_m5_abstract_objects,
 coalesce(r.mixed_partial_pairs,0) AS article_partial_mixed_pairs,
 coalesce(r.mixed_partial_complete_abstract,0) AS article_partial_mixed_read_complete_abstract,coalesce(r.mixed_partial_selected_body,0) AS article_partial_mixed_read_selected_body,
 coalesce(r.public_m5_partial_pairs,0) AS article_partial_public_pairs,
 coalesce(r.public_m5_partial_complete_abstract,0) AS article_partial_public_read_complete_abstract,coalesce(r.public_m5_partial_selected_body,0) AS article_partial_public_read_selected_body,
 coalesce(r.registered_m5_partial_pairs,0) AS article_partial_registered_pairs,
 coalesce(r.registered_m5_partial_complete_abstract,0) AS article_partial_registered_read_complete_abstract,coalesce(r.registered_m5_partial_selected_body,0) AS article_partial_registered_read_selected_body
 FROM exact_counts c JOIN wp ON c.work=wp.work LEFT JOIN literal_review lr ON lr.literal=c.literal LEFT JOIN reviews r ON r.indexed_work=c.work
 LEFT JOIN scope lit_scope ON lit_scope.doi=c.literal LEFT JOIN scope idx_scope ON idx_scope.doi=c.work
 LEFT JOIN held lh ON lh.doi=c.literal LEFT JOIN held ih ON ih.doi=c.work;
CREATE TEMP TABLE checks AS SELECT
 (SELECT count(*) FROM signed WHERE selected_work()='' OR work=selected_work()) AS all_eligible_keys,(SELECT count(*) FROM lookup) AS keys_emitted,
 (SELECT count(*) FROM (SELECT literal,work,eligible,mixed,pub,reg FROM signed WHERE selected_work()='' OR work=selected_work() EXCEPT SELECT literal,work,eligible,mixed,pub,reg FROM exact_counts)) AS signed_missing,
 (SELECT count(*) FROM (SELECT literal,work,eligible,mixed,pub,reg FROM exact_counts EXCEPT SELECT literal,work,eligible,mixed,pub,reg FROM signed WHERE selected_work()='' OR work=selected_work())) AS extra_signed,
 (SELECT count(*) FROM (SELECT n,sha,work FROM pairs GROUP BY ALL HAVING count(*)>1)) AS original_alias_collisions,
 (SELECT count(*) FROM (SELECT n FROM pairs GROUP BY n HAVING count(DISTINCT sha)>1)) AS ordinal_sha_mismatches,
 (SELECT count(*) FROM pairs WHERE exact_strict AND NOT mixed OR pub_strict AND NOT pub OR reg_strict AND NOT reg) AS strict_membership_disagreements,
 (SELECT count(*) FROM retained LEFT JOIN aliases ON field_doi=literal_key WHERE coalesce(acquisition_work,field_doi)!=indexed_work) AS unknown_review_aliases;
SELECT CASE WHEN all_eligible_keys>0 AND keys_emitted=all_eligible_keys AND signed_missing+extra_signed+original_alias_collisions+ordinal_sha_mismatches+strict_membership_disagreements+unknown_review_aliases=0 THEN 'VERIFIED' ELSE error('per-key comparison or physical article uniqueness failed') END FROM checks;
COPY checks TO '{{outdir}}/checks.tsv' (FORMAT CSV,HEADER,DELIMITER '\t');
COPY (SELECT * FROM lookup ORDER BY literal_doi) TO '{{outdir}}/lookup.tsv' (FORMAT CSV,HEADER,DELIMITER '\t');
CREATE TEMP TABLE grouped_output AS SELECT DISTINCT ON(indexed_doi) * FROM lookup ORDER BY indexed_doi,literal_doi;
COPY (SELECT 'literal' AS key_type,count(*) AS keys,sum(literal_eligible_pairs) AS eligible,sum(literal_pairs_in_mixed) AS mixed_member,sum(literal_pairs_in_public_m5) AS public_member,sum(literal_pairs_in_registered_m5) AS registered_member,
 sum(literal_mapped_strict_mixed) AS mapped_strict_mixed,sum(literal_mapped_strict_public_m5) AS mapped_strict_public,sum(literal_mapped_strict_registered_m5) AS mapped_strict_registered,
 sum(literal_all_strict_mixed) AS strict_mixed,sum(literal_all_strict_public_m5) AS strict_public,sum(literal_all_strict_registered_m5) AS strict_registered,
 count_if(literal_all_strict_mixed>0) AS mixed_reviewed_keys,count_if(literal_all_strict_public_m5>0) AS public_reviewed_keys,count_if(literal_all_strict_registered_m5>0) AS registered_reviewed_keys,
 count_if(literal_all_strict_public_m5=0) AS public_unreviewed_keys,count_if(literal_pairs_outside_public_m5>0) AS keys_with_pairs_outside_public,
 count_if(literal_m5_body_objects>0) AS with_m5_body,count_if(literal_m5_body_objects>0 AND literal_all_strict_public_m5=0) AS public_unreviewed_with_m5_body,
 count_if(literal_m1_body_objects>0) AS with_m1_body,count_if(literal_m1_body_objects>0 AND literal_all_strict_public_m5=0) AS public_unreviewed_with_m1_body
 FROM lookup
 UNION ALL SELECT 'indexed',count(*),sum(article_eligible_pairs),sum(article_eligible_pairs-article_pairs_outside_mixed),sum(article_eligible_pairs-article_pairs_outside_public_m5),
 (SELECT sum(reg) FROM wp),(SELECT sum(mixed_strict) FROM wp),(SELECT sum(pub_strict) FROM wp),(SELECT sum(reg_strict) FROM wp),
 sum(article_all_strict_mixed),sum(article_all_strict_public_m5),sum(article_all_strict_registered_m5),
 count_if(article_all_strict_mixed>0),count_if(article_all_strict_public_m5>0),count_if(article_all_strict_registered_m5>0),
 count_if(article_all_strict_public_m5=0),count_if(article_pairs_outside_public_m5>0),
 count_if(article_m5_body_objects>0),count_if(article_m5_body_objects>0 AND article_all_strict_public_m5=0),
 count_if(article_m1_body_objects>0),count_if(article_m1_body_objects>0 AND article_all_strict_public_m5=0) FROM grouped_output)
 TO '{{outdir}}/totals.tsv' (FORMAT CSV,HEADER,DELIMITER '\t');
COPY (SELECT indexed_doi, sum(literal_eligible_pairs) AS qualifying_pairs,count(*) AS literal_keys,
 list(literal_doi ORDER BY literal_doi) AS spellings, sum(literal_pairs_in_mixed) AS mixed_members,sum(literal_pairs_in_public_m5) AS public_members,
 max(article_all_strict_mixed) AS strict_mixed,max(article_all_strict_public_m5) AS strict_public,
 max(article_m5_body_objects) AS indexed_m5_body_objects FROM lookup WHERE indexed_doi IN (SELECT acquisition_work FROM aliases) GROUP BY indexed_doi ORDER BY indexed_doi)
 TO '{{outdir}}/alias-controls.tsv' (FORMAT CSV,HEADER,DELIMITER '\t');
COPY (SELECT p.n AS ordinal,p.sha AS row_sha256,p.literal,p.work,p.mixed,p.pub,p.reg,p.exact_strict
 FROM pairs p WHERE mixed AND NOT exact_strict ORDER BY n,literal)
 TO '{{outdir}}/member-without-strict.tsv' (FORMAT CSV,HEADER,DELIMITER '\t');
COPY (SELECT count(*) AS eligible_articles,
 count_if(article_in_native_host_audit) AS inside_dated_host_audit,
 sum(article_pairs_outside_public_m5) AS pairs_outside_public,
 sum(article_pairs_without_exact_public_strict) AS pairs_without_public_strict,
 sum(article_pairs_outside_mixed) AS pairs_outside_mixed,
 sum(article_pairs_without_exact_mixed_strict) AS pairs_without_mixed_strict,
 count_if(article_m5_body_objects>0 AND article_strict_public_read_selected_body>0) AS m5_held_and_public_strict_body_read,
 count_if(article_m5_body_objects>0 AND article_strict_public_read_selected_body=0) AS m5_held_without_public_strict_body_read,
 count_if(article_strict_public_read_selected_body>0) AS public_strict_body_works,
 sum(article_strict_public_read_selected_body) AS public_strict_body_pairs,
 count_if(article_strict_public_read_complete_abstract>0) AS public_strict_abstract_works,
 sum(article_strict_public_read_complete_abstract) AS public_strict_abstract_pairs,
 count_if(article_partial_public_read_selected_body>0) AS public_partial_body_works,
 sum(article_partial_public_read_selected_body) AS public_partial_body_pairs,
 count_if(article_partial_public_read_complete_abstract>0) AS public_partial_abstract_works,
 sum(article_partial_public_read_complete_abstract) AS public_partial_abstract_pairs,
 count_if(article_all_strict_public_m5=0 AND article_partial_public_pairs>0) AS no_public_strict_with_partial_review,
 count_if(article_all_strict_public_m5=0 AND article_partial_public_read_selected_body>0) AS no_public_strict_with_partial_body_read,
 count_if(article_all_strict_public_m5=0 AND article_m5_abstract_objects>0) AS no_public_strict_with_verified_m5_abstract,
 count_if(article_all_strict_public_m5=0 AND article_m1_abstract_objects>0) AS no_public_strict_with_verified_m1_abstract,
 count_if(article_all_strict_public_m5=0 AND article_all_strict_mixed>0) AS no_public_strict_but_mixed_strict,
 count_if(article_all_strict_mixed=0) AS no_mixed_strict
 FROM grouped_output)
 TO '{{outdir}}/article-gap-controls.tsv' (FORMAT CSV,HEADER,DELIMITER '\t');

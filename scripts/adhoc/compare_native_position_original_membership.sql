-- Reconcile a physical lookup, field-original ledger and fixed plans, December 2026.
-- Run on a read-only lookup with field_input, plan_input and pilot variables set.
-- The three output views preserve position identity, ordinal incidence and cohort scope.
CREATE TEMP TABLE field_originals AS
SELECT ordinal, status_byte, qualified_pairs, conditional_pairs
FROM read_csv(getvariable('field_input'), delim='\t', header=true);

CREATE TEMP TABLE plans AS
SELECT ordinal, CASE WHEN mixed IN(0,1) AND public_m5 IN(0,1) AND registered_m5 IN(0,1)
                 THEN (mixed + 2*public_m5 + 4*registered_m5)::UTINYINT
                 ELSE error('plan membership must be binary') END AS plan
FROM read_csv(getvariable('plan_input'), delim='\t', header=true);

SELECT CASE WHEN count(*)=count(DISTINCT ordinal) AND
  count(*) FILTER (WHERE qualified_pairs IS NULL OR conditional_pairs IS NULL
     OR qualified_pairs<0 OR conditional_pairs<0 OR qualified_pairs+conditional_pairs=0)=0
  THEN true ELSE error('invalid field-original ledger') END FROM field_originals;
SELECT CASE WHEN count(*)=count(DISTINCT ordinal) AND
  count(*) FILTER (WHERE plan IS NULL OR plan NOT BETWEEN 1 AND 7)=0
  THEN true ELSE error('invalid selected-original ledger') END FROM plans;
SELECT CASE WHEN count(*)=0 THEN true ELSE error('field/physical status disagreement') END
FROM field_originals f LEFT JOIN ordinal_status s USING(ordinal)
WHERE s.ordinal IS NULL OR f.status_byte IS NULL
   OR s.status IS DISTINCT FROM f.status_byte OR (s.status&3) IS DISTINCT FROM 3;
SELECT CASE WHEN count(*)=0 THEN true ELSE error('plan contains ineligible original') END
FROM plans p LEFT JOIN ordinal_status s USING(ordinal) WHERE s.status IS NULL OR (s.status&3)<>3;
SELECT CASE WHEN count(*)=0 THEN true ELSE error('qualified physical/field-ledger counts differ') END
FROM (SELECT ordinal,count(*) AS pairs FROM field_citations GROUP BY ordinal) q
FULL JOIN (SELECT ordinal,qualified_pairs FROM field_originals WHERE qualified_pairs>0) f USING(ordinal)
WHERE q.pairs IS DISTINCT FROM f.qualified_pairs;

CREATE TEMP TABLE native AS
SELECT p.*,
 CASE WHEN series='literal' AND native_role='reference_doi' AND doi IS NOT NULL THEN 'numbered_literal_doi'
      WHEN series='literal' AND native_role='bibliography_doi' AND doi IS NOT NULL THEN 'external_literal_doi'
      WHEN series='pmid_item' AND native_role='reference' AND pmid IS NOT NULL AND doi IS NOT NULL THEN 'numbered_assigned_pmid'
      WHEN series='pmid_item' AND native_role='bibliography' AND pmid IS NOT NULL AND doi IS NOT NULL THEN 'external_assigned_pmid'
      WHEN series='pmid_item' AND native_role='bibliography' AND pmid IS NOT NULL AND doi IS NULL THEN 'external_unresolved_pmid'
      WHEN series='title_item' AND native_role='reference' AND doi IS NOT NULL THEN 'numbered_assigned_title'
      ELSE error('native position shape outside this comparison') END AS route
FROM native_positions p;
SELECT CASE WHEN count(*)=count(DISTINCT data_line) THEN true ELSE error('duplicate native position') END FROM native;

CREATE TEMP TABLE linked AS
SELECT r.ordinal,r.bacdive_id,s.status,coalesce(p.plan,0)::UTINYINT AS plan,
       (f.ordinal IS NULL) AS context_only
FROM record_locators r JOIN ordinal_status s USING(ordinal)
LEFT JOIN field_originals f USING(ordinal) LEFT JOIN plans p USING(ordinal)
WHERE (s.status&3)=3 AND (getvariable('pilot') IS NULL OR r.ordinal=getvariable('pilot'))
AND EXISTS(SELECT 1 FROM native n WHERE n.bacdive_id=r.bacdive_id);
SELECT CASE WHEN count(*)=count(DISTINCT (ordinal,bacdive_id)) THEN true
  ELSE error('duplicate physical record locator') END FROM linked;

CREATE TEMP TABLE record_roles AS
SELECT bacdive_id,
 countif(route='numbered_literal_doi') AS numbered_literal_doi,
 countif(route='external_literal_doi') AS external_literal_doi,
 countif(route='numbered_assigned_pmid') AS numbered_assigned_pmid,
 countif(route='external_assigned_pmid') AS external_assigned_pmid,
 countif(route='external_unresolved_pmid') AS external_unresolved_pmid,
 countif(route='numbered_assigned_title') AS numbered_assigned_title
FROM native GROUP BY bacdive_id;

CREATE TEMP TABLE original_inventory AS
SELECT ordinal,status,plan,list(bacdive_id ORDER BY bacdive_id) AS record_ids,
   sum(numbered_literal_doi)::INTEGER AS numbered_literal_doi,
   sum(external_literal_doi)::INTEGER AS external_literal_doi,
   sum(numbered_assigned_pmid)::INTEGER AS numbered_assigned_pmid,
   sum(external_assigned_pmid)::INTEGER AS external_assigned_pmid,
   sum(external_unresolved_pmid)::INTEGER AS external_unresolved_pmid,
   sum(numbered_assigned_title)::INTEGER AS numbered_assigned_title
FROM linked JOIN record_roles USING(bacdive_id) WHERE context_only GROUP BY ordinal,status,plan;

CREATE TEMP TABLE witnesses AS
SELECT bacdive_id,count(*) AS eligible_originals,countif(context_only) AS context_only_originals,
       bit_or(status) AS all_status,bit_or(plan) AS all_plan,
       coalesce(bit_or(status) FILTER(WHERE context_only),0) AS context_status,
       coalesce(bit_or(plan) FILTER(WHERE context_only),0) AS context_plan,
       coalesce(bit_or(status) FILTER(WHERE NOT context_only),0) AS field_status,
       coalesce(bit_or(plan) FILTER(WHERE NOT context_only),0) AS field_plan
FROM linked GROUP BY bacdive_id;
CREATE TEMP VIEW positions AS
SELECT n.data_line,n.bacdive_id,n.pointer,n.start_char,n.end_char,n.route,n.pmid,n.raw_doi_spelling,n.doi,
       n.indexed_work,w.* EXCLUDE(bacdive_id)
FROM native n JOIN witnesses w USING(bacdive_id);

CREATE TEMP TABLE cohorts(cohort VARCHAR,review_bit INTEGER,plan_bit INTEGER);
INSERT INTO cohorts VALUES ('mixed',4,1),('public_m5',16,2),('registered_m5',64,4);
CREATE TEMP VIEW memberships AS
SELECT cohort,CASE WHEN (status&review_bit)<>0 THEN 'documented'
                   WHEN (plan&plan_bit)<>0 THEN 'in_fixed_plan' ELSE 'outside_both' END AS disposition,
 count(*) AS originals,sum(numbered_literal_doi) AS numbered_literal_doi,
 sum(external_literal_doi) AS external_literal_doi,sum(numbered_assigned_pmid) AS numbered_assigned_pmid,
 sum(external_assigned_pmid) AS external_assigned_pmid,sum(external_unresolved_pmid) AS external_unresolved_pmid,
 sum(numbered_assigned_title) AS numbered_assigned_title
FROM original_inventory CROSS JOIN cohorts GROUP BY cohort,disposition;
CREATE TEMP VIEW position_coverage AS
SELECT route,cohort,count(*) AS eligible_positions,countif(context_only_originals>0) AS on_context_only,
 countif(eligible_originals=context_only_originals) AS no_field_original_on_record,
 countif((all_status&review_bit)<>0) AS on_documented_record,
 countif((all_status&review_bit)=0 AND (all_plan&plan_bit)<>0) AS witnessed_by_fixed_plan,
 countif((all_status&review_bit)=0 AND (all_plan&plan_bit)=0) AS unwitnessed,
 countif((field_status&review_bit)=0 AND (field_plan&plan_bit)=0 AND
    ((context_status&review_bit)<>0 OR (context_plan&plan_bit)<>0)) AS witnessed_only_through_context_original
FROM positions CROSS JOIN cohorts GROUP BY route,cohort;

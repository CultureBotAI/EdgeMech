-- Prepare stable physical identities, cohort flags, source aliases and signed counts.
-- Input names are resolved against the digested manifest by run_signed_field_doi_sql.py. 2026-12-14.
ATTACH '{{base_database}}' AS base (READ_ONLY);
CREATE TEMP MACRO tsv(path) AS TABLE SELECT * FROM read_csv(path,delim='\t',header=true);
CREATE TEMP TABLE aliases AS SELECT literal_key,acquisition_work FROM tsv('{{aliases}}');
CREATE TEMP TABLE signed AS SELECT doi AS literal, coalesce(acquisition_work,doi) AS work,
 signed_union_with_ketogluconates_eligible AS eligible,signed_union_with_ketogluconates_mixed AS mixed,
 signed_union_with_ketogluconates_public_m5 AS pub,signed_union_with_ketogluconates_registered_m5 AS reg
 FROM tsv('{{signed_roster}}')
 LEFT JOIN aliases ON doi=literal_key WHERE signed_union_with_ketogluconates_eligible>0;
CREATE TEMP TABLE raw_pairs AS
 SELECT n,sha,doi,src AS layer FROM base.pairs
 UNION ALL SELECT n,sha,literal_doi,'three_product' FROM tsv('{{three_products}}') WHERE literal_doi IS NOT NULL
 UNION ALL SELECT ordinal,release_sha256,field_paper_doi,'pigment' FROM tsv('{{pigment}}') WHERE field_paper_doi IS NOT NULL
 UNION ALL SELECT ordinal,row_sha256,qualified_literal_doi,'ketogluconate' FROM tsv('{{ketogluconates}}') WHERE qualified_literal_doi IS NOT NULL;
CREATE TEMP TABLE retained AS SELECT * REPLACE (
 CAST(ordinal AS BIGINT) AS ordinal,CAST(strict AS INTEGER) AS strict,
 CAST(public_m5 AS INTEGER) AS public_m5,CAST(registered_m5 AS INTEGER) AS registered_m5,
 CAST(complete_abstract AS BOOLEAN) AS complete_abstract,CAST(selected_body AS BOOLEAN) AS selected_body
) FROM tsv('{{read_pairs}}');
CREATE TEMP TABLE members AS SELECT * REPLACE (
 CAST(o AS BIGINT) AS o,CAST(public_m5 AS INTEGER) AS public_m5,
 CAST(registered_m5 AS INTEGER) AS registered_m5
) FROM tsv('{{memberships}}');
SELECT CASE WHEN count(*)=count(DISTINCT literal_key) AND count(*) FILTER (WHERE acquisition_work IS NULL OR literal_key=acquisition_work)=0
 THEN true ELSE error('invalid alias relation') END FROM aliases;
SELECT CASE WHEN EXISTS (SELECT acquisition_work FROM aliases INTERSECT SELECT literal_key FROM aliases)
 THEN error('acquisition DOI must be terminal in the alias relation') ELSE true END;
SELECT CASE WHEN NOT EXISTS (SELECT doi FROM raw_pairs EXCEPT SELECT literal FROM signed)
 THEN true ELSE error('physical DOI absent from qualified roster') END;
CREATE TEMP TABLE pairs AS
 SELECT s.literal,s.work,b.n,b.sha,m.o IS NOT NULL AS mixed,coalesce(m.public_m5,0)=1 AS pub,coalesce(m.registered_m5,0)=1 AS reg,
 r.ordinal IS NOT NULL AS exact_strict, r.ordinal IS NOT NULL AND r.public_m5=1 AS pub_strict, r.ordinal IS NOT NULL AND r.registered_m5=1 AS reg_strict
 FROM (SELECT DISTINCT n,sha,doi FROM raw_pairs) b JOIN signed s ON b.doi=s.literal
 LEFT JOIN members m ON b.n=m.o AND b.sha=m.h
 LEFT JOIN retained r ON b.n=r.ordinal AND b.sha=r.row_sha256 AND b.doi=r.field_doi AND s.work=r.indexed_work AND r.strict=1
 WHERE selected_work()='' OR s.work=selected_work();

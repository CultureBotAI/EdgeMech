-- Check article alias folding after adding structured-product physical pairs. 2026-12-14.
-- Validate source identity before counting literal or indexed release/work associations.
CREATE TEMP TABLE product AS
 SELECT ordinal,occurrence_id,row_sha256,doi FROM tsv('{{product_pairs}}');
CREATE TEMP TABLE source_identities AS
 SELECT * FROM read_csv('{{source_identities}}',header=false,delim='\t',
  columns={'ordinal':'BIGINT','occurrence_id':'VARCHAR','row_sha256':'VARCHAR','doi':'VARCHAR'});
SELECT CASE WHEN EXISTS (SELECT * FROM product EXCEPT SELECT * FROM source_identities)
 OR EXISTS (SELECT * FROM source_identities EXCEPT SELECT * FROM product)
 OR EXISTS (SELECT ordinal,doi FROM product GROUP BY ALL HAVING count(*)!=1)
 OR EXISTS (SELECT ordinal,doi FROM source_identities GROUP BY ALL HAVING count(*)!=1)
 THEN error('structured product identities differ from the source projection') ELSE true END;

CREATE TEMP TABLE all_pairs AS
 SELECT n,sha,literal,work FROM pairs
 UNION
 SELECT p.ordinal,p.row_sha256,p.doi,coalesce(a.acquisition_work,p.doi)
 FROM product p LEFT JOIN aliases a ON a.literal_key=p.doi;
SELECT CASE WHEN EXISTS (SELECT n FROM all_pairs GROUP BY n
 HAVING n IS NULL OR count(sha)!=count(*) OR count(DISTINCT sha)!=1)
 THEN error('conflicting physical identity across signed layers') ELSE true END;

COPY (SELECT count(*) AS signed_literal_pairs,count(DISTINCT (n,sha,work)) AS indexed_pairs,
 count(DISTINCT literal) AS literal_keys,count(DISTINCT work) AS indexed_articles,
 (SELECT count(*) FROM (
   SELECT n,sha,work FROM all_pairs GROUP BY ALL HAVING count(DISTINCT literal)>1
 )) AS ordinal_alias_collisions
 FROM all_pairs) TO '{{outdir}}/folds.tsv' (FORMAT CSV,HEADER,DELIMITER '\t');

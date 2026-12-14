-- Record-context and qualified-field coverage for the dated 1,117 census.
-- Same-record DOI evidence is counted once per original in either identity view.
CREATE TEMP TABLE scopes(scope VARCHAR, bit INTEGER);
INSERT INTO scopes VALUES ('eligible', 0), ('combined', 4), ('public_m5', 16), ('registered_m5', 64);

CREATE TEMP TABLE identities AS
SELECT 'literal' AS unit, doi AS work, doi FROM keys_in
UNION ALL SELECT 'indexed', article, doi FROM keys_in;

CREATE TEMP TABLE record_roles AS
SELECT unit,work,record,max(numbered) AS numbered,max(bib) AS bib
FROM identities JOIN links_in USING(doi) GROUP BY unit,work,record;

SELECT CASE WHEN NOT EXISTS (
    SELECT 1 FROM record_roles WHERE numbered+bib=0
) THEN true ELSE error('Unclassified native role') END;

CREATE TEMP TABLE record_population AS
SELECT record,count(*) AS eligible,count_if(status & 4<>0) AS combined,
       count_if(status & 16<>0) AS public_m5,count_if(status & 64<>0) AS registered_m5
FROM retained GROUP BY record;

CREATE TEMP TABLE context_counts AS
WITH cohort AS (
    UNPIVOT record_population ON eligible,combined,public_m5,registered_m5
    INTO NAME scope VALUE originals
)
SELECT unit,work,scope,
    sum(CASE WHEN numbered=1 AND bib=0 THEN originals ELSE 0 END)::BIGINT AS numbered_only,
    sum(CASE WHEN numbered=0 AND bib=1 THEN originals ELSE 0 END)::BIGINT AS bibliography_only,
    sum(CASE WHEN numbered=1 AND bib=1 THEN originals ELSE 0 END)::BIGINT AS both_roles
FROM record_roles JOIN cohort USING(record) GROUP BY unit,work,scope;

CREATE TEMP TABLE field_counts AS
SELECT i.unit,i.work,s.scope,count(*) AS qualified_field,
    count(r.record) AS field_and_context,
    count_if(r.numbered=1 AND r.bib=0) AS field_and_numbered_only,
    count_if(r.numbered=0 AND r.bib=1) AS field_and_bibliography_only,
    count_if(r.numbered=1 AND r.bib=1) AS field_and_both_roles
FROM fields f JOIN identities i USING(doi)
JOIN scopes s ON s.bit=0 OR f.status & s.bit<>0
LEFT JOIN retained p USING(ordinal)
LEFT JOIN record_roles r ON r.record=p.record AND r.unit=i.unit AND r.work=i.work
GROUP BY i.unit,i.work,s.scope;

CREATE TEMP TABLE result AS
SELECT k.unit,k.work,s.scope,
    coalesce(c.numbered_only,0) AS numbered_only,
    coalesce(c.bibliography_only,0) AS bibliography_only,coalesce(c.both_roles,0) AS both_roles,
    coalesce(c.numbered_only,0)+coalesce(c.bibliography_only,0)+coalesce(c.both_roles,0) AS record_context,
    coalesce(f.qualified_field,0) AS qualified_field,
    coalesce(f.field_and_numbered_only,0) AS field_and_numbered_only,
    coalesce(f.field_and_bibliography_only,0) AS field_and_bibliography_only,
    coalesce(f.field_and_both_roles,0) AS field_and_both_roles,
    coalesce(f.field_and_context,0) AS field_and_context,
    coalesce(c.numbered_only,0)+coalesce(c.bibliography_only,0)+coalesce(c.both_roles,0)
        -coalesce(f.field_and_context,0) AS context_only,
    coalesce(f.qualified_field,0)-coalesce(f.field_and_context,0) AS field_only
FROM (SELECT DISTINCT unit,work FROM identities) k CROSS JOIN scopes s
LEFT JOIN context_counts c USING(unit,work,scope)
LEFT JOIN field_counts f USING(unit,work,scope);

SELECT CASE WHEN NOT EXISTS (
    SELECT 1 FROM result WHERE record_context IS NULL OR field_only<0 OR context_only<0
    OR field_and_context<>field_and_numbered_only+field_and_bibliography_only+field_and_both_roles
    OR field_and_numbered_only>numbered_only OR field_and_bibliography_only>bibliography_only
    OR field_and_both_roles>both_roles
) THEN true ELSE error('Context and field partitions failed reconciliation') END;

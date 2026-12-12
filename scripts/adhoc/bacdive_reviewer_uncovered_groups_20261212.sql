-- EdgeMech reviewer coverage, 2026-12-12. Read-only aggregate for the dated
-- primary BacDive field index and source/predicate coverage JSON. Bind
-- :coverage_path to the separately SHA-256-verified coverage file. Output
-- counts physical originals by host access, excluding all census members.
WITH document AS (
    SELECT CAST(readfile(:coverage_path) AS TEXT) AS payload
),
source_groups AS (
    SELECT item.value ->> 'predicate' AS predicate, item.value ->> 'authored' AS authored
    FROM document, json_each(document.payload, '$.groups') AS item
    WHERE item.value ->> 'source' = 'infores:bacdive'
),
index_predicates AS (SELECT DISTINCT predicate FROM originals),
compatible AS (
    SELECT
        (SELECT payload ->> 'census_sha256' FROM document)
          = 'a59bd0671aa70148977dffb2b0f27de682faf428fb4df3da5971654aed4f35a0'
        AND (SELECT sha256 FROM sources WHERE path = 'task173-census-285-20261212/handoff/exact-776.tsv')
          = '680b5dda2f48b3a95c1a044a441a630e781c2779e13846da8562512a042b4a92'
        AND NOT EXISTS (
            SELECT 1 FROM index_predicates LEFT JOIN source_groups USING(predicate)
            GROUP BY index_predicates.predicate HAVING count(source_groups.authored) <> 1
        ) AS ok
),
outside AS (
    SELECT o.ordinal, o.predicate, g.authored, MAX(b.m5) AS m5
    FROM originals AS o JOIN field_citations AS f USING(ordinal)
    JOIN body_keys AS b USING(doi) JOIN source_groups AS g USING(predicate)
    WHERE o.census_role IS NULL AND f.support IN ('sole','all')
    GROUP BY o.ordinal, o.predicate, g.authored
),
hosts(host) AS (VALUES('either'), ('m5'))
SELECT host, count(*) AS outside_originals,
       count(CASE WHEN authored=0 THEN 1 END) AS outside_in_zero_authored_groups,
       count(DISTINCT CASE WHEN authored=0 THEN predicate END) AS zero_authored_groups
FROM hosts JOIN outside ON host='either' OR m5=1
WHERE (SELECT ok FROM compatible)
GROUP BY host ORDER BY host;

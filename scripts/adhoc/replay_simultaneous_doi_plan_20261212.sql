-- Independently replay the record-local DOI support bound for EdgeMech #321, 2026-12-12.
-- Supply the selected roster as r(doi,rid,raw,route,original) and all work_records,
-- ledger, membership, complementary positions, strong field pairs, and two plan
-- exports as described below. All operations create temporary results only.

SELECT CASE WHEN
    EXISTS (SELECT 1 FROM r)
    AND (SELECT count(*) FROM r) = (SELECT count(DISTINCT doi) FROM r)
    AND NOT EXISTS (SELECT 1 FROM r WHERE route IS NULL OR route NOT IN ('in_census','required_record','supplemental_record'))
    AND NOT EXISTS (SELECT doi FROM r EXCEPT
        SELECT r.doi FROM r JOIN work_records w ON r.doi=w.doi AND r.rid=w.bacdive_id AND r.raw=w.raw_record_index)
    AND NOT EXISTS (SELECT ordinal,occurrence_id,row_sha256,role FROM membership
                    EXCEPT SELECT ordinal,occurrence_id,row_sha256,role FROM ledger)
    AND NOT EXISTS (SELECT rid FROM r GROUP BY rid HAVING count(DISTINCT route)<>1 OR count(DISTINCT raw)<>1)
    AND NOT EXISTS (SELECT r.doi FROM r WHERE (r.route='in_census') <>
                    EXISTS(SELECT 1 FROM membership m WHERE m.rid=r.rid))
    AND NOT EXISTS (SELECT r.doi FROM r WHERE r.route='in_census' AND
                    NOT EXISTS(SELECT 1 FROM membership m WHERE m.rid=r.rid AND m.ordinal=r.original))
    AND NOT EXISTS (SELECT r.doi FROM r JOIN ledger l ON l.ordinal=r.original WHERE r.route<>'in_census')
    THEN 'verified' ELSE error('Assignment or frozen membership differs') END AS inputs;

CREATE TEMP TABLE records AS SELECT rid, route, count(*) AS nkeys FROM r GROUP BY rid,route;
CREATE TEMP TABLE supplied AS SELECT DISTINCT rid, original AS ordinal FROM r;

-- Discovery positions have both this literal DOI and this exact raw record index.
CREATE TEMP TABLE discovery AS SELECT r.doi,r.rid,r.route,r.original,p.ordinal
    FROM positions p JOIN r ON p.record_index=r.raw AND p.doi=r.doi;

CREATE TEMP TABLE allowed AS
    SELECT m.rid,m.ordinal FROM membership m JOIN records g USING(rid) WHERE g.route='in_census'
    UNION SELECT rid,ordinal FROM supplied
    UNION SELECT rid,ordinal FROM discovery WHERE route<>'in_census';

SELECT CASE WHEN NOT EXISTS (
    SELECT 1 FROM allowed a JOIN records g USING(rid)
    WHERE (g.route='in_census') <> EXISTS(SELECT 1 FROM ledger l WHERE l.ordinal=a.ordinal)
) THEN 'verified' ELSE error('Wrong existing-ordinal restriction') END AS allowed_ordinals;

-- A candidate can gain evidence from other field maps for keys assigned to its record.
CREATE TEMP TABLE eligible_support AS SELECT r.rid,f.ordinal,r.doi,f.family
    FROM fields f JOIN r USING(doi) JOIN allowed a ON a.rid=r.rid AND a.ordinal=f.ordinal;
SELECT CASE WHEN NOT EXISTS (
    SELECT rid,ordinal,doi FROM eligible_support GROUP BY rid,ordinal,doi HAVING count(*)<>1
) THEN 'verified' ELSE error('Conflicting field sources') END AS support_identity;

CREATE TEMP TABLE scores AS SELECT a.rid,a.ordinal,count(s.doi) AS n
    FROM allowed a LEFT JOIN eligible_support s USING(rid,ordinal) GROUP BY a.rid,a.ordinal;
CREATE TEMP TABLE ranked AS SELECT scores.*,g.route,g.nkeys,t.ordinal IS NOT NULL AS supplied,
    rank() OVER (PARTITION BY rid ORDER BY n DESC,(t.ordinal IS NOT NULL) DESC,scores.ordinal)=1 AS best
    FROM scores JOIN records g USING(rid) LEFT JOIN supplied t USING(rid,ordinal);
CREATE TEMP TABLE selected AS SELECT rid,ordinal FROM ranked WHERE best;

-- Compare the complete occurrence choices and the event-level positive/negative credits.
CREATE TEMP VIEW expected_record AS SELECT rid,route,nkeys,ordinal,supplied::INTEGER AS supplied,
    n,best::INTEGER AS best FROM ranked;
CREATE TEMP VIEW actual_record AS SELECT record,route,assigned_keys,ordinal,supplied,strong_keys,best FROM plan_records;
SELECT CASE WHEN NOT EXISTS(FROM expected_record EXCEPT ALL FROM actual_record)
    AND NOT EXISTS(FROM actual_record EXCEPT ALL FROM expected_record)
    THEN 'verified' ELSE error('Per-record score or tie-break differs') END AS reported_candidates;

CREATE TEMP TABLE existing_source AS
    SELECT e.doi,min(e.ordinal) AS ordinal FROM eligible_support e JOIN records g USING(rid)
    WHERE g.route='in_census' GROUP BY e.doi;
CREATE TEMP VIEW expected_doi AS
    SELECT r.doi,r.rid,r.route,r.original,s.ordinal, (a.doi IS NOT NULL)::INTEGER, coalesce(a.family,''),
        coalesce(a.ordinal,x.ordinal,s.ordinal), (coalesce(a.doi,b.doi) IS NOT NULL)::INTEGER, coalesce(a.family,b.family,'')
    FROM r JOIN selected s USING(rid) LEFT JOIN eligible_support a ON a.doi=r.doi AND a.ordinal=s.ordinal
    LEFT JOIN existing_source x ON x.doi=r.doi
    LEFT JOIN eligible_support b ON b.doi=r.doi AND b.ordinal=x.ordinal;
CREATE TEMP VIEW actual_doi AS SELECT doi,record,route,supplied_ordinal,best_ordinal,best_strong,
    coalesce(best_source,''),with_existing_ordinal,with_existing_strong,coalesce(with_existing_source,'')
    FROM plan_dois;
SELECT CASE WHEN NOT EXISTS(FROM expected_doi EXCEPT ALL FROM actual_doi)
    AND NOT EXISTS(FROM actual_doi EXCEPT ALL FROM expected_doi)
    THEN 'verified' ELSE error('Per-DOI plan differs') END AS reported_keys;

CREATE TEMP TABLE bounds AS SELECT g.rid,g.route,g.nkeys,max(s.n) AS attainable,
    (SELECT count(DISTINCT e.doi) FROM eligible_support e WHERE e.rid=g.rid) AS union_keys
    FROM records g JOIN scores s USING(rid) GROUP BY g.rid,g.route,g.nkeys;
CREATE TEMP TABLE per_key AS
    SELECT r.doi,r.rid FROM r JOIN fields f ON f.doi=r.doi AND f.ordinal=r.original
    UNION SELECT d.doi,d.rid FROM discovery d JOIN fields f ON f.doi=d.doi AND f.ordinal=d.ordinal;
CREATE TEMP TABLE bounds_by_route AS SELECT route,count(*) AS distinct_records,sum(nkeys) AS keys,
    sum(attainable) AS maximum_one_per_record, sum(union_keys) AS permitted_per_key,
    sum(CASE WHEN route='in_census' THEN union_keys ELSE attainable END) AS all_existing_plus_one_new,
    sum((SELECT count(*) FROM per_key p WHERE p.rid=b.rid)) AS prior_independent_key_support
    FROM bounds b GROUP BY route ORDER BY route;
CREATE TEMP TABLE totals AS SELECT (SELECT count(*) FROM r) AS keys,
    (SELECT count(*) FROM ranked) AS candidates,(SELECT count(*) FROM eligible_support) AS qualified_pairs,
    (SELECT count(DISTINCT ordinal) FROM ranked WHERE best AND route<>'in_census') AS distinct_new_ordinals,
    (SELECT count(DISTINCT rid) FROM ranked WHERE best AND route<>'in_census') AS distinct_new_records,
    (SELECT count(*) FROM r JOIN fields f ON f.doi=r.doi AND f.ordinal=r.original) AS baseline,
    (SELECT count(*) FROM per_key) AS independent_key_support,
    (SELECT sum(union_keys) FROM bounds) AS permitted_per_key,
    (SELECT sum(attainable) FROM bounds) AS maximum_one_per_record,
    (SELECT sum(all_existing_plus_one_new) FROM bounds_by_route) AS all_existing_plus_one_new;

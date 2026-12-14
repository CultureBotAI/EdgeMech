-- Trace article availability for BacDive oxygen-phenotype citation comparisons, 2026-12-14.
-- Inputs are classified originals, physical candidate pairs, verified DOI aliases, the native
-- key list and two dated offline host inventories. Outputs preserve source and access roles.
SET TimeZone='UTC';
CREATE TEMP MACRO tsv(path) AS TABLE SELECT * FROM read_csv(path, delim='\t', header=true);
CREATE TEMP TABLE source_rows AS
    SELECT unnest(rows) AS item FROM read_json('{{source_evidence}}', sample_size=-1);
CREATE TEMP TABLE identities AS
    SELECT item.ordinal, item.occurrence_id, item.row_sha256, item.route, item.candidate_dois
    FROM source_rows;
CREATE TEMP TABLE originals AS
    SELECT item.ordinal, item.row_sha256, item.route, item.status, item.candidate_dois
    FROM (SELECT unnest(rows) AS item FROM read_json('{{classified}}'));
SELECT CASE WHEN EXISTS (FROM identities SELECT * EXCLUDE (occurrence_id)
                           EXCEPT ALL FROM originals SELECT * EXCLUDE (status))
    OR EXISTS (FROM originals SELECT * EXCLUDE (status)
                           EXCEPT ALL FROM identities SELECT * EXCLUDE (occurrence_id))
    OR EXISTS (SELECT ordinal FROM identities GROUP BY ordinal HAVING count(*)!=1)
    OR EXISTS (FROM identities WHERE occurrence_id IS NULL OR row_sha256 IS NULL)
    OR EXISTS (FROM originals WHERE NOT coalesce(CASE status
               WHEN 'same_doi_on_all_references' THEN len(candidate_dois)=1
               WHEN 'doi_on_some_references' THEN len(candidate_dois)=1
               WHEN 'multiple_dois' THEN len(list_distinct(candidate_dois))>1
               WHEN 'no_typed_doi' THEN len(candidate_dois)=0 ELSE false END,false)
               OR len(list_distinct(candidate_dois))!=len(candidate_dois))
    THEN error('Source and classified identities disagree') ELSE true END;
-- LEFT JOIN preserves native positions without a reference, a numbered item or a DOI.
CREATE TEMP TABLE references_by_original AS
    SELECT item.ordinal, list_sort(list(DISTINCT doi) FILTER (WHERE doi IS NOT NULL)) AS dois,
           string_agg(DISTINCT pos.route, '+' ORDER BY pos.route) AS route,
           bool_and(ref.native_ref IS NOT NULL AND coalesce(len(numbered.typed_dois),0)=1
                    AND doi IS NOT NULL) FILTER (WHERE pos IS NOT NULL) AS all_single
    FROM source_rows
    LEFT JOIN unnest(item.raw_records) AS r(record) ON true
    LEFT JOIN unnest(record.positions) AS p(pos) ON true
    LEFT JOIN unnest(pos."references") AS n(ref) ON true
    LEFT JOIN unnest(ref.numbered_items) AS i(numbered) ON true
    LEFT JOIN unnest(numbered.typed_dois) AS d(doi) ON true
    GROUP BY item.ordinal;
SELECT CASE WHEN EXISTS (
    FROM references_by_original r JOIN originals o USING (ordinal)
    WHERE coalesce(r.dois,[]) IS DISTINCT FROM o.candidate_dois
       OR coalesce(r.route,'no literal match') IS DISTINCT FROM o.route
       OR o.status IS DISTINCT FROM CASE WHEN r.dois IS NULL THEN 'no_typed_doi'
          WHEN len(r.dois)>1 THEN 'multiple_dois'
          WHEN r.all_single THEN 'same_doi_on_all_references' ELSE 'doi_on_some_references' END
) THEN error('Native reference positions disagree with the citation classification') ELSE true END;
CREATE TEMP TABLE physical AS
    SELECT ordinal, occurrence_id, row_sha256, route, reference_status AS status, doi
    FROM tsv('{{candidate_pairs}}');
CREATE TEMP TABLE expected AS
    SELECT ordinal, row_sha256, route, status, unnest(candidate_dois) AS doi FROM originals;
CREATE TEMP VIEW observed AS SELECT * EXCLUDE (occurrence_id) FROM physical;
SELECT CASE WHEN EXISTS (FROM expected EXCEPT ALL FROM observed)
    OR EXISTS (FROM observed EXCEPT ALL FROM expected)
    OR EXISTS (SELECT ordinal FROM originals GROUP BY ordinal HAVING count(*)>1)
    OR EXISTS (FROM physical p JOIN identities i USING (ordinal)
               WHERE p.occurrence_id IS DISTINCT FROM i.occurrence_id)
    THEN error('Physical and classified source positions disagree') ELSE true END;
CREATE TEMP TABLE aliases AS SELECT literal_key, acquisition_work FROM tsv('{{aliases}}');
SELECT CASE WHEN count(*)!=count(DISTINCT literal_key)
    OR EXISTS (SELECT acquisition_work FROM aliases INTERSECT SELECT literal_key FROM aliases)
    THEN error('Article aliases must have unique literal and terminal article identities') ELSE true END
FROM aliases;
CREATE TEMP TABLE native AS
    SELECT * FROM read_csv('{{native_keys}}', delim='\t', quote='', header=false,
                           columns={'doi':'VARCHAR'});
SELECT CASE WHEN count(*)!=count(DISTINCT doi) OR count_if(trim(doi)='')>0
    THEN error('Native roster keys must be nonempty and unique') ELSE true END FROM native;
CREATE TEMP TABLE hosts AS
    SELECT 'm1' AS expected_host, * FROM read_json('{{m_one}}')
    UNION ALL BY NAME SELECT 'm5' AS expected_host, * FROM read_json('{{m_five}}');
SELECT CASE WHEN count(*)!=2 OR count(DISTINCT host)!=2 OR count_if(
    host=expected_host AND only_doi IS NULL AND finished IS NOT NULL
    AND selected_roster_keys=(SELECT count(DISTINCT doi) FROM native)
    AND roster_sha256=(SELECT sha256(content) FROM read_blob('{{native_keys}}'))
)!=2 THEN error('Host inventory does not cover the supplied native roster') ELSE true END FROM hosts;
CREATE TEMP TABLE measured AS
    SELECT DISTINCT host, unnest(item.matching_dois) AS doi, item.kind AS kind,
           item.state AS state, item.object_sha256 AS object_sha256
    FROM (SELECT host, unnest(objects) AS item FROM hosts);
SELECT CASE WHEN EXISTS (SELECT doi FROM measured EXCEPT SELECT doi FROM native)
    OR EXISTS (SELECT 1 FROM measured WHERE state='verified_local_bytes'
               AND NOT coalesce(regexp_full_match(object_sha256, '[0-9a-f]{64}'),false))
    THEN error('Invalid recorded host object or off-roster DOI') ELSE true END;
CREATE TEMP TABLE held AS
    SELECT DISTINCT host, coalesce(acquisition_work,doi) AS work, kind, object_sha256
    FROM measured LEFT JOIN aliases ON doi=literal_key
    WHERE state='verified_local_bytes';
CREATE TEMP TABLE work_objects AS
    SELECT work, count(DISTINCT object_sha256) FILTER (WHERE host='m1' AND kind IN ('pdf','fulltext')) AS m1_bodies,
           count(DISTINCT object_sha256) FILTER (WHERE host='m5' AND kind IN ('pdf','fulltext')) AS m5_bodies,
           count(DISTINCT object_sha256) FILTER (WHERE host='m1' AND kind='abstract') AS m1_abstracts,
           count(DISTINCT object_sha256) FILTER (WHERE host='m5' AND kind='abstract') AS m5_abstracts
    FROM held GROUP BY work;
CREATE TEMP TABLE joined AS
    SELECT o.ordinal, i.occurrence_id, o.row_sha256, o.route, o.status, p.doi AS literal_doi,
           coalesce(a.acquisition_work,p.doi) AS indexed_work,
           n.doi IS NOT NULL AS literal_in_native_audit,
           ix.doi IS NOT NULL AS indexed_in_native_audit,
           coalesce(w.m1_bodies,0) AS m1_bodies, coalesce(w.m5_bodies,0) AS m5_bodies,
           coalesce(w.m1_abstracts,0) AS m1_abstracts, coalesce(w.m5_abstracts,0) AS m5_abstracts
    FROM originals o JOIN identities i USING (ordinal,row_sha256,route)
    LEFT JOIN physical p USING (ordinal,row_sha256,route,status)
    LEFT JOIN aliases a ON p.doi=a.literal_key LEFT JOIN native n ON p.doi=n.doi
    LEFT JOIN native ix ON ix.doi=coalesce(a.acquisition_work,p.doi)
    LEFT JOIN work_objects w ON coalesce(a.acquisition_work,p.doi)=w.work
    WHERE selected_work()='' OR coalesce(a.acquisition_work,p.doi)=selected_work();
SELECT CASE WHEN count(*)=0 THEN error('No matching input originals') ELSE true END FROM joined;
COPY (SELECT * FROM joined ORDER BY ordinal,literal_doi) TO '{{outdir}}/source-availability.tsv'
    (FORMAT CSV, DELIMITER '\t', HEADER);
COPY (SELECT status,route, CASE WHEN indexed_work='10.1128/msphere.00237-17' THEN 'Barberan compilation'
                             WHEN indexed_work IS NULL THEN 'no typed DOI' ELSE 'other work' END AS work_role,
      count(DISTINCT ordinal) AS originals, count(literal_doi) AS literal_pairs,
      count(DISTINCT indexed_work) AS indexed_works,
      count(DISTINCT ordinal) FILTER (WHERE m1_bodies>0) AS originals_with_m1_body,
      count(DISTINCT ordinal) FILTER (WHERE m5_bodies>0) AS originals_with_m5_body,
      count(DISTINCT ordinal) FILTER (WHERE m1_bodies>0 OR m5_bodies>0) AS originals_with_either_body,
      count(DISTINCT indexed_work) FILTER (WHERE m5_bodies>0) AS works_with_m5_body,
      count(DISTINCT indexed_work) FILTER (WHERE m5_abstracts>0) AS works_with_m5_abstract
      FROM joined GROUP BY ALL ORDER BY status,route,work_role)
    TO '{{outdir}}/summary.tsv' (FORMAT CSV, DELIMITER '\t', HEADER);
COPY (SELECT host, started, finished, selected_roster_keys, roster_sha256 FROM hosts ORDER BY host)
    TO '{{outdir}}/cutoffs.tsv' (FORMAT CSV, DELIMITER '\t', HEADER);

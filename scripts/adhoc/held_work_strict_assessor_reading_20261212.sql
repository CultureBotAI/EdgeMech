-- Compare verified body holdings with frozen field witnesses and assessor reading for EdgeMech #321, 2026-12-12.
-- Run DuckDB in an output directory with the named retained input files linked under input/.
-- Preload a one-row settings table with expected_census (integer) and only_doi (nullable varchar).
.bail on
CREATE MACRO headed(path) AS TABLE
  SELECT * FROM read_csv(path, delim='\t', header=true, all_varchar=true);
CREATE MACRO grouped_holdings(path) AS TABLE
  SELECT unnest(o.matching_dois) AS doi, o.record_sha256, o.object_sha256, o.size_bytes, o.kind
  FROM (SELECT unnest(objects) AS o FROM read_json_auto(path))
  WHERE o.state='verified_local_bytes' AND o.kind IN ('pdf','fulltext');
CREATE TABLE reports AS
  SELECT 'm1' AS expected_host,host,started,finished FROM read_json_auto('input/m1-native.json')
  UNION ALL
  SELECT 'm5',host,started,finished FROM read_json_auto('input/m5-native.json');
SELECT CASE WHEN count(*)!=2 OR count(DISTINCT expected_host)!=2
                  OR count(*) FILTER (expected_host=host AND started IS NOT NULL AND finished>=started)!=2
            THEN error('unexpected native report host or missing measurement clocks')
            ELSE count(*) END AS verified_hosts FROM reports;
CREATE TABLE all_bodies AS
  SELECT 'M1' AS host, * FROM grouped_holdings('input/m1-native.json')
  UNION ALL SELECT 'M5', * FROM grouped_holdings('input/m5-native.json');
CREATE TABLE v11 AS SELECT * FROM headed('input/m1-v11.tsv');
SELECT CASE WHEN EXISTS (
  (SELECT doi FROM all_bodies WHERE host='M1' EXCEPT SELECT doi FROM v11 WHERE body_records IS NOT NULL)
  UNION ALL
  (SELECT doi FROM v11 WHERE body_records IS NOT NULL EXCEPT SELECT doi FROM all_bodies WHERE host='M1')
) THEN error('v11 and native M1 body key sets differ') ELSE 'M1 body sets match' END AS check_m1;
CREATE TABLE works AS
  SELECT doi, bool_or(host='M1') AS m1_body, bool_or(host='M5') AS m5_body
  FROM all_bodies WHERE (SELECT only_doi FROM settings) IS NULL OR doi=(SELECT only_doi FROM settings)
  GROUP BY doi;
SELECT CASE WHEN count(*)=0 THEN error('no matching body works') ELSE count(*) END AS body_works FROM works;
CREATE TABLE census(ordinal BIGINT PRIMARY KEY, occurrence_id VARCHAR UNIQUE, row_sha256 VARCHAR, role VARCHAR);
COPY census FROM 'input/census.tsv' (FORMAT CSV, DELIMITER '\t', HEADER FALSE);
SELECT CASE WHEN count(*)!=(SELECT expected_census FROM settings) THEN error('census size') ELSE count(*) END AS census_rows FROM census;
CREATE TABLE reading(ordinal BIGINT, occurrence_id VARCHAR, row_sha256 VARCHAR, literal_doi VARCHAR,
                     indexed_doi VARCHAR, role VARCHAR, body VARCHAR, abstract VARCHAR, PRIMARY KEY(ordinal,literal_doi));
COPY reading FROM 'input/reading.tsv' (FORMAT CSV, DELIMITER '\t', HEADER FALSE);
CREATE TABLE classified(ordinal BIGINT, literal_doi VARCHAR, indexed_doi VARCHAR, occurrence_id VARCHAR,
                        row_sha256 VARCHAR, family VARCHAR, qualification VARCHAR, strict INTEGER NOT NULL CHECK (strict IN (0,1)),
                        PRIMARY KEY(ordinal,literal_doi));
COPY classified FROM 'input/classified.tsv' (FORMAT CSV, DELIMITER '\t', HEADER FALSE);
CREATE TABLE direct AS
 SELECT r.*, k.family,k.qualification,k.strict,
        CASE WHEN c.role IN ('authored','authored_and_historical') THEN 'M5'
             WHEN c.role='m1_only_six_axis' THEN 'M1'
             ELSE 'historical or unspecified' END AS assessor_host
 FROM reading r JOIN classified k USING(ordinal,occurrence_id,row_sha256,literal_doi,indexed_doi)
 JOIN census c USING(ordinal,occurrence_id,row_sha256,role);
SELECT CASE WHEN (SELECT count(*) FROM direct)!=(SELECT count(*) FROM reading)
                  OR (SELECT count(*) FROM direct)!=(SELECT count(*) FROM classified)
            THEN error('assessment identities, roles or literal/indexed DOI disagree')
            ELSE count(*) END AS attached_pairs FROM direct;
CREATE TABLE strict_pairs AS
 SELECT w.doi, p.ordinal::BIGINT AS ordinal,p.occurrence_id,p.row_sha256,p.family,p.qualification,c.role
 FROM headed('input/physical-strict-pairs.tsv') p JOIN works w USING(doi)
 LEFT JOIN census c ON c.ordinal=p.ordinal::BIGINT AND c.occurrence_id=p.occurrence_id AND c.row_sha256=p.row_sha256;
CREATE UNIQUE INDEX strict_key ON strict_pairs(doi,ordinal);
SELECT CASE WHEN count(*)>0 THEN error('census ordinal has different physical identity') ELSE 0 END AS mismatches
 FROM strict_pairs s JOIN census c USING(ordinal) WHERE s.role IS NULL;
CREATE TABLE cert AS
 SELECT x.doi,x.sole_or_all_pairs::BIGINT AS total,x.already_enrolled_pairs::BIGINT AS enrolled
 FROM headed('input/certificate.tsv.gz') x JOIN works w USING(doi) WHERE x.scope='all_keys';
CREATE UNIQUE INDEX cert_doi ON cert(doi);
CREATE TABLE witnesses AS
 SELECT w.doi,w.m1_body,w.m5_body,count(s.ordinal) AS strict_anywhere,
        count(s.role) AS strict_enrolled,count(s.ordinal)-count(s.role) AS strict_outside,
        min(s.ordinal) FILTER (s.role IS NOT NULL) AS first_enrolled,
        min(s.ordinal) FILTER (s.role IS NULL) AS first_outside
 FROM works w LEFT JOIN strict_pairs s USING(doi) GROUP BY w.doi,w.m1_body,w.m5_body;
SELECT CASE WHEN count(*)>0 THEN error('full-release or enrolled pair counts disagree with current field certificate')
            ELSE 0 END AS certificate_differences
 FROM witnesses w LEFT JOIN cert c USING(doi)
 WHERE c.doi IS NULL OR w.strict_anywhere!=c.total OR w.strict_enrolled!=c.enrolled;
CREATE TABLE passage AS SELECT * FROM headed('input/passage-adjudication.tsv');
CREATE UNIQUE INDEX one_passage_decision ON passage(ordinal,indexed_doi,assessor_host);
CREATE TABLE measured AS
 SELECT w.doi,d.*,s.role IS NOT NULL AS on_strict_pair,z.body_passage,z.original_scope
 FROM direct d JOIN works w ON d.indexed_doi=w.doi
 LEFT JOIN strict_pairs s ON s.doi=d.literal_doi AND s.ordinal=d.ordinal
 AND s.occurrence_id=d.occurrence_id AND s.row_sha256=d.row_sha256
 LEFT JOIN passage z ON z.ordinal::BIGINT=d.ordinal AND z.indexed_doi=d.indexed_doi AND z.assessor_host=d.assessor_host;
SELECT CASE WHEN count(*)>0 THEN error('missing or conflicting work-specific passage decision')
            ELSE 0 END AS unresolved_decisions
 FROM measured
 WHERE (body IN ('CONFIRMED_SELECTED_TEXT','PRIMARY_PDF_EXPLICITLY_UNREAD')
        AND coalesce(body_passage,'') NOT IN ('0','1'))
    OR (body_passage='1' AND body!='CONFIRMED_SELECTED_TEXT')
    OR (body_passage IS NOT NULL AND coalesce(original_scope,'')='');
SELECT CASE WHEN count(*)>0 THEN error('physical and direct strict flags disagree')
            ELSE 0 END AS strict_disagreements
 FROM measured WHERE on_strict_pair!=(strict=1);
CREATE TABLE counts AS
 SELECT doi,count(*) AS attached_pairs,
        count(*) FILTER(assessor_host='M5' AND body='CONFIRMED_SELECTED_TEXT') AS m5_selected_pairs,
        count(*) FILTER(assessor_host='M5' AND body_passage='1' AND on_strict_pair) AS m5_selected_strict,
        count(*) FILTER(assessor_host='M1' AND body='CONFIRMED_SELECTED_TEXT') AS m1_selected_pairs,
        count(*) FILTER(assessor_host='M1' AND body_passage='1' AND on_strict_pair) AS m1_selected_strict,
        count(*) FILTER(body='PRIMARY_PDF_EXPLICITLY_UNREAD') AS primary_pdf_unread
 FROM measured GROUP BY doi;
CREATE TEMP VIEW per_work AS
      SELECT w.*, coalesce(c.attached_pairs,0) AS attached_pairs,
             coalesce(c.m5_selected_pairs,0) AS m5_selected_pairs,coalesce(c.m5_selected_strict,0) AS m5_selected_strict,
             coalesce(c.m1_selected_pairs,0) AS m1_selected_pairs,coalesce(c.m1_selected_strict,0) AS m1_selected_strict,
             coalesce(c.primary_pdf_unread,0) AS primary_pdf_unread
      FROM witnesses w LEFT JOIN counts c USING(doi);
CREATE TABLE selected_evidence AS
 SELECT m.doi,m.ordinal,m.literal_doi,m.assessor_host,m.on_strict_pair,m.family,m.qualification,m.body,
        m.abstract,p.work_role,p.assessor_extent,p.earlier_other_reader,p.evidence AS locator
 FROM measured m JOIN headed('input/m5-evidence.tsv') p
 ON m.ordinal=p.ordinal::BIGINT AND m.literal_doi=p.literal_doi AND m.doi=p.doi
 AND m.occurrence_id=p.occurrence_id AND m.row_sha256=p.row_sha256 AND m.body=p.personal_body
 WHERE m.assessor_host='M5' AND m.body IN ('CONFIRMED_SELECTED_TEXT','PRIMARY_PDF_EXPLICITLY_UNREAD')
 UNION ALL
 SELECT m.doi,m.ordinal,m.literal_doi,m.assessor_host,m.on_strict_pair,m.family,m.qualification,m.body,
        m.abstract,'direct citation',p.original_extent,NULL,p.assessment_path
 FROM measured m JOIN headed('input/m1-evidence.tsv') p
 ON m.ordinal=p.ordinal::BIGINT AND m.doi=p.doi
 WHERE m.assessor_host='M1' AND m.body='CONFIRMED_SELECTED_TEXT' AND p.m1_assessor_body='selected_body';
CREATE UNIQUE INDEX selected_pair ON selected_evidence(ordinal,literal_doi);
SELECT CASE WHEN (SELECT count(*) FROM selected_evidence)!=count(*)
            THEN error('selected reader or explicit primary-PDF exception lacks work-specific provenance')
            ELSE count(*) END AS sourced_reading_rows
 FROM measured WHERE body IN ('CONFIRMED_SELECTED_TEXT','PRIMARY_PDF_EXPLICITLY_UNREAD');
COPY (SELECT host,started,finished FROM reports ORDER BY host)
 TO 'report-clocks.tsv' (FORMAT CSV, DELIMITER '\t', HEADER);
COPY (SELECT * FROM per_work ORDER BY doi) TO 'works.tsv' (FORMAT CSV, DELIMITER '\t', HEADER);
COPY (SELECT * FROM measured ORDER BY doi,ordinal,literal_doi)
 TO 'direct-reading.tsv' (FORMAT CSV, DELIMITER '\t', HEADER);
COPY (SELECT s.*,d.body AS direct_body_evidence,d.abstract AS direct_abstract_evidence
      FROM strict_pairs s LEFT JOIN direct d ON d.ordinal=s.ordinal AND d.literal_doi=s.doi
      AND d.occurrence_id=s.occurrence_id AND d.row_sha256=s.row_sha256
      WHERE s.role IS NOT NULL ORDER BY s.doi,s.ordinal)
 TO 'enrolled-strict.tsv' (FORMAT CSV, DELIMITER '\t', HEADER);
COPY (SELECT s.doi,s.ordinal,s.occurrence_id,s.row_sha256,s.family,s.qualification
      FROM strict_pairs s JOIN witnesses w ON s.doi=w.doi AND s.ordinal=w.first_outside
      ORDER BY s.doi)
 TO 'first-outside-witness.tsv' (FORMAT CSV, DELIMITER '\t', HEADER);
COPY (SELECT doi,assessor_host,on_strict_pair,body,abstract,count(*) AS pairs
      FROM measured GROUP BY ALL ORDER BY ALL)
 TO 'reading-categories.tsv' (FORMAT CSV, DELIMITER '\t', HEADER);
COPY (SELECT b.* FROM all_bodies b JOIN works w USING(doi) ORDER BY doi,host,record_sha256)
 TO 'body-objects.tsv' (FORMAT CSV, DELIMITER '\t', HEADER);
COPY (SELECT * FROM selected_evidence ORDER BY assessor_host,ordinal,doi)
 TO 'selected-reading-evidence.tsv' (FORMAT CSV, DELIMITER '\t', HEADER);
COPY (SELECT host_scope,count(*) AS held_works,
             count(*) FILTER (strict_anywhere>0) AS field_works,
             count(*) FILTER (strict_enrolled>0) AS enrolled_field_works,
             count(*) FILTER (strict_outside>0) AS works_with_outside_witness,
             count(*) FILTER (strict_anywhere>0 AND strict_enrolled=0) AS field_works_only_outside,
             sum(strict_enrolled) AS enrolled_field_pairs,sum(strict_outside) AS outside_field_pairs,
             count(*) FILTER (m5_selected_strict>0) AS works_read_by_m5_on_strict_pair,
             count(*) FILTER (m1_selected_strict>0) AS works_read_by_m1_on_strict_pair,
             count(*) FILTER (m5_selected_strict>0 OR m1_selected_strict>0) AS works_read_by_either_on_strict_pair
      FROM (SELECT *, 'either' AS host_scope FROM per_work
            UNION ALL SELECT *, 'M5' FROM per_work WHERE m5_body) entries
      GROUP BY host_scope ORDER BY host_scope)
 TO 'summary.tsv' (FORMAT CSV, DELIMITER '\t', HEADER);

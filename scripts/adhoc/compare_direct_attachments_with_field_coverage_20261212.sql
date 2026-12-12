-- Compare documented direct case attachments with qualifying release-wide DOI evidence.
-- Input files in the working directory are frozen TSVs plus the read-only field map.
-- SQLite CLI, 2026-12-12, EdgeMech source/citation coverage (#321).
-- Set @ordinal to one physical ordinal for a pilot, or NULL for the full census.
-- Writes pair evidence, alternative positions, changed keys, outstanding body keys and totals.
.bail on
.mode tabs
ATTACH 'file:map.sqlite?mode=ro' AS m;
ATTACH 'file:position-extent.sqlite?mode=ro' AS native;
CREATE TABLE authored(ordinal INTEGER, doi TEXT, indexed TEXT, PRIMARY KEY(ordinal,doi));
CREATE TABLE historical(ordinal INTEGER, doi TEXT, PRIMARY KEY(ordinal,doi));
CREATE TABLE historical_identity(ordinal INTEGER PRIMARY KEY, occurrence TEXT, digest TEXT);
CREATE TABLE census(ordinal INTEGER PRIMARY KEY, occurrence TEXT, digest TEXT, role TEXT);
.import authored.tsv authored
.import historical.tsv historical
.import history-ids.tsv historical_identity
.import census.tsv census
.import report-index.tsv reports
.import supplement.tsv supplement
.import plan.tsv plan
.import mapped-aliases.tsv aliases
CREATE UNIQUE INDEX literal_alias ON aliases(literal_key);
CREATE UNIQUE INDEX plan_key ON plan(scope,doi);
CREATE UNIQUE INDEX report_ordinal ON reports(ordinal);
CREATE UNIQUE INDEX supplement_pair ON supplement(ordinal,doi);

CREATE TEMP TABLE attachments AS
SELECT ordinal,doi,indexed,'authored' AS origin FROM authored WHERE @ordinal IS NULL OR ordinal=@ordinal
UNION ALL
SELECT ordinal,doi,doi,'historical' FROM historical WHERE @ordinal IS NULL OR ordinal=@ordinal;
CREATE UNIQUE INDEX direct_pair ON attachments(ordinal,doi);
CREATE TEMP TABLE check_inputs(ok INTEGER NOT NULL CHECK(ok=1));
INSERT INTO check_inputs SELECT count(*)>0 FROM attachments;
INSERT INTO check_inputs SELECT NOT EXISTS (
  SELECT 1 FROM attachments a
  LEFT JOIN census c USING(ordinal)
  LEFT JOIN historical_identity h USING(ordinal)
  LEFT JOIN reports r ON r.ordinal=CAST(a.ordinal AS TEXT)
  LEFT JOIN plan p ON p.scope='all_keys' AND p.doi=a.doi
  LEFT JOIN aliases x ON x.literal_key=a.doi
  WHERE p.doi IS NULL OR c.ordinal IS NULL OR r.ordinal IS NULL
     OR a.indexed IS NOT COALESCE(x.acquisition_work,a.doi)
     OR r.occurrence_id<>c.occurrence OR r.row_sha256<>c.digest OR r.census_role<>c.role
     OR (a.origin='historical' AND (c.role<>'historical_only' OR h.ordinal IS NULL OR h.occurrence<>c.occurrence OR h.digest<>c.digest))
     OR (a.origin='authored' AND c.role NOT IN ('authored','authored_and_historical'))
);

CREATE TEMP TABLE evidence AS
SELECT a.*, c.occurrence, c.digest,
  COALESCE(m.family,CASE WHEN s.ordinal IS NOT NULL THEN 'catalogue level one' END,'') AS family,
  COALESCE(m.qualification,s.attribution,'') AS qualification,
  CASE WHEN m.sole_or_all=1 OR s.attribution='unique_source_field' THEN 1 ELSE 0 END AS qualifies,
  r.report_path, r.report_sha256
FROM attachments a JOIN census c USING(ordinal)
JOIN reports r ON r.ordinal=CAST(a.ordinal AS TEXT)
LEFT JOIN m.lookup m ON m.ordinal=a.ordinal AND m.doi=a.doi
LEFT JOIN supplement s ON s.ordinal=CAST(a.ordinal AS TEXT) AND s.doi=a.doi
WHERE (m.ordinal IS NULL OR (m.occurrence_id=c.occurrence AND m.row_sha256=c.digest))
  AND (s.ordinal IS NULL OR (s.occurrence_id=c.occurrence AND s.row_sha256=c.digest))
  AND (m.ordinal IS NULL OR s.ordinal IS NULL);
CREATE UNIQUE INDEX evidence_pair ON evidence(ordinal,doi);
INSERT INTO check_inputs SELECT (SELECT count(*) FROM attachments)=(SELECT count(*) FROM evidence);

CREATE TEMP VIEW partial_positions AS
SELECT e.ordinal,e.doi,e.qualification,n.witnesses,
 (SELECT count(DISTINCT b.value) FROM json_each(n.witnesses,'$.candidate_positions') b) AS candidates,
 (SELECT count(DISTINCT json_extract(b.value,'$.position'))
  FROM json_each(n.witnesses,'$.bindings') b
  JOIN json_each(n.witnesses,'$.candidate_positions') c
   ON c.value=json_extract(b.value,'$.position')) AS matching
FROM evidence e LEFT JOIN native.works n USING(ordinal,doi)
WHERE e.qualification IN ('some_matching_fields','matched_some_alternative_positions');
INSERT INTO check_inputs SELECT NOT EXISTS (
  SELECT 1 FROM partial_positions WHERE matching=0 OR matching>=candidates
);

CREATE TEMP VIEW per_key AS
SELECT doi, count(*) AS attachment_pairs, sum(qualifies) AS qualifying_attachment_pairs,
       group_concat(ordinal) AS evidence_ordinals
FROM (SELECT * FROM evidence ORDER BY ordinal,doi) GROUP BY doi;
CREATE TEMP VIEW scope_keys AS
SELECT scope, p.doi, CAST(sole_or_all_pairs AS INTEGER)>0 AS qualified_anywhere,
       CAST(already_enrolled_pairs AS INTEGER)>0 AS qualified_in_census,
       COALESCE(k.attachment_pairs,0) AS attachment_pairs,
       COALESCE(k.qualifying_attachment_pairs,0) AS qualifying_attachment_pairs,
       COALESCE(k.evidence_ordinals,'') AS evidence_ordinals
FROM plan p LEFT JOIN per_key k USING(doi);
INSERT INTO check_inputs SELECT NOT EXISTS (
  SELECT 1 FROM scope_keys WHERE qualifying_attachment_pairs>0 AND qualified_in_census=0
);

.headers on
.once attachment-pairs.tsv
SELECT * FROM evidence ORDER BY ordinal,doi;
.once alternative-positions.tsv
SELECT * FROM partial_positions ORDER BY ordinal,doi;
.once changed-keys.tsv
SELECT * FROM scope_keys WHERE attachment_pairs>0 AND qualified_in_census=0 ORDER BY scope,doi;
.once scope-totals.tsv
SELECT scope,count(*) AS roster_keys,sum(qualified_anywhere) AS qualified_anywhere,
 sum(qualified_in_census) AS qualified_in_census,
 sum(qualified_anywhere AND NOT qualified_in_census) AS qualified_only_outside,
 sum(attachment_pairs>0) AS literal_attachment_keys,
 sum(qualified_anywhere OR attachment_pairs>0) AS union_anywhere,
 sum(qualified_in_census OR attachment_pairs>0) AS union_in_census,
 sum(qualified_anywhere AND NOT qualified_in_census AND attachment_pairs=0) AS union_only_outside,
 sum(NOT qualified_anywhere AND attachment_pairs>0) AS attachment_only_anywhere
FROM scope_keys GROUP BY scope ORDER BY scope;
.once indexed-scope-totals.tsv
WITH work AS (
 SELECT scope,COALESCE(x.acquisition_work,k.doi) AS doi,
  max(qualified_anywhere) AS anywhere,max(qualified_in_census) AS enrolled,
  max(attachment_pairs>0) AS attached
 FROM scope_keys k LEFT JOIN aliases x ON k.doi=x.literal_key
 WHERE qualified_anywhere OR attachment_pairs>0
 GROUP BY scope,COALESCE(x.acquisition_work,k.doi)
)
SELECT scope,sum(anywhere) AS qualified_works,sum(enrolled) AS qualified_in_census,
 sum(anywhere AND NOT enrolled) AS qualified_only_outside,sum(attached) AS attached_works,
 sum(anywhere OR attached) AS union_works,sum(enrolled OR attached) AS union_in_census,
 sum(anywhere AND NOT enrolled AND NOT attached) AS union_only_outside
FROM work GROUP BY scope ORDER BY scope;
.once outstanding-body-keys.tsv
SELECT p.scope,p.doi,p.witness_ordinal,p.occurrence_id,p.row_sha256,p.selected_qualification
FROM plan p JOIN scope_keys k USING(scope,doi)
WHERE p.scope IN ('either_host_body','m5_body')
  AND k.qualified_anywhere AND NOT k.qualified_in_census AND k.attachment_pairs=0
ORDER BY p.scope,p.doi;

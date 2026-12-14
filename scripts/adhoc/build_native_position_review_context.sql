-- Relate 1,115 documented-case memberships to native positions. Source/inputs
-- and checked outputs are described by the adjacent Python builder. 2026-12-14.
CREATE TABLE works(doi TEXT PRIMARY KEY, in_registered_roster INTEGER NOT NULL) WITHOUT ROWID;
CREATE TABLE positions(
    data_line INTEGER PRIMARY KEY, raw_index INTEGER NOT NULL, bacdive_id INTEGER NOT NULL,
    series TEXT NOT NULL, pointer TEXT NOT NULL, start_char INTEGER, end_char INTEGER,
    native_role TEXT NOT NULL, raw_doi_spelling TEXT, pmid TEXT, registered_series_doi TEXT,
    doi TEXT REFERENCES works, item_attribution_json TEXT
);
CREATE UNIQUE INDEX position_identity ON positions(
    series,pointer,ifnull(start_char,-1),ifnull(end_char,-1)
);
CREATE INDEX citing_record ON positions(bacdive_id,doi);
CREATE INDEX citing_work ON positions(doi,bacdive_id);
CREATE TABLE originals(
    ordinal INTEGER PRIMARY KEY, occurrence_id TEXT NOT NULL UNIQUE, row_sha256 TEXT NOT NULL,
    mixed_role TEXT NOT NULL, public_m5 INTEGER NOT NULL, registered_m5 INTEGER NOT NULL
);
INSERT INTO originals
SELECT p.o,p.occ,p.h,p.role,u.o IS NOT NULL,r.o IS NOT NULL
FROM c.ph AS p LEFT JOIN c.pub AS u USING(o,occ,h) LEFT JOIN c.reg AS r USING(o,occ,h)
WHERE p.pred!='biolink:subclass_of';
CREATE TABLE case_records(
    ordinal INTEGER REFERENCES originals, bacdive_id INTEGER, PRIMARY KEY(ordinal,bacdive_id)
) WITHOUT ROWID;
INSERT INTO case_records
SELECT r.o,r.rec FROM c.case_record r JOIN c.ph p USING(o,occ,pred)
JOIN originals o ON (r.o,r.occ,p.h)=(o.ordinal,o.occurrence_id,o.row_sha256);
CREATE INDEX record_cases ON case_records(bacdive_id,ordinal);
CREATE TABLE direct_decisions(
    ordinal INTEGER REFERENCES originals, occurrence_id TEXT NOT NULL, row_sha256 TEXT NOT NULL,
    doi TEXT REFERENCES works, indexed_work TEXT, family TEXT NOT NULL, qualification TEXT NOT NULL,
    strict INTEGER NOT NULL, PRIMARY KEY(ordinal,doi,indexed_work)
) WITHOUT ROWID;
CREATE INDEX direct_by_work ON direct_decisions(doi,ordinal);
CREATE TABLE source_inputs(input TEXT PRIMARY KEY,sha256 TEXT NOT NULL) WITHOUT ROWID;
CREATE TABLE snapshot(cutoff INTEGER NOT NULL,selected_doi TEXT,selected_indexed_work TEXT);
CREATE TABLE article_keys(doi TEXT PRIMARY KEY REFERENCES works, indexed_work TEXT NOT NULL) WITHOUT ROWID;
CREATE INDEX indexed_articles ON article_keys(indexed_work);
CREATE VIEW position_context AS
SELECT p.data_line,p.bacdive_id,p.doi,r.ordinal,o.occurrence_id,o.row_sha256,
       o.mixed_role,o.public_m5,o.registered_m5,p.series,p.pointer,p.start_char,p.end_char,
       p.native_role,p.registered_series_doi
FROM positions p JOIN case_records r USING(bacdive_id) JOIN originals o USING(ordinal)
WHERE p.doi IS NOT NULL;
CREATE VIEW original_work_context AS
SELECT ordinal,occurrence_id,row_sha256,doi,public_m5,registered_m5,
       count(*) AS citing_positions,count(DISTINCT bacdive_id) AS citing_records,
       max(native_role IN ('reference','reference_doi')) AS numbered_reference,
       max(native_role IN ('bibliography','bibliography_doi')) AS external_bibliography,
       max(series='literal') AS has_literal_span,
       max(series='pmid_item') AS has_pmid_assignment,
       max(series='title_item') AS has_title_assignment,
       max(registered_series_doi IS NULL) AS has_inclusive_only_assignment
FROM position_context GROUP BY ordinal,doi;
CREATE VIEW original_indexed_work_context AS
SELECT ordinal,occurrence_id,row_sha256,k.indexed_work,public_m5,registered_m5,
       count(DISTINCT p.doi) AS literal_keys,count(DISTINCT data_line) AS citing_positions,
       count(DISTINCT bacdive_id) AS citing_records,
       max(native_role IN ('reference','reference_doi')) AS numbered_reference,
       max(native_role IN ('bibliography','bibliography_doi')) AS external_bibliography,
       max(series='literal') AS has_literal_span,max(series='pmid_item') AS has_pmid_assignment,
       max(series='title_item') AS has_title_assignment,
       max(registered_series_doi IS NULL) AS has_inclusive_only_assignment
FROM position_context p JOIN article_keys k USING(doi) GROUP BY ordinal,k.indexed_work;
CREATE VIEW indexed_work_coverage AS
WITH articles AS (
    SELECT indexed_work,count(*) AS roster_spellings FROM article_keys GROUP BY indexed_work
), ctx AS (
    SELECT indexed_work,count(*) AS mixed_context,sum(public_m5) AS public_context,
           sum(registered_m5) AS registered_context,sum(citing_positions) AS position_originals,
           sum(numbered_reference AND NOT external_bibliography) AS numbered_only,
           sum(external_bibliography AND NOT numbered_reference) AS bibliography_only,
           sum(numbered_reference AND external_bibliography) AS both_lists
    FROM original_indexed_work_context GROUP BY indexed_work
)
SELECT a.*,coalesce(mixed_context,0) AS mixed_context,coalesce(public_context,0) AS public_m5_context,
       coalesce(registered_context,0) AS registered_m5_context,
       coalesce(position_originals,0) AS mixed_position_originals,
       coalesce(numbered_only,0) AS mixed_numbered_only,
       coalesce(bibliography_only,0) AS mixed_bibliography_only,
       coalesce(both_lists,0) AS mixed_both_lists
FROM articles a LEFT JOIN ctx USING(indexed_work);
CREATE VIEW work_coverage AS
WITH cx AS (
    SELECT doi,count(*) AS m,sum(public_m5) AS p,sum(registered_m5) AS r
    FROM original_work_context GROUP BY doi
), strict_pairs AS (
    SELECT DISTINCT d.ordinal,d.doi,o.public_m5,o.registered_m5
    FROM direct_decisions d JOIN originals o USING(ordinal) WHERE strict=1
), dx AS (
    SELECT doi,count(*) AS m,sum(public_m5) AS p,sum(registered_m5) AS r
    FROM strict_pairs GROUP BY doi
)
SELECT w.doi,coalesce(cx.m,0) AS mixed_context,coalesce(cx.p,0) AS public_m5_context,
       coalesce(cx.r,0) AS registered_m5_context,coalesce(dx.m,0) AS mixed_strict,
       coalesce(dx.p,0) AS public_m5_strict,coalesce(dx.r,0) AS registered_m5_strict
FROM works w LEFT JOIN cx USING(doi) LEFT JOIN dx USING(doi);
CREATE VIEW work_position_coverage AS
WITH native_counts AS (
    SELECT doi,count(*) AS assigned_positions,count(DISTINCT bacdive_id) AS native_records,
           sum(series='literal' AND native_role='reference_doi') AS literal_numbered,
           sum(series='literal' AND native_role='bibliography_doi') AS literal_bibliography,
           sum(series='pmid_item') AS pmid_positions,sum(series='title_item') AS title_positions,
           sum(registered_series_doi IS NULL) AS inclusive_only_positions
    FROM positions WHERE doi IS NOT NULL GROUP BY doi
), mixed AS (
    SELECT doi,sum(citing_positions) AS position_originals,
           sum(numbered_reference AND NOT external_bibliography) AS numbered_only,
           sum(external_bibliography AND NOT numbered_reference) AS bibliography_only,
           sum(external_bibliography AND numbered_reference) AS both_lists,
           sum(has_inclusive_only_assignment) AS inclusive_only_context
    FROM original_work_context GROUP BY doi
), strict_with_context AS (
    SELECT x.doi,count(*) AS matches FROM original_work_context x
    WHERE EXISTS(SELECT 1 FROM direct_decisions d
                 WHERE (d.ordinal,d.doi)=(x.ordinal,x.doi) AND d.strict=1)
    GROUP BY x.doi
)
SELECT c.*,w.in_registered_roster,
       coalesce(n.assigned_positions,0) AS assigned_positions,
       coalesce(n.native_records,0) AS native_records,
       coalesce(n.literal_numbered,0) AS literal_numbered,
       coalesce(n.literal_bibliography,0) AS literal_bibliography,
       coalesce(n.pmid_positions,0) AS pmid_positions,
       coalesce(n.title_positions,0) AS title_positions,
       coalesce(n.inclusive_only_positions,0) AS inclusive_only_positions,
       coalesce(m.position_originals,0) AS mixed_position_originals,
       coalesce(m.numbered_only,0) AS mixed_numbered_only,
       coalesce(m.bibliography_only,0) AS mixed_bibliography_only,
       coalesce(m.both_lists,0) AS mixed_both_lists,
       coalesce(m.inclusive_only_context,0) AS mixed_with_inclusive_only_position,
       coalesce(s.matches,0) AS mixed_strict_with_record_context
FROM work_coverage c JOIN works w USING(doi)
LEFT JOIN native_counts n USING(doi) LEFT JOIN mixed m USING(doi)
LEFT JOIN strict_with_context s USING(doi);

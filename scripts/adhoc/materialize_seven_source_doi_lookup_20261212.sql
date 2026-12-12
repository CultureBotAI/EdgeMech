-- Reproduce the seven-family September bibliographic index, 2026-12-12.
-- Inputs are the launcher's authenticated SQLite/TSV snapshots and JSON projections.
-- Output is a SQLite database of physical original–DOI pairs (EdgeMech coverage).
.bail on
ATTACH 'file:release-field-citation-evidence-20261212/full.sqlite?mode=ro&immutable=1' AS literal;
ATTACH 'file:bacdive-field-dois-outside-release-cell-20261212/position-extent/full.sqlite?mode=ro&immutable=1' AS outside;
ATTACH 'file:collection-taxid-reviewer-777-20261212/verified/full.sqlite?mode=ro&immutable=1' AS collection;
ATTACH 'file:bacdive-lpsn-reviewer-coverage-776-20261212/full.sqlite?mode=ro&immutable=1' AS names;
.mode tabs
CREATE TEMP TABLE gram(ordinal INTEGER,occurrence_id TEXT,row_sha256 TEXT,doi TEXT,common TEXT);
.import variable.tsv gram
CREATE TEMP TABLE census(ordinal INTEGER PRIMARY KEY,occurrence_id TEXT,row_sha256 TEXT,role TEXT);
.import selected-census.tsv census
CREATE TEMP TABLE allpairs AS
SELECT 'released DOI' family,ordinal,occurrence_id,row_sha256,doi,map_status as qualification FROM literal.originals
WHERE ordinal BETWEEN :first AND :last
ORDER BY ordinal;
-- Retain the original lookup's physical insertion order independently of query plans.
INSERT INTO allpairs
SELECT 'nonliteral DOI',o.ordinal,o.occurrence_id,o.row_sha256,w.doi,
       CASE WHEN support='direct_field' then json_extract(witnesses,'$.position_extent') else support end
FROM outside.originals o
JOIN outside.works w USING(ordinal)
WHERE o.ordinal BETWEEN :first AND :last
ORDER BY w.doi,w.ordinal;
INSERT INTO allpairs
SELECT 'collection field',o.ordinal,o.occurrence_id,o.row_sha256,d.doi,
       CASE d.qualified when 1 then 'qualified_owner' else 'possible_owner_only' end
FROM collection.originals o
JOIN collection.deposit_fields d USING(ordinal)
WHERE o.ordinal BETWEEN :first AND :last
ORDER BY d.doi,d.ordinal;
INSERT INTO allpairs
SELECT 'LPSN name field',o.ordinal,o.occurrence_id,o.row_sha256,r.doi,'own_name_reference'
FROM names.originals o
JOIN names.roles r USING(ordinal)
WHERE r.role='bacdive_name_field' AND o.ordinal BETWEEN :first AND :last
ORDER BY r.doi,r.ordinal;
INSERT INTO allpairs
SELECT 'variable-Gram field',ordinal,occurrence_id,row_sha256,doi,
       CASE common when 'true' then 'common_to_all_matching_fields' else 'some_matching_fields_only' end
FROM gram
WHERE doi<>'';
CREATE INDEX temp.allpairs_by_ordinal ON allpairs(ordinal,doi);
.headers on

CREATE TEMP TABLE compact(ordinal INTEGER,doi TEXT,pos INTEGER,ref TEXT,item_ptr TEXT,field_ptr_sha TEXT);
.import compact-links.tsv compact
CREATE TEMP TABLE nativebt(ordinal INTEGER,occurrence_id TEXT,row_sha256 TEXT,doi TEXT,pos INTEGER,field_count INTEGER,with_doi INTEGER);
.import native-fields.tsv nativebt
CREATE TEMP TABLE compact_original(ordinal INTEGER PRIMARY KEY,occurrence_id TEXT,row_sha256 TEXT,pos INTEGER);
.import compact-originals.tsv compact_original
CREATE TEMP TABLE gram_addr(ordinal INTEGER PRIMARY KEY,pos INTEGER);
.import variable-address.tsv gram_addr
CREATE TEMP TABLE historical_raw(ordinal INTEGER,occurrence_id TEXT,row_sha256 TEXT,disposition TEXT,extent TEXT,candidates INTEGER,ref TEXT,item_pointer TEXT,doi TEXT,alternative TEXT,member TEXT,locator TEXT,released TEXT);
.import --skip 1 selected-history.tsv historical_raw
CREATE TEMP TABLE baddr AS
SELECT n.ordinal,n.doi,
       json_object(
           'compact_original',
           '/field_originals/'||o.pos,
           'compact_link_positions',json_group_array(k.pos ORDER BY k.pos),
           'complete_native',
           '/rows/'||n.pos,
           'matching_fields',n.field_count,
           'fields_with_doi',n.with_doi) AS address
FROM nativebt n
JOIN compact_original o USING(ordinal,occurrence_id,row_sha256)
JOIN compact k USING(ordinal,doi)
GROUP BY n.ordinal,n.doi;
CREATE UNIQUE INDEX temp.baddr_key ON baddr(ordinal,doi);
INSERT INTO allpairs
SELECT 'BactoTraits field',ordinal,occurrence_id,row_sha256,doi,
       CASE WHEN field_count=1 AND with_doi=1 THEN 'single_matching_bactotraits_field'
            WHEN field_count=with_doi THEN 'all_matching_bactotraits_fields'
            ELSE 'some_matching_bactotraits_fields' END
FROM nativebt;
INSERT INTO allpairs
SELECT 'historical BacDive replay',ordinal,occurrence_id,row_sha256,doi,'reconstructed_single_generating_field'
FROM historical_raw
WHERE ordinal IN(3068004,3152368);

CREATE TABLE sources(family_id INTEGER PRIMARY KEY,family TEXT NOT NULL UNIQUE,path_under_evidence_root TEXT NOT NULL,sha256 TEXT NOT NULL,lookup_in_source TEXT NOT NULL,secondary_path TEXT,secondary_sha256 TEXT);
INSERT INTO sources VALUES
(1,'released DOI',
    'release-field-citation-evidence-20261212/full.sqlite',
    '92bd65c0045c8824f324f7c38e8ba99413f214fafb622927aecb6236a9733030',
    'originals WHERE ordinal=:ordinal AND doi=:doi',NULL,NULL),
(2,'nonliteral DOI',
    'bacdive-field-dois-outside-release-cell-20261212/position-extent/full.sqlite',
    'a667c2d78427cd005f4ff153f79494b19c0ad85b1e4e367e23e3c71a11a5b4d5',
    'works JOIN originals USING(ordinal) WHERE ordinal=:ordinal AND doi=:doi',NULL,NULL),
(3,'collection field',
    'collection-taxid-reviewer-777-20261212/verified/full.sqlite',
    '2145f9c5014cca864afa9074061725eacce4d41ad2ee74c2f6da0051f9caa35f',
    'deposit_fields JOIN originals USING(ordinal) WHERE ordinal=:ordinal AND doi=:doi',NULL,NULL),
(4,'LPSN name field',
    'bacdive-lpsn-reviewer-coverage-776-20261212/full.sqlite',
    '500d70077387247e98875827d118e4e971f440b20dd19065383ab55f21e9dd25',
    'roles JOIN originals USING(ordinal) WHERE ordinal=:ordinal AND doi=:doi AND role=''bacdive_name_field'' AND item=0',NULL,NULL),
(5,'variable-Gram field',
    'bacdive-variable-gram-field-references-20261211/verified-889/full.json.gz',
    '74a54662c8ed9cae4a30ff6d81652e5703d4d96ad512f06413ee3b7d29e84643',
    'JSON pointer in pair_locator, with doi_possible and doi_common on that row',NULL,NULL),
(6,'BactoTraits field',
    'bactotraits-field-literal-ledger-728-20261211/full.json.gz',
    'b2dce015fe2a9af59bc1c635a06ae8904540b68a0f19106118d2b08c20399df3',
    'pair_locator gives /field_originals/i plus integer positions in /field_links and row in secondary /rows',
    'bactotraits-native-citation-lookup-20261210/full-732.json.gz',
    'e06226a43d651346f642fa2a2b84357fb9fdb5ee201262d7d4bfe459d31963d8'),
(7,'historical BacDive replay',
    'historical-only-own-field-772-20261212/historical-77.tsv',
    'c3be1944398d04d13529d40adc6558b163496c5bb90dcdff3168a01e2c7eea6c',
    'TSV by ordinal and qualified_literal_doi; pair_locator gives the per-case source file, hash and numbered-item pointer',NULL,NULL);
CREATE TABLE qualities(quality_id INTEGER PRIMARY KEY,qualification TEXT NOT NULL UNIQUE,sole_or_all INTEGER NOT NULL CHECK(sole_or_all IN(0,1)));
INSERT INTO qualities(qualification,sole_or_all)
SELECT DISTINCT qualification,qualification IN (
    'matched_unique_position',
    'matched_all_alternative_positions',
    'single_matching_field',
    'all_matching_fields',
    'own_name_reference',
    'qualified_owner',
    'common_to_all_matching_fields',
    'single_matching_bactotraits_field',
    'all_matching_bactotraits_fields',
    'reconstructed_single_generating_field')
FROM allpairs
ORDER BY qualification;
CREATE TABLE originals(ordinal INTEGER PRIMARY KEY,occurrence_id TEXT UNIQUE NOT NULL,row_sha256 TEXT NOT NULL,census_role TEXT);
INSERT INTO originals
SELECT DISTINCT p.ordinal,p.occurrence_id,p.row_sha256,c.role
FROM allpairs p
LEFT JOIN census c USING(ordinal,occurrence_id,row_sha256);
CREATE TABLE pairs(ordinal INTEGER NOT NULL REFERENCES originals,doi TEXT NOT NULL,family_id INTEGER NOT NULL REFERENCES sources,quality_id INTEGER NOT NULL REFERENCES qualities,pair_locator TEXT,PRIMARY KEY(ordinal,doi)) WITHOUT ROWID;
INSERT INTO pairs
SELECT p.ordinal,p.doi,s.family_id,q.quality_id,
       CASE s.family_id
           WHEN 5 THEN '/rows/'||g.pos
           WHEN 6 THEN b.address
           WHEN 7 THEN json_object(
               'member',h.member,
               'sha256',CASE p.ordinal
           WHEN 3068004 THEN '3e01e98f2579f6604569f7ddba4035dea1ea717632ff3ca830f30ee57fc4cfcb'
                 ELSE '1e1ddffe4aab9d1f5028c73f0a1af799fa916a2048fa474897f0a0a782fd07d2' END,
               'reference_id',h.ref,
               'numbered_item',h.item_pointer)
       END
FROM allpairs p
JOIN sources s USING(family)
JOIN qualities q USING(qualification)
LEFT JOIN gram_addr g ON g.ordinal=p.ordinal AND s.family_id=5
LEFT JOIN baddr b ON b.ordinal=p.ordinal AND b.doi=p.doi AND s.family_id=6
LEFT JOIN historical_raw h ON h.ordinal=p.ordinal AND s.family_id=7;
CREATE INDEX pairs_by_doi ON pairs(doi,ordinal);
CREATE VIEW lookup AS SELECT o.ordinal,o.occurrence_id,o.row_sha256,p.doi,s.family,q.qualification,q.sole_or_all,o.census_role,s.path_under_evidence_root,s.sha256 AS source_sha256,s.lookup_in_source,p.pair_locator,s.secondary_path,s.secondary_sha256 FROM pairs p JOIN originals o USING(ordinal) JOIN sources s USING(family_id) JOIN qualities q USING(quality_id);

CREATE TEMP TABLE validation(ok INTEGER NOT NULL CHECK(ok=1));
-- Check every exported locator digest against the bytes the launcher authenticated.
CREATE TEMP TABLE authenticated(path TEXT PRIMARY KEY, sha256 TEXT NOT NULL);
.import authenticated.tsv authenticated
INSERT INTO validation
SELECT NOT EXISTS (
    SELECT path_under_evidence_root, sha256 FROM sources
    UNION SELECT secondary_path, secondary_sha256 FROM sources WHERE secondary_path IS NOT NULL
    UNION SELECT json_extract(pair_locator,'$.member'), json_extract(pair_locator,'$.sha256')
          FROM pairs WHERE family_id=7
    EXCEPT SELECT path, sha256 FROM authenticated
);
INSERT INTO validation SELECT
    (SELECT count(*) FROM (SELECT ordinal,doi FROM compact EXCEPT SELECT ordinal,doi FROM nativebt))=0
    AND (SELECT count(*) FROM (SELECT ordinal,doi FROM nativebt EXCEPT SELECT ordinal,doi FROM compact))=0
    AND (SELECT count(*) FROM nativebt AS n LEFT JOIN compact_original AS c USING(ordinal,occurrence_id,row_sha256) WHERE c.ordinal IS NULL)=0
    AND (SELECT count(*) FROM lookup WHERE family IN ('variable-Gram field','BactoTraits field','historical BacDive replay') AND pair_locator IS NULL)=0
    AND (SELECT count(*) FROM pairs)=CASE WHEN :pilot=1 THEN 1 ELSE 372312 END
    AND (SELECT count(*) FROM originals)=CASE WHEN :pilot=1 THEN 1 ELSE 371453 END
    AND (SELECT count(*) FROM lookup WHERE ordinal=160219 AND doi='10.1099/00207713-45-2-297' AND sole_or_all=1 AND census_role='authored')=1
    AND NOT EXISTS(SELECT 1 FROM pragma_foreign_key_check)
    AND (SELECT integrity_check FROM pragma_integrity_check)='ok';

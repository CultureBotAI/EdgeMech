-- Compare chosen DOI witnesses to field evidence for EdgeMech #321, 2026-12-12.
-- Run in SQLite with main.lookup, main.originals, comp.works and comp.originals.
-- Import sealed TSVs as temp.roster, temp.work_records and temp.catalogue. Bind :target
-- to a single pilot DOI or NULL for the full run. Output is one row per DOI.
CREATE TEMP TABLE requested AS
SELECT doi, CAST(bacdive_id AS INTEGER) AS record_id,
       CAST(raw_record_index AS INTEGER) AS record_index, route,
       CAST(physical_ordinal AS INTEGER) AS ordinal, occurrence_id, row_sha256
FROM roster WHERE :target IS NULL OR doi = :target;
CREATE UNIQUE INDEX requested_key ON requested(doi);

CREATE TEMP TABLE proof (
    nonempty INTEGER NOT NULL CHECK(nonempty = 1),
    identities INTEGER NOT NULL CHECK(identities = 1),
    record_matches INTEGER NOT NULL CHECK(record_matches = 1),
    catalogue_disjoint INTEGER NOT NULL CHECK(catalogue_disjoint = 1),
    catalogue_qualifications INTEGER NOT NULL CHECK(catalogue_qualifications = 1)
);
CREATE UNIQUE INDEX temp.catalogue_pair ON catalogue(ordinal,doi);
CREATE UNIQUE INDEX temp.work_record_pair ON work_records(doi,bacdive_id);
INSERT INTO proof SELECT
    EXISTS(SELECT 1 FROM requested),
    NOT EXISTS (
        SELECT 1 FROM requested r JOIN main.originals o USING(ordinal)
        WHERE r.occurrence_id IS NOT o.occurrence_id OR r.row_sha256 IS NOT o.row_sha256
    ) AND NOT EXISTS (
        SELECT 1 FROM requested r JOIN catalogue c ON r.ordinal = CAST(c.ordinal AS INTEGER)
        WHERE r.occurrence_id IS NOT c.occurrence_id OR r.row_sha256 IS NOT c.row_sha256
    ),
    NOT EXISTS (
        SELECT 1 FROM requested r LEFT JOIN work_records w
          ON w.doi=r.doi AND w.bacdive_id=CAST(r.record_id AS TEXT)
        WHERE w.raw_record_index IS NOT CAST(r.record_index AS TEXT)
    ) AND NOT EXISTS (
        SELECT 1 FROM requested r JOIN comp.originals o USING(ordinal)
        WHERE r.record_index IS NOT o.record_index OR r.occurrence_id IS NOT o.occurrence_id
           OR r.row_sha256 IS NOT o.row_sha256
    ),
    NOT EXISTS (SELECT 1 FROM catalogue c JOIN main.originals o
                ON o.ordinal = CAST(c.ordinal AS INTEGER)),
    NOT EXISTS (SELECT 1 FROM catalogue WHERE attribution IS NULL OR
                attribution NOT IN ('unique_source_field','alternative_fields_different_numbered_sources'));

-- This source includes record indexes and typed reference evidence even when a
-- release cell is empty or names another work. Other maps do not all carry
-- record indexes, so we use this one source for the same-record alternatives.
CREATE TEMP TABLE alternate_rows AS
SELECT r.doi, o.ordinal, o.occurrence_id, o.row_sha256,
       coalesce(json_extract(w.witnesses,'$.position_extent'),w.support) AS qualification
FROM requested r JOIN comp.works w ON w.doi=r.doi
JOIN comp.originals o ON o.ordinal=w.ordinal AND o.record_index=r.record_index
WHERE o.ordinal <> r.ordinal;
CREATE INDEX temp.alternate_keys ON alternate_rows(doi, ordinal);
CREATE TEMP TABLE alternate_proof (matches_source INTEGER NOT NULL CHECK(matches_source=1));
INSERT INTO alternate_proof SELECT NOT EXISTS (
    SELECT 1 FROM alternate_rows a LEFT JOIN main.lookup p
        ON p.ordinal=a.ordinal AND p.doi=a.doi
    WHERE p.family IS NOT 'nonliteral DOI' OR p.qualification IS NOT a.qualification
       OR p.occurrence_id IS NOT a.occurrence_id OR p.row_sha256 IS NOT a.row_sha256
);

-- Prefer a field with an explicit record pointer to a reconstructed candidate
-- if both give the same degree of coverage across possible source positions.
WITH alternatives AS (
    SELECT a.*, p.sole_or_all,
           row_number() OVER (PARTITION BY a.doi ORDER BY p.sole_or_all DESC,
               (a.qualification IN ('single_matching_field','all_matching_fields','some_matching_fields')) DESC,
               a.ordinal) AS preference
    FROM alternate_rows a JOIN main.lookup p ON p.ordinal=a.ordinal AND p.doi=a.doi
)
SELECT r.doi, r.record_id AS bacdive_id, r.record_index AS raw_record_index, r.route,
       r.ordinal AS selected_ordinal, r.occurrence_id, r.row_sha256,
       coalesce(p.family, CASE WHEN c.doi IS NOT NULL THEN 'catalogue level one' END) AS exact_source,
       coalesce(p.qualification,c.attribution) AS exact_qualification,
       coalesce(p.sole_or_all,CASE WHEN c.doi IS NOT NULL THEN c.attribution='unique_source_field' END) AS exact_sole_or_all,
       a.ordinal AS alternative_ordinal, a.occurrence_id AS alternative_occurrence_id,
       a.row_sha256 AS alternative_row_sha256, a.qualification AS alternative_qualification,
       a.sole_or_all AS alternative_sole_or_all
FROM requested r
LEFT JOIN main.lookup p ON p.ordinal=r.ordinal AND p.doi=r.doi
LEFT JOIN catalogue c ON c.ordinal=CAST(r.ordinal AS TEXT) AND c.doi=r.doi
LEFT JOIN alternatives a ON a.doi=r.doi AND a.preference=1
ORDER BY r.doi;

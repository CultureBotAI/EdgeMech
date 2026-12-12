-- Group the seven-map citation lookup by documented article identity for the
-- September EdgeMech review campaign (#321), 2026-12-12. Output is one TSV row
-- per acquisition DOI. Open lookup.sqlite with sqlite3 -readonly and set
-- :witness_file to the published six-witness JSON before reading this file.
-- Verify the source manifest for the lookup before running this report.
-- Set :ordinal to one physical original for a pilot; leave it NULL for all.
.bail on
.headers on
.mode tabs

-- Full and one-original lookups share the same schema. Refuse to report a
-- subset as the complete frozen population, or an absent ordinal as a pilot.
CREATE TEMP TABLE requested_scope (
    valid INTEGER NOT NULL CONSTRAINT expected_population_or_present_ordinal CHECK (valid = 1)
);
INSERT INTO requested_scope
SELECT CASE WHEN :ordinal IS NULL THEN
    (SELECT count(*) FROM originals) = 371453 AND
    (SELECT count(*) FROM pairs) = 372312 AND
    (SELECT count(DISTINCT doi) FROM pairs) = 3390
ELSE
    typeof(:ordinal) = 'integer' AND :ordinal > 0 AND
    EXISTS (SELECT 1 FROM lookup WHERE ordinal = :ordinal)
END;

CREATE TEMP TABLE alias_evidence (
    document BLOB NOT NULL CHECK (
        lower(hex(sha3(document, 256))) =
            'bcf76fa8dbf5007028aa486aa49d3d0bf17b67ca8d17dabc1f1af4883498215e'
    )
);
INSERT INTO alias_evidence VALUES (readfile(:witness_file));

CREATE TEMP TABLE acquisition_aliases (
    literal_doi TEXT PRIMARY KEY NOT NULL,
    acquisition_doi TEXT NOT NULL
);
INSERT INTO acquisition_aliases
SELECT DISTINCT
    match.value ->> '$.raw_mention.normalized_doi',
    match.value ->> '$.external_acquisition.doi'
FROM alias_evidence,
     json_each(cast(document AS TEXT), '$.occurrences') AS occurrence,
     json_each(occurrence.value, '$.acquisition_matches') AS match;

SELECT
    coalesce(a.acquisition_doi, l.doi) AS acquisition_doi,
    count(DISTINCT l.doi) AS literal_keys,
    count(*) AS original_doi_pairs,
    count(DISTINCT l.ordinal) AS originals,
    sum(l.sole_or_all) AS qualified_pairs,
    count(DISTINCT l.ordinal) FILTER (WHERE l.sole_or_all = 1) AS qualified_originals,
    count(l.census_role) AS census_pairs,
    count(DISTINCT l.ordinal) FILTER (WHERE l.census_role IS NOT NULL) AS census_originals,
    count(*) FILTER (WHERE l.census_role IS NOT NULL AND l.sole_or_all = 1) AS qualified_census_pairs,
    count(DISTINCT l.ordinal) FILTER (
        WHERE l.census_role IS NOT NULL AND l.sole_or_all = 1
    ) AS qualified_census_originals
FROM lookup AS l
LEFT JOIN acquisition_aliases AS a ON a.literal_doi = l.doi
WHERE l.ordinal BETWEEN coalesce(:ordinal, 1) AND coalesce(:ordinal, 9223372036854775807)
GROUP BY coalesce(a.acquisition_doi, l.doi)
ORDER BY acquisition_doi;

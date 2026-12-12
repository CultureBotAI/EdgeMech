#!/bin/sh
# Reproduce two source metadata projections for the 2026-12-12 review of original 6546623.
# Run from a fresh output directory. The original JSON serializer was the DuckDB 0.10.2 CLI.
#   sh /path/to/this/script identities /path/to/raw > strain-identities.json
#   sh /path/to/this/script predicates /path/to/release-field-citation-evidence/full.sqlite > work-predicates.tsv
# Each mode checks its frozen input. The predicate counts cover every original carrying this DOI.
set -eu

check_sha256() {
    actual=$(shasum -a 256 < "$1")
    if [ "${actual%% *}" != "$2" ]; then
        echo "Input SHA-256 mismatch: $1" >&2
        exit 1
    fi
}

if [ "$#" -ne 2 ]; then
    echo 'Usage: replay_pac48_pac68_provenance_20261212.sh identities RAW_DIR | predicates RELEASE_DB' >&2
    exit 2
fi

case "$1" in
    identities)
        cd -- "$2"
        check_sha256 bacdive_strains.json 57344e55e5683d168b735b6f186fd239d5637820d0c1559a210945bca883cea2
        exec duckdb -init /dev/null -bail -json :memory: <<'SQL'
SET threads = 1;
WITH prefix AS (
    SELECT json
    FROM read_json_objects('bacdive_strains.json', format = 'array')
    LIMIT 1890
), numbered AS (
    SELECT row_number() OVER () - 1 AS idx, json
    FROM prefix
)
SELECT idx,
       json_extract_string(json, '/General/BacDive-ID') AS bacdive,
       json_extract_string(json, '/Name and taxonomic classification/species') AS species,
       json_extract_string(json, '/Name and taxonomic classification/strain designation') AS strain,
       json_extract_string(json, '/Name and taxonomic classification/type strain') AS type_strain,
       json_extract_string(json, '/External links/culture collection no.') AS collection_numbers,
       json_extract(json, '/Reference/2') AS numbered_reference
FROM numbered
WHERE idx IN (1878, 1889)
ORDER BY idx;
SQL
        ;;
    predicates)
        check_sha256 "$2" 92bd65c0045c8824f324f7c38e8ba99413f214fafb622927aecb6236a9733030
        exec sqlite3 -init /dev/null -batch -bail -readonly -header -tabs "$2" <<'SQL'
SELECT predicate, COUNT(*) AS originals
FROM originals
WHERE doi = '10.1099/ijs.0.006320-0'
GROUP BY predicate
ORDER BY predicate;
SQL
        ;;
    *)
        echo "Unknown projection: $1" >&2
        exit 2
        ;;
esac

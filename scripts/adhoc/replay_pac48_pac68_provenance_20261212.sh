#!/bin/sh
# Reproduce two source metadata projections for the 2026-12-12 review of original 6546623.
# Run from a fresh output directory. The original JSON serializer was the DuckDB 0.10.2 CLI.
#   sh /path/to/this/script identities /path/to/raw > strain-identities.json
#   sh /path/to/this/script predicates /path/to/release-field-citation-evidence/full.sqlite > work-predicates.tsv
# Each mode queries a private, digest-verified snapshot. The predicate counts cover every
# original carrying this DOI.
set -eu

snapshot_input() {
    # Hold the bytes independently of later replacements or modifications of the source.
    cat < "$1" > "$snapshot"
    actual=$(shasum -a 256 < "$snapshot")
    if [ "${actual%% *}" != "$2" ]; then
        echo "Input SHA-256 mismatch: $1" >&2
        exit 1
    fi
}

if [ "$#" -ne 2 ]; then
    echo 'Usage: replay_pac48_pac68_provenance_20261212.sh identities RAW_DIR | predicates RELEASE_DB' >&2
    exit 2
fi

snapshot_dir=$(mktemp -d)
snapshot=$snapshot_dir/input
trap 'rm -f -- "$snapshot"; rmdir -- "$snapshot_dir"' 0
trap 'exit 1' HUP INT TERM

case "$1" in
    identities)
        snapshot_input "$2/bacdive_strains.json" 57344e55e5683d168b735b6f186fd239d5637820d0c1559a210945bca883cea2
        (cd -- "$snapshot_dir" && duckdb -init /dev/null -bail -json :memory: <<'SQL'
SET threads = 1;
WITH prefix AS (
    SELECT json
    FROM read_json_objects('input', format = 'array')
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
        )
        ;;
    predicates)
        snapshot_input "$2" 92bd65c0045c8824f324f7c38e8ba99413f214fafb622927aecb6236a9733030
        sqlite3 -init /dev/null -batch -bail -readonly -header -tabs "$snapshot" <<'SQL'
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

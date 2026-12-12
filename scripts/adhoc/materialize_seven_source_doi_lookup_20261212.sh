#!/usr/bin/env bash
# Rebuild the seven-source September original–DOI lookup, EdgeMech coverage, 2026-12-12.
# Inputs: pinned M1 evidence root, mode pilot|full, and a new SQLite output path.
# Output: private queryable database; the pilot contains original 160219.
set -euo pipefail
umask 077

if [[ $# != 3 || ( $2 != pilot && $2 != full ) ]]; then
    echo "Usage: $0 EVIDENCE_ROOT pilot|full NEW_OUTPUT.sqlite" >&2
    exit 2
fi
evidence=$(cd -- "$1" && pwd -P)
mode=$2
parent=$(cd -- "$(dirname -- "$3")" && pwd -P)
output="$parent/$(basename -- "$3")"
sql="$(cd -- "$(dirname -- "$0")" && pwd -P)/materialize_seven_source_doi_lookup_20261212.sql"

if [[ -e "$output" || -L "$output" ]]; then
    echo "Output path already exists" >&2
    exit 1
fi

# Hash and read the same private snapshots. All projections and the candidate
# database stay beside the intended output until a complete, exclusive publish.
stage=$(mktemp -d "$parent/.seven-source-XXXXXXXX")
trap 'rm -rf -- "$stage"' EXIT
cd -- "$stage"
while read -r digest path; do
    mkdir -p -- "$(dirname -- "$path")"
    cp -- "$evidence/$path" "$path"
    printf '%s  %s\n' "$digest" "$path" | shasum -a 256 -c - >/dev/null
    printf '%s\t%s\n' "$path" "$digest" >> authenticated.tsv
done <<'INPUTS'
92bd65c0045c8824f324f7c38e8ba99413f214fafb622927aecb6236a9733030 release-field-citation-evidence-20261212/full.sqlite
a667c2d78427cd005f4ff153f79494b19c0ad85b1e4e367e23e3c71a11a5b4d5 bacdive-field-dois-outside-release-cell-20261212/position-extent/full.sqlite
2145f9c5014cca864afa9074061725eacce4d41ad2ee74c2f6da0051f9caa35f collection-taxid-reviewer-777-20261212/verified/full.sqlite
500d70077387247e98875827d118e4e971f440b20dd19065383ab55f21e9dd25 bacdive-lpsn-reviewer-coverage-776-20261212/full.sqlite
74a54662c8ed9cae4a30ff6d81652e5703d4d96ad512f06413ee3b7d29e84643 bacdive-variable-gram-field-references-20261211/verified-889/full.json.gz
b2dce015fe2a9af59bc1c635a06ae8904540b68a0f19106118d2b08c20399df3 bactotraits-field-literal-ledger-728-20261211/full.json.gz
e06226a43d651346f642fa2a2b84357fb9fdb5ee201262d7d4bfe459d31963d8 bactotraits-native-citation-lookup-20261210/full-732.json.gz
c3be1944398d04d13529d40adc6558b163496c5bb90dcdff3168a01e2c7eea6c historical-only-own-field-772-20261212/historical-77.tsv
3e01e98f2579f6604569f7ddba4035dea1ea717632ff3ca830f30ee57fc4cfcb historical-field-position-3068004-20261212/source-pilot.json
1e1ddffe4aab9d1f5028c73f0a1af799fa916a2048fa474897f0a0a782fd07d2 historical-two-citation-position-check-20261212/source-3152368.json
bb2bd79b222b4eac80d434d2556f00c264eb1b7f4ad95f37a61dce36e3293433 task194-census-291-20261212/handoff/exact-782.tsv
INPUTS

gram=bacdive-variable-gram-field-references-20261211/verified-889/full.json.gz
compact=bactotraits-field-literal-ledger-728-20261211/full.json.gz
native=bactotraits-native-citation-lookup-20261210/full-732.json.gz

gzip -cd "$gram" | jq -r '
    .rows[] as $r | ($r.doi_possible + [null])[] as $doi |
    [$r.ordinal,$r.occurrence_id,$r.row_sha256,$doi,($r.doi_common | index($doi)!=null)] | @tsv
' > variable.tsv
gzip -cd "$gram" | jq -r '.rows | to_entries[] | [.value.ordinal,.key] | @tsv' > variable-address.tsv
gzip -cd "$compact" | jq -r '
    .field_links | to_entries[] | .key as $i | .value |
    [.ordinal,.doi,$i,.reference_id,.reference_pointer,.source_field_pointer_sha256] | @tsv
' > compact-links.tsv
gzip -cd "$compact" | jq -r '
    .field_originals | to_entries[] | .key as $i | .value |
    [.ordinal,.occurrence_id,.row_sha256,$i] | @tsv
' > compact-originals.tsv
# Include reference-bearing fields with zero DOI keys in the denominator.
gzip -cd "$native" | jq -r '
    .rows | to_entries[] | .key as $i | .value as $r | select(($r.field_typed_keys|length)>0) |
    ($r.field_references | map(.field) | unique | length) as $n |
    $r.field_typed_keys[] as $doi |
    ([$r.field_references[] | select(.typed_keys|index($doi)) | .field] | unique | length) as $hit |
    [$r.ordinal,$r.occurrence_id,$r.row_sha256,$doi,$i,$n,$hit] | @tsv
' > native-fields.tsv

pilot=0
if [[ $mode == pilot ]]; then pilot=1; fi
sqlite3 -init /dev/null -batch lookup.sqlite \
    -cmd 'PRAGMA foreign_keys=ON;' -cmd ".parameter set :pilot $pilot" < "$sql"
# link(2) fails on every occupied destination, including a directory or a dangling symlink.
python3 -c 'import os,sys; os.link(sys.argv[1],sys.argv[2])' "$stage/lookup.sqlite" "$output"

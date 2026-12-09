#!/bin/sh
# Issue321/228, 2026-12-09. Same indexed launch path for pilot and later partitions.
# Inputs: Python, census, catalogue directory, frozen raw, retained KACC pilot,
# private output root, zero-based partition. Outputs are exclusive and private.
set -eu
umask 077
if [ "$#" -ne 7 ]; then
    echo 'usage: PYTHON CENSUS CATALOGUE RAW KACC_PILOT PRIVATE_ROOT PARTITION' >&2
    exit 2
fi
tools_dir=$(CDPATH='' cd "$(dirname "$0")" && pwd)
root=$6
case "$7" in ''|*[!0-9]*) echo 'partition must be nonnegative decimal' >&2; exit 2 ;; esac
if [ -L "$root" ]; then echo 'private root must not be a symlink' >&2; exit 2; fi
mkdir -p "$root"
index=$root/accessions.sqlite
if [ ! -e "$index" ] && [ ! -L "$index" ]; then
    "$1" -B "$tools_dir/measure_release_accession_coverage_20261209.py" index \
        --raw "$4" --out "$index" --receipt "$root/index-build.json"
fi
# An interrupted build is preserved and fails here; it is never silently rebuilt.
index_sha=$(jq -er '.index_sha256 | select(test("^[a-f0-9]{64}$"))' "$root/index-build.json")
if [ ! -e "$root/index-readback.json" ] && [ ! -L "$root/index-readback.json" ]; then
    "$1" -B "$tools_dir/verify_release_accession_coverage_20261209.py" index \
        --index "$index" --index-sha256 "$index_sha" --raw "$4" --receipt "$root/index-readback.json"
fi
readback_sha=$(shasum -a 256 "$root/index-readback.json" | cut -d ' ' -f 1)
report=$root/partition-$7.json
receipt=$root/partition-$7-readback.json
if [ -e "$report" ] || [ -L "$report" ] || [ -e "$receipt" ] || [ -L "$receipt" ]; then
    echo 'partition output exists; preserve and inspect, never repeat it' >&2
    exit 2
fi
"$1" -B "$tools_dir/measure_release_accession_coverage_20261209.py" partition \
    --census "$2" --scope "$3/selected-review-scope-v1" --catalog "$3/doi-full.sqlite" \
    --verifier-receipt "$3/doi-full-readback-v2.json" --index "$index" \
    --index-sha256 "$index_sha" --index-readback "$root/index-readback.json" \
    --index-readback-sha256 "$readback_sha" --partition "$7" --out "$report"
"$1" -B "$tools_dir/verify_release_accession_coverage_20261209.py" partition \
    --census "$2" --scope "$3/selected-review-scope-v1" --catalog "$3/doi-full.sqlite" \
    --verifier-receipt "$3/doi-full-readback-v2.json" --index "$index" \
    --index-sha256 "$index_sha" --index-readback "$root/index-readback.json" \
    --index-readback-sha256 "$readback_sha" --report "$report" --pilot "$5" --receipt "$receipt"

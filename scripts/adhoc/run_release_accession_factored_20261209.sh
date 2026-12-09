#!/bin/sh
# Issue321/228, 2026-12-09. Lossless source-binding/record interning, unchanged caps.
# Inputs: Python, census, catalogue, original index root, KACC pilot, new output,
# partition. Same source/launcher/private route applies to any later approved unit.
set -eu
umask 077
if [ "$#" -ne 7 ]; then
    echo 'usage: PYTHON CENSUS CATALOGUE ORIGINAL_INDEX_ROOT KACC_PILOT NEW_OUTPUT_ROOT PARTITION' >&2
    exit 2
fi
tools_dir=$(CDPATH='' cd "$(dirname "$0")" && pwd)
case "$7" in ''|*[!0-9]*) echo 'partition must be nonnegative decimal' >&2; exit 2 ;; esac
root=$6
if [ -L "$root" ]; then echo 'new output root must not be a symlink' >&2; exit 2; fi
mkdir -p "$root"
index=$4/accessions.sqlite
index_sha=$(jq -er '.index_sha256 | select(test("^[a-f0-9]{64}$"))' "$4/index-build.json")
readback_sha=$(shasum -a 256 "$4/index-readback.json" | cut -d ' ' -f 1)
report=$root/partition-$7.json
receipt=$root/partition-$7-readback.json
failure=$root/partition-$7-failure.json
if [ -e "$report" ] || [ -L "$report" ] || [ -e "$receipt" ] || [ -L "$receipt" ] || [ -e "$failure" ] || [ -L "$failure" ]; then
    echo 'referenced partition output exists; preserve and inspect, never repeat it' >&2
    exit 2
fi
"$1" -B "$tools_dir/measure_release_accession_factored_20261209.py" \
    --census "$2" --scope "$3/selected-review-scope-v1" --catalog "$3/doi-full.sqlite" \
    --verifier-receipt "$3/doi-full-readback-v2.json" --index "$index" \
    --index-sha256 "$index_sha" --index-readback "$4/index-readback.json" \
    --index-readback-sha256 "$readback_sha" --partition "$7" --out "$report" --failure-receipt "$failure"
"$1" -B "$tools_dir/verify_release_accession_factored_20261209.py" \
    --census "$2" --scope "$3/selected-review-scope-v1" --catalog "$3/doi-full.sqlite" \
    --verifier-receipt "$3/doi-full-readback-v2.json" --index "$index" \
    --index-sha256 "$index_sha" --index-readback "$4/index-readback.json" \
    --index-readback-sha256 "$readback_sha" --report "$report" --pilot "$5" --receipt "$receipt"

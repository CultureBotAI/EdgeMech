#!/bin/sh
# EdgeMech #321, 2026-12-09. Prepare and independently reopen the one accession pilot.
# Inputs: pinned Python, census directory, scope/catalogue directory, frozen raw JSON, private output directory.
set -eu
if [ "$#" -ne 5 ]; then
  echo 'usage: run_release_accession_pilot PYTHON CENSUS CATALOGUE_DIR RAW_JSON OUTPUT_DIR' >&2
  exit 2
fi
umask 077
tools_dir=$(CDPATH='' cd "$(dirname "$0")" && pwd)
"$1" "$tools_dir/lookup_release_collection_accession_20261209.py" \
  --census "$2" --scope "$3/selected-review-scope-v1" --catalog "$3/doi-full.sqlite" \
  --verifier-receipt "$3/doi-full-readback-v2.json" --raw "$4" --out "$5/pilot.json" \
  --ordinal 3019806 --occurrence-id urn:kg-microbe:occurrence:v1:9de6228f490b3c1369a20a9d3d236e8705ad7c26beb328071563140c401eef47 \
  --accession 'KACC 16954'
"$1" "$tools_dir/verify_release_accession_pilot_20261209.py" \
  --raw "$4" --lookup "$5/pilot.json" --receipt "$5/readback.json"

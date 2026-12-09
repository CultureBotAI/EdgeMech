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
python=$1
shift
exec "$python" -B "$tools_dir/run_accession_partition_20261209.py" factored "$@"

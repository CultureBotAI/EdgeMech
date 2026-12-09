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
python=$1
shift
exec "$python" -B "$tools_dir/run_accession_partition_20261209.py" coverage "$@"

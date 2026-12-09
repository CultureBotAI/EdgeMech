# Reconcile an original LPSN projection with the retained source

The November 9 phase-one Parquet has **156,157 LPSN original occurrences**. On M5, all 156,157 eight-field tuples each appeared once in the retained producer TSV and once in the projection. Both multiset differences were empty. This comparison includes the empty publications field as well as the subject, predicate, object, relation, primary source, knowledge level and agent type. It uses the SHA-256 recorded in the actual LPSN source finalizer.

The one-case run selected an original by its exact occurrence ID and found one byte-bound physical source row. Its `transform_row_number` and physical data-row ordinal differed. The physical row at the projection's ordinal held a different assertion. The check retains both ordinal spaces and their field witnesses. The full run reproduced the one-case result and established equality of the complete eight-field multisets. These observations establish a content match for the selected source member. File-use history, upstream release vintage, biological truth and scientific admission each require their own evidence.

The comparison reads the files on the machine holding the original artifacts. Use the retained November phase-one Parquet as `PROJECTION`, the eight-column LPSN member as `PRODUCER`, and its `source_finalization.json` as `FINALIZER`. Supply an original LPSN occurrence ID from that projection. The program makes private read-only copies of all three inputs, checks them against the recorded SHA-256 values, and reads those same copies for both comparisons. On macOS it requests filesystem clones. The diagnostic uses Python 3.11 or later and the DuckDB CLI. The real M5 run used Python 3.14 and DuckDB 1.5.6.

```bash
set -eu
set -C
umask 077
mkdir -m 700 "$NEW_PRIVATE_OUTPUT"
run_comparison() {
  python3 scripts/adhoc/compare_lpsn_phase_one_projection_20261209.py \
    --duckdb "$DUCKDB" --projection "$PROJECTION" --producer "$PRODUCER" \
    --finalizer "$FINALIZER" --occurrence "$OCCURRENCE_ID" "$@"
}
run_comparison > "$NEW_PRIVATE_OUTPUT/single.json"
jq -e '.selected.id and (.physical_matches | length == 1)' "$NEW_PRIVATE_OUTPUT/single.json"
run_comparison --full > "$NEW_PRIVATE_OUTPUT/full.json"
jq -e --slurpfile c "$NEW_PRIVATE_OUTPUT/single.json" \
  '.selected == $c[0].selected and .physical_matches == $c[0].physical_matches
   and .comparison.physical_only_with_multiplicity == 0
   and .comparison.projection_only_with_multiplicity == 0' "$NEW_PRIVATE_OUTPUT/full.json"
```

The aggregate comparison contributes zero formal scientific, calibration or production reviews. The original receipt and the full receipt remain with the operator.

# Compact accession coverage after a retained report refusal

The first indexed partition attempt built and independently verified its original
source index, then refused to save a report because repeated full bibliographic
payloads exceeded the cumulative report budget. That attempt remains failed.
The successful index and its original producer/verifier receipts remain unchanged.
No population count or scientific credit follows from the index alone. Refs #321,
#228 and the original review/calibration gates in #220.

The compact successor consumes that existing index. It cannot build an index or
read the raw download. Record bibliographies, field-owner reference lists and
repeated route objects are stored once in a SHA256-addressed payload table. Every
original occurrence, endpoint role, source-row binding and bibliographic flag
remains in the ordered occurrence list. Independent readback expands one route
at a time and compares it against the unchanged original accession reader. It
rejects missing/extra/changed payloads and preserves raw scalar reference types,
ambiguity, unmatched inputs, overlap and occurrence-union counts.

Original source `885b4bc3` and verifier `b08b6c8c` remain the index authorities. The new
report carries separate consumer provenance and explicit original index lineage;
it does not restamp their receipts. The 128 MiB final cap and earlier cumulative
budget are unchanged. Repeated-payload controls include an explicit fresh-process
negative selecting the frozen writer; scientific/runtime settings are unrelated
to that offline fixture selector.

```sh
sh scripts/adhoc/run_release_accession_compact_20261209.sh \
  "$PYTHON" "$RELEASE_CENSUS" "$PRIVATE_CATALOGUE_DIR" "$ORIGINAL_INDEX_ROOT" \
  "$RETAINED_KACC_PILOT" "$NEW_PRIVATE_OUTPUT_ROOT" "$ZERO_BASED_PARTITION"
```

The same compact source/launcher/indexed route is prospective for the one repaired
pilot and any later specifically authorized partition. Existing destinations
cause refusal. Complete validation, independent review and the actual saved
partition/readback remain separate acceptance facts. There is no automatic retry,
resource-limit expansion, raw reacquisition, index rebuild, scientific credit,
canonical SAVE or merge authority.

The final compact candidate passed 66 focused tests and lint. A separately
retained fresh-process negative selected the unchanged original writer and
failed the repeated-payload positive control at its original cumulative budget;
the compact path passed with all twelve distinct fixture occurrences retained.
The initial lint refusal and its source beforeimage are preserved. Broader
contract validation failed separately in the existing environment; its scoped
two-file citation-import correspondence is recorded without claiming complete
contract acceptance. The complete suite and publication remain pending. No live
compact partition result is claimed by this candidate.

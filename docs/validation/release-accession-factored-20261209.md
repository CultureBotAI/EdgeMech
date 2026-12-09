# Exact factoring of source-reference metadata

Issue #321 candidate04, 2026-12-09, with source preservation #228 and unchanged
scientific gates #220. The original sixteen files and all three real failed
attempts remain unchanged. The v3 diagnostic establishes its actual cumulative
guard boundary only; it does not identify an inner-field cause or remaining
partition size. No fourth actual operation or live source query is claimed here.

Static v3 construction places the same seven record-binding fields into each
of a candidate's source locators. This additive format factors those exact
objects into typed `record_binding` nodes. An entire candidate-record body is
also shared only when its deterministic JSON bytes are identical. Distinct route
objects retain their own resolution, selected pointer, encoding alternatives
and explicit-locator overlap. No matching by a partial identity, source
normalization or inferred equivalence occurs.

Three fixed node kinds form a bounded-depth representation: `accession_route`
references `candidate_record`, whose source locators reference `record_binding`.
Each node binds its kind and entire value under a content digest. Independent
readback checks node kinds, exact binding fields, disallowed inline overlap,
all content hashes and exact used-node membership. It first reconstructs the
entire unchanged v3 payload, then resolves its original typed source locators
against the retained index/catalogue and compares the complete original route.
The fixed node kinds prevent recursive graph interpretation. Missing, extra or
corrupted shared nodes cannot silently change one or more occurrences.

All source records, raw reference types/positions and original null interpretation,
ambiguity, producer encodings, occurrence multiplicity, detailed-row selection
and union/overlap counters remain as in v3. The original index and source receipts
are reused only through their unchanged guards, never rebuilt or restamped.
The 64 MiB cumulative row/node budget,128 MiB final report and128 MiB index caps
remain unchanged. Every typed node and digest overhead is included in the
cumulative budget. Compression, omitted details and hidden row limits are not
used. The existing bounded exclusive failure diagnostic and no-repeat rules
remain unchanged.

```sh
sh scripts/adhoc/run_release_accession_factored_20261209.sh \
  "$PYTHON" "$RELEASE_CENSUS" "$PRIVATE_CATALOGUE_DIR" "$ORIGINAL_INDEX_ROOT" \
  "$RETAINED_KACC_PILOT" "$NEW_PRIVATE_OUTPUT_ROOT" "$ZERO_BASED_PARTITION"
```

Final focused validation:114 tests passed in1.21s, including20 new tests; lint,
launcher syntax and staged whitespace checks passed. A bounded synthetic fixture
has48 distinct route/occurrence records sharing12 candidate bodies and12 exact
record bindings. It retains one additional and47 explicit-overlap fixture
occurrences. Every complete v3 payload and original full route is reconstructed
byte-for-byte. A fresh-process contrast selects unchanged v3 and fails at its
original cumulative guard under the same synthetic budget; production code does
not read that test-only selector. Rehashed semantic mutants exercise wrong
source/type/count/identity, missing/corrupt/extra shared nodes, inline collisions,
wrong child kinds and omitted/duplicated records, beyond outer hash checking.
The first lint import-order failure and its source beforeimage remain preserved.

These finite offline results demonstrate lossless factoring; they do not predict
the complete real partition's size or establish scientific coverage. Exact
independent review and Root's separately selected operation/current guards are
required before any live use. Full-suite/publication and existing broader
runtime-contract limitations remain separate. No actual index/catalogue query,
body/index/tree copy, source acquisition, fourth attempt, full suite, canonical
SAVE, calibration/production credit, model/control change or merge occurred.

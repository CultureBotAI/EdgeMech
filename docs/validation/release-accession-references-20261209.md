# Source-referenced accession bibliography transport

Issue #321 candidate03, 2026-12-09; provenance requirement #228 and unchanged
scientific gates #220. Both earlier actual partition attempts remain failed at
the unchanged cumulative report budget, with empty report destinations. Their
successful original index/build/readback and executed sources remain preserved.
Neither failure retained a triggering ordinal or budget-component breakdown;
this candidate does not claim a measured dominating cause for those failures.

This additive consumer replaces embedded bibliography lists with typed source
locators. Each locator carries its original record index and pointer, BacDive
identity, exact retained index-projection digest, raw/catalogue identity pins,
field kind, reconstructed list length and content digest. Field-owner references
also carry the exact original collection-field pointer. The global report pins
the original index and independent index receipt. The original index producer
`885b4bc3` and verifier `b08b6c8c` remain unchanged; a new report never restamps
their results. There is no raw-input acquisition, scan, copy or index-build path.

The independent resolver reads the concrete retained projection and catalogue
record, verifies the typed locator and original identity, and reconstructs the
exact original list. Owner links resolve from the named original field and
reference entries. It compares the reconstructed content hash and length, then
compares the entire expanded route with the unchanged accession reader. This
retains original reference positions/types, ambiguous entries and records,
producer-encoding alternatives, unmatched routes, occurrence multiplicity and
explicit opposite-endpoint/publication overlap. Invalid reference literals retain
the original reader's null output and remain available verbatim in the pinned
source projection; they are not silently reinterpreted as valid identifiers.
These are replayable bibliography-transport references, not scientific proofs
or citation-entailment findings.

Every eligible ordinal with a supported accession remains in the ordered report;
the other rows retain the unchanged eligibility/support counters. Repeated route skeletons
are content-addressed; source bibliography bytes remain in their original pinned
objects instead of a second embedded catalogue. Aggregate counts still union
once per eligible occurrence. The existing 64 MiB cumulative row/payload budget,
128 MiB final report cap and 128 MiB index cap remain unchanged. Compression,
hidden row truncation and cap expansion are not used.

```sh
sh scripts/adhoc/run_release_accession_references_20261209.sh \
  "$PYTHON" "$RELEASE_CENSUS" "$PRIVATE_CATALOGUE_DIR" "$ORIGINAL_INDEX_ROOT" \
  "$RETAINED_KACC_PILOT" "$NEW_PRIVATE_OUTPUT_ROOT" "$ZERO_BASED_PARTITION"
```

The seven-argument launcher refuses existing report, readback or failure paths.
On a caught producer exception, a separately exclusive diagnostic records the
stage, current ordinal and known encoded row/payload budget components, with no
partial coverage counts or completion claim. Its fixed bound is 4096 bytes.
An existing diagnostic is an admission refusal, never overwritten. Abrupt process
termination still requires the caller's actual terminal evidence; no diagnostic
success is invented when a process cannot write one.

Final offline validation: 94 focused tests passed, including 28 new reference
and diagnostic controls; lint and launcher syntax passed. A fresh-process
negative selected the preserved candidate02 writer and failed the heterogeneous
twelve-record positive control at its original budget. The new path passes the
same fixture, reconstructs all original routes and retains four additional and
eight explicit-overlap fixture occurrences. Contrast tests cover omitted/extra/
corrupted locators, wrong source/type/record/field, changed retained bibliography,
missed and ambiguous routes, complete route equality, raw-reference normalization
boundaries, failure receipt persistence and no-repeat behavior. An initial test
expectation about malformed reference normalization was corrected after its
failure; original source and failed test output remain retained.

No third actual partition attempt or live diagnostic query has run for this
candidate. It requires exact independent source/test review before a separately
selected live operation. Full-suite/publication validation and the existing
broader runtime-contract failure remain separate, unclaimed gates. There is no
population expansion, canonical SAVE, calibration/production credit or merge
authority from this transport implementation.

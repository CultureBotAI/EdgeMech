# Indexed collection-accession coverage preparation

The existing one-occurrence accession reader rescans the frozen BacDive download
for each requested token. This successor builds a private identifier/reference
index once and measures one authenticated release partition using that index.
The same source, launcher and output root serve the first partition and any later
authorized partitions. The original KACC pilot and its independent readback remain
unchanged. Refs #321 and #228; scientific qualification remains governed by #220.

The index retains original record positions, collection field text and owner
reference identifiers, plus the reference identifiers and PMID fields needed by
the reviewed accession reader. Unrelated descriptions and titles are omitted.
Both original producer normalization steps index every raw spelling, including
spellings that collide with an otherwise exact token. Duplicate BacDive IDs,
multiple collection owners and multiple references remain unresolved as before.
The DOI catalogue supplies its existing typed DOI observations and raw pointers.

The independent index readback streams the original pinned JSON, compares every
stored identifier/reference projection and every normalized token, and rejects
extra or omitted rows. The partition writer requires that exact index readback
before use. Source changes invalidate its producer/verifier bindings. No original
source, release row or existing index is overwritten.

Each partition authenticates original occurrence IDs, multiplicity, source-row
digests and eligibility bits through the existing release lookup. It counts each
eligible ordinal once for the union of accession-linked bibliographic leads.
Eligible rows with an explicit BacDive locator remain a separate overlap cohort;
opposite endpoint and publication roles retain their original provenance.
Unsupported accession forms, unrecognized BacDive locators, unmatched/ambiguous
routes and unresolved field references stay explicit. A dataset/record version
DOI by itself does not count as bibliography. A unique field-linked DOI or PMID
and record-context bibliography are separately labelled. Their union is a citation
lead measure, not paper support or a scientific review.

The independent partition reader reopens the saved report, reconstructs selection
and union counts from the original authenticated rows, and replays the unchanged
accession resolution contract against the verified index. The partition containing
row3019806 must reproduce the complete retained KACC route and direct-release
binding exactly. Missed and ambiguous controls are synthetic and do not grant
population coverage.

```sh
sh scripts/adhoc/run_release_accession_coverage_20261209.sh \
  "$PYTHON" "$RELEASE_CENSUS" "$PRIVATE_CATALOGUE_DIR" "$RAW_BACDIVE_JSON" \
  "$RETAINED_KACC_PILOT" "$PRIVATE_OUTPUT_ROOT" "$ZERO_BASED_PARTITION"
```

The launcher refuses to repeat an existing partition output. It reuses an existing
index only with its matching retained build and independent readback receipts;
partial failures remain available for inspection. Only one pilot partition is
currently assigned. A full population measurement has not been performed by this
candidate. Final validation and independent review are recorded separately before
live application; no engineering result is scientific, calibration or production
credit, and no merge is authorized.

The index is capped at128MiB by SQLite's page limit. Each report is capped
at128MiB, with an earlier cumulative provenance bound during assembly. The first
pilot uses one20000-row partition; original raw bytes are streamed and never
copied. A budget refusal is preserved and does not authorize an automatic retry
with a larger limit.

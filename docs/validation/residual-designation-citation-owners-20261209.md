# Assigning record bibliography from original strain designations

This adjudication covers the 53 original release crosswalks where GTDB, MicrobeDecoder and BacDive share a strain designation and lack a three-way collection deposit match. Each occurrence has its own saved decision, source-row identities, exact tokens, GSS classifications and raw references. The 120 three-way collection-deposit cases form a separate population. [Predecessor and original receipts](https://github.com/CultureBotAI/EdgeMech/pull/455)

A designation may recur across organisms and assemblies. On each candidate, the audit examines the following evidence.

- The original accession and version resolve on the GTDB metadata row verified in the predecessor. The GTDB sample names a native, accepted or independently verified synonymous taxon.
- The GTDB strain field matches the original native and BacDive designation. A separate named collection deposit occurs in MicrobeDecoder and the same raw BacDive record. The native GSS nomenclatural type must list both the local designation and a shared deposit.
- All 99,392 frozen BacDive records are checked for a competing record with that same designation and one of those deposits. GTDB strain-field multiplicity across both frozen archives is recorded separately.
- When the GTDB taxon uses a third name, its GSS record must identify a validly published synonym of the same accepted record. The alternate and accepted rows must both have the same designation and share a literal deposit with the native GSS row and the original BacDive record.

The initial case was release ordinal 7,719,085. GTDB, MicrobeDecoder, BacDive and the native GSS type give the designation EM 1. Two separately identified deposits, CCUG 57265 and DSM 21777, are shared by MicrobeDecoder, BacDive and the native GSS type. The BacDive owner has two bibliography DOI mentions, four reference DOI mentions and one version DOI.

A first full pass accepted 51 and held two cases. One hold (ordinal 8,127,022) concerned the GTDB taxon name. The native GSS row 5734 and the distinct GTDB-name GSS row 55458 both link to accepted GSS row 31554. All three list designation 1.1416 with deposits CCTCC AB 2018348 and KCTC 62979. A separate one-occurrence check verified that third synonym against the complete frozen GSS file before the final pass.

The other hold (ordinal 7,801,801) has a matching local designation but lacks the literal cross-source collection deposit required by this route. The held source's mentions remain available in their original roles for subsequent review.

## Reproduction

Use the complete v2 inventory from #454, the complete GTDB receipt from #455, and the September raw BacDive, GTDB and LPSN GSS files. Run one actual case and verify it before the full phase. The CLI publishes a private output once and permits an identical private retry.

```sh
adjudicate() {
  PYTHONPATH=src "$EDGE_PYTHON" scripts/adhoc/adjudicate_residual_designation_citation_owners_20261209.py \
    --phase "$1" --inventory "$INVENTORY/full-v2.json" --gtdb-receipt "$GTDB_PROOF/full.json" \
    --raw "$RAW/bacdive_strains.json" --gtdb "$RAW/gtdb" --gss "$RAW/lpsn_gss.csv" \
    --out "$PRIVATE/$1-v2.json"
}
adjudicate synonym-canary &&
  printf '%s  %s\n' b33376d70146cd283b5fde955d9e2cc148d30de9b3c14ec20545c9885c31ef01 "$PRIVATE/synonym-canary-v2.json" | shasum -a 256 -c - &&
  jq -e '.records[0]|.ordinal==8127022 and .other_gss_synonyms_with_same_target_and_type[0].record_no=="55458"' "$PRIVATE/synonym-canary-v2.json" &&
  adjudicate full &&
  printf '%s  %s\n' 10b7b52b384e960bc6d7deab9190353ec68f673df85a48ce2de05e9f3ef23927 "$PRIVATE/full-v2.json" | shasum -a 256 -c - &&
  jq '.decision_counts' "$PRIVATE/full-v2.json"
```

The scope is bibliographic ownership in the original source record. A reference DOI, bibliography DOI and database-record version DOI keep their original roles; relevance to the graph statement requires individual review. The cumulative DOI union and formal review counts are outside this roster.

## Saved results

The final roster accepts 52 original record-bibliography owners and holds one. Among accepted cases, three local designations occurred in multiple raw BacDive records and seven occurred on multiple GTDB rows. For each accepted case the exact designation and corroborating deposit combination identifies a single BacDive record. These 52 records contain 80 bibliography DOI mentions, 93 reference DOI mentions and 52 database-record version mentions. The held record contains one, two and one respectively. Counts refer to source mentions, including repeated identifiers.

| Reopened private receipt | SHA-256 |
| --- | --- |
| Initial direct-name case | `f0011b668c16785bc2bf6f0de705cf4d9788e83532e24dc2fa577ba3c5fcb679` |
| Third-name case on final implementation | `b33376d70146cd283b5fde955d9e2cc148d30de9b3c14ec20545c9885c31ef01` |
| Final 53-occurrence adjudication | `10b7b52b384e960bc6d7deab9190353ec68f673df85a48ce2de05e9f3ef23927` |

# Following a BacDive utilization citation through the September release

For one selected publication and chemical, the September release contains 11 matching occurrences across 11 strains. All 11 pass the frozen eligibility mask. Each has one same-sign raw utilization item whose own reference carries the selected DOI, and one matching historical BacDive producer row. The raw items record four positive and seven negative assimilation results. The stored producer and release retain those signs. The paper’s measured endpoint and the applicability of its results to the individual strains are separate questions tracked in [EdgeMech #659](https://github.com/CultureBotAI/EdgeMech/issues/659).

The checker selects an exact DOI token in the released publications column, exact ChEBI object, and BacDive as primary source. It authenticates the full September edge member, node member, producer table, scope, raw BacDive and DOI catalogue. Occurrence IDs bind the physical one-based data ordinal and the complete original row. The producer comparison uses all 13 producer columns. Repeated rows keep their individual physical locations. The reference table is resolved within each raw record, and the output retains all candidate items for ambiguous keys. Each DOI mention keeps its original role and text location. A source item digest covers its canonical JSON representation.

The checker counts any matching field in a uniquely identified record. Its stricter count requires one corresponding raw field with one reference token, resolved to exactly one reference item carrying the requested DOI. All 11 occurrences satisfy both rules. The private pilot SHA-256 is `d6c1837da75c90aa264e7eea65e95c69aad71655848209c6cdab368b13dbd6db`. The private full receipt SHA-256 is `1427add6388d5646d58ca2d9713ed355dfe80f8589b1dcb000897f7276620e7d`. Both contain raw references and occurrence-level identities.

Use the same frozen files and selected ordinal in each invocation. Reopen the complete pilot, inspect its physical producer row and raw field, and supply its accepted SHA-256 to run the full check.

```sh
inputs=(--scope "$SCOPE_DIR" --edges "$RELEASE_EDGES" --nodes "$RELEASE_NODES"
        --producer "$BACDIVE_EDGES" --raw "$RAW_BACDIVE" --properties "$METPO_PROPERTIES"
        --catalogue "$DOI_CATALOGUE" --doi "$DOI" --chemical "$CHEBI" --ordinal "$ORDINAL")

python scripts/adhoc/verify_selected_utilization_citations_20261210.py \
  "${inputs[@]}" --out "$PRIVATE_DIR/canary.json"

python scripts/adhoc/verify_selected_utilization_citations_20261210.py \
  "${inputs[@]}" --canary "$PRIVATE_DIR/canary.json" --canary-sha256 "$ACCEPTED_SHA256" \
  --out "$PRIVATE_DIR/full.json"
```

# Following a BacDive utilization citation through the September release

For one selected publication and chemical, the September release contains 11 matching occurrences across 11 strains. All 11 pass the frozen eligibility mask. Each has one same-sign raw utilization item whose own reference carries the selected DOI, and one matching historical BacDive producer row. The raw items record four positive and seven negative assimilation results. The stored producer and release retain those signs. The paper’s measured endpoint and the applicability of its results to the individual strains are separate questions tracked in [EdgeMech #659](https://github.com/CultureBotAI/EdgeMech/issues/659).

The checker selects an exact DOI token in the released publications column, exact ChEBI object, and BacDive as primary source. It authenticates the full September edge member, node member, producer table, scope, raw BacDive and DOI catalogue. Occurrence IDs bind the physical one-based data ordinal and the complete original row. The producer comparison uses all 13 producer columns. Repeated rows keep their individual physical locations. The reference table is resolved within each raw record, and the output retains all candidate items for ambiguous keys. Each DOI mention keeps its original role and text location. A source item digest covers its canonical JSON representation.

For this run, the verified private pilot SHA-256 is `ca5613511f1eb53c7510c9719eaba618168c37f682bb7cb2c41281fabce4201c`. The full private receipt SHA-256 is `922eecc2292d4b6f69105a139501327171662875b230a8cdfb766034a04cca9c`. Both files contain raw references and occurrence-level identities. They belong in the operator’s private directory.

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

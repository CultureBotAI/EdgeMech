# Model checks for 15,576 eligible BacDive shape occurrences

Strict Biolink 4.4.2 rejects the subject and object categories on all 15,576 occurrences. KG-Microbe’s historical checker accepts every occurrence under its documented taxon-to-phenotype convention. Each edge carries `biolink:has_phenotype` with its exact Biolink mapping `RO:0002200`. The findings establish a release-wide interchange issue for this cohort. Changing the predicate requires a modeling decision about retaining the phenotype meaning. [Project policy](https://github.com/Knowledge-Graph-Hub/kg-microbe/blob/1408e7099d039026d7611c240938d8e177753406/docs/SEMANTIC_MODEL_DECISIONS_20260914.md#explicit-class-level-conventions-643644) · [Modeling decision under review](https://github.com/CultureBotAI/EdgeMech/issues/349)

| Check | Result |
| --- | --- |
| Released subject nodes | 15,141 distinct BacDive strain nodes, each carrying `OrganismTaxon` |
| Strict predicate domain | `OrganismTaxon` falls outside `BiologicalEntity` in all 15,576 occurrences |
| Released object nodes | 19 distinct METPO classes, each carrying `OntologyClass` and `PhenotypicQuality` |
| Strict predicate range | Neither object category falls under `PhenotypicFeature` in any occurrence |
| Project-specific conformance | The pinned checker invoked its documented allowance on both endpoints in all 15,576 occurrences |
| Category definitions | Biolink 4.4.2 declares and describes all three released categories |
| METPO term membership and labels | All 19 objects are subclasses of cell shape. All 19 labels match their released node names |
| METPO definitions | 10 objects covering 15,253 occurrences have definition text matching the released node description. Nine objects covering 323 occurrences lack definition text in the pinned METPO record and description text in the released node |

All released strain nodes have a name and an empty individual description. Their external identities, spelling and biological claims require separate review. The independently investigated label typo on the pilot strain illustrates this distinction. [Pilot nomenclature review](https://github.com/CultureBotAI/EdgeMech/pull/323)

The nine historical object-definition gaps persist in the December 8 maintained METPO export and template and the December 9 public curator sheet. Six template rows contain a definition-source reference while their definition field is blank. A reviewer can use those references as leads and can verify the versioned labels and class hierarchy directly. [Nine-term source comparison](metpo-nine-cell-shape-definition-sources-20261209.md) · [Definition follow-up](https://github.com/CultureBotAI/EdgeMech/issues/376)

## Release and occurrence accounting

The audit read the 20260929 release members in place, verified their complete SHA-256 digests, and joined each eligible occurrence from the [field-reference inventory](../reviews/bacdive-cell-shape-citations-20261209.md) to its original ordinal, edge-row digest and both endpoint node rows. It retained multiplicity and stored the original occurrence ID, both node ordinals and hashes, category checks, METPO checks and native diagnostics in a private audit file. Every occurrence had uniquely bound endpoints.

Strict checks traversed Biolink class inheritance and mixins. The project check used the historical domain/range checker separately on each actual edge and its two original nodes. This avoids counting two endpoint allowances as two edges. Its three schema files, checker, model-loading helper, policy and the METPO 2026-06-12 graph are bound to their exact source bytes. Scientific review, calibration and production credit are each zero. [Historical checker](https://github.com/Knowledge-Graph-Hub/kg-microbe/blob/1408e7099d039026d7611c240938d8e177753406/.claude/skills/kg-model-review/kg_model_review.py#L549)

## Reproduction

Run the auditor using the KG-Microbe Python environment with BMT installed. The release checkout must contain the frozen TSV members and ontology files, and its Git history must include `1408e7099d039026d7611c240938d8e177753406`. Supply the full frozen #345 occurrence JSONL for both invocations. The auditor selects the requested release ordinal from that file.

```sh
"$KG_PYTHON" scripts/adhoc/audit_bacdive_shape_models_20261209.py \
  --kg "$KG" --inventory "$INVENTORY" --ordinal 4421356 --output "$PRIVATE/pilot.json"
python scripts/adhoc/check_bacdive_shape_model_cohort_20261209.py \
  --input "$PRIVATE/pilot.json" --inventory "$INVENTORY" --output "$PRIVATE/pilot-readback.json"
```

After reopening the pilot, use the same invocation with `--full` in place of `--ordinal 4421356` and separate output paths. The pilot reproduces the two historical allowance diagnostics and both node bindings from [#345](../reviews/bacdive-140893-project-convention-20261209.json). The independent readback verifies every original occurrence against the pinned inventory, recomputes aggregate counts, and checks the measured one-case and full audit file digests.

For any other single ordinal, supply the audit digest from an independent trusted record via the readback option `--expected-sha256`.

| SHA-256 | Artifact |
| --- | --- |
| `b8dceab788b586703e99265542897af132fef77d01da9c7a66916a05d3034d7b` | One-case audit |
| `3ea55e36811ccde231ab14515ff406ff11741a9e9c2b1802394351b237490194` | Pilot readback |
| `67dc410eb11f4d1d3455230e2573cc211195930681b7a1f40c51f3bcd352f74c` | Full audit |
| `470c6570da2ea93ccf829a6b1afa26cf9b9f0421e30d5070f425c163c37da1f3` | Full readback |

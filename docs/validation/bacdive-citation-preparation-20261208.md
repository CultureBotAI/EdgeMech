# BacDive citations for 25 edge occurrences

On December 8, 2026, the M5 workers prepared provisional citations for one pilot and 24 further occurrences from the frozen November sample. An independent reader reopened all 25 outputs against the original graph manifest and the raw BacDive JSON. All 25 remain in the scientific review queue. This run produced zero scientific approvals.

| Original assertion | Occurrences | What the raw source established |
| --- | ---: | --- |
| Strain to collection accession | 13 | BacDive listed the exact accession. The pilot, strain 9045, listed DSM 51449 at `/8915/External links/culture collection no.` and bound the field to catalogue reference 13141. The choice between the original `close_match` and the proposed `same_as` remains open. |
| Strain or collection accession to NCBI taxon | 10 | The exact NCBI identifier appeared in the structured strain record. Four cases also required a unique collection-accession match across the raw download. The graph's taxonomic relation and endpoint categories still need assessment. |
| Strain to LPSN identifier | 2 | Both species names matched a raw LPSN field with reference 20215 to the LPSN database publication. The numeric identifiers require a versioned crosswalk. Both outputs retain the name, field pointer and reference as leads. |

The pilot passed an independent raw readback and a byte-identical retry before 12 M5 workers handled two occurrences each. Their 24 results and the pilot covered 25 distinct IDs. Review of the first outputs found that the two LPSN name leads had been omitted. A corrected single-case save and readback passed before the second LPSN case ran. The final replay covered 23 byte-identical earlier outputs and the two corrected outputs. The graph-release binding is unresolved for all 25. The record or catalogue references carry no independent-paper judgment.

## Evidence and remaining work

The private run directory on M5 and the audit Mac is `~/agent-work/EdgeMech/bacdive-field-citations-20261208/revision-2/`.

| File | Contents | SHA-256 |
| --- | --- | --- |
| `citations.json` | 25 occurrence-bound citations with the original triple, source identifiers, literal values, references and review status | `e36a86b06a93d95a7ee0a2a60369d82c8766c69d2d407940558404aff34b5f14` |
| `accepted-batch.json` | Independent raw-file readback with a digest per saved sidecar | `10c462d2363d6717a098a64de20d159ea2c9710fdff6048efa187da591bbe97b` |
| `next-623.jsonl` | Ordered queue of the other 623 BacDive-origin occurrences in the unreviewed part of the sample | `e51b06d44fc5b7402fe1fe41e0d139df62c44da80a65ac413cf2671a7451f3f8` |

The raw download is `kg-microbe/data/raw/bacdive_strains.json` (SHA-256 `57344e55e5683d168b735b6f186fd239d5637820d0c1559a210945bca883cea2`). The writer works from a bounded index of the selected strain records. The verifier independently scans and hashes the original download. Both bind the graph occurrences to the tracked manifest and historical cohorts. [Case selection](../../scripts/adhoc/bacdive_citation_cases_20261208.py) · [Writer](../../scripts/adhoc/prepare_bacdive_citation_20261208.py) · [Independent readback](../../scripts/adhoc/verify_bacdive_citation_sidecars_20261208.py)

The 623-row file prioritizes metadata preparation within this sample. Start a new field type with one end-to-end example before preparing a batch. All 648 BacDive-origin occurrences remain eligible for scientific review irrespective of citation outcome. The [December 9 plan](https://github.com/CultureBotAI/EdgeMech/blob/1c4a6a9949748aafafaa4705f1d819a2eeb16e70/NEXT_TASKS.md#planned-sequence-on-december-9) put previously unreviewed occurrences first, subject to calibration and runtime checks. [Queue builder](../../scripts/adhoc/queue_remaining_bacdive_citations_20261208.py) · [Calibration criteria](../plans/edge-calibration-20261115.md#thresholds-fixed-before-scoring) · [Citation and review plan](https://github.com/CultureBotAI/EdgeMech/pull/295)

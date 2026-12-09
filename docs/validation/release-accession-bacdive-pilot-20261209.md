# BacDive collection-accession citation pilot

Release row 3,019,806 has a `kgmicrobe.strain:KACC-16954` subject and no explicit BacDive endpoint or publication locator. A complete scan of the frozen BacDive JSON found the exact collection token `KACC 16954` in one raw record, BacDive 140893. The object containing the collection-number field cites reference 43725. Its reference entry supplies PMID 26763907 and DOI `10.1099/ijsem.0.000893`. The result adds one eligible occurrence with a recoverable citation outside the explicit-locator population. It adds zero scientific reviews. [Issue 321](https://github.com/CultureBotAI/EdgeMech/issues/321) · [Kim et al.](https://doi.org/10.1099/ijsem.0.000893)

| Saved provenance | Pilot result |
| --- | --- |
| Original collection token | Record index 63,805, token 0, character interval `[0,10)` in `/63805/External links/culture collection no.` |
| Other spellings that generate the same release accession | Zero across the frozen download, after replaying both collection-cleaning steps in the original producer. |
| Collection-field reference | The enclosing object owns `/63805/External links/@ref`. Its identifier resolves uniquely to `/63805/Reference/1`. |
| Publication DOI | `/63805/Reference/1/doi~1url` is the reference DOI. The linked bibliography also contains that DOI at another pointer. |
| Whole-record bibliography | Four literal observations: two reference DOI observations, one other bibliography DOI observation and one BacDive version DOI. |
| Eligibility and source identity | The saved explicit-route report retains the release manifest, edge member, census shard, row, selected scope, BacDive source, catalogue and verifier digests. |

The reference is declared on the object containing the accession scalar. This supplies a bibliographic lead for the accession. Whether a passage supports the graph statement, its relation or its endpoint categories still requires scientific review. A separate spelling dispute in a free-text designation has no role in this exact token match. [Nomenclature issue 318](https://github.com/CultureBotAI/EdgeMech/issues/318)

## Reproduction

The launcher accepts a Python environment, the release census directory, the catalogue and scope directory, the frozen BacDive JSON and a private output directory. Both hosts use the same single release occurrence. Each independently reads and hashes its complete raw download. The second process opens the saved report, verifies the explicit-route identity, re-scans the original array for the exact token, and compares the collection and reference pointers, PMID, DOI roles, literals, offsets and raw reference identifier types. [Pilot launcher](../../scripts/adhoc/run_release_accession_pilot_20261209.sh) · [Independent verifier](../../scripts/adhoc/verify_release_accession_pilot_20261209.py)

```sh
sh scripts/adhoc/run_release_accession_pilot_20261209.sh \
  "$PYTHON" "$RELEASE_CENSUS" "$PRIVATE_CATALOGUE_DIR" "$RAW_BACDIVE_JSON" "$PRIVATE_OUTPUT"
```

| Verified file | SHA-256 |
| --- | --- |
| Frozen raw download | `57344e55e5683d168b735b6f186fd239d5637820d0c1559a210945bca883cea2` |
| Saved lookup | `77c2a1f51bc13e0a6d0698dd143f450d4bec3a3214f56b86e797a77a02ea0f41` |
| Saved independent readback | `199317460c97e954a800fd78e342c514af1477b47d4a354dad9663c9a64eedb3` |

The reader currently accepts an uppercase alphanumeric collection code, one space and a positive decimal number without leading zeroes, subject to the original producer's minimum identifier length. It checks the encoded accession on a release endpoint and compares whole collection-number tokens. The producer removes double quotes and parentheses, trims surrounding whitespace, then encodes spaces and colons as hyphens. Other raw spellings that yield the same graph identifier retain their original pointers. The reader leaves the selected record empty if distinct records own the same identifier or a BacDive ID is duplicated. It preserves all candidate reference entries for a repeated field-reference identifier. [One-occurrence reader](../../scripts/adhoc/lookup_release_collection_accession_20261209.py) · [Original producer](https://github.com/Knowledge-Graph-Hub/kg-microbe/blob/1408e7099d039026d7611c240938d8e177753406/kg_microbe/transform_utils/bacdive/bacdive.py#L2357-L2365)

Explicit BacDive locators retain their subject, object or publication role and token position even when the accession lookup is ambiguous. A different ID on the opposite endpoint or in the publications field can coexist with a unique accession mapping. The reader can report an identity conflict when two IDs are attributed to the same endpoint. Every result grants zero scientific credit. The independent pilot verifier also rejects duplicate JSON keys and unexpected top-level assertions before reading the source.

## Measuring the remaining population

The selected release scope has 11,658,929 eligible occurrences without an explicit BacDive locator. The fraction reachable by collection accession remains unmeasured. Scanning the complete download once per occurrence would unnecessarily repeat the same work. [Explicit-locator accounting](https://github.com/CultureBotAI/EdgeMech/pull/316)

1. Build a private identifier-only index in one streaming pass over the frozen JSON. Keep canonical collection tokens, raw record and token positions, field owner references and source digest. Retain duplicate and conflicting identifiers. Verify the index against the independently replayed pilot before using another partition.
2. For each eligible release partition, keep every endpoint position that encodes a supported collection accession. Use the frozen scope bitmap and the explicit-locator index to count new occurrences and overlap separately. Count once per release ordinal even when both endpoints or multiple source fields match. Keep unsupported accession forms visible as a separate denominator for follow-up.
3. Report counts for exact unique matches, multiple records, conflicting explicit identifiers, unresolved references and unmatched accessions. Reconcile the union by release occurrence. Keep the number with a field-linked publication separate from the number with record-context bibliography. Select further independent positive, unmatched and ambiguous controls before expanding the review queue.

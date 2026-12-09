# BacDive collection-accession citation pilot

Release row 3,019,806 has a `kgmicrobe.strain:KACC-16954` subject and no explicit BacDive endpoint or publication locator. A complete scan of the frozen BacDive JSON found the exact collection token `KACC 16954` in one raw record, BacDive 140893. The object containing the collection-number field cites reference 43725. Its reference entry supplies PMID 26763907 and DOI `10.1099/ijsem.0.000893`. The result adds one eligible occurrence with a recoverable citation outside the explicit-locator population. It adds zero scientific reviews. [Issue 321](https://github.com/CultureBotAI/EdgeMech/issues/321) · [Kim et al.](https://doi.org/10.1099/ijsem.0.000893)

| Saved provenance | Pilot result |
| --- | --- |
| Original collection token | Record index 63,805, token 0, character interval `[0,10)` in `/63805/External links/culture collection no.` |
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
| Saved lookup | `0d5c35b15d6b7aa545d7b7262c0321eb9a0a3c94bd8944782ece15106f12cf31` |
| Saved independent readback | `cf8229cdd5689fa6065c36c1527614bc4c52648dbe9bdd2ce94085b7b4f11e52` |

The [one-occurrence reader](../../scripts/adhoc/lookup_release_collection_accession_20261209.py) currently accepts an uppercase alphanumeric collection code, one space and a positive decimal number without leading zeroes. It checks the exact encoded accession on a release endpoint, then compares whole tokens in structured collection-number fields. It preserves repeated tokens, raw record indices, reference identifiers and all possible owners of a repeated reference ID. Multiple matching raw records, duplicate BacDive record identities or disagreement with an explicit BacDive ID leave the selected record empty. An ambiguous field reference retains its alternatives. The explicit locator route remains separately visible for the same occurrence.

## Measuring the remaining population

The selected release scope has 11,658,929 eligible occurrences without an explicit BacDive locator. The fraction reachable by collection accession remains unmeasured. Scanning the complete download once per occurrence would unnecessarily repeat the same work. [Explicit-locator accounting](https://github.com/CultureBotAI/EdgeMech/pull/316)

1. Build a private identifier-only index in one streaming pass over the frozen JSON. Keep canonical collection tokens, raw record and token positions, field owner references and source digest. Retain duplicate and conflicting identifiers. Verify the index against the independently replayed pilot before using another partition.
2. For each eligible release partition, keep every endpoint position that encodes a supported collection accession. Use the frozen scope bitmap and the explicit-locator index to count new occurrences and overlap separately. Count once per release ordinal even when both endpoints or multiple source fields match. Keep unsupported accession forms visible as a separate denominator for follow-up.
3. Report counts for exact unique matches, multiple records, conflicting explicit identifiers, unresolved references and unmatched accessions. Reconcile the union by release occurrence. Keep the number with a field-linked publication separate from the number with record-context bibliography. Select further independent positive, unmatched and ambiguous controls before expanding the review queue.

# Library discovery through native BacDive citation identifiers

At the M1 catalogue cutoff of 21:28 UTC on December 13, 2026, an exact same-item PMID search found 72 publication records for 62 literal BacDive DOI keys. Searching the DOI aliases on their own found publications for 89 keys. One additional canonical record was discoverable through a PMID alone. Its PDF was already held under a separate canonical record for that DOI. The additional identifier route yielded zero additional works or PDF payloads.

The frozen September source contains 231,355 typed DOI mentions on 84,671 keys. Exactly 76,640 mentions have a valid PMID on their own citation item, representing 38,313 DOI/PMID pairs across 38,312 DOI keys. One key carries two different reported PMIDs on separate items. Each result retains the exact PMID that matched a catalogue record. The remaining 154,715 mentions have no valid same-item PMID. The separate population of 1,827 PMID-only items has no literal DOI and falls outside this table. [Frozen source comparison](https://github.com/CultureBotAI/EdgeMech/pull/522) · [DOI-only holdings audit](https://github.com/CultureBotAI/EdgeMech/pull/1722)

The additional record corresponds to PMID 27958192. Its 180,273-byte PDF had SHA-256 `8a927a192bf849ea03d51f8b641a1790082ff2de21fd2041205c962b3659b8f9`, the same object as the indexed PDF carrying both identifiers. The output counts catalogue records. The earlier holdings audit and the matching local file establish byte availability for this example. Citation matching supplies no evidence that an assessor read the publication. [Publisher record](https://doi.org/10.1099/ijsem.0.001411)

## Reproduction

The same-item input is the complete signed September v3 archive. The catalogue input for this comparison is the retained 1,472-record M1 snapshot with SHA-256 `16699a2308ce0282914e7c712918afd3b1b3744e233b20327ede191ad002c00b`. The real control used DOI `10.1099/00207713-52-3-813`. It recovered one numbered and one bibliography mention for PMID 12054243 and its retained abstract. The DOI also located two catalogue entries for the same PDF. Removing the control filter produced the full 84,671-row TSV. Its uncompressed SHA-256 is `0ccda42c489f1430e74881cb9662297993e004f9b2f53019cc917f1bfaa12c08`.

```sh
python scripts/adhoc/compare_bacdive_native_pmid_catalog.py \
  --same-item "$NATIVE_V3" --catalog "$M1_CATALOG" --catalog-sha256 "$CATALOG_SHA" \
  --only-doi 10.1099/00207713-52-3-813 > control.tsv
python scripts/adhoc/compare_bacdive_native_pmid_catalog.py \
  --same-item "$NATIVE_V3" --catalog "$M1_CATALOG" --catalog-sha256 "$CATALOG_SHA" > by-doi.tsv
```

The DOI column preserves archive order. The direct-record column contains canonical hashes. A PMID-record match has the form `PMID=canonical-hash`. Each of the four PMID result columns records the corresponding catalogue evidence separately. A catalogue publication with another DOI is a candidate requiring bibliographic verification. Source artifacts retain their nonpublication role.

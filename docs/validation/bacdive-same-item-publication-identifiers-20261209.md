# BacDive DOI and PMID acquisition index, December 9, 2026

The frozen download contains **38,311 DOI keys with one reported PMID** and **one DOI key with two**. Every reported PMID in this index belongs to one DOI key. The join requires a DOI and PMID in the same raw reference entry or the same external-literature item. It yields 38,313 distinct DOI–PMID pairs from 76,640 mentions. All 84,671 typed DOI keys remain available for lookup, including those without a PMID. [Frozen typed-key roster](https://github.com/CultureBotAI/EdgeMech/pull/402) · [Resource-type classification](https://github.com/CultureBotAI/EdgeMech/pull/432)

| #432 resource class | Strongest metadata available in an item containing the DOI | Distinct keys |
| --- | --- | ---: |
| Unclassified | Positive integer PMID | 38,312 |
| Unclassified | Journal field, no PMID | 69 |
| Unclassified | Title field, no journal or PMID | 29 |
| Unclassified | No title, journal or PMID | 1 |
| Recognized StrainInfo dataset | Title field, no journal or PMID | 46,260 |

These groups partition the 38,411 previously unclassified keys and the 46,260 independently recognized datasets. A PubMed identifier is an offline acquisition lead. Verify the indexed work's identity, article type, access depth and claim-specific passage separately. A title or journal field records only the presence of bibliographic metadata in that item. Existing library-object checks answer a separate question about source bytes already available. [Library availability method](https://github.com/CultureBotAI/EdgeMech/pull/445)

**Conflict for manual resolution.** Two different external-literature items of BacDive 14449, raw array index 14297, report the same DOI, `10.5817/csf2021-5-172`. Under `/14297/External links/literature/`, item 444 reports PMID 34875839 and item 450 reports PMID 35114794. The raw title, journal and year agree across the two items. Both pairings and their pointers are retained for an independent identifier check. None of the 38,313 PMIDs was assigned to multiple DOI keys. All 383,408 raw reference objects and 59,282 external-literature objects were checked, including objects without a typed DOI. Their recognized DOI and PMID fields contained zero arrays, multiple distinct scalar identifiers per item, invalid PMID fields or plural PMID strings.

**Field ownership.** The two source roles contain 173,899 reference DOI mentions and 57,456 external-bibliography DOI mentions. A uniquely resolved reference ID has at least one raw `@ref` owner for 157,828 of the reference mentions, spanning 49,659 keys. The roster retains the first verified raw reference, reference ID and digest of one owner pointer for lookup against the frozen catalog. A link can belong to a whole section. Check the specific field and occurrence before assigning evidence. A bibliography item alone cannot establish that link. There are 46,462 reference-only keys, 35,010 external-literature-only keys and 3,199 present in both roles. This acquisition index adds zero scientific, calibration or production credit.

**Canary.** In S-877, BacDive 63 at raw index 42, both `/42/Reference/3` and `/42/External links/literature/0` record DOI `10.1099/ijs.0.02911-0` and PMID 15545468. Each is one independently located item; acquisition needs one identifier pair. The original JCM deposit field instead cites reference 6023, a catalogue URL without a DOI. [Occurrence-specific assessment](https://github.com/CultureBotAI/EdgeMech/pull/517)

## Reproduce privately

Use the EdgeMech project environment. Set `RAW` to the frozen BacDive array, `CATALOG` to the authenticated #308 SQLite file and `RESOURCE_RECEIPT` to the full #432 receipt. The reader verifies the raw digest after EOF, authenticates the SQLite bytes it queries and checks the complete DOI-key and unclassified-key rosters. It retains one raw-item witness for each observed pair and role. Compressed hashes below apply to the original Python/zlib environment.

```sh
set -eu
umask 077
mkdir -m 700 "$OUT"
index() {
  "$EDGE_PYTHON" -B scripts/adhoc/bacdive_same_item_pmids_20261209.py \
    --raw "$RAW" --catalog "$CATALOG" --resource-receipt "$RESOURCE_RECEIPT" \
    --phase "$1" --out "$OUT/$1.json.gz"
}
index canary
(cd "$OUT" && echo '8d3781a5654d6ddce82022a54e3c741788568b68cf353e996aba51d9cf6cb696  canary.json.gz' | shasum -a 256 -c -)
gzip -cd "$OUT/canary.json.gz" | jq -e '.doi_keys["10.1099/ijs.0.02911-0"].same_item_pmids["15545468"] | length == 2'
index full
(cd "$OUT" && echo '0e13166253b85171738b24e78bb1b0d1ac8dbb1ab924ed102dc24b616830d51b  full.json.gz' | shasum -a 256 -c -)
gzip -cd "$OUT/full.json.gz" | jq '.summary.dois_with_multiple_reported_pmids, .summary.pmids_reported_for_multiple_dois'
```


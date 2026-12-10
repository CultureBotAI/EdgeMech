# Four reviewed acquisition aliases across the September collection-accession route

The four externally identified citations in [#531](https://github.com/CultureBotAI/EdgeMech/pull/531) are now available on **45 additional original occurrences** through unique collection accessions. Those occurrences were already counted among the 190,734 bibliographic leads supplied by this route beyond the explicit-locator baseline. The total number of eligible occurrences with a bibliographic lead is unchanged.

The reader checks every accepted partition in the [#388 census](https://github.com/CultureBotAI/EdgeMech/pull/388), then reopens the exact original row, scope bitmap, accession and raw catalogue sources of each match using [#393](https://github.com/CultureBotAI/EdgeMech/pull/393). The six reviewed raw citation items and independently determined acquisition DOI/PMID pairs come from the authenticated [#533 explicit-locator report](https://github.com/CultureBotAI/EdgeMech/pull/533).

| Citation | Original occurrences with this alias via accession only | Also reached the identical raw item via explicit locator |
| --- | ---: | ---: |
| Sullivan | 21 | 15 |
| Cleenwerck | 17 | 12 |
| Warnick | 4 | 2 |
| Qin | 3 | 1 |
| **Total** | **45** | **30** |

The 75 distinct original IDs yield 75 distinct occurrence–raw-reference pairs. None of the 75 collection fields cited the reviewed raw DOI. Each matches a record containing the chosen reference. All four PMIDs on this overlay come from the external bibliographic decisions. The output keeps source characters, resolver outcomes, matched collection fields and their actual references, and any same-record indexed DOI mention. Each occurrence keeps its original identity even when a paper is shared. Scientific, calibration and production credit are zero.

The control is original 2,911,437. Its subject accession ATCC 29489 uniquely resolves BacDive 17481, with Sullivan reference 43356 at `/17235/Reference/2/doi~1url`. The raw submitted DOI is `10.1046/j.1365-2672.2003.01932`; the indexed DOI adds the final `.x`, and the external PMID is 12752818. Its collection-field reference is 2935, and its September row has no explicit BacDive locator.

Use the accepted #388 `all.json`, the 254 saved partition/report pairs, the #393 catalogue/eligible map/accession index, and the six-item #533 `six.json`. Set the following shell array in the repository:

```sh
args=(--aliases "$B/bacdive-acquisition-alias-lookup-20261210/six.json"
      --accepted "$B/accession-partition-actuals/all.json"
      --reports "$B/accession-factored-m1/partition150-guarded"
      --census "$CENSUS" --scope "$B/selected-review-scope-v1"
      --catalog "$B/doi-full.sqlite" --catalog-verifier "$B/doi-full-readback-v2.json"
      --index "$B/accession-factored-m1/index/accessions.sqlite")
python scripts/adhoc/lookup_accession_citation_aliases_20261210.py "${args[@]}" \
  --ordinal 2911437 --occurrence-id urn:kg-microbe:occurrence:v1:e6074cc04ffeec6cb6a86bc7775542fc5fdacf7c9489c134ff2a38de4b31ee7e \
  --out "$OUT/pilot.json"
```

The control SHA-256 is `756fa5b9eb93f98dcd88276e26d8633245fa5df49dac31fabe0f9403e193d801`. After checking its saved source, run the same program and inputs with `--all --out "$OUT/full.json"` in place of the ordinal, occurrence ID and output. The private full SHA-256 is `f2f641406dfe915ec739fd70aa4a9d4389210b606078d225261f3975f5ae0d31`. A single-ordinal query can also return an eligible or excluded original with an empty `matches` list. Only each row's `matches` records its observed associations.

## Key-level acquisition coverage

All 83,013 distinct typed DOI keys in #393 occur in the [#522 raw same-item census](https://github.com/CultureBotAI/EdgeMech/pull/522). Of these, 44,863 are recognized StrainInfo datasets. For 38,058 other keys the global census locates a PMID on the same raw citation item as the DOI somewhere in the frozen download. Their 38,059 distinct PMIDs include the previously reviewed one-DOI/two-PMID exception. A summary by DOI key cannot establish a same-item PMID at a particular accession's matched record or field.

The remaining 92 keys include 66 with journal metadata, 25 with title metadata only and one with none of those fields. Joining the [#526 registry results](https://github.com/CultureBotAI/EdgeMech/pull/526) gives 86 journal articles, one book, one posted-content item and all four submitted keys missing at both registries. The indexed DOI keys for Cleenwerck, Warnick and Qin already occur in #393. Sullivan adds one external acquisition key. Keep all submitted keys, the original count of 83,013 typed keys, and the complete 84,671-key raw roster.

To reproduce the key-level counts, intersect the union of `result.identifiers_by_role.reference_doi` and `bibliography_doi` in #393 with the keys of `doi_keys` in #522 and `records` in #526. Use the #522 resource and metadata classes as supplied. For #526 use the registry type for resolved items and keep the two-registry misses separate. The three private input SHA-256 digests are `44d1a5516aa27295764d52a8ff3b651d188dcc902eac8ce31214b3e0836d1a06`, `0e13166253b85171738b24e78bb1b0d1ac8dbb1ab924ed102dc24b616830d51b` and `b6a2f3b07300579d05affa0f207348e3997464de455248c10e7be24f62b9ce13`, respectively.

The offline key-level companion for [#548](https://github.com/CultureBotAI/EdgeMech/issues/548) authenticates those three inputs and the six-item #533 alias report. Run one DOI, reopen its raw and external identifiers, then run all keys:

```sh
key_args=(--accession-keys "$B/accession-saved-identifiers/all-unique-keys.json"
          --same-item "$B/bacdive-same-item-publication-20261209/full-v3.json.gz"
          --registry "$B/bacdive-99-registry-20261209/full-post525.json"
          --aliases "$B/bacdive-acquisition-alias-lookup-20261210/six.json")
python scripts/adhoc/summarize_accession_doi_metadata_20261210.py "${key_args[@]}" \
  --doi 10.1046/j.1365-2672.2003.01932 --out "$OUT/metadata-sullivan.json.gz"
gzip -dc "$OUT/metadata-sullivan.json.gz" | jq '.rows[0]'
python scripts/adhoc/summarize_accession_doi_metadata_20261210.py "${key_args[@]}" \
  --all --out "$OUT/metadata-full.json.gz"
gzip -dc "$OUT/metadata-full.json.gz" | jq '.counts'
```

The single-key receipt SHA-256 is `01722015988bb9e964408699f3701cc5ef624ae0b0e1aea5c3a1afe64e463ecb`. The full private compressed receipt is 501,361 bytes, SHA-256 `7f84b584ec643287f52b0734f9a7b2709b89681492b8cb5451285988101c8363`. Its Sullivan entry equals the pilot. Only the separate external-identification field supplies that PMID.

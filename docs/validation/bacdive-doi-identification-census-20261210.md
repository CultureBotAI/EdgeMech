# Identification of typed BacDive DOI citations

The September BacDive roster contains 84,671 distinct normalized DOI keys from 231,355 typed reference and bibliography mentions. One key has two same-item PMIDs. The census keeps both comparisons under the original DOI and counts that key once. [Original roster](https://github.com/CultureBotAI/EdgeMech/pull/522)

| Identification result on December 10, 2026 UTC | Distinct literal DOI keys |
| --- | ---: |
| StrainInfo dataset identifier pattern, checked against a DataCite example | 46,260 |
| Same-item PMID returned by MED with the matching indexed DOI | 38,286 |
| Same-item PMID returned by MED with a different indexed DOI | 1 |
| Same-item PMID absent from the MED response | 25 |
| Exact Crossref registration among keys without a same-item PMID | 95 |
| Literal DOI missed both registries, publication identified from the source citation | 4 |
| **Total** | **84,671** |

The 38,312 same-item DOI keys account for 38,313 DOI–PMID pairs. Both PMIDs for `10.5817/csf2021-5-172` returned the same DOI, giving 38,287 concordant pairs. PMID 10319519 returned a different DOI from its BacDive citation. All returned MED records supplied an indexed DOI. The 25 absent MED records require separate verification. These are comparisons to the December 10 MED index. A separately discovered identifier keeps its own provenance.

The same-item DOI keys account for 20,047 reference and 57,456 bibliography mentions. Of those 77,503 mentions, 76,640 reported a valid PMID on that particular citation item. The other 863 share a DOI with a citation item that reported a PMID. The StrainInfo keys occur on 46,260 reference fields. The remaining 99 DOI keys occur on 107,592 reference fields. Crossref identifies 93 of those keys as journal articles, one as a book and one as posted content.

The four registry misses occur on six raw reference items. Bibliographic evidence identifies four indexed articles for those references. Only the corrected Sullivan DOI adds an acquisition key outside the frozen roster. Each alias retains its raw reference identifiers, source pointers, resolver outcome and externally sourced PMID. Source identification adds zero scientific assessments, calibration reviews or production reviews. [Registry replay](https://github.com/CultureBotAI/EdgeMech/pull/526) · [Citation identities](https://github.com/CultureBotAI/EdgeMech/pull/531) · [Original-item lookup](https://github.com/CultureBotAI/EdgeMech/pull/533)

The private report has one row per literal DOI, with its count in each typed field. The MED rows preserve every PMID comparison. The summary counts pairs by status, DOI keys by the set of statuses and exact matches by the publication type reported by MED. A DOI mismatch leaves the intended publication identity unresolved by that comparison alone. The publication type strings describe indexed records. They do not establish a strain-specific observation. [MED comparison](https://github.com/CultureBotAI/EdgeMech/pull/670) · [Independent reconciliation](https://github.com/CultureBotAI/EdgeMech/pull/675)

Use the reviewed #675 receipt digest for the selected MED table. The reader checks the other four private inputs against fixed digests. Its single-PMID control on PMID 15545468 returned one exact DOI, with one typed reference and one bibliography mention. The saved control SHA-256 is `622aeddafe402c7ef074135a341cddfb189f43249102e8cab5654447ed9df955`.

```sh
python scripts/adhoc/bacdive_doi_identification_census_20261210.py \
  --phase canary --roster "$ROSTER" --registry "$REGISTRY" \
  --identities "$IDENTITIES" --resolver "$RESOLVER" \
  --med-table "$SINGLE_TABLE" --med-receipt "$SINGLE_RECEIPT" \
  --receipt-sha256 a6f7e6aee9f0c2cc30134b7824b290474c6698959cae1170c95b457a4a9d019f \
  --output "$CANARY_OUT"
```

For the full cohort, select `--phase full`, the complete MED table, its independently verified receipt and digest, and a fresh private output path. The reader binds both phases to the specific reviewed receipt and verifies the MED table bytes named by that receipt. Reopen the gzip to read the aggregate `summary` and the source pins.

| Full-corpus evidence | SHA-256 |
| --- | --- |
| MED table, 38,313 comparisons | `af97719e6dcb94e40a5eae3ec30f4bc90ac17d845d368f2fd09d2faad986f4da` |
| Independent MED reconciliation, 300 pages | `1b0501f2680945fef94004c9507381673557890200bc85aa3acc98c4f8a0bfab` |
| Integrated output, 926,856 bytes | `eaa85dc0e3b38793ea7da768d90a0089c6b571d3051cbf688b7f612eb2faf085` |

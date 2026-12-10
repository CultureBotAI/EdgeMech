# Identification of typed BacDive DOI citations

The September BacDive roster contains 84,671 distinct normalized DOI keys from 231,355 typed reference and bibliography mentions. One key has two same-item PMIDs. The census keeps both comparisons under the original DOI and counts that key once. [Original roster](https://github.com/CultureBotAI/EdgeMech/pull/522)

| Source of identification | Literal DOI keys | What was checked |
| --- | ---: | --- |
| StrainInfo identifier pattern | 46,260 | The normalized string matches the versioned strain-dataset pattern. The pattern was checked against a DataCite example. |
| Same-item PMID | 38,312 | Compare all 38,313 native DOI–PMID pairs to their MED records. Keep missing records, absent indexed DOIs and differing DOIs distinct. |
| No same-item PMID, outside the StrainInfo pattern | 99 | Crossref identifies 93 journal articles, one book and one posted work. Four literal keys missed both Crossref and DataCite. |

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

For the full cohort, select `--phase full`, the complete MED table, its independently verified receipt and digest, and a fresh private output path. Reopen the gzip to read the aggregate `summary` and the source pins.

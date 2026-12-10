# Original-article leads from compilation-cited Gram observations

In the frozen September graph, 3,851 eligible BacDive originals cite the compilation on their own signed Gram observation. Matching the strain and Gram status to the version 3 table yields **1,192 originals with 1,077 distinct article DOI keys**. These include 382 positive and 810 negative originals. The direct BacDive field citation remains the compilation. The table supplies an article to inspect. This lookup adds zero individual assessments, calibration admissions or production admissions.

The earlier #617 population is a subset of this one. All 38 earlier per-original traces reproduce in full, including 13 with an article lead and 25 with unresolved strain identity. The other 3,813 signed originals add 1,179 leads. The acquisition index in the private result groups original ordinals by article DOI.

| Result on the 3,851 originals | Count |
| --- | ---: |
| Qualified strain identity and matching Gram sign, with a usable article DOI | 1,192 |
| Qualified strain identity and matching Gram sign, without a usable article DOI | 3 |
| Unresolved strain identity | 2,656 |

The 1,195 qualified strain matches comprise 472 literal matches and 723 compact collection-accession matches. Every qualified dataset row has the same Gram sign as its enrolled original. The private result retains any released opposite-sign original separately.

Of the 1,192 leads, 1,154 appear separately in the same BacDive record bibliography and 14 in both that bibliography and a reference item. For 24 originals the table DOI is absent from the corresponding raw record. Those 24 leads have 23 distinct keys. An independent query against the complete frozen lexical catalogue found 12 keys on 13 of those originals absent throughout the catalogue. These counts describe identifier availability. The articles' contents require a separate read.

| Unresolved identity reason | Originals |
| --- | ---: |
| Unresolved spelling within a shared collection | 751 |
| Insufficient independent collections or no qualifying new spelling | 557 |
| Taxonomic name differs | 451 |
| Multiple candidate table rows | 381 |
| Unconfirmed strain designation | 233 |
| No candidate table row | 154 |
| Strain designation occurs on another raw record | 64 |
| Competing codes within a shared collection | 37 |
| Deposit occurs on another raw record | 15 |
| Conflicting collection accessions | 11 |
| Designation repeats a deposit witness | 1 |
| Literal T designation present in the raw data | 1 |

Use the #619 full-620 private signed inventory, the #617 one-original control and 38-original result, the same frozen raw BacDive JSON and the version 3 Figshare table. Both new outputs are private gzip files. Run the one-original control and check its saved bytes before processing the cohort.

```sh
set -eu
set -- python scripts/adhoc/trace_all_signed_gram_article_leads_20261210.py \
  --roster "$SIGNED_INVENTORY" --prior-pilot "$PRIOR_PILOT" --prior-full "$PRIOR_FULL" \
  --raw "$BACDIVE_RAW" --dataset "$FIGSHARE_TABLE"
"$@" --output "$OUT/canary.json.gz"
printf '%s  %s\n' 56813b732b8702f8456e44a530a7bf4c5df6053af1e76a21f07941f138a15c08 "$OUT/canary.json.gz" | shasum -a 256 -c -
"$@" --verified-canary "$OUT/canary.json.gz" --output "$OUT/full.json.gz"
printf '%s  %s\n' 3cc81fef55939a67feab5df73f32f1446dfc543481fa1813fab42595e1ff5c74 "$OUT/full.json.gz" | shasum -a 256 -c -
```

# Two shape citations with a misdirected printed DOI

BacDive reference 23233 names the Cleenwerck et al. paper and reproduces the DOI printed in its ahead-of-print notice, `10.1099/ijs.0.02064-0`. On December 9, 2026 at 11:02:30 UTC, the DOI resolver returned a 301 to `10.1099/00207713-52-5-1603`. Crossref identifies that destination as a different paper on pages 1603–1608. The publisher landing returned 403. PubMed assigns the exact title in BacDive to **PMID 12361257** and **DOI 10.1099/00207713-52-5-1551**. Use those identifiers to retrieve the titled paper for these two field citations. [PubMed](https://pubmed.ncbi.nlm.nih.gov/12361257/) · [Titled article](https://doi.org/10.1099/00207713-52-5-1551) · [Redirect target metadata](https://api.crossref.org/works/10.1099/00207713-52-5-1603)

| September release row | Retained BacDive record and field | Cell shape as recorded | Collection accessions appearing in both the record and the article’s type-strain statement |
| --- | --- | --- | --- |
| 3,225,222 | 12, raw array index 95, *Acetobacter cerevisiae* | rod-shaped | ATCC 23765, DSM 14362, LMG 1625 |
| 3,296,293 | 13, raw array index 94, *Acetobacter malorum* | ellipsoidal | DSM 14337, LMG 1746 |

In both records, the observation’s `Morphology/cell morphology/0/@ref` points to `Reference/3/@id`. That entry contains the exact article title and printed DOI. The paper assigns the two sets of accessions to the respective species. The first record spells another collection accession NCIMB 8894, while the article uses NCIB 8894. Only literal matches count in the table. The two observations are different; a reviewer still needs a strain-specific passage for each claim. This bibliographic correction adds zero calibration and production credit. The identity of the raw download consumed by the historical graph producer remains unresolved. [BacDive 12](https://bacdive.dsmz.de/strain/12) · [BacDive 13](https://bacdive.dsmz.de/strain/13)

The #359 pair stream contains 7,164 distinct occurrence/DOI pairs spanning 2,919 DOI strings. Exactly two pairs carry this printed DOI. Both retain their original token, field and reference pointers. The overlay records their release identities, the time-bound redirect, the title-matched DOI and PMID, and the exact per-strain accession intersection. Its scope is limited to these two occurrences. [Pair census](../validation/bacdive-cell-shape-paper-reuse-20261209.md) · [Reviewed bibliographic metadata and source hashes](bacdive-23233-article-identities-20261209.json)

The replay consumes the retained `bacdive_strains.json`, the full `pairs.jsonl` from #359 and the reviewed metadata projection in this branch. The projection identifies the existing neutral owner’s PubMed XML, original paper, redirect-target record and access receipt by SHA-256. Those sources were rechecked without an additional paper acquisition. Run first with `--ordinal 3225222` and reopen the pilot before processing both occurrences. Use a fresh private output destination for each invocation. [Replay helper](../../scripts/adhoc/overlay_bacdive_23233_article_identity_20261209.py)

```sh
python scripts/adhoc/overlay_bacdive_23233_article_identity_20261209.py \
  --raw "$BACDIVE_RAW" --pairs "$FROZEN_PAIRS" --ordinal 3225222 --output "$PRIVATE_DIR/pilot.json"
python scripts/adhoc/overlay_bacdive_23233_article_identity_20261209.py \
  --raw "$BACDIVE_RAW" --pairs "$FROZEN_PAIRS" --output "$PRIVATE_DIR/both.json"
```

The independently reopened pilot SHA-256 is `593a103d7ff50e4cd39423ef423806e3f6ca559f90335a45c8f7b2eebcc2d038`. The two-occurrence receipt is `7f7a50cccdd64b514b639b1a4f163ecf461e2edb6d6718874c7061a7b91b1ea9`. The first occurrence is identical in both outputs.

# LPSN publication links in the September graph and current producer

All **95,530** eligible September taxon-to-publication close matches in [the frozen inventory](https://github.com/CultureBotAI/EdgeMech/pull/658) have exactly one corresponding publication-to-taxon assertion in the completed offline LPSN API transform. Each current row has the exact literal publication and taxon IDs, predicate `biolink:mentions`, relation `IAO:0000142` and primary source `infores:lpsn`. The corresponding 95,530 physical producer rows are distinct. All 18 earlier examples are included.

| September publication namespace | Original occurrences | Distinct publication IDs |
| --- | ---: | ---: |
| DOI | 65,642 | 19,230 |
| PMID | 29,888 | 17,303 |
| Total | 95,530 | 36,533 |

The join found zero missing pairs, duplicate matches, normalized-only matches, mismatched source/relation/predicate rows on the reverse pair, or surviving original-direction close matches within these pairs. The 36,533 publication identifiers cover 34,301 taxon identifiers. A publication can have both DOI and PMID identifiers.

The September graph and the current **producer output** are separate artifacts. This check confirms the representation emitted by that producer on its completed offline cache. A complete merged graph requires its own check. The comparison adds zero individual scientific assessments or admissions.

The helper authenticates the original September members, eligibility partitions, earlier 18 identities, BacDive DOI roster, the aggregate inventory, the native producer receipt and the physical native edge table. Each individual private output includes the original ordinal, occurrence ID and row digest, plus the matched current data-row number, digest and fields. The script checks literal identity first and records DOI case variants distinctly. It retains repeated or competing physical matches and any old-direction close matches.

Use the same inputs for both phases and a fresh private output directory.

```bash
set -eu
umask 077
mkdir -m 700 "$PRIVATE_OUTPUT"
inputs=(--edges "$SEPTEMBER_EDGES" --nodes "$SEPTEMBER_NODES" --scope "$SELECTED_SCOPE"
        --prior "$PRIOR_18_IDENTITIES" --dois "$BACDIVE_TYPED_KEYS_GZIP"
        --native "$NATIVE_EDGES" --producer-receipt "$NATIVE_COMPLETION")
script=scripts/adhoc/compare_lpsn_publication_mentions_20261210.py
reference=docs/reviews/lpsn-publication-matches
python "$script" "${inputs[@]}" --phase one --reference "$reference-one-20261210.json" \
  --out "$PRIVATE_OUTPUT/one.json.gz"
shasum -a 256 "$PRIVATE_OUTPUT/one.json.gz"
python "$script" "${inputs[@]}" --phase full --reference "$reference-full-20261210.json" \
  --canary "$PRIVATE_OUTPUT/one.json.gz" --out "$PRIVATE_OUTPUT/full.json.gz"
```

The native transform receipt SHA-256 is `b2f628dda822999a520e591bb9536936d5d4a98d11d8ad72d6292a0c19a487f4`. The native table contained 137,627 physical data rows and hashed to `35cf0401dbf940d3d0f9f048954b4b5148588a471480bb87138f38f20dfa1c80`. The private pilot and full receipt hashes are `f7da0396238fa22990a14619c52a0ba0fe0f7bd0e83fc5010237326ffe91e361` and `36444c3bef43a98bd5984469917598aafc6ec8e6fa23e2b39834d6182adadaaf`.

## Independent producer comparison

A separate DuckDB check starts with the historical LPSN API producer table. It verified the digest of each input and parsed the exact bytes it verified. All 95,530 historical rows had distinct pairs and exactly one corresponding corrected publication-to-taxon row. None retained the old direction. Independent negative controls rejected missing, substituted and multiple files and an invalid phase. [Missing-input correction](https://github.com/CultureBotAI/EdgeMech/issues/663)

Set `LPSN_OLD` to the historical LPSN API edge TSV and `LPSN_NEW` to the completed producer edge TSV. Export both. The single-pair pilot output should report one historical row and one corrected row.

```sh
LPSN_PHASE=pilot duckdb -bail -json < scripts/adhoc/compare_lpsn_producer_publications_20261210.sql
LPSN_PHASE=full duckdb -bail -json < scripts/adhoc/compare_lpsn_producer_publications_20261210.sql
```

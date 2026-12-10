# September LPSN taxon–publication assertions

The September 29 release has **95,530 eligible original occurrences** with primary source `infores:lpsn`, predicate `biolink:close_match`, a taxon subject and a DOI or PMID publication object. Every one has the literal relation `skos:closeMatch`. No pair of taxon and publication identifiers repeats. The group spans **34,301 taxon IDs**. One publication may have both a DOI and a PMID.

| Object identifier | Eligible occurrences | Distinct taxon IDs | Distinct publication IDs | Occurrences outside the prior 18 |
| --- | ---: | ---: | ---: | ---: |
| DOI | 65,642 | 34,301 | 19,230 | 65,633 |
| PMID | 29,888 | 29,888 | 17,303 | 29,879 |
| Either | 95,530 | 34,301 | 36,533 | 95,512 |

All 95,530 physical candidates had the exact subject category `biolink:OrganismTaxon` and the exact object category `biolink:Publication` in the original node table. Zero were excluded by the verified September scope. The same source and predicate had zero eligible reversed Publication-to-OrganismTaxon occurrences with a DOI or PMID subject. The 18 previously identified rows were rechecked by original ordinal, occurrence ID and row SHA-256.

Of 19,230 DOI identifiers, **13,503** also occur among the **84,671** original BacDive typed DOI keys. Those 13,503 keys occur on **19,954** eligible LPSN assertions. Outside the previous 18 rows, the corresponding figures are **13,502** keys and **19,945** assertions. Comparisons fold ASCII letter case in the DOI and preserve punctuation. BacDive's roster combines reference DOI and strain bibliography items. Shared key membership alone supplies neither a particular BacDive observation owner nor a result from reading a paper.

The earlier KG-Microbe label audit counted 36,533 previously unnamed publication identifiers. Its unit was a node. The September numbers above count physical occurrences using their archived source, predicate, endpoint categories and scope. The later maintained producer uses a publication-to-taxon mentions relation for its publication fields. A release-wide demonstration of that correction requires a graph built from the corrected source. The incidence totals carry zero assessment, calibration or production admissions. [Producer correction](https://github.com/Knowledge-Graph-Hub/kg-microbe/pull/1849) · [Earlier edge canary](https://github.com/CultureBotAI/EdgeMech/issues/73) · [Separate complete-graph tracking case](https://github.com/CultureBotAI/EdgeMech/issues/639)

## Reproduce the aggregate

Use the original September TSV members, the verified full selected-scope directory, the prior 18-row identity JSON and the complete BacDive typed DOI key export. The helper checks their digests before accepting results. Run once per phase, using a new output path. The full phase reopens the pinned pilot and compares its original to the corresponding result from the complete population.

```bash
inputs=(--edges "$SEPTEMBER_EDGES" --nodes "$SEPTEMBER_NODES" --scope "$SELECTED_SCOPE"
        --prior "$PRIOR_18_IDENTITIES" --dois "$BACDIVE_TYPED_KEYS_GZIP")
python scripts/adhoc/count_lpsn_publication_matches_20261210.py "${inputs[@]}" --phase one --out one.json
cmp one.json docs/reviews/lpsn-publication-matches-one-20261210.json
python scripts/adhoc/count_lpsn_publication_matches_20261210.py "${inputs[@]}" --phase full --canary one.json --out full.json
cmp full.json docs/reviews/lpsn-publication-matches-full-20261210.json
```

# Evidence for urea hydrolysis in *Oenococcus oeni*

September release occurrence **295154** attributes a negative urea-hydrolysis assertion to MetaTraits. Its evidence level is `observation`. The December 10 species table contains **267 negative genome predictions for 148 distinct record names**. The two prediction tools both assessed 119 of those names. Each of the other 29 appears under one tool. A separate laboratory paper reports results for a named strain. [MetaTraits species view](https://metatraits.embl.de/taxon?query=Oenococcus+oeni&rank=species&taxonomy=ncbi) · [MetaTraits methods](https://doi.org/10.1093/nar/gkaf1241)

| Prediction method | proGenomes3 | SPIREv1 | Total records |
| --- | ---: | ---: | ---: |
| MICROPHERRET | 120 | 14 | 134 |
| Traitar | 119 | 14 | 133 |

The September source records 267 observations, four databases and 100% false at `/summaries/20`. Its species row is physical line 33109 of the retained NCBI species summary file. It omits individual record identifiers and source names. The December table reproduces those aggregate values. Historical membership and historical method attribution remain unresolved. The released row SHA-256 is `f4cbd24733cc1dce70ae1d596fb0df5755af06b85e1d7750f481cfeed7bdfa21`. [Producer evidence-level issue](https://github.com/Knowledge-Graph-Hub/kg-microbe/issues/2174)

Liu et al. report no detectable urease activity in extracts from the cultures tested, which included the wine strain *Leuconostoc oenos* OENO. The inspected publisher abstract supplies strain-level experimental evidence. [Liu et al., DOI 10.1111/j.1365-2672.1996.tb03537.x](https://academic.oup.com/jambio/article-abstract/81/5/486/6723564)

Arena et al. also studied wine bacteria. M1 inspected the indexed abstract and an article-text rendering of printed pp. 156–157. The rendering interleaves the two printed columns. The results paragraph on p. 157 explicitly names *L. hilgardii* X1B for the negative urease result. The *O. oeni* results in the passage concern arginine. Both papers were located independently of the archived MetaTraits summary. [Arena et al., DOI 10.1016/S0168-1605(99)00133-6](https://pubmed.ncbi.nlm.nih.gov/10733246/) · [Inspected article text, pp. 156–157](https://www.academia.edu/6155396/Arginine_citrulline_and_ornithine_metabolism_by_lactic_acid_bacteria_from_wine)

## Reproduce the comparison

Use the original NCBI species JSONL row with its terminating newline and the two saved MetaTraits JSON responses. On December 10 the public metabolism table returned one row for the exact species and trait filter on the first request, then all 267 on the second. The initial row matched in both responses. The checker pins every input by SHA-256 and reports the two evidence populations separately.

```sh
python3 scripts/adhoc/check_oeni_urea_sources_20261210.py parent-row.jsonl one.json observations-267.json
```

The full response is 108,768 bytes, SHA-256 `999bf7f5655101c33aa49db87c40820f7e01193e28e7b9dd5f8e1f02325c20b2`. Its private-library identifier is `source:metatraits:oeni-hydrolysis-urea-observations-json`. Given those same bytes, `jq -c '.data=.data[:1]' observations-267.json` also reproduces the separately retrieved first response, SHA-256 `d235b252fcc78f87c4d1c2d1f0297782c95d1884c7a8e39cb94cce16440cba8e`. The archived species row hashes to `f7c86390b1e47d31ac47f8dd95465766ec0935231b89270cabc0da888e6500c7`. The report hashes to `ac690f3a11d479383a436147be97b233391dac8e897f376c9c3f837c34f60a77`. This source comparison contributes zero scientific reviews.

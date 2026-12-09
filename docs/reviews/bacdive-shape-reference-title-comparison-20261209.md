# DOI comparison for BacDive shape references with matching paper titles

Two BacDive shape observations cite an ahead-of-print DOI that now resolves to a different article. The field-owned reference and a separate entry in the same strain's bibliography give the same article title but different DOIs. The discrepancy occurs on release rows 3,225,222 and 3,296,293. Both refer to the paper indexed as PMID 12361257. The original paper itself printed the historical DOI. The two strain-specific observations still require separate scientific judgments. [Case-specific resolution](https://github.com/CultureBotAI/EdgeMech/pull/368) · [PubMed record](https://pubmed.ncbi.nlm.nih.gov/12361257/) · [Current destination of printed DOI](https://doi.org/10.1099/ijs.0.02064-0)

The comparison covered the 7,111 release occurrences with a DOI on a cell-shape field. They contain 7,164 occurrence–DOI pairs and 7,179 paths from an observation to a literal DOI token. Counts below use paths, including multiple references on an occurrence. Titles were compared within each retained BacDive record after Unicode canonical normalization, case folding and whitespace normalization. Punctuation and word order were preserved. [Frozen input](https://github.com/CultureBotAI/EdgeMech/pull/359)

| Result for the field-owned reference | Paths |
| --- | ---: |
| Matching title and DOI in the strain bibliography | 194 |
| Matching title, different DOI in the strain bibliography | 2 |
| Title present, no matching title in the strain bibliography | 6,937 |
| Field-owned reference has no title | 46 |

Only 196 paths permitted this within-record DOI comparison. An agreement identifies consistent metadata. A missing title match leaves the DOI identity unresolved by this method. The comparison does not query a resolver, replace an identifier or award scientific credit.

The single-occurrence pilot for row 3,225,222 produced receipt SHA-256 `b201b2e2d3ddcfe64e2826099dcf2cd147653e435f358ddcb715daa9fb454866`. The full replay produced `b68624ecb9365acea7f2c63927dd00b541daab5e19168fd2d635f88ac0caece6`. The receipt binds the release, raw array, pairs and catalog, and preserves the two discrepant field and bibliography paths. The historical generating download remains uncertified. [Replay helper](../../scripts/adhoc/compare_bacdive_shape_citation_titles_20261209.py)

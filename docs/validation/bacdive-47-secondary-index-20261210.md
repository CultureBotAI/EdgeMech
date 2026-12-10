# Secondary-index abstract availability for 47 BacDive citations

One of the 47 remaining record-local field DOI keys had an exact title and DOI with an abstract in the Semantic Scholar Academic Graph API v1. The article on soil isolates of *Paenibacillus polymyxa* returned 1,990 abstract characters. The index record carried no PMID. The original BacDive entry has one reference DOI occurrence. [Article record](https://doi.org/10.4172/2155-6199.1000271)

| Index response | DOI keys |
| --- | ---: |
| Exact DOI and title, substantive abstract returned | 1 |
| Exact DOI and title, no substantive abstract returned | 38 |
| Returned DOI matched but title differed, no abstract returned | 3 |
| Record lookup returned HTTP 404 | 5 |

The private result has one row per prior literal DOI and a SHA-256 digest of `34f3c760b36e412d32d4a8bf70abc00ddf65ea1831b2b9365061bc8201dec9e4`. An independently reopened registry supplies the comparison title. Each API receipt identifies the request, HTTP status, response hash/size, returned identifiers and title, and measured abstract length and digest. Receipt times refer to original local persistence. Abstract prose and article bodies are outside this product. The [earlier 125-key report](https://github.com/CultureBotAI/EdgeMech/pull/814) retains its original result.

The first live control was the 1980 Lactobacillus taxonomy paper. A second control used a 1995 Caldicellulosiruptor taxonomy paper. Both publisher pages displayed the expected frontmatter and an abstract section. Both API records returned the matching title and DOI with no abstract. A separately retained positive control from the earlier audit verified the same API's substantive abstract path without repeating that request or adding its DOI to the 47. [First publisher record](https://www.microbiologyresearch.org/content/journal/ijsem/10.1099/00207713-30-1-53) · [Second publisher record](https://link.springer.com/article/10.1007/BF00305357)

The reader takes the frozen audit root, a private output directory and an output filename. Save a single in-cohort result before supplying it via `--verified-pilot` for the full run. The default replays existing API receipts offline. The `--online` flag permits a single request per missing DOI receipt, in order; a provider or transport failure stops further requests. The five 404 responses are definitive for those requests at that index and date. The result measures availability and adds zero scientific assessments.

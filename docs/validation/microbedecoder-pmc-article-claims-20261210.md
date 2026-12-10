# Find the September assertions attributed to a PMC article

Bryant and Small (1956) is the assigned primary paper for 15 eligible September occurrences. The graph and native CSV contain the bibliographic text. A title and year lookup supplied the DOI, and the retained LPSN entry independently corroborated the paper's identity. The released publication cells are empty. This DOI is outside the 84,671 typed BacDive DOI keys. [Primary record](https://pubmed.ncbi.nlm.nih.gov/13345770/) · [Native citation audit](https://github.com/CultureBotAI/EdgeMech/pull/756)

| Native CSV record | Released subject | Metabolism | Substrate | Products | Total |
| ---: | --- | ---: | ---: | ---: | ---: |
| 19449 | *Succinivibrio dextrinosolvens* | 1 | 1 | 5 | 7 |
| 8852 | *Lachnospira multipara* | 1 | 1 | 6 | 8 |

The offline reader selects an article in the verified PMC locator index and joins its ordinals to the September cohort and the native citation audit. It records the released assertion, the labels, the exact citation bytes in base64, the evidence field, and the producer-row and release-row hashes. A correction notice and a proposed primary paper keep their respective citation roles. Use the resulting claims to check the paper species by species. A provider's download address establishes where to look. [PMC locator audit](https://github.com/CultureBotAI/EdgeMech/pull/780)

For a single original, set `COHORT` to the frozen 463-original cohort and `B` to the December private evidence root. Use a private output directory. The report contains the returned locator and source identities. It does not request the article or assign a scientific judgment.

```sh
reader=scripts/adhoc/read_microbedecoder_pmc_claims_20261210.py
set -- --cohort "$COHORT" --doi 10.1128/jb.72.1.22-26.1956 \
  --locators "$B/literature-463-pmc-locators-20261210/full.json" \
  --native-audit "$B/literature-463-citation-audit-20261210/full-qualified.json"
python "$reader" "$@" --ordinal 8102605 --out "$OUT/pilot.json"
shasum -a 256 "$OUT/pilot.json"
python "$reader" "$@" --verified-pilot "$OUT/pilot.json" --out "$OUT/paper-claims.json"
```

The reopened one-original result had SHA-256 `b4c29f46fc8c3fa1cb48733836a44cd561b59ef6cbd288131d22a1ceb8c37d18`. The 15-original result had SHA-256 `dd64cdfacd2e0ab1494fbf6cca78624745efc1ec951ff16c288bee989487db1a`. Both carry PMID 13345770, PMCID PMC289716 and the retained public PDF locator.

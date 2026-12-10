# Europe PMC availability metadata for BacDive citations

Europe PMC reported a PDF for **11,078** exact DOI–PMID pairs and open access for **6,401** in its retained December 10, 2026 MED search responses. The population contains 38,287 matching pairs for 38,286 distinct literal DOI keys. One DOI has two matching PMIDs. All 38,287 have explicit Y/N values for the four fields below. The 26 pairs with another identity status remain in their separate audit. [Pair identity verification](https://github.com/CultureBotAI/EdgeMech/pull/675) · [Exception audit](https://github.com/CultureBotAI/EdgeMech/pull/695)

| Field in the cached LITE result | Pairs with Y or a value | Distinct DOI keys with Y or a value |
| --- | ---: | ---: |
| `inEPMC` | 11,127 | 11,127 |
| `inPMC` | 11,128 | 11,128 |
| `pmcid` | 11,127 | 11,127 |
| `fullTextIdList.fullTextId` | 11,127 | 11,127 |
| `hasPDF` | 11,078 | 11,078 |
| `isOpenAccess` | 6,401 | 6,401 |
| `fullTextUrlList.fullTextUrl` with an explicit URL | 0 | 0 |

The open-access and PDF indicators overlap on 6,359 pairs. An additional 42 are marked open access and have `hasPDF=N`. One record has `inPMC=Y`, `inEPMC=N` and no PMCID. The linked repository IDs identify potential full-text records. Actual access to each article, its current license, and availability at other providers require separate checks.

The independently verified 16:04 UTC two-host library snapshot held a PDF or full-text object for **41** of the matching DOI keys. M1 held PDFs for 36 keys and text for five. M5 held PDFs for 26 and text for three. Six of the 11,078 keys marked `hasPDF=Y` had a verified PDF or full-text object on either host, including one with a held PDF. The other 11,072 are metadata-based candidates for later retrieval. Abstracts and supplements have separate kinds in the holdings. These counts add zero newly fetched articles and zero scientific assessments.

## Offline reproduction

The [reader](../../scripts/adhoc/measure_med_reported_access_20261210.py) authenticates the pair table, the independent completeness receipt and the two-host holdings snapshot. Each query and response has a recorded digest. The one-pair run opens the actual query page, joins the exact DOI and PMID, and checks the source flags and held objects. The full run recomputes that complete saved pilot before reading the 300 enrolled pages. The private output retains per-pair flags and full-text identifiers, per-DOI holdings evidence, and separate totals for pairs and distinct keys.

```bash
set -e
med="$B/bacdive-pubmed-identity-20261210"
args=(--table "$med/full.json.gz" --completeness "$med/independent-full-completeness.json"
      --pages "$med/pages" --holdings "$B/library-bacdive-availability-1600-20261210/bound-full.json")
reader=scripts/adhoc/measure_med_reported_access_20261210.py
python "$reader" "${args[@]}" --out "$PRIVATE/pilot-local.json.gz"
python "$reader" "${args[@]}" --pilot "$PRIVATE/pilot-local.json.gz" --out "$PRIVATE/full-local.json.gz"
```

Pilot SHA-256 `5ce8da94e3c03d3f3f9c623af94f94a4ae39ea1f6b4561aacc8c9392648bae86`. Full SHA-256 `edc84b4c8743f496e5e3997d6c2ffc487aa28161fbfaf3a67fdd20ddd87eef01`. All provider data were already on disk.

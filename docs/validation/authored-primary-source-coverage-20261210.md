# Individual authored coverage by September primary knowledge source

On December 10 UTC, **85 distinct September originals** had an individual, nonblind assessment in these inventories. Their physical release rows name three primary knowledge sources. Of the 18 source groups with eligible rows, 15 have no representative in the 85, covering **6,718,841 eligible occurrences**. The largest unrepresented group is GTDB-MetaTraits. The separate MetaTraits group has two assessments among 4,365,897 eligible originals.

| Released primary knowledge source | Eligible originals | Individually assessed |
| --- | ---: | ---: |
| `infores:bacdive` | 4,518,786 | 62 |
| `infores:metatraits` | 4,365,897 | 2 |
| `infores:gtdb-metatraits` | 3,417,267 | 0 |
| `infores:gtdb` | 1,471,034 | 0 |
| `infores:gold` | 705,750 | 0 |
| `infores:microbedecoder` | 441,228 | 21 |
| `infores:lpsn` | 290,999 | 0 |
| `infores:prego` | 237,745 | 0 |
| `infores:rhea` | 196,437 | 0 |
| `infores:madin_etal` | 182,406 | 0 |
| `infores:bactotraits` | 87,856 | 0 |
| `infores:mediadive` | 57,286 | 0 |
| `infores:faprotax` | 53,171 | 0 |
| `infores:bergey-manual` | 15,013 | 0 |
| `infores:metpo` | 1,575 | 0 |
| `infores:vpi-anaerobe-manual` | 1,276 | 0 |
| `infores:assay-metadata` | 563 | 0 |
| `infores:microbedecoder-literature` | 463 | 0 |
| **Total** | **16,044,752** | **85** |

The grouping uses the literal `primary_knowledge_source` column in each released occurrence. For example, the enzyme assertion at ordinal 7,535 carries `infores:bacdive`. Upstream assay and chemical data may contribute to its interpretation. The eligible denominator applies the frozen 14-ontology tuple exclusion; it includes the 1,575 eligible METPO occurrences. Thirteen additional source labels have zero eligible occurrences. Their rows remain available in the machine result. [Frozen scope](https://github.com/CultureBotAI/EdgeMech/pull/315) · [Eligible source denominators](https://github.com/CultureBotAI/EdgeMech/pull/335)

| Source | Versioned, common labels | Versioned, verbatim labels | Earlier native-only, six categories | Earlier native-only, six narrative findings | Separate HD-17 assessment |
| --- | ---: | ---: | ---: | ---: | ---: |
| BacDive | 45 | 6 | 5 | 5 | 1 |
| MicrobeDecoder | 20 | 0 | 1 | 0 | 0 |
| MetaTraits | 2 | 0 | 0 | 0 | 0 |
| **Total** | **67** | **6** | **6** | **5** | **1** |

The versioned assessments contribute 73 distinct originals. Eleven additional native cases have six authored findings, and the separately accepted HD-17 case contributes one. One of the 85, ordinal 7,526, also appears in the dated 488 pre-cutoff historical decisions. The table counts it once. The intersection with the frozen ten is empty. This accounting adds zero formal scientific, calibration or production admissions. A zero identifies a gap in these individual assessments; the historical archive, aggregated source triage and later work have different scopes. [Versioned ledger](https://github.com/CultureBotAI/EdgeMech/pull/545) · [Native-only reconciliation](https://github.com/CultureBotAI/EdgeMech/pull/534) · [Separate HD-17 readback](https://github.com/CultureBotAI/EdgeMech/pull/553)

## Reproduce the counts

Use the private accepted evidence root `B` and the complete September `CENSUS` directory containing the manifest and original Parquet partitions. Each selected original is identified by its row number, release occurrence ID and original raw-row digest. The reader verifies its partition and eligibility bitmap against their SHA-256 pins before reading the original primary source. For the denominator, it verifies the accepted source-group receipt and checks that its release and scope pins agree with the complete scope manifest. The 85-original run reads 29 of the 882 census partitions. [Reader](../../scripts/adhoc/authored_source_coverage_20261210.py)

```sh
set -eu
umask 077
mkdir -m 700 "$OUT"
reader=scripts/adhoc/authored_source_coverage_20261210.py
python "$reader" --root "$B" --census "$CENSUS" --phase canary --out "$OUT/canary.json"
(cd "$OUT" && echo 'd6a9707f153fa4e5f7143fdb35948784cd5fdfe8caeb4e1d25aa8c8dcc59c513  canary.json' | shasum -a 256 -c -)
python "$reader" --root "$B" --census "$CENSUS" --phase full --out "$OUT/full.json"
(cd "$OUT" && echo '084d9eb552ad4f882ca082b8b05233571b690ee73cf4b5e4f9afd30c2095e8ce  full.json' | shasum -a 256 -c -)
```

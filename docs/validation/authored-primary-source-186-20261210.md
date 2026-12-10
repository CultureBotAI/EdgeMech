# Primary sources of 186 individually assessed September originals

At the December 10, 2026 cutoff of 186 distinct authored originals, 11 of the 18 primary sources with eligible September occurrences had an individually assessed original. The seven remaining sources account for 366,529 eligible occurrences. PREGO, MediaDive and FAPROTAX account for 348,202 of them. The earlier 85-original inventory represented three sources. [186-original cutoff](https://github.com/CultureBotAI/EdgeMech/pull/708) · [85-original inventory](https://github.com/CultureBotAI/EdgeMech/pull/554)

| Released primary knowledge source | Eligible occurrences | Authored originals | With verified six-axis versions |
| --- | ---: | ---: | ---: |
| `infores:bacdive` | 4,518,786 | 150 | 120 |
| `infores:metatraits` | 4,365,897 | 3 | 3 |
| `infores:gtdb-metatraits` | 3,417,267 | 1 | 1 |
| `infores:gtdb` | 1,471,034 | 1 | 1 |
| `infores:gold` | 705,750 | 1 | 1 |
| `infores:microbedecoder` | 441,228 | 22 | 21 |
| `infores:lpsn` | 290,999 | 3 | 3 |
| `infores:prego` | 237,745 | 0 | 0 |
| `infores:rhea` | 196,437 | 1 | 1 |
| `infores:madin_etal` | 182,406 | 1 | 1 |
| `infores:bactotraits` | 87,856 | 2 | 2 |
| `infores:mediadive` | 57,286 | 0 | 0 |
| `infores:faprotax` | 53,171 | 0 | 0 |
| `infores:bergey-manual` | 15,013 | 0 | 0 |
| `infores:metpo` | 1,575 | 0 | 0 |
| `infores:vpi-anaerobe-manual` | 1,276 | 0 | 0 |
| `infores:assay-metadata` | 563 | 1 | 1 |
| `infores:microbedecoder-literature` | 463 | 0 | 0 |
| **Total** | **16,044,752** | **186** | **155** |

Each original contributes once to the literal `primary_knowledge_source` on its September release row. The other 31 comprise 12 earlier authored originals and 19 subsequent originals with public correspondence between their authors' and independent reviewers' records. One of the 186 also occurs in the dated 488 historical cases. Thirteen additional source labels have zero eligible occurrences and remain in the machine-readable table. This inventory adds zero formal scientific, calibration or production credits. [Release eligibility](https://github.com/CultureBotAI/EdgeMech/pull/315) · [Source denominators](https://github.com/CultureBotAI/EdgeMech/pull/335)

## Reproduction

Use the private accepted evidence root `B` and September `CENSUS` containing the SHA-256-verified Parquet partitions. Four pinned inventories reconstruct the 85, 154, 167 and 186 cutoffs. The reader verifies the original row, occurrence identifier, partition and eligibility bitmap before extracting the source. The 186-original comparison consumed 62 of the 882 census partitions. [Reader](../../scripts/adhoc/authored_primary_source_186_20261210.py)

```sh
set -eu
umask 077
mkdir -m 700 "$OUT"
reader=scripts/adhoc/authored_primary_source_186_20261210.py
python "$reader" --root "$B" --census "$CENSUS" --ordinal 5924024 --out "$OUT/pilot.json"
(cd "$OUT" && echo '155c0e4e38b32cfbc95f2c9032680ef139adb048b0e977e1647b2cf8f8410316  pilot.json' | shasum -a 256 -c -)
python "$reader" --root "$B" --census "$CENSUS" --out "$OUT/full.json"
(cd "$OUT" && echo '38478abf54d3721032dfac40ab18029b4801f16c210c6370681c44d3ac91505c  full.json' | shasum -a 256 -c -)
```

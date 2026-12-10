# Five independently accepted Task19 accession assessments

Five new M5 assessments concern eligible September BacDive strain-to-collection assertions. Each original is absent from the previous 79 authored assessments, the 488 documented pre-cutoff originals and the ten frozen calibration identities. The four-case snapshot had 72 versioned and 83 authored originals. The independently accepted LMG assessment brings those totals to **73 versioned and 84 authored**, including 67 with the common vocabulary, six with verbatim native labels and eleven earlier assessments outside the versioned inventory. One prior original overlaps the historical 488, giving 560 versioned-or-historical and **571 authored-or-historical** originals. New formal scientific, calibration and production admissions are zero. [Accepted predecessor](https://github.com/CultureBotAI/EdgeMech/pull/539)

| Original | Registered inputs | Primary evidence actually read by native assessor |
| ---: | ---: | --- |
| 6,611,523 | 14 | Selected pages of the six-page primary article. |
| 4,381,752 | 15 | Indexed primary abstract in two representations of one publication. |
| 5,826,716 | 15 | Indexed primary abstract. The saved publisher-page observation was attributed to M1. |
| 5,991,605 | 15 | Indexed primary abstract. The registered source differentiates the catalogue reference from the paper. |
| 6,746,419 v02 | 17 | The first indexed abstract names LMG S-19264 and NCIMB 30130. M5 checked a separate M1-attributed title against the raw record bibliography. It names the S-prefixed designation and DSM 44701. |

The first four assessors returned `SUPPORTED_AS_STATED` for the claim, `SUPPORTS` for literature, `CORRECT` for relation and both endpoint nodes, and `SUPPORTED` for source fidelity within their stated comparison. The independent decisions accepted the saved assessment, observed own-case access and native completion. All five retained a separate HOLD concerning the chronology of the scripts that prepared the inputs. The 5,991,605 independent decision also qualified the authoring process because the assessor corrected an unfinished draft in place.

For 6,746,419 the released object uses bare `LMG-19264`; both raw LMG spellings occur. The assessor recorded `INSUFFICIENT_EVIDENCE` for the claim, `PARTIAL` for literature, `UNRESOLVED` for the relation, `CORRECT` for both endpoint nodes and `SUPPORTED` for immediate source fidelity. M5 read the first indexed abstract, the second-paper note and the raw bibliography. The official LMG catalogue, both papers' bodies and the catalogues reported by M1 were outside the assessor’s direct reading. The two paper observations concern strain aliases. The semantics of `close_match` for this pair remain unresolved in v02. Later source work can support a new version of this same original. [First paper](https://doi.org/10.1099/00207713-51-3-843) [Second paper](https://doi.org/10.1016/j.jbiotec.2014.08.038)

## Reproduction

Use the project interpreter and the private input root `B` that contains the frozen September inputs, previous ledger and reviewed Task19 bundles. Set `RELEASE` to the September 29 release directory and `OUT` to a new destination. Each run reopens original eligibility, the physical release row, the archived author and independent evidence, and the zero-credit boundaries.

```bash
set -eu
umask 077
mkdir -m 700 "$OUT"
D=docs/reviews/nonblind-census-manifests-20261209
reader=scripts/adhoc/append_nonblind_assessments_20261209.py
python "$reader" --root "$B" --release "$RELEASE" --manifest "$D/16-task19-accession-canary.json" \
  --manifest-sha256 603c9a79f1c83ab4df59fb31053858a17f7719a71c84224ed226985ddfc95af9 \
  --previous-sha256 22ebd98b8e3c924d60ce09c917fe00cb25b9322121912f4330d5af03d8b17d3f --out "$OUT/canary.json"
(cd "$OUT" && echo '2e5a9e339c9743cdffa2d532042e2eb16b9ac86ddf22771e203c777ad06d0f98  canary.json' | shasum -a 256 -c -)
python "$reader" --root "$B" --release "$RELEASE" --manifest "$D/17-task19-three-followons.json" \
  --manifest-sha256 8f01cd4b1a28ef055913f283929a26ea61aeab71f37fd71a623a682dfea3face \
  --previous-sha256 603c9a79f1c83ab4df59fb31053858a17f7719a71c84224ed226985ddfc95af9 --out "$OUT/four.json"
(cd "$OUT" && echo 'ba623aa5b687642e4b14aa44b29d015cdb9634fae8a461dddf20cc915563f97e  four.json' | shasum -a 256 -c -)
python "$reader" --root "$B" --release "$RELEASE" --manifest "$D/18-task19-lmg-v02.json" \
  --manifest-sha256 b98908ca1b25e9347824354358eef55ac6effdc42bd1803cfc94dd1548dc8e2e \
  --previous-sha256 8f01cd4b1a28ef055913f283929a26ea61aeab71f37fd71a623a682dfea3face --out "$OUT/five.json"
(cd "$OUT" && echo '1230deb81a3d537795270165cfc656520030ac3210fc92872ca57b00fbfa878a  five.json' | shasum -a 256 -c -)
```

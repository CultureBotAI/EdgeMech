# Four independently accepted Task19 accession assessments

Four new M5 assessments concern eligible September BacDive strain-to-collection assertions. Each original is absent from the previous 79 authored assessments, the 488 documented pre-cutoff originals and the ten frozen calibration identities. The ledger now contains 72 versioned originals, including 66 with the common six-axis vocabulary and six with native labels. The eleven previously documented narrative or categorical assessments outside the versioned inventory bring the total to 83 authored originals. One earlier original overlaps the historical 488, giving 559 versioned-or-historical and 570 authored-or-historical originals. Formal scientific, calibration and production admissions added are zero. [Accepted predecessor](https://github.com/CultureBotAI/EdgeMech/pull/539)

| Original | Registered inputs | Primary evidence actually read by native assessor |
| ---: | ---: | --- |
| 6,611,523 | 14 | Selected pages of the six-page primary article. |
| 4,381,752 | 15 | Indexed primary abstract in two representations of one publication. |
| 5,826,716 | 15 | Indexed primary abstract. The saved publisher-page observation was attributed to M1. |
| 5,991,605 | 15 | Indexed primary abstract. The registered source differentiates the catalogue reference from the paper. |

All four assessors returned `SUPPORTED_AS_STATED` for the claim, `SUPPORTS` for literature, `CORRECT` for relation and both endpoint nodes, and `SUPPORTED` for source fidelity within their stated comparison. The independent decisions accepted the saved assessment, observed own-case access and native completion. All four retained a separate HOLD concerning the chronology of the scripts that prepared the inputs. The 5,991,605 independent decision also qualified the authoring process because the assessor corrected an unfinished draft in place. Its finalized assessment and recorded correction are both bound. A prospective registration on its own adds zero assessments.

## Reproduction

Use the project interpreter and the private input root `B` that contains the frozen September inputs, previous ledger and reviewed Task19 bundles. Set `RELEASE` to the September 29 release directory and `OUT` to a new destination. Both runs reopen original eligibility, the physical release row, the archived author and independent evidence, and the zero-credit boundaries.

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
```

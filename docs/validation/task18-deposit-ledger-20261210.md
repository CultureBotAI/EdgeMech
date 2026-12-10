# Five December 10 native deposit assessments

Five distinct eligible September occurrences now have individually versioned M5 assessments. The versioned ledger grew from 63 to 68 originals, with 62 latest vectors in the common vocabulary and six in their native vocabulary. Including the eleven other authored occurrences established by the December 10 reconciliation brings the current authored count to 79. The historical lower bound is still 488. A single earlier original belongs to both inventories, giving 555 distinct originals across versioned and historical evidence, or 566 across all observed current authored and historical evidence. Each of the five is outside the previous 74 authored IDs, 488 historical IDs and ten frozen calibration IDs. Changes to formal scientific, calibration and production admissions are zero. [Prior versioned ledger](https://github.com/CultureBotAI/EdgeMech/pull/530) · [Prior authored reconciliation](https://github.com/CultureBotAI/EdgeMech/pull/534)

| Original ordinal | Registered inputs | Literature | Relation | Subject node | Object node |
| ---: | ---: | --- | --- | --- | --- |
| 6,559,546 | 15 | SUPPORTS | CORRECT | CORRECT | CORRECT |
| 4,391,466 | 17 | SUPPORTS | UNRESOLVED | CORRECT | CORRECT |
| 3,401,972 | 18 | SUPPORTS | UNRESOLVED | CORRECT | UNRESOLVED |
| 6,594,946 | 17 | PARTIAL | UNRESOLVED | UNRESOLVED | CORRECT |
| 6,943,852 | 17 | PARTIAL | UNRESOLVED | UNRESOLVED | CORRECT |

All five authors assigned claim `SUPPORTED_AS_STATED` and source fidelity `SUPPORTED` within their documented limits. The canary relied on selected pages from a primary paper and a culture-collection projection. Its endpoint evidence came from an October producer comparison. The last two assessors had a positive September object-node lookup and an unresolved September subject-node lookup. The version 03 registration for 3,401,972 includes the corrected source locator. The five-case index preserves the corrected transcription of the case digest for 6,943,852. Previous source-access and isolation findings remain attached to the cases and versions where they arose.

The independent final reports verify the saved six-axis artifact, observed own-case input access and native terminal. The private ledger retains each assessor’s literature evidence and endpoint limitations, the original registration scope, the seven independently hashed output files via their bundle, and earlier HOLD references with their context. A bounded PASS grants no unqualified process approval. Checkpoint 359 verified five terminations. The later final index binds all five scoped independent decisions. Paper access and culture-collection access have their own limits in each assessment.

## Reproduction

Use the repository Python environment. Set `B` to the retained private evidence root, `RELEASE` to the September 29 directory containing the original manifest and edges, and `OUT` to a fresh private output directory. The helper authenticates the literal case bundle, independent final and input manifest before the maintained appender verifies original-row identity, selected scope and membership. The full replay also reopens the one-case manifest.

```bash
set -eu
umask 077
mkdir -m 700 "$OUT"
D=docs/reviews/nonblind-census-manifests-20261209
reader=scripts/adhoc/append_nonblind_assessments_20261209.py
python "$reader" --root "$B" --release "$RELEASE" --manifest "$D/14-task18-deposit-canary.json" \
  --previous-sha256 fc18ebc3e6ab473d7432a91eead04d2132f424cbf2a4c59888b565902d835810 \
  --manifest-sha256 2c7efad4e036121a42d2d4c60565f5603ebb0bb68689a347f855d80597bdb502 --out "$OUT/canary.json"
(cd "$OUT" && echo '5058a947ee91b19c59405b239ed7c451aed21f43a5579083180044c71d86dbba  canary.json' | shasum -a 256 -c -)
python "$reader" --root "$B" --release "$RELEASE" --manifest "$D/15-task18-deposit-remainder.json" \
  --previous-sha256 2c7efad4e036121a42d2d4c60565f5603ebb0bb68689a347f855d80597bdb502 \
  --manifest-sha256 22ebd98b8e3c924d60ce09c917fe00cb25b9322121912f4330d5af03d8b17d3f --out "$OUT/full.json"
(cd "$OUT" && echo '3c89ceb2326e7d47a9a2e7f53cd62b4e479d80d010ecdb54d8ded55055573218  full.json' | shasum -a 256 -c -)
jq '.rows[] | select(.ordinal == 6559546) | .versions[-1]' "$OUT/full.json"
```

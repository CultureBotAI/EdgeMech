# Tasks 50 and 51 nonblind assessment coverage

The first independently finalized original adds one versioned six-axis assessment to the previous census. At this cutoff there are **142** originals with versioned six-axis assessments and **154** with any observed authored review. The corresponding unions with the historical 488 are **629** and **641**. The added original falls outside the historical and frozen calibration sets. New formal, calibration and production admissions are all zero. [Previous census](https://github.com/CultureBotAI/EdgeMech/pull/641)

The author recorded direct primary-paper access and identified which statements covered the study group and which established the individual type designation. The private result preserves the original reading extent and all six judgments. The independent observer verified the native terminal and separately recorded a coordinator-reported outer exit of zero. The exact outer exit time is unknown. A failed preliminary comparison and a later successful comparison before acceptance are both preserved. Reservations and source screening confer no additional assessments.

## Private replay

Set `EVIDENCE` to the private evidence root, `RELEASE` to the September release directory and `OUT` to a new output directory. The 22-file pilot bundle and its independent final preserve all 96 earlier sparse rows. The new result contains 97 sparse rows plus the existing 45-original anchor.

```sh
set -eu
python scripts/adhoc/append_nonblind_assessments_20261209.py \
  --root "$EVIDENCE" --release "$RELEASE" \
  --manifest docs/reviews/nonblind-census-manifests-20261209/61-task50-pilot.json \
  --manifest-sha256 d7dbe351e5b6ec41a95ca5a1322b427fcb527a98ba899a41a747ed606525994d \
  --previous-sha256 ee40eb96d17c3b5a9e0fa64931e5face677df81519262a040337ff06d5804228 --out "$OUT/pilot.json"
printf '%s  %s\n' 1f8c92f7e5599755fc4b77533b7eae8f6851cb372acb5e506fe4397c376a38f7 "$OUT/pilot.json" | shasum -a 256 -c -
```

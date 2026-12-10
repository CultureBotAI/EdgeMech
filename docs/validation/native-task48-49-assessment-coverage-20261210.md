# Tasks 48 and 49 nonblind assessment coverage

Five independently checked September originals bring the census to **141** with versioned six-axis assessments and **153** with any observed authored review. Their respective unions with the 488 historical originals are **628** and **640**. All five fall outside the preceding census, the historical 488 and the frozen calibration ten. Scientific, calibration and production admissions each increased by zero. [Previous census](https://github.com/CultureBotAI/EdgeMech/pull/636)

Two of the five assessors recorded conflicting evidence for the claim and its literature. Three recorded support on both axes. The private records retain all six authored categories, the assessor's grounds for the relation judgment and the independent account of source access. For the two Task 49 originals the observer distinguished reading text and captions across four pages from reading an abstract and the relevant type description, including a cropped page image.

Two Task 48 workers initially refused before acceptance or scientific work. The ledger counts the independently finalized second attempts once each. The third worker's first actual session used the second issuance. One writer closed with a digest manifest that gives no separate completion time. For all three, the first independent final recorded the native terminal and left the outer caller pending. A later independent index attributes their successful exits to the coordinator. The Task 49 final records two coordinator-reported successful exits. The exact outer process-finish times are unknown for all five.

The three Task 48 observers inspected finite command inventories of 62, 64 and 56 completed commands. Their accounts retain one corrected byte comparison and one failed comparison followed by a successful check. The private results preserve these qualifications alongside each observer's decision on the saved assessment.

## Private replay

Use the private evidence root, the September release directory and an empty output directory. The five manifests bind 132 case-file entries, including shared files recorded for more than one original. The previous 91 sparse records, the pilot's 92 and the unmodified 45-original anchor are retained within the full result. Run the following commands in order.

```sh
set -eu
python scripts/adhoc/append_nonblind_assessments_20261209.py \
  --root "$EVIDENCE" --release "$RELEASE" \
  --manifest docs/reviews/nonblind-census-manifests-20261209/59-task48-pilot.json \
  --manifest-sha256 e885f4b6b8e7c5e1d0bbff2afed6b182a335200571355fd7bcb85a0898104249 \
  --previous-sha256 1f5a536920c492f2de008748ff30ef99fcdbadefebf6411fdef3dfac67d45113 --out "$OUT/pilot.json"
printf '%s  %s\n' 850cbd0abef3ee47a1ee42e3eaf8b919d5de802e0f153cffac617b9d835d0e7d "$OUT/pilot.json" | shasum -a 256 -c -
python scripts/adhoc/append_nonblind_assessments_20261209.py \
  --root "$EVIDENCE" --release "$RELEASE" \
  --manifest docs/reviews/nonblind-census-manifests-20261209/60-task48-49.json \
  --manifest-sha256 ee40eb96d17c3b5a9e0fa64931e5face677df81519262a040337ff06d5804228 \
  --previous-sha256 e885f4b6b8e7c5e1d0bbff2afed6b182a335200571355fd7bcb85a0898104249 --out "$OUT/full.json"
printf '%s  %s\n' 928286448f016a13d7e6f2c57f2eb368c2b55a776a316fabdd2c5afff62569b2 "$OUT/full.json" | shasum -a 256 -c -
```

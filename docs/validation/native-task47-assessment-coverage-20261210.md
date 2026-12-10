# Task 47 nonblind assessment coverage

Five eligible September originals increased versioned six-axis coverage from 131 to **136** and the number with an observed authored review from 143 to **148**. Including the 488 historical originals gives **623** and **635** distinct originals, respectively. The five have no overlap with the previous census, the historical 488 or the frozen calibration ten. This delivery adds zero formal scientific, calibration or production admissions. [Preceding census](https://github.com/CultureBotAI/EdgeMech/pull/632)

The five independent final reports confirm the six saved categories for each original. All five assessors marked literature support as `SUPPORTS`. Their recorded access ranges from an abstract and targeted formal-description paragraphs to complete article pages. For one assessment, the paper connects the target strain to a group-level diagnosis through its documented membership. The ledger preserves the source extent and the strict Biolink and project-convention interpretations for each original.

One independent reviewer accepted the saved assessment and recorded a process hold because the assessor used an inline verification program. The ledger preserves that finding and the hashes of the original call and source. All five native sessions reached their scientific terminal. Four initial independent reports still listed the outer caller as pending. A subsequent report records that the coordinator observed all four callers exit successfully. It gives a lower bound on the time of observation. The exact process-finish times are unknown.

## Private replay

Supply the private evidence root, the September release directory and an empty private output directory. Run the first original and verify the saved digest before running the complete five.

The five manifests authenticate 116 case-file entries. Two additional documents link four pending caller statuses to their later observations. The complete output preserves the 45-original anchor and every one of the preceding 86 sparse records. Removing the four cases added after the pilot reproduces all 87 pilot records.

```sh
set -eu
python scripts/adhoc/append_nonblind_assessments_20261209.py \
  --root "$EVIDENCE" --release "$RELEASE" \
  --manifest docs/reviews/nonblind-census-manifests-20261209/57-task47-pilot.json \
  --manifest-sha256 9f0266bfd32bf49b0461db757ac2fc7a0e5bd954f1ca821eea09fe731f4c97e8 \
  --previous-sha256 e8062da4ef4f3eb43deb3b9e756b9ebf745894c37f82d5dd64195c67a731c6de --out "$OUT/pilot.json"
printf '%s  %s\n' 641cb9d825034cc23090e92b9f2fc3b6ced42ed5f6a95213651b808891c3deaf "$OUT/pilot.json" | shasum -a 256 -c -
python scripts/adhoc/append_nonblind_assessments_20261209.py \
  --root "$EVIDENCE" --release "$RELEASE" \
  --manifest docs/reviews/nonblind-census-manifests-20261209/58-task47-five.json \
  --manifest-sha256 1f5a536920c492f2de008748ff30ef99fcdbadefebf6411fdef3dfac67d45113 \
  --previous-sha256 9f0266bfd32bf49b0461db757ac2fc7a0e5bd954f1ca821eea09fe731f4c97e8 --out "$OUT/full.json"
printf '%s  %s\n' 08c9236052af79f94fe13d3400273a445a9d76f8ba4c70b4433b127ddf06b6f0 "$OUT/full.json" | shasum -a 256 -c -
```

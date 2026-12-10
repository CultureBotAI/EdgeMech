# Task 43 source access and native identity

The frozen September census now contains **120 versioned six-axis originals and 132 originals with observed authorship**. Including the 488 historical originals gives **607 and 619**, respectively. Original 3,180,320 is eligible and outside the historical 488 and frozen ten. All 74 preceding sparse ledger records remain identical. The signed comparison row, 3,180,485, contributes zero reviewed originals. The increment in scientific, calibration and production credit is zero. [Previous cumulative result](https://github.com/CultureBotAI/EdgeMech/pull/626)

The assessor recorded conflicting evidence for the claim. The literature category relies on an attributed M1 reading of four printed pages. The M5 assessor personally inspected the preserved repository metadata and abstract, which contains no Gram result. The frozen M5 retrieval returned no verified body. Later operator retrieval work is outside the assessor's evidence scope. The relation judgment uses the project convention and retains both strict Biolink endpoint mismatches. Source fidelity is **NOT_ASSESSABLE** because the original generating inputs remain unresolved.

The saved acceptance and completion use a generic assessor label. The independent observer identified the native UUID and turn from the original runtime and delivered task. The assessor saved completion at 07:49:23 UTC. The native terminal recorded 07:49:37.948 UTC. The initial observer recorded a pending outer disposition. A subsequent addendum binds caller 87135 and tool ac2a40 to the coordinator's reported exit of zero. The precise outer-exit clock was unavailable.

## Private replay

The private source bundle and both independent reports are required. The verifier reopens the exact 30-column original, both 13-column endpoints, the original acceptance and task, six authored judgments, 20-member input manifest, recorded output sizes and hashes, native terminal and separately attributed caller exit.

```sh
set -eu
python scripts/adhoc/append_nonblind_assessments_20261209.py \
  --root "$EVIDENCE" --release "$RELEASE" \
  --manifest docs/reviews/nonblind-census-manifests-20261209/52-task43.json \
  --manifest-sha256 cd1c8506153728782ab2f336cc622f6c9f34cd14f3abfee2246c124a7bf7711a \
  --previous-sha256 40af6509397dcd504b6be1dbd1f68cad454f37598a3a31c49913e7e12f81c4cf --out "$OUT/one-original.json"
printf '%s  %s\n' fb9357c65a0142db038a43a4426726fba43abe9692148c77fffd7b0bfaea4085 "$OUT/one-original.json" | shasum -a 256 -c -
```

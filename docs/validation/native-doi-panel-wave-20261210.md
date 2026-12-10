# Native nonblind panel assessments

The first verified successor to [the 100-original cutoff](https://github.com/CultureBotAI/EdgeMech/pull/575) contains one new original, 4,407,354 (H-12). The positive row 4,407,353 supplied comparison evidence. All 43 earlier sparse ledger entries compare equal. The one-case checkpoint contains 89 versioned six-axis originals and 101 with any observed authored review. One original also belongs to the 488-member historical minimum, yielding unions of 576 and 588 respectively. There is zero frozen-ten overlap and zero new formal credit.

The H-12 author assessed the negative occurrence and retained the competing well mappings. The saved categories are claim `CONTRADICTED_AS_STATED`, literature `REFUTES`, relation `INCORRECT`, subject `CORRECT`, object `INCORRECT` and source fidelity `NOT_ASSESSABLE`. The verifier preserves the author's source locators, relation standards and reader-specific publication access. The packet included M1's report on the primary paper and a separate method account. The assessor's own frozen input included neither document body. Fifteen research inputs and three control files were registered. The independent reader confirmed the actual 04:05:18.757Z terminal and the exact artifacts. The separate outer receipt names the same local completion file digest and terminal time, and attributes caller 25539 exit 0 to the root observer.

With the authorized private evidence root and frozen September release used in #575, rerun the maintained append to a fresh private output and verify its digest.

```sh
M=docs/reviews/nonblind-census-manifests-20261209/30-h12.json
python scripts/adhoc/append_nonblind_assessments_20261209.py \
  --root "$EVIDENCE" --release "$RELEASE" --manifest "$M" \
  --manifest-sha256 201f35a87dc5f4fdfa2a91aa62a033851464f003ccdd000b4218f9b4979d719f \
  --previous-sha256 6fbc597cff57540a6ee6db6813816d3fc7131563813a4c79546113332571b585 \
  --out "$OUT/canary-h12.json"
shasum -a 256 "$OUT/canary-h12.json"
```

The verified, mode-0600 canary has 307,697 bytes and SHA-256 `d53d01ef40ac764170e66f4377890096d0f0f5c27775600b6df4f52ca1a6148e`.

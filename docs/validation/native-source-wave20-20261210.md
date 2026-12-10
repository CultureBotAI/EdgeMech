# Task 20 native source assessments

At the first Task 20 cutoff, Rhea original 14,374,707 adds one eligible September occurrence. The ledger contains **87 versioned six-axis assessments** and **99 distinct originals with observed authored review**. The historical minimum remains 488. One historical original overlaps the current set, giving 586 originals with either authored or historical review. The versioned-or-historical union is 574. There is no overlap with the frozen calibration ten and no additional formal credit. [Previous 98-case cutoff](https://github.com/CultureBotAI/EdgeMech/pull/571)

The Rhea-to-EC case links a reaction and an activity class. The author supported the claim, judged the literature partial and the relation correct, rated the Rhea node correct and the EC node incorrect, and judged fidelity to the recorded upstream source supported. The independent final preserves three separate producer emissions. Their individual generating inputs and the particular producer occurrence that supplied the merged row remain untraced. The source and literature sections retain the author's distinction between directly inspected case files and attributed upstream evidence. The same independent final records the root's observation of caller 90583 exiting 0, tool `a8b096`, alongside the separately observed native completion.

The private canary verified all 13 registered artifacts. Its combined source inventory binds the three control files and the 16 research inputs. All 41 previously stored sparse entries compare equal. Run the maintained manifest append using the evidence and release roots from #571, the preceding manifest digest `d396eed019f383764efed75636c35c184752f8bbfed3a5cdd1de797b5aa31c58` and a fresh output filename.

```sh
M=docs/reviews/nonblind-census-manifests-20261209/28-rhea.json
python scripts/adhoc/append_nonblind_assessments_20261209.py \
  --root "$EVIDENCE" --release "$RELEASE" --manifest "$M" \
  --manifest-sha256 6907c1a1f1d5df02b2b6118b80e9741b368295b705c577c08d5bcdf825204477 \
  --previous-sha256 d396eed019f383764efed75636c35c184752f8bbfed3a5cdd1de797b5aa31c58 \
  --out "$OUT/canary.json"
shasum -a 256 "$OUT/canary.json"
```

The reopened 267,837-byte result has SHA-256 `d10824837b5b505f53628ddd01064d517e43763346f05222f112db54f8e85c25`.

## Task 21 and the 100-original cutoff

The positive Oenococcus original 7,029,793 adds one assessment. All 42 preceding sparse entries, including the Rhea canary, compare equal. Original 7,029,794 supplied the negative comparison and contributed no assessment. **88 originals have versioned six-axis assessments and 100 have observed authored review.** One intersects the historical minimum of 488, giving 575 with either versioned or historical review and 587 with any authored or historical review. Neither new original overlaps the frozen ten. All formal credit fields remain zero.

The Oenococcus author judged the claim insufficient, literature partial, relation and subject correct, object incorrect and source fidelity contradicted. The source-fidelity decision concerns the named enzyme and reported sign. The exact generating branch remains inferred. The packet contained 15 research files, including four raw bibliography DOIs, four reference DOIs and one record-version DOI. The measured completion records one local deliverable. The independent final separately documents the native terminal at 03:44:31.156Z, and the companion records caller 28782 exiting 0 via tool 50643b. Both records identify the same native session and turn. The assessor used the packet's account of earlier literature access.

For Oenococcus original 7,029,793, the later M5 operator read page 6 of the English manufacturer insert. For Rhea original 14,374,707, a separate later M5 operator read page 8, Table 3 and Figure 7A of the Burén plant carbonic anhydrase paper. Each operator reading postdates its case’s frozen assessment. Both cases retain the evidence depth actually reached by their assessors.

The reused Rhea canary reproduced its earlier bytes before the Oenococcus append. The final private result is 292,117 bytes, with SHA-256 `3fc98993cd721bf6895858b8bf5086321d2be84ce69fb7236d3e204e933a2287`.

```sh
M=docs/reviews/nonblind-census-manifests-20261209/29-oenococcus.json
python scripts/adhoc/append_nonblind_assessments_20261209.py \
  --root "$EVIDENCE" --release "$RELEASE" --manifest "$M" \
  --manifest-sha256 6fbc597cff57540a6ee6db6813816d3fc7131563813a4c79546113332571b585 \
  --previous-sha256 6907c1a1f1d5df02b2b6118b80e9741b368295b705c577c08d5bcdf825204477 \
  --out "$OUT/full-wave21.json"
shasum -a 256 "$OUT/full-wave21.json"
```

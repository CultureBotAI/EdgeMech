# Native nonblind panel assessments

The two-case successor contains **90 versioned six-axis originals and 102 with observed authored review**. The historical minimum remains 488, with one original in common, giving respective unions of 577 and 589. The only additions to [the preceding ledger](https://github.com/CultureBotAI/EdgeMech/pull/575) are negative H-12 original 4,407,354 and positive HY002 original 6,034,659. Neither comparison-only neighbor received a version. All 43 earlier sparse rows remain identical, including their source and reader provenance. Frozen-ten overlap and new formal credits remain zero.

## First original and canary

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

## Second original and full readback

The HY002 author preserved conflicting claim evidence, partial literature support, correct relation and subject, incorrect object and unassessable source fidelity. The negative row 6,034,660 served only as the signed comparison. The raw panel's reference 20215 points to the LPSN database paper. The author distinguished that reference, the record-version DOI and the Huang article in the bibliography. The author read the registered 15-file packet offline and attributed the article and manufacturer-insert observations to their named readers.

The original measured acceptance and assessment completion are 263 seconds apart. The readback and independent native terminal at 04:21:41.242Z are separate events. The caller addendum reports caller 53295 exiting 0 via tool 67d656. That addendum names the exact 790-byte completion record and its digest. The 14-file bundle covers the separate actual startup observation, independent final and caller addendum. Each annotated source-column name and value reproduces the ordered 169-byte original. The five files on the author's readback table agree with the independent final and local bytes.

The H-12 canary was reopened on the final reader before running the two-case manifest. All 44 sparse entries from that canary also compare equal in the finished ledger.

```sh
M=docs/reviews/nonblind-census-manifests-20261209/31-hy002.json
python scripts/adhoc/append_nonblind_assessments_20261209.py \
  --root "$EVIDENCE" --release "$RELEASE" --manifest "$M" \
  --manifest-sha256 66ae9b848f15f56a550fec07f593caa1709cdac8290924a27906c4101bde9e38 \
  --previous-sha256 201f35a87dc5f4fdfa2a91aa62a033851464f003ccdd000b4218f9b4979d719f \
  --out "$OUT/full-two.json"
shasum -a 256 "$OUT/full-two.json"
```

The verified, mode-0600 full result has 330,091 bytes and SHA-256 `ea837d970adf5552ea2f8c92df7758afb0709495044f87795d8cb292374d8587`.

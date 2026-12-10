# Four nonblind assessments from December 10

M5 completed four September originals after the 76 versioned and 88 authored originals recorded in [the preceding ledger](https://github.com/CultureBotAI/EdgeMech/pull/560). Each has an own-case independent artifact, source-access and native-terminal pass. The independent final index separately records four coordinator-observed caller exits. The private ledger preserves each author's six categories and relation analysis.

| Original | Claim | Literature | Relation | Subject | Object | Fidelity |
|---:|---|---|---|---|---|---|
| 16,051,213, GTDB genome-to-species subclass | Contradicted as stated | Partial | Incorrect | Correct | Correct | Supported |
| 3,490,500, HD-17 Gram stain | Supported as stated | Supports | Correct | Correct | Correct | Supported |
| 4,842,406, enzyme assertion | Insufficient evidence | Unavailable | Incorrect | Correct | Incorrect | Supported |
| 16,841,188, LPSN name records | Supported as stated | Partial | Unresolved | Correct | Correct | Supported |

* **GTDB.** The raw assignment identifies the species of a genome. The author judged subclass semantics incorrect and recorded incomplete strict range evidence and the inapplicable project rule. The October encoding is a dated comparator. The assessor had attributed paper, assembly and table locators.
* **HD-17.** The reviewer directly read the retained primary PDF on pages 1 and 5 for the strain's Gram result. The relation judgment uses the project's phenotype convention. The separately checked strict Biolink signature failed both endpoints. Earlier shape original 3,490,490 remains separate.
* **Enzyme.** The negative assay well and the proposed EC mapping answer different questions. The author had no paper and found the mapping insufficient to establish the specific biological claim. The affirmative RO capability relation conflicts with the negative source predicate. The assessment also records the problematic object label/category.
* **LPSN.** The two records refer to the species under the supplied nomenclatural treatment. Generic endpoint conformance passes; the author leaves symmetric interchangeability unresolved. The assessor used attributed paper and catalogue observations. A later independent full-paper read is outside the assessor’s source boundary.

The GTDB, HD-17 and enzyme reviewers each used a completed same-case helper. The independent review records a difference between the displayed and observed child effort setting. The completed LPSN stream had no child dispatch. The earlier preparation-stage limitation remains recorded. Observable producer/source correspondence has its own scope in each fidelity judgment.

The private readbacks retain all 31 earlier sparse decision rows and add four disjoint originals. There are now **80 versioned and 92 authored** originals. One of each inventory's originals overlaps the 488 documented historical originals, for unions of **567 and 579**, respectively. These four have no historical or frozen-ten overlap. The append adds zero formal scientific, calibration and production admissions.

## Reproduction

Use the private verified evidence root `B`, the September release directory `RELEASE` and a fresh output directory `OUT`. Run the first manifest and check the persisted canary before running the second. The caller's previous digest and manifest digest refer to the adjacent links in the authenticated chain.

```bash
set -eu
umask 077
mkdir -m 700 "$OUT"
manifests=docs/reviews/nonblind-census-manifests-20261209
cli=scripts/adhoc/append_nonblind_assessments_20261209.py
python "$cli" --root "$B" --release "$RELEASE" \
  --manifest "$manifests/22-four-gtdb.json" \
  --previous-sha256 12587b17b21003c1abbdecb700c87e7e2ad204fd88f041bea2cf993731db7fd6 \
  --manifest-sha256 9950a0a9b6a1bafe03b893a6ded1e0023113f1443aab0dade12a9f559fd4d963 \
  --out "$OUT/canary.json"
(cd "$OUT" && echo '15d86436d3efb861d956777a42a65131de2daac48cd01456d5c912d5e2476698  canary.json' | shasum -a 256 -c -)
python "$cli" --root "$B" --release "$RELEASE" \
  --manifest "$manifests/23-four-hd17-enzyme-lpsn.json" \
  --previous-sha256 9950a0a9b6a1bafe03b893a6ded1e0023113f1443aab0dade12a9f559fd4d963 \
  --manifest-sha256 0dbc5db2694aa1a8ce9b26d9903a674c8232eaab52dd126afb193afa52b48307 \
  --out "$OUT/full.json"
(cd "$OUT" && echo '6a4e4aa9004fc0d273f37c5b07699bac2d74c0ed68518e0e97619ab257d071c6  full.json' | shasum -a 256 -c -)
```

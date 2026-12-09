# December 9 nonblind review coverage

The named December evidence contains six categorical judgments for **43 distinct eligible September 2026 release occurrences**. One also appears among the 488 historically assessed originals documented by the November 20 cutoff. This raises the lower bound for originals with individual assessment evidence of either kind to **530 of 16,044,752 eligible occurrences**. The historical assessment criteria varied. The verified count under the six December criteria is 43. Zero of those 43 occur in the ten identity-only records for calibration package 215-02. This census adds zero admitted scientific, calibration and production reviews. [Historical accounting](https://github.com/CultureBotAI/EdgeMech/pull/425) · [September population and eligibility rule](https://github.com/CultureBotAI/EdgeMech/pull/315)

| December assessment axis | Latest recorded decisions across 43 originals |
| --- | --- |
| Claim | 20 supported as stated, 21 contradicted as stated, 2 insufficient evidence |
| Literature | 18 support, 2 refute, 21 partial, 2 no match |
| Relation | 9 correct, 32 incorrect, 2 unresolved |
| Subject node | 35 correct, 8 incorrect |
| Object node | 39 correct, 3 incorrect, 1 unresolved |
| Fidelity to the generating source | 42 supported, 1 contradicted |

The original 58-file search included 44 files carrying 48 directly identified six-axis assessments. Removing repeated delivery copies, canaries and superseded versions gives 36 distinct originals. A detached set of six authored judgments matches a separately authenticated occurrence packet, bringing the count to 37. The other 13 files are six administrative notes, four historical projections, two verification receipts for decisions already counted and one bibliography-only assignment. Six additional named originals bring the count to 43. Five originals have at least one changed category across the retained versions. The private ledger records each change and links single-axis corrections to the original six-axis assessment. The native M5 preparation totals have their own provenance and can overlap these files. [Historical input verification](https://github.com/CultureBotAI/EdgeMech/pull/406) · [Example of a source-bound successor](https://github.com/CultureBotAI/EdgeMech/pull/474)

The check reads the 2,787,420,483-byte September edge file through EOF. For every selected original it recomputes the physical row digest and occurrence identity, verifies the eligibility bit, and intersects the original with the four dated historical sources and the identity-only calibration roster. All 43 are eligible. Each occurrence receives a single vote per axis. The count covers the named nonblind sources and supplies a lower bound for the release.

## Reproduce the private readback

The verifier reopens the pinned documents and resolves all 63 saved JSON pointers. One pointer identifies the root of a detached document. Two identify a single revised axis and bind the five inherited categories to the preceding packet. [Pointer verification finding](https://github.com/CultureBotAI/EdgeMech/issues/495)

Use the project Python environment with its pinned CLAW package. Set `B` to the retained private evidence root, `RELEASE` to the September 29 merged directory, and `OUT` to a fresh private result directory. Set `PLANTARUM` to the earlier [species-summary packet](https://github.com/CultureBotAI/EdgeMech/blob/b013c4d/docs/reviews/metatraits-plantarum-cell-shape-20261209.yaml) and `FILAMENT` to the [authored packet](https://github.com/CultureBotAI/EdgeMech/blob/260f501/docs/reviews/bacdive-133098-filament-arrangement-20261209.yaml) named in the original readback. The command verifies both packet hashes. Keep the ledger in the private evidence store.

```bash
set -eu
umask 077
mkdir -m 700 "$OUT"
check() {
  python scripts/adhoc/nonblind_six_axis_coverage_20261209.py \
    --root "$B" --release "$RELEASE" --plantarum-predecessor "$PLANTARUM" \
    --filament-packet "$FILAMENT" "$@"
}
check --canary --out "$OUT/canary.json"
(cd "$OUT" && echo '4a54967a1df518a57417d927e04d8b5648dcef29ed3c27bc60754e5bf17e5b6b  canary.json' | shasum -a 256 -c -)
jq -e '(.rows | length) == 1 and (.rows[0].category_changes | length) == 1' "$OUT/canary.json"
check --out "$OUT/full.json"
(cd "$OUT" && echo '8794f94b714a3b22d17679729cc201436be0cbdfd95d23c930efae77f7e23eb1  full.json' | shasum -a 256 -c -)
jq -e --slurpfile c "$OUT/canary.json" '(.rows | map(select(.ordinal == $c[0].rows[0].ordinal))) == $c[0].rows' "$OUT/full.json"
```

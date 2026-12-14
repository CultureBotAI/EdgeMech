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

## Two later assessments

Two separately verified assessments raise the named December six-axis count to **45**. The historical lower bound at the November 20, 05:26:45 UTC cutoff remains **488**. One original occurs in both populations, giving a lower bound of **532 distinct originals assessed under either set of criteria**. The first addition was authored on M1 for original 3,470,816. The second was authored on M5 for original 6,611,515 and independently accepted in native checkpoint 342. The earlier M5 writer readback recorded independent review as pending. The later checkpoint identifies that same assessment and readback by SHA-256 and records the independent pass. Both additions are eligible and disjoint from the original 43, the historical 488 and the ten calibration identities. This extension adds zero formal scientific, calibration and production admissions. [M1 source and individual assessment](https://github.com/CultureBotAI/EdgeMech/pull/491)

Both new assessments classify the claim as supported as stated, the literature as supportive, the relation as incorrect, both endpoint nodes as correct and source fidelity as supported. The successor stores each origin, original row identity, source digest and axis pointer. It reads the historical ledger above by its original hash and authorizes only these two additions.

Use the same `B` and `RELEASE` directories as above and choose a fresh `EXT` output directory. The canary exercises the M1 original. The two-case run also exercises the M5 native axis vocabulary, writer readback and independent acceptance.

```bash
set -eu
umask 077
mkdir -m 700 "$EXT"
extension() {
  python scripts/adhoc/extend_nonblind_six_axis_coverage_20261209.py \
    --root "$B" --release "$RELEASE" "$@"
}
extension --canary --out "$EXT/canary.json"
(cd "$EXT" && echo '3f4b1d3fc28168ca67d21edd2671bb17f578a8cd25c8839dc826fbfe8f1cf5d8  canary.json' | shasum -a 256 -c -)
jq -e '(.rows | length) == 1 and .rows[0].origin == "M1" and .summary.distinct_six_axis == 44' "$EXT/canary.json"
extension --out "$EXT/full.json"
(cd "$EXT" && echo '646bc407247c28963557950b4a2b0a297b400e3b656c71784f6c515e597af66d  full.json' | shasum -a 256 -c -)
jq -e --slurpfile c "$EXT/canary.json" '.rows[0] == $c[0].rows[0] and .rows[1].origin == "M5" and .summary.distinct_six_axis == 45 and .summary.union_with_historical_minimum == 532' "$EXT/full.json"
```

## Append further decisions

Two manifests extend the frozen 45-case ledger. M5 original 4,381,744 passed independent review at checkpoint 343. M1 original 3,470,810 passed independent review after its author corrected the units for two passage offsets. The original and corrected M1 files identify one occurrence. Only the accepted revision enters this count. The updated lower bound is **47 distinct eligible six-axis assessments**, including 24 supported claims, 21 contradicted claims and two with insufficient evidence. One original overlaps the historical 488, giving **534 distinct originals assessed under either set of criteria**. The ten calibration identities and formal admission counts receive zero additions. [M1 locator correction](https://github.com/CultureBotAI/EdgeMech/issues/504)

Use one new JSON manifest for each delivery. The [M5 example](../reviews/nonblind-census-manifests-20261209/01-native.json) pins an assessment, its native readback and the checkpoint that accepted the independent review. The [M1 example](../reviews/nonblind-census-manifests-20261209/02-independent-m1.json) includes the independently accepted assessment and its preserved, previously uncounted source predecessor. Supply the reviewed manifest hash and the hash of the last accepted manifest separately. For the first manifest, supply the frozen 45-case receipt as the previous hash. A future delivery can extend the chain in the same directory. Evidence paths are relative to the private evidence root. Manifests carry only identifiers, attribution and file references.

The case pointer resolves to an object with the original ordinal, occurrence ID, physical row digest, six authored axes and explicit zero credit fields. An M1 decision can be recorded as authored, or as independently accepted with proof. An M5 entry requires the native writer readback and an independent acceptance for the same original and saved bytes. When a source declares an origin, it must agree with the role. The M5 writer receipt must identify a recorded author or owner of the assessment. A structured acceptance may declare format `edgemech-independent-nonblind-acceptance/v1`, verdict `PASS`, the manifest role, an independent reviewer, ordinal, occurrence ID and assessment SHA-256. Its reviewer must be distinct from every declared source author and owner. The source must identify at least one. For a native assessment the acceptance must also bind the writer readback and independent review SHA-256. The reader also recognizes the two archived Markdown acceptance formats demonstrated here. [Attribution checks](https://github.com/CultureBotAI/EdgeMech/issues/505)

To revise a previously counted original, name its current decision digest in the manifest's `supersedes_sha256` and in the authored source's `supersedes_sha256` or `predecessor_sha256`. The ledger keeps both versions and counts only the latest categories for that original. A previously uncounted source predecessor can be checked through `source_predecessor` while leaving the ledger predecessor null. The reader replays the authenticated chain, verifies the entire release member and each affected physical row and eligibility bit, and recomputes overlaps with both dated populations.

```bash
set -eu
umask 077
mkdir -m 700 "$APPEND_OUT"
M=docs/reviews/nonblind-census-manifests-20261209
append_manifest() {
  python scripts/adhoc/append_nonblind_assessments_20261209.py \
    --root "$B" --release "$RELEASE" --manifest "$M/$1" \
    --manifest-sha256 "$2" --previous-sha256 "$3" --out "$APPEND_OUT/$4"
}
P=441c322a9f9c3b00f5421c31b9c726abb041bf116190854d2a86d54081d9f122
append_manifest 01-native.json "$P" 646bc407247c28963557950b4a2b0a297b400e3b656c71784f6c515e597af66d canary.json
(cd "$APPEND_OUT" && echo '58f5278094e324e53c15b151a56f6cd5253f2e1f18070ac60b4203e18850d5e0  canary.json' | shasum -a 256 -c -)
jq -e '(.rows | length) == 1 and .rows[0].ordinal == 4381744 and .summary.distinct_six_axis == 46' "$APPEND_OUT/canary.json"
append_manifest 02-independent-m1.json f05b2e54f457c20b610eb11f123d24014c44b413248f17221ed24a06e1258a7b "$P" full.json
(cd "$APPEND_OUT" && echo 'a62251ce3cd096452c9eeee2b38b6c0650acf759dbddd6e954b7391374aae551  full.json' | shasum -a 256 -c -)
jq -e --slurpfile c "$APPEND_OUT/canary.json" '(.rows | map(select(.ordinal == 4381744))) == $c[0].rows and .summary.distinct_six_axis == 47 and .summary.union_with_historical_minimum == 534' "$APPEND_OUT/full.json"
```

## Which relation results can be compared?

The 47-original ledger records **36 primary relation judgments of incorrect, nine correct and two unresolved**. Reviewers assessed different questions. The companion reader reopens the authored relation at its recorded file digest and JSON pointer. It applies the following interpretations to those specific versions. A new version with an unreviewed basis remains unknown. [Aggregation issue #508](https://github.com/CultureBotAI/EdgeMech/issues/508)

| Basis for the authored primary category | Correct | Incorrect | Unresolved |
|---|---:|---:|---:|
| Strict endpoint signature in the release model, including class-specific slot constraints | 0 | 14 | 0 |
| Endpoint signature together with the asserted substrate or assay context | 0 | 2 | 0 |
| Meaning of the asserted concept mapping or taxonomic relationship | 9 | 19 | 0 |
| Taxonomic class interpretation unresolved | 0 | 0 | 2 |
| Basis unspecified at the authored relation pointer | 0 | 1 | 0 |

Separately, **12** of these originals occur in the authenticated September BacDive shape-model audit. All 12 fail the strict domain and strict range and all 12 pass the project's taxon-to-phenotype convention. The other 35 lie outside that audit. The independent checker has a different population from the 14 primary judgments based on strict endpoint typing. A separate comparison original, 4,442,647, reports *correct* under the project convention. Original 4,381,744 reports *incorrect* under strict Biolink. They agree on both strict failures and on project acceptance. The comparison adds zero members to this 47-original snapshot. Formal admissions remain zero. [Version-bound model audit](https://github.com/CultureBotAI/EdgeMech/pull/378)

Use the private `B` above, the exact filament packet shipped in PR 408 and a new private output directory. The comparison file is optional and excluded from all counters. Supply the independently accepted ledger SHA when working on a successor.

```bash
set -eu
umask 077
mkdir -m 700 "$RELATION_OUT"
relation_basis() {
  python scripts/adhoc/nonblind_relation_basis_20261209.py \
    --root "$B" --ledger "$B/nonblind-assessment-coverage-20261209/append-full-505.json" \
    --ledger-sha256 a62251ce3cd096452c9eeee2b38b6c0650acf759dbddd6e954b7391374aae551 \
    --filament-packet "$FILAMENT" "$@"
}
relation_basis --ordinal 4381744 --out "$RELATION_OUT/canary.json"
(cd "$RELATION_OUT" && echo '5b4008b1cafc2207c1df993395d52b1b89d0ff700ced82966398c811e60f984f  canary.json' | shasum -a 256 -c -)
jq -e '.rows[0].reported_primary_basis == "strict_endpoint_signature" and .rows[0].project_result == "accepted_under_house_rule"' "$RELATION_OUT/canary.json"
relation_basis --comparison "$B/food-cell-shape-wave-20261209/native-five/case-4442647/parallel-six-axis/ASSESSMENT.json" --out "$RELATION_OUT/full.json"
(cd "$RELATION_OUT" && echo '5c836c2c5c3cf1f275213f889f4bb510a0fdac6ccb0507a2cab9fbe5b6e71b24  full.json' | shasum -a 256 -c -)
jq -e --slurpfile c "$RELATION_OUT/canary.json" '[.rows[] | select(.ordinal==4381744)] == $c[0].rows and (.rows|length)==47 and .separate_comparison.adds_to_census==false' "$RELATION_OUT/full.json"
```

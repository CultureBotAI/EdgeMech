# Original article leads for compilation-linked Gram records

Of 38 opposed-cohort BacDive originals whose own Gram observation cites the compilation, 13 have a single identity-qualified dataset row with the same Gram value: eight positive and five negative. Those rows identify 12 distinct original-article DOI keys. All 13 DOIs also occur in the respective BacDive record bibliography. The observation’s immediate reference remains the compilation. Article contents and scientific verdicts require individual review.

The other 25 originals remain unresolved. Six lack two independent compact collection witnesses or an admissible new spelling, six have a different taxonomic name, five have an unresolved shared collection spelling, three have competing source rows, two have no candidate, two have an unconfirmed strain designation and one has competing codes within a collection. Each private record includes the opposite released sign as a comparator, all candidate dataset rows within the matching rules, observed field references, and the original record’s typed DOI roles.

The [source inventory](https://github.com/CultureBotAI/EdgeMech/pull/611) selects the cohort. The two existing strain matchers retain their literal and compact collection rules. The lookup tests possible compact candidates before accepting a unique literal identity, requires agreement on the taxonomic name, and checks the signed dataset value independently. A uniquely identified dataset row with the opposite Gram value is recorded as a comparator match. A mismatch or an unresolved strain does not receive a same-sign paper lead. New scientific, calibration and production credits are zero.

Use the two accepted private source inventories, the original BacDive JSON and the previously verified Figshare v3 file 6994457. The common command reads the frozen inputs and writes a fresh private result. Reopen the single-original output before the full replay.

```sh
set -eu
set -- python scripts/adhoc/trace_compilation_gram_dois_20261210.py \
  --inventory "$INVENTORY" --inventory-canary "$INVENTORY_CANARY" \
  --raw "$BACDIVE_RAW" --dataset "$FIGSHARE_TABLE"
"$@" --output "$OUT/canary.json"
printf '%s  %s\n' 279355b2fa4542e64a21112d6df7cd86c40b79f43b5fe3b8f867424cf69cafd1 "$OUT/canary.json" | shasum -a 256 -c -
"$@" --verified-canary "$OUT/canary.json" --output "$OUT/full.json"
printf '%s  %s\n' 2516ff78c7d85ba141a1c26c671a680c9b3d1ee5554ccfadfc2bb22ef4858be5 "$OUT/full.json" | shasum -a 256 -c -
```

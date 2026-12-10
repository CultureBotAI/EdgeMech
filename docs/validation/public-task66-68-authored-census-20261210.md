# Ten public M5 review records bring verified authored coverage to 201

On December 10, 2026, two Task66–67 pilot records and eight Task68 records matched ten distinct eligible occurrences in the September release. Each had a historical assessment digest, a native completion time and an attributed outer exit of zero. All ten were absent from the preceding 191 authored originals, the 488 historical originals and the frozen ten. Authored coverage across hosts rises to **201**. The union with historical reviews rises to **688**. The September denominator is **16,044,752 eligible originals**. [Previous 191-original ledger](https://github.com/CultureBotAI/EdgeMech/pull/722)

The four returned public files carry different levels of evidence. Four Task68 originals have bounded artifact and process passes and targeted-page reading. The other six records preserve unknown artifact, process and reading status. The public files record unknown source status and unresolved strain scope for all ten. M1 used the historical digest and terminal information to count authorship. The standardized six-axis count stays at 155. The reconciliation added zero calibration or production admissions.

Four other Task67 LPSN publication edges have a separate completed-case report and verified M1 release identities. They are outside the two public cohorts counted here. The coordinator's own 22:20 UTC aggregate reported zero qualified calibration pairs and lacked a cumulative ordinary-review count.

## Reproduction

Use the private evidence root `B`, the September release directory `RELEASE`, the four returned public files in `SOURCE`, and a new private `OUT` directory. The routine reopens the release edge stream, checks its digest and uses the existing eligibility, history and frozen-cohort readers. It reads the fixed public input files without following any private artifact paths named in them.

```sh
mkdir -m 700 "$OUT"
reader=scripts/adhoc/reconcile_task66_68_public_census_20261210.py
python "$reader" --root "$B" --release "$RELEASE" --source-dir "$SOURCE" --out "$OUT/pilot.json"
shasum -a 256 "$OUT/pilot.json"
python "$reader" --root "$B" --release "$RELEASE" --source-dir "$SOURCE" --verified-pilot "$OUT/pilot.json" --out "$OUT/ten.json"
shasum -a 256 "$OUT/ten.json"
```

The pilot for 295154 has SHA-256 `b61c6b51d262e0d8c3c7e2c137204e7d8855bf62891414d8c52ecc21f0413697`. The ten-original result has SHA-256 `26780d907a50a9c691a1745c10b60cb8ab5005a5c91fc71c4ec7241e92bab24d`. It contains ten added rows and identifies both the prior ledger and the complete 191-original index by digest.

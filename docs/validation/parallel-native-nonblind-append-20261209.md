# Parallel native assessment of original 4,442,647

The third append manifest adds one eligible September release occurrence to the 47 independently reconciled in the preceding ledger. There are now **48 distinct originals with six-axis nonblind assessments** and **at least 535 distinct originals** with a six-axis or dated historical assessment. One of the 48 overlaps the 488 dated historical originals. None overlaps the ten frozen calibration originals. The eligible population is 16,044,752. This append adds zero formal scientific, calibration or production credit.

The native owner accepted a one-case assignment, saved the assessment and reopened its files. A separate reviewer then checked the final native output and passed its one-case six-axis scope. The manifest authenticates both roles and the final five files. This append uses the independent final review. A separate coordinator disposition may be cited on its own authority. The original documents retain their own field names and roles.

The BacDive field for strain 313 points to the primary article through raw reference 44073 (PMID 29058648). Its indexed abstract supports the case at the stated strain scope. The retained evidence covers the abstract. The same BacDive record has two other reference-field DOI entries and a versioned record DOI. Only the first article is bound to the morphology field in this assessment. [Field-cited primary article](https://doi.org/10.1099/ijsem.0.002429)

The author assessed the claim as `SUPPORTED_AS_STATED`, literature as `SUPPORTS`, both endpoint nodes as `CORRECT` and source fidelity as `SUPPORTED`. The authored relation category is `CORRECT` under the project's class-level convention. For this same occurrence, Biolink 4.4.2 strict domain and range both fail. The reader checks the exact row of the frozen model audit and retains both outcomes. The ledger's relation counts describe the authors' categories across their respective assessment conventions.

Use the private evidence root and September release directory specified in the [nonblind ledger instructions](named-nonblind-six-axis-coverage-20261209.md). The source packet and ledger remain private. A reader with the retained sources can reproduce the append with the existing CLI.

```sh
python scripts/adhoc/append_nonblind_assessments_20261209.py \
  --root "$B" --release "$RELEASE" \
  --manifest docs/reviews/nonblind-census-manifests-20261209/03-native-parallel.json \
  --manifest-sha256 3039f15c237c77204c4c7df10fd98b96dad4dcbc861c9a0d5ffd3e5f007e0327 \
  --previous-sha256 f05b2e54f457c20b610eb11f123d24014c44b413248f17221ed24a06e1258a7b \
  --out "$APPEND_OUT/append-parallel-4442647-v1.json"
```

The reopened 8,596-byte ledger has SHA-256 `f0ded302a1b002ccfdb0648984ee5e2972ee76706bc7d7ec70a9725e78ce7682` and mode 0600. All prior appended row objects are unchanged. The added physical row hashes to `9fec0ff7b098f22d46f56b90f0ef7193a1d7992c9dadef56cc84a4b50031e323`.

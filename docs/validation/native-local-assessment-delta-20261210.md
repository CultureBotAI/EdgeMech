# Verify a native assessment on its original host

The operator checks the original registered files in place, including the independent final, and writes one mode-0600 receipt to a separate mode-0700 directory. Its fields are restricted to the original identifier, row and source digests, six existing category values, a terminal timestamp, finite scope and status codes, and a file count. The command prints only an aggregate count and the receipt digest.

The first supported original already appears in the M1 cumulative census of 142 versioned and 154 authored originals. Running the same verification on its native host checks the implementation without adding another original. The command checks its 22 original sources, the pinned September occurrence identity and the independent terminal. A separate count requires identity comparison against the relevant census. No formal admissions are awarded. [Existing cumulative census](https://github.com/CultureBotAI/EdgeMech/pull/648)

```sh
set -eu
umask 077
mkdir -m 700 "$PRIVATE_OUTPUT"
python scripts/adhoc/verify_native_local_assessment_delta_20261210.py \
  --campaign-root "$ORIGINAL_CAMPAIGN" --ordinal 5924097 --out "$PRIVATE_OUTPUT/pilot.json"
shasum -a 256 "$PRIVATE_OUTPUT/pilot.json"
```

The first M5 execution used a separate private checkout containing 22 public source and test files. Fifteen offline smoke tests passed there. The normal command verified 22 original files in place and reopened a 1,329-byte mode-0600 metadata receipt with SHA-256 `d3e6ba91ca21a3bc98a55b6912de6823567c96d6581967f5d0dde621cd9f3ebe`. The M1 comparison receipt for this already-enrolled original has identical bytes.

## Compare the native result with the M1 census

The comparison runs where the full September release, eligibility bitmap, historical 488, frozen ten and the 154 M1-authored identities are available. It checks the signed row and original ID against physical release bytes and rejects duplicate IDs across the supplied receipts. The M1 private census stays at its verified cutoff. Distinct native-only originals have their own count and retained receipt digest.

```sh
python scripts/adhoc/compare_native_local_assessment_delta_20261210.py \
  --root "$M1_EVIDENCE" --release "$SEPTEMBER_RELEASE" \
  --receipt "$PERMITTED_RECEIPT" d3e6ba91ca21a3bc98a55b6912de6823567c96d6581967f5d0dde621cd9f3ebe \
  --out "$PRIVATE_COMPARISONS/pilot.json"
```

The real pilot matched its M1 original and added zero to the cross-host count. All 154 assessed originals and the historical union of 641 were preserved. Comparison SHA-256 `cfd84182131960afad16a9fb48e9a7b9d43d98fd75de5d901beb8636ddfe50f9`.

## First two new native originals

The first accepted Task51 receipt preserves the independent reading HOLD and unknown extent. The second preserves limited targeted-page evidence and the individual observer's unknown outer exit. A later common index records successful outer exits. Neither receipt assigns strain-specific direct evidence to a collective result. Both inputs were checked in place on M5, with 16 physical files per original. The first receipt was reopened byte-for-byte before the second ran.

The M1 comparison uses these two approved metadata receipts, the complete M1 identity roster and the September release. Both original rows are eligible and distinct from the M1 roster, historical 488 and frozen ten. M1 holds 142 versioned and 154 authored originals. These two M5-only additions give 156 authored across hosts and 643 with historical assessments. All three formal credit counters are zero. The comparison receipt SHA-256 is `72a9f28f7b26fcb0d45e3045accf96ea1ffba458c1b4d73b7554427665dd6e3d`.

For an original whose native result has yet to reach this format, `check_pending_native_original_ids_20261210.py` checks physical September identity, bitmap eligibility and overlap with the preceding M1 and M5 records. Pass `--root`, `--release`, `--comparison`, `--comparison-sha256`, one or more `--ordinal` arguments, and a private `--out`. Its assessment increment is always zero. In the real three-original Task52 identity check, all three were eligible and new to the 156, historical 488 and frozen ten. The single-original and three-original identity receipts had SHA-256 `60d3d7add46c99341f337f531e4a524877607bd3638df25bb71bca246ff1aea2` and `f2a9eb64ca47582af9376b2821828f5cf28688b1695905597d9b8e580985ef3c`.

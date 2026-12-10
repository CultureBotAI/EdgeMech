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

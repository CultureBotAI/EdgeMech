# Five public Task65 assessment records bring ordinary authored coverage to 191

On December 10, 2026, five ordinary assessments matched five distinct and eligible September originals. All were outside the previous 186 authored originals, the 488 dated historical reviews and the frozen ten. The combined authored and historical count rises from 673 to 678. The count with verified six-axis versions stays at 155. This reconciliation awards zero new formal scientific, calibration or production credits. [186-original cutoff](https://github.com/CultureBotAI/EdgeMech/pull/708)

The scoped public projection and its independent readback agree on the five original assessor file digests, five native final digests and five independent final digests. They record artifact PASS and an observed outer exit of zero for each case. Four process dispositions are PASS and one is UNKNOWN. The recorded evidence extent is targeted pages for three, metadata for one, and unknown for one. The per-original qualifications retain the unresolved dispatch wrapper, metadata-only read, two distinct omissions and the five-render report. All five source dispositions are UNKNOWN and their strain scopes are UNRESOLVED.

The physical comparison uses the frozen September original number to reconstruct its occurrence ID and raw row digest, verify its eligibility and check previous memberships. The public evidence identifies the originals and their historical writer-file hashes. This recheck opened the two public files and the original graph rows. It reopened zero private assessor files. The nineteen prior comparison rows survive unchanged. [Projection reader](../../scripts/adhoc/verified_public_task65_census_20261210.py) · [Physical comparison](../../scripts/adhoc/extend_public_assessment_census_20261210.py)

## Reproduction

Use the accepted evidence root `B`, September release `RELEASE`, and private `SOURCE` directory with the five-original public pair and previous comparison.

```sh
set -eu
umask 077
mkdir -m 700 "$OUT"
reader=scripts/adhoc/extend_public_assessment_census_20261210.py
python "$reader" --root "$B" --release "$RELEASE" --source-dir "$SOURCE" --ordinal 3278882 --out "$OUT/pilot.json"
(cd "$OUT" && echo '77f2b4c5036d58d7e136a2a5f27f34af97cb0f59ff8d3f790e1983479902712b  pilot.json' | shasum -a 256 -c -)
python "$reader" --root "$B" --release "$RELEASE" --source-dir "$SOURCE" --out "$OUT/five.json"
(cd "$OUT" && echo '6bd35c5464533a9476bb0da8bc68a1d3c597133c962096c5b153b7b88a3988d7  five.json' | shasum -a 256 -c -)
```

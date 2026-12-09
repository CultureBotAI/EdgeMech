# Historical accounting of the single legacy deferral

The deferred row in the 1,000-occurrence storage ledger contributes **zero** to prior eligible scientific or individual-assessment coverage. It is original release ordinal 1. Its selected-scope bit excludes it under the exact ontology-tuple rule. The producer also selected the first row automatically to exercise the accounting pipeline. [Historical accounting issue](https://github.com/CultureBotAI/EdgeMech/issues/224) · [Original migration record](storage-source-parity-20261107.md)

The M1 source checkout retained the 806,912-byte SQLite database, the original decision JSON and the run receipt. The database's SHA-256 is `85d0f98093a595308f9246cc9c517dbaf5ef26086d65650f0cff025609498ade`. The original producer selects the first exported row and constructs an active, deferred, withheld routing decision with conflict state `not_assessed`. The bundle contains zero claims, observations and reviews. The other 999 rows are unprocessed. [Pinned CLAW producer](https://github.com/CultureBotAI/culturebotai-claw/blob/516baf8ad406490834349f52565a3d9d4ac5bcc0/scripts/adhoc/run_edge_ledger_canary.py#L204-L228)

The database has no decision-time field. The exact database digest appears in the migration manifest committed **November 7 at 22:56:20 UTC**, before the proposed November 20 cutoff at 05:26:45 UTC. Hashes connect the original decision bytes, canonical SQLite bundle and exported Parquet history row. The occurrence ID and row digest also match the original merged census. [Frozen manifest](https://github.com/CultureBotAI/EdgeMech/blob/872492f6e959758dd3cbe79daf3035403a70e112/docs/validation/storage-source-parity-20261107/layout-2-manifest.json)

A separate entry in the November 9 individual index records the same occurrence as reviewed and withheld in `wave4_cohort_anchor`. The ten-case quote pilot contains no such ID. The selected scope excludes ordinal 1 from both eligible historical counts. The proposed discovery lower bound remains 475. This check settles the legacy storage class only, and the formal reviewed and unreviewed queue counts remain with the accounting owner.

## Reproduce the private receipt

The verifier reads pinned files and commits, queries decision and identity columns and checks the scope bit. It writes one private no-clobber JSON receipt. No source-row text is exported. The saved receipt SHA-256 is `6f6d020dc72c63f799cd0cf4e0d77447d45236428bbae3f0e30defc3bc9ea01b`. [Verifier](../../scripts/adhoc/verify_legacy_deferred_20261209.py)

```sh
python scripts/adhoc/verify_legacy_deferred_20261209.py \
  --source "$CLAW/workspace/reports/edge-curation-20261103/snapshot-canary-review-fixes" \
  --claw "$CLAW" --edgemech "$EDGEMECH" --export "$TWO_BUCKET_MIGRATION_GENERATION" \
  --census "$EDGEMECH/workspace/validation-20261107/full-native-overlap-expanded" \
  --scope "$PRIVATE_AUDIT/selected-review-scope-v1" \
  --prior-index "$EDGEMECH/workspace/full-snapshot-review-ledger-20261109/individual-decision-index-593.json" \
  --quote "$PRIVATE_AUDIT/historical-quote-release-full.json" \
  --out "$PRIVATE_AUDIT/legacy-deferred-cutoff-224.json"
```

# Historical assessment declarations for issue 224

Seven saved declarations contained eleven supplemental occurrence IDs. Eight came from test fixtures and three revised cases in the ten-case pilot. These eleven supply **zero additional eligible historical occurrences**. The previously identified 475 eligible occurrences remain a discovery lower bound under the proposed cutoff of November 20, 2026 at 05:26:45 UTC. The 475 count comprises 468 individually attributed withholding records and ten pilot cases, with three in common. This audit adds zero scientific reviews.

| Check | One-case canary | Full supplemental set |
| --- | ---: | ---: |
| Declarations dispositioned | 1 | 11 |
| Fixture declarations | 0 | 8 |
| Previously counted revisions matched to exact release rows | 1 | 3 |
| Matched revisions inside selected review scope | 1 | 3 |

The canary saved and reopened one revision. Each matched revision agreed with the frozen pilot readback on occurrence identity, original row ordinal, and row digest. The cutoff check used the committer timestamp of the exact revision source. The eligibility check used the selected bitmap for the same release manifest and edge member. The full run verified eight distinct fixture producers against the saved source digests. Fixture provenance applies to the declarations examined. It cannot determine whether another author independently assessed the same occurrence. [Canary receipt](canary.json) · [Full receipt](full.json)

The earlier inventory referenced all 20,509 content hashes in its recorded inputs. A second search brought the reference set to 22,865 hashes. That search covered named roots and selected text types up to 16 MiB, including ignored and hidden files. It excluded Git, cache and credential areas, symlink targets, and compressed archive contents. These bounds matter when deciding which historical sources remain to be checked.

Two more historical source classes add zero eligible assessed occurrences. In the November 26 structural inventory, 99 of 100 saved document variants declared a time at or before the proposed cutoff. The sole undated variant contained a partial test assessment whose placeholder target was `original`. Replaying the archived producer test reproduced the saved input and its linked packet byte for byte. The fixture declared no release occurrence ID. Its assessment time remains unknown. [Original inventory](https://github.com/CultureBotAI/EdgeMech/blob/d8ae6a6d14e26791544e6a3a15dd4d72d5cacab2/scripts/adhoc/provenance/restart-discovery-accounting-20261126/all-json-summary.json) · [Archived producer test](https://github.com/CultureBotAI/EdgeMech/blob/d75359fb80020d6e634932ddd4e6f4d32f387822/tests/test_m5_round02_archived_adjudicator.py#L41)

The 1,000-row legacy ledger contained one deferred row and 999 unprocessed rows. The producer automatically deferred release ordinal 1 for a storage check. That occurrence is outside the selected scope, and the decision bundle contained zero reviews. The exact database digest was attested before the cutoff. The stored decision has no timestamp. [Legacy source audit](https://github.com/CultureBotAI/EdgeMech/pull/331) · [Aggregate evidence for both classes](resolved-source-classes.json)

The 475-occurrence discovery lower bound still applies. These checks leave archive completeness, the formal cutoff and the reviewed and unreviewed queue totals open. [Historical accounting issue](https://github.com/CultureBotAI/EdgeMech/issues/224)

To reproduce the aggregate receipts, supply the seven private declarations and their union, the historical ledger, the pilot release readback and the selected scope index to the audit helper. Its help lists the input arguments. Run the canary first and reopen its output, then run the full check to a fresh destination. Inputs are hash-pinned. The default output contains only artifact-level hashes and counts. [Audit helper](../../../scripts/adhoc/audit_supplemental_declarations_20261209.py)

The legacy-storage summary has SHA-256 `428995b3f519063565ee376002f20f56f75aa6d805ce620625a6cf743beefe42`. The bounded search summary has SHA-256 `35abb5af1be39943f398278da4456e9bf5161d48ee110896291c821c6ead4848`. Both are preserved in the [historical accounting commit](https://github.com/CultureBotAI/EdgeMech/tree/d8ae6a6d14e26791544e6a3a15dd4d72d5cacab2).

To reproduce the two newly resolved classes, run the command below with an EdgeMech checkout whose Git object store includes the archived producer and the November 26 inventory commit. The private saved directory supplies the original summary, documents, locators, input and packet JSON files. The separately verified legacy receipt comes from #331. The verifier exports the historical producer, its package, configuration and test directly from commit `d75359fb80020d6e634932ddd4e6f4d32f387822`, runs one pytest case in that isolated tree, compares both files and saves an aggregate. Its SHA-256 is `dca07de16ea8d4307fe9f9bee9a095729e5a7f32def43ebfa428bf2d5be8bae8`.

```sh
python scripts/adhoc/verify_historical_fixture_20261209.py \
  --checkout "$ARCHIVED_CHECKOUT" --saved "$SAVED" --legacy "$LEGACY_RECEIPT" --out "$OUTPUT"
cmp "$OUTPUT" docs/validation/historical-supplement-20261209/resolved-source-classes.json
```

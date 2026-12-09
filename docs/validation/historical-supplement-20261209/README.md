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

One legacy database still needs a disposition. Three historical storage receipts agree on 1,000 occurrence records, comprising one deferred and 999 unprocessed. The retained summaries do not identify the deferred occurrence or establish the time and meaning of its decision. Recovering the pinned database or equivalent hash-bound history would allow the accounting owner to test that row against the cutoff, individual-decision rule and eligible release. Formal reviewed and unreviewed queue counts remain open under issue 224. [Historical accounting issue](https://github.com/CultureBotAI/EdgeMech/issues/224)

To reproduce the aggregate receipts, supply the seven private declarations and their union, the historical ledger, the pilot release readback and the selected scope index to the audit helper. Its help lists the input arguments. Run the canary first and reopen its output, then run the full check to a fresh destination. Inputs are hash-pinned. The default output contains only artifact-level hashes and counts. [Audit helper](../../../scripts/adhoc/audit_supplemental_declarations_20261209.py)

The legacy-storage summary has SHA-256 `428995b3f519063565ee376002f20f56f75aa6d805ce620625a6cf743beefe42`. The bounded search summary has SHA-256 `35abb5af1be39943f398278da4456e9bf5161d48ee110896291c821c6ead4848`. Both are preserved in the [historical accounting commit](https://github.com/CultureBotAI/EdgeMech/tree/d8ae6a6d14e26791544e6a3a15dd4d72d5cacab2).

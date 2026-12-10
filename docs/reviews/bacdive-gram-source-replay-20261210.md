# BacDive Gram-stain source references in a 50-subject producer replay

The candidate producer retained all 100 signed assertions for the 50 subjects in the frozen September opposition cohort. Each of the 106 raw Gram-stain observations had one record-local reference binding. All 106 keys appeared on their own signed edge. The field-owned publication DOI was present for 24 negative and 23 positive assertions. The other 53 assertions retained their source pointers and their strain-page provenance. All 47 DOI-bearing observations passed the same-sign check. No DOI or reference pointer appeared only as an unsupported assignment to the opposite sign.

The default and candidate each finalized 8,371 edges and 1,250 nodes. Both node files were byte-identical. The 8,271 other edges matched as multisets on every pre-existing column, with zero nonempty Gram reference cells outside the selected assertions. There were no unmatched signed rows, ambiguous source keys or skipped shapes in this cohort. This is a comparison of two producer revisions on complete raw records. The frozen releases and the scientific review ledger are unchanged.

| Private receipt | SHA-256 |
| --- | --- |
| One-record producer comparison | `3c5d16592b179bfa0c519089c97c40548ac0051c2739b763e8abacf09ebffe03` |
| 50-record producer comparison | `015c723fab43d2a91b58b40b907ef9c2342296844e6bcd878291a74a59b10730` |
| One-record observation check | `bb603cff0eec3fcdfa077b3bfd3cfb73364d7ed6a1815b9f26fe6fd6b062b238` |
| 106-observation check | `56c87a97f3053951cacd7904b511b88d919e75cc47f19585e3e17432b7307939` |

The replay helper takes the private source roster from [EdgeMech 611](https://github.com/CultureBotAI/EdgeMech/pull/611), the frozen raw download, the compatible local KG environment, and checkouts at the two revisions pinned in the helper. Both KG checkouts need the same retained offline authorities in their standard locations. Give each phase a fresh output directory on the same volume as the auxiliary raw files. The helper reads the complete source through its checksum and invokes the normal BacDive transform separately in each checkout. Run `replay_opposed_gram_sources_20261210.py --phase canary` first, then pass the saved result via `--verified-canary` for `--phase full`. The second helper, `check_opposed_gram_observations_20261210.py`, takes the corresponding source and native receipt for each phase. It reopens the accepted pilot before the full field-by-field readback. Both helpers list all required paths under `--help`.

The producer change and its synthetic source-ownership controls are in [KG-Microbe 2166](https://github.com/Knowledge-Graph-Hub/kg-microbe/pull/2166).

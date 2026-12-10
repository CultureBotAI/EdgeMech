# Original reference numbers in BacDive compilation citations

The retained BacDive download identifies an earlier numbered reference for all 11,154 September release occurrences in the three [compilation citation cohorts](https://github.com/CultureBotAI/EdgeMech/pull/775). A reviewer can resolve that number to a DOI on the same strain record for **106 originals**. For **32 additional originals** the number identifies a reference item only on another raw record. The DOI also appears in the subject strain’s own bibliography in all 32 cases.

| September occurrence family | Compiler-citing originals | DOI on the same record’s target item | DOI on another record’s target only | No DOI on any matching target |
| --- | ---: | ---: | ---: | ---: |
| Cell shape | 3,702 | 35 | 12 | 3,655 |
| Gram stain | 3,851 | 34 | 10 | 3,807 |
| Motility | 3,601 | 37 | 10 | 3,554 |
| **Total** | **11,154** | **106** | **32** | **11,016** |

The 11,182 raw field pointers lead to 3,527 distinct earlier reference numbers. An exhaustive scan of the retained strain array found a reference entry for 37 of those numbers. Each of the 37 has one distinct DOI and corresponding PubMed metadata on the numbered item. Eighteen originals have more than one target number. The cell-shape count reproduces the earlier same-record result. [Earlier shape comparison](https://github.com/CultureBotAI/EdgeMech/pull/369)

At the strict strain-and-trait matching level in the compiled Figshare dataset, the original article agrees with the same-record DOI for 39 originals and with the other-record candidate for eight. For the other 67 same-record findings and 24 other-record candidates, the prior dataset join had no strict article match. These numbers establish source provenance at different depths. Whether an article describes the graph’s subject and supports its particular assertion requires a paper read.

The private output maps each physical release identity to its raw morphology field, the field’s own reference selector, the numbered compiler entry and the literal earlier-reference selector. It retains all observed same-number target items and their record indices. Other records may supply a candidate for a number missing from the subject’s own list.

The September transform’s protected input snapshots identify this exact 784,112,058-byte raw file before and after execution. The archived command, runtime module and merge admission bind the completed BacDive producer to the release. The historical replay measured the sidecar hashes separately and leaves operating-system file-open events unverified. The file-level receipt is `e4b17c1e363b905b83cfd3109418daa9808cd2507dee5fef48d5c2361c252cff`. [Build-input verification](https://github.com/CultureBotAI/EdgeMech/pull/406) · [Review finding](https://github.com/CultureBotAI/EdgeMech/issues/795)

## Reproduction

Use `scripts/adhoc/trace_compilation_source_references_20261210.py` with `--cohort` pointing to the frozen #775 full report, `--raw` to the pinned BacDive strain array and a fresh private `--out` file. First use `--pilot`. The reopened original 3,221,149 resolves target 28725 on its own record to DOI 10.1099/ijs.0.65593-0 and PMID 18450711. Then use `--verified-pilot PATH` to compare that complete stored result before writing the full report. Both passes verify the complete raw-file digest.

| Input or output | SHA-256 |
| --- | --- |
| Frozen occurrence cohort | `a9b9992539b24a9d65004dc7ea683941ebf3e8cccf6e04f1a0a17dc1533858b5` |
| Retained raw BacDive array | `57344e55e5683d168b735b6f186fd239d5637820d0c1559a210945bca883cea2` |
| One-original pilot | `10595e7fc367036198c9518e81b68423c2acc9a2f04ebdc2c27d15ed8135be34` |
| 11,154-original report | `d8fb886ef38fe9f856f3025ea5e1d8a79d4d356541a7fb01e8d143738c2f4823` |

This comparison adds zero individual scientific assessments, calibration credits or production admissions.

# BacDive bibliography for ten missing MicrobeDecoder identifiers

All ten native CSV cells contain the literal `NA`. Independent strain and collection identifiers recover a BacDive bibliography owner for eight original September release occurrences. Two remain unresolved. The source decisions, per-occurrence witnesses and bibliography retain their distinct owners. [Source identity review #468](https://github.com/CultureBotAI/EdgeMech/pull/468)

| Original occurrence accounting | Before | After |
| --- | ---: | ---: |
| Assembly occurrences with a typed reference or bibliography DOI | 14,236 | 14,244 |
| Assembly assignment ledger including the K24 hold | 14,237 | 14,245 |
| Distinct assembly decisions including all holds | 14,238 | 14,248 |
| Held decisions across these ledgers | 2 | 4 |
| Distinct raw records assigned on qualifying routes | 14,231 | 14,239 |
| Distinct normalized typed reference/bibliography DOI keys | 34,547 | 34,550 |
| Recognized StrainInfo dataset keys included above | 10,035 | 10,036 |
| Eligible occurrences with an examined graph or raw citation route | 4,571,847 | 4,571,855 |

The denominator is 16,044,752 eligible occurrences. The remaining 11,472,897 lack a qualifying route in these inventories. The two new holds are 7,689,385 and 8,111,288. The inputs and counting method for the earlier routes are recorded in [#465](https://github.com/CultureBotAI/EdgeMech/pull/465).

The eight new raw records contain 11 reference DOI mentions, three bibliography DOI mentions and eight record-version DOI mentions. The first two groups contain seven distinct keys. Seven records each cite only the LPSN database article in those fields. The eighth has seven typed reference or bibliography keys. The output retains the source pointer for each mention and distinguishes recognized dataset identifiers. These are strain-record citation leads. Establishing support for an individual edge requires inspecting a matched passage. Scientific, calibration and production credits are zero.

Run `scripts/adhoc/assign_missing_native_strain_citations_20261209.py --help` for the required inputs. Supply the frozen #468 lookup and residual inventory, #465 external overlay, designation and deposit overlays, supplement, v4 base and readback, original BacDive JSON, source census, selected scope, DOI catalogue and its readback. Use `--phase canary --out PATH` for occurrence 7,800,592. Reopen that private receipt before repeating with the same input paths and `--phase full --out NEW_PATH`. The lookup SHA-256 is `fe5fe2056f63ee70f1923a97cdf3db59c1ba163229883dc2dff4d252fedbe577`. The canary receipt SHA-256 is `e24f9465d90ac8bdb5ef5d042246056e56093e87f68ff3b61178c251fbd2c773`. The full receipt SHA-256 is `3c08e47e0fe03e758449f3ebb2ac372d10b7a786c6cfe513e44bb9da86e7a52e`. The complete canary occurrence and source record match their counterparts in the full result.

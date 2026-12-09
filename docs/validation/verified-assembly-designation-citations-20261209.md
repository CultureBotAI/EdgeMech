# BacDive bibliography ownership for 52 September assembly occurrences

The new strain-designation decisions give 52 additional eligible occurrences a route to BacDive references. The distinct union with the previously verified routes is **4,571,845 of 16,044,752**, leaving 11,472,907 without one of those routes. These are counts of original release occurrences. Each bibliography belongs to the native strain record. A paper-level assessment still requires a passage applicable to the strain and claim. [Previous union](https://github.com/CultureBotAI/EdgeMech/pull/456) · [Individual strain decisions](https://github.com/CultureBotAI/EdgeMech/pull/457)

| Measurement | Previous | With the 52 assignments |
| --- | ---: | ---: |
| Original assembly occurrences in the v4 and subsequent assignment ledgers, including the existing K24 hold | 14,183 | 14,235 |
| Distinct original assembly occurrences across those ledgers and the newly documented designation hold | 14,183 | 14,236 |
| Qualifying assembly occurrences | 14,182 | 14,234 |
| Distinct BacDive citation owners | 14,177 | 14,229 |
| Distinct normalized DOI keys from reference or bibliography fields | 34,490 | 34,545 |
| Recognized StrainInfo dataset DOI keys in that total | 10,018 | 10,034 |

Of the 53 strain-designation decisions, 52 have a unique combined designation and deposit match in the raw BacDive records plus the native GSS type evidence. In 14 of those 52, the released GSS taxon lacks the same type combination. Each saved assignment exposes that distinction. The source withheld the record at ordinal 7,801,801. Together with K24, this accounts for the two held occurrences among 14,236. The broader 185-case source screen has its own denominator. [Source screen](https://github.com/CultureBotAI/EdgeMech/pull/454) · [K24](https://github.com/CultureBotAI/EdgeMech/pull/442) · [Denominator and type distinction](https://github.com/CultureBotAI/EdgeMech/issues/459)

The 52 records retain 80 bibliography DOI mentions, 93 reference DOI mentions and 52 BacDive record-version DOI mentions, with their original roles, literals, JSON pointers and spans. The first two categories contain 91 distinct normalized keys. Of those, 55 are new to the cumulative assembly key set. Scientific, calibration and production credit are zero.

## Reproduction

Use the frozen census, eligibility bitmap and DOI catalogue from the previous union. The two prior overlays and the v4 ledger are independently authenticated and counted again. The private output contains source pointers and original occurrence IDs. Run the single case first and reopen it before using `--phase full` with a separate output.

```sh
PYTHONPATH=src "$EDGE_PYTHON" scripts/adhoc/assign_verified_assembly_designation_citations_20261209.py \
  --phase canary --out "$OUT/canary-v2.json" \
  --decisions "$DESIGNATION_SOURCE/full-v2.json" --residual "$SOURCE_INVENTORY/full-v2.json" \
  --deposit-overlay "$DEPOSIT_OVERLAY/full.json" --supplement "$EARLIER_TWO/citation-full-v3.json" \
  --base "$V4/full-v4.json.gz" --base-readback "$V4/full-readback-v4.json" \
  --census "$CENSUS" --scope "$SCOPE" --catalog "$CATALOG" --verifier-receipt "$CATALOG_READBACK"
```

Ordinal 8,127,022 was reopened in the canary and matched the later full assignment and complete raw citation record. Canary SHA-256 `c3ba3237ae99009c98b75ef788268d4c1f42e738b27ae9531a3922f8cf599917`. Full SHA-256 `301f0576727234715c7e22dd0c58047e1cbfa701e4d362e2e078625ae6ea3ca2`.

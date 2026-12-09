# Two assembly citation assignments supported by published deposit equivalence

The exact release occurrences 7,779,195 and 7,961,832 have independently verified routes to two original BacDive strain records. Adding them to the earlier ledger gives **4,571,847 of 16,044,752** eligible occurrences a known citation route. There are 11,472,905 eligible occurrences outside this union. The two additions are disjoint from the preceding v4, two-case, 120-case and 52-case assignments. All three current scientific, calibration and production credit counters remain zero. [Preceding ledger](https://github.com/CultureBotAI/EdgeMech/pull/460)

| Release ordinal | Versioned assembly | Published link between its assembly deposit and BacDive’s deposit | Evidence |
| ---: | --- | --- | --- |
| 7,779,195 | GCF_014636315.1 | C3, CGMCC 1.10998 and NBRC 108789 designate the same type strain. The NBRC catalogue also lists DSM 102222, the other collection number retained by BacDive 131260. | [Original type description](https://doi.org/10.1099/ijs.0.043927-0) · [NBRC](https://www.nite.go.jp/nbrc/catalogue/NBRCCatalogueDetailServlet?CAT=00108789&ID=NBRC) · [Case proof](https://github.com/CultureBotAI/EdgeMech/pull/463) |
| 7,961,832 | GCF_014284275.1 | The type description links KYPY9, BCRC 81009, LMG 29730 and KCTC 52442. The separate validation-list article confirms the current taxonomic combination and repeats the two selected deposits in table IT1. | [Original type description](https://doi.org/10.1099/ijsem.0.002422) · [Validation list](https://doi.org/10.1099/ijsem.0.006989) · [NCBI assembly](https://www.ncbi.nlm.nih.gov/datasets/genome/GCF_014284275.1/) |

The two raw records contain two bibliography, five reference and two database-record DOI mentions. Their bibliography and reference fields contain five distinct normalized DOI keys. Two keys are new to the cumulative assembly ledger, including one recognized StrainInfo dataset key. The validation-list DOI was independently acquired and contributes zero keys to the BacDive-derived union.

| Cumulative assembly accounting | Before | After |
| --- | ---: | ---: |
| Assignment ledger including the K24 hold | 14,235 | 14,237 |
| Distinct occurrences including the separate designation hold | 14,236 | 14,238 |
| Qualifying occurrences | 14,234 | 14,236 |
| Distinct assigned BacDive records | 14,229 | 14,231 |
| Distinct normalized keys from bibliography or reference fields | 34,545 | 34,547 |
| Recognized StrainInfo dataset DOI keys | 10,034 | 10,035 |

The earlier 185-case residual source screen now has 174 record-level bibliography assignments. Ten source rows lack a BacDive ID. One additional record remains held over its collection identifier. K24 is a separate case in the original v4 ledger. These are source ownership findings. Neither an individual paper's relevance nor the biological truth of a graph statement follows from its inclusion.

## Reproduction

Supply the approved case directories and the same frozen September source, eligibility, catalogue and prior ledger files used in the previous comparison. Each case directory must contain its checked assessment and the original captured public source files. Authenticated readback precedes the full replay.

```sh
overlay() {
  PYTHONPATH=src "$EDGE_PYTHON" scripts/adhoc/assign_two_external_deposit_citations_20261209.py \
    --phase "$1" --out "$OUT/$1.json" --terreum "$TERREUM" --amnicola "$AMNICOLA" \
    --base "$V4/full-v4.json.gz" --base-readback "$V4/full-readback-v4.json" \
    --supplement "$EARLIER_TWO/citation-full-v3.json" --deposit-overlay "$DEPOSITS/full.json" \
    --designation-overlay "$DESIGNATIONS/full-v2.json" --residual "$INVENTORY/full-v2.json" \
    --raw "$RAW/bacdive_strains.json" --census "$CENSUS" --scope "$SCOPE" \
    --catalog "$CATALOG" --verifier-receipt "$CATALOG_READBACK"
}
overlay canary &&
  printf '%s  %s\n' be987a2e1405aca4fdb176cab7a79b7dfa9f9b015ea611c5d79fc25a27b6c624 "$OUT/canary.json" | shasum -a 256 -c - &&
  jq -e '.added_occurrences | map(.ordinal)==[7779195]' "$OUT/canary.json" &&
  overlay full &&
  printf '%s  %s\n' b10d45158d5622c300401c421c382f709b79bea923eda8a137877f862e00a37d "$OUT/full.json" | shasum -a 256 -c -
```

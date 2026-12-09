# BacDive record citations for September assembly crosswalks

The September graph contains 15,584 eligible MicrobeDecoder crosswalks from a numeric LPSN taxon to a versioned NCBI assembly. For 14,061 occurrences, the exact generating row reports a single BacDive ID with DOI-bearing reference or bibliography fields in the frozen download. One confirmed strain mismatch required a correction before using those citations. Individual references still need review against the graph statement.

| What was counted | Result |
| --- | ---: |
| Distinct release occurrences whose reported record has a typed reference or bibliography DOI | 14,061 |
| Distinct generating CSV rows | 14,061 |
| Distinct records named in those source rows | 14,054 |
| Distinct typed reference or bibliography DOI keys on those records | 34,226 |
| Versioned StrainInfo strain dataset keys in that total | 9,908 |
| Other DOI keys whose resource types were not classified in this inventory | 24,318 |
| DOI mentions in typed reference fields | 42,131 |
| DOI mentions in typed bibliography fields | 34,514 |
| BacDive record-version DOI mentions, counted separately | 14,054 |
| Free-text candidates kept outside the typed counts | 2 |
| Occurrences with a literal culture-collection token shared by the CSV and raw BacDive | 14,004 |
| Occurrences with the exact versioned assembly accession in the BacDive sequence-information block | 0 |
| Scientific reviews, calibration decisions or production reviews awarded | 0 |

Of the remaining 1,523 crosswalks, 1,332 lack a BacDive ID on the relevant source row, 187 fail the literal taxon or assembly comparison, and four were already quarantined in the pinned join policy. The citation totals count each record's mentions once, even where several edges point to it. The same DOI can occur in both reference and bibliography fields. The StrainInfo classification uses the documented DOI family with an exact numeric identifier and version. Other keys can identify articles or other resources. [StrainInfo DOI convention](https://doi.org/10.1093/database/baaf059) · [Example DataCite dataset](https://commons.datacite.org/doi.org/10.60712/si-id49303.1)

Seven BacDive IDs occur on two eligible assembly rows apiece. At ordinal 16,788,016, source row 1,084 identifies FR-12 / DSM 11985 and reports BacDive 411. The original download identifies that record as FR-11 / DSM 12489. The indexed abstract of the primary article compares the two strains and identifies FR-12 as DSM 11985. The corrected citation lookup points to BacDive 408 for FR-12. Neighboring ordinal 16,788,045 retains BacDive 411. The independent comparison paper was located separately from the frozen records' typed DOI fields. [Primary strain comparison](https://doi.org/10.1099/ijsem.0.006067) · [Upstream source defect](https://github.com/Knowledge-Graph-Hub/kg-microbe/issues/2077)

After the correction, the citation lookup uses 14,055 raw records and 34,227 distinct reference or bibliography keys. Of these, 9,909 identify StrainInfo datasets and 24,318 have unclassified resource types. The source audit still exposes the exact DOI fields originally associated with both native rows.

## Reproduce the private inventory

Use the frozen September edge TSV, its selected-scope manifest and bitmaps, the original MicrobeDecoder CSV and BacDive download, the reviewed join policy, and the authenticated DOI catalog and full verifier receipt. See the [single-case source and assembly verification](microbedecoder-assembly-bacdive-20261209.md) for the evidence at ordinal 8,143,194. This run performs local source matching without requesting any papers.

```sh
python scripts/adhoc/inventory_assembly_bacdive_citations_20261209.py \
  --scope "$SCOPE" --edges "$EDGES" --microbedecoder "$CSV" \
  --join-policy "$JOIN_POLICY" --raw-bacdive "$BACDIVE" \
  --catalog "$DOI_CATALOG" --verifier-receipt "$VERIFIER" \
  --phase canary --canary-ordinal 16788016 --out "$PRIVATE_DIR/canary.json.gz"
```

Reopen the canary and verify ordinal 16,788,016. Its reported raw index is 497, while its corrected citation index is 488. Check the raw strain designations and deposits on both records. Then run the same command with `--phase full` and a separate output filename. Use `citation_record_indices` to look up references and `raw_record_indices` to audit the original source. Each DOI mention retains its raw pointer, span, role and reference identity. A missing or ambiguous native record yields no default citation assignment.

The reopened version 2 canary gzip had SHA-256 `424d2a22ab60ffed70656a82f5d919a38f6e05be219473a416283431874ed7a5`. The full gzip had SHA-256 `74981bdbb05f1c35821bd7d486b066ded46b0717d0d793f4f96f2c9927658f5b`. Both were produced with Python 3.13 and retained in private storage.

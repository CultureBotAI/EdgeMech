# BacDive record citations for September assembly crosswalks

The September graph contains 15,584 eligible MicrobeDecoder crosswalks from a numeric LPSN taxon to a versioned NCBI assembly. For 14,061 occurrences, the exact generating row reports a single BacDive ID with DOI-bearing reference or bibliography fields in the frozen download. Two confirmed strain mismatches required corrections before using those citations. Individual references still need review against the graph statement.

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

The version 2 lookup, which corrected FR-12, used 14,055 raw records and 34,227 distinct reference or bibliography keys. The source audit retains the exact DOI fields originally associated with both native rows.

At September ordinal **7,702,178**, native row 339 names NRRL B-2194, DSM 40103, JCM 4014 and NBRC 13344. NCBI identifies NRRL B-2194 as the strain of GCF_000718005.1 and BioSample SAMN02645219. Those collection identifiers resolve to BacDive **13191**. The reported BacDive **13192** identifies NRRL B-16252, DSM 43889, JCM 6095 and NBRC 14455. Both records use the same species string in the frozen download. Teo et al. distinguish these two type strains when describing the heterotypic synonym on p. 10. The version 3 lookup preserves record 13192 and all eight of its DOI mentions, and uses the five mentions on record 13191 for this occurrence. Four of the five are in reference or bibliography fields. The fifth identifies the BacDive record version. [NCBI assembly](https://www.ncbi.nlm.nih.gov/datasets/genome/GCF_000718005.1/) · [JCM 4014](https://www.jcm.riken.jp/cgi-bin/jcm/jcm_number?JCM=4014) · [JCM 6095](https://www.jcm.riken.jp/cgi-bin/jcm/jcm_number?JCM=6095) · [Teo et al., p. 10](https://doi.org/10.1099/ijsem.0.005075)

The corrected citation assignments use 14,055 raw records and **34,226** distinct typed reference or bibliography keys. Of these, 9,909 identify StrainInfo datasets and 24,317 have unclassified resource types. The original-source counts in the table above remain independently auditable. All 14,061 occurrences still have a typed reference or bibliography DOI. The same 951 original ordinals have only the LPSN database article and any StrainInfo datasets in those fields. Combining these 14,061 with the disjoint 4,557,611 eligible occurrences on the earlier routes therefore still gives citation leads for 4,571,672 of 16,044,752 eligible occurrences. The corrections confer zero scientific, calibration and production credit. [Prior source-depth inventory](https://github.com/CultureBotAI/EdgeMech/pull/433) · [Prior collection and graph routes](https://github.com/CultureBotAI/EdgeMech/pull/398)

## Reproduce the private inventory

Use the frozen September edge TSV, its selected-scope manifest and bitmaps, the original MicrobeDecoder CSV and BacDive download, the reviewed join policy, and the authenticated DOI catalog and full verifier receipt. See the [single-case source and assembly verification](microbedecoder-assembly-bacdive-20261209.md) for the evidence at ordinal 8,143,194. This run performs local source matching without requesting any papers.

The source-only planner and the citation inventory accept the same `--canary-ordinal` values. The default is 8,143,194 (OBBP). Select 7,702,178 for NRRL B-2194 or 16,788,016 for FR-12. To run the source-only preflight, use `scripts/adhoc/plan_microbedecoder_assembly_locators_20261209.py` with `--scope`, `--edges`, `--microbedecoder`, `--join-policy`, `--phase canary`, the chosen ordinal and a private `--out` file. Read `observed_occurrence` for the original ordinal, exact row hash and occurrence ID, endpoints, native source token and reported BacDive ID. The full preflight reports aggregate counts.

```sh
python scripts/adhoc/inventory_assembly_bacdive_citations_20261209.py \
  --scope "$SCOPE" --edges "$EDGES" --microbedecoder "$CSV" \
  --join-policy "$JOIN_POLICY" --raw-bacdive "$BACDIVE" \
  --catalog "$DOI_CATALOG" --verifier-receipt "$VERIFIER" \
  --phase canary --canary-ordinal 7702178 --out "$PRIVATE_DIR/canary-v3.json.gz"
```

Reopen the canary for ordinal 7,702,178. The reported raw index is 12956 and the corrected citation index is 12948. Check the DSM, JCM, NBRC and NRRL deposits on both records. Run the same command with `--phase full` and a separate output file. Use `citation_record_indices` to look up references and `raw_record_indices` to audit the original source. Each DOI mention retains its raw pointer, span, role and reference identity. A missing or ambiguous native record yields no default citation assignment.

The reopened version 2 canary gzip had SHA-256 `424d2a22ab60ffed70656a82f5d919a38f6e05be219473a416283431874ed7a5`. The full gzip had SHA-256 `74981bdbb05f1c35821bd7d486b066ded46b0717d0d793f4f96f2c9927658f5b`. Both were produced with Python 3.13 and retained in private storage.

For version 3, run `scripts/adhoc/verify_assembly_citation_correction_20261209.py` first with `--phase canary`, then with `--phase full`. Supply the retained version 2 full gzip with `--before`, the corresponding version 3 gzip with `--after`, the #433 full source-depth JSON with `--depth`, the DOI catalog with `--catalog`, the archived NCBI Datasets JSON for GCF_000718005.1 with `--ncbi`, and a private `--out` file. The NCBI response SHA-256 is `1ed6e13f0b99750bc302950f182922c20b3c0375071b94e4182d415ed680a4b0`.

| Version 3 private product | SHA-256 |
| --- | --- |
| One-occurrence canary | `e54dd964fe372e4cbfaec9ae790df42d8ebc8e0176104df3c71a723bd744656f` |
| Canary readback | `ebe88f25f5aa393631893c542dbf702022b2e4052e95c757fa5987e65702f5ac` |
| All 14,061 occurrences | `48e2734661b9bc7026e5edba43a17536c25b5b1e5507e8469ea5a344db0d4d91` |
| Full readback | `e29510ab9e3f2e86e556d38e7ce5499c91fc9206b60fd050858e0fbd294d5cde` |

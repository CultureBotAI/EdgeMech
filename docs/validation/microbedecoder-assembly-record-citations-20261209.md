# BacDive record citations for September assembly crosswalks

The September graph contains 15,584 eligible MicrobeDecoder crosswalks from a numeric LPSN taxon to a versioned NCBI assembly. For 14,061 release occurrences, the generating CSV row contains the exact taxon and assembly plus a single BacDive identifier that resolves uniquely in the frozen download. Each linked raw record contains a paper DOI. Whether a cited paper supports a specific crosswalk requires review.

| What was counted | Result |
| --- | ---: |
| Distinct release occurrences with a paper DOI through this route | 14,061 |
| Distinct generating CSV rows | 14,061 |
| Distinct BacDive records | 14,054 |
| Distinct normalized paper DOI keys on those records | 34,226 |
| DOI mentions in typed reference fields | 42,131 |
| DOI mentions in typed bibliography fields | 34,514 |
| BacDive record-version DOI mentions, counted separately | 14,054 |
| Free-text candidates kept outside the typed counts | 2 |
| Occurrences with a literal culture-collection token shared by the CSV and raw BacDive | 14,004 |
| Occurrences with the exact versioned assembly accession in the BacDive sequence-information block | 0 |
| Scientific reviews, calibration decisions or production reviews awarded | 0 |

Of the remaining 1,523 crosswalks, 1,332 lack a BacDive ID on the relevant source row, 187 fail the literal taxon or assembly comparison, and four are subject to a documented quarantine for contradicted source joins. The citation totals count a record's mentions once, even where several graph edges point to it. The same DOI can occur in both reference and bibliography fields. The 34,226 paper DOI keys are a subset of the frozen BacDive inventory.

Seven BacDive IDs occur on two eligible assembly rows apiece. For example, ordinals 16,788,016 and 16,788,045 name distinct assemblies and point to the same BacDive record. Only the latter source row shares a literal culture-collection identifier with that record. The output preserves the assembly, source row and strain identifiers separately for each occurrence. A paper can describe a database, the taxon, a different strain or the specific assembly. The source DOI alone cannot distinguish these cases.

## Reproduce the private inventory

Use the frozen September edge TSV, its selected-scope manifest and bitmaps, the original MicrobeDecoder CSV and BacDive download, the reviewed join policy, and the authenticated DOI catalog and full verifier receipt. See the [single-case source and assembly verification](microbedecoder-assembly-bacdive-20261209.md) for the evidence at ordinal 8,143,194. This run performs local source matching without requesting any papers.

```sh
python scripts/adhoc/inventory_assembly_bacdive_citations_20261209.py \
  --scope "$SCOPE" --edges "$EDGES" --microbedecoder "$CSV" \
  --join-policy "$JOIN_POLICY" --raw-bacdive "$BACDIVE" \
  --catalog "$DOI_CATALOG" --verifier-receipt "$VERIFIER" \
  --phase canary --out "$PRIVATE_DIR/canary.json.gz"
```

Reopen the canary and verify ordinal 8,143,194, raw record index 91,996, all five shared deposit identifiers and the LPSN database article DOI `10.1099/ijsem.0.004332`. Then run the same command with `--phase full` and a separate output filename. The gzip contains separate tables for release occurrences and referenced raw records. Join through `raw_record_indices` and inspect the raw pointer, literal, role and reference identity for each citation. A missing or ambiguous record stays explicit.

The reopened canary gzip had SHA-256 `f55ab07e268160fd5273978b0f56c4b9497dc3a845753685e64a79628fb05d79`. The full gzip had SHA-256 `dacbe57a97c2eb5474c40545ee8a0ce1d0e5262e08539f626d6a278b93b4d4a4`. Both were produced with Python 3.13 and retained in private storage.

# GTDB strain identifiers on 185 original September crosswalks

The frozen GTDB metadata associates all 185 original assemblies with a unique source row. On 120 occurrences the GTDB strain field, the original MicrobeDecoder strain field and the cited BacDive record's collection field contain the same literal deposit. These results corroborate the identity of the source behind a bibliographic lead. The scientific claim and each DOI’s relevance still need review. No new DOI assignments or scientific, calibration or production reviews were recorded. [Residual inventory and GSS dispositions](https://github.com/CultureBotAI/EdgeMech/pull/454)

| Strain evidence | Original occurrences | GSS disposition from the pinned inventory |
| --- | ---: | --- |
| Same deposit in all three source fields | 120 | 103 direct synonym to correct name, 11 same ID, 6 direct links with other statuses |
| Same designation in all three, without a three-way deposit match | 53 | 53 direct synonym to correct name |
| GTDB identifies a native deposit absent from the selected BacDive identity fields | 2 | 2 direct synonym to correct name |
| Native source supplies no BacDive record | 10 | 10 direct synonym to correct name |

Of the 53 designation matches, 52 have an additional exact deposit shared by MicrobeDecoder and BacDive. The remaining original is 7,801,801. The two cases without a three-way token are 7,779,195 and 7,961,832. Both still have a separate native-to-BacDive deposit match. The six other-status GSS links require nomenclatural assessment before assigning a citation route. GTDB incorporates NCBI metadata; agreement across these files does not constitute independent biological observations.

The native and released assemblies matched the same versioned identifier in 173 cases. For the other 12, the RefSeq accession and GenBank accession appeared explicitly on one GTDB row, including both versions. The audit compares complete identifiers. It preserves repeated source rows, unresolved raw owners, designations and collection deposits as separate evidence. Its private output retains the original occurrence ID and row hash and gives source row numbers and BacDive JSON pointers.

The initial case, ordinal 7,682,713, uses native CSV row 15,348 and raw BacDive record 13019 (JSON array index 12,922). GTDB bacterial data row 826,263 gives `RS_GCF_014654535.1`, `GCA_014654535.1`, BioSample `SAMD00245232` and `JCM 13306`. The last identifier is present verbatim in all three strain/deposit fields. Both complete compressed GTDB archives matched the September build's before and after raw guards. The bacterial file contains 878,998 data rows and the archaeal file contains 22,343.

## Reproduction

Use the writable private output directory for this comparison, the two residual v2 receipts, and the directory containing both September build guards. The script reads the four identity columns from each GTDB source. It also checks the original native CSV and BacDive JSON. Run the canary, reopen its output, and then use the same CLI for the full phase.

```sh
compare() {
  PYTHONPATH=src "$EDGE_PYTHON" scripts/adhoc/corroborate_residual_gtdb_strain_identifiers_20261209.py \
    --phase "$1" --inventory "$INVENTORY/$1-v2.json" --native "$RAW/database.csv" \
    --raw "$RAW/bacdive_strains.json" --guards "$GUARDS" --gtdb "$RAW/gtdb" --out "$PRIVATE/$1.json"
}
compare canary &&
  printf '%s  %s\n' 60f71f775784ba8477c2009c6335bac7562eb9115e00142af09f4402574df63d "$PRIVATE/canary.json" | shasum -a 256 -c - &&
  jq -e '.occurrences[0] | .ordinal == 7682713 and .token_comparisons[0].three_source_deposits == ["JCM 13306"]' "$PRIVATE/canary.json" &&
  compare full &&
  printf '%s  %s\n' e0e0c930e4eae537fda388f8b928801829b04870da6f3c4efa0411f312a2f9cc "$PRIVATE/full.json" | shasum -a 256 -c - &&
  jq '{assembly_status_counts,strain_status_counts}' "$PRIVATE/full.json"
```

| Reopened file | SHA-256 |
| --- | --- |
| Single occurrence | `60f71f775784ba8477c2009c6335bac7562eb9115e00142af09f4402574df63d` |
| All 185 occurrences | `e0e0c930e4eae537fda388f8b928801829b04870da6f3c4efa0411f312a2f9cc` |

# Citation assignments for JW 200 and SR4

Two eligible September MicrobeDecoder assembly occurrences were omitted from the frozen v4 literal-ID citation inventory. The original CSV has a different LPSN identifier from the released subject on each row. In the frozen GSS each source identifier explicitly links to 70447. Deposits from the original CSV agree with the selected BacDive record and NCBI assembly metadata. These checks identify the owners of the raw DOI fields. Scientific interpretation of the released subspecies and predicate remains occurrence-specific. [V4 inventory](https://github.com/CultureBotAI/EdgeMech/pull/442) · [Source finding](https://github.com/CultureBotAI/EdgeMech/issues/444)

| Original ordinal | Native CSV row and LPSN identifier | Strain and versioned assembly | BacDive record | Typed reference or bibliography DOI mentions |
|---:|---|---|---:|---:|
| 7,773,545 | 19,969 · 782503 | JW 200 · GCA_000192295.2 · SAMN00713592 | 16832 | 19 |
| 7,773,546 | 19,976 · 782509 | SR4 · GCF_000262445.1 · SAMN02261414 | 16844 | 3 |

For JW 200, BacDive writes the designation as JW200. Its ATCC 31550 and DSM 2246 match the original source exactly. One of the 19 typed DOI keys identifies a StrainInfo dataset. For SR4, DSM 12299 and the designation match exactly. Its three typed mentions identify the original description, the LPSN database article and a StrainInfo dataset. Each record also has a separate version DOI. Both native rows have a conflicting ancillary NCBI_Species value. The supplement retains the conflict and uses independently checked assembly accessions and deposit identifiers for attribution. [JW 200 assembly](https://www.ncbi.nlm.nih.gov/datasets/genome/GCA_000192295.2/) · [SR4 assembly](https://www.ncbi.nlm.nih.gov/datasets/genome/GCF_000262445.1/) · [Original SR4 description](https://doi.org/10.1099/00207713-49-4-1471)

The nomenclatural validation list puts JW 200 under *T. ethanolicus* subsp. *ethanolicus* and gives E100-69/DSM 567 as the type of *T. ethanolicus* subsp. *thermohydrosulfuricus*. SR4 is the type of *T. siderophilus*. The frozen GSS links and subsequent proposed classification can be reported with their own authority and date. The literature does not establish equivalence between a taxon concept and a genome assembly. [Validation List 227, Table 1](https://doi.org/10.1099/ijsem.0.006989) · [Alternative genomic classification](https://doi.org/10.1016/j.anaerobe.2026.103027)

## Measured release coverage

The supplement preserves all 14,061 v4 assignments, including the K24 hold, and adds two distinct ordinals and two source records. Across the original inventory and supplement, **14,062 of 14,063 considered assembly occurrences** have at least one typed DOI on a qualifying record. The 14,057 distinct assigned records have 34,245 distinct typed reference or bibliography DOI keys, including 9,911 recognized StrainInfo dataset keys. Neither additional original row had a graph publication, explicit BacDive locator or endpoint qualifying for the earlier collection route. The union is **4,571,673 of 16,044,752 eligible occurrences**, leaving 11,473,079 outside these routes. The 185 other literal taxon-or-assembly mismatches have not been admitted by this supplement. Scientific, calibration and production credit added is zero.

## Reproduce the comparison

Run the following command from this checkout for each canary, reopening the first output before running the second. The registry directory holds the authenticated NCBI Datasets JSON responses named GCA_000192295.2.json and GCF_000262445.1.json. All output files are private. The catalog and frozen GSS are read from the same bytes whose hashes are checked.

```sh
python scripts/adhoc/supplement_assembly_citation_routes_20261209.py \
  --phase canary --ordinal 7773546 --out "$PRIVATE/sr4.json" \
  --raw "$KG/data/raw/bacdive_strains.json" --gss "$KG/data/raw/lpsn_gss.csv" \
  --microbedecoder "$KG/data/raw/database.csv" --registry-dir "$REGISTRY" \
  --census "$CENSUS" --scope "$SCOPE" --catalog "$PRIVATE/doi-full.sqlite" \
  --verifier-receipt "$PRIVATE/doi-full-readback-v2.json" \
  --base "$V4/full-v4.json.gz" --base-readback "$V4/full-readback-v4.json"
```

Replace the ordinal with 7773545 and the output with a fresh path for JW 200. Then use the same input arguments with `--phase full` and a third output, omitting `--ordinal`. The complete output refers to the original v4 inventory by digest and stores only its additions. Compare both complete canary records with the two additions in the full receipt.

| Verified output | SHA-256 |
|---|---|
| SR4 canary | `18e673108697f499562a79bdcd684bbe078c096eeeb03c5064eb61018f7b40bc` |
| JW 200 canary | `a2b70ebd3d6e50183c38aaf9da8ee3c78213413d7d32c4505175906efc94cea9` |
| Full supplement and differential | `bd43a72a27d4273680c1a70db0ce2527850e5584212f0ea3df254f2595a7a2b9` |

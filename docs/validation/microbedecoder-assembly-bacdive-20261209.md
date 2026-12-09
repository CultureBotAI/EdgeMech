# BacDive citation leads for a MicrobeDecoder assembly record

September release occurrence **8,143,194** gains one strain-bibliography citation through the MicrobeDecoder source record. The graph citation, explicit BacDive and collection-accession routes yield zero identifiers on this occurrence. The DOI already belongs to the September BacDive paper catalog.

The authenticated release row links `lpsn:12054` to assembly `GCF_027571405.1` through MicrobeDecoder CSV record 10,902. The original CSV supplies `RS_GCF_027571405.1` and BacDive ID 168903. The raw BacDive array contains one such record at zero-based index 91,996. Five collection deposits and the strain designations IMET 10483 and OBBP agree. MicrobeDecoder spells the species *Methylocystis parva* and the BacDive record spells it *Methylocystis parvus*. NCBI’s two assembly records independently specify OBBP. The BacDive sequence block itself contains no literal copy of this versioned assembly accession. [NCBI assembly](https://www.ncbi.nlm.nih.gov/datasets/genome/GCF_027571405.1/)

The typed DOI at `/91996/Reference/0/doi~1url`, reference 20215, identifies the LPSN database paper. The other typed DOI identifies the BacDive database record. The pilot verifies one new occurrence-to-bibliography association. Paper support for the assembly assertion remains unassessed. Scientific, calibration and production credit are zero. [LPSN paper](https://doi.org/10.1099/ijsem.0.004332) · [BacDive record](https://doi.org/10.13145/bacdive168903.20240510.9)

## Planning counts

An aggregate-only pass over the authenticated release, eligibility bitmaps and native CSV found **15,584 eligible occurrences** with a numeric LPSN subject, the close-match predicate, a versioned NCBI assembly object and MicrobeDecoder as primary source.

| Eligible disposition | Occurrences |
| --- | ---: |
| Exact source taxon and assembly token, one positive decimal BacDive ID | 14,061 |
| Exact native row and endpoints, empty BacDive ID | 1,332 |
| Source taxon or versioned assembly token differs from the literal endpoint | 187 |
| Explicit hold in the later BacDive join policy | 4 |

The 14,061 candidates span 14,061 native rows and 14,054 distinct BacDive IDs. None has a recognized graph publication identifier or explicit BacDive locator. Their LPSN and assembly endpoints fall outside the collection-accession matcher. Only the pilot included individual strain corroboration and a paper lookup in the frozen DOI catalog.

The planning pass took 6.35 seconds on M1 and used no provider calls. A future bibliography pass could query the 14,054 IDs once against the pinned catalog and stream the 784 MB raw download once. Strain or assembly equivalence would require separate corroboration. Each result should retain the release ordinal, native source record, raw strain, typed reference pointer and unresolved status where applicable. Check reused IDs and preserve the four explicit holds.

## Reproduce

Use the existing EdgeMech interpreter with the private inputs from the September citation lookup. `MICROBEDECODER` is the raw `database.csv`, `RAW` is the BacDive JSON, and `EDGES` is the September release’s original edge member. Use the NCBI Datasets JSON and FTP assembly report for the one named accession. `JOIN_POLICY` is the retained `mappings/canonical/microbedecoder_bacdive_join_dispositions.json` with SHA-256 `51c802a0650833d92d43707fd3705f1bba8d7b90f1e2a9a34b68b9562acab044`. [Existing release lookup and input pins](https://github.com/CultureBotAI/EdgeMech/pull/324)

```sh
umask 077
"$PYTHON" scripts/adhoc/check_microbedecoder_assembly_bacdive_20261209.py \
  --census "$CENSUS" --scope "$SCOPE" --catalog "$CATALOG" --verifier-receipt "$CATALOG_READBACK" \
  --raw-bacdive "$RAW" --microbedecoder "$MICROBEDECODER" \
  --ncbi-report "$NCBI_DATASET_JSON" --ncbi-ftp "$NCBI_ASSEMBLY_TXT" --output "$OUT/strain-bound.json"

"$PYTHON" scripts/adhoc/plan_microbedecoder_assembly_locators_20261209.py \
  --scope "$SCOPE" --edges "$EDGES" --microbedecoder "$MICROBEDECODER" \
  --join-policy "$JOIN_POLICY" --phase canary --out "$OUT/plan-canary.json"
```

Reopen the private canary and confirm its one candidate before rerunning the planner with `--phase full` and a separate destination.

| Private output | SHA-256 |
| --- | --- |
| Strain and citation pilot | `82e0464256d9820f897bace7a0702c72bdac15a7065b300a26ed496bbc6b20cf` |
| One-occurrence planning control | `8f3d99ed0c532096c0d960f018d5183cc42eef9abe136093e68a9ff7931531a9` |
| Complete planning counts | `401ac1163534c3c54c7e7a191c6513767624bc39a6151a2fe24af3fdee840223` |

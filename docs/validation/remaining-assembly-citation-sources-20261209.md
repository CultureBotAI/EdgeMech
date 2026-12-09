# Trace the remaining 185 assembly citation candidates

The September release has 15,584 MicrobeDecoder taxon-to-assembly crosswalks. The native CSV differs from the released taxon ID or versioned assembly token on 187 of them. Two have individually verified BacDive citation assignments. The remaining **185** are distinct original release occurrences. A lookup of their source rows found **175 distinct raw BacDive records**, all with typed DOI references. Ten native rows have an empty BacDive ID. [Original cohort and selection](https://github.com/CultureBotAI/EdgeMech/pull/435) · [Two earlier verified assignments](https://github.com/CultureBotAI/EdgeMech/pull/446)

| Evidence in the 185 remaining source rows | Original occurrences |
|---|---:|
| Original LPSN ID is the released ID | 11 |
| Direct frozen GSS link from a synonym to the accepted name | 168 |
| Other direct GSS links, four subspecies listed as synonyms of their species and two misspellings | 6 |
| Native versioned assembly token exactly matches the release | 173 |
| Single reported BacDive ID, found in the frozen JSON | 175 |
| At least one literal collection deposit shared by the native source and its reported BacDive record | 174 |

The first three rows partition the taxon IDs. The other rows are independent checks and can overlap. The 175 reported records contain 1,013 DOI mentions including their version DOIs, and 431 distinct keys in typed reference and bibliography fields. The individual lookup preserves original token spans and raw owners. The strain designation agrees on the single reported record without an exact collection-deposit overlap. None of the 175 records contains the released versioned accession in its sequence information as matched by the frozen parser. The native rows with no BacDive ID can still be investigated through independent strain and assembly evidence.

To review a case, inspect the original ordinal, source row and both GSS records, then identify the assembly’s strain using an independent registry. A different accession prefix requires a verified GenBank/RefSeq pairing. The classification of a citation as record bibliography, reference entry or database-record version survives this check. The DOI's relevance to the biological claim, the correctness of the relation and both endpoint categories need their own evidence.

## Reproduction

The source lookup takes the original September cohort, the previous accepted supplement, the producing source files, the frozen citation catalogue and the release scope. Run the canary first. Reopen its output and verify the original occurrence 7,682,713 and source row 15,348. Run the full phase with another output file after the canary passes.

```sh
PYTHONPATH=src "$EDGE_PYTHON" scripts/adhoc/triage_assembly_source_mismatches_20261209.py \
  --phase canary --out "$PRIVATE/canary-v2.json" \
  --cohort "$SEPTEMBER_COHORT" --supplement "$ACCEPTED_TWO" \
  --microbedecoder "$KG/data/raw/database.csv" --gss "$KG/data/raw/lpsn_gss.csv" \
  --join-policy "$KG/mappings/canonical/microbedecoder_bacdive_join_dispositions.json" \
  --raw "$KG/data/raw/bacdive_strains.json" --catalog "$CATALOG" \
  --verifier-receipt "$CATALOG_READBACK" --census "$CENSUS" --scope "$SELECTED_SCOPE"
```

The canary reproduced SHA-256 `38c9d2016e3da2c6579a630f09fb1b81e6c2d384b2f34876af05f2445aa3bcf4`. The full readback was `2356a9bb09545bd8d575f01d1c9d0970e8df291f811793ff4fce588f8d6b7023`. This inventory itself adds zero verified citation assignments, individual scientific reviews, calibration credit or production admissions.

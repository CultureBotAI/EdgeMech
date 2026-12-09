# Reusing publication lookups for BacDive cell-shape edges

The 7,111 eligible release occurrences with a uniquely attached bibliographic DOI yield **7,164 distinct occurrence–DOI pairs and 2,919 DOI keys**. Retrieving each DOI once would avoid 4,245 repeat lookups, **59.25%** of the pairs. This is the potential reduction in lookup attempts. Availability, full-text access, strain identity and claim support still require verification for each relevant occurrence.

Of the 15,576 eligible shape occurrences in #345, 8,465 had no such DOI, 7,058 had one, and 53 had two. The 368 DOIs shared by two or more occurrences account for 4,613 pairs, including the first occurrence of each shared DOI. The private pair file retains all 7,179 field-owner, reference and literal-token paths across the 7,164 pairs.

| Occurrences citing the same DOI | Number of DOI keys |
| ---: | ---: |
| 1 | 2,551 |
| 2 | 275 |
| 3 | 59 |
| 4 | 16 |
| 5 | 8 |
| 6 | 1 |
| 7 | 1 |
| 8 | 1 |
| 9 | 3 |
| 10 | 1 |
| 11 | 2 |
| 3,702 | 1 |

### The paper cited by 3,702 occurrences

Barberán et al. (2017), *Hiding in Plain Sight: Mining Bacterial Species Records for Phenotypic Trait Information*, is an mSphere research article about a literature-derived database. Its authors compiled traits for 5,130 strains described in IJSEM papers from 2004–2014. Table 1 lists the original article DOI, culture collection code, and cell shape among the fields collected. This paper can help a reviewer locate the original observation. Each occurrence still needs its own strain and source passage check. [Publisher article and Table 1](https://doi.org/10.1128/mSphere.00237-17) · [PubMed record](https://pubmed.ncbi.nlm.nih.gov/28776041/)

### Reproduce the private acquisition index

Use the full v2 `occurrences.jsonl` from #345 for both runs. The writer verifies its SHA-256 before parsing. Each output pair keeps the release ordinal, occurrence ID and row hash, producer row identity, strain record index, raw field owner, reference ID in both original JSON types, bibliographic role, literal token and character span. The input records observations from retained raw data. The generating raw version remains uncertified. [Input provenance](../reviews/bacdive-cell-shape-citations-20261209.md)

```sh
python scripts/adhoc/count_bacdive_shape_paper_reuse_20261209.py \
  --occurrences "$SHAPE_OCCURRENCES" --ordinal 4421356 --output "$PRIVATE_PILOT"
python scripts/adhoc/check_bacdive_shape_paper_reuse_20261209.py \
  --occurrences "$SHAPE_OCCURRENCES" --ordinal 4421356 --output "$PRIVATE_PILOT"
```

The single-row run reopened DOI `10.1099/ijsem.0.000893` and the exact field-owner/reference path. Run both commands again without `--ordinal` and with a new private output directory for the full population. The SQL readback independently compares the exact multisets of pairs and owner paths and verifies the acquisition counts against the input. The JSONL permits DOI or ordinal selection with `jq`.

| Artifact | SHA-256 of the verified bytes |
| --- | --- |
| Full v2 input | `a879ffe95d8b6452d6fb4e647c2d7fe6a9d2f3a4e1652c6e3fc291c382b13514` |
| Single-ordinal pair stream | `e628338e8840dce03b47d62b2bae011cf632c514dfdaa390ddaa4a673c6de38c` |
| Full pair stream | `8487325980a7ef76357b3b8e246d492b9b1eb80d3015a0021278b22c67a87da7` |
| Full aggregate summary | `db94e7c120d7d17478cec768941edb4d2c0632f174340917716cb36e9aa8779a` |

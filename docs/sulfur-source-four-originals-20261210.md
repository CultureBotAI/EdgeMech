# Four negative sulfur-source assertions in the September release

The September graph contains four original occurrences of METPO:2000047, “does not use as sulfur source”. All four pass the frozen eligibility bitmap. Three have a November historical decision in withholding wave 4. The remaining original, 5774913, is outside the November 488, the frozen ten and the published 191-original authored index. A separate, single-original packet was prepared for ordinary intake. This comparison adds zero scientific assessments.

| September ordinal | Source and endpoints | Scope of the retained evidence |
|---:|---|---|
| 754391 | NCBI-based MetaTraits, *Sulfurirhabdus autotrophica* to sulfur atom | Producer line 3982957 reports 0.0. Species-summary line 50085 gives one observation from one database for the elemental-sulfur source term, with a 100% false label. |
| 754393 | GTDB-based MetaTraits, same released endpoints | Producer line 2969670 reports 0.0. Species-summary line 54454 gives the same trait, count and label in its own source. These summaries supply neither an individual assay nor a publication identifier, and their independence is undetermined. |
| 3396752 | BacDive 132358, *S. autotrophica* type strain, to elemental sulfur | Raw field parent 65216 reports negative sulfur-source use. Two adjacent entries independently label elemental sulfur as an electron donor and oxidation substrate. The paper abstract identifies the strain and reports oxidation of inorganic sulfur compounds. Its abstract gives no result for this particular sulfur-source test. [Watanabe et al.](https://doi.org/10.1099/ijsem.0.000679) |
| 5774913 | BacDive 158541, *Rhodoplanes tepidicaeni* TUT3542ᵀ, to sulfate | Raw field parent 65231 reports negative sulfate use as a sulfur source. The abstract distinguishes TUT3542ᵀ from TUT3581ᵀ and identifies the type strains. It does not report the sulfate test. [Hiraishi](https://doi.org/10.1099/ijsem.0.002408) |

Both BacDive fields resolve through a specific reference to the same DOI and PMID as the respective retained Europe PMC MED abstract. Each paper also appears as a separate strain bibliography entry. The private comparison preserves those roles and additional reference DOIs. It records the earlier library snapshot separately from the actual abstract reads. At the 21:00 library check neither paper had a DOI-specific object on either host. No article pages were inspected for this comparison.

The release uses three distinct chemical nodes, CHEBI:26833 (sulfur atom), CHEBI:33403 (elemental sulfur) and CHEBI:16189 (sulfate). The two MetaTraits rows point to the sulfur atom even though both underlying trait labels specify elemental sulfur. Their released RO:0002215 annotation and the BacDive rows’ RO:0000057 annotation are retained separately from the METPO predicate.

The ordinary source-reader canary reopens original 5774913. The expanded run authenticates that canary first, checks the full four-row population against the frozen release, and rechecks the canary within the four case reports. The NCBI rank source is plain JSONL at a path ending in `.gz`. The GTDB source at the same type of path is gzip compressed. An additional NCBI canary covered the first representation after an initial read failed on the filename alone.

```sh
python scripts/adhoc/trace_sulfur_source_originals_20261210.py \
  --data "$kg_microbe_data" --evidence "$m1_evidence" --out "$private_dir/pilot.json"
python scripts/adhoc/trace_sulfur_source_originals_20261210.py \
  --data "$kg_microbe_data" --evidence "$m1_evidence" \
  --verified-canary "$private_dir/pilot.json" --out "$private_dir/four.json"
```

The single-original trace SHA-256 is `073ee6c026f20396c60e880d525d8a1d21158427b97aba4e0f40676393e9121b`. The four-original trace SHA-256 is `025f8d70a6864be9e9d64d36f67993baaa99a8ab83236cafaea1f2881838e967`. The prior-coverage and physical-eligibility receipt from the maintained original-ID reader is `75d406b38065df5c6d59eb9ca07895c12bd8f4dedd7a9b3d58dcbd0d631129ce`.

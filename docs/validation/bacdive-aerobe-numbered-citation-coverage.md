# Numbered citations for the BacDive aerobic phenotype

The September release contains 9,734 eligible BacDive `has_phenotype` originals with object `METPO:1000602`. Each original matches one supplier row on the shared columns and one native record. The audit checks the literal *aerobe* in the structured oxygen-tolerance field and the General keyword list. It follows each field’s own numbered references to typed DOI values. The September producer does not identify which source path emitted a deduplicated edge.

| Result across the recovered field references | Originals |
|---|---:|
| One literal DOI on every reference | 1,506 |
| One literal DOI on some references | 3,163 |
| Multiple literal DOIs | 86 |
| No typed DOI | 4,979 |

Of the 1,506 agreements, 35 have only a structured field, 168 have only a General keyword, and 1,303 have both. A General keyword inherits its record section’s reference. These counts describe citation provenance. They provide no evidence about which paper passages report a particular phenotype.

At the 1,112-original cutoff, the 1,506 agreements on 789 literal DOI keys add 1,506 eligible pairs to the prior signed field map. One pair was already present in the separately reported Li source candidates. All 789 keys already had another source association. The resulting signed map covers 280,172 eligible original–literal-DOI pairs on 3,387 literal DOI keys, corresponding to 3,386 indexed articles under the existing alias reconciliation. Including the two remaining Li candidates yields 280,174 eligible pairs.

| Enrolled cohort | Original–literal-DOI pairs in the signed map | Distinct literal DOI keys |
|---|---:|---:|
| Mixed M1/M5 | 309 | 172 |
| Public M5 | 164 | 62 |
| Registered M5 | 152 | 52 |

The 1,506 additions fall outside all three review cohorts. Individual assessment and paper-reading totals receive no increment.

## Reproduction

1. Run `scripts/adhoc/bacdive_oxygen_citation_paths.py` against the pinned inputs with `--endpoint METPO:1000602 --pilot`, then run the full cohort without `--pilot`. The pre-existing default continues to select `METPO:1000605`.
2. Pipe each source report through `jq -cf scripts/adhoc/summarize_bacdive_oxygen_references.jq`. The output retains the complete reference status for each physical original.
3. Run `scripts/adhoc/compare_bacdive_aerobe_pairs_1111_20261213.py` with the corresponding source and classification. The candidate table joins ordinal, occurrence identifier, physical-row SHA-256 and literal DOI to prior layers. The sparse per-key delta preserves the three source roles and both overlap conventions.
4. Run `scripts/adhoc/append_aerobe_citation_coverage_1112_20261214.py` with the full delta and each signed 77-column predecessor. It verifies the only change in physical cohort membership and retains all previous columns. Columns 78–105 give the three agreement roles, both net increments and both cumulative unions for each cohort. Removing the appended columns and recompressing with `gzip -nc` restores the predecessor downloads.

# Direct source-field citations on four September BacDive edge families

The ordinal lookup covers all 197,608 eligible occurrences in the four measured families. For each one it keeps the physical release row digest and occurrence ID, literal raw field paths, uniquely resolved reference item paths and their literal DOI keys. A reference item with no typed DOI retains its path. The raw record’s other DOI roles are available independently. The lookup contains citation metadata and adds zero scientific assessments.

| Source transform | Eligible checked | One DOI-bearing reference item | Multiple DOI-bearing items | No direct DOI | Distinct direct keys |
| --- | ---: | ---: | ---: | ---: | ---: |
| Deposit | 151,995 | 16,550 | 0 | 135,445 | 1,689 |
| Signed Gram | 15,615 | 7,252 | 67 | 8,296 | 3,112 |
| Signed motility | 14,422 | 6,703 | 54 | 7,665 | 2,824 |
| Cell shape | 15,576 | 7,054 | 57 | 8,465 | 2,919 |
| Combined | 197,608 | 37,559 | 178 | 159,871 | 3,286 |

Counting distinct literal DOI strings gives 37,577 one-key originals and 160 with multiple keys. Some physical reference items share the same DOI. Among the 159,871 without a direct DOI, 75,984 have both strain-bibliography and other reference-item DOIs, 82,278 have a record-reference DOI alone, five have bibliography alone, and 1,604 have neither. These categories disregard the BacDive record-version DOI. A strain-bibliography item may point to a useful paper, but it does not establish citation by the raw field.

The pinned graph has 4,518,786 eligible originals with primary source BacDive in 66 predicates. The four families cover all 151,995 BacDive close-match assertions and 45,613 of 131,931 BacDive phenotype assertions. The exact ontology-tuple exclusion admits 313,549 BacDive-produced subclass assertions. None is part of this four-family table. The 4,321,178 primary BacDive originals outside the table are unmeasured *by this lookup*. Taxonomic names, numeric assignments, rank fields, publication-selected utilization rows and several assay cohorts have separate retained inventories with their own attribution rules. Their availability does not make the other rows citation-free. Source article reading, authoring and review remain separate.

## Reproduction

Run `scripts/adhoc/bacdive_direct_field_population_20261211.py` with `--root` pointing to the frozen evidence root, `--edge` to the historical release TSV, and `--out` to an existing private directory. Inspect the saved one-original `pilot.json.gz` before repeating the same command with `--full`. The script reopens the protected pilot and reconstructs it before expanding. It verifies every selected row's eligibility, primary source, row SHA-256 and occurrence ID, hashes the full release, and compares the reconstructed DOI sets with each earlier family report. Input paths and full digests are in the script and output.

| Private result | SHA-256 |
| --- | --- |
| Ordinal 4391464 deposit pilot | `e104556dce29ee5103c04f96e9f170d519e03e044924efb88880a343875cbe80` |
| Historical token-encoding pilot, original 3068485 | `7deb8cbad67451c17efdc3fccd96c44afde36fdc0f4cc233226a518e53217020` |
| 197,608 original rows | `928041d9083f19142e3281375f46ff012af5dadb793751f1874c86118b6f900e` |
| Summary and primary-source predicate populations | `6549778e636863b6ca45b49d9fa66dbb8d3d827cd536eef635d25401ad5b2816` |

The additional `--encoding-pilot` route reopens one of 114 earlier unresolved deposit tokens. The historical encoder recovers 105 single-token source-field bindings and gives two candidate tokens on nine originals. The nine retain their physical candidate paths and reference items, alongside their earlier dispositions. No recovered item carries a typed DOI. The complete deposit inventory now has 151,986 qualified single-item originals and nine with unresolved token identity. The verified catalogue is deserialized into the connection used for every record-role lookup. [Catalogue binding](https://github.com/CultureBotAI/EdgeMech/issues/844) · [Historical token recovery](https://github.com/CultureBotAI/EdgeMech/issues/845)

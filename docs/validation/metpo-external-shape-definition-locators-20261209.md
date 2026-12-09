# External definition sources for nine METPO cell shapes

Six external terms appear in the METPO curator sheet for six of the nine classes that lack definitions. Those six classes occur in 263 eligible release rows. Three other classes account for 60 rows and have no definition-source entry. The largest discrepancy affects 106 filament-shaped rows. Their cited OMP term describes how multiple cells are arranged. The reviewed edge uses a cell-shape term. The external source alone cannot determine the outline of an individual cell. [Historical cohort](metpo-nine-cell-shape-definition-sources-20261209.md) · [Specific source discrepancies](https://github.com/CultureBotAI/EdgeMech/issues/399)

| METPO class | Eligible occurrences | Curator's source locator | Interpretation of the cited definition |
| --- | ---: | --- | --- |
| 1000669, crescent shaped | 1 | PATO:0002007 | **Different geometric criterion.** Convexity does not describe a crescent’s inward-curving side. The reference cannot define crescent shape. |
| 1000670, curved shaped | 45 | PATO:0002007 and CMPO:0000365 | **Two distinct meanings.** Convexity does not establish curvature along a cell. CMPO describes an observation of curvature along the cell’s long axis. It supports that specific reading, while the METPO label leaves the axis unspecified. |
| 1000672, dumbbell shaped | 2 | None | No external definition to assess. |
| 1000674, filament shaped | 106 | OMP:0000072 | **Cell arrangement phenotype.** OMP describes multiple cells joined into a chain. The term may help interpret a filament formed that way. It does not establish that a single cell has a filamentous outline. |
| 1000675, flask shaped | 51 | None | No external definition to assess. |
| 1000676, helical shaped | 13 | PATO:0000404 | **Broader shape.** Coiling includes forms for which a three-dimensional helix has not been established. |
| 1000682, spore shaped | 7 | None | No external definition to assess. |
| 1000683, sphere shaped | 23 | OMP:0007100 | **Broader geometry, expressed as a cell phenotype.** A spheroid can be oblate or prolate. Its general definition does not require a sphere. |
| 1000684, spiral shaped | 75 | OMP:0000124 | **Narrower cell phenotype.** This OMP term specifies a rigid spiral. The METPO label does not specify rigidity. |

The interpretations above are judgments about definition scope. None of the nine METPO definitions has been filled. There are seven class-to-locator assignments because the 45 curved-shaped occurrences have two references. Summing rows by individual locator gives 308 assignments across 263 distinct eligible occurrences. The comparison awards zero scientific, calibration or production reviews.

## Checked sources

- The PATO file in the frozen source matrix declares the 2025-05-14 ontology version and has SHA-256 `b129f5f5e968e4a8675bb9d6cb3a40668f1c5a2783bef81b30c86c563ce5d46d`. [PATO release](https://github.com/pato-ontology/pato/releases/tag/v2025-05-14)
- OMP's maintained OBO file declares the 2024-03-25 release. Its Git blob is `034322fc43547c1f9b4093ef95841a9ad92a62b5` and its file SHA-256 is `d31f1a993c392ef038278b1f3ed98689d32e0c7b67db8591a238e7a927997061`. [OBO Foundry registry](https://obofoundry.org/ontology/omp.html) · [Pinned OMP source](https://github.com/microbialphenotypes/OMP-ontology/blob/04c460f93961a3697cfc0d3995d351ff9c3b135f/omp.obo)
- The preserved CMPO source carries the 2017-12-19 release tag. Its Git blob is `7134ac180db4942fedddfff102b81bd098eed3ae` and its file SHA-256 is `18a968c6d886352239d887a7cf94b49d93f321ad142801439588375e8c4619df`. EMBL-EBI’s ontology service independently returned the same release date, class IRI, label and definition for CMPO:0000365. [Tagged source](https://github.com/sbesson/CMPO/blob/7684984199ecb0535d374084c7bcc6d7c200b8f7/cmpo.obo) · [EBI term](https://www.ebi.ac.uk/ols4/api/ontologies/cmpo/terms?iri=http%3A%2F%2Fwww.ebi.ac.uk%2Fcmpo%2FCMPO_0000365) · [EBI release metadata](https://www.ebi.ac.uk/ols4/api/ontologies/cmpo)

## Reproduction

Run `scripts/adhoc/compare_metpo_external_shape_terms_20261209.py` with `--matrix` pointing to the final source matrix (SHA-256 `a473b5be3877ee72d866cdbbc8caf9c9d29611b35701a4cbd8e7cd2096f94bf2`), `--pato`, `--omp` and `--cmpo` pointing to the source files above, and `--ebi` pointing to a directory with the EBI term and release responses saved as `cmpo-ebi-term.json` and `cmpo-ebi-version.json`. Use `--output` for a private JSON file. The checker compares present-day source locators with the frozen matrix. It does not establish which external ontology versions the original curator used.

The checker pins the archived EBI term response at SHA-256 `9609273381900077028072111c721ce5752abe779cc1aa53a43e5e4636be9375` and its ontology metadata response at `c6e35a9c0c2535bfb225864124f53e3c935641ebd8f5ec4d3b725b000b154ea0`. Later responses may differ after the service reindexes the ontology. Replaying this particular EBI confirmation requires the archived bytes. [Response identity review](https://github.com/CultureBotAI/EdgeMech/issues/401)

The one-term `--first` run for the crescent-shaped occurrence produced SHA-256 `ae8f6001bc477d7353f909406a0e9ccc8a141380d675ec3fa576cc8922d24925`. Its saved contents were reopened and checked before the full run. The full projection, including both EBI response hashes, was independently reopened with SHA-256 `c4d3a7b809faa4210f7e7faaa8124f6060b50c49287ac59c34b27198fc286a8a`. Exact external definition text is confined to private evidence files.

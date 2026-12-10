# HD-17 cell shape in the September release

The strain identity is well supported. The spiral-shaped assignment remains disputed. For *Cyclobacterium caenipelagi* HD-17, the secondary compilation assigns a corkscrew form, while the original authors describe cells with a ring or horseshoe outline. Keep this occurrence out of automated paper support for the spiral assignment. An occurrence-specific correction would need a curator to map the reported outlines to terms that preserve their meaning. [Tracking issue #552](https://github.com/CultureBotAI/EdgeMech/issues/552) · [Cohort hold #499](https://github.com/CultureBotAI/EdgeMech/pull/499)

The September 29 release records `kgmicrobe.strain:bacdive_134003 biolink:has_phenotype METPO:1000684` with `RO:0002200` at ordinal **3,490,490**. Its publications column points to the strain record. The occurrence is `urn:kg-microbe:occurrence:v1:6a69c1663ef9ae32625e9ff4e6b79c7d0c3a918080285dea1c2873ec1ec38813`, and its row SHA-256 is `5a2be56b0fdd8a2edd3e20249408f48112ea12dbe3772216ac8f97ec0d01183b`. [BacDive strain 134003](https://bacdive.dsmz.de/strain/134003)

## What each source says

| Source | Evidence for this occurrence |
| --- | --- |
| BacDive morphology | In frozen record index 57100, `/Morphology/cell morphology/0/cell shape` contains `spiral-shaped`. Its owning reference 31033 resolves to the Barberán compilation. The further cross-reference 27363 has no matching entry among this record's five references. [Compilation DOI](https://doi.org/10.1128/mSphere.00237-17) |
| Compilation | Figshare v3 file 6994457, data row 4883, names HD-17, gives both collection accessions and codes the cell shape as `spirillum/corkscrew`. Its article DOI points to Jung, Lee and Yoon. The BacDive field inherits this classification, so the two sources provide a single line of support for the spiral assignment. [Original compilation file](https://figshare.com/ndownloader/files/6994457) |
| Primary description | The authors identify HD-17 as the type strain, KCTC 32178 and CCUG 63247. The results on printed p. 3160 and the species description on p. 3162 give the ring and horseshoe outlines. Neither passage provides a frequency for those forms. Supplementary Fig. S1 was cited but was unavailable for visual inspection. [Publisher](https://doi.org/10.1099/ijs.0.050161-0) · [PubMed 23435247](https://pubmed.ncbi.nlm.nih.gov/23435247/) |

The raw record contains four literal DOIs. Reference 31033 owns the compilation DOI. The primary DOI is also a distinct record-bibliography item at `/External links/literature/DOI`. The other two identify the LPSN database (reference 20215) and this BacDive record version. [LPSN database article](https://doi.org/10.1099/ijsem.0.004332) · [BacDive version DOI](https://doi.org/10.13145/bacdive134003.20240510.9)

## Original nonblind assessment

| Axis | Saved category | Scope |
| --- | --- | --- |
| Claim | `CONFLICTING_EVIDENCE` | The secondary category and primary morphology description differ for the same strain. The data leave the full range of individual-cell shapes open. |
| Literature | `PARTIAL` | The original assessor read the indexed primary abstract. It identifies the strain and both deposits and describes curvature. It does not establish successive turns or rigidity. |
| Relation | `CORRECT` | The assessor used KG-Microbe’s class-level taxon-to-phenotype convention. Strict Biolink 4.4.2 domain and range both fail for the released endpoint types. |
| Subject node | `CORRECT` | BacDive 134003, typed `OrganismTaxon`, identifies HD-17 through both deposits. Individual cells bear the observed outline. |
| Object node | `CORRECT` | The released `OntologyClass` and `PhenotypicQuality` identify the intended METPO class. Its explicit definition is empty. Its template cites OMP:0000124, a rigid spirillum under OMP:0000086. The citation establishes neither term equivalence nor rigidity in HD-17. [Versioned term comparison](https://github.com/CultureBotAI/EdgeMech/pull/400) |
| Source fidelity | `SUPPORTED` | The released category faithfully represents its immediate BacDive and compilation sources. The assessor did not establish historical execution from the frozen review inputs. |

At 01:57:15 UTC on December 10, the independent reviewer verified the six saved categories, source bindings and native completion. The earlier hold on the chronology of source preparation remains separate. The assessor's frozen inputs included the PubMed abstract. A separate M5 operator retrieved and reopened the six-page publisher PDF and checked physical pages 3 and 5 (printed pp. 3160 and 3162). That read corroborates the discrepancy and preserves the original assessor's abstract-only access. This case adds zero formal scientific, calibration or production credit.

| Private evidence | SHA-256 |
| --- | --- |
| Original assessment | `5affe27cf0305d6165db01efacd374b29fe9968272d5f26e115e65f18f4297ba` |
| Independent final | `be2383942c25d340700dbc099b69e7f4006ac8358c6ff2b0affa7a278fe3f4c6` |
| Six-page publisher PDF (315,061 bytes) | `bb9deda7d094ba58a3aa7c7ea48d8db78cbf427f1061150962916a0d562d3f93` |
| Separate M5 page readback | `fa3365a4ab386d3435a65239fa7cc933d4296781d5c84dc01f2b003bac664c2e` |

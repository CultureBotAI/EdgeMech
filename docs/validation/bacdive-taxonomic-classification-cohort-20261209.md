# BacDive classification references on release strain-to-taxon edges

The September release contains **251,003 eligible occurrences** from a `kgmicrobe.strain:` subject to a positive numeric `NCBITaxon:` object. A uniquely resolved reference on the raw classification object supplies a non-registry DOI or PMID for an exactly matching species name on **2,330 occurrences**. Every one of these also has an exact raw numeric assignment to the released taxon. The source attaches the reference to the classification object containing the name. No matching numeric assignment supplied its own literal DOI or PMID. Paper review and production credit remain zero for this cohort analysis. [Original classification pilot](https://github.com/CultureBotAI/EdgeMech/pull/354)

| Release and source correspondence | Eligible occurrences |
|---|---:|
| Exact numeric assignment and exact species label | 86,408 |
| Exact numeric assignment alone | 12,166 |
| Exact species label alone | 33 |
| Neither field matches | 774 |
| Direct BacDive subject with a different predicate or relation | 6 |
| Subject without a direct BacDive strain-ID spelling | 151,616 |
| **Total** | **251,003** |

All 99,381 occurrences in the first four groups match the canonical predicate, relation and BacDive primary source, one finalized producer row across all 13 columns, one retained raw strain record, and the release eligibility mask. The classification-name comparison requires a single released OrganismTaxon node. The numeric comparison checks matching raw taxon IDs, retaining the source matching level. Of 98,574 exact numeric correspondences, 93,754 are species-level, 3,467 strain-level and 1,353 subspecies-level. No occurrence in those four groups had duplicate matches for its target number or name. A submitted name or numeric mismatch remains for scientific assessment. Separately supplied collection-accession joins can be investigated for subjects without a direct BacDive ID. [Selected release scope](https://github.com/CultureBotAI/EdgeMech/pull/315)

| Identifiers reached through the classification object's own reference | Occurrences | Distinct identifiers |
|---|---:|---:|
| Non-registry DOI | 2,329 | 1,449 |
| PMID | 1,937 | 1,102 |
| LPSN registry DOI | 4,112 | 1 |

Among the 2,330 occurrences with a non-registry identifier, 1,936 had both a DOI and PMID, 393 had only a DOI and one had only a PMID. The two identifier namespaces can describe the same paper. Each retained link records its original owner and reference pointer, including multiplicity and unresolved references. The LPSN Registry identifier is `10.1099/ijsem.0.004332`. On the wider set of 99,381 canonical bound occurrences, 98,398 had that registry DOI somewhere in their source record, 19,621 had a catalogued bibliography DOI, and 99,381 had a BacDive record DOI. Those contexts overlap. Record-wide presence carries no attachment to the numeric assignment or species field. The generating raw version remains uncertified. [DOI source roles](https://github.com/CultureBotAI/EdgeMech/pull/308)

## Reproduction

Run `scripts/adhoc/profile_bacdive_taxonomy_sources_20261209.py` with `--kg` for the retained KG checkout, `--private` for the pinned scope and DOI catalog, `--out` for a private output directory, and `--phase canary` for ordinal 3,451,221. Run `scripts/adhoc/verify_bacdive_taxonomy_cohort_20261209.py` with the same paths and `--receipt` for the persisted verification. After canary readback, the writer accepts `--phase full` with a separate output directory. The local provenance streams preserve release occurrence IDs and source indices. The checker reopens the original release edges, release nodes, producer edges, and raw download. The catalog connection queries the exact bytes it authenticated. The original single-case entry point produced its previously frozen digest after the snapshot fix. [Catalog reader finding](https://github.com/CultureBotAI/EdgeMech/issues/387)

| Private receipt | SHA-256 |
|---|---|
| Original single-case receipt after snapshot fix | `2a5e245c435f1cd577416b822b01a99a992a16d0c0c37bf0885a861e2d86e872` |
| Cohort program on the single case | `59e48fbd5f0ad56835c3a6a6f986efc738572524c50619a9afaaebae88ec6c73` |
| Single-case member and source readback | `93f17390a0085ac860481cd9181275d84ec3bd03af41d422df862f36684d91b6` |
| Full occurrence and raw projection manifest | `c8472a5a60acb552d0ad100bf18905d025a4c3127cc0f104ab009f2357ba0ac8` |
| Full member and source readback | `7de3a75ab87ee73eaec84d156aad9f1a065ff8862bd506ed5e11b0a7c87c0b47` |

The final checker compares every selected record's full DOI inventory to the authenticated SQLite snapshot. It rebuilds reference-ID matches, literal DOI membership and typed PMID pointers from the original reference entries. It independently derives each occurrence's disposition before counting it. The regressions include shortened PMIDs, missing and substituted DOI keys, a substituted reference target, and two exchanged row dispositions whose aggregate counts would agree. [Bibliographic replay finding](https://github.com/CultureBotAI/EdgeMech/issues/391) · [Occurrence disposition finding](https://github.com/CultureBotAI/EdgeMech/issues/392)

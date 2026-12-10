# September RO:0002215 object ranges

Of **6,565,348 eligible original occurrences** carrying RO:0002215 in the relation column, **2,120,762 satisfy** the Biolink 4.4.2 `capable of` range, **4,298,011 fail** and **146,575 remain unresolved**. A further 455 physical rows were excluded by the frozen ontology mask. Each original contributes once, including repeated triples from the same or different sources. All eight contributing sources and 45 distinct predicate identifiers are retained in 93 source/predicate groups. [Source and predicate totals](by-source-predicate.tsv) · [Complete category-level counts, provenance and pilot](full.json)

| Primary knowledge source | Satisfies occurrent | Outside occurrent | Unresolved |
| --- | ---: | ---: | ---: |
| BacDive | 1,279,516 | 35,813 | 0 |
| Bergey manual | 2,519 | 0 | 0 |
| FAPROTAX | 10,688 | 0 | 0 |
| GTDB MetaTraits | 354,430 | 1,835,764 | 62,387 |
| Madin et al. | 6,644 | 62,023 | 0 |
| NCBI MetaTraits | 466,688 | 2,364,411 | 84,188 |
| MicrobeDecoder literature | 85 | 0 | 0 |
| VPI anaerobe manual | 192 | 0 | 0 |

All eligible object IDs resolve to exactly one physical node. There are zero missing or duplicate node resolutions. Of these occurrences, 1,120,174 have multiple category labels and 232,110 have an explicitly declared mixin among their labels. The reader considers every literal category and follows interleaved Biolink `is_a` and `mixins` paths. All 2,120,762 passes require a mixin path. The passing profiles are MolecularActivity (816,549), MolecularActivity|Protein (549,127), Procedure (449,568) and BiologicalProcess (305,518). For example, one eligible Madin environmental original targets a BiologicalProcess and passes through the occurrent mixin. [Verified single original](pilot.json)

The two unresolved profiles are `biolink:GrowthMedium` (77,882 occurrences) and `biolink:EnvironmentalMaterial|biolink:OntologyClass` (68,693). Each contains a label absent from the selected model class index. No other category on those nodes establishes occurrent ancestry. Across distinct object identifiers, 473 pass, 694 fail and three remain unresolved. This release check makes no proposed change for the passing or unresolved groups. A range pass for Procedure does not settle the distinct enzyme-range question on a signed native assay predicate. [Assay range tracking](https://github.com/CultureBotAI/EdgeMech/issues/564)

## Prior regional measurements and prioritization

| Disjoint prior scope | Pass | Fail | Unresolved | Total |
| --- | ---: | ---: | ---: | ---: |
| Signed ammonification (#667) | 0 | 137,794 | 0 | 137,794 |
| BacDive native relations (#580) | 1,279,516 | 35,813 | 0 | 1,315,329 |
| Outside both and the three checked zero intersections | 841,246 | **4,124,404** | 146,575 | **5,112,225** |

There are 6,427,554 additional occurrences beyond #667 alone. The BacDive intersection had already changed to its native signed relation in the retained October graph. It includes the 19,236 earlier opposed-well originals, so those add zero to the union. The signed Gram (#638), BacDive cell-shape and NCBI aerobic-percentage (#593) cohorts contribute zero intersections. This accounting deduplicates named regional measurements by their selection or exact original identity. It does not assert that every remaining original lacks a previous individual review. All scientific assessment and formal admission increments are zero. [BacDive release comparison](https://github.com/CultureBotAI/EdgeMech/pull/580) · [Opposed-well cohort](https://github.com/CultureBotAI/EdgeMech/pull/573) · [Ammonification audit](https://github.com/CultureBotAI/EdgeMech/pull/667)

The six largest uncovered failing combinations all have the single raw object category `biolink:ChemicalEntity`.

| Source | Native predicate and signed METPO label | Occurrences |
| --- | --- | ---: |
| NCBI MetaTraits | METPO:2000038, does not use for growth | 427,526 |
| NCBI MetaTraits | METPO:2000034, does not use as electron acceptor | 340,545 |
| GTDB MetaTraits | METPO:2000038, does not use for growth | 329,555 |
| GTDB MetaTraits | METPO:2000034, does not use as electron acceptor | 271,937 |
| NCBI MetaTraits | METPO:2000012, uses for growth | 254,084 |
| GTDB MetaTraits | METPO:2000012, uses for growth | 181,563 |

The June 12 METPO ontology gives the positive and negative growth-use predicates the same immediate parent, METPO:2000001, with a chemical range. The native predicate encodes the sign. The RO qualifier points to the Biolink slot for the ability to carry out a process or function. The 1,193,267 growth-use occurrences across all released category profiles retain these different meanings; the counts give no individual evidence verdict. These two source predicates are tracked separately from ammonification. Other source/predicate combinations require their own mapping and interpretation before a source change. [Growth-use issue](https://github.com/Knowledge-Graph-Hub/kg-microbe/issues/2172) · [Ammonification issue](https://github.com/Knowledge-Graph-Hub/kg-microbe/issues/2170)

## Reproduction

Run from the locked EdgeMech environment. Supply the KG checkout holding both frozen September members and model files, a KG checkout at the release base `1408e7099d039026d7611c240938d8e177753406`, the frozen eligibility directory and the five previous inputs at the SHA-256 pins in the aggregate. The reader verifies both entire member streams for the pilot and full comparison. It retains raw category cells, tests the literal relation column independently of the predicate and counts ranges only for eligible physical rows. The full run requires the enrolled, persisted pilot and reconstructs it from the complete read.

```bash
inputs=(--kg "$KG" --release-base "$KG_BASE" --scope "$SCOPE"
        --bacdive "$BACDIVE_580_FULL" --ammonification "$AMMONIFICATION_667_FULL"
        --shape "$SHAPE_OCCURRENCES" --gram "$SIGNED_GRAM_638_FULL_GZ" --aerobic "$AEROBIC_593_FULL")
dir=docs/validation/capable-relation-ranges-20261210
python scripts/adhoc/audit_capable_relation_ranges_20261210.py "${inputs[@]}" --out "$OUT/pilot.json"
cmp "$dir/pilot.json" "$OUT/pilot.json"
python scripts/adhoc/audit_capable_relation_ranges_20261210.py "${inputs[@]}" \
  --verified-canary "$OUT/pilot.json" --out "$OUT/full.json"
cmp "$dir/full.json" "$OUT/full.json"
jq -r -f scripts/adhoc/summarize_capable_relation_ranges_20261210.jq "$OUT/full.json" > "$OUT/by-source-predicate.tsv"
cmp "$dir/by-source-predicate.tsv" "$OUT/by-source-predicate.tsv"
```

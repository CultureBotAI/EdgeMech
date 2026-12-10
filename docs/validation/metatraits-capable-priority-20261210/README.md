# September MetaTraits chemical predicates carrying `capable of`

**2,180,505 eligible occurrences across 16 signed chemical families still fall outside the Biolink 4.4.2 `capable of` range after accounting for three producer PRs.** The frozen release has 4,200,175 confirmed range failures across the two MetaTraits producers. The other 2,019,670 belong to the ammonification, growth and electron-acceptor pairs addressed in producer code. All counts describe the 2026-09-29 release. [Source audit](../capable-relation-ranges-20261210/README.md) · [Full result with both source names, raw category cells and source pins](full.json)

| Actual object labels on remaining failures | Occurrences |
| --- | ---: |
| ChemicalEntity alone | 1,654,352 |
| ChemicalEntity with other labels | 406,658 |
| Other recognized category profiles outside the range | 119,495 |
| **Confirmed failures** | **2,180,505** |

Of the 119,495 other known failures, 119,491 have Food alone, two have AnatomicalEntity alone and two have AnatomicalEntity, EnvironmentalFeature and Food. Another 68,693 occurrences in the degradation family have the unresolved profile EnvironmentalMaterial plus OntologyClass. The two producers also contribute 77,882 unresolved GrowthMedium occurrences and 821,118 range passes on predicates outside the selected signed chemical parent.

| Primary source | Positive failures remaining | Negative failures remaining | Confirmed failures remaining | Unresolved within selected families |
| --- | ---: | ---: | ---: | ---: |
| NCBI MetaTraits | 158,100 | 1,065,041 | 1,223,141 | 38,176 |
| GTDB MetaTraits | 114,837 | 842,527 | 957,364 | 30,517 |

## Priority by family

Hydrolysis accounts for the most confirmed failures. Of its 119,293 other known targets, 119,292 have Food alone and one has Food alongside AnatomicalEntity and EnvironmentalFeature. Oxidation in darkness offers a narrower first producer test with 275,385 confirmed failures and ChemicalEntity as the sole object label throughout. Degradation requires a separate disposition for its unresolved targets.

| Remaining family | Positive failures | Negative failures | Confirmed failures | Other known failures included | Additional unresolved |
| --- | ---: | ---: | ---: | ---: | ---: |
| Hydrolysis | 136,749 | 296,578 | 433,327 | 119,293 | 0 |
| Degradation | 10,652 | 405,620 | 416,272 | 162 | 68,693 |
| Oxidation in darkness | 3,411 | 271,974 | 275,385 | 0 | 0 |
| Oxidation | 27,754 | 240,191 | 267,945 | 1 | 0 |
| Reduction | 24,188 | 233,721 | 257,909 | 0 | 0 |
| Denitrification | 3,000 | 203,327 | 206,327 | 0 | 0 |
| Respiration | 4,045 | 135,327 | 139,372 | 0 | 0 |
| Carbon source | 32,612 | 73,113 | 105,725 | 16 | 0 |
| Fermentation | 29,270 | 46,053 | 75,323 | 3 | 0 |
| Energy source | 545 | 1,225 | 1,770 | 4 | 0 |
| Nitrogen source | 394 | 163 | 557 | 6 | 0 |
| Electron donor | 281 | 246 | 527 | 2 | 0 |
| Required for growth | 8 | 27 | 35 | 8 | 0 |
| Aerobic catabolization | 18 | 1 | 19 | 0 | 0 |
| Anaerobic catabolization | 8 | 0 | 8 | 0 | 0 |
| Sulfur source | 2 | 2 | 4 | 0 | 0 |

| Pair addressed in producer code | Positive failures in frozen release | Negative failures in frozen release | Total |
| --- | ---: | ---: | ---: |
| Growth, [KG-Microbe #2173](https://github.com/Knowledge-Graph-Hub/kg-microbe/pull/2173) | 435,825 | 757,442 | 1,193,267 |
| Electron acceptor, [KG-Microbe #2181](https://github.com/Knowledge-Graph-Hub/kg-microbe/pull/2181) | 7,246 | 681,363 | 688,609 |
| Ammonification, [KG-Microbe #2171](https://github.com/Knowledge-Graph-Hub/kg-microbe/pull/2171) | 334 | 137,460 | 137,794 |

## Selection and reproduction

Each eligible physical edge carrying RO:0002215 in the relation column contributes one occurrence. Repeated triples retain their multiplicity. The two primary sources are `infores:metatraits` and `infores:gtdb-metatraits`. A property qualifies when its source row is an OWL object property, its literal parent label matches METPO:2000001 (organism interacts with chemical), and its assay outcome is + or −. That parent declares a chemical entity range. The sign and shared related synonym in the template pair the native identifiers. The actual released object labels and range status come from #669. A producer PR indicates which pair its code addresses. Verification in a regenerated release and scientific review of individual organisms are separate work. This structural audit adds zero scientific assessments and zero formal credits.

The frozen KG-Microbe #2181 file `data/raw/metpo-properties.tsv` and the release-tagged public template both matched SHA-256 `8ef8929f3f8d3ed61ba41f062548a3d4d2e058932c522b7ddb3a01d1e06cef63`. The #669 input SHA-256 is `ed32acc8229ecd25c18be0ec81c1ebed1e51152ce242469c947fef9448c04bfb`. [METPO source table](https://raw.githubusercontent.com/berkeleybop/metpo/refs/tags/2026-06-12/src/templates/metpo-properties.tsv) · [Frozen #669 release aggregate](../capable-relation-ranges-20261210/full.json)

From the repository root, set `properties` to the downloaded or retained template path and `out` to an output directory. Run the one-predicate control, check its saved file, then run the full scope.

```bash
audit=scripts/adhoc/prioritize_metatraits_capable_20261210.py
ranges=docs/validation/capable-relation-ranges-20261210/full.json
uv run --frozen python "$audit" --ranges "$ranges" --properties "$properties" --out "$out/pilot.json"
shasum -a 256 "$out/pilot.json"
uv run --frozen python "$audit" --ranges "$ranges" --properties "$properties" --verified-canary "$out/pilot.json" --out "$out/full.json"
shasum -a 256 "$out/full.json"
```

The canary selects the negative degradation predicate METPO:2000033 across both sources. It reopens 473,576 occurrences, including 405,620 confirmed failures and 67,956 unresolved. It exercises chemical-only, mixed chemical and other known profiles. The full run matches the complete canary bytes before expanding to all families. The canary SHA-256 is `55a156a47d3ee8eacc4c187ce38ac484d719f71cf212686fd4f9b2c24a7749c5`. The full SHA-256 is `cd88315e5f31c28708f4fe916347c55a87f2eb8753fbb4126b4aa53d838c2009`. [Saved canary](pilot.json)

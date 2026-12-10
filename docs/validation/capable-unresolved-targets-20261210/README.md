# Objects outside the selected Biolink vocabulary in #669

The three unresolved object identifiers in the September `RO:0002215` census denote plastic or one of two generic culture media. Their source identities and the signed native predicates are known. The Biolink 4.4.2 category-only result remains **UNKNOWN** on all 146,575 eligible occurrences.

| Released object | NCBI MetaTraits | GTDB MetaTraits | Total |
| --- | ---: | ---: | ---: |
| ENVO:06105101, plastic | 38,176 | 30,517 | 68,693 |
| kgmicrobe.medium:blood_agar | 34,047 | 24,358 | 58,405 |
| kgmicrobe.medium:macconkey_agar | 11,965 | 7,512 | 19,477 |

Plastic has the released category cell `biolink:EnvironmentalMaterial|biolink:OntologyClass`. In the June 26 ENVO source used for the September build, `ENVO:06105101` has direct parent `ENVO:00010483` (environmental material), whose own direct parent is `BFO:0000040` (material entity). The signed native degradation predicates concern a material substrate. Of the selected originals, 737 use `METPO:2000007` (degrades) and 67,956 use `METPO:2000033` (does not degrade). [ENVO term](https://purl.obolibrary.org/obo/ENVO_06105101)

Both remaining identifiers have the literal category `biolink:GrowthMedium`. The source mapping uses `skos:closeMatch` to two generic local medium nodes. The predicate `METPO:2000517` (grows in) explicitly ranges over growth medium. The project model-review checker accepts GrowthMedium as a native extension and EnvironmentalMaterial as legacy ENVO/OAK output. Its accepted names establish no Biolink occurrent ancestry. The existing MICRO issue concerns a different family of medium classes. The cutoff establishes neither a recipe nor an individual organism claim. [September mapping](https://github.com/Knowledge-Graph-Hub/kg-microbe/blob/1408e7099d039026d7611c240938d8e177753406/mappings/canonical/phenotype_mappings.tsv) · [Project category policy](https://github.com/Knowledge-Graph-Hub/kg-microbe/blob/1408e7099d039026d7611c240938d8e177753406/.claude/skills/kg-model-review/kg_model_review.py) · [MICRO scope](https://github.com/Knowledge-Graph-Hub/kg-microbe/issues/1429)

One environmental control authenticated the September edge and node members, the eligibility mask, the mapping rows and the ENVO release. Its saved projection is reproduced in the complete result. The exact target closure reproduces all six strict-unknown source/predicate/category groups and zero excluded occurrences. Zero new scientific assessments. [One target](plastic.json) · [All three targets](three.json)

```bash
dir=docs/validation/capable-unresolved-targets-20261210
inputs=(--kg "$KG" --base "$KG_BASE" --scope "$SCOPE"
        --prior docs/validation/capable-relation-ranges-20261210/full.json)
python scripts/adhoc/check_capable_unresolved_targets_20261210.py "${inputs[@]}" --output "$OUT/plastic.json"
cmp "$dir/plastic.json" "$OUT/plastic.json"
python scripts/adhoc/check_capable_unresolved_targets_20261210.py "${inputs[@]}" --canary "$OUT/plastic.json" --output "$OUT/three.json"
cmp "$dir/three.json" "$OUT/three.json"
```

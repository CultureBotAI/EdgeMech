# Modeling the rod-shape observation for BacDive 140893

KG-Microbe's release-base domain/range checker accepts row 4,421,356 under its documented convention for taxon-to-phenotype assertions. Strict Biolink 4.4.2 rejects both ends of the same edge. The preparatory relation judgment `INCORRECT` describes strict conformance. The type-strain morphology has independent literature support, and the misspelled strain label has a separate producer correction. [Project convention](https://github.com/Knowledge-Graph-Hub/kg-microbe/blob/1408e7099d039026d7611c240938d8e177753406/docs/SEMANTIC_MODEL_DECISIONS_20260914.md#explicit-class-level-conventions-643644) · [Scientific preparation](bacdive-140893-cell-shape-20261209.yaml) · [Producer correction](https://github.com/Knowledge-Graph-Hub/kg-microbe/pull/2027)

The replay verifies the three-file schema digest and configures the local model and predicate map. The checker reports two endpoint allowances on one constrained edge. Its examples identify the `biolink:OrganismTaxon` subject and the object's `biolink:OntologyClass` mixin. The object also carries `biolink:PhenotypicQuality`. The separate INFO summary counts one constrained edge. [Replayed result](bacdive-140893-project-convention-20261209.json) · [Release-base checker](https://github.com/Knowledge-Graph-Hub/kg-microbe/blob/1408e7099d039026d7611c240938d8e177753406/.claude/skills/kg-model-review/kg_model_review.py#L224) · [Modeling issue](https://github.com/CultureBotAI/EdgeMech/issues/349)

From EdgeMech, use the KG-Microbe Python environment with the retained release in `KG_MICROBE` and a checkout of `1408e7099d039026d7611c240938d8e177753406` in `RELEASE_BASE`.

```sh
PYTHONPATH="$RELEASE_BASE" python scripts/adhoc/replay_bacdive_140893_house_rule_20261209.py \
  --kg "$KG_MICROBE" --release-base "$RELEASE_BASE"
```

| Representation | Fit against the exact released nodes | Meaning and constraints |
| --- | --- | --- |
| `has phenotype` | The strain is an OrganismTaxon under NamedThing. It falls outside BiologicalEntity. The rod-shape term is an OntologyClass and a PhenotypicQuality under OrganismAttribute. Both categories fall outside PhenotypicFeature. | This predicate exactly maps to the released RO:0002200. KG-Microbe explicitly permits the class-level assertion for this taxon and METPO endpoint. |
| `has attribute` | The strain inherits Entity. The rod-shape term inherits Attribute through PhenotypicQuality. Attribute also supplies the OntologyClass mixin. | Entity declares this property. Its exact mapping is SIO:000008. Biolink describes Association.predicate as coming from the `related to` hierarchy, which excludes this property. Asserting a general attribute would lose the explicit phenotype predicate. |
| `related to` | Both endpoints inherit NamedThing. | This generic, symmetric edge loses the phenotype relationship and the direction of attribution. |

The schema has no descendant slots of `has phenotype` or `has attribute`. Of the slots explicitly ranging over Attribute, OrganismAttribute or PhenotypicQuality, only `has attribute` appears. These results include transitive `is_a` and mixins. [Biolink 4.4.2 schema](https://github.com/biolink/biolink-model/blob/v4.4.2/biolink-model.yaml) · [BacDive producer at the release-base commit](https://github.com/Knowledge-Graph-Hub/kg-microbe/blob/1408e7099d039026d7611c240938d8e177753406/kg_microbe/transform_utils/bacdive/bacdive.py#L1424-L1483) · [KG-Microbe revalidation](https://github.com/Knowledge-Graph-Hub/kg-microbe/blob/1408e7099d039026d7611c240938d8e177753406/docs/BIOLINK_4_4_2_REVALIDATION.md#taxon-hierarchy-convention)

For this case the model owner could attach a distinct observation attribute to the strain using its inherited `has attribute` property. Its required `has attribute type` could point to cell shape (METPO:1000666), and its `has qualitative value` could point to rod shaped (METPO:1000681). The parent class is present in the pinned METPO edition. The released rod-shape node itself has a blank `has_attribute_type` field. Keeping the term as the value preserves the distinction between the reusable ontology class and this strain's observation. Any serialization must preserve the BacDive field reference, DOI, and link to the original occurrence. RO:0002200 can be retained as the historical relation in provenance. [METPO release](https://w3id.org/metpo/releases/2026-06-12/metpo.json)

Strict use of `has phenotype` would require a BiologicalEntity bearer and a PhenotypicFeature for its observed rod-shaped cells, with evidence linking them to the strain and quality. The source-preparation replay grants zero scientific, calibration or production credit.

The single-case checker `scripts/adhoc/check_bacdive_140893_shape_model_20261209.py --kg <kg-microbe> --output <private-receipt.json>` verifies the complete edge and node members, the release's three-file schema fingerprint, and the pinned METPO graph. The independently reopened result for the original occurrence had SHA-256 `e6ba8262d4459f3105cdc06497d9312f99937aeecb2e7b4aab44026f05859323`.

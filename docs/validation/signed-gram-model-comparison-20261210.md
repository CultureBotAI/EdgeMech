# Model comparison for 15,615 September BacDive Gram assertions

All 15,615 positive or negative Gram assertions have a resolvable subject and object. All fail both endpoint requirements of Biolink 4.4.2 `has phenotype`. All qualify for the KG-Microbe class-level convention on both endpoints. The two results answer different questions about the same released representation. The audit adds zero individual assessments, scientific calibration or production admissions. [Original signed cohort and scope](https://github.com/CultureBotAI/EdgeMech/pull/607) · [September project rule](https://github.com/Knowledge-Graph-Hub/kg-microbe/blob/1408e7099d039026d7611c240938d8e177753406/docs/SEMANTIC_MODEL_DECISIONS_20260914.md#explicit-class-level-conventions-643644)

| September original occurrences | Eligible rows | Pass strict domain | Pass strict range | Meet both project allowances | Endpoint result unknown |
| --- | ---: | ---: | ---: | ---: | ---: |
| Gram positive | 6,320 | 0 | 0 | 6,320 | 0 |
| Gram negative | 9,295 | 0 | 0 | 9,295 | 0 |
| Total | 15,615 | 0 | 0 | 15,615 | 0 |

The denominator uses the original `infores:bacdive` strain edges with `biolink:has_phenotype` and either signed object. Each of the 15,565 distinct subjects and both signed objects occurred once in the complete September node member. Fifty subjects have both an explicit positive and a separate negative assertion. Each occurrence retains its ordinal and row hash. Gram-variable rows are outside this population. A structural result alone leaves open which sign an isolate or source supports. [Original polarity and multiplicity counts](https://github.com/CultureBotAI/EdgeMech/pull/607)

The released strain category is `OrganismTaxon`, which descends from `NamedThing`. The slot requires `BiologicalEntity` as its domain. Both Gram object nodes carry `OntologyClass|PhenotypicQuality`; neither category inherits the required `PhenotypicFeature` range. Every row carries `RO:0002200`, an exact mapping of the slot. The project permits a taxon to bear a phenotype represented by a suitably typed METPO, PATO or OMP class. The audit applied the original release-base allowance to each endpoint of each occurrence. The manifest identifies a dirty generating checkout. The checked-in policy is a comparison authority and the audit has no per-edge record of its execution during the original build. [Biolink 4.4.2](https://github.com/biolink/biolink-model/blob/v4.4.2/biolink-model.yaml) · [Project predicate and endpoint checks](https://github.com/Knowledge-Graph-Hub/kg-microbe/blob/1408e7099d039026d7611c240938d8e177753406/.claude/skills/kg-model-review/kg_model_review.py#L224)

The frozen METPO graph gives both signed terms (`1000698` and `1000699`) a single asserted `is_a` path through *gram stain* (`1000697`), *phenotype* (`1000059`) and *quality* (`1000188`). Its separate *biological process* class (`1000630`) occurs on neither path. The assertion associates a strain with the observed staining quality. It does not describe execution of a staining procedure or assert a biological process. The path comparison uses the supplied METPO graph and asserted edges. [METPO 2026-06-12 release](https://w3id.org/metpo/releases/2026-06-12/metpo.json)

## Comparison with the five recent independent reviews

Three of #613's five originals belong to this signed population (3,436,123, 4,391,460 and 6,946,173). Their authors marked the relation correct using the project convention and documented the two strict type mismatches. The other two (4,407,370 and 4,442,240) target *rod shaped*. Their recorded relation judgments also agree with the class-level comparison. All five authors judged the claim supported as stated. One Gram assessment (3,436,123) retained an unassessable source-fidelity judgment. These observations describe the five selected original assessments; they do not estimate biological accuracy for the other rows. [Five-case assessment and independent readback](https://github.com/CultureBotAI/EdgeMech/pull/613)

An earlier check established the strict and project results for one different rod-shape assertion. The broader shape checks and #607 polarity count address different populations or questions. This audit reuses the #607 roster definition, anchors its comparison with the immutable #613 ledger, and evaluates all original subjects and both signed term rows. [Earlier single-case model comparison](https://github.com/CultureBotAI/EdgeMech/blob/bdef39d3000b1dafe5b1ede8789592b6b5fef46b/docs/reviews/bacdive-140893-phenotype-model-20261209.md) · [Earlier individual relation judgments](https://github.com/CultureBotAI/EdgeMech/pull/508)

## Reproduce the private result

Use the locked EdgeMech Python environment, the archived KG data checkout, the KG release-base checker at `1408e7099d039026d7611c240938d8e177753406`, the accepted #607 full JSON and the #613 five-case ledger. Set `OUT` to a private output directory. Both runs verify the complete original edge and node members against the pinned September manifest. The first evaluates only original 3,436,123. The second reprojects this exact case and requires the first result to match before writing the full output. Each occurrence points to its original edge identity and its physical endpoint records. Missing or ambiguous nodes carry an unknown type result.

```bash
set -eu
args=(--kg "$KG" --release-base "$RELEASE_BASE" --cohort "$COHORT_607" --ledger "$LEDGER_613")
script=scripts/adhoc/compare_signed_gram_models_20261210.py
python "$script" "${args[@]}" --output "$OUT/canary.json.gz"
printf '%s  %s\n' b78aec7ac141e25ca58eb49cc145a87d47348ffcf8aa97c59829da82a71b1f10 "$OUT/canary.json.gz" | shasum -a 256 -c -
python "$script" "${args[@]}" --verified-canary "$OUT/canary.json.gz" --output "$OUT/full.json.gz"
printf '%s  %s\n' abe5889f836c554a3912c523179acae2bc4333f15e0df5bac0aa088ce2d52eb1 "$OUT/full.json.gz" | shasum -a 256 -c -
```

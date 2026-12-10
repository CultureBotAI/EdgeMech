# Signed MetaTraits ammonification relations in the September 29 release

All 137,794 eligible occurrences of METPO:2000603 and METPO:2000604 have one organism-taxon subject, one chemical-entity object and RO:0002215 in the relation column. Each endpoint resolves to exactly one physical node with the single indicated Biolink category. The subject satisfies the projected relation’s domain. Zero targets belong to its required occurrent range. The selection found zero excluded occurrences of these predicates. [Aggregate receipt](full.json)

| Primary knowledge source | Ammonifies | Does not ammonify | Total |
| --- | ---: | ---: | ---: |
| NCBI MetaTraits (`infores:metatraits`) | 218 | 76,441 | 76,659 |
| GTDB MetaTraits (`infores:gtdb-metatraits`) | 116 | 61,019 | 61,135 |
| Total | 334 | 137,460 | 137,794 |

For data ordinal 7,900, physical line 7,901 connects *Ancylobacter aquaticus* (NCBITaxon:100, OrganismTaxon) to nitrite (CHEBI:16301, ChemicalEntity) through the signed native predicate METPO:2000604. The June 12 METPO ontology places both signed properties under METPO:2000001, “organism interacts with chemical,” with a microbe domain and a chemical entity range. The example and aggregate report contain no individual biological adjudication. [Single-original receipt](pilot.json)

The clean KG September base maps both properties to `biolink:capable_of` and maps that projection to RO:0002215. The actual merged rows carry the native METPO predicate and that RO qualifier. Biolink 4.4.2 gives `capable of` a named thing domain and an occurrent range, and lists RO:0002215 as an exact mapping. The native parent range explains why a chemical can be appropriate for the native predicate even when the RO qualifier fails. This comparison preserves the signs, source and released endpoint categories. The September manifest identifies a dirty generating checkout. The pinned clean source establishes the mapping convention, and the released rows establish what was emitted. [KG source mapping](https://github.com/Knowledge-Graph-Hub/kg-microbe/blob/1408e7099d039026d7611c240938d8e177753406/kg_microbe/utils/metpo_predicates.py) · [Upstream tracking issue](https://github.com/Knowledge-Graph-Hub/kg-microbe/issues/2170)

## Reproduction

Use the locked EdgeMech Python environment. Set `KG` to the checkout containing the September 29 merged members and raw schema files, `BASE` to the clean KG source at `1408e7099d039026d7611c240938d8e177753406`, `SCOPE` to the independently verified September eligibility directory, and `OUT` to an empty output directory. Both commands authenticate every byte of the edge and node members. The second verifies the saved pilot hash and reproduces its complete contents from the full comparison. Multiplicity counts by physical data ordinal. Missing nodes, duplicate resolutions, unknown model classes, multi-category targets, and alternative relation values have distinct representations in the aggregate.

```sh
python scripts/adhoc/audit_ammonification_relation_20261210.py \
  --kg "$KG" --release-base "$BASE" --scope "$SCOPE" --out "$OUT/pilot.json"
cmp "$OUT/pilot.json" docs/validation/ammonification-relations-20261210/pilot.json
python scripts/adhoc/audit_ammonification_relation_20261210.py \
  --kg "$KG" --release-base "$BASE" --scope "$SCOPE" \
  --verified-canary "$OUT/pilot.json" --out "$OUT/full.json"
cmp "$OUT/full.json" docs/validation/ammonification-relations-20261210/full.json
```

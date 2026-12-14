# Native replay of the September plantarum cell-shape field

The corrected KG-Microbe producer emitted one rod-shaped observation with 98.57% support for *Lactiplantibacillus plantarum*. The September graph had assigned 0.0% to generic cell shape on original occurrence 649,340. This one-field run verifies the producer correction for that occurrence. The prospective scientific review and the all-source release check remain open. [Original assessment](https://github.com/CultureBotAI/EdgeMech/pull/474) · [Successor-release criteria](https://github.com/CultureBotAI/EdgeMech/issues/480)

| Field | September release | Corrected producer output |
| --- | --- | --- |
| Subject | `NCBITaxon:1590` | `NCBITaxon:1590`, *Lactiplantibacillus plantarum* |
| Predicate and relation | `biolink:has_phenotype`, `RO:0002200` | `biolink:has_phenotype`, `RO:0002200` |
| Object | `METPO:1000666`, cell shape | `METPO:1000681`, rod shaped |
| Support | 0.0% | 98.57% |
| Source | `infores:metatraits` | `infores:metatraits` |

The historical species summary reports 70 observations across four databases, with 98.57% rod-shaped and 1.43% oval-shaped. The producer emits the majority value. The minority remains in the source readback. The native output declares the subject as `biolink:OrganismTaxon` and the object as `biolink:PhenotypicQuality`. The prior strict Biolink finding about the domain and range of `has_phenotype` still applies to these emitted categories. The source percentage describes the collected observations. The separately located microscopy paper documents wild-type rod morphology and supplies no estimate of those percentages. [Generating input and transform provenance](https://github.com/CultureBotAI/EdgeMech/pull/473) · [Original six-axis assessment](https://github.com/CultureBotAI/EdgeMech/pull/474) · [Microscopy study](https://doi.org/10.3389/fmicb.2019.00713)

## Reproduce the producer output

Use the KG-Microbe project Python environment with revision `eea874265c1a08d02aa84ed55f61350b30eb4407` and the retained September data. Pass an unused directory under private scratch for each run. The program checks the archived release manifest and original row, authenticates all 915,078,003 bytes of the species summary, and extracts field `/summaries/154` from line 25,023. It supplies the exact original taxon label row and local METPO files to the native serial producer. This tests one original field in isolation. Aggregation across other source fields and the all-source graph merge require separate runs. [Reproduction program](../../scripts/adhoc/replay_plantarum_shape_candidate_20261209.py) · [KG-Microbe correction](https://github.com/Knowledge-Graph-Hub/kg-microbe/pull/1849)

```sh
"$KG_PYTHON" scripts/adhoc/replay_plantarum_shape_candidate_20261209.py \
    --kg "$KG" --new-run-directory "$RUN"
shasum -a 256 "$RUN/producer/metatraits/edges.tsv" "$RUN/producer/metatraits/nodes.tsv"
```

The edge TSV is 229 bytes, SHA-256 `2b37dc258a50bc0a8873985ec9ec4b855f810c91e2754ac3d0d883895ae014b4`. The two-node TSV is 239 bytes, SHA-256 `261f05ed03a37681b033f57ab6d09a378edf460183564eeff31b2cf0246e3fd3`.

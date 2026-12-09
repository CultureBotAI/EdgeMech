# Type-strain assembly at September release ordinal 8,143,194

The September graph links LPSN species 12054, *Methylocystis parva*, to RefSeq assembly GCF_027571405.1 with `biolink:close_match`. The genome comes from OBBP, the species’ type strain. Biolink 4.4.2 defines a symmetric mapping between terms with similar meanings. A species and a genome from one of its strains have different referents. [LPSN species and type strain](https://lpsn.dsmz.de/species/methylocystis-parva) · [RefSeq identity](https://www.ncbi.nlm.nih.gov/datasets/genome/GCF_027571405.1/) · [Frozen Biolink model](https://github.com/biolink/biolink-model/blob/v4.4.2/biolink-model.yaml)

The primary announcement explicitly identifies OBBP. Its Data availability section lists GenBank CP092968, CP092969 and CP092970 and identifies the first version. The NCBI assembly report pairs GCA_027571405.1 with GCF_027571405.1 and maps the three GenBank components, each at version .1, to their NZ_ RefSeq counterparts. The record-level BacDive citation 10.1099/ijsem.0.004332 describes LPSN. The BacDive record DOI identifies that database record. Neither supplies the primary genome observation. [Primary announcement](https://doi.org/10.1128/mra.00076-23) · [NCBI component table](https://ftp.ncbi.nlm.nih.gov/genomes/all/GCF/027/571/405/GCF_027571405.1_ASM2757140v1/GCF_027571405.1_ASM2757140v1_assembly_report.txt) · [Database paper](https://doi.org/10.1099/ijsem.0.004332)

| Nonblind assessment | Category | Basis |
| --- | --- | --- |
| Claim as modeled | CONTRADICTED_AS_STATED | The concepts represent a species and an assembly from its type strain. The biological association is established. |
| Literature | PARTIAL | The primary announcement and assembly report establish the assembly’s origin. They provide no assertion of semantic near-equivalence. |
| Relation | INCORRECT | The required relationship is directional from assembly to taxon. |
| Subject node | CORRECT | The LPSN record names a species represented as an OrganismTaxon. |
| Object node | CORRECT | The Genome node names and describes the specific complete RefSeq assembly and records its paired GenBank accession. |
| Source fidelity | SUPPORTED | MicrobeDecoder record 10,902 supplies both original identifiers. Its separate GTDB species cell says *monacha*. The historical transform assigned the symmetric predicate. |

The September 29 decision required retaining this particular accession. The complete original row is eligible and is absent from the four prior historical inventories, the ten named October taxonomy occurrences and both previously confirmed substrate corrections. Its one historical increment raises the verified minimum from 487 to **488**. The separate GTDB subclass occurrence corroborates taxonomy and adds zero. This December assessment belongs to the later re-review stratum and adds zero scientific, calibration, production or further historical credit. [Original decision](https://github.com/Knowledge-Graph-Hub/kg-microbe/issues/1224#issuecomment-5885443456) · [Prior 487](https://github.com/CultureBotAI/EdgeMech/pull/422)

The retained October 18 canonical build contains one edge for the exact endpoint pair, in either direction: ordinal 16,765,867, assembly `biolink:in_taxon` species, with relation `RO:0002162`. The previous orientation occurs zero times. The complete edge member was hashed and searched on M5. The local replay checks the resulting line and bounds against the retained scan receipt. The generating checkout reported `bcfa6bf5b-dirty`; public graph-release publication remains unverified. [Producer change](https://github.com/Knowledge-Graph-Hub/kg-microbe/commit/bcfa6bf5bfaa5fca23063fd1483d9fcbcb58a977) · [Existing modeling issue](https://github.com/Knowledge-Graph-Hub/kg-microbe/issues/1433)

## Replay

Use the EdgeMech environment and the private frozen inputs. `KG` is the retained KG checkout with its September merge and source archives. The historical replay needs the public decision, frozen KG and four historical inputs under `EVIDENCE`: the selected scope, four-inventory index, October named taxonomy rows and the history-only 487 baseline from #422.

```sh
gh api repos/Knowledge-Graph-Hub/kg-microbe/issues/comments/5885443456 > "$SOURCES/public-decision.json"
python scripts/adhoc/trace_historical_microbedecoder_assembly_20261209.py \
  --kg "$KG" --evidence "$EVIDENCE" --decision-file "$SOURCES/public-decision.json" --output "$SOURCES/history-only.json"
```

The history-only baseline is `alpha-glucosidase-7526/history-alone/two-case-historical.json` under `EVIDENCE`. Its receipt for the new minimum of 488 has SHA-256 `5aa2b18e65eb4c16a36a5ce58db1bb9e68d168620346db458f1c0226d7f19abb`. To reproduce the earlier receipt, pass the original #422 overlay with `--corrections`. Both input generations must match their registered SHA-256 and the same historical content. They differ in their format and the hashes identifying individual case packets. [Historical baseline](https://github.com/CultureBotAI/EdgeMech/pull/422)

The separate December assessment uses the original CC BY 4.0 PMC OAI response, NCBI metadata reports, the BacDive citation-route receipt and the October graph scan. The OAI response timestamp can change on retrieval. The retained XML SHA-256 is `9fd5b3c34f040101e6323dcf557eb0c838141687ccb8924b279560e931cb9151`. [BacDive citation route](https://github.com/CultureBotAI/EdgeMech/pull/424)

```sh
python scripts/adhoc/assess_microbedecoder_assembly_8143194_20261209.py \
  --graph "$KG/data/merged/20260929" --model "$BIOLINK_442" --sources "$SOURCES" \
  --bibliography "$STRAIN_ROUTE" --october "$OCTOBER_EXTRACT" \
  --history "$SOURCES/history-only.json" --output "$SOURCES/provisional-independent-history.json"
```

The provisional receipt from the history-only path has SHA-256 `9af63f4e574404db4e833a1282181ccbdb9f9d3a0744c51f07bc8c6f9655f0d8`. For the earlier input generation the historical and provisional hashes are `94e34c58c5f66864a9673cac9fb6b784baf78d139503f5035b90c0b46adf250b` and `101dc20e308412e19806910172527423824f27bce7956e2d742dc9c674e26739`. Both paths preserve the same evidence, counts, six categories and zero credits. Each output records the digest of the historical predecessor actually supplied. Individual receipts and original sources are kept in the private evidence directory.

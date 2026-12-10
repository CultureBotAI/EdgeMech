# Published strain overlap for the two *Oenococcus oeni* growth edges

**37 of the 41 strains tested by Cibrario et al. have a genome accession that can be matched to a December 10 MetaTraits prediction.** For these 37 matched strains, all lactose predictions were positive and none grew on lactose in the study. All 37 L-rhamnose predictions were negative and none grew on L-rhamnose. This establishes a discrepancy for the same identified strains under the study conditions. [Cibrario et al., Table 1 and p. 5](https://doi.org/10.1186/s12864-016-3338-2) · [MetaTraits source table](https://metatraits.embl.de/taxon?query=Oenococcus+oeni&rank=species&taxonomy=ncbi)

| Step | Result |
| --- | --- |
| Read the genome-accession column of Table 1, printed p. 4 | 41 distinct accessions |
| Identify the inputs shared by the two MetaTraits prediction tables | 119 proGenomes3 assemblies and 14 SPIREv1 genome records |
| Request NCBI metadata for the 119 named GenBank assembly accessions | 118 exact assembly versions returned, each with the BioSample named by MetaTraits. The response omitted `GCA_000769675.1`. |
| Match the printed genome accession to the NCBI WGS master accession | 36 distinct experimental panel members |
| Check the complete PSU-1 chromosome by its separate NCBI sequence report | One additional member. GenBank chromosome `CP000411.1` belongs to assembly `GCA_000014385.1`, BioSample `SAMN02598484`. |

For example, the printed WGS accession `AJTP00000000` matches assembly `GCA_000309445.1` and BioSample `SAMN02471116`. The comparison uses exact accession identities after removing the version suffix of a WGS master or chromosome. A second assembly with a similar strain name adds no match on that basis. Four printed accessions remain unlinked by this method: `ACSE00000000`, `ALAF00000000`, `ALAH00000000`, and `AAUV00000000`. The 14 SPIREv1 entries have separate identifiers and were outside the GenBank assembly lookup. [NCBI assembly report](https://www.ncbi.nlm.nih.gov/datasets/genome/GCA_000309445.1/) · [PSU-1 sequence metadata](https://api.ncbi.nlm.nih.gov/datasets/v2/genome/accession/GCA_000014385.1/sequence_reports?page_size=20)

The September NCBI edges 295128 (lactose) and 295096 (L-rhamnose) reproduce the current group counts and percentages. Their source summaries omit accessions, so the historical membership of the 133-record group remains unverified. Report the observed growth result for the tested panel, the predicted fraction for the genome group, and the evidence method for each. These lookups add no scientific or production credit to the edge census. [Evidence issue](https://github.com/CultureBotAI/EdgeMech/issues/683) · [Producer evidence-label issue](https://github.com/Knowledge-Graph-Hub/kg-microbe/issues/2174)

## Reproduction

The comparison script reads the pinned publisher PDF and both saved MetaTraits responses. With `--fetch` it requests assembly metadata. Without that option it reopens the saved NCBI response. Supply the separate pinned chromosome report with `--psu1-sequence-report`. The first single-record request and its offline replay confirmed the correct BioSample and a WGS master outside the paper's panel. The complete response had SHA-256 `ca8578af778947b7631004a65455c5ad38d11539d6994e5602354fff143d0c39`. The PSU-1 report had digest `08a9190003c4e93dcebaf7c4bdca0dfbd34744dd099841848a780bd6746975bc`. The combined result had digest `0fefab92ccf4a05147b9a03bd4e4ae97f9549a738c5ac1f67534879479a836bf`. [Comparison script](../../scripts/adhoc/crosswalk_oeni_growth_panel_20261210.py) · [NCBI metadata documentation](https://www.ncbi.nlm.nih.gov/datasets/docs/v2/how-tos/genomes/get-genome-metadata/)

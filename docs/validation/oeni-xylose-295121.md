# D-xylose growth varies among *Oenococcus oeni* strains

The September NCBI MetaTraits edge 295121 assigns a negative growth relation (`METPO:2000038`) between *O. oeni* (`NCBITaxon:1247`, OrganismTaxon) and D-xylose (`CHEBI:65327`, ChemicalEntity). The archived species summary reports zero positive calls among 133 records from two databases. In a published growth experiment, three of 41 *O. oeni* strains grew with D-xylose as the test carbohydrate. A species-wide inability to use D-xylose conflicts with these measurements. The negative sign and 0.0% value accurately reproduce the producer summary. [Cibrario et al., Table 1 on pp. 3–4 and D-xylose results on p. 11](https://doi.org/10.1186/s12864-016-3338-2)

## Where the prediction and the experiment disagree

The December 10 MetaTraits table returned 133 negative Traitar predictions, 119 for proGenomes3 and 14 for SPIREv1. All four source identifiers used for the [accession comparison](oeni-growth-panel-accessions.md) matched those of the lactose table. That allowed 37 experimental strains to be linked to this D-xylose table. Among those 37, the paper recorded growth for the three strains below and no growth for the other 34. Four further paper accessions remain unresolved. The September species summary omits accessions, so the historical membership is still unverified. [MetaTraits species table](https://metatraits.embl.de/taxon?query=Oenococcus+oeni&rank=species&taxonomy=ncbi)

| Strain in Table 1 | Paper accession | Assembly in the prediction table |
| --- | --- | --- |
| IOEB_0502 | AZKL00000000 | GCA_000761575.1 |
| IOEB_C52 | AZLF00000000 | GCA_000762045.1 |
| IOEB_L26.1 | AZLP00000000 | GCA_000762145.1 |

## Evidence and graph modeling

The BacDive raw file has five exact-name *O. oeni* records. Records 6812 and 173344 each have a negative DXYL acid-panel well and a negative acid-production annotation derived from that panel. The raw wells cite the DSM and CIP catalogues respectively. The derived annotations cite BacDive reference 68371. None of these four fields has a typed article DOI at its owning reference. Across the five records, the five dataset DOI mentions, five bibliography mentions and eleven reference mentions retain their original roles. The growth paper was located independently.

The NCBI species and D-xylose identifiers and categories match the release rows. The growth relation should admit a chemical object and retain the evidence scope of the original negative summary. Represent the dated Traitar cohort as computational predictions. Preserve the three measured exceptions as strain-scoped experimental evidence. A graph rebuilt from the historical aggregate alone needs an unspecified evidence class where source methods cannot be recovered. The adjacent GTDB edge 295122 is a separate occurrence. [Producer relation change](https://github.com/Knowledge-Graph-Hub/kg-microbe/pull/2173) · [Evidence-class change](https://github.com/Knowledge-Graph-Hub/kg-microbe/pull/2176)

The [panel check](../../scripts/adhoc/check_oeni_xylose_panel_20261210.py) reads the pinned paper, accession comparison, and both current tables. Seven accession-matched labels carry a superscript starter footnote. The final letter of the printed name IOEB_S436a is on the baseline and belongs to the name. The corrected result stores the footnote separately and has SHA-256 `86052ec50dcdd08eccd2238de68fb94a32f682c56d31bfba0c2c6841cbb7751b`. The [BacDive field check](../../scripts/adhoc/check_oeni_rhamnose_evidence_20261210.py) accepts `--ordinal 295121`. This comparison adds zero cases to the independent review census.

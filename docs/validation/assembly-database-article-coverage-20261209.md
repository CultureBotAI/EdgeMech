# How much assembly evidence does the LPSN article supply?

Every one of the 14,061 September assembly occurrences in the [corrected BacDive source-row inventory](microbedecoder-assembly-record-citations-20261209.md) has the same LPSN review article in its linked strain record. For **951 occurrences**, all other typed reference and bibliography DOI keys, if present, identify StrainInfo strain datasets. The other 13,110 occurrences have at least one additional DOI key of unclassified resource type. Each count uses original release occurrences and the reviewed strain correction.

The article describes how LPSN records names, explains taxonomic relationships and provides source references. Its deposited body has six top-level sections and 28 paragraphs. A search of the section titles, paragraphs, table cells and captions found zero literal GenBank or RefSeq assembly accession identifiers. Evaluating a particular assembly requires checking specific sources, which can include a previously located paper or an assembly record. Website entries, figure images and supplementary material fall outside this body-text scan. [Parte et al., full text](https://pmc.ncbi.nlm.nih.gov/articles/PMC7723251/)

The private list records a gap in these typed BacDive fields for 951 original occurrences. The number that still require acquiring a paper is unknown. At ordinal 8,143,194, a separate assessment already located and inspected the OBBP genome article. When supplied, the reader binds the assessment to the exact occurrence and versioned assembly and returns its paper DOI. Before acquiring anything, check external-source assessments and the literature catalog. Use the historical and live reservation inventories separately to determine assignment order. No scientific or production credit was awarded by this lookup. [Existing OBBP assessment](https://github.com/CultureBotAI/EdgeMech/pull/425) · [OBBP primary paper](https://doi.org/10.1128/mra.00076-23)

## Reproduce the result

Use the version 2 inventory from [PR 427](https://github.com/CultureBotAI/EdgeMech/pull/427) and PMC’s deposited JATS record. The script verifies both complete input hashes. The public article has DOI `10.1099/ijsem.0.004332`, PMID 32701423 and PMCID PMC7723251. [PMC OAI-PMH record](https://pmc.ncbi.nlm.nih.gov/api/oai/v1/mh/?verb=GetRecord&identifier=oai%3Apubmedcentral.nih.gov%3A7723251&metadataPrefix=pmc)

```sh
python scripts/adhoc/identify_assembly_database_only_citations_20261209.py \
  --inventory "$FULL_INVENTORY" --article "$PMC_OAI_XML" \
  --known-primary-assessment "$OBBP_ASSESSMENT" --phase canary --out "$PRIVATE_DIR/canary.json"
```

Reopen the canary and confirm ordinal 8,143,194, raw record index 91,996 and the independently located primary DOI `10.1128/mra.00076-23`. Omitting the optional prior assessment performs only the source-field comparison. Run the same command with `--phase full` and a separate destination. With the OBBP assessment, the persisted canary had SHA-256 `0da6c24a4a6dc4da1aacff9c76e3c0e5586d4ae5c3876c950cd6f97cf913e019`, and the full result had SHA-256 `9852916c222c2c0188bde39e5ac437b17be2654561ffafe44e63031c58d97374`.

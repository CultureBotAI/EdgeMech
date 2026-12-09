# How much assembly evidence does the LPSN article supply?

Every one of the 14,061 September assembly occurrences in the [corrected BacDive source-row inventory](microbedecoder-assembly-record-citations-20261209.md) has the same LPSN review article in its linked strain record. For **951 occurrences**, all other typed reference and bibliography DOI keys, if present, identify StrainInfo strain datasets. The other 13,110 occurrences have at least one additional DOI key of unclassified resource type. Each count uses original release occurrences and the reviewed strain correction.

The article describes how LPSN records names, explains taxonomic relationships and provides source references. Its deposited body has six top-level sections and 28 paragraphs. A search of the section titles, paragraphs, table cells and captions found zero literal GenBank or RefSeq assembly accession identifiers. A curator following only this DOI still needs another source to establish the membership of a specific assembly. The measured scan covers text in the deposited body. It does not evaluate linked website records, figure images, supplementary material or other publications. [Parte et al., full text](https://pmc.ncbi.nlm.nih.gov/articles/PMC7723251/)

The private source-retrieval list stores the 951 original ordinals, occurrence identities, exact versioned assemblies and corrected raw-record indices. Intersect the list with the historical and live reservation inventories before assigning cases. An earlier individually assessed occurrence can appear in this source-depth list. No scientific or production review credit was assigned.

## Reproduce the result

Use the version 2 inventory from [PR 427](https://github.com/CultureBotAI/EdgeMech/pull/427) and PMC’s deposited JATS record. The script verifies both complete input hashes. The public article has DOI `10.1099/ijsem.0.004332`, PMID 32701423 and PMCID PMC7723251. [PMC OAI-PMH record](https://pmc.ncbi.nlm.nih.gov/api/oai/v1/mh/?verb=GetRecord&identifier=oai%3Apubmedcentral.nih.gov%3A7723251&metadataPrefix=pmc)

```sh
python scripts/adhoc/identify_assembly_database_only_citations_20261209.py \
  --inventory "$FULL_INVENTORY" --article "$PMC_OAI_XML" \
  --phase canary --out "$PRIVATE_DIR/canary.json"
```

Reopen the canary and confirm ordinal 8,143,194 and raw record index 91,996. Run the same command with `--phase full` and a separate destination. The persisted canary had SHA-256 `1d4a6e0911a91ce9bb2dab37c42f82aef4f3246855eca86666a6c353c1a626bc`. The complete result had SHA-256 `e32ac2f4596997c075fef50f4bc163fb3bf3ac2174758334301b624d8381bc36`.

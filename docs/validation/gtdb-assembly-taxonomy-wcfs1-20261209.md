# GTDB assembly classifications in the September 29 release

The frozen KG-Microbe release contains **901,341 eligible GTDB assembly-to-species rows encoded as subclass relationships**. I checked one released assembly, *Lactiplantibacillus plantarum* WCFS1, against the released endpoints, the producing transform, retained GTDB taxonomy and the independent NCBI assembly record. The authorities agree on the species assignment. The historical predicate misrepresents that assignment. Upstream has already changed this transform. The remaining 901,340 assignments have no individual assessment from this check. [Upstream change 1401](https://github.com/Knowledge-Graph-Hub/kg-microbe/pull/1401) · [Upstream tracking issue 1278](https://github.com/Knowledge-Graph-Hub/kg-microbe/issues/1278)

## Eligible queue

The [citation census](eligible-citation-routes-20261209.md) found 11,678,126 of 16,044,752 eligible release occurrences with neither a DOI/PMID in the measured graph fields nor a bibliographic DOI through an explicit BacDive locator. These include all 1,471,034 `infores:gtdb` occurrences. Two larger families with mixed trait content, MetaTraits and GTDB-MetaTraits, contribute 4,365,897 and 3,417,267 respectively. GTDB provides a large, taxonomic queue that can be checked against assembly and taxonomy authorities using stable identifiers. The separate collection-accession work covers another route. [Eligibility definition](https://github.com/CultureBotAI/EdgeMech/pull/315) · [Census](https://github.com/CultureBotAI/EdgeMech/pull/335) · [Collection-accession work](https://github.com/CultureBotAI/EdgeMech/issues/321)

An exact scan counted 901,341 rows with an `ncbi.assembly:` subject, `biolink:subclass_of`, a `GTDB:` object, `rdfs:subClassOf` and primary source `infores:gtdb`. Every target had the `GTDB:s__` species prefix. Zero `infores:gtdb` occurrences were removed by the frozen ontology-source exclusion. An independent direct TSV count reproduced both totals. These are occurrence counts. [Frozen source counts](eligible-citation-routes-full-20261209.json)

## WCFS1 evidence

| Check | Finding |
| --- | --- |
| Release occurrence | Data ordinal 15,928,497, selected by the frozen eligibility bitmap. Subject `ncbi.assembly:GCF_000203855.3`, object `GTDB:s__Lactiplantibacillus_plantarum`. SHA-256 of the full TSV line including newline is `629e61bf7ad7789126685284bef522f453c27ead90a2508d0633dc00b3962500`. |
| Producer | Finalized GTDB edge 295,290 matches every producer column in the release. Its row SHA-256 is `1cb6c1f9890d432d763a5a220d30017ddb30d98b6f456833aee7a1f361bbdf41`. The source fingerprint matches the release manifest's GTDB markers. |
| GTDB taxonomy | Retained `bac120_taxonomy.tsv` contains one exact `RS_GCF_000203855.3` on line 225,173 with leaf `s__Lactiplantibacillus plantarum`. File SHA-256 `12de91fa3b1267cc2aeec843d6b9382aa98175b1e1d64804095eb09db80b3c4f`. The producer finalization does not separately identify this raw file's historical edition. |
| Independent assembly authority | NCBI identifies the current assembly as `GCF_000203855.3`, strain WCFS1, NCBI taxon 220668, paired with `GCA_000203855.3`. The released genome node declares the same paired accession. NCBI confirms the assembly's organism and strain. GTDB supplies the GTDB species assignment. [NCBI Datasets report](https://api.ncbi.nlm.nih.gov/datasets/v2/genome/accession/GCF_000203855.3/dataset_report) |
| Released endpoint categories | Data ordinals 1,913,266 and 1,777,042 carry `biolink:Genome` and `biolink:OrganismTaxon`. In the release-bound Biolink 4.4.2 model the genome satisfies the domain of `subclass_of`, but the taxon fails its range. Both endpoints satisfy `in_taxon`; the model exactly maps that slot to `RO:0002162`. |

For this occurrence the appropriate statement is that the assembly belongs to the species. The GTDB transform at the October 12 upstream merge emits precisely `biolink:in_taxon` with `RO:0002162`. The retained October 18 graph contains that relation for WCFS1 and all other pairs in the eligible September cohort. This preparation earns zero calibration or production credit. [Fixed producer](https://github.com/Knowledge-Graph-Hub/kg-microbe/blob/bac582f4e131a7ba96b585996ae1fa759403f0b6/kg_microbe/transform_utils/gtdb/gtdb.py#L380) · [October graph verification](gtdb-assembly-relations-october-20261210.md)

## Replay

The [single-case checker](../../scripts/adhoc/check_gtdb_wcfs1_taxon_assignment_20261209.py) takes `--kg` (KG-Microbe checkout with archived release and source files), `--scope` (selected-scope directory), `--ncbi` (saved identifier projection), and `--output` (private case receipt). Its case occurrence ID is `urn:kg-microbe:occurrence:v1:3aed7708bc3929bec8959fc882a26a6c7497476bcc90ca989c4bd9d1e91f0218`. The independently reopened receipt hashes to `a5b4d0e230645ee9d4fe5d2ed96b3ded1d06c45f2d7f32cb2e69aaaded4cc803`.

To reproduce the NCBI identifier projection from the public Datasets endpoint, run the following in a new private directory and verify its SHA-256 against `97fa15b6f740f06ce738bd5cc60d8a5bf295f7d5d92f567a38ca6d8bb2444d0f`. A changed record requires fresh assessment.

```sh
curl -fsSL 'https://api.ncbi.nlm.nih.gov/datasets/v2/genome/accession/GCF_000203855.3/dataset_report' |
  jq -eS '{schema:"edgemech-ncbi-assembly-identifiers/v1", total_count,
    reports:[.reports[]|{accession,current_accession,taxid:.organism.tax_id,
      organism:.organism.organism_name,strain:.organism.infraspecific_names.strain,
      assembly_name:.assembly_info.assembly_name,paired_accession:.assembly_info.paired_assembly.accession}]}' \
  > ncbi-assembly-identifiers.json
```

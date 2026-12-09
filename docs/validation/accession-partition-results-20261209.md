# Saved release accession results

The first 48 partitions contain **190,734 eligible release occurrences with a new bibliographic lead** beyond the prior explicit-BacDive and graph-citation routes. Each lead comes from the BacDive record uniquely matched to a release collection accession. An exact collection-field reference resolves to a publication on 22,399 of those occurrences. These are retrieval leads. Reading an organism-matched paper and assessing its support for the edge remain separate work. [Eligible baseline](https://github.com/CultureBotAI/EdgeMech/pull/316) · [Accession lookup](https://github.com/CultureBotAI/EdgeMech/pull/383) · [Partition selection](https://github.com/CultureBotAI/EdgeMech/pull/385)

| Source on the original eligible occurrence | Supported accession | Unique accession match | Accession-record bibliographic DOI | Collection-field DOI | Collection-field PMID |
|---|---:|---:|---:|---:|---:|
| No explicit BacDive locator | 197,540 | 191,927 | 190,734 | 22,399 | 7,944 |
| Explicit locator without a qualifying record DOI | 1 | 1 | 0 | 0 | 0 |
| Explicit locator with a qualifying record DOI | 123 | 114 | 114 | 0 | 0 |
| **Total** | **197,664** | **192,042** | **190,848** | **22,399** | **7,944** |

All 7,944 field-PMID occurrences also have a literal DOI linked through a unique reference at the matched collection field. The 114 accession leads on rows already carrying a BacDive locator all overlap a record with bibliographic DOI evidence in the prior explicit-ID route. No graph-provided DOI or PMID appeared on these 197,664 supported occurrences. These counts concern occurrences, so the same paper can contribute to more than one row.

## Provenance and replay

The aggregate authenticates the complete prefilter `92506a7bfcd08032a23d6d663f14aaf847bc8f5354a627dc5b08e449344c6c2d`. For each selected partition it consumes the saved factored report and its successful independent readback. It verifies the input catalogue, index, source lineage and report/receipt digests. Every eligible ordinal that has a supported endpoint must have one saved row with the original occurrence ID, row hash, release locators and accession roles. It resolves source references behind the saved field bindings against the pinned index and BacDive catalogue. Ambiguous references and attributed malformed tokens cannot supply a literal field DOI.

The explicit-BacDive baseline joins catalogue records to DOI occurrences by raw record index and accepts the `reference_doi` and `bibliography_doi` roles. The separate graph check uses the same original-row reference parser as PR 316. An edge gains one accession lead if either a uniquely matched record has a qualifying typed bibliographic DOI or an exact collection-field reference has a literal DOI or PMID. Neither baseline depends on whether the new accession matched the same strain ID as an existing locator.

`scripts/adhoc/aggregate_release_accession_results_20261209.py inventory` writes numeric partition, report SHA-256 and verifier SHA-256 as three tab-separated columns with no header. Compare its hash independently with the original verifier and launcher records. Then run the same script in `audit` mode, supplying the pinned roster, report directory, census, scope, catalogue, catalogue verifier and accession index. Select `--phase canary` for partition 150, `nonoverlap` for the 48 partitions containing at least one supported occurrence without an explicit locator, `overlap` for the other 206 supported partitions or `all` for the complete 254. A missing receipt fails the requested selection. The 628 partitions with zero supported rows do not require a saved accession lookup.

| Source or result | SHA-256 |
|---|---|
| Partition 150 roster | `b729e028311303856ad2744411ee595476030780773d102c8e5769531a11f0fd` |
| Saved and reopened one-partition aggregate | `1caad33789821c1cab1f970d7ca75a550749574cc6c0d1a431d91928a3e4a154` |
| 48-partition roster | `a77923adee0a664150bef0cf006773aedc554f7c33e0f2c72e2b00c523f4fac2` |
| Saved and reopened 48-partition aggregate | `7156773423de679c56e79abf852fabf73f1c3e5f0c52c2b2547c406289a66036` |

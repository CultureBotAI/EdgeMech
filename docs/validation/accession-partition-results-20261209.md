# Saved release accession results

Across all 254 partitions with a supported collection accession, **317,347 eligible release occurrences have a bibliographic DOI in a uniquely matched BacDive record**. Of those, **190,734** add an occurrence beyond the explicit-BacDive and graph-citation routes. An exact collection-field reference resolves to a publication on 34,793 occurrences. These are retrieval leads. Reading an organism-matched paper and assessing its support for the edge remain separate work. [Explicit BacDive baseline](https://github.com/CultureBotAI/EdgeMech/pull/316) · [Graph identifiers and cross-route union](https://github.com/CultureBotAI/EdgeMech/pull/335) · [Accession lookup](https://github.com/CultureBotAI/EdgeMech/pull/383) · [Partition selection](https://github.com/CultureBotAI/EdgeMech/pull/385)

| Source on the original eligible occurrence | Supported accession | Unique accession match | Accession-record bibliographic DOI | Collection-field DOI | Collection-field PMID |
|---|---:|---:|---:|---:|---:|
| No explicit BacDive locator | 197,540 | 191,927 | 190,734 | 22,399 | 7,944 |
| Explicit locator without a qualifying record DOI | 1,200 | 1,200 | 0 | 0 | 0 |
| Explicit locator with a qualifying record DOI | 127,331 | 126,613 | 126,613 | 12,394 | 4,490 |
| **Total** | **326,071** | **319,740** | **317,347** | **34,793** | **12,434** |

All 12,434 field-PMID occurrences also have a literal DOI linked through a unique reference at a matched collection field. All 126,613 accession leads on rows already carrying an explicit BacDive locator overlap a row with bibliographic DOI evidence in the prior explicit-ID route. None of the 1,200 eligible occurrences with an explicit locator but no qualifying explicit-record DOI gained a lead through its collection accession. No graph-provided DOI or PMID appeared on the 326,071 supported occurrences. These counts concern occurrences, so the same paper can contribute to more than one row.

The prior full eligible-release baseline found 4,147,574 occurrences with only explicit-record bibliography, 20,558 with only graph-provided DOI/PMID and 198,494 with both. Its original aggregate SHA-256 is `e428ec077cac259f12b711ae3b0db398b4476c4fb0b16cd441a4ddfb631c53dc`. Adding the 190,734 disjoint accession leads brings the union of these three routes to **4,557,360 of 16,044,752 eligible occurrences**. This calculation excludes other retrieval routes and grants zero scientific or production reviews. [Joint baseline](https://github.com/CultureBotAI/EdgeMech/pull/335)

## Provenance and replay

The aggregate authenticates the complete prefilter `92506a7bfcd08032a23d6d663f14aaf847bc8f5354a627dc5b08e449344c6c2d`. For each selected partition it consumes the saved factored report and its successful independent readback. It verifies the input catalogue, index, source lineage and report/receipt digests. Every eligible ordinal that has a supported endpoint must have one saved row with the original occurrence ID, row hash, release locators and accession roles. It resolves source references behind the saved field bindings against the pinned index and BacDive catalogue. Ambiguous references and attributed malformed tokens cannot supply a literal field DOI.

The explicit-BacDive baseline joins catalogue records to DOI occurrences by raw record index and accepts the `reference_doi` and `bibliography_doi` roles. The separate graph check uses the original-row reference parser independently replayed in PR 335. An edge gains one accession lead if either a uniquely matched record has a qualifying typed bibliographic DOI or an exact collection-field reference has a literal DOI or PMID. Neither baseline depends on whether the new accession matched the same strain ID as an existing locator.

`scripts/adhoc/aggregate_release_accession_results_20261209.py inventory` writes numeric partition, report SHA-256 and verifier SHA-256 as three tab-separated columns with no header. Compare its hash independently with the original verifier and launcher records. Then run the same script in `audit` mode, supplying the pinned roster, report directory, census, scope, catalogue, catalogue verifier and accession index. Select `--phase canary` for partition 150, `nonoverlap` for the 48 partitions containing at least one supported occurrence without an explicit locator, `overlap` for the other 206 supported partitions or `all` for the complete 254. A missing receipt fails the requested selection. The 628 partitions with zero supported rows do not require a saved accession lookup.

| Source or result | SHA-256 |
|---|---|
| Partition 150 roster | `b729e028311303856ad2744411ee595476030780773d102c8e5769531a11f0fd` |
| Saved and reopened one-partition aggregate | `1caad33789821c1cab1f970d7ca75a550749574cc6c0d1a431d91928a3e4a154` |
| 48-partition roster | `a77923adee0a664150bef0cf006773aedc554f7c33e0f2c72e2b00c523f4fac2` |
| Saved and reopened 48-partition aggregate | `7156773423de679c56e79abf852fabf73f1c3e5f0c52c2b2547c406289a66036` |
| 206-partition roster | `3cb676b2f5765ed66f6192771e2b5f705640de771da5444d3787678f924b305a` |
| Saved and reopened 206-partition aggregate | `7d2fb9964edbb638e456dc2e8b14daa8857c6f54b39dca125b4125f5291ada5b` |
| Complete 254-partition roster | `afd691f9e4741ba0f58fe4b9ef9a0afb49b65f2cbf5e47f633e97027f66860a8` |
| Saved and reopened complete aggregate | `0de851c872b4ccc15e798bf43e80405cc55e5c764e35f2ea603b7fa6ab8f9337` |

The complete source roster matched a second inventory of all 508 report and receipt files. An independent readback of the persisted 254-partition aggregate found that its per-partition results exactly equal the sorted union of the disjoint 48- and 206-partition results.

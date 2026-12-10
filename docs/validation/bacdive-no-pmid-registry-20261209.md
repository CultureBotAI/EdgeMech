# Registry types of the 99 BacDive DOI keys without a same-item PMID

Of the 38,411 resource-type-unclassified keys in [the same-item BacDive roster](https://github.com/CultureBotAI/EdgeMech/pull/522), 99 had no PMID on the same raw citation item. On December 10, 2026 UTC, exact DOI lookups gave:

| Registry disposition | DOI keys |
| --- | ---: |
| Crossref journal-article | 93 |
| Crossref book | 1 |
| Crossref posted-content | 1 |
| No exact Crossref or DataCite match | 4 |
| Total | 99 |

The book is Bergey’s Manual of Systematic Bacteriology (`10.1007/978-0-387-68572-4`). Its record came from a previously authenticated library object. The other 94 exact identifications came directly from Crossref. The posted work is version 1 of `10.21203/rs.3.rs-2527258/v1`. The four unresolved original keys were `10.1046/j.1365-2672.2003.01932`, `10.1099/ijs.0.02064-0`, `10.1099/ijs.0.02125-0` and `10.1111/j.1574-6968.2007.00694`. Each gave an empty Crossref exact filter and HTTP 404 from DataCite. These checks cover the submitted identifiers in those two registries. The raw citation fields, earlier resource-type decisions and PMID links retain their original provenance. Registry types identify resources for acquisition. The lookup supplies zero scientific, calibration or production reviews.

The helper authenticates the full #522 gzip, selects the 99 keys, checks existing Crossref library objects and requests DOI, type and title for the remaining keys. Crossref and DataCite have distinct type vocabularies. An API failure has its own disposition. The private JSON preserves one entry per original key with the registry responses and digests referenced for that entry. The same input can be replayed offline with the saved response directory and cited library object. Use a fresh output path each time.

```sh
python scripts/adhoc/bacdive_no_pmid_registry_20261209.py --phase canary \
  --roster "$SAME_ITEM_FULL" --library "$SHARED_LIBRARY" --cache "$HTTP_CACHE" --out "$PILOT"
shasum -a 256 "$PILOT"
```

The genuine pilot `10.1007/bf00305357` returned one exact Crossref journal-article, and the saved record matched the same entry in the full output. After verifying the pilot, use `--phase full` and a separate output path. Add `--offline` to replay the saved registry responses. For Crossref's field selection and filtering see its [REST API guide](https://www.crossref.org/documentation/retrieve-metadata/rest-api/tips-for-using-the-crossref-rest-api/).

| Authenticated object | SHA-256 |
| --- | --- |
| Frozen #522 full input | `0e13166253b85171738b24e78bb1b0d1ac8dbb1ab924ed102dc24b616830d51b` |
| Existing book registry object | `de81d372a042714d45d8cb52fbc7ad586db21252f7b4317c70f7370485ae9d1a` |
| Saved real pilot | `01e23b39dafabfbd55d4c7f8a4847834001c57e74dcb0a56bad9b23270750edf` |
| Full 99 and full offline replay | `b6a2f3b07300579d05affa0f207348e3997464de455248c10e7be24f62b9ce13` |

## Identifying the four cited publications

The four literals with no exact registry match occur in six BacDive reference items. The author lists, titles, dates, volumes and page ranges identify the papers in PubMed and Crossref. Use the indexed DOI to acquire the paper and retain the original identifier on its source item. The resolver observations below were made on December 10, 2026 UTC.

| BacDive reference and literal DOI | Resolver result for that literal | Indexed publication |
| --- | --- | --- |
| 43356, `10.1046/j.1365-2672.2003.01932` | HTTP 404. The indexed DOI includes a final `.x`. | Sullivan et al., `10.1046/j.1365-2672.2003.01932.x`. [PMID 12752818](https://pubmed.ncbi.nlm.nih.gov/12752818/) |
| 23233, `10.1099/ijs.0.02064-0` | The article prints this ahead-of-print identifier. It now redirects to an unrelated paper at `10.1099/00207713-52-5-1603`. | Cleenwerck et al., `10.1099/00207713-52-5-1551`. [PMID 12361257](https://pubmed.ncbi.nlm.nih.gov/12361257/) · [Page-level verification](https://github.com/CultureBotAI/EdgeMech/pull/368) |
| 43383, `10.1099/ijs.0.02125-0` | HTTP 301 to the indexed DOI of the cited paper. | Warnick et al., `10.1099/00207713-52-4-1155`. [PMID 12148621](https://pubmed.ncbi.nlm.nih.gov/12148621/) |
| 43398, `10.1111/j.1574-6968.2007.00694` | HTTP 404. The indexed DOI includes a final `.x`. | Qin et al., `10.1111/j.1574-6968.2007.00694.x`. [PMID 17391365](https://pubmed.ncbi.nlm.nih.gov/17391365/) |

Three indexed DOIs already occur elsewhere in the frozen roster of 84,671 typed DOI keys. Sullivan’s indexed DOI is the one additional retrieval key. Each PMID in the table comes from the external publication lookup. A reviewer still needs to match an actual passage to the organism and the edge claim.

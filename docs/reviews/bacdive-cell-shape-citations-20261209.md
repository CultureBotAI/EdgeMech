# BacDive citations for the September 29 cell-shape edges

Of the 15,576 eligible BacDive cell-shape occurrences in the KG-Microbe 20260929 release, **7,111 have a bibliographic DOI on the reference attached to the matching shape observation**. These occurrences cover 2,919 distinct DOI keys. An occurrence can have more than one observation or citation. Every occurrence remains in the production review queue.

| What the retained BacDive JSON supplies | Eligible occurrences | Next review action |
| --- | ---: | --- |
| The matching shape field points to a unique reference entry with a literal bibliographic DOI | 7,111 | Read the cited paper and check the organism, strain, reported observation and text location. |
| The shape field points to a unique reference entry without a literal bibliographic DOI | 8,454 | Keep the reference locator. Examine collection or title evidence according to its original type. |
| The strain has no cell-morphology object in the retained download | 11 | Each strain has the matching general keyword. Keep its pointer and trace the generating route before assigning field-level evidence. |

The release selector used the 30 immediate children of the METPO cell-shape term, with 19 distinct BacDive field aliases. It checked the original edge bytes, eligibility mask and finalized producer projection. The DOI reader then followed the reference identifier on each matching morphology object. The independently implemented counter started with the raw DOI catalog and reconciled all three counts. M5's installed transform is newer than the release, so M5 streamed the historical producer and authenticated its decompressed bytes. Both machines reopened the same 15,576-row result. Zero candidates from this family were excluded by the selected ontology masks.

The single-edge pilot examined *Lysobacter terricola*. The formal species description identifies the type strain and supports its rod-shaped cells. The released strain label contains a typo, and the endpoint categories do not satisfy the formal domain and range of the released predicate. The prepared six-axis assessment records these findings separately. Historical source fidelity is unresolved because the identity of the raw download consumed by the original transform has yet to be established. The native quotation reservation and scientific review are still pending. [Pilot assessment](bacdive-140893-cell-shape-20261209.yaml) · [Primary paper](https://doi.org/10.1099/ijsem.0.000893) · [Label correction](https://github.com/CultureBotAI/EdgeMech/pull/323) · [Modeling follow-up](https://github.com/CultureBotAI/EdgeMech/issues/349)

The newer finalized producer installed on M5 records the retained raw file's SHA-256. Its row for this strain and shape is identical across all 13 producer columns to the September producer row. Both hosts' merged-data trees contain the September release manifest, and that manifest identifies the older producer. This establishes a source-bound replication of one edge in the newer build. The September release retains its own source-fidelity assessment. [Producer comparison](../validation/bacdive-shape-control-producer-comparison-20261209.md) · [Version-bound modeling analysis](bacdive-140893-phenotype-model-20261209.md)

The [reference metadata inventory](bacdive-cell-shape-reference-metadata-20261209.md) identified 8,216 Pasteur collection entries, 234 KCTC collection entries and 30 title-bearing entries among the DOI-free observations. The two distinct titles identify an automated annotation and collection documentation. These entries supply no paper DOI or PMID. The graph-wide strain bibliography remains available for other leads.

All eleven occurrences missing the morphology object have a structured general keyword for the released shape. The keyword provides a lead. The [routing audit](../validation/bacdive-shape-keywords-20261209.md) leaves the original emission path and observation-specific citation unresolved.

## Review order on M5

1. Choose an eligible occurrence outside the frozen calibration and prior-review lists. The existing preparation worker owns the first DOI-linked case. Save and reopen its raw field and reference pointers, release identity, organism-matched paper locator and access outcome.
2. Reuse paper retrieval across occurrences with the same DOI. Once scientific calibration passes, assess each production edge separately against the exact strain and observation in the text, complete the six axes and verify the saved review. Prioritize the previously unreviewed occurrences before returning to the historical decisions with library access.
3. Retain the other 8,465 occurrences in the queue. Search an individual strain's deposits and name for independent literature where collection or keyword evidence warrants it. Record an imported BacDive citation, an externally identified paper and unresolved access as distinct outcomes.

## Reproduction and receipts

The December 26 correction to the independent counter covers a missing field link ([#1890](https://github.com/CultureBotAI/EdgeMech/issues/1890)). The counter follows the raw shape field to a unique reference in the same strain record and checks the catalogue’s DOI occurrences at that reference’s exact location. Only reference and bibliography DOIs qualify. Duplicate reference IDs remain ambiguous. A DOI in free text or on a different reference cannot supply the link.

These digests identify the original December 9 artifacts. The revised readers validate more input cases and the keyword report adds fields. Compare records and counts independently before replacing any historical receipt.

Run `scripts/adhoc/link_bacdive_cell_shape_citations_20261209.py` with the frozen KG checkout, scope, catalog and verifier. Run once with `--ordinal 4421356` and reopen its saved result before omitting the ordinal for the whole family. The independent reader is `scripts/adhoc/count_bacdive_shape_field_joins_20261209.py`. For M5, pass `--producer-root` with the historical finalization, fingerprint and METPO nodes, and stream the release's original producer TSV with `--producer-gzip-stdin`. Per-occurrence files are held privately. The registry can use an original release ordinal or occurrence identifier to address a row.

| Persisted evidence | SHA-256 |
| --- | --- |
| M1 and M5 pilot occurrence | `023630a549784fce2616f2b68280cc9946a92dd32d08861338dce6fc15aa48c9` |
| M1 and M5 complete occurrence file | `a879ffe95d8b6452d6fb4e647c2d7fe6a9d2f3a4e1652c6e3fc291c382b13514` |
| M1 and M5 complete summary | `b9178a0aab0164714b4b8a007f2218189bd42fff693e9cffbb402162f6fb07e7` |
| Independent catalog-first aggregate | `0f1685416e8e0dc3a23f0c2944b997f3df9976fd73a81600e77abd093f236554` |
| Eleven retained keyword cases, aggregate | `5b343c92259e73bb77f536bda520dd7af2f34d56420fdda3724479b0d7527b22` |
| Provisional six-axis assessment replay after review | `5ccd623debc776e459bde05f9b25deda510d71d31ac1ed35fb941eb11c285eab` |

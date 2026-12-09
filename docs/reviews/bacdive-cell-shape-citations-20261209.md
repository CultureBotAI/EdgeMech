# BacDive citations for the September 29 cell-shape edges

Of the 15,576 eligible BacDive cell-shape occurrences in the KG-Microbe 20260929 release, **7,111 have a bibliographic DOI on the reference attached to the matching shape observation**. These occurrences cover 2,919 distinct DOI keys. An occurrence can have more than one observation or citation. Every occurrence remains in the production review queue.

| What the retained BacDive JSON supplies | Eligible occurrences | Next review action |
| --- | ---: | --- |
| The matching shape field points to a unique reference entry with a literal bibliographic DOI | 7,111 | Read the cited paper and check the organism, strain, reported observation and text location. |
| The shape field points to a unique reference entry without a literal bibliographic DOI | 8,454 | Keep the reference locator. Examine collection or title evidence according to its original type. |
| The strain has no cell-morphology object in the retained download | 11 | Each strain has the matching general keyword. Keep its pointer and trace the generating route before assigning field-level evidence. |

The release selector used the 30 immediate children of the METPO cell-shape term, with 19 distinct BacDive field aliases. It checked the original edge bytes, eligibility mask and finalized producer projection. The DOI reader then followed the reference identifier on each matching morphology object. The independently implemented counter started with the raw DOI catalog and reconciled all three counts. M5's installed transform is newer than the release, so M5 streamed the historical producer and authenticated its decompressed bytes. Both machines reopened the same 15,576-row result. Zero candidates from this family were excluded by the selected ontology masks.

The single-edge pilot examined *Lysobacter terricola*. The formal species description identifies the type strain and supports its rod-shaped cells. The released strain label contains a typo, and the endpoint categories do not satisfy the formal domain and range of the released predicate. The prepared six-axis assessment records these findings separately. At the time of that assessment the generating raw file was unresolved. The subsequent build replay below establishes its identity and preserves the earlier assessment. The native quotation reservation and scientific review are still pending. [Pilot assessment](bacdive-140893-cell-shape-20261209.yaml) · [Primary paper](https://doi.org/10.1099/ijsem.0.000893) · [Label correction](https://github.com/CultureBotAI/EdgeMech/pull/323) · [Modeling follow-up](https://github.com/CultureBotAI/EdgeMech/issues/349)

The newer finalized producer installed on M5 records the retained raw file's SHA-256. Its row for this strain and shape is identical across all 13 producer columns to the September producer row. Both hosts' merged-data trees contain the September release manifest, and that manifest identifies the older producer. This establishes a source-bound replication of one edge in the newer build. The September release retains its own source-fidelity assessment. [Producer comparison](../validation/bacdive-shape-control-producer-comparison-20261209.md) · [Version-bound modeling analysis](bacdive-140893-phenotype-model-20261209.md)

The [reference metadata inventory](bacdive-cell-shape-reference-metadata-20261209.md) identified 8,216 Pasteur collection entries, 234 KCTC collection entries and 30 title-bearing entries among the DOI-free observations. The two distinct titles identify an automated annotation and collection documentation. These entries supply no paper DOI or PMID. The graph-wide strain bibliography remains available for other leads.

All eleven records missing the morphology object contain a structured general keyword for the released shape. The historical producer code has a route for these keywords. The keyword carries no observation-specific paper citation; the available bytes leave open which route emitted the original row.

## Look up the saved evidence for one eligible occurrence

The [September build verification](https://github.com/CultureBotAI/EdgeMech/pull/406) identifies the retained raw download used by the historical producer. The lookup joins that full receipt to the original full inventory through the raw, release and producer-finalization hashes. It returns the saved occurrence, producer row, raw pointers and all field-owned reference entries, including repeated observations. The file-level evidence comes from the transform's before/after input checks and the merge's admitted members. The original inventory and its earlier assessment of the available provenance remain intact.

Set `FIELD_INVENTORY` to the directory containing the verified full `summary.json` and `occurrences.jsonl`, and `BUILD_RECEIPT` to the full `whole-file.json`. Use the EdgeMech Python environment and choose a private output path. The expected occurrence ID is optional.

The existing M5 registration places both sources under `~/agent-work/EdgeMech/doi-and-scope-20261209/`. The inventory directory is `bacdive-shape-field-m5-v2/` and the build receipt is `m5-historical-source-and-shape-20261209/whole-file.json`. The reader can also run as a single copied script using a Python environment containing the pinned CLAW `kg_microbe_curation.identity` module. Its other imports are from the standard library.

```sh
python scripts/adhoc/lookup_bacdive_shape_field_evidence_20261209.py \
  --inventory "$FIELD_INVENTORY" --build-receipt "$BUILD_RECEIPT" \
  --ordinal 4421356 \
  --expected-occurrence-id urn:kg-microbe:occurrence:v1:e04af9ad8923a66d306faeef6b518b568b1fc9545e0c1ae5b93602519c0136da \
  --output "$PRIVATE/4421356.json"
```

For repeated lookups from Python, instantiate `ShapeEvidence(inventory_directory, build_receipt)` with two paths and call `.lookup(ordinal, expected_occurrence_id)`. The reader authenticates the 18,659,935-byte JSONL once and indexes the offsets in memory. It reads the selected row from those verified bytes and preserves an empty observation list for each of the eleven held rows. The output covers matched structured fields and their references. Graph publication literals, unlinked strain bibliography and keyword evidence belong to their separate sources. A curator still needs the paper and its claim-matched passage to assess support.

The saved result for control 4,421,356 matched its independent raw-field and producer readback. Its SHA-256 is `fd1915f2acfff21ee86330dd2ea84d9c8231c1f64c97392976fb2c1f0f522e88`. The subsequent lookup for 3,442,723 matched its saved occurrence and its primary DOI, with SHA-256 `aaa4c845fd310b52f5c28246c1f6da8e5a346636c437976b3b9c6abb7d5bf620`. Both outputs carry zero review credits. [Second occurrence](https://github.com/CultureBotAI/EdgeMech/pull/408)

The single-file reader also reopened occurrence 3,225,222. Two morphology objects share its shape value. The first points to reference 23233, which carries DOI `10.1099/ijs.0.02064-0`. The second points to reference 118210, whose saved entry contains no typed DOI. The private receipt preserving both owners has SHA-256 `35ddb325ad48efe36fc81a945103358f515b8bc8d7cd0ea2c7add1eac3aa9db4`.

## Review order on M5

1. Choose an eligible occurrence outside the frozen calibration and prior-review lists. The existing preparation worker owns the first DOI-linked case. Save and reopen its raw field and reference pointers, release identity, organism-matched paper locator and access outcome.
2. Reuse paper retrieval across occurrences with the same DOI. Once scientific calibration passes, assess each production edge separately against the exact strain and observation in the text, complete the six axes and verify the saved review. Prioritize the previously unreviewed occurrences before returning to the historical decisions with library access.
3. Retain the other 8,465 occurrences in the queue. Search an individual strain's deposits and name for independent literature where collection or keyword evidence warrants it. Record an imported BacDive citation, an externally identified paper and unresolved access as distinct outcomes.

M5 completed the first additional evidence case on release row 3,065,840. The worker matched the BacDive shape observation to *Succiniclasticum ruminis* SE10 (DSM 9236), checked the known prior-review lists and reopened the shared primary-paper abstract. A separate inspection of the publisher PDF located the same strain's short rod morphology in the first data row of Table 1 on printed page 298. The PDF text layer and a rasterized rendering agreed. The publisher PDF SHA-256 is `65f4186d372ecc47c61b23f01047223a09a05c47974357716dd27f0927c9bd75`. The exact field locator, accession match and access receipts are private. This case awaits the full six-axis review. [Primary paper](https://doi.org/10.1099/00207713-45-2-297)

## Reproduction and receipts

Run `scripts/adhoc/link_bacdive_cell_shape_citations_20261209.py` with the frozen KG checkout, scope, catalog and verifier. Run once with `--ordinal 4421356` and reopen its saved result before omitting the ordinal for the whole family. The independent reader is `scripts/adhoc/count_bacdive_shape_field_joins_20261209.py`. For M5, pass `--producer-root` with the historical finalization, fingerprint and METPO nodes, and stream the release's original producer TSV with `--producer-gzip-stdin`. Per-occurrence files are held privately. The registry can use an original release ordinal or occurrence identifier to address a row.

| Persisted evidence | SHA-256 |
| --- | --- |
| M1 and M5 pilot occurrence | `023630a549784fce2616f2b68280cc9946a92dd32d08861338dce6fc15aa48c9` |
| M1 and M5 complete occurrence file | `a879ffe95d8b6452d6fb4e647c2d7fe6a9d2f3a4e1652c6e3fc291c382b13514` |
| M1 and M5 complete summary | `b9178a0aab0164714b4b8a007f2218189bd42fff693e9cffbb402162f6fb07e7` |
| M5 full independent file readback | `e6434cf66d518045370010c74a3d58307a39f6356a45ed543886285796d636f7` |
| M5 coordinator registration with the evidence-preparation worker | `534373886078389a9fb0b30bd86488dbeda2ee11dd393df46d1e21d0a406ab15` |
| Independent catalog-first aggregate | `0f1685416e8e0dc3a23f0c2944b997f3df9976fd73a81600e77abd093f236554` |
| Eleven retained keyword cases, aggregate | `5b343c92259e73bb77f536bda520dd7af2f34d56420fdda3724479b0d7527b22` |
| Provisional six-axis assessment replay after review | `5ccd623debc776e459bde05f9b25deda510d71d31ac1ed35fb941eb11c285eab` |

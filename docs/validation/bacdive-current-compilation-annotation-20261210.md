# Current BacDive annotations for one compilation-linked primary article

Twelve frozen September originals from #775 share the selected dataset's article DOI across four BacDive strain records. Each strain contributes one signed Gram, one motility and one cell-shape original.

All twelve archived field owners explicitly reference the compilation. For each of the four records the compiler entry contains a numeric `ID_cross_reference`; that target item is absent from the same record's frozen `Reference` list. A separate frozen bibliography item has the dataset's primary article DOI. Those two archived facts are retained independently.

The four official BacDive HTML pages, retrieved on December 10, 2026, supply the missing source attribution for this cohort. Each matching cell-morphology field points to its own compiler entry. That reference explicitly says “originally annotated from” and links to a second numbered reference on the same strain page. The second reference identifies the article by DOI and PMID. The linked reference number equals the corresponding frozen compiler's numeric cross-reference, and the publication DOI agrees with the frozen compilation table. Current and frozen fields agree for all twelve originals, with capitalization ignored.

The comparison covers four official pages and one article. It adds zero scientific assessments. The independently linked current provenance identifies a source for subsequent paper review. The original release fields, raw reference IDs, dataset row and separate frozen bibliography stay attached to each individual result.

## Replay

Use `scripts/adhoc/compare_current_bacdive_annotation_20261210.py` with the pinned #775 full result, the complete frozen raw BacDive JSON, and the saved official HTML files. Pass the selected article through `--article` and supply an independent `--pin ID=SHA256` per required page. The local HTML parser has networking disabled.

Run the lowest enrolled original via `--ordinal`, verify the positive chain in its persisted private result, then pass `--verified-pilot` and the four page pins for the full run. The full result validates the saved canary bytes and file mode. The source documents, source identifiers, retrieval dates, validated HTML hashes and original-level fields remain in the private evidence directory.

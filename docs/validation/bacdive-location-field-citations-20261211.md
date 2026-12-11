# BacDive citation provenance for the September location edges

The lookup covers all 222,880 eligible `biolink:location_of` occurrences produced by BacDive in the September 2026 release. It pairs each physical row with the corresponding finalized producer row and raw BacDive record. The released category can occur under several raw parents. Every matching parent and cell has its own JSON pointer in the private output.

The historical transform builds the edge from an isolation source category. The raw record also contains a descriptive isolation section, reference items, bibliography and a record-version DOI. The report retains these source roles separately. Each stored DOI or PMID includes its raw spelling, normalized identifier and item pointer. Resolving a descriptive sibling’s reference identifies a source for that sibling. Establishing a direct field citation requires a reference on the category parent itself.

Two released subjects underwent a documented exact replacement after the original transform. The reader authenticates the historical finalizer, its resolution audit, the complete pre-replacement row and the embedded authority witness on the released row. It then uses the pre-replacement subject to find the original category cell. Each affected output records the audit member, data ordinal and row digest.

## Measured coverage

All 222,880 originals matched exactly one producer row and one raw record. Of those, 204,231 matched one raw category parent and 18,649 matched several. Every candidate category parent lacked an immediate reference. The lookup therefore finds zero directly attributable DOI or PMID identifiers in this family. The table counts related-source evidence separately for each original; the rows overlap.

| Source in the same BacDive record | Originals with DOI | Originals with PMID |
| --- | ---: | ---: |
| Resolved reference on descriptive isolation sibling | 16,937 | 16,255 |
| Any reference item | 220,168 | 68,369 |
| Bibliography item | 67,194 | 67,402 |
| Record-version DOI | 222,880 | — |

The population covers 43,379 distinct raw records. Repeated originals can resolve to the same record. Each of the 18,649 multi-parent originals keeps its alternative raw cells, with no arbitrary tie-break.

## Reproduction

Run `scripts/adhoc/bacdive_location_field_citations_20261211.py` with `--root` pointing to the private evidence root, `--kg` to the KG-Microbe checkout holding the retained raw and September release files, and `--out` to an existing private directory. Run the default one-original lookup and inspect its persisted result for 2773155. Repeat with `--audit-pilot` and inspect the single finalized original 7182799. Finally use `--full` with the same paths. The full command verifies the protected pilot digests, repeats each pilot and checks both in the full output. All computation uses local frozen inputs.

The public figures measure citation provenance. The lookup contains no assessment outcomes, source text or collection locations.

| Private output | SHA-256 |
| --- | --- |
| Ordinary pilot | `ec352dea8d6f80c8c403ad619182d3a4185d7f48140a4af106d9f335e5a781c5` |
| Finalizer pilot | `a8acb1414f8708dd1b14c2bc1345cd9e0bc1d183453e61127edf98eef602fc22` |
| Complete lookup, 37,587,825 compressed bytes | `7f3f92f151998c794511910057494a1514c7a6980decd9d22591c1889ae4e1f6` |
| Population and source-role counts | `319ddd1acb4cb7ab7abed5c2e19063c04715dbfbf42880e9f09cb55151007da9` |

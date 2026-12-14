# Compare retained PDF references with unresolved native PMIDs

This local reader takes a catalogue snapshot, a content-addressed library, native bibliography positions, a pinned DuckDB containing those positions, and PubMed citation metadata. It requires the Poppler commands `pdfinfo` and `pdftotext` on PATH. The command verifies the complete native position set before selecting a PDF. It verifies the catalogue record and each object before passing its bytes to both Poppler readers.

```sh
python scripts/adhoc/compare_resident_pdf_reference_leads.py \
  --catalogue "$catalogue" --catalogue-sha256 "$catalogue_sha256" --library "$library" \
  --positions "$positions" --native-database "$native_db" \
  --database-sha256 "$native_db_sha256" --coordinates "$pubmed_coordinates" \
  --object "$pilot_object_sha256" --control-pmid "$positive_pmid" \
  --output "$pilot_report"
```

For the complete comparison, omit `--object` and supply a new output path. Verify that the pilot object and its control URI have identical observations in the complete report.

An explicit PubMed URL is a page-level lead wherever it occurs. Direct DOI links are counted across all pages. A DOI on the same page as a target is insufficient to identify a common cited article. Only a complete normalized title from the native metadata, with at least five tokens, is considered for a text match. Each page is searched separately starting at the first line recognized as a references, references cited, literature cited or bibliography heading. Use the page and native pointers to inspect each lead. Opaque redirect links, scanned text, titles split over two pages, and alternate titles absent from the supplied metadata can lead to missed matches.

The output records the catalogue, position table, metadata and database digests, unique objects, canonical catalogue records, native targets, counts, hits, and any supplied control PMID. It records no scientific reading or change in case membership.

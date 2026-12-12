# BacDive citations for one release occurrence

A reviewer can retrieve the BacDive DOI observations and their original locations for any one-based row in the 17,637,435-row September edge release. The lookup attaches the selected ontology-scope disposition and records zero scientific review credit. Assessing the graph statement still requires its own evidence and modeling review. [Release citation lookup](../../scripts/adhoc/lookup_release_bacdive_citations_20261209.py) · [Catalogue and evidence definitions](bacdive-doi-coverage-20261209.md)

```sh
python scripts/adhoc/lookup_release_bacdive_citations_20261209.py \
  --census "$RELEASE_CENSUS" --scope "$PRIVATE_AUDIT/selected-review-scope-v1" \
  --catalog "$PRIVATE_AUDIT/doi-full.sqlite" \
  --verifier-receipt "$PRIVATE_AUDIT/doi-full-readback-v2.json" \
  --ordinal "$RELEASE_ORDINAL" --occurrence-id "$RELEASE_OCCURRENCE_ID" \
  --out "$PRIVATE_AUDIT/occurrence-$RELEASE_ORDINAL.json"
```

The optional occurrence ID provides a second identity check. An ID from another snapshot fails even when its assertion has identical endpoints. The reader verifies the full release and selected-scope manifests, the requested census Parquet and eligibility bitmap, the original row hash and occurrence ID, and the full catalogue and verifier receipt. Each result has the release, source and catalogue checksums. The output is private and an existing output with different bytes causes the command to fail.

For repeated interactive lookups, import the module from `scripts/adhoc`, open one `with open_lookup(census, scope, catalog, verifier_receipt) as reader:` context using `pathlib.Path` inputs, and call `reader.lookup(ordinal, expected_id)`. Each context authenticates and loads the 206 MB SQLite catalogue once, then caches the most recently requested census partition. The CLI creates one context per invocation.

## Reading a lookup

The frozen v10 citation index adds 1,827 native PMID-only positions and three numbered-title attributions. Supply `--v10-items PATH` or pass the path as `v10_items=` to `open_lookup`. The reader accepts the 211,683-byte `portable-items.tsv` or the complete `bacdive-citation-item-witnesses-774-20261212/verified/positions.tsv.gz`. It authenticates the supplied file once per session. On eligible originals, each resolved record has its own `v10_citation_items` list, matched by BacDive ID and native record pointer. Each item preserves the native PMID field names and types, the source role, and any separately attributed DOI and PMID. An unresolved item has a null attributed DOI. The top-level `v10_item_index_sha256` identifies which file was used.

The compact export uses four source files from the v10 work and item handoff, the PMID crosswalk, and the numbered-title inventory. From the evidence root, run the [export wrapper](../../scripts/adhoc/export_occurrence_v10_items_20261212.py) with `prepare` to build the compact table. The output SHA-256 is `c2d534781dd2c93cd33e6bda79d2dab2240400555da65a2dd420c08fcce7c421`. The [per-occurrence replay](../../scripts/adhoc/replay_occurrence_v10_items_20261212.py) exercises a physical pilot and then every original in the 774-case ledger. Run the same wrapper with `verify` for the [independent SQL comparison](../../scripts/adhoc/verify_occurrence_v10_items_20261212.sql). Both phases verify every staged output digest before publishing. The wrapper requires the named output directory itself and reuses a prior file only when its bytes match and its permissions are 0600. The comparison uses the physical locator table to reproduce the case results and count eligible originals across the release.

Use the release occurrence being reviewed for the lookup. Several eligible occurrences can share the same record and its bibliography. A record-level citation establishes where the work is mentioned. Field ownership and personal source reading require the evidence for that occurrence.

- `scope_disposition` reports eligibility under the selected exact ontology-tuple rule independently of source discovery.
- `release_locators` preserves each explicit strain endpoint and each qualifying pipe-delimited publication URL, including repetitions. It records the field and zero-based token position. `unresolved_release_inputs` gives the positions of BacDive-like tokens that fail the frozen locator rules.
- `record_resolution` distinguishes no explicit locator, all IDs missing from this raw download, mixed found and missing IDs, and all IDs found. Each ID retains all matching source record indices. An accession or a different source may still permit a separately verified cross-reference.
- `reference_doi` and `bibliography_doi` identify publication leads. `record_doi` identifies the BacDive data record. An untyped `text_candidate` retains its original role and span. The lookup includes its token text only when a typed DOI field elsewhere in the catalogue also contains that identifier. Otherwise it supplies a token digest and pointer. A numeric ratio in the frozen free text illustrates why this distinction matters.
- Each literal occurrence retains its pointer, character span and reference owner where applicable. A reference ID may have several owners. Record-internal field links show where BacDive points at that ID. The verifier separately attributes two malformed source fields using external bibliographic metadata. Each applicable record retains the original string, source pointer, PMID, available reference links and external attribution. Attributed leads are separate from the literal DOI list.

## Taxonomic controls

| Original release ordinal | Result | Saved JSON SHA-256 on M1 and M5 |
| --- | --- | --- |
| 3,019,806 | Eligible. KACC 16954 has no explicit BacDive locator in the three inspected columns. Its independently documented accession cross-reference can still recover bibliography. | `b6d60f5ec7f95534e627ff6bb60441dd34d112058ac92f4e5d5d26bb1fbff3c6` |
| 4,421,370 | Eligible. Both the subject and the publications field resolve to BacDive 140893. | `769c4077a430b575915a19b692964f3baa8f1fd89be3dd8284118cb7754dd547` |

The positive control preserves two reference DOI observations, one linked-bibliography observation and the versioned BacDive record DOI. The article DOI `10.1099/ijsem.0.000893` occurs independently in a reference and in the linked bibliography. Matching identifiers retain both pointers. Replaying the original raw download verifies all four observations, two reference entries and 102 record-internal reference links. Each receipt records zero scientific review credit. [Original accession and paper check](bacdive-doi-coverage-20261209.md#field-and-paper-check) · [Taxonomic selection and independent raw replay](../../scripts/adhoc/verify_taxonomic_lookup_canary_20261209.py)

To reproduce the positive control, run the replay script's `select` subcommand with `--bridge "$PRIVATE_AUDIT/bridge-full/locators.parquet"`, `--census` and `--scope`. Use its ordinal and occurrence ID with the release lookup, then call `verify --raw "$RAW_BACDIVE_JSON" --lookup "$SAVED_LOOKUP" --receipt "$PRIVATE_AUDIT/positive-raw-readback.json"`. The verifier checks the saved release and source identities and both original locator roles and token positions. It consumes the full download to check its hash and examines the selected record's bibliographic fields.

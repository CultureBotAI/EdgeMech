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

## Finding sources for an eligible occurrence

To identify what to retrieve, add both arguments below to the lookup above. Use a separate output path to retain an earlier raw lookup. The command verifies both files by SHA-256 before attaching any identities.

```sh
--doi-identities "$PRIVATE_AUDIT/bacdive-99-reuse-check-20261210/integrated-full.json.gz" \
--pmid-dispositions "$PRIVATE_AUDIT/bacdive-nlm-deleted-pmids-20261210/full-700.json"
```

The two inputs cover 84,671 distinct literal reference and bibliography DOI keys and resolve 26 exceptional DOI/PMID comparisons. Each typed mention gets its own `identity` at the original raw pointer. A StrainInfo DOI has a dataset role. An external article identifier applies only when the source strain, reference ID, role and pointer match its verified citation item. Record-version DOIs, text candidates and separately attributed malformed leads retain their original fields. For repeated lookups, call `load_identities` once and `attach_identities(report, identifiers, exceptions)` on each eligible report. [Full DOI census](https://github.com/CultureBotAI/EdgeMech/pull/688) · [PMID dispositions](https://github.com/CultureBotAI/EdgeMech/pull/702)

For example, release row 6,867,146 contains DOI `10.1099/00207713-37-4-465`. The MED record for the compared PMID 10319519 describes another paper. The lookup keeps the DOI for retrieval and sets `interchangeable_pmid` to null. The DOI-level comparison can recur on several mentions of one DOI. To attribute a PMID to a particular raw field, inspect its own reference entry. To assess a claim, check the source passage and the strain or group it describes.

## Reading a lookup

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

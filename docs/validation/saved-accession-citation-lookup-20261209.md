# Look up saved accession citations by release ordinal

The lookup recovers BacDive DOI and PMID identifiers from the 254 verified collection-accession partition reports. It preserves the record DOI, typed reference and bibliography observations, and the exact references linked to the matched collection field. Each positive observation retains its source location. Ambiguous accession candidates stay in the detailed lookup with their resolution status. Only uniquely resolved accession routes enter the accepted key roster. These are bibliographic leads for later review. [Saved occurrence results](https://github.com/CultureBotAI/EdgeMech/pull/388)

## Verified occurrence

Release ordinal 3,019,806, accession KACC 16954, points to BacDive record 140893. The matched collection field links to DOI `10.1099/ijsem.0.000893` and PMID `26763907`. The same DOI occurs in the record's reference and bibliography fields. A second DOI, `10.1099/ijsem.0.004332`, appears only as a record reference in this result. The record's deposit DOI is `10.13145/bacdive140893.20240510.9`. The complete reconstructed accession and explicit-locator results match the original independently raw-verified pilot. [Original pilot](https://github.com/CultureBotAI/EdgeMech/pull/329)

The saved lookup SHA-256 is `0b7b2cea44e47b1ce48db328f8e1ab0cc98ec39401f3a978d0d685250959110b`. Its one-ordinal key roster SHA-256 is `438e59e3235227463c46dc1ba84d99772c12417a519e625a199128355c8b5e77`. Both were reopened and compared before running the complete key roster.

## Distinct identifiers in the complete saved accession population

Across 326,071 supported occurrences, 319,740 had a uniquely resolved accession. Their typed record bibliography contains **83,013 distinct DOI keys**. This is the union of 48,244 reference DOI keys and 37,956 bibliography DOI keys, with 3,187 keys shared. The corresponding collection fields supply **1,675 distinct literal DOIs and 1,263 distinct PMIDs**. The same publication may have both identifiers.

| Provenance role | Distinct keys | Eligible occurrences on uniquely matched routes |
|---|---:|---:|
| BacDive record deposit DOI | 61,745 | 319,740 |
| DOI in a record reference | 48,244 | 317,341 |
| DOI in a bibliography field | 37,956 | 184,534 |
| Literal DOI at the matched collection field's reference | 1,675 | 34,793 |
| PMID at the matched collection field's reference | 1,263 | 12,434 |
| Untyped text corroborated by a typed DOI elsewhere | 1 | 9 |
| Externally attributed malformed record-level DOI lead | 1 | 4 |
| Externally attributed malformed field-level DOI lead | 0 | 0 |

The complete private roster contains the sorted keys for each role. Its SHA-256 is `44d1a5516aa27295764d52a8ff3b651d188dcc902eac8ce31214b3e0836d1a06`, with 5,947,921 bytes. Readback reproduced each cardinality from the saved lists. The supported, uniquely matched and field-linked occurrence counts also matched the independently verified accession aggregate. The deposited records and source references provide retrieval leads. Scientific and production review credit remain zero.

## Offline use

Run `scripts/adhoc/lookup_saved_accession_citations_20261209.py lookup --ordinal NUMBER`. Common required inputs are the #388 aggregate JSON (`--accepted`), its partition reports and receipts (`--reports`), the frozen census and selected scope directories (`--census`, `--scope`), the verified DOI catalogue and catalogue readback (`--catalog`, `--catalog-verifier`), the collection-accession index (`--index`), and a private JSON output path (`--output`). Add `--occurrence-id` to require a particular original occurrence identity.

The single-occurrence lookup opens the relevant census shard and checks the eligible bit, original row hash, occurrence ID, accession endpoint roles and explicit locators. The accepted #388 aggregate binds the hashes of the saved report and its successful readback. The existing factored-report reader expands the source records and verifies the per-field content hashes. This needs neither a network connection nor another scan of the raw BacDive download.

### Prepare a neutral collection-accession packet

Run `lookup` with the original ordinal, its expected `--occurrence-id` and the inputs above. Reopen the private output. The following query keeps the release locators, accession resolution, alternative records, and the collection fields and parent references for each candidate. [Packet omission](https://github.com/CultureBotAI/EdgeMech/issues/537)

```sh
jq '.result | {
  ordinal, occurrence_id, row_sha256, accession_state, unsupported_strain_endpoint_roles,
  release_locators: .explicit_release_lookup.release_locators,
  routes: [.accession_routes[] | {
    collection_token, endpoint_roles, resolution: .route.resolution,
    selected_record_pointer: .route.selected_record_pointer,
    candidates: [.route.candidate_records[] | {
      bacdive_id, record_pointer, matched_collection_fields
    }]
  }]
}' "$lookup_output"
```

Read `matched_collection_fields[].field_owner_references` for each matching field. Keep its raw reference ID and token pointer, resolution and every candidate reference pointer, including repeated or unresolved inputs. An empty `literal_reference_dois` list records the DOI result for that target. A target can still identify a collection catalogue. To report its URL, reopen the exact `reference_pointer` in the authenticated original BacDive record and record the literal value and its pointer. Retain the full lookup as the source of DOI roles and pointers. The explicit-locator catalogue’s `record_internal_field_reference_links` covers only reference IDs with DOI observations.

For example, at original 6,559,546 the accession CECT 5830 matches two raw records. The release subject identifies BacDive 19. Its collection parent 17309 resolves to `/83/Reference/0`, where `doi/url` contains the DSMZ catalogue URL for DSM 23926. The accession-only route stays ambiguous, and the other record retains its own parent. If the release and available source evidence leave the record unresolved, keep the alternatives. This packet supplies source locators and adds zero review credit.

Use `keys --ordinal NUMBER` for the accepted accession identifier set on one saved row. Use `keys` alone for distinct identifiers by provenance role across the accepted population. This mode reads each accepted report and the two authenticated SQLite inputs without reading census partition rows. Graph-provided citations and the earlier explicit-BacDive baseline are separate from this accession roster. Keys in more than one role occur once in each relevant role; the distinct typed record-bibliography total is the union of reference and bibliography DOI keys. An externally attributed malformed DOI lead remains separate from literal DOI observations. A matching untyped token requires a separate typed occurrence in the catalogue to enter the typed-text corroboration category.

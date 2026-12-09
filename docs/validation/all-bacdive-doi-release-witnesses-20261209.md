# A release witness for each typed BacDive reference and bibliography DOI

The private index identifies the raw field and an eligible release occurrence for all **231,355 typed reference and bibliography DOI mentions** in the retained download. These mentions have **84,671 distinct normalized DOI keys** across 98,450 strain records. Of these keys, **46,260 identify versioned StrainInfo datasets**. The remaining 38,411 have unclassified resource types under this check. A separate witness table covers all 99,392 raw records, including the 942 without a typed reference or bibliography DOI. The previous coverage census counted 4,346,068 eligible occurrences with explicit BacDive bibliography. This index supplies traceable examples within that population and adds zero assessed claims or production reviews.

| Raw source scope | Mentions | What is retained |
| --- | ---: | --- |
| Reference entry | 173,899 | DOI string and offsets, raw record and reference pointers, local reference ID and original JSON ID type |
| External bibliography | 57,456 | DOI string and offsets, exact field pointer and raw record ID |
| Database record DOI | 99,392 | Preserved separately in the original catalogue |
| Untyped text candidate | 2 | Preserved separately in the original catalogue |
| Malformed DOI fields | 2 | Preserved with original attribution in the catalogue readback |

The writer selects the first eligible subject locator for each raw strain. When a subject locator is unavailable, it selects the first publications locator, then the first object locator. Within a field it chooses the lowest original token index. All 99,392 actual strain records have a subject witness. Each witness retains the exact original release ordinal, occurrence ID, row hash, source field, token index, token text and character offsets. A record-level association alone cannot establish that a paper supports that edge, or that a particular mention belongs to an observation field.

## Reproduce the index

Use the reviewed DOI catalogue, its replay receipt, the full explicit-locator bridge with its manifest, the eligible BacDive aggregate, the original release census and the all-ontology-matches-excluded scope. The writer authenticates each of these sources and checks each selected witness against its original row and its eligibility bit. The raw-to-reference check uses both the original record and its reference-entry pointer. Repeated mentions are separate rows even when they have the same DOI and the same witness.

Run `scripts/adhoc/bacdive_doi_release_witnesses_20261209.py --help` for the input path arguments. Run with `--phase pilot --output <private>/pilot` first. DOI `10.1099/ijsem.0.000893` occurs in four bibliography fields and one reference entry across four records. All five raw locations reopen, including two different fields in the same record. The four witness ordinals independently match the first subject occurrence for each strain. Then run the same command with `--phase full --output <private>/full`. Each output directory contains two Zstandard Parquet files and a hash manifest. The writer compares every saved row to the original catalogue projection and the selected original witness.

| Private output | Pilot SHA-256 | Full SHA-256 |
| --- | --- | --- |
| mentions.parquet | `515883fb3cd763eedd9a39d7454dd2978851161b53480a4572ce982f3f3e2f92` | `c5de277273e2ac143f2423a2eec985ab8ea28274ff43028c53391385be3eb0fa` |
| witnesses.parquet | `7643f3a0f00b4ca616e12da8092f027a7b3e567a2a307714a5f1e8fd2628e69d` | `0e17b1d3d6e9d9d6465ca0cda051a3faaf050adda1132e709b369377c75c55bc` |
| manifest.json | `6f41e56ade10286deaf71c9fb8c82cd077c803ce66d3d64c9901a94f9f5a3e70` | `89b8c8ecf7001752a3b79f6e5ce720922f6dc2d80895bfae226a29b3120251a6` |
| Independent raw and release readback | `48595b0626fd67900d570a60102b013077b2e0305dd062d4685871b115b57c8d` | `1bf2800aa286b647b0ea364477506a8389d52b4737afb174ca4b0fb7afa9b70d` |

The [independent verifier](../../scripts/adhoc/verify_all_bacdive_doi_release_witnesses_20261209.py) reopens the original BacDive JSON, the 17,637,435-row graph TSV and the release eligibility bitmaps. It reconstructs raw DOI positions and reference identifiers and selects the preferred eligible graph occurrence for each strain directly from those inputs. Run it with the writer's phase and output directory, the original source paths and a new private output file. Both pilot and full receipts passed this check.

The original catalogue and bridge preserve the complete download roles and four million eligible occurrence links for further joins. [BacDive DOI inventory](bacdive-doi-coverage-20261209.md) and [explicit-locator review scope](https://github.com/CultureBotAI/EdgeMech/pull/316).

## Portable DOI key roster

The complete sorted roster fits in a 285,713-byte gzip file. It contains 84,671 normalized DOI keys from typed reference and bibliography fields, one UTF-8 key per LF-terminated line. It includes all 83,013 accession-derived bibliographic DOI keys and 1,658 more keys outside that subset. Repeated source mentions and their distinct roles remain available in the Parquet. [Accession lookup and role counts](https://github.com/CultureBotAI/EdgeMech/pull/393)

Run `scripts/adhoc/export_typed_bacdive_doi_roster_20261209.py` with `--phase pilot`, its verified mentions Parquet and independent verification receipt, the original catalogue, the #393 accession roster and a private output directory. Reopen `typed-doi-keys.txt.gz` and its `verification.json` before using `--phase full` with the corresponding full inputs. The exporter compares decompressed bytes directly with the original SQLite projection sorted using binary collation and verifies subset containment by key membership. Gzip uses an empty filename and timestamp zero.

| Complete roster | Bytes | SHA-256 |
| --- | ---: | --- |
| Gzip | 285,713 | `82fadd10ca92289a5253388bc1f272c553f79f285f2bef344f79115d513237f0` |
| UTF-8 text | 2,012,639 | `7d897fe8105aec48345c8914241f2feb990e5a34e8af5d0ab6c30a40989ee082` |

Independent SQLite CLI readback reproduces the UTF-8 digest. The private full verification receipt SHA-256 is `ee7b878f127969ff0b9f6d77b22a23b2638e9a6adf1cd34f07c399453bf8bf9f`.

## DOI resource types

StrainInfo registers dataset DOIs for versioned individual strain records. In the frozen normalized roster, the exact pattern is `^10\.60712/si-id[0-9]+\.[0-9]+$`. For example, the original BacDive field at `/497/Reference/10/doi~1url` cites `10.60712/SI-ID49303.1`. DataCite registers this as a dataset with title “StrainInfo SI-ID 49303.1.” The resource assigned the DOI determines its type. The reference field’s label can describe the database as a whole. [DOI naming convention](https://doi.org/10.1093/database/baaf059) · [DataCite dataset registration](https://api.datacite.org/dois/10.60712/si-id49303.1)

| Source population | Typed DOI keys | Versioned StrainInfo datasets | Remaining resource types unclassified |
| --- | ---: | ---: | ---: |
| Complete September BacDive roster | 84,671 | 46,260 | 38,411 |
| Accession-derived subset | 83,013 | 44,863 | 38,150 |
| Outside the accession-derived subset | 1,658 | 1,397 | 261 |

The last column can include articles, datasets from other sources and other resources. Verifying a paper or its support for an edge remains a separate review. Each key still has the original literal, field role and occurrence witnesses.

Reproduce the counts using the original gzip and its verification receipt, the frozen SQLite catalog, the #393 `all-unique-keys.json`, and the saved DataCite control response (SHA-256 `f7d6cfbcb79584e7b4d60d427395281116576892718c02115683662b866f3f68`).

```sh
umask 077
python scripts/adhoc/qualify_bacdive_doi_resource_types_20261209.py \
  --phase canary --roster "$ROSTER" --roster-receipt "$ROSTER_READBACK" \
  --catalog "$CATALOG" --accessions "$ACCESSION_KEYS" \
  --datacite "$DATACITE_CONTROL_JSON" --out "$PRIVATE_OUT/canary.json"
```

The canary selects the verified dataset key in both source populations. Reopen the saved result, then run the same command with `--phase full` and `--out "$PRIVATE_OUT/full.json"`. The full pass compares the entire decompressed roster to the independent SQLite projection, checks exact containment of the accession subset and records per-class key digests. It does not require a lookup request for each DOI.

| Resource-type receipt | SHA-256 |
| --- | --- |
| One dataset DOI | `ebd7cf0ed527bb4a1b4f57fd5078f3ebe00a6e65792e53e9ab5049c845ec19e0` |
| Complete roster and accession subset | `73a8d18fbd0389223742a212b38abac1d20c8263d0984b7f4e5eb0ba689c248e` |

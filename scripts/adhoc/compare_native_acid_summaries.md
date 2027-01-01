# Native evidence for the September MetaTraits negative acid-formation group

The frozen release contains 16,631 ordinary MetaTraits rows with predicate `METPO:2000028`. For 15,285 rows, the preferred names of both released endpoints identify one species-summary item that reports a negative majority and the same positive percentage. This is a source comparison. An individual scientific review also requires interpretation of the biological claim, relationship and endpoints.

| Released positive percentage | Physical rows | One matching native summary | Native taxon name unmatched | Native trait name unmatched within the taxon |
| --- | ---: | ---: | ---: | ---: |
| Zero | 16,414 | 15,090 | 18 | 1,306 |
| Greater than zero | 217 | 195 | 0 | 22 |
| Total | 16,631 | 15,285 | 18 | 1,328 |

The remaining 1,346 rows require further evidence. The comparison uses exact preferred labels, which can miss a source synonym or a chemical name normalized by the producer. Each result counts physical released rows, preserving repetitions. A missing match does not establish a source error. The 195 confirmed rows with a positive minority retain that qualification.

## Reproduction

Run `scripts/adhoc/compare_native_acid_summaries.py --manifest INPUT.json --pilot --output PILOT.json` with Python, inspect the single-row result, then run the same command without `--pilot` and select a fresh output file. The pilot uses the two endpoint identifiers and released percentage in the manifest. It reopens the same input files and verifies the native line, zero-based item index, observation count and contributing database count. The pilot on September original 649242 found ten observations across one database and 10% positive.

The pilot reports one physical row. It uses every released endpoint pair to detect ambiguous names, just as the full pass does. JSON numbers in the manifest and native summaries are read at their written decimal precision. Boolean or string percentages cannot establish numerical agreement.

The input manifest has three file entries, each with a local `path` and `sha256`. Relative paths resolve against the manifest's directory.

- `projection` is the headerless sorted release group from the [producer reconciliation](https://github.com/CultureBotAI/EdgeMech/pull/1690). Its 13 columns are subject, predicate, object, relation, primary knowledge source, knowledge level, agent type, positive percentage, original object, original subject, publications, unit and value. September SHA-256 is `b23f9a335dfc97643a2c7507ad21fa6b718bc5687853d3175a2c625128290d59`.
- `nodes` is the merged KGX node TSV. September SHA-256 is `0e5aa4e0c510e1ad3476d4298f21189a61f20b73b385d6c1ba60bbb36dd8b3a5`.
- `native` is the plain-text species-summary JSONL distributed with the suffix `.jsonl.gz`. SHA-256 is `1881360fb0ae1f28bdbd7d307ed0f7815044b0aa8ad0d769e0ee68f64d431ce7`.

For the September pilot, set the fourth entry, `control`, to the following object.

```json
{"subject":"NCBITaxon:1590","object":"CHEBI:16443","positive_percent":10,"native_line":25023,"summary_index":82,"observations":10,"databases":1}
```

A match requires the exact species name and the exact source item name formed by prefixing the object's preferred name with `builds acid from: `. The item must be discrete and indicate a negative majority. Its numeric positive percentage must agree with the release. The displayed majority may be rounded to its printed precision. Ambiguous routes and missing labels have their own outcomes. The output contains counts and the manifest digest. Individual phenotypes, article evidence and adjudications remain in the case records.

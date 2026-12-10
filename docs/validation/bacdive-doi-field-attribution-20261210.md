# Field attribution of the BacDive DOI roster

The frozen BacDive export contains 84,671 distinct normalized DOI keys in typed reference or bibliography fields. In 49,659 cases, at least one raw field's `@ref` uniquely identifies a reference item containing that DOI within the same record. A further two keys occur in reference items without a matching field link. The remaining 35,010 occur exclusively in bibliography fields.

| Source of a typed DOI mention | Mentions | Distinct keys present |
| --- | ---: | ---: |
| Reference item identified by one or more field links | 157,828 | 49,659 |
| Reference ID with field links but multiple candidate items | 0 | 0 |
| Reference item without a matching field link | 16,071 | 2 |
| Bibliography field | 57,456 | 38,209 |

The mention column partitions 231,355 raw occurrences. A key can occur in several classes. For a key-level partition, the first matching row of the table takes precedence. Each record-local reference ID is resolved against the item's pointer, including same-ID siblings with no DOI. Multiple referring fields leave the mention count unchanged. Repeated DOI tokens in the source each count once. The population excludes the record's own version DOI and free-text DOI candidates.

The table describes provenance within a raw record. A linked field can describe a catalogue, database or method. To establish support for a released edge, match its producer and property to the specific field and inspect the relevant source. The aggregate adds zero individual reviews or production admissions.

## Reproduce

Use the frozen raw-derived catalogue, its independent full verification and the sorted compressed typed-key roster. The program checks their SHA-256 digests. Select one exact normalized key for a pilot, reopen its output, then omit `--doi` for the complete inventory.

```sh
python scripts/adhoc/measure_bacdive_doi_field_attribution_20261210.py \
  --catalog "$CATALOG" --catalog-readback "$READBACK" --roster "$ROSTER" \
  --doi "$PILOT_DOI" --out "$PRIVATE/pilot.json"
python scripts/adhoc/measure_bacdive_doi_field_attribution_20261210.py \
  --catalog "$CATALOG" --catalog-readback "$READBACK" --roster "$ROSTER" \
  --out "$PRIVATE/full.json"
```

The one-key pilot preserved four bibliography mentions and one uniquely linked reference mention. The complete run compared every key with the roster, reconciled both typed source totals with the raw verification and reopened the saved JSON. The private result SHA-256 is `800c089357544b24c0b72c6dc7838cff0e640653c59f4976aeb4d502e862eb5c`.

An independent catalogue query checked the exact reference-item pointer before resolving its field links. It reproduced all 84,671 per-key count vectors, including 3,199 keys present in multiple classes. To repeat this verification, run `scripts/adhoc/crosscheck_bacdive_field_doi_counts_20261210.py` with `--phase pilot` and then `--phase full`, and compare each output with the corresponding primary report using `scripts/adhoc/compare_bacdive_field_doi_vectors_20261210.py`. The complete independent report SHA-256 is `fbef2895c2c9ae17ea88b4f6591cfb09d0cd871fca4f18214a9ea2d2ec562fab`; the comparison receipt SHA-256 is `5c4f01bed57b4ac97c2c34ec39dfea6cd476d31d99c5472cfa2e1d4856429857`.

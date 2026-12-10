# Collection-catalogue citation links for signed BacDive fields

Of the 8,296 eligible September BacDive signed Gram-stain occurrences without a typed DOI on their cited observation, **7,962 have a catalogue accession that matches a literal deposit token on the same raw BacDive record**. This identifies a cited collection record. Its online availability and support for the observed sign require a separate source read. The lookup used frozen local inputs and added zero acquisitions, scientific assessments, calibration or production credit. [Signed-field source](https://github.com/CultureBotAI/EdgeMech/pull/619) · [Existing accession index](https://github.com/CultureBotAI/EdgeMech/issues/321)

| Signed occurrence | No direct DOI | Match to its own raw deposit | No such match |
|---|---:|---:|---:|
| Positive | 3,692 | 3,486 | 206 |
| Negative | 4,604 | 4,476 | 128 |
| Total | 8,296 | 7,962 | 334 |

The 8,296 occurrences contain **8,410 observation-to-reference bindings**. Of these, 7,941 have a matching accession on a single raw record and 23 have the same literal accession on this record and at least one other. Those 23 bindings retain their ambiguity. A further 415 bindings lead to a generic KCTC landing page, 29 have no source URL, and two point to the same legacy journal item. An occurrence can have multiple bindings.

Among the 334 without a deposit match, 308 have only the generic KCTC page, four have that page alongside a reference without a URL, 21 have only references without a URL, and one has only the legacy journal item. The 7,319 occurrences with a typed direct field DOI were outside this partition. Across both disjoint groups, 15,281 of the original 15,615 have either a typed field DOI or a catalogue accession matched to the same raw record.

## Reproduction

The reader follows the signed raw observation to its own reference ID and unique source item. For the historical Pasteur strain-sheet URL, the sole catalogue query value and the parenthesized identifier in the source label must agree. It compares the decoded accession literally against individual comma-delimited deposit tokens. It uses the verified accession index to look for other raw records with the same literal token and reopens the projected raw field for each candidate. Punctuation and case are preserved and surrounding whitespace is stripped. The private output retains field, source-item and deposit pointers, with a zero-based deposit token position. A generic site URL supplies no accession in this comparison.

Run the single source-link lookup and verify the written gzip before the full cohort. The full writer verifies the accepted canary checksum and compares its row to the full readback.

```sh
reader=scripts/adhoc/verify_signed_field_catalogue_links_20261210.py
set -- --fields "$FIELDS_620" --accession-index "$INDEX_321"
uv run --frozen python "$reader" "$@" --ordinal 7171041 --out "$PRIVATE/pilot.json.gz"
uv run --frozen python "$reader" "$@" --pilot "$PRIVATE/pilot.json.gz" --out "$PRIVATE/full.json.gz"
```

| Private product or input | SHA-256 |
|---|---|
| Signed-field cohort | `4a8f0943df2f24d299084edf1977b6012ad1b8c47388b54ff58d991a45693686` |
| Frozen raw BacDive source | `57344e55e5683d168b735b6f186fd239d5637820d0c1559a210945bca883cea2` |
| Accession index | `eed7c10103e5c81929520d6d0e06d75294d6505e32376bc94eca7f8fd1c8c4bc` |
| Independent index readback | `98ad1d47a0dea8fc40109adb8e5e36c18319200ca49528fd0a4c6c056d031c4b` |
| Verified one-original canary, 734 bytes | `93576221f0f230e83cf6f648d88f9aa2039555b4e2d56e41e20ec4d185903d4b` |
| Full 8,296-original lookup, 904,782 bytes | `a69f2e86dcac04ec87e9f4b12061204f623664b05be0813636aa871343d69251` |

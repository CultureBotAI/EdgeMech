# Look up indexed publications for six original BacDive references

This companion to the [original occurrence lookup](https://github.com/CultureBotAI/EdgeMech/pull/324) adds the four external DOI/PMID pairs established in [the bibliographic identity review](https://github.com/CultureBotAI/EdgeMech/pull/531). Each match is restricted to an eligible occurrence with an explicit frozen BacDive locator and the exact reviewed raw reference. It records the submitted DOI and character span, integer reference identifier, original resolver response, and independently identified acquisition DOI and PMID. The complete earlier lookup, including other record bibliography, version identifiers, field-owner pointers and any unresolved entries, is available under `native_lookup`.

The single-source and original-ordinal modes agree byte for byte on Sullivan's BacDive 17481, original 6,479,799, raw item `/17235/Reference/2/doi~1url`. The six-source replay used one preferred eligible witness per raw record from [the original release witness table](https://github.com/CultureBotAI/EdgeMech/pull/402). These six are examples for the six reviewed raw items. The ordinary ordinal lookup can also find the same items on other eligible original rows explicitly linked to those records.

| Citation | BacDive IDs | Preferred original ordinals | External acquisition PMID | Same-record indexed DOI |
| --- | --- | --- | --- | --- |
| Sullivan | 17476, 17481 | 6,477,741 and 6,479,799 | 12752818 | Absent in both |
| Cleenwerck | 12, 13 | 3,225,127 and 3,296,267 | 12361257 | Separate bibliography mention in both |
| Warnick | 2841 | 6,699,810 | 12148621 | Separate bibliography mention |
| Qin | 5731 | 6,941,573 | 17391365 | Separate bibliography mention |

The printed Cleenwerck DOI redirects to an unrelated paper; its indexed target is recorded separately. Warnick's redirect points to the bibliographically verified publication. The submitted Sullivan and Qin strings returned 404. Sullivan contributes one additional acquisition DOI relative to the typed raw roster. The other three indexed DOIs retain their original bibliography roles within the corresponding raw records. All four PMIDs on the supplemental matches come from external bibliographic evidence. An article's relevance to an individual edge still requires claim-specific review. This lookup yields zero scientific, calibration and production reviews.

Pass the two #531 identity/redirect receipts in `$IDENTITY_DIR`, the frozen #402 full manifest and mentions Parquet in `$WITNESS_DIR`, and the #402 independent original readback in `$WITNESS_PROOF`. Use the same #324 census, scope, catalogue and verifier as the original lookup. The launcher authenticates the input bytes and writes a new private output file. Run one input first:

```sh
python scripts/adhoc/lookup_bacdive_acquisition_aliases_20261210.py \
  --identities "$IDENTITY_DIR" --witnesses "$WITNESS_DIR" --original-readback "$WITNESS_PROOF" \
  --census "$CENSUS" --scope "$SCOPE" --catalog "$CATALOG" --verifier-receipt "$CATALOG_PROOF" \
  --source-pointer '/17235/Reference/2/doi~1url' --out "$SULLIVAN_OUT"
shasum -a 256 "$SULLIVAN_OUT"
```

After checking the actual one-item result, repeat with `--ordinal 6479799` in place of `--source-pointer` to query a release row, or `--all-witnesses` for the six preferred originals. Choose a fresh output path in each invocation. Single-ordinal mode also accepts `--occurrence-id` to require the expected original identity.

| Private output | SHA-256 |
| --- | --- |
| Sullivan, either lookup mode | `aa44a50a4841953deca21753b513dc1e4a46a9d4f422e5f2d1a366625170fab1` |
| All six | `5df5428e46e67bb5f770bb0c19a93893546347c086cef346d34d8a863ae4ef29` |

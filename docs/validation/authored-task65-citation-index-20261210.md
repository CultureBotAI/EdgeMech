# Direct BacDive citation coverage for 191 authored originals

The direct release lookup resolved raw BacDive records for 144 of 191 individually reviewed September originals. Their records contain 275 distinct acquisition DOIs. Forty-seven originals have no explicit BacDive identifier in the supported release columns. The five Task65 additions were independently enrolled by ordinal, occurrence identity and physical row digest. One resolves through the direct route and four have no explicit locator. [Previous 186-original product](https://github.com/CultureBotAI/EdgeMech/pull/719) · [Task65 census](https://github.com/CultureBotAI/EdgeMech/pull/722)

| Distinct identifiers by role | Previous 186 | Added five | Shared | New | Combined 191 |
|---|---:|---:|---:|---:|---:|
| Acquisition DOI | 195 | 84 | 4 | 80 | 275 |
| StrainInfo dataset DOI | 62 | 1 | 0 | 1 | 63 |
| BacDive record-version DOI | 91 | 1 | 0 | 1 | 92 |
| Typed reference DOI | 101 | 7 | 4 | 3 | 104 |
| Typed bibliography DOI | 184 | 78 | 0 | 78 | 262 |

All 144 originals with a direct raw record have at least one acquisition DOI in their saved case reports. Of these, 143 belong to the previous 186 originals and one is a Task65 addition. The 19 rows added in the previous revision omit an optional index-level key count. The reader measures both counts from the individual reports.

The 84 acquisition DOIs come from a single raw record and describe its record-wide citations. Its individual cell-shape observations have their own field-reference links. Each raw role can overlap another role. These counts identify records and publications and award zero new scientific review or production credit. [Field-specific source inventory](https://github.com/CultureBotAI/EdgeMech/pull/699)

The separate authenticated MicrobeDecoder CSV lookup contributed 27 record-wide acquisition DOIs for 18 of the earlier 43 originals without an explicit release locator. Eight keys are also in the current 275; 19 add to them. Together the two routes give 294 distinct acquisition keys across 162 originals. The four newly enrolled originals without direct locators were outside that 43-row comparison. The separate report preserves the two corrected IDs and one held source-strain mismatch. [Native CSV source](https://github.com/CultureBotAI/EdgeMech/pull/720)

Rebuild first with one real original, then with all five. Both invocations call the existing frozen lookup. The full run requires the exact 90,132-byte pilot already written to its private output directory. It verifies and copies all 191 predecessor manifest members unchanged. The older manifest is retained as `SHA256SUMS-186`; all new member references are relative to the private output directory.

```sh
reader=scripts/adhoc/extend_task65_authored_citations_20261210.py
uv run --frozen python "$reader" --evidence "$B" --census "$CENSUS" --out "$PRIVATE" --phase canary
uv run --frozen python "$reader" --evidence "$B" --census "$CENSUS" --out "$PRIVATE" \
  --phase full --enrollment "$PRIVATE/enrollment-five.tsv"
(cd "$PRIVATE" && shasum -a 256 -c SHA256SUMS)
```

| Verified private artifact | SHA-256 |
|---|---|
| Five original physical identities | `37c364d97fda5ad9bbc2fe7a3138b1ed1f1ccb43cb5356653df7e9dc877bddf6` |
| Pilot report, byte-identical to its previous lookup | `0bc07dba950fb3f70a2ceae4a19f4de1b8aabe359c9b0ef93435068faac501b6` |
| Direct 191-original index | `a72decd6019160f681c6f79474ea0f815b3ab950b49fcc50ee55edf8ae2874de` |
| Comparison with the separate native route | `199c2939f10a82457a4505ff92b803a39da4158b6a7d6333018d284a973d8674` |
| Manifest for all 201 members | `e22374e6d9e3084274872172ca24ad31afa34122143897cb6611fb7166e6e070` |

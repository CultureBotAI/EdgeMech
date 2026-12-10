# DOI sources on explicitly reached BacDive records

All **84,671 typed citation DOI keys** in the frozen September BacDive catalogue occur on records reached by eligible release edges. The previously verified direct-lookup index has an exact strain-subject witness for each of the 99,392 raw records, including 942 records without a typed citation DOI. Across the 16,044,752 eligible physical originals, 4,385,823 have an explicit BacDive locator, 4,384,652 reach a raw record, and 4,346,068 reach a record with a typed citation DOI. A subject witness establishes record access. The source field behind a particular graph assertion requires its own evidence. [Witness index](https://github.com/CultureBotAI/EdgeMech/issues/321) · [Release scope](https://github.com/CultureBotAI/EdgeMech/pull/324)

| Where the literal occurs across the reached records | Distinct keys | Identity evidence |
|---|---:|---|
| Field-linked reference only | 46,460 | 46,260 match the StrainInfo dataset pattern. MED matched 101. Crossref confirmed 94 journal articles and one book. Four literal registry misses have independently identified publication aliases. |
| Field-linked reference and bibliography | 3,199 | All 3,199 matched the DOI indexed in MED. |
| Bibliography only | 35,010 | MED matched 34,985. Crossref confirmed the other 25 literal DOIs as 24 journal articles and one posted work. |
| Unlinked reference only | 2 | One matched the DOI in MED and one is a Crossref posted work. |

The 231,355 typed mentions comprise 157,828 references with a unique same-record citation item, 16,071 reference mentions without an incoming field link, and 57,456 bibliography mentions. No typed mention had an ambiguous field link. A raw citation can have many referring fields. MED agreement establishes an indexed identifier match. Crossref resource types are reported where checked. [Independent field attribution](https://github.com/CultureBotAI/EdgeMech/pull/735) · [DOI and PMID identities](https://github.com/CultureBotAI/EdgeMech/pull/688) · [Secondary registry checks](https://github.com/CultureBotAI/EdgeMech/pull/695)

The 99,392 record-version DOI keys occur outside the typed citation set. Two untyped text candidates occur separately. One also appears on a typed citation and the other has no typed occurrence. The counts add zero article reads, edge assessments or production credit.

## Reopen an exact key

Set `B` to the private evidence root, `CENSUS` to the frozen physical release census, and `OUT` to an existing private directory. Supply the normalized key. Use `--witness-ordinal` to select one canonical subject witness from the index. The private result preserves each raw spelling, character span, literal citation item, referring field pointers, canonical subject witness and DOI identity basis.

```sh
python scripts/adhoc/lookup_reached_bacdive_doi_20261210.py \
  --root "$B" --census "$CENSUS" --doi "$DOI" --out "$OUT/lookup.json"
```

The verified one-original pilot returned a bibliography mention and a distinct field-linked citation for the same literal key. The complete cross-tab reopens that pilot and compares the release-linked mention counts for every key and raw role to the authenticated DOI roster. The key lookup uses the canonical subject witness for each reached record. For another particular release original, use the existing ordinal-based citation lookup. [Per-original lookup](https://github.com/CultureBotAI/EdgeMech/pull/704)

```sh
python scripts/adhoc/lookup_reached_bacdive_doi_20261210.py \
  --root "$B" --census "$CENSUS" --full-after-pilot "$OUT/pilot-checked.json" \
  --out "$OUT/full-checked.json"
```

The frozen pilot SHA-256 is `7e54ff9363bdb88d8a900c8cad4b5e3fadcb800acf1e160bfb920620fb9b8bda`. The full 3,819-byte report SHA-256 is `da58d264f4892e42b1d9669f4a7a44eaae3a3b1af48ffeeb62abe5c90f32613b`.

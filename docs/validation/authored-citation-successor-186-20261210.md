# BacDive citation attachments for 19 additional authored originals

All 19 added September occurrences resolved to a unique BacDive record and have a DOI on the reference cited by the corresponding observation. Sixteen are signed Gram-stain assertions and three are utilization assertions. Together they link to three distinct field-owned DOI keys. Two of those keys were already present among the original 167 records' acquisition identifiers. The lookup verified each eligible physical row, signed endpoint and item pointer. It added no scientific reviews. [Verified census](https://github.com/CultureBotAI/EdgeMech/pull/708) · [Deployed predecessor](https://github.com/CultureBotAI/EdgeMech/pull/711)

| Distinct keys in each role | Previous 167 | Additional 19 | Shared | New | Combined 186 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Acquisition identifiers from typed reference or bibliography entries | 192 | 7 | 4 | 3 | 195 |
| StrainInfo deposit identifiers | 61 | 2 | 1 | 1 | 62 |
| BacDive record-version identifiers | 76 | 18 | 3 | 15 | 91 |
| Literal DOI on any reference item | 99 | 7 | 5 | 2 | 101 |
| Literal DOI in the record bibliography | 182 | 4 | 2 | 2 | 184 |

Role counts overlap. The physical reference item and field pointer distinguish the three field-owned keys from other works cited elsewhere in the same record. Evidence of a field citation alone leaves the paper’s claim, method and applicability for scientific review. Across all 186 release originals, 143 have explicit BacDive locators with raw records and 43 lack an explicit locator in the supported columns. The 167 predecessor reports and index retain their original bytes. [Gram-stain field inventory](https://github.com/CultureBotAI/EdgeMech/pull/619) · [First utilization inventory](https://github.com/CultureBotAI/EdgeMech/pull/646) · [Second utilization inventory](https://github.com/CultureBotAI/EdgeMech/pull/660)

## Reproduction

Use the verified M1 source layout, September census directory and Python environment from the deployed lookup. The pilot uses one enrolled occurrence from the private case list. The full path checks the complete pinned pilot before reading the 19 and copies the previous reports from the deployed directory after verifying their hashes.

```sh
set -eu
reader=scripts/adhoc/extend_authored_citation_index_20261210.py
python "$reader" --evidence "$EVIDENCE" --census "$CENSUS" --out "$OUT" --ordinal "$PILOT_ORDINAL"
python "$reader" --evidence "$EVIDENCE" --census "$CENSUS" --out "$OUT" \
    --enrollment "$OUT/enrollment-19.tsv" --pilot "$OUT/pilot.json"
(cd "$OUT" && shasum -a 256 -c SHA256SUMS)
```

The private directory can be verified on another host using the manifest below and its 191 relative file entries. Rebuilding from the portable enrollment also needs the pinned release, catalogue, field inventories and previous reports. All case-to-paper mappings stay in that directory.

| Artifact | SHA-256 |
| --- | --- |
| Portable 19-row enrollment | `a4b2363c825fe160df39462c0db9cc1c94b533e5308fc80a558b73fe18cbd76f` |
| First end-to-end result | `f3601598bb14fe2fc8bc45f1066637966c7fb1af08b83debe8a4d34410b3a25d` |
| Cumulative index | `4c1e5b8e9b629cf62a43636ee9e713ac5f1856ce140ee160a0c03c7a42787846` |
| Relative-path checksum manifest | `7c73035102979b37ab746da70299e3a72a6117e2edcc86390bd5f41e0730f457` |

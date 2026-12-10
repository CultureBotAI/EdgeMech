# BacDive citation attachments for 201 authored release occurrences

On December 10, 2026, the M1 release replay matched ten newly public M5 originals to ten of the 14 prepared citation attachments. The result extends the 191-original index. Each addition retains its September release ordinal, occurrence ID, row digest, eligibility check and the original record-local DOI mentions. The other four prepared LPSN reports await public census enrollment. The public census reports 201 authored originals, 688 distinct originals in the current or historical union and 155 in the standardized six-axis count. Citation attachment adds zero scientific credit. [191-original citation index](https://github.com/CultureBotAI/EdgeMech/pull/724) · [Task66–68 public census](https://github.com/CultureBotAI/EdgeMech/pull/831)

| Citation coverage in the September release | Predecessor | Ten additions | Combined |
| --- | ---: | ---: | ---: |
| Authored originals indexed | 191 | 10 | 201 |
| Original with a direct local BacDive record and acquisition DOI | 144 | 9 | 153 |
| Original without an explicit BacDive locator | 47 | 1 | 48 |
| Direct raw reference DOI mentions | 534 | 18 | 552 |
| Direct raw bibliography DOI mentions | 394 | 8 | 402 |
| Direct raw record-version DOI mentions | 144 | 9 | 153 |

The nine shape originals supply two distinct acquisition DOI keys, both present in the predecessor. Original 295154 has no explicit BacDive locator in the checked row. The direct reports contain 275 distinct acquisition keys in total. The separate MicrobeDecoder CSV route resolves 18 additional originals and contributes 19 further distinct keys, bringing combined coverage to 171 of 201 originals and 294 distinct keys. A key identifies a publication for acquisition. Inferring evidence for an edge requires inspecting that publication and its relationship to the specific field.

## Offline replay

Use a checkout providing the maintained EdgeMech and KG identity readers, the retained evidence root `B`, the September census directory `CENSUS`, and a fresh private `OUT` directory. The single-original pilot uses the same physical lookup, DOI classification and exact prepared-report comparison as the ten-original replay.

```sh
python scripts/adhoc/extend_task66_68_authored_citations_20261210.py \
  --root "$B" --census "$CENSUS" --out "$OUT" --phase canary
shasum -a 256 "$OUT/case-5924051.json"
python scripts/adhoc/extend_task66_68_authored_citations_20261210.py \
  --root "$B" --census "$CENSUS" --out "$OUT" --phase full
(cd "$OUT" && shasum -a 256 -c SHA256SUMS)
```

The M1575 pilot replayed all 27,392 bytes of its retained attachment, including two reference mentions, a bibliography mention and a record-version mention. The full replay verified all ten case reports against their prepared bytes and reopened the predecessor reports. The private package has 216 checksummed members. Its predecessor manifest and the fourteen-entry inventory remain available for provenance. Only the ten enrolled case reports enter the new index.

| Private artifact | SHA-256 |
| --- | --- |
| Predecessor `index-191.json` | `a72decd6019160f681c6f79474ea0f815b3ab950b49fcc50ee55edf8ae2874de` |
| Public census `ten.json` | `26780d907a50a9c691a1745c10b60cb8ab5005a5c91fc71c4ec7241e92bab24d` |
| Prepared fourteen-entry manifest | `40430be2638ec5123dfb8ad7d161b223c94e261b92ab8d02a5718d36a91a8e55` |
| Pilot `case-5924051.json` | `24ca0480bb74cd7697c25846e0cdf4b8c3f2c4d82ff2d96c93630baf62490913` |
| Final `index-201.json` | `25f2166edb5e033eb2e6a18ad8117cb2bd2c7fc498864ace207acb6bfe6fb008` |
| Final `SHA256SUMS` | `484eabdcc3b30768242db4e54ea8fbba4b14fc41127e17f6e70c728fbba002b6` |

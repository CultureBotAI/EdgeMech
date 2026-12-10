# Raw panel sources for automatically annotated enzyme entries

Of the 282 original EC assertions with a competing signed enzyme entry, 253 have at least one automatic annotation that names another API panel. The frozen BacDive records contain 277 such enzyme entries, across 277 record/panel pairs. Twenty records name more than one alternative panel. One also retains a separately article-linked enzyme entry. The original EC assertion is positive in 111 records and negative in 142. [Predecessor roster](https://github.com/CultureBotAI/EdgeMech/pull/582)

| Named panel | Record/panel pairs | Raw panel instances |
| --- | ---: | ---: |
| API 20STR | 4 | 4 |
| API CAM | 7 | 9 |
| API Coryne | 112 | 115 |
| API ID32STA | 23 | 23 |
| API NH | 58 | 61 |
| API STA | 10 | 10 |
| API rID32A | 14 | 16 |
| API rID32STR | 49 | 56 |
| Total | 277 | 294 |

Every instance has a literal PAL field with the same sign as the competing EC assertion. Each of the 294 panel-parent tokens resolves to one same-record reference with a URL. None of those items contains a typed DOI or PMID. Six record/panel pairs contain two instances, three contain three and one contains six. Sixteen of the 294 tokens reuse an item within the same record and panel, leaving 278 distinct record/panel/reference combinations. Across panels there are 256 distinct record/reference combinations. The lookup retains every panel instance, token, owner and field pointer.

Across the 253 whole records there are 110 bibliography DOI mentions and 560 reference DOI mentions, covering 343 distinct keys, plus 253 record-version DOI mentions. The independently article-linked enzyme entry on the mixed record remains in the private roster. No paper content evaluation or individual review credit is recorded here.

The automatic reference identifies a panel by name. Its text does not specify a source well, product edition or enzyme identifier. PAL is a field candidate found in the named panel. The kit JSON used in the producer comparison labels this field phenylalanine deaminase and associates EC 4.3.1.24 in all eight panels. Physical page 6 of the manufacturer's REF 20900 API Coryne insert, revision 07886-K-ja-2019-06, identifies PAL as alkaline phosphatase. That document establishes the label in this edition. Individual raw observations have no verified edition binding or field-to-EC derivation here. RAPID ID 32 STREP has its own documented correction. [Producer comparison](https://github.com/CultureBotAI/EdgeMech/pull/577) · [API Coryne insert](https://info.biomerieux.com/rs/315-VKA-657/images/API%C2%AE%20CORYNE.pdf?version=0#page=6) · [RAPID ID 32 STREP correction](https://github.com/CultureBotAI/assay-metadata/pull/19)

## Reproduction

Use the private full roster from the preceding lookup, the original BacDive JSON array, the served candidate kit from the producer comparison and the private pilot selector. The reader authenticates all four inputs and processes the raw source through EOF before publishing its result. Each private output retains the original row hashes and occurrence IDs, alternative-panel fields and references, and all record DOI roles. The pilot row recurs unchanged in the full result.

```sh
set -eu
umask 077
mkdir -m 700 "$OUT"
run() {
    "$PYTHON" -I -B scripts/adhoc/trace_automatic_enzyme_panels_20261210.py \
        --roster "$ROSTER_582" --raw "$BACDIVE_JSON" --kit "$KIT_577" \
        --selector "$PRIVATE_SELECTOR" "$@"
}
run --phase pilot --out "$OUT/pilot.json"
pin=a99ded30740638bea74d1a002c3866de1b95c70f32391c924d471b6e14a7a364
printf '%s  %s\n' "$pin" "$OUT/pilot.json" | shasum -a 256 -c -
run --phase full --accepted-pilot "$OUT/pilot.json" --pilot-sha256 "$pin" --out "$OUT/full.json"
printf '%s  %s\n' 021c0d4e7ccb8fe706ffb2e54cc6d14725f570b25fb761d63ad1d1e80297967d "$OUT/full.json" | shasum -a 256 -c -
```

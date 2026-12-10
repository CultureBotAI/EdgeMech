# Article text behind BacDive compiler references

The December 10 DSMZ reference lookup pointed to an article with a verified #799 abstract for 138 of 11,154 September shape, Gram-stain and motility occurrences. In 82 cases the article DOI already appeared literally on the field. In the other 56 cases the field cited the compilation and the DSMZ lookup identified an underlying article. Those 56 represent 18 papers. All 11,154 already had access to the compilation text. [Current DSMZ reference join](https://github.com/CultureBotAI/EdgeMech/pull/798), [field-referenced MED abstracts](https://github.com/CultureBotAI/EdgeMech/pull/799)

Of the 56 indirect occurrences, **55 gained access to underlying article text** when measured against the 20:00 UTC M1/M5 holdings and the earlier 73-DOI abstract audit. For the remaining occurrence M1 already held the candidate paper as a PDF. All 56 candidates occur in their subject strain's frozen bibliography. The frozen reference-number comparison had already found the candidate in the same record on 24 and only in another record on 32. The compilation evidence independently identified the same article in 15 strict strain/trait matches and three structure-only comparisons. None of the 56 needed a previously unknown reference-number association to find this DOI. [Earlier abstract audit](https://github.com/CultureBotAI/EdgeMech/pull/767), [prior compilation comparison](https://github.com/CultureBotAI/EdgeMech/pull/775)

| Availability of the article named by the dated reference | Originals |
|---|---:|
| #799 abstract, with no earlier text in the comparisons | 136 |
| Earlier abstract or held paper, with no #799 abstract | 65 |
| Both routes | 2 |
| Neither route | 10,951 |

The 18 occurrences with two distinct current candidate DOIs are all in the last row. Both candidates remain visible in the private result. This comparison made zero network requests. Absence means the tested holdings and retained abstract reports supplied no matching text. The result supplies citation leads and adds zero scientific assessments. An abstract may still omit the pertinent strain or trait.

## Reproduction

The reader checks four pinned inputs and joins the two occurrence registers on ordinal, occurrence ID, release-row digest and trait family. For each current candidate it retains the separate same-record reference, other-record reference, subject bibliography, compilation-dataset and direct field roles. The positive control demonstrated an indirect abstract with a matching MED identity and a prior reference-number lead from another strain. Run both commands from the checkout using the existing private source workspace and an output directory you control.

```sh
python scripts/adhoc/compare_compiler_reference_abstracts_20261210.py --root "$source_root" --out "$private_output/one.json"
python scripts/adhoc/compare_compiler_reference_abstracts_20261210.py --root "$source_root" --out "$private_output/full.json" --verified-pilot "$private_output/one.json"
```

The one-original SHA-256 is `550f5743bb2a521e05471af4fa3c694635146608ab9937402022ef440b4479fa`. The 11,154-original SHA-256 is `239f892a09df97ad7998d5e87942f581e2b21d01494fb586bde2f46fff176e09`. None of these additions changes the 20,812 originals with exact abstracts on their literal field DOIs reported in #799.

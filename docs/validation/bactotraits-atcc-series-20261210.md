# A collection-series separator in the BactoTraits citation census

The same registered series number is written as `ATCC BAA <digits>` in the native CSV and `ATCC BAA-<digits>` in the frozen BacDive collection field. This accounts for 331 of the 552 native rows held for missing literal identifiers in #737, representing 2,924 of 4,682 eligible release occurrences. In every one of those 331 rows the two spellings resolve to one native source row and one target raw record.

| Result in the missing-token partition | Native source rows | Eligible originals |
| --- | ---: | ---: |
| Series spelling verified, with two other corroborating collections | 203 | 1,658 |
| Series spelling verified, with fewer than two qualifying unchanged collections | 128 | 1,266 |
| Missing tokens outside the single selected spelling rule | 221 | 1,758 |
| **Total** | **552** | **4,682** |

**1,657 newly identified occurrences** have at least one typed reference or bibliography DOI. Their 202 DOI-bearing raw records contain 633 distinct typed keys, including 201 StrainInfo-pattern dataset identifiers. One corroborated occurrence lacks such a DOI. The named citation-context union moves from 4,622,889 to **4,624,546 of 16,044,752**, leaving 11,420,206 outside. All additions were held in the previous census. The result measures strain-record bibliography. It adds zero field assessments or scientific reviews. [Previous deposit census](https://github.com/CultureBotAI/EdgeMech/pull/737)

The reader permits one absent token on a native row. It preserves the uppercase collection and series, and the complete digit string, while replacing one space between the series and the number with one hyphen. The original literal must be absent globally from the raw array. The proposed raw literal must appear on exactly the record selected by the unique native BacDive ID. Both spellings together must occur on just the selected native CSV row. All other native tokens must occur on that raw record. At least two unchanged tokens from different qualifying non-ATCC collections must each identify exactly that native row and that raw record. Conflicting and historically mixed rows fall outside the enrolled cohort. Taxonomic strings and phenotype data receive no corrections.

## Reproduce

```bash
reader=scripts/adhoc/check_bactotraits_atcc_series_20261210.py
args=(--prior "$B/bactotraits-deposit-identity-20261210/full-737.json.gz"
      --kg "$KG" --census "$CENSUS" --scope "$B/selected-review-scope-v1"
      --catalog "$B/doi-full.sqlite" --verifier-receipt "$B/doi-full-readback-v2.json")
python "$reader" "${args[@]}" --out "$PRIVATE/pilot.json.gz"
python "$reader" "${args[@]}" --pilot "$PRIVATE/pilot.json.gz" --out "$PRIVATE/full.json.gz"
```

The private single-case result verifies one collection field, four other collection prefixes and seven record-level typed keys. The full replay requires its exact digest, reopens all 4,682 physical release identities and reproduces the canary's source and occurrence. The canary SHA-256 is `4f38f2eb57de9bfa61c39dd0988879194bf57e7dda52dbcffe4097d00d6e21e8`. The 444,508-byte full report SHA-256 is `4c67ec8ef150dd06bf4a49890d68f1f43556a70ad15f232ce990525e840615cf`.

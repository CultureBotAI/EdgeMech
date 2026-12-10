# Bibliographic identity of 55 current BacDive reference DOI strings

On December 10, 2026, 55 DOI strings from the DSMZ reference lookup were absent from the frozen roster of 84,671 typed BacDive DOI keys. They occurred on 168 eligible September originals in the three-family compiler cohort. Every one of these originals had a single current DOI. The DSMZ references and the frozen occurrence identities come from the [reference comparison](https://github.com/CultureBotAI/EdgeMech/pull/798).

| Exact public bibliographic lookup | DOI strings | Distinct original occurrences |
| --- | ---: | ---: |
| Crossref journal article, MED PMID, normalized titles agree | 45 | 140 |
| Crossref journal article, MED PMID, normalized titles differ | 3 | 8 |
| Crossref journal article, no exact MED result | 5 | 14 |
| Neither exact query returned a record | 2 | 6 |
| Total | 55 | 168 |

Crossref returned 53 registrations. Europe PMC returned 48 exact MED records. On the three literal title differences, both sources return the same DOI. Whitespace adjacent to a comma accounts for two. One source preserves a diacritic absent from the other. Both original titles are retained. The two unmatched strings remain unresolved. These were exact identifier queries of Crossref and the Europe PMC MED index.

Ten of the 55 DOI strings also occur in the earlier Figshare article column. Of their 33 occurrences there, 31 had strict strain, trait and article matches. Two had structure-only evidence. All 55 keys lie outside the earlier 84,671-key holdings measurement on both hosts. A later snapshot of 579 M1 catalogue entries yielded zero exact DOI aliases for these 55. M5 holdings of these keys remain unmeasured. The source comparison adds bibliographic identity and zero individual scientific assessments. [Compilation article roles](https://github.com/CultureBotAI/EdgeMech/pull/775)

The private report includes each DSMZ reference ID, the release ordinal, occurrence identifier and row digest, the compilation's article tier and DOI, and the returned registry title/type and MED PMID/title. Requests used one verified DOI first, followed by five batches of at most twelve identifiers per service, with sparse Crossref and Europe PMC LITE responses. The canary and full result were reproduced offline. Dated input and provider-response hashes are bound in the helper.

| Private artifact | SHA-256 |
| --- | --- |
| Current DSMZ reference lookup | `7240896de3e6c365b49df321adad69bb99b772f2609229c8e952d4208fdbd39c` |
| Frozen-to-current occurrence comparison | `4c0967b89ad1e4843a1351a88d13f83af0aac45400b9c077df61ced98b44108b` |
| M1 catalogue snapshot | `04db12f82107a56ee3778c1b679fc1564888ebd275ab6df75c09b45cf83be1fc` |
| One-DOI canary | `af2eb1050991190f4cc3c4d033510a87e42f7b4c4376a8541931031382afdd0c` |
| Full 55-key result | `85ce69acb6851267eb6770dc9fdefd602982484cdc97428e83ba3ec2dc65e721` |

# September BacDive collection-deposit citations

The September release contains 151,995 eligible `biolink:close_match` originals from a BacDive strain identifier to a collection-deposit identifier, all with `skos:closeMatch` and BacDive as the primary source. The eligibility bitmaps exclude zero candidates. The 66,613 subject identifiers each select exactly one record in the frozen BacDive download.

The historical collection-field lookup splits the raw collection-number string on commas, trims each complete token and replaces its spaces with hyphens. Using that exact rule, 151,881 originals select one token with a resolved parent reference. Eight select two tokens and 106 select none. On 829 originals with a matching token, its normalized identifier also occurs elsewhere in the raw download. The released subject retains its own record and parent reference in that situation.

| Evidence on the original's own BacDive record | Eligible originals |
| --- | ---: |
| The collection token’s resolved reference item contains a typed DOI | 16,550 |
| A DOI on that item also occurs in the literal bibliography of that same record | 3,919 |
| Other reference or bibliography DOI keys exist, with no qualifying collection-field DOI | 134,103 |
| Any literal record bibliography DOI | 78,239 |
| BacDive record-version DOI | 151,995 |

The collection-field items carry 1,689 distinct typed DOI keys. Zero match the versioned StrainInfo deposit-DOI pattern. The source-only comparison makes no judgment about the contents of a cited work. Distinct record-version DOIs number 66,613 and retain their role as database identifiers. The existing release-wide record-level inventory already includes directly located BacDive records. This study adds zero originals to that union or to individual scientific reviews. [Earlier direct-record DOI comparison](https://github.com/CultureBotAI/EdgeMech/pull/747)

## Earlier collection evidence

A separate check reproduced all 114 residual release rows against the September BacDive producer. The executable removes ASCII parentheses and double quotes from the source token and changes colons and spaces to hyphens. This recovered a single raw token for 105 of the 106 exact-token misses, and two raw tokens for the other original. Each of the eight earlier ambiguities still had two. All 114 have physical producer rows and reference items on their raw field parents; none of those items contains a typed DOI. This supplementary run was restricted to the 114 residuals. [Historical BacDive build evidence](https://github.com/CultureBotAI/EdgeMech/pull/406)

All 27 matching originals in the 191-original authored roster retain their physical release identities and reproduce the earlier field, exact resolved item and literal DOI vector. The first 24 had recorded collection fields in the broader field audit and three more were checked in its successor. [191-original field audit](https://github.com/CultureBotAI/EdgeMech/pull/727) · [Three additional fields](https://github.com/CultureBotAI/EdgeMech/pull/733)

A second comparison reopens the earlier accession-index partitions. It verifies the same subject, token and source field on 127,813 originals. A further 712 had ambiguous prior candidate records, six matched only the earlier producer encoding and 23,464 had no supported earlier row. Of the current 16,550 originals with an own-item DOI, 12,394 also carry the older publication flag on the same field. They account for 1,675 current DOI keys. The older flag combines DOI and PMID evidence. The literal DOI values in this comparison come from the current frozen raw-reference join. The older record-bibliography flag covers 126,613 originals. [Earlier accession partition audit](https://github.com/CultureBotAI/EdgeMech/pull/391)

## Reproduction

Run `scripts/adhoc/audit_bacdive_deposit_references_20261210.py` with `--root` pointing to the private evidence root, `--release` to the September release directory and `--raw` to the original BacDive JSON. Use `--one --out` first, then `--verified-pilot` with the reopened one-original report and a fresh `--out`. The first report persists the original and its raw token, parent field pointer, reference ID, exact item and bibliographic roles. The full report uses the same path for all 151,995 originals and retains the raw record and collection candidates for unresolved cases.

The pilot SHA-256 is `a0e95e55069cabaf767f247cbd237e23d190757ffb65a4b33bd2601686b5faaa`. The complete private comparison SHA-256 is `075992bce97618b50061ec4947fc35e8c449c32ca4bb16eaa9d930fa6e6e70e8`. The separate earlier-route reader is `scripts/adhoc/compare_deposit_prior_accessions_20261210.py`. Its pilot SHA-256 is `9973aa6a71bfe80aeb34627d506968c9950aa5f9b6689c96ef45e17b31c180ec` and its full SHA-256 is `f4429de071b9c1d8c878749103dfdbcd30ff2db74c8fc63988b82688de49f526`.

The historical encoding check uses `scripts/adhoc/trace_bacdive_deposit_producer_encoding_20261210.py`. Supply the same private evidence root, the KG-Microbe checkout containing the original executable and release tables, and the completed direct comparison as `--source`. Reopen the `--one` result, then run with `--verified-pilot`. Its pilot SHA-256 is `446f59ab83e928ec3503ed4a0e5638fee5db2329a8935821d7da87a145f5713e` and its full SHA-256 is `0d45dc452e14ffa01f16eec19fd587c0d9daed92cccbaddb9957c8a376a4dd40`.

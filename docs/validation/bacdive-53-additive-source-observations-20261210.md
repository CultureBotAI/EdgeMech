# Source observations for the remaining 53 BacDive DOI keys

Of the 84,671 literal DOI keys, the earlier index recorded text evidence for 38,358 of 38,411 non-dataset keys. The other 46,260 keys identify StrainInfo datasets. The remaining 53 non-dataset keys comprised six historical MED bibliography keys and 47 field-reference keys with no PMID on the same raw item. Each of these 53 has one row in the additive table. [Earlier source index](https://github.com/CultureBotAI/EdgeMech/pull/816)

| Observed source disposition | Historical MED keys | Field-reference keys |
| --- | ---: | ---: |
| Crossref deposited abstract | 4 | 0 |
| Semantic Scholar Academic Graph abstract field | 2 | 1 |
| Publisher abstract on the article page | 0 | 2 |
| Publisher abstract availability unresolved at cutoff | 0 | 43 |
| Monograph, article abstract unassessed | 0 | 1 |

The nine additional keys bring the deduplicated total to **38,367 of 38,411**. The six historical MED rows retain their original paired PMIDs and Europe PMC response digests. Their abstract fields were absent from those responses. Four returned a deposited Crossref abstract with the expected DOI and title. For the other two, the later graph responses matched the DOI, PMID and PMCID. These fields establish the observed provider text and length. The field-reference graph result was identified by DOI and title. Any externally reported PMID stays with the provider observation. [Historical MED comparison](https://github.com/CultureBotAI/EdgeMech/pull/818) · [Field-reference index comparison](https://github.com/CultureBotAI/EdgeMech/pull/820)

The two publisher observations retain the actual article URL, observation time, normalized abstract digest and individual receipt digest. Each of the 43 unresolved rows retains the publisher route and documented systematic-access limit. The remaining key identifies a book. These are source-access observations with zero new scientific assessments. The dated library holdings in the earlier index retain their original cutoff. [Publisher observations](https://github.com/CultureBotAI/EdgeMech/pull/824)

## Offline reproduction

Run `scripts/adhoc/join_bacdive_53_source_observations_20261210.py --root PRIVATE_AUDIT --out PRIVATE_OUTPUT/pilot.json`. Reopen the single pilot for `10.1099/00207713-30-1-53` and verify its publisher abstract digest before rerunning the same command with `--verified-pilot PRIVATE_OUTPUT/pilot.json --out PRIVATE_OUTPUT/full.json`. Both directories must already exist. The program verifies the five source reports, the two private graph response files and the two publisher observation receipts. It checks the residual set against every literal in the earlier index and reopens each private result. The pilot SHA-256 is `4fb543a056622f931b77a60ac91f4cabd5d0a9928abdb37d6fa8a60b7a87809f`, and the 53-row result is `596ee921fff2ea140b9fe7423e684ab52ba09c4f3b2102ae78a0b5149c811ed1`.


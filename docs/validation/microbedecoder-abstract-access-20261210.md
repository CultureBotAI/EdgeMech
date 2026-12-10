# Europe PMC abstract access for the September literature cohort

## Indexed archive copies

The same saved responses contain a Europe PMC PDF link for 18 DOI keys. Fifteen carry the provider’s free-access code and three carry its open-access code. Seventeen links are for articles cited as primary sources, covering 143 distinct original edges. One link is for a correction notice. Among the 192 originals that lacked earlier text or a verified abstract at this measurement, 77 have an indexed primary PDF link. Actual article retrieval and individual assessment require separate evidence.

Pass `--pmc-locators` to both the one-DOI pilot and the full run. The reader requires a validated DOI, title and MED identity, a matching deposited PMCID, the PMC and PDF flags, and an explicit free PDF link for that PMCID. Each record retains its provider access code. The one-key output has SHA-256 `db79173581f45a26634a640bfe285a101a87f9abcdae69b8b23dd371548390e5`. The full output has SHA-256 `b510f484e79f6930c91eea9d8b9629690625911ea82462512d58f058ca36c06e`.

## Abstracts and prior holdings

The December 10 Europe PMC lookup returned 45 nonempty abstracts for the 71 historical DOI keys and two separately proposed primary article keys for 463 originals. The other results were 13 verified MED records without an abstract and 15 keys without a hit on either the exact DOI or the enrolled full-title queries. Other title spellings and publishers were outside this measurement.

| DOI role | Verified abstract | Record without abstract | No hit in tested queries |
| --- | ---: | ---: | ---: |
| Literal DOI | 29 | 4 | 0 |
| Historical primary candidate | 14 | 7 | 15 |
| Historical correction notice | 0 | 2 | 0 |
| Separately proposed primary article | 2 | 0 | 0 |

The 45 abstracts cover 265 originals. Of these, 103 lacked retained text at the earlier cutoff. The 103 comprise 92 originals associated with 14 historical primary candidates and 11 associated with the two primary replacements. All 11 retain their original correction identifiers separately. Accounting for the 168 originals with text already verified in [the dated holdings audit](https://github.com/CultureBotAI/EdgeMech/pull/757) gives 271 of 463 with prior text or a verified current abstract, leaving 192. The prior article-body count remains four keys and 18 originals. This lookup measures bibliographic access and adds zero scientific reviews.

A single DOI search returned an exact title and previously known PMID, with decoded abstract bytes matching its historical text digest. After reopening that response and its locally registered API object, three disjoint queries covered the remaining 72 keys. A single-title control returned the identical indexed record before the full-title search for the 15 misses. The reader binds each result to its actual query, complete first page, enrolled DOI, previously recorded title and, when available, prior PMID. Fifty-seven returned PMIDs match their prior identifier. One was newly observed with a matching DOI and title.

The offline reader in `scripts/adhoc/check_microbedecoder_abstract_access_20261210.py` takes `--root` for the December evidence directory, `--november` for the archived workspace, `--pages` for the saved responses and `--out` for the private output. Run the one-key pilot first, then pass that verified output with `--verified-pilot` and select a new output file. The pilot SHA-256 is `04d1567e413057b3183a35b317736a4745d00ebae5dfe4af1aca5ad18eb0838a`. The full per-key result is `ae35508d8fff3d626db7e7334430625737f4075b4e0588b06278ecbf585337f7`. The private source responses contain the actual indexed text. The per-key result records its decoded length and SHA-256.


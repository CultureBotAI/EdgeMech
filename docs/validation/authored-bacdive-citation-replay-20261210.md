# BacDive citation attachments for the 167 reviewed originals

Of the 167 distinct September originals in the December 10 census, **124 have an explicit BacDive identifier on the released edge**. All 124 resolved to raw records and yielded a typed acquisition DOI. Across those records the lookup produced **192 distinct acquisition DOI keys and 61 distinct StrainInfo dataset DOI keys**. The other 43 originals have no explicit BacDive locator in the supported release columns. Collection-accession matching and other evidence routes are separate. [Review census](https://github.com/CultureBotAI/EdgeMech/pull/701) · [Underlying citation lookup](https://github.com/CultureBotAI/EdgeMech/pull/704)

| BacDive citation role | Mentions summed across edges | Distinct occurrences in raw JSON |
| --- | ---: | ---: |
| Reference DOI | 485 | 288 |
| Record bibliography DOI | 308 | 209 |
| BacDive record DOI | 124 | 76 |

The last column counts a raw JSON pointer, character span and role once even when several edges share its record. A DOI can appear in both a reference item and a record bibliography. Each private report retains the literal DOI, its source pointer, field-to-reference links, dataset identifiers and any known exceptional mappings. A record bibliography identifies material to inspect. Establishing that a paper supports the specific edge requires a matching organism, claim and passage. Retrospective attachment adds zero scientific reviews.

## Reproduction

Use an output directory owned by the account running the replay. The command creates it with mode `0700` and checks that mode on retries. The private filenames identify enrolled release occurrences.

The reader joins the three byte-pinned census receipts by ordinal, occurrence ID and physical row digest. It emits a private 35,378-byte list containing those three fields only, SHA-256 `f25b4c99a6959c3be63e3cd167ddb0f7126229794da40b5cd6d40ffd6be908b0`. Another host can use this list in place of the restricted census receipts. Each lookup verifies the physical release row, its eligibility, the raw citation catalogue and the two DOI identification sources. The final index binds each reopened case file by SHA-256.

```sh
python scripts/adhoc/replay_authored_bacdive_citations_20261210.py \
  --root "$CENSUS_RECEIPTS" --census "$RELEASE_CENSUS" --scope "$SCOPE" \
  --catalog "$CATALOG" --verifier-receipt "$CATALOG_VERIFICATION" \
  --doi-identities "$DOI_IDENTITIES" --pmid-dispositions "$PMID_DISPOSITIONS" \
  --out "$PRIVATE_OUTPUT" --ordinal 6611515
```

After verifying the pilot, omit `--ordinal` for all 167. Use `--enrollment /path/to/enrollment-167.json` in place of `--root` on a host with the minimal list. The pilot wrote eight DOI mentions for *Acetobacter fabarum* 985, including the original article DOI at two distinct pointers. The private per-edge report hashes to `bf3088d67125cb7312479360be2c5400538794a35e2052dc19c6de954d670ed7`. The full index hashes to `255496781032882de66f962c3df0b7bfe605629bb538fdd433d8101d7698dc2f`.

# BacDive DOI coverage within the selected review population

All 4,385,823 release occurrences with an explicit BacDive strain locator fall within the 16,044,752 occurrences eligible for review. Among the eligible occurrences, 4,346,068 link to at least one bibliography or reference DOI through a strain record. The remaining 11,658,929 eligible occurrences without an explicit strain locator still require other evidence routes.

| Frozen release occurrences | Eligible | Excluded |
| --- | ---: | ---: |
| Whole population | 16,044,752 | 1,592,683 |
| Explicit BacDive locator | 4,385,823 | 0 |
| Locator resolves to a raw strain record | 4,384,652 | 0 |
| Explicit locator, strain missing from this download | 1,171 | 0 |
| Record links to a bibliography or reference DOI | 4,346,068 | 0 |
| Without an explicit BacDive locator | 11,658,929 | 1,592,683 |

The user selected the exclusion rule matching exact subject, predicate, object and primary-source tuples from admitted ontology sources. The eligibility map classifies the one-based row numbers of the frozen merged release. The certified locator table binds each row number to its release occurrence ID. Repeated endpoint and publication locators count once per occurrence. All 8,707,014 locator tokens fall within the eligible population.

The join measures whether a strain record offers a citation lead. Establishing paper support requires reviewing a claim-matched text passage and its DOI. This calculation assigns zero scientific review credit.

## Reproduction

Run the aggregate CLI with the certified scope directory, locator Parquet, DOI catalogue and full join summary. Supply `--partition 362` for the pilot and omit it for the full release. Each invocation requires a new output path. Both modes verify the input digests, decode the selected eligibility bits and reconcile role counts against the selected locator rows. Only the full run compares both subsets with the accepted release totals and checks that every bridge row was counted. [Intersection CLI](../../scripts/adhoc/intersect_bacdive_review_scope_20261209.py)

Both Macs independently reopened their pilot and full receipts. Partition 362 contained 19,566 eligible and 434 excluded occurrences. All 16,623 occurrences with explicit BacDive locators were eligible, including 16,457 with a bibliographic lead.

| Artifact | SHA-256 |
| --- | --- |
| September release manifest | `f585e55a616d3771f382c91c78713cb8d74812c7ba177576090ccd5f9e6654b2` |
| Merged edge member | `e6a846112ff8c769a8daa8a3c509c3390bd7b5e341c7998ce9188ebece9d4c9a` |
| Scope verification receipt | `3ee8ffc808f8fb08f31943bf59bc5af6244d95ecd6415d5baf6828d3a7108028` |
| Locator bridge | `802ffc64ff19a39f94a0dfc0a1294f0e708be6f85360f0d2319b4c48baffda1b` |
| DOI catalogue | `06c23fde6361dfb83cb9223b1f9db2ae0c3bfa8e9e95b049471630813663c8f8` |
| Accepted scope manifest | `cf35f1bbcae2014d2afd786863fb436cc5800207ad34dcd00be65069456fd6e8` |
| Accepted gross BacDive join | `5ebb6393f42c54f28c081da8b6b7763a9b9cdfc901eba51f52b0376c77c5420f` |
| Partition 362 aggregate | `1e702403041f373a9b3882cc031a51b3e90bfdfa81f764593bc86976ea51048c` |
| Full aggregate | `dcfb42dcbc256476b52574e352f7b7c8d25754a4202d9e7f1f376a8c44a6fd24` |

# Four historical review bundles predate the November 20 cutoff

The original evidence establishes **475 distinct eligible release occurrences** across four historical bundles. The 593 individual withholding decisions include 468 eligible occurrences. All ten quotation-pilot assessments are eligible, and three overlap the withholding records. The selected December scope excludes the other 125 occurrences. This result bounds one source class for #224. It adds zero new scientific reviews and leaves the exhaustive campaign partition open.

| Historical source | Original decisions or assessments | Eligible occurrences | Canonical bundle SHA-256 |
|---|---:|---:|---|
| Withholding wave 2 | 116 | 116 | `380fbc400b5a8e9f0e946615da79d9f2af5c39d905dd61812a96d9e155d4ba1f` |
| Withholding wave 3 | 120 | 120 | `e5f96cc5a742c3b5daf60f805ed8cc1f52d293d45aa1ba788aaa693a250626c5` |
| Withholding wave 4 | 357 | 232 | `43346615f25a700a8909d9bd09d672fe666ad9cfd4ea36db9920354cb0bdc8af` |
| Final quotation pilot | 10 | 10 | `1fecdea5b3c118d687096a3c3584fed95f5463ffd49d19501e2d8f543a700ccd` |
| Unique release occurrences | 600 | 475 | Three overlap |

GitHub records the merge of PR 59 on **November 11 at 05:30:24 UTC**, before the proposed November 20 cutoff of 05:26:45 UTC. Both the original November 11 commit and the merged tree name the quotation bundle digest and coverage-view digest `10ca5595dece2b4840849b7e37ec7185faaedf0e9e5ae434021e5d3be681d26a`. The exact retained view names the three authoritative withholding bundles above as well as ledger manifest `7cedcf3d5d1f3277d6e67fb5b431c14b4f927f6712c4723c5004b1ab4098b334`. The ledger independently binds the same three bundle hashes. This dates the bundle contents using an independently timestamped publication. Individual execution times were not reconstructed. [Original evidence table](https://github.com/CultureBotAI/EdgeMech/blob/787fb794ca8e5ee8d415bbbacbb5075680628ef1/docs/validation/chemical-scope-metadata-20261110.md) · [Merged evidence table](https://github.com/CultureBotAI/EdgeMech/blob/10e95c99f5b3cd2279e4abe458dd7b14ea6433ea/docs/validation/chemical-scope-metadata-20261110.md) · [PR 59](https://github.com/CultureBotAI/EdgeMech/pull/59)

The replay verified the original decisions against the release manifest, edge member, row numbers, row hashes and the corresponding immutable census partitions. It applied the frozen December eligibility bits to those original ordinals. Each wave has a separate campaign receipt for its storage projection. The quoted-pilot bundle covers 463 deferred or assessed records in total. Only its ten individually assessed target IDs enter the count. The four historical inputs do not establish completeness across other archives. [Release crosswalks](https://github.com/CultureBotAI/EdgeMech/pull/308) · [Remaining partition work](https://github.com/CultureBotAI/EdgeMech/issues/224)

For offline replay, run `scripts/adhoc/attest_historical_bundle_cutoff_20261209.py` with `--repo` for the EdgeMech Git repository, `--workspace` for the original private review and census workspace, `--evidence` for the December crosswalks and selected scope, `--github-record` for the public merge response projected below, and `--output` for a private file. Read back the saved `--phase canary` file before `--phase full`. The real one-row and full receipt SHA-256 values were `ce8ee24ebc693deee7f4ee6ac55e9e87c0fb3a78b83425cb17da74196f46dc99` and `261f06ef982376c50c948b5351f3ce865dc39c359a27ce854487656e48eedbd9`. Individual ordinal, identity and source-partition bindings remain private.

```sh
gh api repos/CultureBotAI/EdgeMech/pulls/59 \
  --jq '{url:.html_url,number,merged,merged_at,merge_commit_sha,base_repo:.base.repo.full_name,base_ref:.base.ref}'
```

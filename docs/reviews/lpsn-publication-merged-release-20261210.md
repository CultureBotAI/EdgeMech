# September LPSN publication pairs in two complete merged releases

Both the October 18 and November 8 merged graphs retain the original taxon-to-publication assertion for **all 95,530 eligible September pairs**. For every pair in each graph, exactly one physical row has `biolink:close_match`, `skos:closeMatch` and `infores:lpsn` in the historical direction. The corresponding corrected direction is publication to taxon, with `biolink:mentions`, `IAO:0000142` and the same source. The September cohort contains 65,642 DOI and 29,888 PMID pairs. DOI and PMID remain separate publication identifiers.

| Merged graph time (UTC) | Edge rows | Historical only | Corrected only | Both | Neither | Duplicate historical or corrected rows |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 2026-10-18 11:56:34 | 17,927,641 | 95,530 | 0 | 0 | 0 | 0 |
| 2026-11-08 00:03:28 | 17,936,293 | 95,530 | 0 | 0 | 0 | 0 |

On those literal pairs there were also zero other predicates, relations or sources in either orientation. September eligibility comes from the [frozen original inventory](https://github.com/CultureBotAI/EdgeMech/pull/658). The two later releases supply physical comparison rows. Counts measure representation in the graphs and add zero scientific assessments or review credits.

Both release timestamps precede the [direction change](https://github.com/Knowledge-Graph-Hub/kg-microbe/commit/e5b398862beda928315be53b625efd8ae8232035) and [IAO relation correction](https://github.com/Knowledge-Graph-Hub/kg-microbe/commit/b08c79fd34dc439a982914c874205caadd49df6c) on November 11 UTC. [KG-Microbe #1849](https://github.com/Knowledge-Graph-Hub/kg-microbe/pull/1849) merged November 15 at 21:41:07 UTC. The [maintained producer comparison](https://github.com/CultureBotAI/EdgeMech/pull/662) found the corrected form for all 95,530 pairs in the producer's output. A complete post-fix merged graph is still needed for release acceptance.

| SHA-256 | October 18 (`bcfa6bf5b-dirty`) | November 8 (`f10fb3909`) |
| --- | --- | --- |
| Complete archive | `3d529dd0024843f9278ecfbfc8703413061ef9c4c7474805ecec03aa8cfdfd4c` | `4d4553c4d573a67228b7b5b7c0dc349d750713b9b116fcf212bc23f6b92f50bb` |
| Embedded manifest | `20f6113edd39e29ff99787d545686411b74e3be7c9e167ea5f4b4d73249850c1` | `c1b1f9a8b8430f10017d338648a9f6822889a6992f661e0962c37d07abf0bce4` |
| Complete edge member | `89bc884207cae330185179a071707680887f67782128442fb38bbf3e1d902147` | `84a7848f1ae7f437d69430e63418d102157ac8501a849a38413a65e7d949975f` |
| Reopened private pilot | `8c728dce8ef1dd02cbd30ab9a7d0497cfadaf0eac86d690a59f4474fa1f63933` | `6953eba8a58b56f6940a7a896960a227c1b64932cc60ee41cc90e7de37b0f57d` |
| Full private trace | `80259c6f92da9baa0aa22735eaa9a046c87ecf3f7b3cd158b5f333306ddf15b5` | `59ffcab9256ca54cd89e2f57a65fa3ec1e7a3c4d7bb45b0f2f6eefea82561229` |

For a later release, obtain its independent archive and manifest hashes and supply the same private September cohort from #662. Both phases stream the complete archive, authenticate its embedded manifest, and check row counts, byte lengths and hashes of the complete edge and node members. The canary output retains physical row numbers (one-based data rows, excluding the header) and hashes. Reopen and verify it before running the full population.

```bash
set -eu
umask 077
mkdir -m 700 "$NEW_PRIVATE_DIRECTORY"
script=scripts/adhoc/verify_lpsn_publication_release_20261210.py
inputs=(--roster "$SEPTEMBER_PRIVATE_ROSTER" --archive "$RELEASE_ARCHIVE"
        --archive-sha256 "$EXPECTED_ARCHIVE" --manifest-sha256 "$EXPECTED_MANIFEST"
        --merge-config "$RELEASE_MERGE_YAML")
# For a new snapshot, use the same independently reviewed build scope in both phases.
inputs+=(--build-scope "$SCOPE_RECEIPT" --build-scope-sha256 "$ACCEPTED_SCOPE_SHA256"
         --build-scope-evidence "$UPSTREAM_BUILD_EVIDENCE")
python "$script" "${inputs[@]}" --phase one --out "$NEW_PRIVATE_DIRECTORY/one.json.gz"
shasum -a 256 "$NEW_PRIVATE_DIRECTORY/one.json.gz"
gzip -dc "$NEW_PRIVATE_DIRECTORY/one.json.gz" | jq '.release, .originals, .summary'
python "$script" "${inputs[@]}" --phase full --canary "$NEW_PRIVATE_DIRECTORY/one.json.gz" \
  --canary-sha256 "$ACCEPTED_PILOT" --out "$NEW_PRIVATE_DIRECTORY/full.json.gz" --require-corrected
```

`all_selected_pairs_exactly_replaced` requires exactly one corrected assertion for every pair and zero remaining LPSN `biolink:close_match` assertions on its endpoints, including either direction and changed or missing relation qualifiers. The canonical before/after counts remain separate. Other predicates and sources are retained in the physical trace. [Residual assertion check](https://github.com/CultureBotAI/EdgeMech/issues/666)

`complete_release_accepted` additionally requires independently established all-source execution. The verifier checks the actual merge configuration against the embedded hash, requires the standard 24-source set and validates a fingerprint for each configured source, including additions, with source finalization enabled. KG-Microbe records configured markers even when execution is source-limited. The [two registered archive/manifest pairs](lpsn-known-complete-snapshots-20261210.json) are the complete releases previously inspected for [the earlier 18 cases](https://github.com/CultureBotAI/EdgeMech/issues/656). These use the first `inputs` assignment above and omit the three build-scope options. [Source qualification finding](https://github.com/CultureBotAI/EdgeMech/issues/665)

For a later archive, a caller can supply an independently reviewed JSON receipt with `format` set to `edgemech-reviewed-kg-build-scope/v1`, the exact `archive_sha256`, `manifest_sha256`, `merge_config_sha256`, `upstream_evidence_sha256`, the reviewer’s `reviewed_execution_scope` and an explicit `actual_participating_sources` list. The verifier rehashes the upstream evidence and the receipt, and requires `all_configured_sources` and exact agreement with the configuration. The scope digest is a trust input from the independent reviewer who checked actual build execution. A caller without that evidence can still measure the pairs: omit the three build-scope options. The release gate withholds acceptance. A standard configuration with renamed or removed historical sources requires independent evaluation of its baseline.

`--require-corrected` returns success only on a full scan meeting both conditions. The two historical scans each saved the full trace and returned 1 as expected. Scientific review and formal credits remain zero. [Open release verification](https://github.com/CultureBotAI/EdgeMech/issues/656)

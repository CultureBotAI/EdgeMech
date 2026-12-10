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
| Reopened private pilot | `87612ef62ddfbcfc1202441cce726184a70cc6fdf92ddf07423cdc9a18570edb` | `96ff55edb758e42a52421bf79e321ef8bbb922f599da63464ac10c186fd87a79` |
| Full private trace | `d8b567d1a68d3bbb0fd734b94f8cd80eb8827b6b1f2de2f1599ef197ef708e97` | `521d4cdf0c0047927f008c858dfdce82d759a09e39d1e63ad7edc5128f43e5b7` |

For a later release, obtain its independent archive and manifest hashes and supply the same private September cohort from #662. Both phases stream the complete archive, authenticate its embedded manifest, and check row counts, byte lengths and hashes of the complete edge and node members. The canary output retains physical row numbers (one-based data rows, excluding the header) and hashes. Reopen and verify it before running the full population.

```bash
set -eu
umask 077
mkdir -m 700 "$NEW_PRIVATE_DIRECTORY"
script=scripts/adhoc/verify_lpsn_publication_release_20261210.py
inputs=(--roster "$SEPTEMBER_PRIVATE_ROSTER" --archive "$RELEASE_ARCHIVE"
        --archive-sha256 "$EXPECTED_ARCHIVE" --manifest-sha256 "$EXPECTED_MANIFEST")
python "$script" "${inputs[@]}" --phase one --out "$NEW_PRIVATE_DIRECTORY/one.json.gz"
shasum -a 256 "$NEW_PRIVATE_DIRECTORY/one.json.gz"
gzip -dc "$NEW_PRIVATE_DIRECTORY/one.json.gz" | jq '.release, .originals, .summary'
python "$script" "${inputs[@]}" --phase full --canary "$NEW_PRIVATE_DIRECTORY/one.json.gz" \
  --canary-sha256 "$ACCEPTED_PILOT" --out "$NEW_PRIVATE_DIRECTORY/full.json.gz" --require-corrected
```

The `--require-corrected` gate returns success only if every original pair has exactly one corrected assertion and zero historical assertions. The full trace also retains other endpoint assertions and their sources for inspection. The two historical runs each saved the full trace and exited 1 as expected. [Open release verification](https://github.com/CultureBotAI/EdgeMech/issues/656)

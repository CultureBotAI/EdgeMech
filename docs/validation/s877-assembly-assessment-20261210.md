# S-877 and the September species-to-assembly assertion

Original 8,289,997 asserts a close match between an LPSN species and the versioned assembly GCF_000378165.1. Its MicrobeDecoder source points to record 16920. M5 recorded `CONTRADICTED_AS_STATED` for the claim, `PARTIAL` for literature, `INCORRECT` for the relation, `CORRECT` for each endpoint and `CONTRADICTED` for the fidelity of the full assertion to the source’s meaning. Both selected identifiers can be traced to the source. A genome from a strain of the species does not establish equivalence between species and genome. The native assessment explicitly leaves historical executable behavior unverified.

M5 read the Jojima paper’s type-strain account on printed p. 2267 (PDF p. 5) and the NCBI assembly report. The paper identifies S-877 and its deposits. The later assembly report identifies the versioned assembly pair. The reader attributed the JCM catalogue and secondary Table S1 observations to M1. The October reverse-direction `in_taxon` assertion is a separate build comparison. The other GTDB original, 16,051,213, is outside this assessment. [Jojima et al.](https://doi.org/10.1099/ijs.0.02911-0)

The private record preserves the BacDive accession field, collection references, record bibliography and version DOI separately. The assessment adds zero citation routes or formal scientific, calibration or production admissions.

The independent reviewer accepted completed attempt 04 at its observed task, input, source, artifact and terminal scope. A separate index subsequently recorded the native coordinator’s observation that caller 47358 exited 0. Attempt 03 failed during initialization and contributed no assessment. The previous preparation chronology hold remains recorded.

All 30 sparse rows from the preceding ledger are identical in this one-original append. The versioned inventory increases to **76** originals, the wider authored inventory to **88**, and the corresponding unions with the 488 documented historical originals to **563** and **575**. This original is outside both the historical 488 and the frozen ten. [Preceding ledger](https://github.com/CultureBotAI/EdgeMech/pull/558)

## Reproduction

Use the private evidence root `B`, the frozen September release directory `RELEASE` and a fresh output directory `OUT`.

```bash
set -eu
umask 077
mkdir -m 700 "$OUT"
python scripts/adhoc/append_nonblind_assessments_20261209.py \
  --root "$B" --release "$RELEASE" \
  --manifest docs/reviews/nonblind-census-manifests-20261209/21-s877-8289997.json \
  --previous-sha256 a6e5b68e82bc005c3a142c6bd5cebf51da2182c454b0bfc2eaed6ecb046afbb1 \
  --manifest-sha256 12587b17b21003c1abbdecb700c87e7e2ad204fd88f041bea2cf993731db7fd6 \
  --out "$OUT/append-one.json"
(cd "$OUT" && echo '13f83f045ec48330f72bc51537cc4c1772239e2c09eee4362079a91189f52c49  append-one.json' | shasum -a 256 -c -)
```

# Two additional Task19 deposit assessments

M5 completed independent, nonblind checks on two eligible September originals. Both reviewers read the primary paper’s type-strain account and the original BacDive record. Both recorded partial literature support. The papers address the named strain and its reported deposits. Neither paper adjudicates the local node identifiers or the use of `close_match`.

| September original | Primary passage | Authored claim | Authored relation |
| ---: | --- | --- | --- |
| 3,401,982 | Bo7, DSM 23824 and CECT 7722, printed p. 960 (PDF p. 4). [Ferrer et al.](https://doi.org/10.1099/ijsem.0.000818) | `SUPPORTED_AS_STATED` | `CORRECT` |
| 6,594,947 | R-29337 (430A), DSM 18895 and LMG 23848, printed p. 1651 (PDF p. 5). [Cleenwerck et al.](https://doi.org/10.1099/ijs.0.64840-0) | `INSUFFICIENT_EVIDENCE` | `UNRESOLVED` |

Both assessments recorded correct subject and object nodes and supported fidelity to the immediate source. Each reader had 16 registered research inputs and three controls. Neither reader directly checked the target culture collection’s holding. Each independent decision accepted the saved assessment at the observed input, evidence and native-terminal scope. Both retain the separate hold on preparation chronology. The LMG assessor edited its own assessment before finalizing it, and the independent reviewer withheld an unqualified pass for the append-only writing process. The later two-case index records exit 0 for both callers.

The versioned ledger increases from 73 to **75** originals, with 69 using common labels and six retaining native labels. The wider authored inventory increases from 85 to **87**, including 12 outside the versioned ledger. Each new original is absent from the 85, the 488 documented historical originals and the ten frozen calibration identities. The earlier historical overlap remains one. The versioned-or-historical lower bound is 562 and the authored-or-historical lower bound is 574. Formal scientific, calibration and production additions are all zero. [Versioned predecessor](https://github.com/CultureBotAI/EdgeMech/pull/545) · [Wider authored inventory](https://github.com/CultureBotAI/EdgeMech/pull/554)

## Reproduction

Supply the private evidence root in `B`, the September release directory in `RELEASE` and a fresh output directory in `OUT`. The two manifests preserve the accepted native source hashes. The reader verifies each physical release identity, archived decision, scope qualification and predecessor. Run and reopen the CECT result before including LMG.

```bash
set -eu
umask 077
mkdir -m 700 "$OUT"
D=docs/reviews/nonblind-census-manifests-20261209
reader=scripts/adhoc/append_nonblind_assessments_20261209.py
python "$reader" --root "$B" --release "$RELEASE" --manifest "$D/19-task19-cect-3401982.json" \
  --previous-sha256 b98908ca1b25e9347824354358eef55ac6effdc42bd1803cfc94dd1548dc8e2e \
  --manifest-sha256 a837b4dfe7473eed2f365cfed7a3ae893f17ff27b0ce60e2e25b23c94ea371ae --out "$OUT/canary.json"
(cd "$OUT" && echo '12420c00f543ca96e812db5fc3d946bc0a4bcb645ab98acacb1bca5443a4f353  canary.json' | shasum -a 256 -c -)
python "$reader" --root "$B" --release "$RELEASE" --manifest "$D/20-task19-lmg-6594947.json" \
  --previous-sha256 a837b4dfe7473eed2f365cfed7a3ae893f17ff27b0ce60e2e25b23c94ea371ae \
  --manifest-sha256 a6e5b68e82bc005c3a142c6bd5cebf51da2182c454b0bfc2eaed6ecb046afbb1 --out "$OUT/full.json"
(cd "$OUT" && echo '7d40a6b814ddcfdd9114a1cf70dcf12dba06ad091fa7a363a1fa5881df5de6aa  full.json' | shasum -a 256 -c -)
```

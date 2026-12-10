# BacDive relation fields in the retained October 18 graph

All **3,627,932** October BacDive rows with a METPO or MICRO predicate use that same predicate in the relation column. The September 29 graph had **3,541,908** eligible rows where those columns differed. For every one of those originals, the October graph retains the same directed, signed assertion under the same source and gives it the native relation. This verifies the released representation described in KG-Microbe issue 431. [Producer change](https://github.com/Knowledge-Graph-Hub/kg-microbe/commit/bcfa6bf5bfaa5fca23063fd1483d9fcbcb58a977) · [Upstream issue](https://github.com/Knowledge-Graph-Hub/kg-microbe/issues/431)

| What was compared | Physical rows | Distinct subject–predicate–object triples |
| --- | ---: | ---: |
| Eligible September BacDive rows with a METPO or MICRO predicate | 3,639,616 | 3,608,295 |
| September originals with at least one October counterpart | 3,639,551 | 3,608,245 |
| October counterparts for those originals | 3,627,932 | 3,608,245 |
| September originals with no October counterpart | 65 | 50 |
| One physical row in each graph for the same triple | 3,589,056 | 3,589,056 |

The 65 unmatched rows all used `METPO:2000517` in both columns in September. For a triple occurring more than once, the comparison retains the number of rows on each side. A matching triple establishes that the assertion persists. Identifying a particular duplicate across releases would require additional provenance. [Full comparison by predicate and relation](bacdive-native-relations-20261210/full.json)

Two September predicates illustrate the effect on negative claims. All 841,227 occurrences of `METPO:2000303` and all 27,197 occurrences of `METPO:2000222` had the relation `RO:0002215`. Each has exactly one October match with its original signed predicate in both columns. For strain H-12, September row 4,407,354 and October row 4,394,513 both assert `METPO:2000303` to `EC:3.1.3.1`. Changing the relation column preserved the negative assertion. Whether the underlying assay supports the EC assignment is a separate scientific question. [Single-row readback](bacdive-native-relations-20261210/canary.json) · [Assay-to-EC producer comparison](https://github.com/CultureBotAI/EdgeMech/pull/577)

### Scope and reproduction

The comparison hashes all 17,637,435 September rows, all 17,927,641 October rows, both manifests and the retained October tarball. It uses the accepted September ontology-exclusion masks, tests the primary source field for `infores:bacdive` and matches the ordered subject, exact predicate and object. October is the comparison graph. The counts describe the relation field only. Individual claim, DOI and passage support, endpoint categories and calibration require separate assessment. This comparison adds zero reviews to the individual, calibration and production ledgers.

Set `SEPTEMBER` to the September release directory, `SCOPE` to its accepted review selection, `OCTOBER` to the October archive and `OUT` to a new output directory. Run the single-row comparison and verify its receipt before the full comparison.

```sh
set -eu
umask 077
mkdir -m 700 "$OUT"
reader=scripts/adhoc/compare_bacdive_native_relations_20261210.py
python "$reader" --release "$SEPTEMBER" --scope "$SCOPE" --october "$OCTOBER" \
  --canary --out "$OUT/canary.json"
(cd "$OUT" && echo 'd14f17f6f737110e917f9f43d2424d4a5f6dfdb742e11a85a0e392057645bbe9  canary.json' | shasum -a 256 -c -)
python "$reader" --release "$SEPTEMBER" --scope "$SCOPE" --october "$OCTOBER" \
  --full --out "$OUT/full.json"
(cd "$OUT" && echo '924f6ecdd9df015e99f54b9df37133e9997ed3eab932a1754845c54dccac0d01  full.json' | shasum -a 256 -c -)
```

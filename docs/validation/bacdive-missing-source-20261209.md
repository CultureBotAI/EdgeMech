# Source of the 769 missing BacDive identifiers

All 769 identifiers absent from the pinned BacDive download occur in the MediaDive input used for the September 29 merged graph. The MediaDive transform emitted all 1,171 affected rows. Each row retains `infores:bacdive` as its primary knowledge source and a BacDive record URL in `publications`. This accounts for the release rows and identifies a second source for following up those URLs. Scientific review remains pending.

| Check | Result |
| --- | ---: |
| Selected identifiers found in the 99,392-record BacDive download | 0 of 769 |
| Selected identifiers found in the MediaDive input | 769 of 769 |
| Mentions of those identifiers in the MediaDive input | 1,171 |
| Release rows matching one MediaDive transform row by subject, predicate, object and primary knowledge source | 1,171 of 1,171 |
| Matching rows in the other 26 configured edge files, including the BacDive transform | 0 |
| Matched rows with identical `publications` and the exact BacDive record URL for the identifier | 1,171 of 1,171 |

The comparison used the 769-ID selection and verified inventory partition 716 against the independently certified lookup from issue #310. Every selected four-field key was unique on both sides. The source-admission receipt pins the 27 configured edge files and the MediaDive finalization record. That record identifies `data/raw/mediadive/media_strains.json` as a consumed input and pins the emitted MediaDive edge file. The raw-input check counted identifier membership. Individual scientific assertions and paper support require separate assessment.

| Artifact | SHA-256 |
| --- | --- |
| Release source-admission receipt | `8a8453f2e899dc78ad90bd883ddd03db376f49685664f1bc1961ac80a7dd2547` |
| MediaDive finalization record | `b4c4955820ab99c5457170739dcb3a32c2f9231892819d1901d3e93e255cf74b` |
| Consumed MediaDive input | `6c5c81db8bcea45643c60516d620941ee4d86be516f9e3ca63bd14f17d2480e5` |
| BacDive download | `57344e55e5683d168b735b6f186fd239d5637820d0c1559a210945bca883cea2` |
| MediaDive edge file | `2bc9b5b9fcb9f4bb9f5a849c809b8b2adeeb2b76d60220b4dcff8a469c6b09b8` |
| Canary receipt | `98bf2864afb7d03a99ffdd32977d67c4f0b8acd45d7865b6d7d5dbf2c4351c32` |
| Full receipt | `0450ad6b13b44ed37334b9ba8b9fbb730f5db8a5f48ec3608fc69ef855841b7f` |

The one-identifier canary was reopened before the full run. Both used the same offline CLI and the same private inputs. Set `KG_REPO` to the pinned KG-Microbe checkout, `INVENTORY` to the full content inventory, `EVIDENCE` to the directory containing the certified lookup and its missing-ID selection, and `ADMISSION` to `candidate-metadata-02/result.json`. The CLI prints one aggregate JSON receipt. [Source audit](../../scripts/adhoc/trace_missing_bacdive_emitters_20261209.py) · [Regression test](../../tests/test_missing_bacdive_emitters.py)

```sh
python scripts/adhoc/trace_missing_bacdive_emitters_20261209.py \
  --kgrepo "$KG_REPO" --inventory "$INVENTORY" --evidence "$EVIDENCE" \
  --admission "$ADMISSION" --phase canary
```

Run the same command with `--phase full` for the 769-identifier selection.

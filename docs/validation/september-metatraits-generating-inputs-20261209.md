# The species summaries used for September MetaTraits

The September 29, 2026 production run used the retained NCBI species summary for MetaTraits and the retained GTDB species summary for GTDB-MetaTraits. Both preparations fed the merge that produced the frozen release. This identifies the raw file version for individual source-fidelity checks. Each assertion still needs its own source field, taxon and evidence. The NCBI species digest is the same one used in the earlier 10,601-occurrence morphology comparison. [Earlier comparison](https://github.com/CultureBotAI/EdgeMech/pull/342) · [September rebuild and archive](https://github.com/CultureBotAI/EdgeMech/pull/406)

| Historical input | Bytes | SHA-256 of the original file | Items counted by the producer | Finalized edges |
| --- | ---: | --- | ---: | ---: |
| `ncbi_species_summary.jsonl.gz` | 915,078,003 | `1881360fb0ae1f28bdbd7d307ed0f7815044b0aa8ad0d769e0ee68f64d431ce7` | 54,654 | 4,365,897 |
| `gtdb_species_summary.jsonl.gz` | 48,114,108 | `cb2fa59208200105a9473b792c94a45ae41abc24583a37eeaec4c5e4c3d84a63` | 65,349 | 3,417,267 |

The SHA-256 digests cover the stored bytes. The NCBI file starts with `7b 22` (plain JSONL) and the GTDB file starts with `1f 8b` (gzip). The scientific-input inventories before and after execution agree on the path, byte count and digest of both files. They also list NCBI and GTDB genus and family summaries. The archived producer modules select species files. Only the two species filenames appear in the source-specific counting and splitting messages. An alternate NCBI species filename is permitted by the source and was absent from the frozen input inventory.

The successful transform command selected both sources. The NCBI log interval spans lines 1,491–1,534, with the filename on line 1,505; the GTDB interval spans lines 1,535–1,603, with the filename on line 1,561. Each interval records eight parallel chunks, worker-output consolidation and final node and edge counts. The runtime module digests match the original KG-Microbe source at `1408e7099d039026d7611c240938d8e177753406` before and after the run. Its chunker opens the selected file first to count nonblank records, then to split them. The archive contains a program log and before/after input guards. It has no operating-system per-open record or independently signed guard sidecars. [NCBI selection and chunker](https://github.com/Knowledge-Graph-Hub/kg-microbe/blob/1408e7099d039026d7611c240938d8e177753406/kg_microbe/transform_utils/metatraits/metatraits.py) · [GTDB selection](https://github.com/Knowledge-Graph-Hub/kg-microbe/blob/1408e7099d039026d7611c240938d8e177753406/kg_microbe/transform_utils/metatraits_gtdb/metatraits_gtdb.py)

The merge identifies the exact successful transform and both admission snapshots. Before and after the merge, the admission envelope matches each producer's archived terminal finalizer and fingerprint and its declared nodes and edges. The candidate manifest matches the separately saved September manifest and the independently rehashed release members. The two file-level attestations confer zero individual row, citation, scientific or production credit.

| Producer | Admitted edges SHA-256 | Admitted nodes SHA-256 |
| --- | --- | --- |
| MetaTraits | `dcadfddf484594715e76bd2a75425b0b8056bea14f02d75e54cbcc2c6edeed28` | `e5eb64cb9d484d545d2e196a1357e462f15455659c1c153930dd5b07357776bb` |
| GTDB-MetaTraits | `5e6fa7e941838b8ed3280f159d52fdbf431a2e663bce6be0db549176aae0ff28` | `e276a8f7422334cf341f29475ea15e9dbdf94c6689cda86cf727bd029d8393f9` |

## Replay

Set `KG` to the checkout with the original rebuild and September manifest. Set `EVIDENCE` to the private evidence directory containing #406's `historical-bacdive-build-input/whole-file.json` (SHA-256 `e4b17c1e363b905b83cfd3109418daa9808cd2507dee5fef48d5c2361c252cff`) and set `OUT` to a private destination. Run these commands from the EdgeMech project environment. The checksum comparison reopens the actual NCBI canary before running both producers. [Replay source](../../scripts/adhoc/attest_september_metatraits_inputs_20261209.py)

```sh
check_input() {
    python scripts/adhoc/attest_september_metatraits_inputs_20261209.py \
        --kg "$KG" --previous-release-readback "$EVIDENCE/historical-bacdive-build-input/whole-file.json" \
        --phase "$1" --output "$OUT/$1.json"
}
check_input canary &&
    printf '%s  %s\n' 66d105eb37bc6dcf167202b97417fa43d44957579316f3c0c6cfa29fa392dad9 "$OUT/canary.json" | shasum -a 256 -c - &&
    check_input full &&
    printf '%s  %s\n' 4e94d6225b688833acd908df301bbd97dbc999f4abe6a6ade307d0534308c789 "$OUT/full.json" | shasum -a 256 -c -
```

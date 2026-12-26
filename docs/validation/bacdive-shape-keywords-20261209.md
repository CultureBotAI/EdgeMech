# Structured shape keywords in the eleven held BacDive records

Each of the eleven released occurrences held for a missing matching cell-shape field in #345 has an exact shape keyword in its retained strain record. The keyword supplies a source lead for each edge. It contributes zero field-linked DOIs and zero completed scientific reviews.

The check reopened each original release and producer row, verified the exact producer-column projection and recomputed the release occurrence identity. An exact list element under `General.keywords` had to map unambiguously to that occurrence’s released shape object through the retained BacDive synonym and finalized ontology. Field strings, tags and pointers stay in the private per-occurrence file.

The release manifest records the KG-Microbe base as `1408e7099-dirty`. Under the release Python 3.10.11, the five Python files in the base’s BacDive transform package reproduce the finalized package fingerprint `ba5955310c16b900fd61c467c33d79fd2d8bfe9c8a6f884eca2c1adb19ebc8ad`. The alias and routing tables come from the clean Git revision. The historical finalization record does not authenticate those mapping files. In the retained term sheet, the cell-shape parent `METPO:1000666` lacks the `General.keywords` path advertised elsewhere. The original emission path and generating raw version remain unresolved.

The one-occurrence pilot was saved and reopened before the eleven-occurrence run. Independent reads reproduced the original release and producer row hashes and the pilot keyword pointer. Its saved case was byte-identical in the final result.

The table records the December 9 artifacts. New summaries include distinct record counts, tag multiplicities, both base mapping hashes and a cell-shape-specific routing check. Their aggregate digests will differ.

| SHA-256 | Pilot | Eleven held occurrences |
| --- | --- | --- |
| Private per-occurrence file | `c94de71a5db553dbf65a589dca55379307fbbbaa3c9d61bd303e15d6d4382cef` | `0d6c107181cf93435611c974cd44ae8d63e4de5edacf06e8e35bdbc19d2c4c03` |
| Aggregate receipt | `a21b611e6ce2894f5ea19bacc7b9b650eae798655e10b3761c63f4cc51ae4e2e` | `5b343c92259e73bb77f536bda520dd7af2f34d56420fdda3724479b0d7527b22` |

From the EdgeMech environment, run the helper against the retained release, finalized producer, raw file and private #345 field index. Supply an interpreter for Python 3.10.11 to reproduce the historical package digest.

```sh
python scripts/adhoc/check_bacdive_shape_keywords_20261209.py \
  --kg "$KG_MICROBE" --index "$SHAPE_FIELD_INDEX" \
  --fingerprint-python "$PYTHON_31011" --phase canary --output "$PRIVATE_PILOT"
```

Reopen the pilot, check its keyword pointer and two row hashes against the inputs, then repeat the command with `--phase eleven` and a separate output directory. Keep the original field disposition when reviewing these edges. A keyword-specific publication or passage still requires independent evidence.

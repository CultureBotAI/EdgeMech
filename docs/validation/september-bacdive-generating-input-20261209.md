# Which BacDive file generated the September release?

The September 29 BacDive transform used the retained 784,112,058-byte `bacdive_strains.json` with SHA-256 `57344e55e5683d168b735b6f186fd239d5637820d0c1559a210945bca883cea2`. The completed merge identifies that transform by its exact execution receipt and admits its edge and node files. This establishes the source file version for assessment of individual occurrences. Claim truth, interpretation of a field, publication support and graph modeling still require case review.

## Original evidence

The producer finalizer records the input directory and omits this specific filename from its declared inputs. The retained transform harness fingerprints scientific inputs, saves the first snapshot before launch and requires the second scientific input map to equal the first after the processes settle. Both saved entries for the JSON have the same resolved filename, byte count and SHA-256. The transform receipt records that the terminal check succeeded. The sidecar digests below were measured on reopening the archive. The receipt does not sign the two sidecar digests individually. No operating-system file-open trace was retained as part of this proof.

| September rebuild artifact | SHA-256 |
| --- | --- |
| Transform harness | `add632d024e47a69f2517223a864f97f2134e5e912bfd2c85dda2edb61573a67` |
| Raw snapshot before the transform | `750a2be31b966f79c77d979022526745d7cb84fccbcbc9653101ae4434263b9a` |
| Raw snapshot after the transform | `d484a5102e060ea459634d253225188d1034e8735e180825c7799ed3fa8fddd6` |
| Transform execution receipt | `d9425ee4838156fbfcc43e53c446c0ce77fc6e64ef022a98ded6c0f7f6849c13` |
| BacDive terminal finalizer | `149e31f40cbec682e80752e6e19f5fac8e4767e96af28846e5e8fad843db8725` |
| Source admission envelope | `28c76640ac793f69b33c389241bb4f1ecd80dd98c05e2f5de0a85e1b7ba34d77` |
| Merge execution receipt | `1d67f1061b9edb4cfca88c78e97402e36776e9ab46ec22240e90bf9d0e6bffc5` |
| Frozen merged manifest | `f585e55a616d3771f382c91c78713cb8d74812c7ba177576090ccd5f9e6654b2` |

The original `kg transform` command included `-i data/raw -o data/transformed -s bacdive` among fifteen selected sources. It exited zero. The terminal log records BacDive start and completion with 275,780 node rows and 4,465,670 edge rows. A separate freshness diagnostic followed. The receipt binds the dispatcher and BacDive module before and after execution. Both match the Git blobs at `1408e7099d039026d7611c240938d8e177753406` despite the checkout’s dirty marker. The dispatcher passes the input directory to the selected transform. The BacDive module joins that directory with the literal filename, opens the resulting path and passes the file to `json.load` (lines 2049–2052).

The merge receipt names the transform receipt and the admission envelope by digest. Before and after the merge, that envelope has identical file identities for the BacDive terminal finalizer, fingerprint, edges and nodes. The frozen archive manifest matches the merge receipt’s candidate manifest. Full replay rehashed the retained producer and release files against these four identities.

| File | SHA-256 |
| --- | --- |
| Producer edges | `94ad93a5f610338a9eaf6df4cfd5114779e54d9b9a82197fd9b029c94f3e0591` |
| Producer nodes | `a7ed95efb41527ab88d6a745fdc78539758a31ce2d0ff9a4b13769dea0644e6d` |
| Release edges | `e6a846112ff8c769a8daa8a3c509c3390bd7b5e341c7998ce9188ebece9d4c9a` |
| Release nodes | `0e5aa4e0c510e1ad3476d4298f21189a61f20b73b385d6c1ba60bbb36dd8b3a5` |

## Replay

Set `KG` to the KG-Microbe checkout retaining the original September production rebuild and archived release. Set `EVIDENCE` to the directory containing the frozen scope and full DOI catalog. Run from the EdgeMech checkout using its project environment. Reopen and verify the canary before running full mode.

```sh
run_input_check() {
    python scripts/adhoc/verify_september_bacdive_build_input_20261209.py \
        --kg "$KG" --scope "$EVIDENCE/selected-review-scope-v1" \
        --catalog "$EVIDENCE/doi-full.sqlite" --phase "$1" --output "$2"
}
run_input_check canary "$EVIDENCE/historical-bacdive-build-input/one-case.json"
shasum -a 256 "$EVIDENCE/historical-bacdive-build-input/one-case.json"
run_input_check full "$EVIDENCE/historical-bacdive-build-input/whole-file.json"
shasum -a 256 "$EVIDENCE/historical-bacdive-build-input/whole-file.json"
```

The real canary reproduced the previous single-strain field readback byte for byte, including raw record 63,805, producer row 1,727,627 and eligible release row 4,421,356. Its persisted SHA-256 is `67260ad885651ed7e5e4f28975f40e148fe89f9d7ed9842c2278f92f1d3d93ad`. Full mode reopened the same case and all four complete files. Its persisted SHA-256 is `e4b17c1e363b905b83cfd3109418daa9808cd2507dee5fef48d5c2361c252cff`. Both outputs add zero scientific and production review credit. The later M5 finalizer also names the retained raw digest. The September chain stands on the original local rebuild archive.

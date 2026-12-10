# Qualifying the signed controls from #572 in a merged release

The October 18 KG-Microbe release retains the historical pattern from #572. Its complete 17,927,641-row edge member contains all nine signed strain observations and six kit mappings in the historical comparison. The corrected producer has seven signed observations and four kit mappings in this projection. A complete release produced after the upstream changes still needs to be checked for #640.

Use the manifest digest obtained from an independent release record. Supply the exact binary TSV, including its header and line endings. For an archived member, stream the output of `tar -xOzf "$archive" merged-kg_edges.tsv` into the same command with shell pipeline failure propagation enabled.

```sh
python scripts/adhoc/check_opposed_well_release_20261210.py \
  --manifest "$release/manifest.json" --manifest-sha256 "$manifest_sha256" \
  --out "$private_dir/signed-well-release.json" < "$release/merged-kg_edges.tsv"
```

The command authenticates the manifest and the complete edge member before publishing a private receipt. It records the one-based data ordinal and raw row SHA-256 for every matching signed observation and molecular kit annotation. It requires the expected sources, relation, knowledge level, strain record link and exact multiplicities. Unrelated sources and targets are outside the comparison.

Exit 0 indicates the corrected signed and structural pattern. Exit 1 with a receipt indicates the historical pattern or a different or incomplete pattern. An invalid input raises an error before publication. A matching release establishes this graph projection only. The receipt adds zero scientific, production and calibration credits.

The October manifest SHA-256 is `20f6113edd39e29ff99787d545686411b74e3be7c9e167ea5f4b4d73249850c1`. Its complete merged edge SHA-256 is `89bc884207cae330185179a071707680887f67782128442fb38bbf3e1d902147`. The corresponding private historical receipt SHA-256 is `5662d0482d51d4e25687647fa58b87979771994c8804a66f38c256848bcaaf59`.

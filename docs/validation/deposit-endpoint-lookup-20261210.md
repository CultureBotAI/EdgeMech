# September node evidence for deposit cross-references

Two nonblind deposit reviews retained an unresolved subject category after a bounded lookup. A complete read of the September release found the subject of occurrence 6,594,946 on physical line 262,975 and the subject of 6,943,852 on line 269,546. Each appeared once with category `biolink:OrganismTaxon` and provider `infores:bacdive`. This supplies the missing released rows. Whether the category represents the intended entity and whether `close_match` is appropriate remain scientific judgments.

The node member has SHA-256 `0e5aa4e0c510e1ad3476d4298f21189a61f20b73b385d6c1ba60bbb36dd8b3a5`, 479,594,588 bytes and 3,354,500 data rows. All 20 distinct endpoint IDs for the five completed deposit cases and five prospective cases occurred exactly once in that member. Each had category `biolink:OrganismTaxon`. The first two-ID readback for 6,943,852 had SHA-256 `54284666b776bad303487cc47418f28e765ff6c14dea56e7f269b2efc95e3e05`. The operator's twenty-ID readback was `28ad9d91b5b507213578f84e7abcf4eaef502119fe4f9840690cdac300b8996f`.

For an individual case, use the subject and object from its verified release edge. Supply an independently pinned release manifest. The command reads the complete node member once, preserves all matches and writes one private JSON file. Its output includes the original fields, byte offsets, physical line numbers and row hashes. A missing ID has an empty match list after the complete member check. Give a reviewer only the rows for the case assigned to that reviewer.

```sh
python scripts/adhoc/lookup_release_nodes_20261210.py \
  --release "$RELEASE" \
  --manifest-sha256 f585e55a616d3771f382c91c78713cb8d74812c7ba177576090ccd5f9e6654b2 \
  --id kgmicrobe.strain:bacdive_58 --id kgmicrobe.strain:DSM-14400 \
  --out "$PRIVATE_CASE_DIR/september-nodes.json"
```

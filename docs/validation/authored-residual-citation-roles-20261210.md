# Citation fields in the 29 remaining reviewed originals

At the frozen 191-original cutoff, 144 originals yielded typed BacDive acquisition keys through the released fields, and a separate 18 yielded them through the verified MicrobeDecoder source-record route. This comparison examines the remaining 29 eligible physical September occurrences. It reopens each individual direct report and the source-record comparison before selecting originals.

| Measure | Count |
| --- | ---: |
| Original occurrences | 29 |
| Literal DOI publication endpoints | 2 |
| Literal PMID publication endpoints | 0 |
| Originals with nonempty publications, source citation, GO reference or PREGO evidence cells | 0 |
| Historical rows with matching triple, relation and primary source | 32 |
| Originals with at least one historical row equal in all shared columns | 29 |
| Historical rows with an identifier in an inspected role | 2 |
| Originals with several same-source, same-relation producer rows | 2 |

Both DOI values occur in the object column. One original matches two producer rows whose percentages differ. Another matches three rows equal on all shared columns. All matching physical lines and their hashes remain in the private report. A native CSV record identifier and an original ecosystem identifier appear as provenance on two separate originals. Neither field carries a publication identifier.

The earlier collection-accession lookup checked 25 of these originals and found no supported accession. Four entered the authored roster later. In the earlier source-record comparison, 24 lacked a native CSV locator and one had a contradicted strain identity. Four were outside that comparison. An independently verified producer-specific CSV-to-BacDive field route exists for two originals and one shared primary DOI. The same raw record also repeats the DOI in its bibliography. Those roles are recorded separately in the operator supplement. Neither the supplement nor this audit adds an authored assessment, literature judgment or admission.

## Offline replay

Use the deployed 191-original index and accompanying reports from #723, the #712 accession comparison, the authenticated #324 September census and eligibility bitmap, and the archived producer inventory from #404. The transformed directory must contain the corresponding original snapshot members in named subdirectories. The utility checks their complete byte digests. The 191-index, earlier comparisons, census, scope and source inventory all have fixed digest checks. Reports stay in a private directory.

```bash
set -e
umask 077
args=(--index "$index191" --accessions "$accession_comparison" --census "$census" --scope "$scope" --producers "$producer_registry" --transformed "$transformed")
reader=scripts/adhoc/reconcile_authored_residual_citations_20261210.py
uv run --frozen python "$reader" "${args[@]}" --phase canary --out "$private_dir/canary-final.json"
echo "c242370d33ecf8d05200932ee3d20322b3e1e80a27d61f511b1967a065b8573c  $private_dir/canary-final.json" | shasum -a 256 -c -
uv run --frozen python "$reader" "${args[@]}" --phase full --pilot "$private_dir/canary-final.json" --out "$private_dir/full-final.json"
echo "3247f37d7cbf45460dfd8e597e6c7d597a18d6ed464bc09f5f9f611fefc91932  $private_dir/full-final.json" | shasum -a 256 -c -
```

The first run bound one actual DOI object to its physical historical producer line and the eligible September row. The full run reproduced the same complete canary row, including its prior-accession disposition. The supplementary documentary review preserves the distinction between a field-owning source, separately matched strain bibliography, a later operator's paper and a rejected identity candidate. The finite literature inventory has no claim to completeness across external sources.

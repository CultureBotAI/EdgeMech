# October graph verification of the September assembly relation

All **15,584 eligible September MicrobeDecoder occurrences** that linked an LPSN taxon to a versioned NCBI assembly with `biolink:close_match` have a verified change in the retained October 18 graph. Each original pair occurs exactly once there, in the opposite direction, as `ncbi.assembly → biolink:in_taxon → lpsn`. Each October edge carries `RO:0002162`, the original MicrobeDecoder source and the exact original CSV record pointer. The September relation was `skos:closeMatch` for every row. [Upstream relation issue](https://github.com/Knowledge-Graph-Hub/kg-microbe/issues/1433)

The September nodes comprise **15,540 distinct LPSN taxa** typed as `biolink:OrganismTaxon` and **15,584 distinct assemblies** typed as `biolink:Genome`. Each requested ID resolved to one original node. This checks graph direction, relation, source lineage and recorded node categories. Determining whether the assembly belongs to the named organism still requires case-specific evidence. The source-fidelity and statement-truth judgments remain separate. [Example with a primary paper and assembly record](https://github.com/CultureBotAI/EdgeMech/pull/425)

The October archive was retained on M5 and reports build time 2026-10-18 11:56:34 UTC. Its complete compressed bytes, embedded manifest and 17,927,641-row edge member were hashed. The original September member contains 17,637,435 edge rows and its selected scope contains 16,044,752 eligible occurrences. The comparison covers NCBI assembly crosswalks. Other genome namespaces, individual scientific approval and public release verification require their own evidence.

## Reproduce

The reader has four commands. `original` uses the September TSV and eligibility bitmaps. `retained` reads an existing October archive and sends its compressed projection to standard output without extracting the graph to disk. `compare` checks the two authenticated projections. `nodes` verifies original endpoint categories against the complete September node table. Keep all outputs private.

```sh
umask 077
python "$READER" original --phase canary --scope "$SCOPE" --edges "$SEPT_EDGES" \
  --microbedecoder "$NATIVE_CSV" --join-policy "$JOIN_POLICY" --out "$PRIVATE/original-canary.gz"
python "$READER" retained --phase canary --archive "$OCT_ARCHIVE" > "$PRIVATE/october-canary.gz"
python "$READER" compare --original "$PRIVATE/original-canary.gz" \
  --retained "$PRIVATE/october-canary.gz" --out "$PRIVATE/relation-canary.gz"
python "$READER" nodes --original "$PRIVATE/original-canary.gz" --nodes "$SEPT_NODES" \
  --out "$PRIVATE/nodes-canary.gz"
```

Reopen the saved canary. September ordinal 8,143,194 must match October ordinal 16,765,867 on source record 10,902, with reversed endpoints and the directional relation. Confirm one October row on the endpoints and check both original node categories. Then use `--phase full` with new filenames and the same commands. The full result independently records 15,584 verified source bindings and an endpoint-pair cardinality of one for all 15,584 occurrences. The two counts can differ when a second source row asserts the same relationship. Full relation output SHA-256 was `b377e40e1210804e29a3ef71892f260c2536e3478de32d8b5b5f656d3745380b`. Full node output SHA-256 was `28ac5a61b3e3f05008e3803729e9ba8e07929effc7471538b2e5ecb1e3a5e4fe`. No formal review credit was added.

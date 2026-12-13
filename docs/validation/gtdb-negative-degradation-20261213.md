# Negative degradation assertions in the September GTDB–MetaTraits release

The release contains 211,315 occurrences with source `infores:gtdb-metatraits` and predicate `METPO:2000033`. The producer and release agree on the multiset of all 11 shared fields. Of these occurrences, 102,419 have a species summary that independently reproduces the negative majority and exact percentage of positive observations under the name-matching rule below.

| Comparison with the archived GTDB summary | Release reports 0% positive | Release reports a positive fraction |
|---|---:|---:|
| Negative majority and percentage agree | 101,844 | 575 |
| Positive percentage differs | 67 | 42 |
| Negative majority unestablished | 33 | 12 |
| Distribution lacks a binary negative result | 31 | 1 |
| Ambiguous endpoint names | 72 | 1 |
| No matching named substrate under the taxon | 17,418 | 20 |
| Taxon name absent or nonunique in the archive | 90,107 | 1,092 |

The comparison joins the frozen taxon preferred name to the archived species name, then checks the released object's preferred name and synonyms against the substrate in an archived degradation item. A simple initial capital in an alphabetic word such as “Cellulose” can match lowercase. Chemical formulas and stereochemical prefixes retain their case. Endpoint-name uniqueness is tested only among the endpoints occurring in these 211,315 rows. Ambiguous names within that group, multiple archive records and multiple candidate items prevent a match. Other chemical nodes can share a name. For example, the merged graph also names crystalline cellulose (CHEBI:62968) “cellulose.” The control checks compatibility with the actual released endpoint CHEBI:18246. It does not establish crystallinity. The output retains the September occurrence ordinal, comparison outcome and, for a unique candidate under these rules, its native JSONL line and zero-based summary index.

The comparison tests agreement with an exact-name candidate. GTDB source names can map to a common NCBI endpoint, and a different source record could have generated the released assertion. A percentage difference in this table needs a check of that mapping before it can be attributed to the producer. One individually reviewed original, 416739, supplied the control. Its species summary for *Lactococcus lactis* and cellulose reports 298 negative observations in two databases. Its release reports 0% positive. This group comparison adds no individual scientific reviews.

Running the same check with the producer's own node names and synonyms reproduced the same control and found 179,049 agreeing rows. Of the 211,315 physical originals, 101,184 matched the same archived item under both naming schemes, 1,110 matched different items under the two schemes, 76,755 agreed only under producer names, 125 only under release names, and 32,141 under neither. Numerical agreement alone therefore cannot identify the generating source item. The 1,110 different-item cases are particularly important when selecting an example for individual source review.

Original 57203 illustrates the limitation. For *Cupriavidus necator*, the producer's indeterminate-trait audit retains 25% positive, 75% negative and the native label “No robust majority.” Two other archived labels map to the same NCBI taxon. The hydrocarbon degradation summaries under *Cupriavidus necator_D* (line 14422, item 105) and *Cupriavidus sp000379565* (line 14438, item 14) each report 0% positive. Both are compatible with the release. The supplier row lacks a source-item pointer, so these records leave the generating summary unresolved.

Save the following as `manifest.json` in the KG-Microbe checkout containing the frozen September files. Paths resolve against the manifest's directory. The original local manifest hash, including its path strings, was `3de7c5b2edbec5fdd0aa06bbc2dc0ccf1887b0ea4c729a9dc38bf88292e1774e`. The complete private positions TSV has SHA-256 `9d962839ffcfd31c3fd5c4f16fa173c21147a7e80973595011346ca00a483842`.

```json
{
  "release": {"path": "data/merged/20260929/merged-kg_edges.tsv", "sha256": "e6a846112ff8c769a8daa8a3c509c3390bd7b5e341c7998ce9188ebece9d4c9a"},
  "supplier": {"path": "data/transformed/metatraits_gtdb/edges.tsv", "sha256": "5e6fa7e941838b8ed3280f159d52fdbf431a2e663bce6be0db549176aae0ff28"},
  "nodes": {"path": "data/merged/20260929/merged-kg_nodes.tsv", "sha256": "0e5aa4e0c510e1ad3476d4298f21189a61f20b73b385d6c1ba60bbb36dd8b3a5"},
  "native": {"path": "data/raw/gtdb_species_summary.jsonl.gz", "sha256": "cb2fa59208200105a9473b792c94a45ae41abc24583a37eeaec4c5e4c3d84a63"}
}
```

From an output directory, point `audit` at the script in EdgeMech and `manifest` at that input manifest. Check the pilot before running the second command.

```sh
python "$audit" --manifest "$manifest" --pilot --output pilot.json --positions pilot.tsv
python "$audit" --manifest "$manifest" --output full.json --positions full-positions.tsv
```

Verify the pilot returns ordinal 416739, archive line 29319, item 97 and comparison `corroborated` before running the full comparison.

For the second pass, replace the nodes input with `data/transformed/metatraits_gtdb/nodes.tsv` (SHA-256 `e276a8f7422334cf341f29475ea15e9dbdf94c6689cda86cf727bd029d8393f9`) and repeat the pilot and full commands in a new `supplier-nodes` output directory. With the two complete TSVs at `full-positions.tsv` and `supplier-nodes/full-positions.tsv`, run `duckdb :memory: < scripts/adhoc/join_gtdb_degradation_views.sql` from their common directory, using the script's absolute path if the checkout is elsewhere. The producer-name positions file has SHA-256 `5ba07889ffb2707b73b29c1dd768d1d37ff995eb23dafcc69487da222d968d24`.

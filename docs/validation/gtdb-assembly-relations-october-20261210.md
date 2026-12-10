# GTDB assembly classifications in the retained October 18 graph

All **901,341 eligible September assembly-to-species occurrences** from `infores:gtdb` have exactly one same-source October row for the same endpoints. In each case October keeps the assembly as subject and the GTDB species as object, changes `biolink:subclass_of` to `biolink:in_taxon`, and uses `RO:0002162`. The October 12 producer change is thus visible in the retained October 18 merged graph. [Producer change](https://github.com/Knowledge-Graph-Hub/kg-microbe/pull/1401) · [September case and source checks](gtdb-assembly-taxonomy-wcfs1-20261209.md)

| Measure | Count |
| --- | ---: |
| September occurrences with an `ncbi.assembly:` subject, a `GTDB:s__` object, subclass predicate and relation, and GTDB as primary source | 901,341 |
| Excluded by the September ontology-source masks | 0 |
| Unique ordered assembly–species pairs among the eligible originals | 901,341 |
| Pairs with exactly one October edge and the expected predicate, relation, direction and source | 901,341 |
| Pairs with a missing or duplicate exact correction | 0 |
| Pairs with a remaining subclass, reversed edge, different source or other assertion between those same endpoints | 0 |
| Additional October forward GTDB assembly-to-species `in_taxon` / `RO:0002162` pairs outside this cohort | 0 |

### What the comparison covers

September eligibility comes from all 882 partitions of its accepted selection. The script hashes both complete physical edge members and the October archive and embedded manifest. It reads 17,637,435 September data rows and 17,927,641 October data rows. For each selected endpoint pair it checks all October rows in both directions regardless of source, predicate or relation. Exact corrections and other assertions count separately. It groups multiple original occurrences by pair while retaining their multiplicity when calculating original-row counts. October supplies the comparison graph. No October eligibility denominator is asserted.

For the single-occurrence control, original 16,051,213 has subject `ncbi.assembly:GCF_000378165.1` and object `GTDB:s__Saccharibacter_floricola`. October data row 16,230,404 changes the relation for that exact pair. The next October row links the same assembly to an LPSN identifier under another source and falls outside this pair. The control matches the same row in the full run. [Canary receipt](gtdb-assembly-relations-20261210/canary.json) · [Full receipt](gtdb-assembly-relations-20261210/full.json)

The count measures how the two graphs encode the assignments. Each assembly's species identification, literature support and biological correctness still require their own evidence. The October artifact is a retained merge. This comparison adds zero formal scientific assessments, calibration admissions or production reviews.

### Reproduce

Set `SEPTEMBER` to the September 29 release directory containing the manifest and edge TSV, `SCOPE` to its accepted selection directory, `OCTOBER` to the retained October 18 tarball and `OUT` to a fresh output directory. Use the EdgeMech development environment. The first command verifies the stored single-occurrence result before permitting the full run.

```sh
set -eu
umask 077
mkdir -m 700 "$OUT"
reader=scripts/adhoc/compare_gtdb_assembly_relations_20261210.py
python "$reader" --release "$SEPTEMBER" --scope "$SCOPE" --october "$OCTOBER" \
  --ordinal 16051213 --out "$OUT/canary.json"
(cd "$OUT" && echo 'eff5525e929df84a889783cf6a1c658aae0b8230716817ca3c1c20a1a2818ee8  canary.json' | shasum -a 256 -c -)
python "$reader" --release "$SEPTEMBER" --scope "$SCOPE" --october "$OCTOBER" \
  --full --out "$OUT/full.json"
(cd "$OUT" && echo '9974908014502f0ca2fb2143136a9102da453643b934c601c7a8399223a3c75b  full.json' | shasum -a 256 -c -)
```

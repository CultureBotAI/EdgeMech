# Physical BacDive field citations at the 1,114-review cutoff

The SQLite index connects a September release occurrence to its literal DOI, reconciled work identifier and qualifying source. Each reported association can be queried in either direction. All 85,186 publisher-inclusive roster keys are in `works`, including 81,799 with zero qualifying pairs. The `sources` table can have several rows for a single pair.

The full replay verified 280,364 physical row hashes and their stable occurrence IDs. The rows cover 3,387 literal keys and 3,386 distinct works after alias reconciliation. Every original in this snapshot has one qualified work. The mixed census contains 311 of the qualified pairs, the M5 public census 164 and the M5 registered census 152. These flags report which originals have a documented review. Personal article reading is tracked separately.

Use `scripts/adhoc/build_qualified_field_pair_index.py` with `--evidence` pointing at the directory of pinned source reports, `--release` pointing at the September `merged-kg_edges.tsv`, and `--out` pointing at a new SQLite file. Adding `--work 10.1099/ijsem.0.000921` selects the indexed work and its literal aliases. This control reproduces 40 physical pairs, including a microaerotolerant original qualified by its structured field. Run the same command with the work selector omitted to build the full index.

```sql
SELECT ordinal, occurrence_id, row_sha256, doi, indexed_work, source_role
FROM citation_coverage JOIN sources USING (ordinal, doi)
WHERE ordinal = 3432974;

SELECT doi, COUNT(ordinal) AS qualified_originals
FROM works LEFT JOIN pairs USING (doi)
GROUP BY doi ORDER BY doi;
```

The builder checks the complete release digest and ordinal bitmap. It reads seven source families with their original qualifications, then adds the catalogue and later field-specific witnesses. The five oxygen terms stored with keyword or structured route labels require DOI agreement across all matching references. Two remaining candidate-only Li pairs are excluded from the confirmed count. For every roster key the builder compares the physical, mixed, M5 public and M5 registered counts with the independently generated 217-column report. This permits checking a record-wide bibliography association separately from a DOI supported by a field or compiler position.

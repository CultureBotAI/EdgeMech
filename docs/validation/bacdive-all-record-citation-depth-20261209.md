# Citation depth across frozen BacDive records and their explicit release links

Only the LPSN database article or a recognized StrainInfo dataset occurs in the typed bibliography of **72,072 of 99,392 raw BacDive records**. Those records account for **2,529,770 of 4,385,823 eligible September release occurrences** with an explicit BacDive locator. Each original ordinal counts once even when its subject and publication point to the same record. [LPSN article](https://doi.org/10.1099/ijsem.0.004332) · [Verified StrainInfo identifier family](https://github.com/CultureBotAI/EdgeMech/pull/432)

| Contents of the resolved records’ typed DOI fields | Raw records | Eligible occurrences with explicit locators |
| --- | ---: | ---: |
| Raw ID absent from this download | — | 1,171 |
| No typed reference or bibliography DOI | 942 | 38,584 |
| LPSN database article only | 43,926 | 818,787 |
| Recognized StrainInfo datasets only | 1 | 273 |
| Both LPSN and recognized StrainInfo datasets only | 28,145 | 1,710,710 |
| At least one other typed DOI | 26,378 | 1,816,298 |
| Total | 99,392 | 4,385,823 |

The retained raw roles are `reference_doi` and `bibliography_doi`. The comparison uses the normalized keys whose original literal, field pointer and offsets are preserved in the frozen catalog. The other typed DOI category includes resources of undetermined type and relevance. The record’s own version DOI, untyped text and separately attributed malformed entries fall outside these two roles. [Typed-mention witnesses](https://github.com/CultureBotAI/EdgeMech/pull/402)

The explicit bridge contains 8,707,014 locator tokens. All their original ordinals pass the selected eligibility bitmaps. A released occurrence can point to several records in principle. The calculation takes the union of the resolved records' keys, reports incomplete ID resolution separately and counts each ordinal once. Here each occurrence points to one distinct strain ID. The 1,171 unresolved occurrences use 769 missing IDs. Every one of the 99,392 raw records has at least one eligible explicit link. [Locator bridge](https://github.com/CultureBotAI/EdgeMech/pull/316)

The remaining 11,658,929 eligible originals have no explicit BacDive locator. The earlier graph-wide DOI/PMID analysis found 219,052 eligible occurrences with a graph identifier, including 198,494 with a typed DOI on an explicit BacDive record. This report measures the explicit route alone. Its resource classes establish no primary-paper acquisition count or scientific credit. The 951 assembly occurrences in the earlier source-field audit use a separately recovered route; primary publications may already exist outside their typed BacDive fields. [Graph publication evidence](https://github.com/CultureBotAI/EdgeMech/pull/335) · [Assembly audit](https://github.com/CultureBotAI/EdgeMech/pull/433)

## Reproduction

Use the frozen SQLite catalog, full explicit locator Parquet and directory containing the selected-scope manifest and bitmaps. Run the following in the EdgeMech environment. The JSON output is private.

```sh
python scripts/adhoc/measure_bacdive_citation_depth_20261209.py \
  --catalog "$PRIVATE/doi-full.sqlite" --bridge "$PRIVATE/bridge-full/locators.parquet" \
  --scope "$PRIVATE/selected-review-scope-v1" --ordinal 4421370 --output "$OUT/canary.json"
```

The canary reopened with SHA-256 `903f537b7b7ea5045fa7c159b11e42c906d6db2a1f0d8a3c66acfa208bb7ed9b`. The independent original occurrence reader confirms both locator positions reach strain 140893. The citation reader preserves the same DOI in both source roles and the second distinct DOI in its reference role. [Original occurrence lookup](https://github.com/CultureBotAI/EdgeMech/pull/324)

Replace `--ordinal 4421370` with `--all` and use a fresh output path for the aggregate. Its SHA-256 is `b93bcde1245d2c0ec1c7d57a69904dcca8b1098665646dbc97d28ae2f45683bb`. Use `--ordinal N` to see a different eligible occurrence's linked IDs and normalized keys by role. Use `--bacdive-id N` for a single strain, including IDs absent from the download. The source and full result retain the release, raw, catalog, Parquet and scope-manifest identities.

An independent SQLite and DuckDB calculation deduplicated the Parquet by ordinal and strain, grouped the original typed keys, and reconstructed every row of the table. Its full JSON SHA-256 is `4d81e35f1504b114be2d8b137c270cdb4fad3671c2b3b2e6b08e01173e394f5a` with DuckDB CLI 0.10.2. Run the block with `PHASE=canary` first and inspect its saved result. Then rerun with `PHASE=full`. Set `OUT` to your existing private output directory. Each phase creates a new, separate directory and fails if its destination already exists.

```sh
(
set -euC
umask 077
case "$PHASE" in
  canary) ordinal=4421370 ;;
  full) ordinal=NULL ;;
  *) exit 2 ;;
esac
run_dir="$OUT/depth-sql-$PHASE"
mkdir -m 700 "$run_dir"
sqlite3 -readonly -header -csv "$PRIVATE/doi-full.sqlite" \
  "SELECT r.bacdive_id, d.normalized_doi FROM records r LEFT JOIN doi_occurrences d ON d.record_index=r.record_index AND d.role IN ('reference_doi','bibliography_doi')" > "$run_dir/typed-keys.csv"
duckdb -batch -bail -json -cmd "
  CREATE VIEW source_bridge AS SELECT row_number,bacdive_id FROM read_parquet('$PRIVATE/bridge-full/locators.parquet');
  CREATE VIEW source_keys AS SELECT * FROM read_csv('$run_dir/typed-keys.csv',header=true,columns={'bacdive_id':'BIGINT','normalized_doi':'VARCHAR'});
  CREATE VIEW selection AS SELECT $ordinal::BIGINT AS ordinal;" ':memory:' \
  < scripts/adhoc/verify_bacdive_record_depth_counts_20261209.sql > "$run_dir/independent.json"
)
```

# September sources for 113 positive motility assertions

All **113** positive BacDive occurrences left without a matching morphology field in [the signed citation census](https://github.com/CultureBotAI/EdgeMech/pull/763) have a literal `motile` tag under `General/keywords` in the September transform input. They represent 113 different strain records. Each tag maps to `METPO:1000702` with the historical producer. Each case has exactly one matching finalized BacDive edge and one enrolled September release row. Both physical rows carry `biolink:has_phenotype`, relation `RO:0002200` and the strain’s BacDive URL.

The accepted September 29 input, 784,112,058 bytes, has SHA-256 `57344e55e5683d168b735b6f186fd239d5637820d0c1559a210945bca883cea2`. The source receipt binds that version to the transform, finalizer and merge. The reader exercises the keyword map and shared-tag path of the historical code at `1408e709`, using the two registered METPO templates and the canonical alias table. Both mappings recognize the literal tag for every selected occurrence. The maintained producer at `eea87426` also includes both keyword paths. The final edges do not record which invocation supplied a row after deduplication. [Historical source chain](https://github.com/CultureBotAI/EdgeMech/pull/406)

The keywords are scalars. Each strain has one separate reference at the parent `General` object. For 70 strains it points to a collection catalogue and for 43 it contains one of two DOI keys. Those links remain parent-level context. The earlier census continues to have 6,757 originals with a DOI on the signed morphology observation’s own reference. This follow-up adds source provenance for 113 originals and zero scientific reviews.

To reproduce, run `scripts/adhoc/trace_bacdive_motility_keywords_20261210.py` in the historical KG Python environment, with that checkout on `PYTHONPATH`. Supply the EdgeMech evidence directory via `--root`, the preserved KG data directory via `--kg-data`, the historical checkout via `--historical`, and a private file via `--out`. Reopen the one-original result before passing it to `--verified-pilot` with a separate full output. The reader rehashes the entire producer and release edge members and the native BacDive array, and retains the raw keyword pointer, separate parent reference and physical row hashes privately.

| Output | SHA-256 |
| --- | --- |
| One original | `dc7e97cc9098fe168f3a274529cbc6d7d3ce7c208fd3ece74f68be0330df1257` |
| All 113 originals | `049ef89a64b2c809d4f03e09845cdd7598e173db0f9ef243a542af97abb592b5` |

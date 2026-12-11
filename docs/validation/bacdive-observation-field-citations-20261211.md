# September observation-field citation coverage

All 706,765 eligible BacDive originals with predicate `METPO:2000511` match one physical producer row and one reconstructed raw field parent. The source array contains 21,392 contributing records. Each field parent resolves to one reference item. Those items supply a DOI for 675 originals, spanning 11 distinct DOI keys, and a PMID for 120 originals. The remaining 706,090 originals have no literal DOI on their field reference. The historical build records allow reconstruction of the candidate source position. They do not contain a per-original trace of the generating write.

| DOI role on the raw record | Originals with that role |
| --- | ---: |
| Any reference item | 700,076 |
| Bibliography | 196,002 |
| Record version | 706,765 |

The record roles can overlap. These counts measure source provenance. Article access, scientific assessment, calibration and production outcomes have separate evidence requirements.

## Local replay

Run `scripts/adhoc/bacdive_observation_field_citations_20261211.py --root EVIDENCE --kg HISTORICAL_KG --out PRIVATE` and reopen `pilot.json.gz`. Add `--verify` to check its identifier bindings. The subsequent `--full` run verifies the protected pilot and reproduces it before opening the population. It checks its identity again inside the full result. Run `--verify --full` to reopen the full result and recompute each field identifier from the raw-item table. Review the retained counts and digests.

The standalone verification uses the frozen population summary digest to authenticate the full lookup. It compares the complete pilot row and its citation-item table with those in the population. The lookup authenticates the September release and eligible ordinals, the producer rows, the archived producer and lookup rules, and the raw field and citation sources. The private lookup stores physical row digests, original ordinals, numeric field positions, reference links, and literal and normalized identifiers. It preserves alternative field positions or unresolved references if encountered. It omits biological names, result values and article text.

| Private artifact | SHA-256 |
| --- | --- |
| Single original | `33f8f528fb761a6ce13fb3f882762692db12f4b7a525eefa713265a286801f1d` |
| Single-original check | `96b78bafe273be74e5b6f99a75507b0b41f6e16ab746ceab215a2cb84ecd4e64` |
| Compressed population | `6dce7c04660b4cc433aba55d02616fb25b3acd975951be9400256b5783a031f5` |
| Population summary | `764750c6a269e11675ed0e26911fd33f9681aad24e97515ae731bde02f8432c3` |
| Population verification | `4c23692b6856aaa4a49518eeb05b82a2e18352a8010aa861dc0ac68056c73223` |

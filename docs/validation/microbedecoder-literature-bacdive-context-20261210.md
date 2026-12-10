# BacDive citation context for September MicrobeDecoder literature originals

The frozen cohort contains 463 eligible physical originals from 85 source CSV records. For 438 originals from 80 records, the reported numeric BacDive ID resolves to a single raw record and at least one literal collection deposit agrees. Another 12 originals from three records lack a reported ID. Each of these has two independently named collections whose exact tokens both identify one raw record. The central species, literature species and raw species also agree. The remaining 13 originals from two records have no qualified record owner.

| Citation source in the 83 linked raw records | Literal spans | Distinct normalized keys |
| --- | ---: | ---: |
| Reference item | 267 | 88 |
| Record bibliography | 90 | 86 |
| BacDive record version | 83 | 83 |

Reference items and bibliographies together contain 168 distinct keys. The earlier DOI identity checks classify 97 as acquisition keys and 71 as StrainInfo dataset keys. The selected records contain zero untyped DOI candidates and zero previously verified malformed DOI fields.

For 135 originals, covering 24 distinct keys, a reference or bibliography DOI also appears among the enrolled MicrobeDecoder paper identities. Of those originals, 132 have a literal source citation DOI and three use a historical title match. Correction notices remain separately labeled. The join records exact DOI spans, reference-item pointers, record-internal field links and the independently enrolled paper roles. Agreement on a paper identifier establishes strain-record context. Matching the cited observation to a specific MicrobeDecoder assertion requires a separate source check.

None of the 463 originals has an explicit September release locator for BacDive. Sixty-two native CSV records also appear in the earlier assembly comparison. The assembly and literature cohorts have zero overlapping physical originals. Ten literature originals appear in the 488-case historical inventory and zero appear in the 191-case authored inventory. The comparison adds zero scientific or production reviews and leaves the release-wide counts unchanged.

## Reproduction

The reader reopens the private source audit from #756, the paper-role inventory from #780, the physical September census and scope, the original CSV and BacDive JSON, the checked SQLite DOI catalogue and the earlier strain-identity dispositions. Deposit comparisons use exact token values. A bare numeral can match a raw literal but cannot identify a named collection on the missing-ID route. The raw stream is consumed to its authenticated end for both canaries and the full run.

Run `scripts/adhoc/trace_literature_bacdive_citations_20261210.py` with `--root`, `--native-zip`, `--raw-bacdive`, `--census`, `--policy` and a new `--out` path in a private directory. First reopen the default reported-ID canary. Then pass `--ordinal` for the separately enrolled missing-ID canary. The full invocation takes both saved outputs through `--verified-pilot` and `--verified-deposit-pilot`. It replays both complete objects and checks their bytes and private modes before publishing.

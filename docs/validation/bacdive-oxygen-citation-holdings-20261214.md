# Article availability for BacDive oxygen-tolerance citations

At the dated library cutoffs, M5 held a PDF or full text for a cited work on **575 originals** where all references on the selected field pointed to the same DOI. Of those, 574 cited the Barberán compilation. Original 4407368 cited a different work, DOI `10.1099/ijsem.0.002140`. Both hosts had verified the same PDF for that work.

| Source endpoint | Physical originals examined | All references agree on one DOI | Cited body held on M1 | Cited body held on M5 | Of M5 total, citing Barberán |
| --- | ---: | ---: | ---: | ---: | ---: |
| Aerobe | 9,734 | 1,506 | 683 | 518 | 517 |
| Anaerobe | 4,954 | 135 | 93 | 57 | 57 |

The M1 measurement finished on December 13, 2026 at 21:28:50 UTC. The M5 measurement finished on December 12 at 06:09:23 UTC. Both checked the same frozen roster of 84,671 native DOI keys. Body counts require previously verified local PDF or full-text bytes. A separate pair of columns counts verified abstract objects. Holdings alone provide no evidence of personal reading or of what an article reports about a strain.

## Reproduction

Run `scripts/adhoc/run_signed_field_doi_sql.py oxygen-holdings --manifest INPUTS.json --out NEW_DIRECTORY` with the repository Python environment. Each input entry supplies a path and SHA-256. The seven entries are `source_evidence`, `classified`, `candidate_pairs`, `aliases`, `native_keys`, `m_one` and `m_five`. Add `--work 10.1099/ijsem.0.002140` to reproduce the single-work check on the aerobic inputs.

The single-work check recovered original 4407368 and one body on each host. The full reports preserve the physical occurrence, release-row digest, source route, literal DOI and indexed work. They retain originals with no typed DOI, with a DOI on only some references, or with multiple DOI candidates. A row with a missing DOI has no measured work. The two roster flags identify which literal and indexed keys each native audit could measure. Summary counts are grouped by citation status, source route and work role. An original with multiple candidate works can appear in more than one summary group.

# Article bodies for field-source DOIs outside the authored worklist

The reader combines the nine-family citation union with the 209-original worklist and the eleven field-bound Task93 additions. A DOI enters the comparison when a field points to it directly or through a single source candidate. The independent M1 and M5 23:00 UTC snapshots supply the DOI-to-library-record mappings. Only a verified PDF or full-text object counts. For M1, the reader also reopens the complete current object and canonical catalog record, verifies their hashes and sizes, and checks the record identifiers.

From the worktree, run `python scripts/adhoc/compare_nine_family_held_sources_20261211.py --root CAMPAIGN --m1-library LIBRARY --out PILOT` with the paths to the campaign directory, M1 library and pilot output. Reopen the saved control. Run the same command with a fresh output and `--verified-pilot PILOT` for the full join. Both reports retain their exact inputs, snapshot times, per-DOI source-family counts and provider-record identities.

The 221-case worklist contains 36 distinct field-bound DOI keys. Six additional DOI keys have a body in the measured libraries. Together they account for 41 DOI–original incidences in the nine families. These are acquisition and scheduling data. Individual article inspection, eligibility, ownership and scientific assessment have separate records.

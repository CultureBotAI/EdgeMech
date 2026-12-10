# Source evidence for the September BacDive DOI roster

The private index is keyed by the DOI as it appeared in the frozen BacDive reference or bibliography. The 84,671 keys cover 231,355 occurrences. The original mention table contains the individual source pointers. Its companion table identifies a released strain-record witness. The index records the checksums of both tables.

| Historical citation group | Distinct literal DOI keys | Raw mentions |
|---|---:|---:|
| StrainInfo dataset registered with DataCite | 46,260 | 46,260 |
| Same-item DOI and PMID matched in the historical MED comparison | 38,286 | 77,476 |
| Same-item PMID with an exception in the MED comparison | 26 | 27 |
| Other DOI with no PMID on its source item | 99 | 107,592 |
| Total | 84,671 | 231,355 |

Each row retains its raw citation roles and the evidence specific to its group. Dataset rows include the registered landing page and its strain identifier check. Article rows preserve individual PMID observations, including both distinct records for `10.5817/csf2021-5-172`. An exception row retains the original DOI and any separately established corrected work identifier. The source reports identify where an abstract was observed, where a catalogue holds a document, or where an identity still needs resolution.

The library columns report each host's own measurement time, object type, record checksum, payload checksum, byte count and local verification status. A PDF or full text counts as locally available only when the measuring host verified its bytes. The totals distinguish a literal DOI match from a match to the identified work after a validated correction. Each host record lists the DOI or DOIs it matched. Earlier PMID-only observations retain their original dates in the exception data. The private index also records publisher-summary access for Lewin’s 1969 study. These observations measure source availability. An individual edge decision requires its own scientific assessment.

Run `scripts/adhoc/index_bacdive_citation_sources_20261210.py` with the audit root, the private MED and exception reports, their checked SHA-256 values and an output path. The first run saves the two-PMID case. Supply that file with `--verified-pilot` for the complete roster. The reader checks that the selected DOI partitions cover the original roster exactly once and compares every MED pair with the earlier dated index. It separately checks the raw mention counts and reopens the persisted gzip output. Both host cutoffs and all input digests are carried in the result.

# September BacDive positive activity citation coverage

Of 438,289 eligible originals, 22,866 have one reconstructed source field with a DOI. Another 42 have a DOI shared by every alternative field. A further 2,656 have at least one DOI among the alternatives but none in common. Each original matches one physical producer row. The graphs retain the finalized row, while the raw fields can identify several independent sources for it.

| Candidates for the finalized original | Eligible originals | Any candidate DOI | Any candidate PMID |
| --- | ---: | ---: | ---: |
| Single explicit entry | 51,597 | 22,318 | 17,992 |
| Single panel field | 283,028 | 548 | 142 |
| Multiple explicit entries | 2,671 | 1,440 | 1,395 |
| Multiple panel fields | 25,189 | 17 | 8 |
| Both source types | 75,804 | 1,241 | 1,078 |
| **Total** | **438,289** | **25,564** | **20,615** |

The single-field set contains 2,757 distinct DOI keys. The union across all candidates contains 2,840. All 27,607 selected source records have a record-version DOI. Some same-record reference carries a DOI for 434,480 originals, and 146,498 originals have a bibliography DOI. Each possible field’s immediate reference, DOI and PMID appear separately from the wider record inventory in the private lookup.

The September generator and archived property table route the literal positive sign through two source branches. The table assigns no weak value to this predicate. The separate chemical branch has no eligible mapped field for this predicate in the archived configuration. All 9,618 earlier positive panel controls match on original ordinal, physical digest, panel reference item and DOI set. This is citation attribution with zero new scientific assessments.

Run `scripts/adhoc/bacdive_positive_activity_citations_20261211.py` with `--root` pointing to the evidence directory, `--kg` to the retained source checkout, `--out` to a private directory and `--pilot-ordinal` set to the locally enrolled control. Inspect the persisted pilot. The same command with `--full` authenticates and reproduces that pilot before opening the full cohort. The output records opaque physical identities and source positions without assay names or physiological measurements.

| Private artifact | SHA-256 |
| --- | --- |
| One-original pilot | `0627ec08b51164233c6dfa3935817acde6111fdaa8d414c73b791c9fda0e1710` |
| Full lookup | `c32bc4c5bb0f407da524c77258f7e4acd94d14a3985e24767e7732dac2569d96` |
| Summary with independent per-item reconstruction | `1c3b1e7d0843b24d815c91cc497df4ad5cff9208b859e2106447223ed3de3b74` |

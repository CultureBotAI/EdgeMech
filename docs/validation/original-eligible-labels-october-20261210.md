# October names on the September eligible endpoints

Of the 79,533 distinct node IDs with missing labels on eligible September occurrences, **79,490 still have a blank name** in the retained October 18 graph. Another 38 have acquired a nonblank name and five exact IDs are absent. Each of the 79,528 conserved IDs has exactly one October row. This comparison uses the complete September denominator of 16,044,752 eligible original occurrences and the 238,356 affected originals from the accepted census. [September denominator and census](eligible-endpoint-metadata-20261210.md)

| October status of the originally unnamed node | Distinct IDs | Affected September subject roles | Affected September object roles | Original occurrences touching the status |
|---|---:|---:|---:|---:|
| One row with a nonblank name | 38 | 5,450 | 34,555 | 40,005 |
| One row with a blank name | 79,490 | 19,588 | 170,901 | 189,590 |
| Absent exact ID | 5 | 9,237 | 0 | 9,237 |
| Multiple exact rows | 0 | 0 | 0 | 0 |

**39,808 originals now have a name on every previously unnamed endpoint.** Of the other 198,548 originals, 189,114 touch only a still-blank ID, 8,958 touch only an absent ID, 279 touch a still-blank and an absent ID, and 197 touch a still-blank and a newly named ID. In total, 1,375 originals had both endpoint roles affected, with two distinct IDs in each case. A single original may contribute to two states in the incidence counts above. The private receipt preserves its original ordinal, occurrence ID, September row digest and missing role or roles.

The surviving blank IDs have literal prefixes INSDC (22,772), doi (19,230), IMG (18,374), PMID (17,303), NCBITaxon (1,309), BTO (367), EC (133), gold (1) and mediadive.ingredient (1). The 38 newly named IDs are GTDB (25), EC (8) and ENVO (5). The five absent IDs have the ENVO prefix. The comparison verifies node display metadata at fixed IDs. Relationships, possible replacements for absent IDs, category validity and individual literature support require their own evidence. Formal scientific, calibration and production credit remain zero.

## One original through the actual merge

September ordinal 4,842,406 names `EC:3.4.11.6` as its object. The admitted EC producer's node line 9,551 supplied **aminopeptidase B**, while the admitted BacDive node line 1,170 supplied an empty name. September merged node line 1,170 kept the ontology synonyms and had an empty name. The same exact October ID occurs once at physical line 1,170 with the preferred name. Its October row SHA-256 is `77dcae9c26ef782e5f857f355f1f44ad367b01836c2629a0ffe61fec0ec0a83f`. [ENZYME entry](https://enzyme.expasy.org/EC/3.4.11.6)

KG-Microbe's implemented fix makes both merging orders retain a nonempty node name in this conflict. Commit `c37cde9157a4` is the direct parent of the documented October build revision, `bcfa6bf5b-dirty`. On master `eea874265`, a fresh native `kg merge -y merge.yaml -p 1` replay used the two exact September rows with original headers, in EC-then-BacDive order, and an empty edge input. Its one-row node member named aminopeptidase B and had SHA-256 `e97d42880d5e572270944d0c541105792fc597d73b8bc45a4bd8966409f27d49`. The original assertion's assay mapping was outside this test. The October object is a retained local build. The upstream GitHub Releases listing still designated March 7, 2025 as its latest publication at the time of inspection. [Implementation](https://github.com/Knowledge-Graph-Hub/kg-microbe/commit/c37cde9157a4acca97b40c3c32ba9c5861e71ffb) · [Original issue](https://github.com/Knowledge-Graph-Hub/kg-microbe/issues/1674) · [Published release](https://github.com/Knowledge-Graph-Hub/kg-microbe/releases/tag/2025-03-07)

## Reproduce the comparison

Use the September content inventory and scope directories from the original census, its full JSON receipt as `BASELINE`, the retained October archive as `ARCHIVE`, and a new private directory for outputs. The reader verifies the complete archive bytes, embedded manifest and complete 509,255,717-byte node member containing 3,440,986 rows. It retains *every* matching October row, physical line, byte offset, row digest and label-presence flag. A node with multiple matches remains ambiguous even when their names agree. [Comparison reader](../../scripts/adhoc/compare_eligible_labels_october_20261210.py)

```sh
set -eu
umask 077
mkdir -m 700 "$OUT"
reader=scripts/adhoc/compare_eligible_labels_october_20261210.py
python "$reader" --inventory "$INVENTORY" --scope "$SCOPE" --baseline "$BASELINE" \
  --archive "$ARCHIVE" --ordinal 4842406 --out "$OUT/canary.json.gz"
(cd "$OUT" && echo '9d48fbe55db1c45d373fc4420a262352c78a704fdc8a7063603eb32a82e47d0f  canary.json.gz' | shasum -a 256 -c -)
python "$reader" --inventory "$INVENTORY" --scope "$SCOPE" --baseline "$BASELINE" \
  --archive "$ARCHIVE" --out "$OUT/full.json.gz"
(cd "$OUT" && echo '7cd6ec95e121652778b37505c86ca9401c3fffef94c11c746336bd33b2dbdcdb  full.json.gz' | shasum -a 256 -c -)
gzip -dc "$OUT/full.json.gz" | jq '.summary'
gzip -dc "$OUT/full.json.gz" | jq '.october_exact_id_rows["EC:3.4.11.6"]'
gzip -dc "$OUT/full.json.gz" | jq '.occurrences[] | select(.[0] == 4842406)'
```

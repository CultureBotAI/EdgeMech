# October BacDive parent decisions in the September release

Ten eligible September edge occurrences have an individually documented October producer review beyond the 475 found in the four original EdgeMech inventories. This raises the historical minimum across both review methods to **485**. The four-inventory count stays 475. The October work covers taxonomic assignments and their source evidence. The current six-axis campaign has its own admission criteria. [Original September baseline](https://github.com/CultureBotAI/EdgeMech/pull/410) · [Historical accounting issue](https://github.com/CultureBotAI/EdgeMech/issues/224)

| September release ordinal | October decision |
| --- | --- |
| 2,921,486 · 2,971,296 · 6,505,244 | Rejected the *Moorella* insect genus as parent of CCOS 2103, DSM 116161 and BacDive 175523, respectively. The native taxonomy places this target under Insecta. |
| 3,628,490 | Withheld the bacterial parent for BacDive 135102. Its description supports a prokaryote and leaves the domain unresolved. |
| 5,757,373 | Supported an inferred order-level parent for BacDive 158112. |
| 6,473,450 · 6,473,452 | Supported an inferred class-level parent for each of BacDive 174638 and 174639. |
| 5,872,065 · 5,882,083 · 5,897,754 | Supported an inferred phylum-level parent for each of BacDive 161530, 162179 and 163484. |

The October 1 narrative names each of the eight BacDive records. The separate Moorella opinion explicitly rejects the record's assigned parent and both derived deposit-parent assertions. The two issues published on October 1 pin the 212-record file (`1761c94f7ad97031e067237150a7bf2f175d9ff77f2b6222ef8dea82224670ce`) and the narrative (`d3b8b980c8b85a92b4edb619de4294ca1934493d5fb51189f8302adbd757c3bb`). The independent Moorella memo's two October authoring events reproduce its exact bytes (`0d8359f72551a7d1c4bc2b788312ef332b578c033ec412e11818fbd98f659392`). [Wrong-parent finding](https://github.com/Knowledge-Graph-Hub/kg-microbe/issues/1364) · [Taxonomy-cache finding](https://github.com/Knowledge-Graph-Hub/kg-microbe/issues/1365)

The primary species description identifies ACPs as the type strain under DSM 116161 and CCOS 2103. The BacDive classification's reference 125416 points to the DSMZ catalogue. Its raw record DOI is `10.13145/bacdive175523.20241212.9.2`. The primary article DOI was recovered independently. The original taxon ID 216400 belongs to the wasp genus *Moorella*. A replacement species assignment needs its own review. [Primary paper](https://doi.org/10.1093/femsec/fiae109) · [NCBI target 216400](https://www.ncbi.nlm.nih.gov/Taxonomy/Browser/wwwtax.cgi?id=216400) · [DSMZ catalogue](https://www.dsmz.de/collection/catalogue/details/culture/DSM-116161)

## Reproduce the join

Use the October `data/resolve93-20260930.2qMze1` archive, the two verified taxonomy streams from #390 and the full historical partition from #410. The script checks the input digests, all 13 original producer fields, producer row number and hash, original release occurrence identity, BacDive source owner and the original four-inventory overlap. It preserves each record's DOI pointers and offsets. For the two deposits it retains the citation inventory of the originating BacDive record. Source and record citations still need passage-level review for each claim. [Taxonomy projection and original-file verification](https://github.com/CultureBotAI/EdgeMech/pull/390)

Set `KG` to the KG-Microbe checkout containing the retained September and October data, `PROOFS` to the private December evidence root and `PRIVATE` to a fresh private output directory. Identical private outputs may be reused. Run the pair with the project Python environment.

```sh
review_phase() {
  python3 scripts/adhoc/bind_historical_bacdive_taxonomy_20261209.py \
    --historical "$KG/data/resolve93-20260930.2qMze1" \
    --taxon-cohort "$PROOFS/taxonomy-source-cohort/full" \
    --baseline-index "$PROOFS/evidence-status-partition-224/full.json.gz" \
    --phase "$1" --out "$PRIVATE/named-$1.json" &&
  python3 scripts/adhoc/verify_october_bacdive_parent_membership_20261209.py \
    --kg "$KG" --proofs "$PROOFS" --phase "$1" \
    --writer "$PRIVATE/named-$1.json" --output "$PRIVATE/verified-$1.json"
}
review_phase canary
shasum -a 256 "$PRIVATE/named-canary.json" "$PRIVATE/verified-canary.json"
```

Inspect the private canary for 6,505,244. Its occurrence ID is `urn:kg-microbe:occurrence:v1:077546d093c28ac69fe90593be49538025af7c4692fa3af77667da639b352b0a`. Compare both hashes below, then run `review_phase full`. The full receipt covers all **813** historical record-parent witnesses and the **two** additional deposit parents rejected in the Moorella memo. All 815 bind to unique original eligible occurrences. None overlap the four baseline inventories. Of the 212 historical rule classifications, eight records have additional individually attributed judgments. The other 204 contribute no individual decisions to this count. The 818-record extraction also covers five records without an original record-parent edge. That extraction documents source conservation and adds no scientific approvals.

| Readback | SHA-256 |
| --- | --- |
| One release occurrence | `7156e5d1880475c0415d7259dbf0877ce48308dde3888bc775547e9cea3975be` |
| Independent readback of one | `a5e14427c7836c23cce372510d558fac31d4b7cb6b989f8be6e7fcb54ab14667` |
| 815 release occurrences | `9bcb1bcbdc068d4c6976960e9b395decf92e35222bd782d7b43784d29d59a20a` |
| Independent readback of all 815 | `c700ec95ab0e7ba3ad6950555ec94a158bc29c042b194a231df2904887e1d4ba` |

The independent verifier reads the original producer and merged TSV members and reconstructs each occurrence ID and eligibility bit. It reads the dated narrative paragraphs for the seven named strain decisions and the separate memo for the three wrong-parent rows. Lines 64–67 of that memo identify the direct strain and both deposits by original physical edge line. Across the 815 matched occurrences, the raw citation inventories contain 815 record DOI mentions, 402 reference DOI mentions and 112 bibliography DOI mentions. The two deposit rows each carry the originating record's citation inventory, so these are occurrence-level counts.

To keep these ten prior reviews out of a search for unreviewed rows, combine their ordinals with the current assignment list and pass the combined list to the #410 reader as `--skip-file`. The original four-inventory index remains reproducible.

The historical dispositions do not establish an exhaustive previously reviewed queue. Production and calibration credit added by this reconciliation are both zero.

## October 18 canonical graph

The October 12 resolver fix is present in the canonical graph built on M5 on October 18 at 11:56:34 UTC. The BacDive strain, CCOS 2103 and DSM 116161 each retain one `biolink:OrganismTaxon` node. The strain now reads `bacdive_175523 strain of Moorella carbonis Böer et al. 2024`. All three rejected parent edges to `NCBITaxon:216400` are absent, with no replacement NCBI subclass parent for these three subjects. Both strain-to-deposit `biolink:close_match` edges survive at October ordinals 6,500,285 and 6,500,286. The reader hashed the complete canonical graph (3,440,986 nodes, 17,927,641 edges) against its embedded manifest and the complete retained BacDive producer (298,588 nodes, 4,454,892 edges) against its finalization receipt. The build records `bcfa6bf5b-dirty`, canonical `merge.yaml`, and a BacDive code fingerprint matching the retained producer receipt. Exact reconstruction of the dirty checkout remains unverified. As of December 9, the public index still listed March 7, 2025 as the latest published release. The November 16 BactoTraits correction is a separate change. [October fix](https://github.com/Knowledge-Graph-Hub/kg-microbe/pull/1401) · [Canonical archive inventory](https://github.com/Knowledge-Graph-Hub/kg-microbe/blob/caa1bdbe5824443873df54ad03d25977041257fa/docs/OPEN_ISSUES_RELEASE_TRIAGE_20261026.md) · [Public release index](https://github.com/Knowledge-Graph-Hub/kg-microbe/releases) · [November BactoTraits verification](https://github.com/CultureBotAI/EdgeMech/issues/143)

| October artifact or private readback | SHA-256 |
| --- | --- |
| Canonical archive | `3d529dd0024843f9278ecfbfc8703413061ef9c4c7474805ecec03aa8cfdfd4c` |
| Embedded manifest | `20f6113edd39e29ff99787d545686411b74e3be7c9e167ea5f4b4d73249850c1` |
| Retained BacDive finalization receipt | `e41f0d932c1d946df26df7e4cebe287ba615220cf99b24a39b1bf276ceab8460` |
| One strain | `e5b9a406d3a99fe946dc52fe2184dec9453b3cd2b682af911023ae4a7cd3e751` |
| Strain and both deposits | `35c73f0dd0ac39fae30f9bc8685a3a294af4f52fce241a4a7e5570635e83858a` |

Run the following from the EdgeMech checkout on the audit Mac. Select a private output directory and use fresh filenames. The remote Python process streams the pinned archive and producer in place, returning only the selected identifiers, labels, links and checksums. Verify the first saved digest against the table before invoking the same command with `--phase full` and a new output filename.

```sh
private_dir="$HOME/agent-work/EdgeMech/doi-and-scope-20261209/taxonomy-cache-review"
umask 077
set -C
ssh -o BatchMode=yes marcins-MacBook-Pro-3.local \
  'nice -n 10 /usr/bin/python3 -I -B - --phase canary --repo /Users/marcin/Documents/VIMSS/ontology/KG-Hub/KG-Microbe/kg-microbe' \
  < scripts/adhoc/read_october18_taxonomic_parent_artifact_20261209.py > "$private_dir/oct18-canary.json"
shasum -a 256 "$private_dir/oct18-canary.json"
```

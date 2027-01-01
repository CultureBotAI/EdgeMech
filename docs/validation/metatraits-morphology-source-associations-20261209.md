# Retained NCBI morphology summaries for the September release

The 10,601 released generic cell-shape occurrences correspond to 10,601 distinct subjects. All have one finalized MetaTraits edge with the same subject, predicate, relation, object, source and literal percentage. The retained NCBI species file supplies a positive categorical distribution with no Boolean key for 10,483 occurrences. These observations identify candidates for individual review. [Released denominator](https://github.com/CultureBotAI/EdgeMech/pull/337)

| Exclusive disposition | Occurrences |
| --- | ---: |
| Unique released label and one matching positive categorical distribution | 1,313 |
| Positive categorical distribution associated through the producer's species identity | 9,170 |
| Ambiguous target identity | 115 |
| Missing species record after identity resolution | 3 |
| Ambiguous or missing morphology summary, Boolean key, or other summary after identity resolution | 0 |

Exact label matching compares the released UTF-8 display name to the decoded JSON string with no case, spacing, synonym or Unicode normalization. A positive distribution requires a single discrete cell-shape summary with a positive observation count, nonempty category labels, finite percentages in 0–100 and at least one positive percentage. Any Boolean key, including a zero-valued key, has a separate disposition. These criteria describe the retained field structure and values.

Graph-wide, 1,318 labels are unique and 9,283 occur on an additional identifier in a different namespace. Both matching routes check competing finalized producer identifiers and exact NCBI name assignments, including synonyms outside the release. A second NCBI species or an unknown competing rank withholds the association. The cross-namespace route additionally requires the finalized producer's unique edge and node identity and the released subject's exact scientific name and species rank in the producer's pinned taxdump. This resolves 9,170 of the 9,283 cross-namespace collisions. Two graph-unique spellings also remain ambiguous after the authority check.

All 10,483 positive associations retain the same identifier and label in the finalized producer node table and have species rank in its pinned taxdump. For 10,482, the taxdump also supplies the exact scientific name at that identifier. One graph-unique association has a different scientific name in the taxdump.

Among the 10,601 released subjects, 10,551 have one exact label match in the 54,654-record NCBI species file. Fifty have no species-file match, including 47 of the 115 ambiguous identities. Of the fifty, 48 have a unique match in the 4,906-record genus file and two lack a genus match. None matches a record in the 1,022-record family file. All three files contain JSON Lines despite their gzip suffix. The helper reads the actual bytes. The producer snapshot at the release's recorded base revision selects species-level inputs. The release records a dirty checkout. [Historical producer input selection](https://github.com/Knowledge-Graph-Hub/kg-microbe/blob/1408e7099d039026d7611c240938d8e177753406/kg_microbe/transform_utils/metatraits/metatraits.py#L69-L73)

The comparison binds the three named NCBI summary digests. A subsequently added download, including a species file under the alternate producer naming convention, has its own input identity. The finalizer pins its taxdump and finalized output members. Its input list contains no phenotype-summary file digest. The retained summary records have taxon names and no explicit taxon ID in the three tested fields. An association records a comparison against retained bytes. Establishing which raw version generated the released output requires independent acquisition or run provenance. Scientific review credit is zero.

## Replaying one case

Run the helper with `--kg`, `--scope`, `--output` and `--ordinal N` to select an eligible member of this cohort. It writes a private, hash-checked locator with release and producer row numbers and digests. For a unique source match it includes the raw JSONL line, line digest and zero-based morphology-summary index. The output omits names and phenotype values. The same entry point accepts `--full` for counts and an ordered digest of all occurrence locators. [Helper](../../scripts/adhoc/audit_metatraits_shape_summaries_20261209.py)

The pilot revisited release ordinal 649,340. Its written locator retains the graph-wide collision and the species-specific association. It was reopened before the full run. The pilot receipt SHA-256 is `45adbba2fa871d330e712ae34da7d2dfef9c81a0d4be76ed41813863d18345f0`. The full aggregate SHA-256 is `c6a4bfcc053d0f3906bf8eaaa88974f97537365dea70e756214dff490df54b6c`. [Full counts and source digests](metatraits-morphology-source-associations-20261209.json)

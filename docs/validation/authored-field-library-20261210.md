# Paper availability for citations on a released observation

Of the 191 authored September occurrences, **140 have a verified raw observation-to-reference path** in the inputs listed below. Those paths yield 33 distinct acquisition DOIs across 105 originals. At the 15:38 UTC M1 catalog snapshot, 25 of those DOIs had verified article-body bytes. Thirty-five more originals have a bound field reference with no acquisition DOI on the checked item. The remaining 51 have no positively bound field in these inventories. Their field evidence is unknown. [Authored occurrence index](https://github.com/CultureBotAI/EdgeMech/pull/723) · [Snapshot of record-wide holdings](https://github.com/CultureBotAI/EdgeMech/pull/726)

| Strongest M1 representation | Distinct field-linked DOIs | Originals with this strongest field-linked DOI |
| --- | ---: | ---: |
| PDF | 23 | 79 |
| Other article body (JATS) | 2 | 19 |
| Abstract | 5 | 5 |
| Bibliographic metadata only | 1 | 1 |
| No object found by the snapshot lookup | 2 | 1 |
| **Total with at least one acquisition DOI** | **33** | **105** |

The private result lists each DOI and its strongest representation in `summary.field_keys`. It preserves the original, observation pointer, raw citation item, literal DOI and acquisition identity for every contributing path. In one field the previously reviewed acquisition DOI differs from the raw literal. Both are retained. Among 154 verified field/reference pairs, 106 carry an acquisition DOI. One original contributes two different paper keys. Holding a publication establishes availability. Its scientific relevance and the assessor's reading extent require separate evidence.

For 138 originals the field belongs to a raw record identified through the existing direct reports. The two additional BactoTraits originals have distinct native observation columns on one strain row. Its native BacDive ID identifies a record with matching fields and a shared parent reference. The September producer's rows contain no paper identifier. The library snapshot verified the shared PDF through a third original using that exact BacDive record and citation item. Each of the two extra rows records both its own identity and the earlier stock citation anchor. [Producer citation roles](https://github.com/CultureBotAI/EdgeMech/pull/728)

| Field family with positive ownership evidence | Originals |
| --- | ---: |
| Signed Gram stain | 54 |
| Cell shape | 38 |
| Culture collection deposit | 24 |
| Historical mapping from a signed API ZYM well | 19 |
| Explicit signed enzyme entry | 3 |
| Metabolite utilization | 3 |
| Other assay well | 1 |
| Motility | 1 |

The three explicit enzyme cases also have a historical panel route. The signed-well attribution uses the opposite-sign controls and the native replay that reproduced 19,236 September row digests. It identifies the contributing historical well. An EC/GO mapping can still be biochemically disputed. The valine assay entry similarly supplies a measured well and parent citation. It does not independently establish an EC assignment. Collection matches require a unique accession on the released endpoint and an opposite-endpoint match to the same raw strain record. Ambiguous accession matches, record-wide bibliographies, and studies of related species do not contribute field-level paper credit. [Morphology](https://github.com/CultureBotAI/EdgeMech/pull/717) · [Gram and utilization additions](https://github.com/CultureBotAI/EdgeMech/pull/719) · [Collection accessions](https://github.com/CultureBotAI/EdgeMech/pull/712) · [Historical signed-well replay](https://github.com/CultureBotAI/EdgeMech/pull/577) · [Separate enzyme entries](https://github.com/CultureBotAI/EdgeMech/pull/582)

For the five abstract-only originals, the private artifact identifies the papers and their exact owning fields. The dated snapshot supports follow-up when the full article could clarify whether the description applies to the named isolate.

## Reproduction

The reader verifies the frozen input hashes, including the complete historical BacDive raw array. It resolves each selected observation and parent reference on the raw record and requires any field DOI to match the raw citation pointer, role and acquisition identity in the reviewed library report. For a BactoTraits lookup it separately checks the historical producer and the stock citation's original. Distinct records and DOI-free references remain visible. The output is private and has zero assessment credit.

```sh
reader=scripts/adhoc/authored_field_library_20261210.py
python "$reader" --root "$EVIDENCE" --raw "$BACDIVE_RAW" --ordinal 3278882 --out "$OUT/pilot.json"
python "$reader" --root "$EVIDENCE" --raw "$BACDIVE_RAW" --ordinal 160219 --out "$OUT/native-pilot.json"
python "$reader" --root "$EVIDENCE" --raw "$BACDIVE_RAW" --pilot "$OUT/pilot.json" --native-pilot "$OUT/native-pilot.json" --out "$OUT/full.json"
```

The cell-shape pilot reopened three observation owners. Two name different papers with no matching stock object. The third is a DOI-free catalogue item. The separate BactoTraits pilot checked one native field and its link to an existing stock object. The full reader reopens both accepted pilots and compares each complete case row to the batch. Their SHA-256 values are `c3266e87cdf773578807b5ef94d404f285ef0c4f9c4a2f49eceb6103ce877b85` and `b68e9e608d609d5798d040c36e7f506bd1ecd2fa7544bfe79a35826a4187f163`.

The full private result is 92,503 bytes, SHA-256 `370ac93655b73728f822c27c28897777a7dfc4973e656c68e39b8eb2282b3c75`.

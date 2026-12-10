# Paper availability for citations on a released observation

Of the 191 authored September occurrences, **138 have a verified raw observation-to-reference path** in the inputs listed below. Those paths yield 33 distinct acquisition DOIs across 103 originals. At the 15:38 UTC M1 catalog snapshot, 25 of those DOIs had verified article-body bytes. Thirty-five more originals have a bound field reference with no acquisition DOI on the checked item. The remaining 53 have no positively bound field in these inventories. Their field evidence is unknown. [Authored occurrence index](https://github.com/CultureBotAI/EdgeMech/pull/723) · [Snapshot of record-wide holdings](https://github.com/CultureBotAI/EdgeMech/pull/726)

| Strongest M1 representation | Distinct field-linked DOIs | Originals with this strongest field-linked DOI |
| --- | ---: | ---: |
| PDF | 23 | 77 |
| Other article body (JATS) | 2 | 19 |
| Abstract | 5 | 5 |
| Bibliographic metadata only | 1 | 1 |
| No object found by the snapshot lookup | 2 | 1 |
| **Total with at least one acquisition DOI** | **33** | **103** |

The private result lists each DOI and its strongest representation in `summary.field_keys`. It preserves the original, observation pointer, raw citation item, literal DOI and acquisition identity for every contributing path. In one field the previously reviewed acquisition DOI differs from the raw literal. Both are retained. Among 152 verified field/reference pairs, 104 carry an acquisition DOI. One original contributes two different paper keys. Holding a publication establishes availability. Its scientific relevance and the assessor's reading extent require separate evidence.

| Field family with positive ownership evidence | Originals |
| --- | ---: |
| Signed Gram stain | 53 |
| Cell shape | 37 |
| Culture collection deposit | 24 |
| Historical mapping from a signed API ZYM well | 19 |
| Explicit signed enzyme entry | 3 |
| Metabolite utilization | 3 |
| Other assay well | 1 |
| Motility | 1 |

The three explicit enzyme cases also have a historical panel route. The signed-well attribution uses the opposite-sign controls and the native replay that reproduced 19,236 September row digests. It identifies the contributing historical well. An EC/GO mapping can still be biochemically disputed. The valine assay entry similarly supplies a measured well and parent citation. It does not independently establish an EC assignment. Collection matches require a unique accession on the released endpoint and an opposite-endpoint match to the same raw strain record. Ambiguous accession matches, record-wide bibliographies, and studies of related species do not contribute field-level paper credit. [Morphology](https://github.com/CultureBotAI/EdgeMech/pull/717) · [Gram and utilization additions](https://github.com/CultureBotAI/EdgeMech/pull/719) · [Collection accessions](https://github.com/CultureBotAI/EdgeMech/pull/712) · [Historical signed-well replay](https://github.com/CultureBotAI/EdgeMech/pull/577) · [Separate enzyme entries](https://github.com/CultureBotAI/EdgeMech/pull/582)

One source follow-up is original 5,991,599. Its raw morphology observation cites the primary description of *Lactococcus kimchii* from kimchi, DOI 10.1099/ijsem.0.003782, PMID 31651376. The snapshot verifies abstract text. A body read could check the scope of the morphology description for the named strain. The comparison triggers no acquisition or reviewer assignment. [Primary publication](https://doi.org/10.1099/ijsem.0.003782)

## Reproduction

The reader verifies the frozen input hashes, including the complete historical BacDive raw array. It resolves each selected observation and parent reference on the raw record and requires any field DOI to match the exact occurrence, raw citation pointer, role and acquisition identity in the reviewed library report. Distinct records and DOI-free references remain visible. The output is private and has zero assessment credit.

```sh
reader=scripts/adhoc/authored_field_library_20261210.py
python "$reader" --root "$EVIDENCE" --raw "$BACDIVE_RAW" --ordinal 3278882 --out "$OUT/pilot.json"
python "$reader" --root "$EVIDENCE" --raw "$BACDIVE_RAW" --pilot "$OUT/pilot.json" --out "$OUT/full.json"
```

The genuine pilot reopened three observation owners on one cell-shape original. Two name different papers with no matching stock object; the third is a DOI-free catalogue item. An unrelated LPSN database body linked elsewhere on the same strain record remains outside all three field paths. The 2,330-byte pilot SHA-256 is `0b581794e21e8b5c369544336287022271ac47322462dc8d8a63b791b52684d3`. The 91,273-byte full result SHA-256 is `4839bedd75e62564c3b3fd61e53ef268050efe3b91cbc71619f5804eb33af2c8`. The full reader reopens the accepted pilot and compares its complete case row to the full result.

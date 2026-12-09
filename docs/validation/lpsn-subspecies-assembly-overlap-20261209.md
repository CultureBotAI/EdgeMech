# September assembly crosswalks with an unmarked LPSN subspecies name

Of 910 GSS subspecies whose September display name omitted `subsp.`, **328 are subjects of 329 of the 15,584 eligible MicrobeDecoder taxon-to-assembly occurrences**. One subspecies occurs on two distinct assembly crosswalks. The other 327 occur once each. The remaining 582 subspecies fall outside this assembly cohort. These counts cover this producer, relation, release and pair of endpoint namespaces. [Upstream name correction and 910-name audit](https://github.com/Knowledge-Graph-Hub/kg-microbe/pull/2098) · [Original assembly cohort](https://github.com/CultureBotAI/EdgeMech/pull/435)

The join uses each native GSS record number as an exact `lpsn:` subject ID. The upstream audit verified the marked name against the two native epithets and genus, and the unmarked name against both September node tables. Each matched September taxon node carries the category `biolink:OrganismTaxon`, and each assembly node carries `biolink:Genome`. The candidate changes the displayed taxon name. The retained October edge has the reverse direction and `biolink:in_taxon` with the same native record pointer. The October node names and the biological membership of each assembly remain unevaluated by this comparison. Scientific, calibration and production credit are all zero.

## Reproduce and look up an occurrence

Use the archived `lpsn_gss.csv`, the `full-cardinality.gz` and `nodes-full.gz` projections from #435, and the corrected #2098 full audit from commit `4323f49062ad2851cc8e308668f3680f91e5264e`. The reader authenticates all four files. The label audit SHA-256 is `e97802041dc8d437f59df0c2cc4b6bd3a92cdb8ccd9c89c109aa15fc120fb00b`. The original edge and node rows and candidate labels remain in a private JSON file.

```sh
umask 077
python scripts/adhoc/join_lpsn_subspecies_assembly_occurrences_20261209.py \
  --gss "$GSS" --relations "$RELATIONS" --nodes "$NODES" --label-audit "$LABEL_AUDIT" \
  --phase canary --out "$PRIVATE/canary-bound.json"
jq '.results[] | {original, source_label, september_subject_node, october_relation_row}' "$PRIVATE/canary-bound.json"
```

The canary bound GSS record 37844, September node ordinal 2,777,811, September edge ordinal 16,880,055, and October edge ordinal 16,767,933. Repeat the same command with `--phase full --out "$PRIVATE/full.json"`. The persisted canary SHA-256 is `9934b2b1ef2e38e3d9729d8b74a40cf73dd13a6c62f47a26e5e7980dc8dbd0d5`. The full SHA-256 is `45019cd03a840f39397d87125b3a9379cadefc1aab824a5e7dbda46f1824940a`.

```sh
jq --argjson ordinal 16880055 '.results[] | select(.original.ordinal == $ordinal)' "$PRIVATE/full.json"
jq --arg curie lpsn:37844 '.results[] | select(.original.subject == $curie)' "$PRIVATE/full.json"
```

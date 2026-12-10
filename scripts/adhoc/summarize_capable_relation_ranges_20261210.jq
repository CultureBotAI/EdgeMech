# December 10, 2026. Publish source/predicate outcome totals from the frozen
# RO:0002215 release aggregate. Output one TSV row per observed pair.
def count_for($outcome): map(select(.range == $outcome) | .count) | add // 0;
(["primary_knowledge_source","predicate","eligible_occurrences","occurrent","outside_occurrent","unresolved"] | @tsv),
(.groups | group_by([.source,.native_predicate])[] |
 [first.source, first.native_predicate, (map(.count) | add),
  count_for("pass"), count_for("fail"), count_for("unknown")] | @tsv)

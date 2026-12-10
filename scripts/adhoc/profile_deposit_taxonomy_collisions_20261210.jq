# Summarize shared identifiers and native selection evidence from either pinned taxonomy report.
# Run once against the one-case gzip, then on the full gzip. Aggregate metadata only, 2026-12-10.
.rows as $rows |
def source_state:
    (.target | ltrimstr("NCBITaxon:")) as $target |
    [.owners[].selected_numeric_target] as $ids |
    if ($ids | length) == 0 then "no_owner"
    elif all($ids[]; . == $target) then "all_selected_released"
    elif any($ids[]; . == $target) then "some_selected_released"
    elif all($ids[]; . == null) then "no_selected_id"
    else "none_selected_released" end;
{
  selected: ($rows | length),
  contested_source_states: (
    [$rows[] | select(.contested_claim != null) | source_state]
    | group_by(.) | map({key: .[0], value: length}) | from_entries
  ),
  no_selected_id: (
    [$rows[] | select(source_state == "no_selected_id")] |
    {rows: length, exact_name_on_any_owner: map(select(any(.owners[]; (.matching_names | length) > 0))) | length,
     unique_name_field_doi: map(select((.strict_name_doi | length) > 0)) | length}
  ),
  reused_names: (
    [$rows[] | select(.source == "infores:bacdive" and (.node_witnesses | length) == 1)
     | [.node_witnesses[0].name,.target]] |
    group_by(.[0]) | map(select((map(.[1]) | unique | length) > 1)) |
    {distinct_shared_node_names: length, originals: (map(length) | add // 0)}
  )
}

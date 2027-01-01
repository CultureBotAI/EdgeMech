# Project native citation positions from one frozen array for the SQLite lookup.
# Inputs: JSON on stdin, named projection and pilot/full mode. Output: TSV.
# EdgeMech #1492, 2026-12-12.
def entries($slot):
  if $mode == "full" then to_entries[]
  elif $slot == null then empty
  elif .[$slot].ordinal == 160219 then {key:$slot, value:.[$slot]}
  else error("Unexpected physical original at the pinned pilot pointer")
  end;

if $projection == "variable" then
  .rows | entries(null).value as $r | ($r.doi_possible + [null])[] as $doi |
  [$r.ordinal,$r.occurrence_id,$r.row_sha256,$doi,($r.doi_common | index($doi)!=null)]
elif $projection == "variable-address" then
  .rows | entries(null) | [.value.ordinal,.key]
elif $projection == "compact-links" then
  .field_links | entries(567) | .key as $i | .value |
  [.ordinal,.doi,$i,.reference_id,.reference_pointer,.source_field_pointer_sha256]
elif $projection == "compact-originals" then
  .field_originals | entries(561) | .key as $i | .value |
  [.ordinal,.occurrence_id,.row_sha256,$i]
elif $projection == "native-fields" then
  .rows | entries(11342) | .key as $i | .value as $r | select(($r.field_typed_keys|length)>0) |
  # Include matching fields whose numbered item has zero DOI keys.
  ($r.field_references | map(.field) | unique | length) as $n |
  $r.field_typed_keys[] as $doi |
  ([$r.field_references[] | select(.typed_keys|index($doi)) | .field] | unique | length) as $hit |
  [$r.ordinal,$r.occurrence_id,$r.row_sha256,$doi,$i,$n,$hit]
else error("Unknown source projection")
end | @tsv

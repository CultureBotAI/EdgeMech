# Trace DOI agreement across the numbered references on each matching source field.
# Input: the pinned BacDive oxygen reader's JSON. Output: per-occurrence and
# per-DOI counts. EdgeMech September review coverage, PR 1717, 2026-12-13.

def keys_on_fields:
  [.raw_records[].positions[].references[].numbered_items[].typed_dois[]] | unique;

def every_field_cites($doi):
  (.raw_records | length > 0) and all(.raw_records[];
    (.positions | length > 0) and all(.positions[];
      (.references | length > 0) and all(.references[];
        .native_ref != null and (.numbered_items | length > 0) and
        all(.numbered_items[]; .typed_dois == [$doi]))));

def classify($keys):
  if $keys == [] then "no_typed_doi"
  elif ($keys | length) > 1 then "multiple_dois"
  elif every_field_cites($keys[0]) then "same_doi_on_all_references"
  else "doi_on_some_references" end;

def summarize_occurrence:
  keys_on_fields as $keys |
  if $keys != .candidate_dois then error("candidate DOI list differs at ordinal \(.ordinal)")
  else . end |
  {ordinal, row_sha256, route, status: classify($keys), candidate_dois: $keys};

def counts:
  group_by(.status) | map({key: .[0].status, value: length}) | from_entries;

.rows | map(summarize_occurrence) as $rows |
{
  occurrences: ($rows | length),
  status_counts: ($rows | counts),
  by_route: ($rows | group_by(.route) | map({route: .[0].route, status_counts: counts})),
  by_doi: ([$rows[] | .status as $status | .candidate_dois[] | {doi: ., status: $status}]
    | group_by(.doi) | map({doi: .[0].doi, occurrences: length, status_counts: counts})),
  rows: $rows
}

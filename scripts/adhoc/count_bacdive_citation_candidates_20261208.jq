# EdgeMech BacDive citation plan, 2026-12-08. Read-only count of where citation work can start.
# Inputs (jq -n --slurpfile): manifest, first, fresh (one JSONL row per occurrence).
# Output: counts within the frozen sample, excluding the two historical 50-case cohorts.
def occurrence_ids: map(.occurrence_id);
def distinct_ids: (occurrence_ids | unique | length) == length;
def has_strain_id: any(.subject, .object; test("^kgmicrobe\\.strain:bacdive_[0-9]+$"));

($first + $fresh) as $reviewed
| if ($manifest | distinct_ids) and ($reviewed | distinct_ids)
     and (($reviewed | occurrence_ids) - ($manifest | occurrence_ids) | length) == 0
  then . else error("duplicate IDs or reviewed occurrence outside the manifest") end
| INDEX($reviewed[]; .occurrence_id) as $seen
| ($manifest | map(select($seen[.occurrence_id] == null))) as $remaining
| ($remaining | map(select(.origin_transform == "bacdive/edges.tsv"))) as $bacdive
| ($bacdive | map(select(has_strain_id))) as $direct
| {manifest: ($manifest | length), reviewed_in_two_cohorts: ($reviewed | length),
   remaining: ($remaining | length), remaining_bacdive_origin: ($bacdive | length),
   explicit_bacdive_endpoint: ($direct | length),
   explicit_endpoint_close_match: ($direct | map(select(.predicate == "biolink:close_match")) | length),
   without_explicit_bacdive_endpoint: (($bacdive | length) - ($direct | length))}

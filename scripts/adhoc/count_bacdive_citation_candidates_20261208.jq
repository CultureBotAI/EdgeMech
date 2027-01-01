# EdgeMech BacDive citation plan, 2026-12-08 (#295, #297). Count where citation work can start.
# Check the companion SHA-256 file first to bind this query to the three frozen inputs.
# Inputs (jq -n --slurpfile): manifest, first, fresh (one JSONL row per occurrence).
# Output: counts within the frozen sample, excluding the two historical 50-case cohorts.
def occurrence_ids: map(.occurrence_id);
def valid_ids:
  all(.[]; .occurrence_id | if type == "string" then test("^urn:kg-microbe:occurrence:v1:[0-9a-f]{64}$") else false end)
  and (occurrence_ids | unique | length) == length;
def has_strain_id: any(.subject, .object; test("^kgmicrobe\\.strain:bacdive_[0-9]+$"));

($first + $fresh) as $reviewed
| if ($manifest | length) == 10000 and ($first | length) == 50 and ($fresh | length) == 50
     and ($manifest | valid_ids) and ($reviewed | valid_ids)
     and (($reviewed | occurrence_ids) - ($manifest | occurrence_ids) | length) == 0
  then . else error("unexpected cohort size, invalid or duplicate ID, or occurrence outside manifest") end
| INDEX($reviewed[]; .occurrence_id) as $seen
| ($manifest | map(select($seen[.occurrence_id] == null))) as $remaining
| ($remaining | map(select(.origin_transform == "bacdive/edges.tsv"))) as $bacdive
| ($bacdive | map(select(has_strain_id))) as $direct
| {manifest: ($manifest | length), reviewed_in_two_cohorts: ($reviewed | length),
   remaining: ($remaining | length), remaining_bacdive_origin: ($bacdive | length),
   explicit_bacdive_endpoint: ($direct | length),
   explicit_endpoint_close_match: ($direct | map(select(.predicate == "biolink:close_match")) | length),
   without_explicit_bacdive_endpoint: (($bacdive | length) - ($direct | length))}

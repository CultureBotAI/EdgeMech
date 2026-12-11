# Summarize release-to-field citation matches for #321, 2026-12-11.
# Input: the verified --by-doi JSON and --rawfile cohort containing one literal DOI per line.
# Output: matched and missing key counts and occurrence counts by field disposition.
.dispositions_by_released_doi as $by_doi
| ($cohort | split("\n") | map(rtrimstr("\r") | select(length > 0))) as $requested
| if ($by_doi | type) != "object" then error("Expected a --by-doi report")
  elif ($requested | length) == 0 or ($requested | unique | length) != ($requested | length)
  then error("Expected a nonempty list of distinct DOI keys")
  else . end
| ($requested | map(select(. as $doi | $by_doi | has($doi) | not))) as $missing
| (reduce ($requested[] as $doi | ($by_doi[$doi] // {}) | to_entries[]) as $entry
    ({}; .[$entry.key] += $entry.value)) as $totals
| {
    requested_dois: ($requested | length),
    matched_dois: (($requested - $missing) | length),
    missing_dois: $missing,
    release_originals: ([$totals[]] | add // 0),
    dispositions: $totals
}

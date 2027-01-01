# Weight each DOI by its original–DOI pair count for #321, 2026-12-11.
# jq -s -f this-file concordance.json m1-full.json m5-full.json
# Input concordance may be one original or the complete September release.
def availability:
  [.[] | .objects[] | select(.state == "verified_local_bytes") |
   . as $record | .matching_dois[] | {doi: ., body: ($record.kind == "pdf" or $record.kind == "fulltext")}]
  | group_by(.doi) | map({key: .[0].doi, value: (if any(.body) then "body" else "other_bytes" end)})
  | from_entries;

def count_access($works; $hosts):
  ($hosts | availability) as $held
  | [$works | to_entries[] |
     {access: ($held[.key] // "no_verified_bytes"), pairs: (.value | add)}]
  | group_by(.access) | map({key: .[0].access, value: {doi_keys: length, original_doi_pairs: (map(.pairs) | add)}})
  | from_entries;

.[0] as $release | .[1:] as $hosts
| if ($hosts | map(.host) | sort) != ["m1", "m5"]
     or any($hosts[]; .roster_sha256 != "82fadd10ca92289a5253388bc1f272c553f79f285f2bef344f79115d513237f0"
                      or .selected_roster_keys != 84671 or .only_doi != null)
  then error("Expected two distinct full-host audits against the frozen roster") else . end
| {physical_control: $release.physical_control.ordinal, pilot: $release.pilot,
   source_times: ($hosts | map({host, finished})),
   union: count_access($release.by_doi; $hosts),
   per_host: ($hosts | map({key: .host, value: count_access($release.by_doi; [.])}) | from_entries)}

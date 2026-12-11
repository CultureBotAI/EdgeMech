# Independent raw keyword audit for the September variable-Gram sources and #889, 2026-12-11.
# Use jq --stream -cn --slurpfile ids raw-indices.json -f this-file bacdive_strains.json.
# ids is the raw_index projection of the verified private original/record lookup.
def direct_token: ascii_downcase | gsub("[ -]"; "_");
def context_token: gsub("^\\s+|\\s+$"; "");

($ids[0] | map({key: tostring, value: true}) | from_entries) as $selected
| if ($selected|length) != ($ids[0]|length) then error("Repeated raw index") else . end
| reduce (inputs
          | select(length == 2)
          | .[0] as $path
          | select($path[1] == "General" and $path[2] == "keywords" and $selected[($path[0]|tostring)]))
    as $entry
    ({};
      ($entry[0][0]|tostring) as $index
      | .[$index].values += 1
      | if ($entry[1]|type) == "string" then
          .[$index].strings += 1
          | if ($entry[0]|length) == 4 and ($entry[1]|direct_token) == "variable"
            then .[$index].direct += 1 else . end
          | if ($entry[1]|context_token) == "variable" then .[$index].context += 1 else . end
        else . end)
| {records_with_general_keywords: length,
   literal_string_values: ([.[]|.strings//0]|add//0),
   direct_list_hits: ([.[]|.direct//0]|add//0),
   shared_path_hits: ([.[]|.context//0]|add//0)}

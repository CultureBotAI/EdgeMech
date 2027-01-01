# Extract one uniquely referenced metabolite-utilization entry from a frozen BacDive
# JSON array for EdgeMech source review, 2026-12-11. Use jq -ne --stream -f.
# Numeric inputs: record_index, bacdive_id, entry_index, reference_id and chebi_id.
# Output: the native entry, its numbered reference, and both original JSON pointers.
# Verify the archive digest separately. Reading stops after the selected record.
def index_arg:
  type == "number" and . >= 0 and floor == .;

# A zero-length path represents an empty root or scalar. The closing event
# for a nonempty root array contains just the path to its last element.
def first_array_events:
  label $done | inputs
  | if (.[0] | length) == 0 or (length == 1 and (.[0] | length) == 1) then break $done
    elif (.[0][0] | type) != "number" then error("Expected a root array")
    else . end;

if ([$record_index, $entry_index, $bacdive_id, $reference_id, $chebi_id] | all(index_arg) | not) then
  error("Expected nonnegative integer positions and identifiers")
else . end
| (first(fromstream(1 | truncate_stream(first_array_events | select(.[0][0] == $record_index))))
   // error("Record position absent")) as $record
| if $record.General["BacDive-ID"] != $bacdive_id then
    error("BacDive record identity differs")
  else . end
| $record["Physiology and metabolism"]["metabolite utilization"] as $entries
| if ($entries | type) != "array" then error("Expected an entry array") else . end
| $entries[$entry_index] as $entry
| if (($entry | type) != "object" or $entry["@ref"] != $reference_id
      or $entry["Chebi-ID"] != $chebi_id) then
    error("Selected entry does not match the supplied reference and chemical")
  else . end
| if ($record.Reference | type) != "array" then error("Expected a reference array") else . end
| [$record.Reference | to_entries[] | select(.value["@id"] == $reference_id)] as $matches
| if ($matches | length) != 1 then error("Expected one matching numbered reference") else . end
| {
    bacdive_id: $bacdive_id,
    record_index: $record_index,
    entry_pointer: "/\($record_index)/Physiology and metabolism/metabolite utilization/\($entry_index)",
    entry: $entry,
    reference_pointer: "/\($record_index)/Reference/\($matches[0].key)",
    reference: $matches[0].value
  }

# 2026-12-11, LPSN citation inventory follow-up. Input: verified accession crosswalk.
# jq -c --arg accession VALUE -f this-file; use an empty VALUE for all repeated accessions.
# Output: one group table and two partitions, restricted to record-level DOI metadata.
def doi:
  if . == null then null
  elif type == "string" then
    (gsub("^\\s+|\\s+$"; "") | ascii_downcase)
    | if . == "" then null
      elif test("^10\\.[0-9]{4,9}/\\S+$") then .
      else error("unexpected DOI literal") end
  else error("unexpected DOI value type") end;

def comparison:
  length as $n | map(select(. != null)) as $present
  | ($present | unique | length) as $distinct
  | {distinct: $distinct, missing: ($n - ($present | length)),
     category: (if $distinct > 1 then "multiple"
                elif $distinct == 0 then "all_missing"
                elif ($present | length) < $n then "one_plus_missing"
                else "one_everywhere" end)};

def partition($role):
  group_by(.[$role].category)
  | map({key: .[0][$role].category, value: {
      groups: length, originals: (map(.rows | length) | add),
      groups_with_missing: (map(select(.[$role].missing > 0)) | length),
      missing_originals: (map(.[$role].missing) | add)}})
  | from_entries;

.records as $records
| [.rows[] | select($accession == "" or .accession == $accession)]
| group_by(.accession)
| map(select(length > 1) | sort_by(.ordinal) | .[0].accession as $acc
    | map(. as $row | $records[.source_id] as $record
        | if ($row.source_status == "unique_field" and $row.release_publications == ""
              and ($row.source_fields | length) == 1
              and $row.source_fields[0].item_citation_extent == "no_citation_field"
              and $record.extent == "verified")
          then {ordinal, source_id, publication_doi: ($record.taxon_record_fields.publication_doi | doi),
                list_doi: ($record.taxon_record_fields.ijsem_list_doi | doi)}
          else error("source crosswalk extent differs") end) as $rows
    | {accession: $acc, rows: $rows,
       article: ($rows | map(.publication_doi) | comparison),
       list: ($rows | map(.list_doi) | comparison)})
| if $accession != "" and length != 1 then error("expected one repeated accession") else . end
| {n_groups: length, n_originals: (map(.rows | length) | add // 0),
   article_partition: partition("article"), list_partition: partition("list"), groups: .}

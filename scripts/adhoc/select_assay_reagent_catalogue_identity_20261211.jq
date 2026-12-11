# 2026-12-11, assay catalogue provenance. Read one pinned JSON catalogue.
# Inputs: --arg subject and --arg reagent from one release row. Output: one item and its pointer.
[
  .api_kits | to_entries[] | . as $kit
  | $kit.value.wells | to_entries[] | . as $well
  | select(($well.value.type | first) == "chemical")
  | ("kgmicrobe.assay:" + $kit.value.kit_name + "_" + $well.value.name | gsub(" "; "_")) as $id
  | select($id == $subject)
  | $well.value.chebi_id | to_entries[]
  | select(.value == $reagent)
  | {
      source_file: "assay_kits_simple.json",
      source_pointer: ("/api_kits/\($kit.key)/wells/\($well.key)/chebi_id/\(.key)"),
      subject: $id, kit: $kit.value.kit_name, item: $well.value.name,
      catalogue_label: $well.value.label, type: $well.value.type[0],
      reagent: .value
    }
]
| if length == 1 then first else error("expected one matching catalogue position") end

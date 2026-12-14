# December 2026. Render the dated publication audit's dataset or physical table.
# Use jq -r --arg unit dataset (or original) -f this-file examined.json.
# Complex witness lists stay lossless JSON inside their tab-separated field.
def scalar: if type == "array" or type == "object" then tojson else . end;
def tsv($rows):
  ($rows[0] | keys_unsorted) as $columns
  | ($columns | @tsv),
    ($rows[] | [.[$columns[]] | scalar] | @tsv);

if $unit == "dataset" then tsv(.datasets)
elif $unit == "original" then tsv(.originals)
else error("unit must be dataset or original")
end

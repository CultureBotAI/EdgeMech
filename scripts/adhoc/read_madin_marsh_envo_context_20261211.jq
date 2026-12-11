# Read ENVO definitions and direct named parents for the Madin locality review.
# Input: one OBO Graphs JSON file. Output: a focused term comparison (jq -S -f).
# EdgeMech original 13906828, 2026-12-11.

def locality_term:
  . as $id
  | [
      "http://purl.obolibrary.org/obo/ENVO_00000035",
      "http://purl.obolibrary.org/obo/ENVO_00000044",
      "http://purl.obolibrary.org/obo/ENVO_00002268"
    ]
  | index($id) != null;

.graphs[]
| {
    version: .meta.version,
    nodes: [
      .nodes[]
      | select(.id | locality_term)
      | {
          id,
          label: .lbl,
          definition: .meta.definition.val,
          synonyms: [.meta.synonyms[]? | {scope: .pred, value: .val}]
        }
    ] | sort_by(.id),
    direct_parents: [
      .edges[]
      | select(.pred == "is_a" and (.sub | locality_term))
      | {child: .sub, parent: .obj}
    ] | sort_by(.child, .parent)
  }

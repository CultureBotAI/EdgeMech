# Extract one recorded owner-state mapping without recomputing it.
# Date: 2026-12-09. Issues: #228 (tracked helpers), #220, #267.
# Input: exactly one previously pinned native placement/SAVE completion JSON.
# Output: its complete recorded_poststate JSON value, with no wrapper or edits.
# Usage: jq -s -e -S -f extract_recorded_poststate_20261209.jq completion.json
# Caller owns exact source/input pins, bounded regular-file reads, independent
# completion acceptance, and exclusive private output creation. This filter does
# not authenticate a receipt, validate science, inspect targets, or grant actions.
# Historical inline extractions are retained separately and are not replayed.
# Parse/shape refusal emits no state. jq may create an empty redirected output;
# callers must preserve that failed attempt and never treat it as a valid state.

def nonempty_string: type == "string" and length > 0;
def require_shape($ok; $message):
  if $ok then . else error($message) end;

require_shape(type == "array"; "invoke jq with --slurp")
| require_shape(length == 1; "expected exactly one completion JSON value")
| .[0]
| require_shape(type == "object"; "completion must be an object")
| require_shape(
    .status == "ONE_SAVE_REGISTRATION_PLACED_NO_NATIVE_CALL"
    or .status == "ONE_NATIVE_SAVE_RETURN_PRESERVED_NOT_ADMITTED";
    "unsupported completion status")
| .recorded_poststate
| require_shape(type == "object"; "recorded_poststate must be an object")
| require_shape(
    (.root | nonempty_string) and (.head | nonempty_string)
    and (.tree | nonempty_string) and (.branch | nonempty_string)
    and (.files | type == "object") and (.canonical_files | type == "object")
    and (.index | type == "object") and (.installed_files | type == "object");
    "recorded_poststate lacks the complete owner-state mapping")

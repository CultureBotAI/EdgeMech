# Independently reconstruct the September article-text union for the #784 cohort.
# Inputs: --slurpfile cohort, index, readings, ledger. Output: counts per exclusive
# source depth, overlap checks and uncovered physical ordinals. 2026-12-10.

def ensure($test; $message): if $test then . else error($message) end;

# Increasing strength for the question "what text was accessible?". A linked
# published-text comparison does not certify that the article supports the claim.
def grade($p):
  if ($p.previous_text_kinds | any(. == "pdf" or . == "oa_fulltext")) then 4
  elif ($p.previous_text_kinds | index("abstract")) != null or $p.status == "verified_abstract" then 2
  else 0 end;
def read_grade:
  {"article_passages": 3, "publisher_abstract": 2, "indexed_abstract_excerpt": 1}[.];

($cohort[0] | map([.row_number,.occurrence_id,.row_sha256]) | sort) as $identity |
($ledger[0].rows | map([.ordinal,.occurrence_id,.row_sha256]) | sort) as $saved |
ensure($identity == $saved; "Physical release identities differ") |
ensure(($identity|length)==463 and ($identity|map(.[0])|unique|length)==463;
       "Unexpected release population or repeated ordinal") |
[$index[0].rows[] as $paper | $paper.occurrences_by_role | to_entries[] |
 select(.key != "historical_correction_notice") | .value[] |
 {ordinal: ., doi:$paper.doi, depth:grade($paper)}] as $prior |
[$readings[0][] as $paper | $paper.ordinals[] |
 {ordinal: ., doi:$paper.doi, depth:($paper.extent|read_grade)}] as $added |
ensure(all($added[]; .depth != null); "Unknown added text depth") |
ensure(([$added[]|[.ordinal,.doi]] - [$prior[]|[.ordinal,.doi]] | length)==0;
       "Unenrolled article reading") |
(($prior+$added) | group_by(.ordinal) |
 map({ordinal:.[0].ordinal,depth:(map(.depth)|max)})) as $best |
ensure(($best|length)==463; "Cohort citation join lost an ordinal") |
([$best[]|select(.depth == 0)|.ordinal]|sort) as $pending |
([$best[]|select(.depth > 0)|.ordinal]|sort) as $covered |
ensure($pending == ($ledger[0].originals_without_text|sort); "Uncovered identities differ") |
ensure($covered == ([$ledger[0].rows[]|select(.has_verified_text)|.ordinal]|sort);
       "Covered identities differ") |
ensure($ledger[0].originals_with_text == ($covered|length); "Saved coverage count differs") |
ensure($ledger[0].new_formal_credit == 0; "Unexpected formal assessment credit") |
{
  release_originals: ($identity|length),
  prior_with_text: ([$prior[]|select(.depth>0)|.ordinal]|unique|length),
  added_distinct_ordinals: ([$added[].ordinal]|unique|length),
  total_with_text: ($covered|length),
  strongest_evidence: ($best|group_by(.depth)|map({
    extent: (["no_text","indexed_abstract_excerpt","abstract","article_passages_read","previously_verified_body"][.[0].depth]),
    originals: length})),
  without_text: $pending,
  formal_assessments_added: 0
}

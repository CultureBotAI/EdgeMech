# Inventory the structured heading vocabulary of enrolled census indexes, 2026-12-10.
# Input is one operator Markdown index. Output is only closed field names and
# counts from headings immediately followed by a same-width separator.
BEGIN {
    FS = "[|]"
    names = "case ordinal releaseordinal original originalordinal individualfinal exactfinalreviewfilename independentfinal independentfinalsha finalreviewsha endsha sha sha256 assessment assessmentsha assessmentsha256 assessmentjsonsha256 authoredassessmentsha256 nativefinal nativefinalsha nativefinalsha256 nativefinalmdsha256 nativetaskcompleteutc nativeterminalutc completionartifactsha256 artifact artifactstatus sourceartifactnative process processstatus outer outerstatus caller outercaller sourceextent assessorreadingdepth"
    n = split(names, terms, " ")
    for (i = 1; i <= n; ++i) allowed[terms[i]] = 1
    vocabulary = "original ordinal assessor assessment author authored independent review reviewer filename path native final completion complete utc clock caller outer exit artifact process source disposition status sha256 sha digest sha256sum"
    word_count = split(vocabulary, words, " ")
}
function normalized(s) {
    s = tolower(s)
    gsub(/[^a-z0-9]/, "", s)
    return s
}
function field_class(s, full, text, j, summary) {
    full = normalized(s)
    if (full in allowed) return full
    text = tolower(s)
    gsub(/sha[-_ ]*256/, "sha256", text)
    gsub(/[^a-z0-9]+/, " ", text)
    text = " " text " "
    for (j = 1; j <= word_count; ++j) {
        if (index(text, " " words[j] " ")) summary = summary (summary == "" ? "" : "+") words[j]
    }
    return summary == "" ? "other" : "terms:" summary
}
{
    if (match($0, /^ {0,3}(`{3,}|~{3,})/)) {
        marker = substr($0, RSTART, RLENGTH)
        sub(/^ +/, "", marker)
        if (!fence) {
            fence = substr(marker, 1, 1)
            fence_width = length(marker)
        } else if (fence == substr(marker, 1, 1) && length(marker) >= fence_width &&
                   substr($0, RSTART + RLENGTH) ~ /^[[:space:]]*$/) {
            fence = ""
        }
        block = 3
        next
    }
    if (fence) next
    if ($0 ~ /^[[:space:]]*$/) {
        block = 0
        next
    }
    block++
    if (block > 2) next
    if ($0 !~ /^ {0,3}[|].*[|][[:space:]]*$/) {
        block = 3
        next
    }
    if (block == 1) {
        previous_line = $0
        previous_width = NF - 2
        next
    }
    if (block != 2) next
    width = NF - 2
    sep = (width > 0 && previous_width == width)
    for (i = 2; i < NF && sep; ++i) {
        if ($i !~ /^[[:space:]]*:?-{2,}:?[[:space:]]*$/) sep = 0
    }
    if (sep) {
        total++
        split(previous_line, headings, /[|]/)
        printf "table=%d columns=%d fields=", total, width
        for (i = 2; i < NF; ++i) {
            printf "%s%s", (i == 2 ? "" : ","), field_class(headings[i])
        }
        printf "\n"
    }
}
END { printf "tables=%d\n", total }

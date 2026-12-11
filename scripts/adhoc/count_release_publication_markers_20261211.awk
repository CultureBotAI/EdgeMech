# Count literal identifier markers on preselected release rows for the #885 residual audit.
# Input is a three-column projection of predicate, source and publications. Output contains
# aggregate counts and marker flags only. Run with LC_ALL=C. December 11, 2026.
BEGIN { FS = OFS = "\t" }
{
    if (NF != 3 || $2 != "infores:bacdive") {
        print "Unexpected release source or column count" > "/dev/stderr"
        failed = 1
        exit 1
    }
    publications = tolower($3)
    prefixed_doi = publications ~ /(^|\|)doi:[^|]+/
    prefixed_pmid = publications ~ /(^|\|)pmid:[0-9]+(\||$)/
    other_doi_spelling = publications ~ /(^|\|)(https?:\/\/(dx\.)?doi\.org\/|10\.[0-9][0-9][0-9][0-9][0-9]*\/)/
    group = $1 OFS prefixed_doi OFS prefixed_pmid OFS other_doi_spelling
    counts[group]++
}
END {
    if (!failed) {
        for (group in counts) print group, counts[group]
    }
}

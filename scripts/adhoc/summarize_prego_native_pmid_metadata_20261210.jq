# December 2026. Count the metadata and bibliographic cross-references in the
# frozen PREGO native PMID comparison. Input is its private decompressed JSON.
def counted($labels; k): [$labels[] | select(.[k])] | length;
[.articles | to_entries[] | .key as $pmid | .value as $a
   | [$a.observations[]] as $sources
   | {pmid:$pmid, returned:($sources|length>0),
      doi:any($sources[]; .doi != null and .doi != ""),
      pmcid:any($sources[]; .pmcid != null),
      literal:any($sources[]; .bacdive.literal_doi != null),
      substituted:any($sources[]; .bacdive.substituted_work_for_literals|length>0),
      historical_item:any($sources[]; .bacdive.native_pmid_in_historical_item),
      historical_match:any($sources[]; .bacdive.historical_same_pmid_doi_match),
      open_access:any($sources[]; .flags.isOpenAccess=="Y"),
      listed_pdf:any($sources[]; .flags.hasPDF=="Y")}]
  as $labels
| (INDEX($labels[]; .pmid)) as $by_id
| {pmids:($labels|length), originals:(.occurrences|length),
   native_pmid_mentions:([.occurrences[].selected_native_pmids[]]|length),
   originals_also_citing_previously_measured_pmids:
     ([.occurrences[]|select(.source_pmids!=.selected_native_pmids)]|length),
   retrieval_counts:.counts,
   counts_by_pmid: (reduce ["returned","doi","pmcid","literal","substituted","historical_item",
                           "historical_match","open_access","listed_pdf"][] as $k
                    ({};.[$k]=counted($labels;$k))),
   outside_literal_and_substituted_dois:
     ([$labels[]|select((.literal or .substituted)|not)] as $outside
      | {pmids:($outside|length), returned:counted($outside;"returned"),
         with_doi:counted($outside;"doi"), with_pmcid:counted($outside;"pmcid"),
         with_both:([$outside[]|select(.doi and .pmcid)]|length)}),
   originals_with_returned_metadata:
     ([.occurrences[]|select(any(.selected_native_pmids[]; $by_id[.].returned))]|length),
   originals_touching_raw_or_substituted_doi:
     ([.occurrences[]|select(any(.selected_native_pmids[]; $by_id[.].literal or $by_id[.].substituted))]|length),
   distinct_nonempty_returned_dois:([.articles[].observations[].doi|select(.!=null and .!="")|ascii_downcase]|unique|length),
   distinct_returned_pmcids:([.articles[].observations[].pmcid|select(.!=null)]|unique|length),
   distinct_matching_literal_keys:([.articles[].observations[].bacdive.literal_doi|select(.!=null)]|unique|length),
   prior_response_count:.previous_response_count, new_response_count:(.requested_pages|length)}

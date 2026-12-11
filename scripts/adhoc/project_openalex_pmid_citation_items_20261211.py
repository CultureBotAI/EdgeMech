"""Reconcile the sparse OpenAlex identifier return to native PMID-only citation items.

EdgeMech #321, 2026-12-11. Read only pinned local bibliographic reports. Output a
private table at item resolution. DOI candidates are kept separate from confirmed
work identifiers and from literal DOI mentions.
"""

import argparse
import gzip
import json
from collections import Counter, defaultdict
from pathlib import Path

from append_pubmed_doi_spellings_20261211 import SUMMARY, as_tsv, checked
from bacdive_private_report_20261210 import publish
from export_typed_bacdive_doi_roster_20261209 import gzip_bytes
from verify_bacdive_med_completeness_20261210 import digest, require

SOURCE = ("unresolved-1083-openalex-identity-20261211/full.json",
          "1236c894074abde883d9ea6033fc79d2d0450f997beae01b7dc62fe2dd135d59")
COMPARE = ("residual-openalex-esummary-comparison-20261211/full.json",
           "70add0b6322bcc6cc78c94b3a637f83d0c294513e966f715bf4880c1ffd00509")
NATIVE = ("pmid-only-item-source-crosswalk-20261211/full.json.gz",
          "a6855051a09cce48cf0a259f408fdb3c71bae99f1b50647120433cd28e7817d7")
ARCHIVE = "ad5f35129f7df7f6714f065f5874e20de64dffc87ddf2d85227e1c7f1c9e3709"
COMPARISON_PUBMED = "79ff04bf0158ed6da709d673df1c6be31bcf1e15d47ab3783dc8060c963ebef3"
HEADER = (
    "record_pointer", "item_pointer", "native_role", "pmid", "med_status", "pubmed_status",
    "pubmed_response_sha256", "openalex_page_sha256", "openalex_status", "openalex_work",
    "result_index", "openalex_candidate_doi", "bibliographic_status", "bibliographic_fields",
)


def sources(root):
    native = json.loads(gzip.decompress(checked(root, NATIVE)))["rows"]
    summary = json.loads(checked(root, SUMMARY))["by_pmid"]
    full = json.loads(checked(root, SOURCE))
    review = json.loads(checked(root, COMPARE))
    requested = {pmid for pmid, obj in summary.items() if obj["status"] == "no_typed_doi"}
    require(len(requested) == 1083 and set(full["by_pmid"]) == set(review["by_pmid"]) == requested
            and review["provider_full_sha256"] == SOURCE[1] and review["archive_sha256"] == ARCHIVE
            and review["pubmed_sha256"] == COMPARISON_PUBMED, "Provider, comparison and PubMed cohorts differ")
    items = defaultdict(list)
    for row in native:
        if row["pmid"] in requested:
            items[row["pmid"]].append(row)
    require(set(items) == requested, "Requested PMIDs and native item owners differ")
    return items, summary, full, review


def source_item_rows(pmid, items, summary, full, review):
    observed = full["by_pmid"][pmid]
    comparison = review["by_pmid"][pmid]
    ncbi = summary[pmid]
    page_index = observed["page"]
    require(type(page_index) is int and 0 <= page_index < len(full["pages"]), "Invalid provider page")
    page = full["pages"][page_index]
    require(pmid in page["requested"] and page["sha256"] == comparison["source_sha256"]
            and comparison["provider_status"] == observed["status"]
            and ncbi["uid"] == ncbi["pubmed_articleid"] == pmid
            and ncbi["status"] == "no_typed_doi" and ncbi["normalized_dois"] == []
            and ncbi["response_sha256"] == comparison["pubmed_source_sha256"],
            "Same-page or same-PMID comparison differs")
    matches, works = observed["matches"], comparison["works"]
    require(len(works) == len(matches), "Provider work multiplicity differs")
    if observed["status"] == "not_returned":
        require(not matches, "Unexpected work on a missing PMID")
        projected = [("", "", "", "not_returned", "")]
    else:
        projected = []
        for match, work in zip(matches, works, strict=True):
            require(type(match["result_index"]) is type(work["result_index"]) is int
                    and match["result_index"] >= 0 and match["result_index"] == work["result_index"]
                    and work["work"] == match["work"] and work["doi"] == match["doi"],
                    "Compared work or coordinate differs")
            candidate = work["doi"]
            status = work["bibliographic_status"]
            if candidate:
                require(len(matches) == 1 and observed["status"] == "same_work_doi"
                        and match["work_doi"] == match["typed_doi"] == "https://doi.org/" + candidate
                        and status in {"bibliographically_corroborated", "candidate_discrepant"},
                        "DOI belongs to a different returned item")
            else:
                require(observed["status"] == "no_doi" and status == "no_provider_doi"
                        and candidate is match["work_doi"] is match["typed_doi"] is None,
                        "Unclassified DOI on work without a provider identifier")
            fields = json.dumps(work["field_status"], separators=(",", ":"), sort_keys=True)
            projected.append((work["work"], str(work["result_index"]), candidate or "", status, fields))
        require(projected, "Missing returned work")
    rows = []
    for native in items[pmid]:
        record, item, role = (native[k] for k in ("raw_record_pointer", "item_pointer", "source_role"))
        require(role in {"reference", "bibliography"} and item.startswith(record + "/")
                and native["pmid"] == pmid and native["med_status"] == "med_without_reported_doi"
                and not native["prior_external"] and native["unambiguous_med_doi"] is None,
                "Native item already assigned or outside the unresolved source")
        for work in projected:
            rows.append((record, item, role, pmid, native["med_status"], ncbi["status"], ncbi["response_sha256"],
                         page["sha256"], observed["status"], *work))
    return rows


def run(root, out, phase, control):
    data = sources(root)
    pilot = source_item_rows(control, *data)
    require(len(pilot) == 1 and pilot[0][11] and pilot[0][12] == "bibliographically_corroborated",
            "The control must be one native item with a compared DOI candidate")
    pilot_bytes = gzip_bytes(as_tsv(HEADER, pilot))
    pilot_path = out / "pilot-item.tsv.gz"
    if phase == "pilot":
        publish(pilot_path, pilot_bytes, allow_identical=True)
        return
    require(pilot_path.read_bytes() == pilot_bytes, "Stored item control differs")
    rows = [r for uid in sorted(data[0], key=int) for r in source_item_rows(uid, *data)]
    require([r for r in rows if r[3] == control] == pilot, "Full population and control differ")
    item_pmids = {row[1]: row[3] for row in rows}
    require(len(item_pmids) == sum(map(len, data[0].values()))
            and all(item_pmids[r[1]] == r[3] for r in rows), "Duplicate or conflicting native item")
    counts = Counter(data[2]["by_pmid"][uid]["status"] for uid in data[0])
    require(counts == data[2]["counts"], "Identifier status totals differ")
    payload = gzip_bytes(as_tsv(HEADER, rows))
    target = out / "openalex-citation-items.tsv.gz"
    publish(target, payload, allow_identical=True)
    require(digest(target.read_bytes()) == digest(payload), "Saved item projection differs")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=["pilot", "full"])
    cli.add_argument("--root", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--control-pmid", required=True)
    args = cli.parse_args()
    run(args.root, args.out, args.phase, args.control_pmid)

"""Verify an activity citation lookup against its source classes and a prior finite cohort (2026-12-11)."""
import argparse
import gzip
import io
import json
from collections import Counter, defaultdict
from pathlib import Path

from bacdive_activity_field_citations_20261211 import PILOT_PIN
from bacdive_direct_field_population_20261211 import encode, protected
from bacdive_private_report_20261210 import publish
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

PREVIOUS = "bee110a5cddcb403d0d5e32d00978807093c4fcaed04a604eb929b9e0b171411"


def saved_controls(root, *, sign="-"):
    raw = checked_file(root / "opposing-well-source-queue-20261210/full-574.json.gz", PREVIOUS)
    records = json.loads(gzip.decompress(raw))["records"]
    expected = {}
    for r in records:
        [ref] = r["panel_references"]
        [item] = ref["candidates"]
        doi = sorted({r["record_doi_mentions"][i]["normalized_doi"] for i in item["doi_mentions"]})
        for occ in r["occurrences"]:
            if occ["sign"] == sign:
                n = occ["ordinal"]
                require(n not in expected, "Duplicate previous original")
                expected[n] = (occ["row_sha256"], item["pointer"], doi)
    require(len(expected) == 9618, "Earlier cohort differs")
    return expected


def verify(path, expected_sha, expected, *, single_record_envelope=False, control_record=None):
    seen = set()
    counts = Counter()
    by_class = defaultdict(Counter)
    all_keys = set()
    single_keys = set()
    control_seen = False
    if control_record is not None:
        control_row, = control_record["originals"]
    with io.BytesIO(checked_file(path, expected_sha)) as raw:
        with gzip.GzipFile(fileobj=raw, mode="rb") as inp:
            for line in inp:
                record = json.loads(line)
                if single_record_envelope:
                    record, = record["records"]
                counts["records"] += 1
                items = record["citation_items"]
                for row in record["originals"]:
                    ordinal = row["ordinal"]
                    require(ordinal not in seen, "Duplicate release ordinal")
                    seen.add(ordinal)
                    if control_record is not None and ordinal == control_row["ordinal"]:
                        require(row == control_row and record["record_index"] == control_record["record_index"]
                                and items == control_record["citation_items"], "Bound control differs in stored lookup")
                        control_seen = True
                    cls = row["source_class"]
                    bucket = by_class[cls]
                    bucket["originals"] += 1
                    sources = row["candidates"]
                    roles = {s["source"] for s in sources}
                    if not cls.startswith("unresolved"):
                        require(len(row["producer"]) == 1, "Resolved class lacks unique producer")
                        if len(roles) == 2:
                            actual = "convergent_entry_and_panel"
                        else:
                            actual = ("multiple_" if len(sources) > 1 else "unique_") + next(iter(roles))
                        require(actual == cls, "Recorded class disagrees with raw positions")
                    pointers = [tuple(c["position"]) for c in sources]
                    require(len(pointers) == len(set(pointers)), "Duplicate source position")
                    unique_items = set()
                    doi_keys = set()
                    pubmed = set()
                    common_dois = None
                    unresolved_reference = False
                    for s in sources:
                        resolved = set()
                        for b in s["reference_bindings"]:
                            if len(b["candidate_items"]) == 1:
                                resolved.add(b["candidate_items"][0])
                            else:
                                unresolved_reference = True
                        unique_items.update(resolved)
                        dois = {d[2] for i in resolved for d in items.get(i, {}).get("dois", [])}
                        pmids = {p[1] for i in resolved for p in items.get(i, {}).get("pmids", {}).values()}
                        require((sorted(dois), sorted(pmids)) == (s["doi"], s["pmid"]), "Candidate identifiers differ")
                        doi_keys.update(dois)
                        common_dois = dois if common_dois is None else common_dois & dois
                        pubmed.update(pmids)
                    bucket["with_resolved_reference_item"] += bool(unique_items)
                    bucket["with_multiple_resolved_reference_items"] += len(unique_items) > 1
                    bucket["with_unresolved_reference_token"] += unresolved_reference
                    bucket["with_typed_doi"] += bool(doi_keys)
                    bucket["with_typed_pmid"] += bool(pubmed)
                    if len(sources) > 1:
                        bucket["with_doi_common_to_all_candidates"] += bool(common_dois)
                        bucket["with_candidate_doi_but_no_common_doi"] += bool(doi_keys) and not common_dois
                    all_keys.update(doi_keys)
                    if cls.startswith("unique_"):
                        single_keys.update(doi_keys)
                    if ordinal in expected:
                        pin, ptr, doi = expected[ordinal]
                        require(row["row_sha256"] == pin and any(s["source"] == "panel" and s["doi"] == doi
                                and any(b["candidate_items"] == [ptr] for b in s["reference_bindings"])
                                for s in sources), "Earlier panel source disagrees")
                        counts["earlier_panel_rows_matched"] += 1
    require(control_record is None or control_seen, "Stored lookup lacks its bound control")
    counts.update(dict(originals=len(seen), distinct_candidate_doi_keys=len(all_keys),
                       distinct_single_candidate_doi_keys=len(single_keys)))
    return dict(counts=dict(counts), by_class=dict(by_class), lookup_sha256=expected_sha)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", required=True, type=Path)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--full", action="store_true")
    args = p.parse_args()
    pilot_path = args.out / "pilot.json.gz"
    require(digest(protected(pilot_path)) == PILOT_PIN, "Pilot checksum mismatch")
    check = verify(pilot_path, PILOT_PIN, {})
    pilot_file = args.out / "pilot-verification-v2.json"
    if not args.full:
        require(check["counts"]["originals"] == 1 and check["by_class"]["unique_panel"]["originals"] == 1,
                "Wrong physical pilot")
        publish(pilot_file, encode(check), allow_identical=True)
        return
    require(protected(pilot_file) == encode(check), "Saved pilot verification differs")
    summary = json.loads(protected(args.out / "summary.json"))
    value = verify(args.out / "originals.jsonl.gz", summary["lookup_sha256"], saved_controls(args.root))
    require(value["counts"]["originals"] == 841227 and value["counts"].get("earlier_panel_rows_matched") == 9618,
            "Prior panel or full population missing")
    require(all(summary["counts"].get(k) == b["originals"] for k, b in value["by_class"].items()),
            "Summary class counts differ")
    value["prior_cohort_sha256"] = PREVIOUS
    publish(args.out / "verification-v2.json", encode(value), allow_identical=True)


if __name__ == "__main__":
    main()

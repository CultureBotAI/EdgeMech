"""Run the optional BactoTraits occurrence lookup over its frozen source partition.

Inputs are the normal lookup files and two previously verified union receipts.
Outputs are a private reproducible gzip and role-specific counts. December 10, 2026.
"""

import argparse
import gzip
import hashlib
import json
import re
import stat
from collections import Counter
from pathlib import Path

from bacdive_private_report_20261210 import publish
from bactotraits_native_citations_20261210 import SOURCE, NativeRoute
from lookup_release_bacdive_citations_20261209 import MEMBER, checked, digest, open_lookup

PILOT = 160219
SINGLE_SHA = "37ef3b4e7157b6e0e189265e7d906fc8350443b5937cc073884ec0f51497049f"
PILOT_SHA = "1f397c1ecd1b9ad35f7afb2d80d6c65ff33419f8d48c7c418fcce8ea6a3d12e0"
JOINT = "e428ec077cac259f12b711ae3b0db398b4476c4fb0b16cd441a4ddfb631c53dc"
BASELINE = "db7496fb5c2868efd6d194cc05c91b1501c9a54c750c0605a53593bf034e107b"
EARLIER = "6c950edc20beb94fb87e751e5e76240f7576ddcb312e1bbecc2191ce005b85c8"


def release_source_ordinals(path, source_column, header):
    hasher = hashlib.sha256()
    found = []
    marker = b"\t" + SOURCE.encode() + b"\t"
    with path.open("rb") as stream:
        raw = stream.readline()
        hasher.update(raw)
        if raw.decode().rstrip("\r\n").split("\t") != header:
            raise ValueError("Merged member header differs from the census")
        for n, raw in enumerate(stream, 1):
            hasher.update(raw)
            if marker in raw and raw.split(b"\t", source_column + 1)[source_column] == SOURCE.encode():
                found.append(n)
    if hasher.hexdigest() != MEMBER:
        raise ValueError("Merged release member changed")
    return found


def compact(report, fields):
    native = report["bactotraits_native"]
    result = {k: report[k] for k in ("ordinal", "row_sha256", "occurrence_id", "scope_disposition")}
    result.update({k: v for k, v in native.items() if k not in {"strains", "inputs"}})
    result["outside_old_named_routes"] = bool(
        fields["primary_knowledge_source"] == SOURCE and not fields["publications"] and
        re.fullmatch(r"NCBITaxon:[1-9][0-9]*", fields["subject"]) and
        re.fullmatch(r"METPO:[0-9]+", fields["object"]) and
        not report["release_locators"] and not report["unresolved_release_inputs"])
    # Count a bibliographic lead only on a verified raw record having typed
    # reference or bibliography mentions. Neither the version DOI nor an
    # untyped token qualifies. Field evidence has an additional owner check.
    actual = {m["normalized_doi"] for s in native["strains"] for r in s["records"]
              for m in r["doi_occurrences"] if m["role"] in {"reference_doi", "bibliography_doi"}}
    if actual != set(result["record_typed_keys"]):
        raise ValueError("Record-wide citation roles do not match the full ordinary lookup")
    return result


def summarize(rows, previous):
    if len({r["ordinal"] for r in rows}) != len(rows):
        raise ValueError("Duplicate physical original")
    eligible = [r for r in rows if r["scope_disposition"] == "eligible"]
    qualified = [r for r in eligible if r["record_typed_keys"] and r["outside_old_named_routes"]]
    if any(r["record_typed_keys"] and not r["outside_old_named_routes"] for r in eligible):
        raise ValueError("Potential existing-route overlap has no exact disposition")
    return dict(originals=len(rows), eligible=len(eligible),
                by_resolution=dict(Counter(r["disposition"] for r in eligible)),
                by_field_status=dict(Counter(r["field_status"] for r in eligible)),
                record_typed_originals=len(qualified), field_typed_originals=sum(bool(r["field_typed_keys"]) for r in qualified),
                distinct_record_typed_keys=len({k for r in qualified for k in r["record_typed_keys"]}),
                distinct_field_typed_keys=len({k for r in qualified for k in r["field_typed_keys"]}),
                prior_union=previous, added_originals=len(qualified), union=previous + len(qualified),
                scientific_credit=0)


def run(args):
    if stat.S_IMODE(args.out.parent.stat().st_mode) != 0o700:
        raise ValueError("Expected private output directory")
    joint = json.loads(checked(args.evidence / "eligible-joint-citation-full-bound.json", JOINT))["by_source"][SOURCE]
    earlier = json.loads(checked(args.evidence / "m5-nonblind-citation-and-source-replay-20261209-2104"
                                 / "M5-INTAKE-484-485.json", EARLIER))["citation_accounting_484"]
    later = json.loads(checked(args.evidence / "direct-strain-taxid-food-control-20261209/verified-context-v2.json",
                               BASELINE))
    decision = later["decision"]
    baseline = decision["candidate_union_including_this_one"]
    prior_ordinal = decision["verified_original"]
    if (earlier["frozen_union"] != later["history_and_routes"]["global_prior_union"]
            or baseline - earlier["frozen_union"] != decision["independent_strain_endpoint_record_increment"]
            or baseline != earlier["frozen_union"] + 1 or prior_ordinal != 2549277):
        raise ValueError("Baseline citations do not agree on their shared scope")
    if joint["overlap"] != {"neither": 87856, "both": 0, "record_only": 0, "graph_only": 0}:
        raise ValueError("Prior graph/record witness changed")
    single = json.loads(checked(args.ordinary_pilot, SINGLE_SHA))
    pilot = json.loads(gzip.decompress(checked(args.pilot, PILOT_SHA))) if args.pilot else None
    with open_lookup(args.census, args.scope, args.catalog, args.verifier_receipt) as reader:
        native = NativeRoute(args.kg_root, reader.db)
        header = reader.census["source"]["header"]
        ordinals = (release_source_ordinals(args.kg_root / "data/merged/20260929/merged-kg_edges.tsv",
                                            header.index("primary_knowledge_source"), header)
                    if args.pilot else [PILOT])
        rows = []
        for n in ordinals:
            report = reader.lookup(n, bactotraits=native)
            i, data, _ = reader.cached
            offset = n - reader.census["partitions"][i]["first_row"]
            raw = data.column("source_row")[offset].as_py()
            fields = dict(zip(header, raw.decode().rstrip("\r\n").split("\t"), strict=True))
            if report["scope_disposition"] != "eligible" or fields["primary_knowledge_source"] != SOURCE:
                raise ValueError("BactoTraits source or scope mismatch")
            if n == PILOT and report != single:
                raise ValueError("Ordinary canary did not reproduce")
            rows.append(compact(report, fields))
        if pilot and ([r for r in rows if r["ordinal"] == PILOT] != pilot["rows"] or len(rows) != joint["eligible"]):
            raise ValueError("Batch differs from pilot or full source denominator")
    if any(r["ordinal"] == prior_ordinal for r in rows):
        raise ValueError("The separately included GTDB strain endpoint overlaps the BactoTraits partition")
    summary = summarize(rows, baseline)
    summary.update(earlier_scope_prior=earlier["frozen_union"], earlier_scope_union=earlier["frozen_union"]
                   + summary["added_originals"], outside_named_union=earlier["eligible"] - summary["union"])
    result = dict(rows=rows, summary=summary, prior_union_receipt=BASELINE,
                  earlier_union_receipt=EARLIER, separate_gtdb_ordinal=prior_ordinal,
                  prior_source_overlap=JOINT, source_pins=native.source_pins(),
                  ordinary_pilot_sha256=SINGLE_SHA, release_member_sha256=MEMBER)
    data = gzip.compress((json.dumps(result, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
                          + "\n").encode(), mtime=0)
    publish(args.out, data)
    print(digest(data), json.dumps(result["summary"], sort_keys=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("kg-root", "evidence", "census", "scope", "catalog", "verifier-receipt", "ordinary-pilot", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--pilot", type=Path, help="Verified single result required to run the complete partition")
    run(parser.parse_args())

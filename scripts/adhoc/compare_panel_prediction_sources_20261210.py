"""Compare an experimental panel to dated observations by exact assembly accession.

Inputs are SHA-256-bound private panel and source JSON, an explicitly named
paper sign field, taxon and trait. Output is a private per-source comparison.
Prepared for the accession-panel follow-up, December 10, 2026.
"""

import argparse
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from bacdive_private_report_20261210 import publish
from crosswalk_oeni_growth_panel_20261210 import pinned_bytes


def compare(panel, source, *, sign_field, taxon, trait, single=None):
    paper = {}
    unaligned = []
    seen = set()
    for row in panel["rows"]:
        chromosome = row["paper_accession"]
        measured = row[sign_field]
        if chromosome in seen or type(measured) is not bool:
            raise ValueError("Duplicate paper accession or invalid sign")
        seen.add(chromosome)
        if "assembly" not in row:
            unaligned.append(chromosome)
            continue
        assembly = row["assembly"]
        if not re.fullmatch(r"GC[AF]_[0-9]+\.[0-9]+", assembly) or assembly in paper:
            raise ValueError("Expected unique versioned assembly for each aligned paper row")
        paper[assembly] = {"paper_accession": chromosome, "measured_positive": measured}
    if single is not None:
        if single not in paper:
            raise ValueError("Pilot missing from aligned panel")
        paper = {single: paper[single]}
    data = source["data"]
    if (
        type(source["recordsTotal"]) is not int
        or type(source["recordsFiltered"]) is not int
        or source["recordsFiltered"] != len(data)
        or len(data) > source["recordsTotal"]
    ):
        raise ValueError("Current observation response is incomplete")
    groups = defaultdict(dict)
    for row in data:
        method, accession = row["database_record"], row["record_name"]
        if (
            not method
            or not accession
            or row["trait"] != trait
            or row["name"] != taxon
            or row["value"] not in {"true", "false"}
        ):
            raise ValueError("Unexpected source population, identifier or sign")
        if accession in groups[method]:
            raise ValueError("Repeated accession within one source")
        groups[method][accession] = row["value"] == "true"
    sources = {}
    any_match = set()
    for method, predictions in sorted(groups.items()):
        overlap = sorted(paper.keys() & predictions.keys())
        any_match.update(overlap)
        pairs = []
        counts = Counter()
        for accession in overlap:
            row = paper[accession]
            predicted = predictions[accession]
            actual = row["measured_positive"]
            counts[(actual, predicted)] += 1
            pairs.append({**row, "assembly": accession, "predicted_positive": predicted})
        outcome = {
            "matched": pairs,
            "both_positive": counts[True, True],
            "both_negative": counts[False, False],
            "paper_positive_source_negative": counts[True, False],
            "paper_negative_source_positive": counts[False, True],
        }
        if single is None:
            outcome.update(
                source_observations=len(predictions),
                source_true=sum(predictions.values()),
                source_false=len(predictions) - sum(predictions.values()),
                source_accessions_without_aligned_paper=sorted(predictions.keys() - paper.keys()),
                aligned_paper_accessions_absent_from_source=sorted(
                    paper.keys() - predictions.keys()
                ),
            )
        sources[method] = outcome
    if single is not None and any_match != {single}:
        raise ValueError("Pilot must join at least one current source")
    result = {"sources": sources}
    if single is None:
        result.update(
            paper_rows=len(seen),
            aligned_paper_rows=len(paper),
            paper_accessions_without_assembly=sorted(unaligned),
            aligned_paper_absent_from_all_sources=sorted(paper.keys() - any_match),
        )
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("panel", "source", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    for name in ("panel-sha256", "source-sha256", "sign-field", "taxon", "trait"):
        parser.add_argument("--" + name, required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--one-assembly")
    mode.add_argument("--pilot", type=Path)
    parser.add_argument("--pilot-sha256")
    args = parser.parse_args()
    if bool(args.pilot) != bool(args.pilot_sha256):
        parser.error("A pilot file requires its saved SHA-256")
    prior = json.loads(pinned_bytes(args.pilot, args.pilot_sha256)) if args.pilot else None
    panel = json.loads(pinned_bytes(args.panel, args.panel_sha256))
    source = json.loads(pinned_bytes(args.source, args.source_sha256))
    config = dict(sign_field=args.sign_field, taxon=args.taxon, trait=args.trait)
    inputs = {"panel_sha256": args.panel_sha256, "source_sha256": args.source_sha256, **config}

    def report(single):
        return {
            **inputs,
            "pilot_assembly": single,
            **compare(panel, source, **config, single=single),
        }

    if args.pilot and (
        not isinstance(prior, dict)
        or not prior.get("pilot_assembly")
        or json.dumps(prior, sort_keys=True)
        != json.dumps(report(prior["pilot_assembly"]), sort_keys=True)
    ):
        raise ValueError("Complete pilot does not reproduce from the current inputs")
    result = report(args.one_assembly)
    data = (json.dumps(result, sort_keys=True, indent=2) + "\n").encode()
    publish(args.out, data, allow_identical=True)
    print(hashlib.sha256(data).hexdigest())

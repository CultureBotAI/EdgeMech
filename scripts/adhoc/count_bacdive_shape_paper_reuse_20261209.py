"""Count paper acquisition reuse from #345's pinned occurrence stream (2026-12-09).

Input: the full v2 occurrences.jsonl. Output: one private JSON line for each
release-occurrence/normalized-DOI pair, with all original pointer paths, and
an aggregate summary. An optional ordinal selects one real end-to-end pilot.
"""
import argparse
import hashlib
import json
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

OCCURRENCES_SHA256 = "a879ffe95d8b6452d6fb4e647c2d7fe6a9d2f3a4e1652c6e3fc291c382b13514"
RAW_SHA256 = "57344e55e5683d168b735b6f186fd239d5637820d0c1559a210945bca883cea2"
RELEASE_SHA256 = "f585e55a616d3771f382c91c78713cb8d74812c7ba177576090ccd5f9e6654b2"
LINKED = "shape_field_with_linked_bibliographic_doi"
ROLES = {"reference_doi", "bibliography_doi"}


def occurrence_pairs(row):
    """Keep duplicate paths, scalar reference-ID types and both pointer owners."""
    if row["disposition"] != LINKED:
        return []
    sources = defaultdict(list)
    for field in row["matching_field_observations"]:
        for link in field["reference_links"]:
            if link["resolution"] != "unique":
                continue
            entry, = link["entries"]
            for token in entry["doi_occurrences"]:
                if token["role"] in ROLES:
                    sources[token["normalized_doi"]].append({
                        "field_pointer": field["field_pointer"],
                        "owner_pointer": field["owner_pointer"],
                        "ref_pointer": link["ref_pointer"],
                        "field_raw_reference_id": link["raw_reference_id"],
                        "reference_id": entry["reference_id"],
                        "entry_raw_reference_id": entry["raw_reference_id"],
                        "reference_pointer": entry["reference_pointer"],
                        **token,
                    })
    if not sources:
        raise ValueError("Field-linked disposition has no uniquely attached bibliographic DOI")
    identity = {key: row[key] for key in (
        "row_number", "occurrence_id", "row_sha256", "bacdive_id", "raw_record_indices",
        "producer_projection_sha256", "producer_rows",
    )}
    return [
        {**identity, "normalized_doi": doi, "source_paths": sources[doi]}
        for doi in sorted(sources)
    ]


def project(lines, ordinal, destination):
    row_numbers = set()
    identifiers = set()
    frequency = Counter()
    per_occurrence = Counter()
    path_count = 0
    pair_hash = hashlib.sha256()
    for line in lines:
        row = json.loads(line)
        number, identifier = row["row_number"], row["occurrence_id"]
        if number in row_numbers or identifier in identifiers:
            raise ValueError("Release occurrence identity is not one-to-one")
        row_numbers.add(number)
        identifiers.add(identifier)
        if ordinal is not None and number != ordinal:
            continue
        pairs = occurrence_pairs(row)
        per_occurrence[len(pairs)] += 1
        for pair in pairs:
            frequency[pair["normalized_doi"]] += 1
            path_count += len(pair["source_paths"])
            encoded = json.dumps(pair, sort_keys=True, separators=(",", ":")).encode() + b"\n"
            pair_hash.update(encoded)
            destination.write(encoded)
    if ordinal is not None and ordinal not in row_numbers:
        raise ValueError("Requested ordinal absent from the pinned cell-shape cohort")
    total = frequency.total()
    return {
        "phase": "full" if ordinal is None else "one_ordinal",
        "requested_ordinal": ordinal,
        "cohort_occurrences_in_input": len(row_numbers),
        "selected_occurrences": per_occurrence.total(),
        "selected_occurrences_with_doi": per_occurrence.total() - per_occurrence[0],
        "selected_occurrences_with_multiple_dois": sum(n for k, n in per_occurrence.items() if k > 1),
        "distinct_dois_per_occurrence_histogram": dict(sorted(per_occurrence.items())),
        "occurrences_per_doi_histogram": dict(sorted(Counter(frequency.values()).items())),
        "distinct_dois": len(frequency),
        "distinct_occurrence_doi_pairs": total,
        "owner_reference_token_paths": path_count,
        "pairs_whose_doi_occurs_on_multiple_occurrences": sum(n for n in frequency.values() if n > 1),
        "repeat_pair_fraction_after_first_per_doi": {"numerator": total - len(frequency), "denominator": total},
        "pair_stream_sha256": pair_hash.hexdigest(),
        "scientific_review_credit": 0,
        "paper_content_reviewed": False,
        "generating_raw_version_certified": False,
    }


def run(source, output, ordinal=None):
    content = source.read_bytes()
    if hashlib.sha256(content).hexdigest() != OCCURRENCES_SHA256:
        raise ValueError("The input does not match #345's complete frozen v2 occurrence stream")
    if output.exists():
        raise FileExistsError(output)
    with tempfile.TemporaryDirectory(dir=output.parent) as staging:
        stage = Path(staging) / "result"
        stage.mkdir(mode=0o700)
        path = stage / "pairs.jsonl"
        with path.open("xb") as handle:
            summary = project(content.splitlines(), ordinal, handle)
        path.chmod(0o600)
        summary.update(input_occurrences_sha256=OCCURRENCES_SHA256,
                       raw_bacdive_sha256=RAW_SHA256, release_manifest_sha256=RELEASE_SHA256)
        result = stage / "summary.json"
        result.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
        result.chmod(0o600)
        stage.rename(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--occurrences", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True, help="New private directory")
    parser.add_argument("--ordinal", type=int, help="Select one ordinal from the full pinned stream")
    args = parser.parse_args()
    run(args.occurrences, args.output, args.ordinal)

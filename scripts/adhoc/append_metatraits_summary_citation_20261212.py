"""Append the Task177 MetaTraits source-citation result, EdgeMech #321, 2026-12-12.

Run pilot then full with --root, --public, --physical-sha256 and --citation-readers.
Consumes the pinned case, ordinary lookup and physical ledger. Writes the dated
citation packet, including the species-summary and producer citation extents.
"""

import argparse
import csv
import io
import json
from pathlib import Path

from enroll_madin_public_projection_20261212 import citation_readers, manifest_members
from nonblind_six_axis_coverage_20261209 import pinned, require, sha

PROFILE = "ad43a8acff69ba2eadac672e833c76191f0e840cac16937e232bf1e1b9bc0863"
SUMMARY_FIELDS = {
    "is_discrete",
    "majority_label",
    "name",
    "num_observations",
    "percentages",
    "unique_databases",
}


def projected_row(blob):
    header, line = blob.splitlines(keepends=True)
    reader = csv.DictReader(io.StringIO((header + line).decode()), delimiter="\t")
    (row,) = reader
    require(None not in row and None not in row.values(), "Invalid source projection width")
    return row, sha(line)


def citation_context(files, identity):
    release, release_sha = projected_row(files["neutral/RELEASE.tsv"])
    producer, producer_sha = projected_row(files["neutral/PRODUCER.tsv"])
    writer = json.loads(files["neutral/PRODUCER-SOURCE.json"])
    native = json.loads(files["neutral/SPECIES-SUMMARY.json"])
    require(
        release_sha == identity["row_sha256"]
        and producer_sha == writer["producer_row_sha256"]
        and all(release[key] == value for key, value in producer.items()),
        "Release or producer row differs",
    )
    require(
        release["primary_knowledge_source"] == "infores:gtdb-metatraits"
        and producer["publications"] == ""
        and all(
            release[key] == ""
            for key in (
                "publications",
                "prego_evidence",
                "prego_evidence_url",
                "source_citation",
                "source_citation_base64",
            )
        ),
        "Expected empty publication and citation cells",
    )
    require(
        native["physical_jsonl_line"] == 30160
        and native["summary_pointer"] == "/summaries/145"
        and native["source_item"].keys() == SUMMARY_FIELDS,
        "Selected native item or its citation schema differs",
    )
    return dict(
        source_archive=native["archive"],
        source_archive_sha256=native["archive_sha256"],
        source_line=native["physical_jsonl_line"],
        source_line_sha256=native["raw_line_sha256"],
        summary_pointer=native["summary_pointer"],
        summary_fields=sorted(SUMMARY_FIELDS),
        immediate_publication_identifier_fields=[],
        producer_member_sha256=writer["producer_member_sha256"],
        producer_line=writer["producer_tsv_line"],
        producer_row_sha256=producer_sha,
        release_row_sha256=release_sha,
    )


def main():
    from enroll_bounded_public_metadata_20261212 import checked_case
    from enroll_madin_public_projection_20261212 import citation_indexes

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("pilot", "full"))
    for key in ("root", "public", "citation-readers"):
        parser.add_argument("--" + key, type=Path, required=True)
    parser.add_argument("--physical-sha256", required=True)
    args = parser.parse_args()
    root = args.root.resolve()
    profile = json.loads(
        pinned(root / "task177-local-adapter-profile-20261212/profile.json", PROFILE)
    )
    pilot, _ = checked_case(root, args.public, profile)
    source_dir = root / profile["source_directory"]
    sources = manifest_members(
        source_dir, pinned(source_dir / "NEUTRAL.sha256", profile["neutral_sha256"])
    )
    context = citation_context(sources, pilot["physical_identity"])
    profile.update(
        citation_directory="task177-citation-attachment-286-20261212",
        previous_citation_directory="task173-citation-attachment-285-20261212",
        previous_citation_sha256="f2ce15eb98ae8e17f5f801076332a701e2c13060c73b480a1d50c2af556d306a",
        lookup_sha256="acbd6e0ca711a9c6aa2a7b77fc13d04c8608d65617e4a7eb9e9593c779dee37e",
        enrolled_physical_sha256=args.physical_sha256,
        citation_readback=(
            "Task177 citation index\n\n"
            "The ordinary lookup of original 292228 found no explicit BacDive record locator. "
            "The selected species-summary item contains six summary fields. The release and "
            "producer publication cells are empty. The public return attributes seven local "
            "files (6,427 bytes) to each of the preparer and assessor. Their source extent "
            "excludes articles and abstracts. M1 supplied the earlier reconstruction. "
            "The 777-case and 286-authored report checks retain the 145 direct originals, "
            "147 field bindings, 44 DOI keys and 43 works. No scientific credit added.\n"
        ),
    )
    with citation_readers(args.citation_readers) as readers:
        citation_indexes(
            root, args.phase == "full", profile, readers, pilot, source_context=context
        )


if __name__ == "__main__":
    main()

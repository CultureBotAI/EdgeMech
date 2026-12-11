"""Bind the 20 individual mEDRA readbacks to the retained 27-work comparison (#1155, 2026-12-11)."""

import argparse
import csv
import io
import json
from collections import Counter
from pathlib import Path

from authored_publication_worklist_20261210 import encoded
from bacdive_private_report_20261210 import publish
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

STRICT = "9ccc2d6c108d4a5985fbf6c4d788c9f91fee3b518a60bf6a50499fc58473094b"
NOTES = "01893141b4c3239b411f80fa6bf4f8894827cdb4d971c54043184bfe9b313db3"
CONTROL = "24363725"


def resolved(row, note):
    fields = ("doi", "pmid", "source_sha256", "pubmed_response_sha256", "pubmed_pointer", "source_member")
    result = {key: row[key] for key in fields}
    if note is None:
        require(row["disposition"] == "primary_article_verified", "Missing individual readback")
        role, reason = row["disposition"], "Title, ordered byline, publication year and journal agree in the strict comparison."
    else:
        require(note["pmid"] == row["pmid"] and row["disposition"] == "unresolved",
                "Individual readback does not identify the strict exception")
        role, reason = note["disposition"], note["reason"]
    return dict(result, disposition=role, reason=reason, literal_fields=row["comparison"]["fields"])


def run(directory, phase):
    source = json.loads(checked_file(directory / "independent-comparison-v2/full.json", STRICT))
    material = checked_file(directory / "individual-work-readbacks.tsv", NOTES).decode()
    notes = {row["pmid"]: row for row in csv.DictReader(io.StringIO(material), delimiter="\t")}
    rows = source["rows"]
    require(len(rows) == len({r["doi"] for r in rows}) == len({r["pmid"] for r in rows}) == 27 and
            set(notes) == {r["pmid"] for r in rows if r["disposition"] == "unresolved"} and len(notes) == 20,
            "Different set of strict exceptions or work identities")
    directory = directory / "reconciled"
    directory.mkdir(exist_ok=True, mode=0o700)
    require(rows[0]["pmid"] == CONTROL, "Different first work")
    base = {"strict_comparison_sha256": STRICT, "individual_readbacks_sha256": NOTES}
    pilot = encoded(dict(base, rows=[resolved(rows[0], notes[CONTROL])]))
    if phase == "pilot":
        publish(directory / "pilot.json", pilot, allow_identical=True)
        return
    checked_file(directory / "pilot.json", digest(pilot))
    final = [resolved(r, notes.get(r["pmid"])) for r in rows]
    full = encoded(dict(base, pilot_sha256=digest(pilot), counts=Counter(r["disposition"] for r in final), rows=final))
    table = io.StringIO()
    writer = csv.DictWriter(table, ("doi", "pmid", "disposition", "source_sha256", "pubmed_response_sha256", "reason"),
                            delimiter="\t", lineterminator="\n", extrasaction="ignore")
    writer.writeheader()
    writer.writerows(final)
    outputs = {"full.json": full, "work-roles.tsv": table.getvalue().encode()}
    for name, data in outputs.items():
        publish(directory / name, data, allow_identical=True)
    outputs["pilot.json"] = pilot
    seal = "".join(f"{digest(checked_file(directory / name, digest(data)))}  {name}\n"
                   for name, data in sorted(outputs.items()))
    publish(directory / "HANDOFF.sha256", seal.encode(), allow_identical=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=["pilot", "full"])
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    run(args.directory, args.phase)

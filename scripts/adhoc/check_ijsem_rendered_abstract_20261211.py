"""Replay one bounded IJSEM web-reader excerpt through PR #899's offline CLI.

December 11, 2026. Input is a private transcription of the publisher page's
heading and consecutively numbered abstract lines, with the following printed
publication-date boundary. Store a private source receipt and compact result.
The literal population is the 29-work successor to the six original checks.
"""

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

from bacdive_exception_article_inventory_20261210 import encoded
from bacdive_private_report_20261210 import publish
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

ROSTER = "f969b656e81a060c9c4c026a07b07a84ce8f718a858a6f829d2dc8af89ce928d"
CLI = "a9ba387d39459b36216843767518714de9c1aefcfb591e7aa405880ed1665fa6"


def run(doi, roster, verified, directory, *, omit_repeated_heading=False, comparator=None):
    """Replay the original comparator and return whether the capture repeats the heading."""
    require(doi in checked_file(roster, ROSTER).decode().splitlines() and doi.startswith("10.1099/"),
            "DOI outside this IJSEM roster")
    cli = comparator or Path(__file__).with_name("compare_publisher_openalex_abstract_20261211.py")
    checked_file(cli, CLI)
    stem = doi.split("/")[1]
    source = directory / "private" / (stem + "-view.json")
    raw = source.read_bytes()
    record = json.loads(raw)
    url = "https://www.microbiologyresearch.org/content/journal/ijsem/" + doi
    title, site, landing = record["header"].rpartition(" | Microbiology Society (")
    require(site and title and landing == url + ")", "Rendered heading or literal DOI landing differs")
    if "subtitle_heading" in record:
        subtitle = re.fullmatch(r"L\d+:\s*## (\S.*)", record["subtitle_heading"])
        require(subtitle, "Expected a displayed publisher subtitle")
        title += ": " + subtitle[1]
    lines = []
    for line in record["section"]:
        match = re.fullmatch(r"L(\d+):\s*(.*)", line)
        require(match, "Missing or incomplete numbered lines")
        lines.append((int(match[1]), match[2]))
    require(len(lines) > 2 and lines[0][1] in ("## Abstract", "### Abstract") and
            re.fullmatch(r"\* Published Online: \d+/\d+/\d{4}", lines[-1][1]),
            "Both publisher section boundaries are required")
    require([n for n, _ in lines] == list(range(lines[0][0], lines[-1][0] + 1)),
            "Rendered lines skipped or repeated")
    contents = [value.strip() for _, value in lines[1:-1] if value.strip()]
    omission = re.compile(r"…|\.{3}|\[(?:truncated|omitted)\]|【", re.IGNORECASE)
    require(contents and contents != ["Abstract"] and all(not omission.search(value) and
                             not value.startswith(("#", "* Published", "[Input]")) for value in contents),
            "Page truncation, navigation or an empty abstract")
    extent_note = ""
    has_repeated_heading = len(contents) > 1 and contents[0] == "Abstract"
    if omit_repeated_heading:
        require(has_repeated_heading, "Expected a standalone duplicate section heading")
        number = next(n for n, value in lines[1:-1] if value.strip())
        extent_note = f" Excluded the second standalone section heading on line {number}."
        contents = contents[1:]
        stem += "-body"
    text = (" ".join(contents) + "\n").encode()
    capture = source.with_name(stem + ".txt")
    origin = source.with_name(stem + "-source.json")
    output = directory / (stem + "-report.json")
    publish(capture, text, allow_identical=True)
    metadata = {"doi": doi, "title": title, "publisher_url": url, "capture_kind": "complete_rendered_publisher_abstract",
                "observed_no_later_than_utc": record["observed_no_later_than_utc"],
                "access": "Public Microbiology Society article landing page rendered by web.run. " + record["crawl"],
                "extent": f"Entire displayed abstract between lines {lines[0][0]} (Abstract) and {lines[-1][0]} "
                          "(Published Online), excluding both boundaries. Numbered lines joined with one space "
                          "and terminated with one LF. Renderer notation retained." + extent_note,
                "source_file": capture.name, "sha256": digest(text), "size_bytes": len(text),
                "web_excerpt_file": source.name, "web_excerpt_sha256": digest(raw)}
    publish(origin, encoded(metadata), allow_identical=True)
    subprocess.run([sys.executable, "-B", str(cli), "--verified", str(verified), "--doi", doi,
                    "--abstract", str(capture), "--source", str(origin), "--out", str(output)], check=True)
    data = output.read_bytes()
    report = json.loads(data)
    require(report["doi"] == doi and report["publisher"]["source_metadata_sha256"] == digest(origin.read_bytes())
            and report["publisher"]["transcription"]["sha256"] == digest(capture.read_bytes()),
            "Persisted comparison or its source binding differs")
    print(doi, report["status"], digest(data))
    return has_repeated_heading


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--doi", required=True)
    parser.add_argument("--comparator", type=Path, help="Exact pinned script in the original #899 checkout")
    parser.add_argument("--omit-repeated-heading", action="store_true",
                        help="Produce a distinct body-only receipt when the first nonempty line repeats the heading")
    for key in ("roster", "verified", "directory"):
        parser.add_argument("--" + key, type=Path, required=True)
    args = parser.parse_args()
    run(args.doi, args.roster, args.verified, args.directory, omit_repeated_heading=args.omit_repeated_heading,
        comparator=args.comparator)

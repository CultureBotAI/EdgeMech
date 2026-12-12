"""Join the September release DOI population to MED and predicate coverage, #321, 2026-12-12.

Read immutable M1 inputs, reopen the original release rows and write aggregate
TSV only. Run the Wang pilot first. Full requires the matching saved pilot.
"""

import argparse
import csv
import gzip
import hashlib
import io
import json
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path

from prepare_bacdive_citation_20261208 import digest, save_once
from verify_bacdive_citation_sidecars_20261208 import require

MED = (
    "zero-link-release-doi-abstract-779-20261212/med/all-3215.tsv",
    "9f24babad5b26a734be51c0de78942dea686b5f217dd7c7ba7842ebc82a82f18",
)
DATABASE = (
    "release-field-citation-evidence-20261212/full.sqlite",
    "92bd65c0045c8824f324f7c38e8ba99413f214fafb622927aecb6236a9733030",
)
OWNERS = (
    "release-publication-reference-owners-20261212/full.jsonl.gz",
    "d7143feb45f649e7b2043a668d06653622c920907754caab2f4a5cec71c1ebea",
)
DIAGNOSTIC = (
    "released-doi-retained-diagnostic-361-20261211/full.json",
    "d1dcfe879663074afe975a49bdf0f297e4db4ce10d51e7b35a720d69c950eed0",
)
SINGLE = (
    "release-field-citation-evidence-20261212/diagnostic-5990711.json",
    "7722d2c1e04de11999ebbe85bbbce58dedf8f597a6fefbf1139ee2a0f7f4a31e",
)
BY_WORK = (
    "all-release-doi-reference-owners-3304-20261212/all-3304.tsv",
    "a9dc175d3062f0f4862917eba14ac0abfb216697988b997e76186f413e2a8f2e",
)
COVERAGE = (
    "source-predicate-coverage-779-20261212/full.json",
    "9986c222c8d44b5e349e02830ceb7920bc3e40c5466c6c204fe69e9d7344922d",
)
CENSUS = (
    "task180-census-288-20261212/handoff/exact-779.tsv",
    "4f1b22c94b91ea2cbbabef38e820f90dab1e8c8bc2edcddc081783e7eb6ed94b",
)
EDGE_SHA = "e6a846112ff8c769a8daa8a3c509c3390bd7b5e341c7998ce9188ebece9d4c9a"
WANG = "10.1099/ijsem.0.002538"


def checked(root, source):
    name, pin = source
    content = (root / name).read_bytes()
    require(digest(content) == pin, f"Digest differs: {name}")
    return content


def table(raw):
    return list(csv.DictReader(io.StringIO(raw.decode()), delimiter="\t"))


def raw_matches(lines, originals, pin):
    """Compare row bytes and the complete set of literal DOI tokens at each enrolled ordinal."""
    hashed = hashlib.sha256()
    header = next(lines)
    hashed.update(header)
    fields = header.rstrip(b"\r\n").split(b"\t")
    predicate, source, publications = (
        fields.index(field)
        for field in (b"predicate", b"primary_knowledge_source", b"publications")
    )
    seen = 0
    for ordinal, line in enumerate(lines, 1):
        hashed.update(line)
        if ordinal not in originals:
            continue
        row = originals[ordinal]
        cells = line.rstrip(b"\r\n").split(b"\t")
        tokens = {
            s[4:].lower()
            for s in cells[publications].decode().split("|")
            if s.lower().startswith("doi:")
        }
        require(
            len(cells) == len(fields)
            and cells[source] == b"infores:bacdive"
            and cells[predicate].decode() == row["predicate"]
            and tokens == {row["doi"]}
            and digest(line) == row["row_sha256"],
            f"Physical assertion differs at {ordinal}",
        )
        seen += 1
    require(
        seen == len(originals) and hashed.hexdigest() == pin,
        "Release identity or population differs",
    )


def resolve_owners(root, originals):
    counts = {}

    def add(item, doi, owners):
        ordinal = item["ordinal"]
        if ordinal not in originals:
            return
        target = originals[ordinal]
        require(
            ordinal not in counts
            and owners in (1, 2)
            and target["doi"] == doi
            and target["row_sha256"] == item["row_sha256"]
            and item.get("occurrence_id", target["occurrence_id"]) == target["occurrence_id"],
            f"Numbered owner identity differs at {ordinal}",
        )
        counts[ordinal] = owners

    with gzip.GzipFile(fileobj=io.BytesIO(checked(root, OWNERS))) as stream:
        for line in stream:
            item = json.loads(line)
            if item["ordinal"] in originals:
                add(item, item["doi"], len({m["item"] for m in item["matched"]}))
    for item in json.loads(checked(root, DIAGNOSTIC))["rows"]:
        require(
            item["status"] == "matched_item_reference_doi"
            and item["numbered_doi_pointer"]
            and item["numbered_reference_id"],
            "Diagnostic reference absent",
        )
        add(item, item["doi"], 1)
    item = json.loads(checked(root, SINGLE))
    require(item["diagnostic"]["reference_id"], "Missing single diagnostic reference")
    add(item, item["diagnostic"]["item_publication_doi"], 1)
    require(counts.keys() == originals.keys(), "Missing numbered reference evidence")
    return counts


def summarize(originals, med, owners, census, coverage, by_work):
    groups = defaultdict(list)
    work_counts = Counter()
    for ordinal, row in originals.items():
        doi = row["doi"]
        work_counts[doi, owners[ordinal]] += 1
        groups["infores:bacdive", row["predicate"]].append((ordinal, doi))
    for doi, item in med.items():
        one, two = work_counts[doi, 1], work_counts[doi, 2]
        require(
            one + two == int(item["release_originals"])
            and one == int(by_work[doi]["one_compatible_numbered_reference"])
            and two == int(by_work[doi]["two_compatible_numbered_references"]),
            f"Work multiplicity differs: {doi}",
        )
    result = []
    for key, items in sorted(groups.items()):
        works = {doi for _, doi in items}
        exact = [(n, doi) for n, doi in items if med[doi]["raw_med_status"] == "verified_abstract"]
        shared = [n for n, _ in items if n in census]
        require(
            all(
                (originals[n]["occurrence_id"], originals[n]["row_sha256"]) == census[n]
                for n in shared
            ),
            "Selected physical identity differs from the census",
        )
        g = coverage[key]
        require(
            len(items) <= g["eligible"] and len(shared) <= g["documented_or_reported"],
            "Coverage bounds differ",
        )
        result.append(
            {
                "source": key[0],
                "predicate": key[1],
                "doi_works": len(works),
                "physical_originals": len(items),
                "raw_med_works": len({doi for _, doi in exact}),
                "raw_med_originals": len(exact),
                "one_numbered_owner_originals": sum(owners[n] == 1 for n, _ in items),
                "two_numbered_owner_originals": sum(owners[n] == 2 for n, _ in items),
                "selected_in_census": len(shared),
                "group_eligible": g["eligible"],
                "group_documented_or_reported": g["documented_or_reported"],
                "group_authored": g["authored"],
                "group_historical": g["historical"],
                "group_authored_and_historical": g["authored_and_historical"],
                "group_reported_only": g["public_report_only"],
                "group_outside": g["outside_documented_or_reported"],
            }
        )
    return result


def run(root, release, pilot):
    selected = table(checked(root, MED))
    med = {r["doi"]: r for r in selected if not pilot or r["doi"] == WANG}
    require(len(med) == (1 if pilot else 3215), "Unexpected target works")
    require(
        all(
            r["raw_med_status"] in {"doi_absent_from_med_index", "verified_abstract"}
            for r in med.values()
        ),
        "Unexpected MED status",
    )
    database = root / DATABASE[0]
    with database.open("rb") as handle:
        require(
            hashlib.file_digest(handle, "sha256").hexdigest() == DATABASE[1],
            "Occurrence database differs",
        )
    with sqlite3.connect(database.resolve().as_uri() + "?mode=ro&immutable=1", uri=True) as db:
        db.row_factory = sqlite3.Row
        originals = {
            r["ordinal"]: r
            for r in db.execute(
                "SELECT ordinal,occurrence_id,row_sha256,predicate,doi FROM originals"
            )
            if r["doi"] in med
        }
    require(
        len(originals) == (14 if pilot else 151516)
        and len({r["occurrence_id"] for r in originals.values()}) == len(originals),
        "Unexpected physical population",
    )
    with release.open("rb") as handle:
        raw_matches(handle, originals, EDGE_SHA)
    owners = resolve_owners(root, originals)
    census = {
        int(n): (urn, sha)
        for n, urn, sha, _ in csv.reader(
            io.StringIO(checked(root, CENSUS).decode()), delimiter="\t"
        )
    }
    by_work = {r["doi"]: r for r in table(checked(root, BY_WORK))}
    coverage = {
        (r["source"], r["predicate"]): r for r in json.loads(checked(root, COVERAGE))["groups"]
    }
    rows = summarize(originals, med, owners, census, coverage, by_work)
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=rows[0], delimiter="\t", lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue().encode()


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=("pilot", "full"))
    cli.add_argument("--root", type=Path, required=True)
    cli.add_argument("--release-edges", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    pilot = run(args.root, args.release_edges, True)
    path = args.out / "pilot.tsv"
    if args.phase == "pilot":
        save_once(path, pilot)
        return
    require(path.read_bytes() == pilot, "Previously saved Wang control differs")
    save_once(args.out / "groups.tsv", run(args.root, args.release_edges, False))


if __name__ == "__main__":
    main()

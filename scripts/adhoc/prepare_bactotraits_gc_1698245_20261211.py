"""Prepare one local BactoTraits compendium/identifier case, December 11, 2026.

Start with the maintained one-occurrence citation lookup (including --bactotraits-root)
for 1698245. In --output/operator, stage ONE-MAINTAINED-LOOKUP.json and the
original packet's RECEIVED-INTAKES.sha256 (its digest is pinned as INTAKES).
Pass the local directory containing the 105 listed public intake files as
--returns. Run --pilot and reopen operator/physical-pilot.json before running
this helper with the same arguments and without --pilot. No network access.
"""

import argparse
import csv
import hashlib
import json
import re
from pathlib import Path

from bacdive_private_report_20261210 import publish
from bactotraits_native_citations_20261210 import PINS
from kg_microbe_curation.identity import occurrence_id
from lookup_release_bacdive_citations_20261209 import MEMBER, RELEASE, SCOPE, checked, digest

ORDINAL = 1698245
SOURCE = "infores:bactotraits"
PREDICATE = "biolink:has_attribute"
LOOKUP = "eaa49375110441a491150955d786acacb33cd4ffe27719af9e209651e68aae5a"
LEDGER = "d28bf60b3a5923617b272a5b64c47eb8ef0805ff14763c8e0a9c05d3e6c328ef"
GROUPS = "2412f59af5e251f815cb6798ca0792ebcd842f6227f686d5507f7941993bdb72"
INTAKES = "9048c8073d96e3723bbe065e022adea09c4673ef0f2fb1cd97993f5e95ed70fb"
SCHEDULE = "337811e0a39290b1aae0dc560d6d490457cafdeeda3f17c8d8d75f90f7bf55cb"
SKIPS = "340d4781523312f75e51c3e195e55df071ccf85d38ea1f2997551433818c6072"
QUEUE = "695a2ed06e164015162278e0800d456098856f034a428d69496d5d5e0c55b389"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def json_bytes(value):
    return (json.dumps(value, indent=2, sort_keys=True) + "\n").encode()


def select_lines(path, expected_hash, wanted):
    """Hash a whole member, preserving the exact requested physical lines and header."""
    hasher = hashlib.sha256()
    selected = {}
    with path.open("rb") as stream:
        header = stream.readline()
        hasher.update(header)
        for n, raw in enumerate(stream, 1):
            hasher.update(raw)
            if n in wanted:
                selected[n] = raw
    require(
        hasher.hexdigest() == expected_hash and selected.keys() == wanted,
        "Member or selected ordinals differ",
    )
    return header, selected


def as_fields(header, raw):
    return dict(
        zip(
            header.decode().rstrip("\r\n").split("\t"),
            raw.decode().rstrip("\r\n").split("\t"),
            strict=True,
        )
    )


def checked_identity(n, raw):
    sha = digest(raw)
    urn = occurrence_id(
        manifest_sha256=RELEASE,
        member="merged-kg_edges.tsv",
        member_sha256=MEMBER,
        row_number=n,
        row_sha256=sha,
    )
    return urn, sha


def native_sources(kg, report, manifest):
    native = report["bactotraits_native"]
    csv_path = "data/raw/BactoTraits_databaseV2_Jun2022.csv"
    raw_lines = checked(kg / csv_path, PINS[csv_path]).splitlines(keepends=True)
    header = next(csv.reader([raw_lines[2].decode("latin-1")], delimiter=";"))
    source = raw_lines[native["native_line"] - 1]
    values = next(csv.reader([source.decode("latin-1")], delimiter=";"))
    require(
        digest(source) == native["native_row_sha256"] and len(values) == len(header),
        "Native CSV row",
    )
    col = native["source_column_index"] - 1
    require(
        header[col].strip() == native["source_column"] == "GC_>66.3"
        and values[col] == native["source_value"] == "1"
        and values[1] == str(native["candidate_bacdive_id"]) == "16717",
        "Column or identity drift",
    )
    bins = [
        {"column_1_based": i + 1, "literal_header": name, "value": values[i]}
        for i, name in enumerate(header)
        if name.strip().startswith("GC_")
    ]
    require([cell["value"] for cell in bins] == ["0", "0", "0", "1"], "Four GC category flags")
    observation = dict(
        file=csv_path,
        file_sha256=PINS[csv_path],
        header_line=3,
        physical_line=native["native_line"],
        row_sha256=digest(source),
        columns=bins,
        strain_record_number=values[0],
        bacdive_id=values[1],
        collection_codes=values[2],
        genus=values[8],
        species=values[9],
        displayed_name=values[10],
    )

    prod_path = "data/transformed/bactotraits/edges.tsv"
    head, prod = select_lines(kg / prod_path, PINS[prod_path], {native["producer_line"] - 1})
    line = prod[native["producer_line"] - 1]
    require(digest(line) == native["producer_row_sha256"], "Producer row")
    producer = as_fields(head, line)
    require(
        producer["primary_knowledge_source"] == SOURCE
        and producer["predicate"] == PREDICATE
        and producer["publications"] == "",
        "Producer scope",
    )

    cross_path = "kg_microbe/transform_utils/bacdive/tmp/bacdive.tsv"
    cross_lines = checked(kg / cross_path, PINS[cross_path]).splitlines(keepends=True)
    ((number, link),) = [
        (number, line)
        for number, line in enumerate(cross_lines[1:], 2)
        if line.startswith(b"bacdive:16717\t")
    ]
    cross = as_fields(cross_lines[0], link)
    require(
        cross["ncbitaxon_id"] == producer["subject"] == "NCBITaxon:300852"
        and set(native["matching_native_deposits"]) == {"DSM 579", "ATCC 27634"}
        and native["matching_native_deposits"] == native["unique_matching_deposits"],
        "Crosswalk",
    )
    identity = dict(
        file=cross_path,
        file_sha256=PINS[cross_path],
        line=number,
        row_sha256=digest(link),
        fields={
            key: cross[key]
            for key in ("bacdive_id", "dsm_number", "culture_collection_number", "ncbitaxon_id")
        },
    )
    sheet_path = "data/raw/metpo_sheet.tsv"
    sheet = checked(kg / sheet_path, PINS[sheet_path]).splitlines(keepends=True)
    ((number, term),) = [
        (n, r) for n, r in enumerate(sheet[1:], 2) if r.startswith(b"METPO:1000432\t")
    ]
    definition = as_fields(sheet[0], term)
    require(
        definition["ID"] == producer["object"]
        and definition["bactotraits related synonym"] == native["source_column"],
        "Property mapping",
    )
    term_record = dict(
        file=sheet_path,
        file_sha256=PINS[sheet_path],
        line=number,
        row_sha256=digest(term),
        fields={
            k: definition[k]
            for k in (
                "ID",
                "label",
                "bactotraits related synonym",
                "Bactotraits synonym source",
                "range_min",
                "range_max",
                "equivalent_class_formula",
            )
        },
    )
    node_path = kg / "data/merged/20260929/merged-kg_nodes.tsv"
    node_header, nodes = select_lines(
        node_path, manifest["members"]["merged-kg_nodes.tsv"]["sha256"], {14595, 1469581}
    )
    require(
        {as_fields(node_header, raw)["id"] for raw in nodes.values()}
        == {producer["subject"], producer["object"]},
        "Endpoint identities",
    )
    return {
        "neutral/BACTOTRAITS-CELL.json": json_bytes(observation),
        "neutral/IDENTITY-CROSSWALK.json": json_bytes(identity),
        "neutral/PROPERTY-COLUMN.json": json_bytes(term_record),
        "neutral/PRODUCER.tsv": head + line,
        "neutral/ENDPOINTS.tsv": node_header + b"".join(nodes.values()),
    }, producer


def evidence_files(args):
    b, kg, out = args.root, args.kg, args.output
    canary = checked(out / "operator/ONE-MAINTAINED-LOOKUP.json", LOOKUP)
    report = json.loads(canary)
    require(
        report["ordinal"] == ORDINAL
        and report["scope_disposition"] == "eligible"
        and report["scope_manifest_sha256"] == SCOPE
        and report["bactotraits_native"]["disposition"] == "strain_and_property_bound",
        "Canary identity or scope",
    )
    merged = kg / "data/merged/20260929"
    manifest = json.loads(checked(merged / "manifest.json", RELEASE))
    census = checked(b / "task107-census-241-20261211/handoff/exact-732.tsv", LEDGER)
    ledger = {
        int(n): (u, s, role)
        for n, u, s, role in (line.split("\t") for line in census.decode().splitlines())
    }
    require(len(ledger) == 732 and ORDINAL not in ledger, "Census enrollment")
    wanted = {ORDINAL} if args.pilot else ledger.keys() | {ORDINAL}
    header, physical = select_lines(merged / "merged-kg_edges.tsv", MEMBER, wanted)
    urn, sha = checked_identity(ORDINAL, physical[ORDINAL])
    require((urn, sha) == (report["occurrence_id"], report["row_sha256"]), "Reopened pilot differs")
    proof = json_bytes(
        dict(
            ordinal=ORDINAL,
            occurrence_id=urn,
            row_sha256=sha,
            eligible=True,
            lookup_sha256=LOOKUP,
            release_sha256=RELEASE,
            member_sha256=MEMBER,
            scope_sha256=SCOPE,
        )
    )
    if args.pilot:
        return {"operator/physical-pilot.json": proof}
    require((out / "operator/physical-pilot.json").read_bytes() == proof, "Prior pilot readback")
    represented = []
    for n, (expected_urn, expected_sha, role) in ledger.items():
        require(
            checked_identity(n, physical[n]) == (expected_urn, expected_sha),
            f"Physical census row changed: {n}",
        )
        fields = as_fields(header, physical[n])
        if (fields["primary_knowledge_source"], fields["predicate"]) == (SOURCE, PREDICATE):
            represented.append((n, role))
    require(represented == [(8004, "historical_only")], "Dated represented set changed")
    base = json.loads(checked(b / "source-predicate-coverage-720-20261211/full.json", GROUPS))
    (group,) = [g for g in base["groups"] if (g["source"], g["predicate"]) == (SOURCE, PREDICATE)]
    require(
        base["scope_sha256"] == SCOPE and group["eligible"] == 7741 and group["historical"] == 1,
        "Denominator",
    )
    schedule = b / "pr410-task107-scheduling-261-20261211"
    intakes = checked(out / "operator/RECEIVED-INTAKES.sha256", INTAKES)
    for entry in intakes.decode().splitlines():
        expected, basename = entry.split("  ", 1)
        content = checked(args.returns / basename, expected)
        require(
            not re.search(rb"(?<![0-9])1698245(?![0-9])", content),
            "Earlier local case intake: " + basename,
        )
    exclusions = set(map(int, checked(schedule / "exclusions-736.txt", SCHEDULE).splitlines()))
    skips = set(map(int, checked(schedule / "skip-ordinals.txt", SKIPS).splitlines()))
    queued = (
        checked(b / "m1-recent-queued-ordinals-20261211/queued-targets.tsv", QUEUE)
        .decode()
        .splitlines()[1:]
    )
    require(
        len(exclusions) == 736
        and set(ledger) <= exclusions
        and ORDINAL not in exclusions | skips
        and all(line.split("\t")[0] != str(ORDINAL) for line in queued),
        "Dated allocation collision",
    )
    files, producer = native_sources(kg, report, manifest)
    case = as_fields(header, physical[ORDINAL])
    require(all(case[k] == v for k, v in producer.items()), "Release differs from producer")
    scope = dict(
        census_sha256=LEDGER,
        verified_physical_originals=732,
        represented_originals=represented,
        source_predicate_denominator_sha256=GROUPS,
        eligible=group["eligible"],
        authored=0,
        historical=1,
        reported_only=0,
        other_eligible=group["eligible"] - 1,
        schedule_736_sha256=SCHEDULE,
        skips_sha256=SKIPS,
        prior_queue_sha256=QUEUE,
        checked_local_intakes=len(intakes.splitlines()),
        checked_local_intake_manifest_sha256=INTAKES,
        local_evidence_scope="Dated M1 scheduling and case files; refresh live ownership at reservation.",
    )
    files.update(
        {
            "neutral/RELEASE.tsv": header + physical[ORDINAL],
            "neutral/LOCAL-SOURCE-SCOPE.md": NEUTRAL.encode(),
            "operator/ELIGIBILITY-AND-COVERAGE.json": json_bytes(scope),
            "operator/OPERATOR.md": OPERATOR.encode(),
            "operator/ONE-MAINTAINED-LOOKUP.json": canary,
            "operator/RECEIVED-INTAKES.sha256": intakes,
            "operator/physical-pilot.json": proof,
        }
    )
    return files


NEUTRAL = """# Local source extents

The release and BactoTraits producer use a taxon endpoint for Thermus thermophilus HB8. The June 2022 BactoTraits table reports four genomic G+C percentage bins for a strain record with two culture collection identifiers. BACTOTRAITS-CELL.json reproduces only the identity and four source cells. IDENTITY-CROSSWALK.json identifies the BacDive-to-taxid intermediate used to interpret the record. PROPERTY-COLUMN.json retains the source header, threshold convention and ontology expression as separate fields. The source table gives categorical flags. These materials carry no assembly-level calculation, numeric observation from an underlying paper or evidence of the exact historical executable invocation.

The producer publication field is empty. The source-sheet URL identifies the BactoTraits dataset. The cited local BacDive intermediate supplies an identity crosswalk. This neutral packet includes no external article or sequence.
"""
OPERATOR = """# Single ordinary candidate 1698245

The one-case maintained lookup and separate physical replay agreed before the full census was reopened. Source and predicate were compared on all 732 physical data rows. The sole represented original of this pair is historical 8004. This candidate is absent from the full ledger, the 736 scheduling exclusions, dated skip list, and earlier pending roster. The separate M1 public-intake check is bounded to local copies. Actual dispatch remains with the incumbent.

The reader bound source CSV row 7789, producer line 45447, BacDive record 16717, and NCBI Taxonomy identifier 300852. Its source_column_index is one-based. The maintained reader leaves direct BacDive G+C field references unchecked. Record-level bibliography in its operator report carries no automatic field or article-reading credit. The neutral evidence covers the compendium, database crosswalk, ontology sheet, release and producer only. The direct source header uses >66.3 and the retained ontology formula uses >=66.3. Both literals are preserved for the future assessor. No raw G+C, assembly or article reading is attributed by this packet. It adds zero assessments or formal credit.
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("root", "kg", "returns", "output"):
        parser.add_argument("--" + arg, type=Path, required=True)
    parser.add_argument("--pilot", action="store_true")
    args = parser.parse_args()
    files = evidence_files(args)
    if not args.pilot:
        for directory in ("neutral", "operator"):
            members = {k: v for k, v in files.items() if k.startswith(directory + "/")}
            files[directory.upper() + ".sha256"] = "".join(
                f"{digest(data)}  {name}\n" for name, data in sorted(members.items())
            ).encode()
        files["HANDOFF.sha256"] = "".join(
            f"{digest(data)}  {name}\n" for name, data in sorted(files.items())
        ).encode()
    for name, data in files.items():
        dest = args.output / name
        dest.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        publish(dest, data, allow_identical=True)


if __name__ == "__main__":
    main()

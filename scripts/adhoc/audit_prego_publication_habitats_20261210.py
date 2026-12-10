"""Trace September PREGO publication-class habitat rows to archived BioProject evidence.

Read protected source and release members and an independently verified DOI/PMID table.
Write a private physical-original audit, with the verified pilot required for the full run.
2026-12-10.
"""

import argparse
import gzip
import hashlib
import io
import json
import re
import tarfile
from collections import Counter, defaultdict
from pathlib import Path

import nonblind_six_axis_coverage_20261209 as core
from audit_rhea_release_inputs_20261210 import same_pilot
from audit_rhea_release_xrefs_20261210 import ATTEMPT, fields, identity
from kg_microbe_curation.identity import occurrence_id
from verify_native_local_assessment_delta_20261210 import publish

PILOT = 17609924
PILOT_SHA = "0042ff8a3f50808beaa181588becd16bd5e70cf9acbdf5d74964bbf4e0925bb4"
ARCHIVE = "annotated_genomes_isolates.tar.gz"
MEMBER = "database_pairs.tsv"
SOURCE_SHA = "fcd478e1b3ac6aa426152edc7c1d932763a3d08f0f57db8339ecf77e55c3bf71"
ARCHIVE_SHA = "fb14647bf704b2664a655ebfde6fa8b868556e57436ceb698ad3015a47772f8f"
SOURCE_BYTES = 8679648772
PRODUCER = "5facfa99257e5aa12ce5bc3810b8cfc4fa347d98f5256ad843fa887bda97aa24"
FINAL = "0543e86f90d0d5f837ead41c862e05802257c2ac7e47c866edb23bd439e49e59"
MED = "edc84b4c8743f496e5e3997d6c2ffc487aa28161fbfaf3a67fdd20ddd87eef01"
ELIGIBILITY = "38478abf54d3721032dfac40ab18029b4801f16c210c6370681c44d3ac91505c"
PMID_CELL = re.compile(r"PMID:[1-9][0-9]*(?: PMID:[1-9][0-9]*)*")
SOURCE_FIELDS = (
    "prego_source",
    "prego_evidence",
    "prego_score",
    "prego_direct_flag",
    "prego_evidence_url",
)


def run_authority(directory, finalizer, eligibility):
    member_path = "prego/annotated_genomes_isolates_extracted/" + MEMBER
    for name in ("raw-before.json", "raw-after.json"):
        scientific = json.loads(core.pinned(directory / name, ATTEMPT[name]))["scientific"]
        for path, expected, size in (
            ("prego/" + ARCHIVE, ARCHIVE_SHA, 281853744),
            (member_path, SOURCE_SHA, SOURCE_BYTES),
        ):
            item = scientific[path]
            core.require(
                item["sha256"] == expected
                and item["bytes"] == size
                and item["resolved"].endswith("/" + path),
                "Protected native input differs",
            )
    run = json.loads(core.pinned(directory / "run-receipt.json", ATTEMPT["run-receipt.json"]))
    (transform,) = (c for c in run["commands"] if c["argv"][1:4] == ["run", "kg", "transform"])
    log = core.pinned(directory / "transform.log", ATTEMPT["transform.log"]).split(b"\n")
    final = json.loads(core.pinned(finalizer, FINAL))
    core.require(
        transform["exit_code"] == 0
        and transform["log"]["sha256"] == ATTEMPT["transform.log"]
        and run["actual_producer_receipts"]["prego"]["source_finalization.json"]["sha256"] == FINAL
        and final["members"]["edges.tsv"]["sha256"] == PRODUCER
        and b"prego: starting" in log[1626]
        and b"annotated_genomes_isolates.tar.gz:" in log[1635]
        and b"edges.tsv: 237,745 rows" in log[1642],
        "Historical producer enrollment differs",
    )
    return json.loads(core.pinned(eligibility, ELIGIBILITY))["sources"]["infores:prego"]["eligible"]


def release_rows(directory, one, eligible):
    member = json.loads(core.pinned(directory / "manifest.json", core.MANIFEST))["members"][
        core.MEMBER
    ]
    digest = hashlib.sha256()
    selected, classes = [], Counter()
    with (directory / core.MEMBER).open("rb") as stream:
        raw_header = next(stream)
        digest.update(raw_header)
        header = raw_header.decode().rstrip().split("\t")
        for ordinal, raw in enumerate(stream, 1):
            digest.update(raw)
            if b"\tinfores:prego\t" in raw:
                cells = fields(raw, header)
                if cells["primary_knowledge_source"] == "infores:prego":
                    evidence_class = cells["prego_evidence_class"]
                    classes[evidence_class] += 1
                    if evidence_class == "publication" and (not one or ordinal == PILOT):
                        selected.append((ordinal, core.sha(raw), cells))
    core.require(
        ordinal == member["rows"]
        and digest.hexdigest() == core.MEMBER_SHA
        and sum(classes.values()) == eligible,
        "Release/eligible source population differs",
    )
    core.require(
        [sha for ordinal, sha, _ in selected if ordinal == PILOT] == [PILOT_SHA],
        "First original is missing or changed",
    )
    return selected, classes


def producer_rows(folder):
    stream = io.BytesIO(core.pinned(folder / "edges.tsv", PRODUCER))
    header = next(stream).decode().rstrip().split("\t")
    result = defaultdict(list)
    for line, raw in enumerate(stream, 2):
        cells = fields(raw, header)
        if cells["prego_evidence_class"] == "publication":
            result[identity(cells)].append([line, core.sha(raw)])
    return result


def source_key(cells):
    core.require(
        cells["prego_channel"] == "annotated_genomes_isolates"
        and cells["prego_source"] == "BioProject"
        and cells["predicate"] == "biolink:location_of"
        and cells["relation"] == "RO:0001015"
        and cells["subject"].startswith("BTO:")
        and cells["object"].startswith("NCBITaxon:")
        and cells["knowledge_level"] == "prediction"
        and cells["agent_type"] == "text_mining_agent"
        and not cells["publications"]
        and PMID_CELL.fullmatch(cells["prego_evidence"]),
        "Unexpected released publication evidence",
    )
    return (
        cells["subject"],
        cells["object"].removeprefix("NCBITaxon:"),
        *(cells[k] for k in SOURCE_FIELDS),
    )


def native_key(raw):
    first_type, first, second_type, second, *annotations = raw.decode().rstrip("\r\n").split("\t")
    core.require(len(annotations) == 5, "Wrong native arity")
    if (first_type, second_type) == ("-2", "-25"):
        return (second, first, *annotations), "canonical"
    if (first_type, second_type) == ("-25", "-2"):
        return (first, second, *annotations), "inverse"
    return None, None


def selected_lines(stream, wanted, expected_hash, block_size=4 * 1024 * 1024):
    """Inspect complete native lines containing the actual evidence prefix, including across blocks."""
    digest, tail, line_no = hashlib.sha256(), b"", 0
    found = defaultdict(lambda: {"canonical": [], "inverse": []})
    marker = b"\tPMID:"
    while chunk := stream.read(block_size):
        digest.update(chunk)
        block = tail + chunk
        end = block.rfind(b"\n") + 1
        tail, block = block[end:], block[:end]
        pos = 0
        while (hit := block.find(marker, pos)) >= 0:
            start = block.rfind(b"\n", pos, hit) + 1
            start = max(start, pos)
            finish = block.index(b"\n", hit) + 1
            line_no += block.count(b"\n", pos, start) + 1
            line = block[start:finish]
            if line.startswith((b"-2\t", b"-25\t")):
                key, role = native_key(line)
                if key in wanted:
                    found[key][role].append([line_no, core.sha(line)])
            pos = finish
        line_no += block.count(b"\n", pos)
    core.require(
        not tail and digest.hexdigest() == expected_hash, "Native source integrity differs"
    )
    return found


def archive_rows(path, wanted):
    with path.open("rb") as stream:
        core.require(
            hashlib.file_digest(stream, "sha256").hexdigest() == ARCHIVE_SHA,
            "Native archive changed",
        )
    with (
        gzip.open(path, "rb") as source,
        tarfile.open(fileobj=source, mode="r|", bufsize=1024 * 1024) as archive,
    ):
        member = next(iter(archive))
        core.require(
            member.name == MEMBER and member.isfile() and member.size == SOURCE_BYTES,
            "Wrong native member",
        )
        with archive.extractfile(member) as stream:
            rows = selected_lines(stream, wanted, SOURCE_SHA)
        core.require(archive.next() is None, "Unexpected extra archive member")
    return rows


def med_pairs(path):
    pairs = json.loads(gzip.decompress(core.pinned(path, MED)))["pairs"]
    result = defaultdict(list)
    for pair in pairs:
        result[pair["pmid"]].append(pair["doi"])
    return result


def describe(item, producer, sources, crosswalk):
    ordinal, digest, cells = item
    key = source_key(cells)
    native = sources.get(key, {"canonical": [], "inverse": []})
    lines = producer.get(identity(cells), [])
    core.require(lines, "Released populated fields have no matching producer row")
    pmids = [p.removeprefix("PMID:") for p in cells["prego_evidence"].split(" ")]
    return {
        "ordinal": ordinal,
        "row_sha256": digest,
        "occurrence_id": occurrence_id(
            manifest_sha256=core.MANIFEST,
            member=core.MEMBER,
            member_sha256=core.MEMBER_SHA,
            row_number=ordinal,
            row_sha256=digest,
        ),
        "published_fields": dict(identity(cells)),
        "standard_publications_cell": cells["publications"],
        "producer_lines": lines,
        "native_lines": native,
        "source_pmids": pmids,
        "registered_bacdive_med_pairs": {p: crosswalk.get(p, []) for p in dict.fromkeys(pmids)},
    }


def report(rows, classes, one):
    pmids = {p for row in rows for p in row["source_pmids"]}
    matched = {
        p: values
        for row in rows
        for p, values in row["registered_bacdive_med_pairs"].items()
        if values
    }
    return {
        "format": "edgemech-prego-publication-sources/v1",
        "phase": "one" if one else "full",
        "eligible_source_rows_by_evidence_class": classes,
        "sources": {
            "manifest": core.MANIFEST,
            "release": core.MEMBER_SHA,
            "producer": PRODUCER,
            "source_finalizer": FINAL,
            "historical_run": ATTEMPT,
            "eligible_source_census": ELIGIBILITY,
            "source_archive": ARCHIVE_SHA,
            "source_member": SOURCE_SHA,
            "bacdive_med_pairs": MED,
        },
        "selected": len(rows),
        "distinct_pmids": len(pmids),
        "pmid_cells_by_token_count": Counter(str(len(r["source_pmids"])) for r in rows),
        "rows_by_producer_multiplicity": Counter(str(len(r["producer_lines"])) for r in rows),
        "rows_by_native_multiplicity": {
            kind: Counter(str(len(r["native_lines"][kind])) for r in rows)
            for kind in ("canonical", "inverse")
        },
        "distinct_pmids_in_verified_bacdive_pairs": len(matched),
        "distinct_dois_in_verified_bacdive_pairs": len(
            {v for values in matched.values() for v in values}
        ),
        "originals_with_a_verified_bacdive_pair": sum(
            any(r["registered_bacdive_med_pairs"].values()) for r in rows
        ),
        "rows": rows,
        "new_individual_assessments": 0,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("release", "producer", "archive", "attempt", "med", "eligibility", "out"):
        parser.add_argument("--" + option, type=Path, required=True)
    phase = parser.add_mutually_exclusive_group(required=True)
    phase.add_argument("--one", action="store_true")
    phase.add_argument("--verified-pilot", type=Path)
    args = parser.parse_args()
    eligible = run_authority(
        args.attempt, args.producer / "source_finalization.json", args.eligibility
    )
    selected, classes = release_rows(args.release, args.one, eligible)
    producer = producer_rows(args.producer)
    native = archive_rows(args.archive, {source_key(cells) for _, _, cells in selected})
    crosswalk = med_pairs(args.med)
    rows = [describe(item, producer, native, crosswalk) for item in selected]
    result = report(rows, classes, args.one)
    (pilot,) = (r for r in rows if r["ordinal"] == PILOT)
    core.require(
        pilot["native_lines"]["canonical"] and pilot["producer_lines"],
        "Pilot failed the canonical native-to-release join",
    )
    if not args.one:
        core.require(
            producer.keys() == {identity(cells) for _, _, cells in selected},
            "The producer contains a publication assertion absent from the released population",
        )
        result["pilot_sha256"] = same_pilot(args.verified_pilot, report([pilot], classes, True))
    print(publish(args.release.resolve(), args.out.absolute(), result))


if __name__ == "__main__":
    main()

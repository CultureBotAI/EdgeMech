"""Append a checked zero-new-work case to a local citation index, #321, 2026-12-12.

Provide the two physical/authored cohorts, sealed predecessor citation directory,
the complete September release row with its header, the ordinary lookup and a
separately reviewed JSON source note. The caller checks
the note against the original public decision and field evidence. Its zero counts
are explicit inputs. The program produces sorted indexes and verifies each report.
"""

import argparse
import hashlib
import json
import os
import re
import tempfile
from pathlib import Path

from check_ordinary_census_successor import ledger, require, verify
from prepare_bacdive_citation_20261208 import save_once

# LF-inclusive header of the authenticated September merged-kg_edges.tsv.
RELEASE_HEADER_SHA256 = "38e530c8a3e72dfbc088628b1270528467df55f010bac09dce9c854155b6b844"
WORK_ID = re.compile(
    r"10\.\d{4,9}/|\b(?:PMID|PMCID)\s*:\s*\w|\bPMC\d+\b|"
    r"(?:pubmed\.ncbi\.nlm\.nih\.gov/|ncbi\.nlm\.nih\.gov/pubmed/)\d",
    re.I,
)


def check_release(projection, note):
    header, row = projection.read_bytes().splitlines(keepends=True)
    require(
        digest(header) == RELEASE_HEADER_SHA256 and digest(row) == note["row_sha256"],
        "Release header or physical row differs",
    )
    columns = dict(
        zip(
            header.decode().removesuffix("\n").split("\t"),
            row.decode().removesuffix("\n").split("\t"),
            strict=True,
        )
    )
    require(
        columns["primary_knowledge_source"] == note["primary_knowledge_source"],
        "Release source differs",
    )
    citation_columns = (
        "publications",
        "prego_evidence",
        "prego_evidence_url",
        "source_citation",
        "source_citation_base64",
    )
    require(
        not any(columns[key] for key in citation_columns)
        and not any(WORK_ID.search(value) for value in columns.values()),
        "Release contains citation data or a work identifier",
    )


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def encoded(value):
    return (json.dumps(value, indent=2, ensure_ascii=False, sort_keys=True) + "\n").encode()


def members(directory, expected_seal):
    seal = (directory / "HANDOFF.sha256").read_bytes()
    require(digest(seal) == expected_seal, "Predecessor seal differs")
    result = {}
    for line in seal.decode().splitlines():
        expected, name = line.split("  ", 1)
        path = (directory / name).resolve(strict=True)
        require(path.is_relative_to(directory) and name not in result, "Invalid sealed path")
        raw = path.read_bytes()
        require(digest(raw) == expected, "Predecessor member differs")
        result[name] = raw
    return result


def insert_line(lines, position, line):
    return b"".join([*lines[:position], line, *lines[position:]])


def run(args):
    root, previous, out = (path.resolve() for path in (args.root, args.previous, args.output))
    require(previous.parent == out.parent == root and out != previous, "Expected sibling packets")
    before = members(previous, args.predecessor_sha256)
    size = len(ledger(args.old[0], 4))
    authored = len(ledger(args.old[1], 3))
    old_index = previous / f"index-{size}.json"
    index = json.loads(before[old_index.name])
    old = index["originals"]
    note_raw = args.source_note.read_bytes()
    note = json.loads(note_raw)
    number = note["ordinal"]
    require(type(number) is int and type(note["task"]) is int, "Invalid case or task")
    require(
        all(
            type(note[key]) is int and note[key] == 0
            for key in ("new_direct_bindings", "new_doi_keys")
        ),
        "This adapter requires a separately checked zero-addition source note",
    )
    check_release(args.release, note)
    report_name = f"lookups/case-{number}.json"
    report = (out / report_name).read_bytes()
    lookup = json.loads(report)
    identity = {k: lookup[k] for k in ("ordinal", "occurrence_id", "row_sha256")}
    require(
        identity == {k: note[k] for k in identity} and digest(report) == note["lookup_sha256"],
        "Case/source/lookup identity differs",
    )
    require(
        lookup["scope_disposition"] == "eligible"
        and lookup["record_resolution"] == "no_explicit_locator"
        and all(
            lookup[k] == [] for k in ("release_locators", "unresolved_release_inputs", "strains")
        ),
        "Expected an eligible ordinary lookup with empty citation inputs",
    )
    ordinals = [r["ordinal"] for r in old]
    require(
        len(old) == size and ordinals == sorted(set(ordinals)) and number not in ordinals,
        "Expected a new ordinal and a sorted, unique predecessor",
    )
    entry = dict(
        **identity,
        historical_task=note["task"],
        census_role="authored",
        primary_knowledge_source=note["primary_knowledge_source"],
        report_group=f"task{note['task']}_authored_addition",
        mode="verified_ordinary_lookup",
        report_path=str((out / report_name).relative_to(root)),
        report_sha256=digest(report),
        record_resolution=lookup["record_resolution"],
        release_literal_identifiers=[],
        distinct_normalized_keys=[],
        distinct_normalized_keys_by_role={},
        raw_mention_incidences={},
    )
    position = sum(n < number for n in ordinals)
    index["originals"] = [*old[:position], entry, *old[position:]]
    index["additions"] = [dict(entry=entry, **note)]
    index[f"all_{size + 1}"] = index.pop(f"all_{size}")
    index[f"authored_{authored + 1}"] = index.pop(f"authored_{authored}")
    inputs = {
        "previous_seal": args.predecessor_sha256,
        "source_note": digest(note_raw),
        "ordinary_lookup": digest(report),
        "physical_and_authored": [digest(path.read_bytes()) for path in (*args.old, *args.new)],
    }
    index["input_manifest_sha256"] = digest(encoded(inputs))

    previous_table = before[f"index-{size}.tsv"].splitlines(keepends=True)
    columns = previous_table[0].decode().rstrip("\n").split("\t")

    def tsv(row):
        return ("\t".join(str(row[k]) for k in columns) + "\n").encode()

    require(previous_table[1:] == [tsv(row) for row in old], "Previous TSV and JSON index differ")

    def pin(row):
        return f"{row['report_sha256']}  {row['report_path']}\n".encode()

    require(
        before[f"reports-{size}.sha256"] == b"".join(map(pin, old)), "Previous report pins differ"
    )
    authored_table = before[f"case-index-{authored}.tsv"].splitlines(keepends=True)
    old_auth = [int(line.split(b"\t", 1)[0]) for line in authored_table[1:]]
    previous_authored = ledger(args.old[1], 3)
    require(old_auth == sorted(previous_authored), "Previous authored table differs")
    new_auth = sum(n < number for n in old_auth)
    auth_line = (
        f"{number}\t{entry['occurrence_id']}\t{entry['row_sha256']}\tTask{note['task']}\t"
        f"case-{number}.json\t{entry['report_sha256']}\n"
    ).encode()
    relative = []
    paths = {row["ordinal"]: (root / row["report_path"]).resolve() for row in old}
    for ordinal, line, authrow in zip(
        old_auth,
        before[f"resolved-{authored}-relative.sha256"].decode().splitlines(),
        authored_table[1:],
        strict=True,
    ):
        checksum, name = line.split("  ", 1)
        resolved = (previous / name).resolve(strict=True)
        fields = authrow.decode().rstrip("\n").split("\t")
        require(
            len(fields) == 6
            and fields[:3] == previous_authored[ordinal][0]
            and resolved == paths[ordinal]
            and resolved.is_relative_to(root)
            and digest(resolved.read_bytes()) == checksum == fields[-1],
            "Authored report identity or bytes differ",
        )
        relative.append(f"{checksum}  {os.path.relpath(resolved, out)}\n".encode())
    files = {
        f"index-{size + 1}.json": encoded(index),
        f"index-{size + 1}.tsv": insert_line(previous_table, position + 1, tsv(entry)),
        f"reports-{size + 1}.sha256": b"".join(map(pin, index["originals"])),
        f"case-index-{authored + 1}.tsv": insert_line(authored_table, new_auth + 1, auth_line),
        f"resolved-{authored + 1}-relative.sha256": insert_line(
            relative, new_auth, f"{digest(report)}  {report_name}\n".encode()
        ),
        "case-to-work.tsv": before["case-to-work.tsv"],
        "direct-counts.tsv": before["direct-counts.tsv"],
        "INPUT-MANIFEST.json": encoded(inputs),
        "SOURCE-ROLES.json": note_raw,
        report_name: report,
    }
    with tempfile.TemporaryDirectory(dir=out) as staging:
        candidate = Path(staging) / "index.json"
        candidate.write_bytes(files[f"index-{size + 1}.json"])
        verified = verify(root, number, [*args.old, old_index], [*args.new, candidate])
    files["VERIFICATION.json"] = encoded(verified)
    files["HANDOFF.sha256"] = "".join(
        f"{digest(raw)}  {name}\n" for name, raw in files.items()
    ).encode()
    for name, raw in files.items():
        path = out / name
        require(
            not path.is_symlink()
            and (not path.exists() or (path.is_file() and path.read_bytes() == raw)),
            f"Conflicting existing output {name}",
        )
    for name, raw in files.items():
        save_once(out / name, raw)
    print(json.dumps(verified, sort_keys=True))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for key in ("root", "previous", "output", "source-note", "release"):
        cli.add_argument("--" + key, type=Path, required=True)
    cli.add_argument("--predecessor-sha256", required=True)
    for key in ("old", "new"):
        cli.add_argument(
            "--" + key, nargs=2, type=Path, required=True, metavar=("EXACT", "AUTHORED")
        )
    run(cli.parse_args())

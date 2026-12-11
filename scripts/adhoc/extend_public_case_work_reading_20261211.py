"""Reconcile a frozen direct case–work ledger with scoped public reading receipts (2026-12-11).

The private recipe pins the baseline, physical identities, binding table, access
observations and their public sources. Outputs are local bibliographic metadata.
Run one named original and inspect its persistent TSV before requesting the full ledger.
"""

import argparse
import csv
import io
import json
import os
import re
from collections import Counter
from pathlib import Path

from index_public_field_work_reading_20261211 import (
    digest,
    json_bytes,
    local_member,
    pointer,
    read_checked,
    render_tsv,
    write_once,
)

HEADERS = [
    "ordinal",
    "occurrence_id",
    "row_sha256",
    "literal_doi",
    "doi",
    "personal_body",
    "personal_complete_abstract",
    "work_role",
    "assessor_extent",
    "preparer_extent",
    "m1_extent",
    "earlier_other_reader",
    "evidence",
]


def table(data):
    return csv.reader(io.StringIO(data.decode()), delimiter="\t")


def checked_status(node, fact, abstract=False):
    if fact is None:
        return "UNKNOWN"
    value = pointer(node, fact["pointer"])
    if json_bytes(value) != json_bytes(fact["expected"]):
        raise ValueError("Personal reading observation differs")
    field = fact["pointer"].rsplit("/", 1)[-1]
    if abstract:
        if field in {"M5_assessor_abstract_body_read", "m5_abstract_text_read"} and value is False:
            return "EXPLICITLY_UNREAD"
        if field == "abstract_characters" and type(value) is int and value == 0:
            return "EXPLICITLY_UNREAD"
        if field == "personal_complete_abstracts" and type(value) is int and value == 1:
            return "CONFIRMED_COMPLETE"
        if field == "article_abstracts_read" and type(value) is int and value == 1:
            return "READ_COMPLETENESS_UNESTABLISHED"
    else:
        if field in {"M5_assessor_article_body_read", "m5_article_body_read"} and value is False:
            return "EXPLICITLY_UNREAD"
        if field == "article_pages" and type(value) is int and value == 0:
            return "EXPLICITLY_UNREAD"
        if field in {"personal_article_bodies", "article_bodies_read_in_selected_part"}:
            if type(value) is int and value == 1:
                return "CONFIRMED_SELECTED_TEXT"
        if fact["pointer"] == "/assessor/actual_reading/publication" and isinstance(value, str):
            if re.fullmatch(
                r"Selected layout-text passages across PDF pages [1-9]\d*[–-][1-9]\d*, "
                r"including complete page [1-9]\d* layout text and selected page [1-9]\d* "
                r"word coordinates\. Pages [1-9]\d*, [1-9]\d* and [1-9]\d* were partial\.",
                value,
            ):
                return "CONFIRMED_SELECTED_TEXT"
    raise ValueError("Unsupported personal reading observation")


def new_access(note, docs, holdings):
    public = docs[note["source"]]
    case = pointer(public, note["case"])
    if json_bytes(pointer(case, note["ordinal_pointer"])) != json_bytes(note["ordinal"]):
        raise ValueError("Public case ordinal differs")
    body = checked_status(case, note["body"])
    abstract = checked_status(case, note["abstract"], abstract=True)
    proof = note.get("work_evidence")
    doi = note["doi"]
    if body.startswith("CONFIRMED") or abstract.startswith(("CONFIRMED", "READ_")):
        if not proof:
            raise ValueError("Positive reading lacks work identity")
    if proof:
        if "pdf_pointer" in proof:
            sha = pointer(case, proof["pdf_pointer"])
            held = holdings["resources"][doi]["m5"]
            if not any(r["kind"] == "pdf" and r["object_sha256"] == sha for r in held):
                raise ValueError("Case PDF is absent from the verified DOI records")
        elif "projection" in proof:
            doc = docs[proof["projection"]]
            if (
                json_bytes(doc["ordinal"]) != json_bytes(note["ordinal"])
                or doc["work"] != doi
                or json_bytes(doc["source_extent"]) != json_bytes(pointer(case, proof["extent"]))
            ):
                raise ValueError("Work-specific source projection differs")
        elif pointer(case, proof["doi_pointer"]).lower() != doi:
            raise ValueError("Public work DOI differs")
    for check in note.get("checks", []):
        if json_bytes(pointer(docs[check["source"]], check["path"])) != json_bytes(check["value"]):
            raise ValueError("Source qualification differs")
    return {
        "personal_body": body,
        "personal_complete_abstract": abstract,
        **{
            key: note[key]
            for key in ("work_role", "assessor_extent", "preparer_extent", "m1_extent")
        },
        "earlier_other_reader": "",
        "evidence": note["source"] + "#" + note["case"],
    }


def collect(recipe, read, selected):
    authored = {}
    for ordinal, occurrence, row_hash in table(read("authored")):
        if ordinal in authored:
            raise ValueError("Duplicate authored ordinal")
        authored[ordinal] = (occurrence, row_hash)
    inherited = {}
    for row in csv.DictReader(io.StringIO(read("baseline").decode()), delimiter="\t"):
        key = row["ordinal"], row["doi"]
        if key in inherited or authored[key[0]] != (row["occurrence_id"], row["row_sha256"]):
            raise ValueError("Predecessor identity differs")
        inherited[key] = row
    current = {}
    for ordinal, literal, doi in table(read("bindings")):
        key = ordinal, doi
        if key in current or ordinal not in authored or not literal or not doi:
            raise ValueError("Missing or duplicate binding")
        current[key] = literal

    notes = {(str(note["ordinal"]), note["doi"]): note for note in recipe["observations"]}
    if (
        len(notes) != len(recipe["observations"])
        or set(notes).intersection(inherited)
        or current.keys() != inherited.keys() | notes.keys()
    ):
        raise ValueError("Current work pairs differ from predecessor plus additions")
    controls = recipe["continuity"]
    for control in controls:
        key = str(control["ordinal"]), control["doi"]
        if key not in inherited or (selected and key[0] != selected):
            continue
        source = json.loads(read(control["source"]))
        for field in ("personal_body", "personal_complete_abstract"):
            if inherited[key][field] != control[field]:
                raise ValueError("Prior reading classification differs")
        for loc, expected in control["facts"]:
            if json_bytes(pointer(source, loc)) != json_bytes(expected):
                raise ValueError("Public continuity receipt differs")

    rows = []
    docs = {}
    for key, literal in current.items():
        ordinal, doi = key
        if selected and ordinal != selected:
            continue
        if key in inherited:
            old = inherited[key]
            access = {
                k: old[k]
                for k in (
                    "personal_body",
                    "personal_complete_abstract",
                    "work_role",
                    "assessor_extent",
                )
            }
            access.update(
                preparer_extent="See earlier_other_reader if attributed",
                m1_extent="See earlier_other_reader if attributed",
                earlier_other_reader=old["other_reader"],
                evidence="baseline",
            )
        else:
            note = notes[key]
            names = {note["source"], *(c["source"] for c in note.get("checks", []))}
            if "projection" in note.get("work_evidence", {}):
                names.add(note["work_evidence"]["projection"])
            names.add("holdings")
            for name in names - docs.keys():
                docs[name] = json.loads(read(name))
            access = new_access(note, docs, docs["holdings"])
        urn, row_hash = authored[ordinal]
        rows.append(
            dict(
                ordinal=ordinal,
                occurrence_id=urn,
                row_sha256=row_hash,
                literal_doi=literal,
                doi=doi,
                **access,
            )
        )
    if not rows:
        raise ValueError("No case–work pairs")
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("base", "public", "recipe", "out"):
        parser.add_argument("--" + key, required=True, type=Path)
    parser.add_argument("--recipe-sha256", required=True)
    parser.add_argument("phase", choices=("pilot", "full"))
    args = parser.parse_args()
    recipe = json.loads(read_checked(args.recipe, args.recipe_sha256))
    roots = {"base": args.base, "public": args.public}

    def read(name):
        pin = recipe["inputs"][name]
        return read_checked(local_member(roots[pin["root"]], pin["path"]), pin["sha256"])

    os.umask(0o077)
    args.out.mkdir(mode=0o700, parents=True, exist_ok=True)
    control = str(recipe["pilot_ordinal"])
    pilot = collect(recipe, read, control)
    pilot_data = render_tsv(pilot, HEADERS)
    pilot_file = args.out / "pilot.tsv"
    if args.phase == "pilot":
        write_once(pilot_file, pilot_data)
        return
    if pilot_file.read_bytes() != pilot_data:
        raise ValueError("Persisted pilot does not replay")
    rows = collect(recipe, read, None)
    if [r for r in rows if r["ordinal"] == control] != pilot:
        raise ValueError("Control differs in full projection")
    data = render_tsv(rows, HEADERS)
    summary = {
        "authored": len(list(table(read("authored")))),
        "case_work_pairs": len(rows),
        "direct_originals": len({r["ordinal"] for r in rows}),
        "literal_dois": len({r["literal_doi"] for r in rows}),
        "acquisition_works": len({r["doi"] for r in rows}),
        "personal_body": dict(Counter(r["personal_body"] for r in rows)),
        "personal_complete_abstract": dict(Counter(r["personal_complete_abstract"] for r in rows)),
        "receipt_recipe_sha256": args.recipe_sha256,
        "table_sha256": digest(data),
        "pilot_sha256": digest(pilot_data),
    }
    write_once(args.out / "case-work.tsv", data)
    write_once(args.out / "summary.json", json_bytes(summary))


if __name__ == "__main__":
    main()

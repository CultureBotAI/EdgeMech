"""Replay one kit's PAL well at one KG revision against two complete kit releases.

Inputs: #584's private roster, the authenticated raw BacDive download and served
kit JSONs. Outputs: native physical TSVs and a private per-original receipt.
Assay-metadata #27–30, 2026-12-10. No scientific credit.
"""

import argparse
import csv
import io
import json
import os
import subprocess
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))
import replay_opposing_well_cohort_20261210 as prior  # noqa: E402

require, checked, digest = prior.require, prior.checked, prior.digest
ROSTER = "021c0d4e7ccb8fe706ffb2e54cc6d14725f570b25fb761d63ad1d1e80297967d"
ACCEPTED_CANARY = "1594a89bf21de3bb99039886814e70a6492886eaba1636ef26181543237dcc20"
KIT = "API coryne"
WELL = "kgmicrobe.assay:API_coryne_PAL"
BASE = "0f849cc4be5f8a18154794203ab53f068ae6ec8c1ec8b5e7624a226ab589b64e"
CANDIDATE = "82c6709fd25ee437fb02a4556af578723197dbaa6973af569874abe574c4a03b"
OLD = {"EC:4.3.1.24", "GO:0004664"}
NEW = {"EC:3.1.3.1", "GO:0004035"}
ARMS = ("base", "candidate", "without-pal", "direct")
CODE = prior.replay.REPAIR


@dataclass(frozen=True)
class Panel:
    attribution: str
    raw_key: str
    well: str
    cohort_size: int
    base: str
    candidate: str
    accepted_canary: str


CORYNE = Panel("API Coryne", KIT, WELL, 112, BASE, CANDIDATE, ACCEPTED_CANARY)
NH = Panel(
    "API NH",
    "API NH",
    "kgmicrobe.assay:API_NH_PAL",
    58,
    CANDIDATE,
    "0a69e57a3765c8a6603c3b7fa4b0c36fe6d412d410feceaed5dbc81ac3c7b0e0",
    "c06df59ca7fbb4fdcefcdf22ffc9727626daf217367e9c0d4701700e3315d6bb",
)
PANELS = {"coryne": CORYNE, "nh": NH}


def selected_panels(data, kit):
    return [p for p in data["panels"] if p["attributed_panel"] == kit.attribution]


def ref_tokens(value):
    return value if isinstance(value, list) else [value]


def project(record, row, kit=CORYNE):
    require(record["General"]["BacDive-ID"] == row["bacdive_id"], "Raw identity differs")
    index = row["raw_record_index"]
    fields = record["Physiology and metabolism"]
    panel = fields[kit.raw_key]
    (evidence,) = selected_panels(row, kit)
    require(evidence["matched_keys"] == [kit.raw_key], "Ambiguous raw kit name")
    container = isinstance(panel, list)
    instances = []
    for i, (well, reported) in enumerate(
        zip(prior.items(panel), evidence["instances"], strict=True)
    ):
        pointer = f"/{index}/Physiology and metabolism/{kit.raw_key}" + (
            f"/{i}" if container else ""
        )
        require(reported["pointer"] == pointer and isinstance(well, dict), "Panel locator differs")
        (pal,) = reported["fields"]
        require(
            pal["field"] == "PAL"
            and pal["pointer"] == pointer + "/PAL"
            and pal["raw"] == well["PAL"]
            and well["PAL"] in prior.SIGNS,
            "PAL differs",
        )
        tokens = reported["references"]["tokens"]
        rawrefs = ref_tokens(well["@ref"])
        require(rawrefs == [x["raw"] for x in tokens], "Panel reference differs")
        instances.append({"pointer": pointer, "sign": well["PAL"], "owners": rawrefs})
    enzymes = [
        e for e in prior.items(fields.get("enzymes")) if "EC:" + str(e.get("ec")) in OLD | NEW
    ]
    annotations = [
        a for a in row["automatic_annotations"] if a["attributed_panel"] == kit.attribution
    ]
    require(annotations, "Missing attributed automatic entry")
    for annotation in annotations:
        position = int(annotation["enzyme_pointer"].rsplit("/", 1)[1])
        actual = prior.items(fields["enzymes"])[position]
        require(
            actual in enzymes
            and annotation["enzyme_pointer"]
            == f"/{index}/Physiology and metabolism/enzymes/{position}"
            and actual["activity"] == annotation["activity"] == row["original_ec"]["sign"]
            and actual["ec"] == annotation["ec"]
            and ref_tokens(actual["@ref"])
            == [t["raw"] for t in annotation["references"]["tokens"]],
            "Explicit enzyme entry differs",
        )
    owners = {str(v) for inst in instances for v in inst["owners"]}
    for e in enzymes:
        owners.update(str(v) for v in ref_tokens(e["@ref"]))
    references = [ref for ref in record["Reference"] if str(ref.get("@id")) in owners]
    require({str(r["@id"]) for r in references} == owners, "Missing source reference")
    view = {
        "General": {"BacDive-ID": row["bacdive_id"]},
        "Physiology and metabolism": {kit.raw_key: panel, "enzymes": enzymes},
        "Reference": references,
    }
    witness = {
        "ordinal": row["original_ec"]["ordinal"],
        "occurrence_id": row["original_ec"]["occurrence_id"],
        "row_sha256": row["original_ec"]["row_sha256"],
        "original_ec_sign": row["original_ec"]["sign"],
        "matching_automatic_annotations": annotations,
        "bacdive_id": row["bacdive_id"],
        "raw_record_index": index,
        "raw_panel_container": "list" if container else "object",
        "physical_instances": instances,
        "source_view_sha256": digest(prior.encoded(view)),
    }
    return view, witness


def select(roster, raw, phase, kit):
    rows = [r for r in json.loads(checked(roster, ROSTER))["records"] if selected_panels(r, kit)]
    rows.sort(key=lambda r: r["raw_record_index"])
    require(
        len(rows)
        == len({r["raw_record_index"] for r in rows})
        == len({r["bacdive_id"] for r in rows})
        == len({r["original_ec"]["occurrence_id"] for r in rows})
        == kit.cohort_size
        and all(r["original_ec"]["scope"] == "eligible" for r in rows),
        "Wrong original selection",
    )
    if phase == "canary":
        # A list-valued source is currently skipped by the frozen producer.
        # The first dictionary exercises the signed well as well as the kit definition.
        rows = [
            next(
                r
                for r in rows
                if selected_panels(r, kit)[0]["instances"][0]["pointer"]
                == f"/{r['raw_record_index']}/Physiology and metabolism/{kit.raw_key}"
            )
        ]
    by_index = {r["raw_record_index"]: r for r in rows}
    selected = [
        project(record, by_index[i], kit) for i, record in prior.iter_records(raw) if i in by_index
    ]
    require(len(selected) == len(rows), "Incomplete raw scan")
    return selected


def native(args, panel):
    kit = json.loads(checked(args.kit, panel.base if args.arm == "base" else panel.candidate))
    records = json.load(sys.stdin)
    for record in records:
        fields = record["Physiology and metabolism"]
        if args.arm == "direct":
            del fields[panel.raw_key]
        elif args.arm == "without-pal":
            for instance in prior.items(fields[panel.raw_key]):
                del instance["PAL"]
    args.out.mkdir(mode=0o700)
    prior.replay.run_native_records(
        SimpleNamespace(kg_code=args.kg_code, kg_data=args.kg_data, kg_revision=CODE, out=args.out),
        kit,
        records,
    )


def read_table(path, name):
    raw = (path / "transformed/bacdive" / f"{name}.tsv").read_bytes()
    header, *rows = raw.splitlines(keepends=True)
    return (header, Counter(rows)), {
        "rows": len(rows),
        "multiset_sha256": digest(header + b"".join(sorted(rows))),
    }


def parse_line(header, line):
    cols = header.decode().rstrip("\r\n").split("\t")
    vals = next(csv.reader(io.StringIO(line.decode()), delimiter="\t"))
    return dict(zip(cols, vals, strict=True))


def observations(table, well):
    header, rows = table
    result = defaultdict(set)
    targets = OLD | NEW | {well}
    for line, n in rows.items():
        row = parse_line(header, line)
        if row["subject"].startswith(prior.PREFIX) and row["object"] in targets:
            bid = int(row["subject"].removeprefix(prior.PREFIX))
            require(
                n == 1
                and row["primary_knowledge_source"] == "infores:bacdive"
                and f"https://bacdive.dsmz.de/strain/{bid}" in row["publications"].split("|"),
                "Unexpected duplicate or source attribution",
            )
            result[bid].add((row["object"], row["predicate"]))
    return result


def compare(out, witnesses, panel=CORYNE):
    tables, observations_by_arm, graphs = {}, {}, {}
    for arm in ARMS:
        tables[arm], graphs[arm] = {}, {}
        for name in ("nodes", "edges"):
            tables[arm][name], graphs[arm][name] = read_table(out / arm, name)
        observations_by_arm[arm] = observations(tables[arm]["edges"], panel.well)
    strata = Counter()
    well = panel.well
    expected_removed = [(well, "MICRO:0001206", target) for target in OLD]
    expected_added = [(well, "MICRO:0001206", target) for target in NEW]
    for witness in witnesses:
        bid = witness["bacdive_id"]
        outputs = {arm: observations_by_arm[arm][bid] for arm in ARMS}
        require(all(obj in OLD | NEW for obj, _ in outputs["direct"]), "Unexpected direct control")
        controls = outputs["without-pal"]
        observed_signs = {s for obj, s in outputs["candidate"] if obj == well}
        require(not any(obj == well for obj, s in controls), "Control retained selected well")
        expected = {prior.SIGNS[x["sign"]] for x in witness["physical_instances"]}
        expected = expected if witness["raw_panel_container"] == "object" else set()
        require(observed_signs == expected, "Producer handled this physical shape differently")
        for arm, targets in (("base", OLD), ("candidate", NEW)):
            require(
                outputs[arm] == controls | {(t, s) for t in targets | {well} for s in expected},
                "Unexpected per-strain signed output",
            )
        witness["native_target_rows"] = {
            arm: sorted(map(list, pairs)) for arm, pairs in outputs.items()
        }
        subject = prior.PREFIX + str(bid)
        expected_removed.extend(
            (subject, pred, obj) for obj, pred in outputs["base"] - outputs["candidate"]
        )
        expected_added.extend(
            (subject, pred, obj) for obj, pred in outputs["candidate"] - outputs["base"]
        )
        strata["emitted_signed_well" if observed_signs else "skipped_source_container"] += 1
    changes = {
        "edges": prior.checked_changes(
            tables["base"]["edges"], tables["candidate"]["edges"], expected_removed, expected_added
        ),
        "nodes": prior.checked_changes(
            tables["base"]["nodes"], tables["candidate"]["nodes"], [(well,)], [(well,)]
        ),
    }
    before, after = (tables[arm]["nodes"][1] for arm in ("base", "candidate"))
    header = tables["base"]["nodes"][0]
    old_node, new_node = [
        parse_line(header, next(iter(delta))) for delta in (before - after, after - before)
    ]
    require(
        {key for key in old_node if old_node[key] != new_node[key]} == {"name", "description"}
        and new_node["category"] == old_node["category"] == "biolink:Procedure",
        "Unexpected changed PAL node columns",
    )
    return {"graphs": graphs, "changes": changes, "strain_outcomes": dict(strata)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    run, worker = sub.add_parser("compare"), sub.add_parser("native")
    for cmd in (run, worker):
        cmd.add_argument("--panel", choices=PANELS, default="coryne")
        for name in ("kg-data", "kg-code", "out"):
            cmd.add_argument("--" + name, required=True, type=lambda s: Path(s).resolve())
    worker.add_argument("--arm", required=True, choices=ARMS)
    worker.add_argument("--kit", type=Path, required=True)
    for name in ("roster", "base-kit", "candidate-kit"):
        run.add_argument("--" + name, required=True, type=Path)
    run.add_argument("--phase", required=True, choices=("canary", "full"))
    run.add_argument("--accepted-canary", type=Path)
    run.add_argument("--canary-sha256")
    args = parser.parse_args()
    panel = PANELS[args.panel]
    os.umask(0o077)
    if args.command == "native":
        return native(args, panel)
    pilot = None
    if args.phase == "full":
        require(
            args.accepted_canary and args.canary_sha256 == panel.accepted_canary,
            "Provide the independently accepted complete canary and its pin",
        )
        pilot = json.loads(checked(args.accepted_canary, panel.accepted_canary))
    selected = select(
        args.roster, args.kg_data / "data/raw/bacdive_strains.json", args.phase, panel
    )
    records, witnesses = map(list, zip(*selected, strict=True))
    serialized = prior.encoded(records)
    args.out.mkdir(mode=0o700)
    for arm in ARMS:
        subprocess.run(
            [
                sys.executable,
                "-I",
                "-B",
                __file__,
                "native",
                "--panel",
                args.panel,
                "--kg-data",
                args.kg_data,
                "--kg-code",
                args.kg_code,
                "--arm",
                arm,
                "--out",
                args.out / arm,
                "--kit",
                args.base_kit if arm == "base" else args.candidate_kit,
            ],
            input=serialized,
            check=True,
        )
    comparison = compare(args.out, witnesses, panel)
    if args.phase == "canary":
        require(
            comparison["strain_outcomes"] == {"emitted_signed_well": 1},
            "Pilot did not emit its signed well",
        )
    source = {
        "kg_revision": CODE,
        "roster": ROSTER,
        "raw": prior.replay.RAW,
        "base_kit": panel.base,
        "candidate_kit": panel.candidate,
    }
    if pilot:
        (pilot_member,) = pilot["originals"]
        require(
            pilot["source"] == source and pilot_member in witnesses,
            "Independent pilot differs in cohort",
        )
    result = {
        "phase": args.phase,
        "source": source,
        "selected_source_sha256": digest(serialized),
        "originals": witnesses,
        **comparison,
        "release_admission": 0,
        "scientific_credit": 0,
    }
    encoded = prior.encoded(result)
    path = args.out / "result.json"
    prior.save_once(path, encoded)
    prior.replay.read_private(path, encoded)
    print(digest(encoded))


if __name__ == "__main__":
    main()

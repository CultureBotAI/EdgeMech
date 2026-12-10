"""Replay the two opposing BacDive API ZYM wells for the frozen #573 roster, 2026-12-10.

Read the pinned original and complete kit sources. Run one native process per
producer/kit arm, then compare physical table multisets and save a private receipt.
"""

import argparse
import csv
import gzip
import io
import json
import os
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))
import replay_opposed_bacdive_wells_20261210 as single  # noqa: E402
from compare_valine_assay_replays_20261210 import checked_changes  # noqa: E402
from prepare_bacdive_citation_20261208 import encoded, save_once  # noqa: E402
from verify_bacdive_citation_sidecars_20261208 import iter_records  # noqa: E402

replay = single.replay
require, digest, checked = replay.previous.require, replay.previous.digest, replay.previous.checked
QUEUE = "bee110a5cddcb403d0d5e32d00978807093c4fcaed04a604eb929b9e0b171411"
CANARY = 140730
KIT = "API zym"
ALK, NAP = single.WELLS[0], single.WELLS[2]
W2, W12 = single.ASSAYS[0], single.ASSAYS[2]
EC, GO = single.EC, single.GO
SIGNS = {"+": single.POS, "-": single.NEG}
ROLE = {W2: "well_2", W12: "well_12", EC: "ec", GO: "go"}
PREFIX = "kgmicrobe.strain:bacdive_"
HEADER = "38e530c8a3e72dfbc088628b1270528467df55f010bac09dce9c854155b6b844"


def items(value):
    return value if isinstance(value, list) else [value] if isinstance(value, dict) else []


def source_projection(record, original):
    bid = original["bacdive_id"]
    require(record["General"]["BacDive-ID"] == bid, "Wrong original/index join")
    fields = record["Physiology and metabolism"]
    panel = fields[KIT]
    signs = {o["role"]: o["sign"] for o in original["occurrences"] if o["role"].startswith("well_")}
    require(
        len(original["occurrences"]) == 6
        and signs == {"well_2": panel[ALK], "well_12": panel[NAP]}
        and set(signs.values()) == set(SIGNS),
        "Wrong original well pair",
    )
    (owner,) = original["panel_references"]
    require(owner["status"] == "unique" and owner["raw"] == panel["@ref"], "Wrong panel owner")
    (candidate,) = owner["candidates"]
    ref_rows = record["Reference"]
    parent = ref_rows[int(candidate["pointer"].rsplit("/", 1)[1])]
    owner_ids = panel["@ref"] if isinstance(panel["@ref"], list) else [panel["@ref"]]
    require(
        parent["@id"] == candidate["raw_id"] and str(parent["@id"]) in {str(r) for r in owner_ids},
        "Wrong raw reference entry",
    )
    enzymes = [e for e in items(fields.get("enzymes")) if e.get("ec") == "3.1.3.1"]
    ids = {
        str(r)
        for e in enzymes
        for r in (e["@ref"] if isinstance(e.get("@ref"), list) else [e.get("@ref")])
    }
    refs = [e for e in ref_rows if e is parent or str(e.get("@id")) in ids]
    view = {
        "General": {"BacDive-ID": bid},
        "Physiology and metabolism": {
            KIT: {"@ref": panel["@ref"], ALK: panel[ALK], NAP: panel[NAP]},
            "enzymes": enzymes,
        },
        "Reference": refs,
    }
    return view


def select(queue, raw, phase):
    original_rows = json.loads(gzip.decompress(checked(queue, QUEUE)))["records"]
    require(
        len(original_rows) == len({r["bacdive_id"] for r in original_rows}) == 3206,
        "Unexpected #573 cohort",
    )
    selection = {
        r["raw_record_index"]: r
        for r in original_rows
        if phase == "full" or r["bacdive_id"] == CANARY
    }
    require(len(selection) == (3206 if phase == "full" else 1), "Wrong original index cardinality")
    views = []
    for index, record in iter_records(raw):
        if index in selection:
            views.append(source_projection(record, selection[index]))
    require(len(views) == len(selection), "Incomplete raw input")
    return list(selection.values()), views


def verify_kit(doc, arm):
    expected = {(KIT, ALK), (KIT, NAP)} if arm in ("september", "parent-old") else {(KIT, ALK)}
    for key, value in (("ec_number", "3.1.3.1"), ("go_terms", GO)):
        suppliers = {
            (kit["kit_name"], w["name"])
            for kit in doc["api_kits"]
            for w in kit["wells"]
            if w.get("type", [])[:1] == ["enzyme"] and value in (w.get(key) or [])
        }
        require(suppliers == expected, "Kit contains another molecular source or a changed well")


def worker(args):
    revision, kit_sha = single.ARMS[args.arm]
    doc = json.loads(checked(args.kit, kit_sha))
    verify_kit(doc, args.arm)
    records = json.load(sys.stdin)
    if args.arm == "fixed-direct":
        for record in records:
            del record["Physiology and metabolism"][KIT]
    args.out.mkdir(mode=0o700)
    replay.run_native_records(
        SimpleNamespace(
            kg_code=args.kg_code, kg_data=args.kg_data, kg_revision=revision, out=args.out
        ),
        doc,
        records,
    )


def read_arm(directory, members, released_header=None):
    tables, graph, observed = {}, {}, defaultdict(Counter)
    exact = Counter()
    for kind in ("nodes", "edges"):
        raw = (directory / "transformed/bacdive" / f"{kind}.tsv").read_bytes()
        header, *lines = raw.splitlines(keepends=True)
        tables[kind] = header, Counter(lines)
        graph[kind] = {
            "rows": len(lines),
            "sorted_rows_sha256": digest(header + b"".join(sorted(lines))),
        }
        if kind == "edges":
            for row in csv.DictReader(io.StringIO(raw.decode()), delimiter="\t"):
                subject = row["subject"]
                if not subject.startswith(PREFIX):
                    continue
                bid = int(subject.removeprefix(PREFIX))
                require(
                    bid in members
                    and row["object"] in ROLE
                    and row["primary_knowledge_source"] == "infores:bacdive"
                    and row["knowledge_level"] == "observation"
                    and "https://bacdive.dsmz.de/strain/" + str(bid)
                    in row["publications"].split("|"),
                    "Unexpected source or unselected native strain output",
                )
                observed[bid][(row["object"], row["predicate"])] += 1
                if released_header is not None:
                    raw_row = (
                        "\t".join(row.get(col, "") for col in released_header) + "\n"
                    ).encode()
                    matches = [
                        o
                        for o in members[bid]["occurrences"]
                        if o["role"] == ROLE[row["object"]] and SIGNS[o["sign"]] == row["predicate"]
                    ]
                    require(len(matches) == 1, "Physical native row has no unique release identity")
                    exact["match" if digest(raw_row) == matches[0]["row_sha256"] else "differ"] += 1
    if released_header is not None:
        graph["merged_september_row_digests"] = dict(exact)
    return tables, graph, observed


def assess(directory, originals, records, released_header):
    members = {r["bacdive_id"]: r for r in originals}
    tables, graph, obs = {}, {}, {}
    for arm in single.ARMS:
        tables[arm], graph[arm], obs[arm] = read_arm(
            directory / arm, members, released_header if arm == "september" else None
        )
    removed = [(W12, "MICRO:0001206", target) for target in (EC, GO)]
    restored = []
    group_counts = Counter()
    witness = {}
    for record in records:
        bid = record["General"]["BacDive-ID"]
        source = record["Physiology and metabolism"]
        panel = source[KIT]
        alk, nap = SIGNS[panel[ALK]], SIGNS[panel[NAP]]
        subject = PREFIX + str(bid)
        both = {(EC, alk), (EC, nap), (GO, alk), (GO, nap), (W2, alk), (W12, nap)}
        direct = set(obs["fixed-direct"][bid])
        require(all(obj == EC for obj, pred in direct), "Unexpected non-EC direct route")
        candidate = {(EC, alk), (GO, alk), (W2, alk), (W12, nap)} | direct
        require(
            obs["september"][bid] == Counter(both)
            and obs["parent-old"][bid] == Counter(both)
            and obs["fixed-new"][bid] == Counter(candidate)
            and obs["parent-new"][bid] == Counter(candidate - {(W12, nap)})
            and obs["fixed-direct"][bid] == Counter(direct),
            "Unexpected native identities or multiplicity",
        )
        require(
            {(o["role"], SIGNS[o["sign"]]) for o in members[bid]["occurrences"]}
            == {(ROLE[obj], pred) for obj, pred in both}
            and all(o["scope"] == "eligible" for o in members[bid]["occurrences"]),
            "Wrong September roster",
        )
        key = (panel[ALK], (EC, nap) in direct)
        group_counts[key] += 1
        restored.append((subject, nap, W12))
        removed.extend([(subject, nap, W12), (subject, nap, GO)])
        if (EC, nap) not in direct:
            removed.append((subject, nap, EC))
        if bid == CANARY:
            original = members[bid]
            witness = {
                "bacdive_id": bid,
                "raw_record_index": original["raw_record_index"],
                "source_projection": record,
                "occurrences": original["occurrences"],
                "panel_references": original["panel_references"],
                "record_doi_mentions": original["record_doi_mentions"],
                "native": {arm: sorted(list(key) for key in obs[arm][bid]) for arm in obs},
            }
    deltas = {}
    for name, old, new, minus, plus in (
        ("kit_23_to_25", "parent-old", "parent-new", removed, []),
        ("producer_2158", "parent-new", "fixed-new", [], restored),
    ):
        deltas[name] = {
            "edges": checked_changes(tables[old]["edges"], tables[new]["edges"], minus, plus),
            "nodes": checked_changes(tables[old]["nodes"], tables[new]["nodes"], [], []),
        }
    return {
        "native_output": graph,
        "multiset_differences": deltas,
        "h12": witness,
        "strata": [
            {"alkaline_well": sign, "opposite_ec_from_enzyme_array": alt, "records": count}
            for (sign, alt), count in sorted(group_counts.items())
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    main_parser, native = sub.add_parser("compare"), sub.add_parser("native")
    for p in (main_parser, native):
        for key in ("kg-data", "out"):
            p.add_argument("--" + key, type=lambda s: Path(s).resolve(), required=True)
    native.add_argument("--arm", choices=single.ARMS, required=True)
    for key in ("kg-code", "kit"):
        native.add_argument("--" + key, type=lambda s: Path(s).resolve(), required=True)
    main_parser.add_argument("--phase", choices=("canary", "full"), required=True)
    main_parser.add_argument("--accepted-canary", type=Path)
    main_parser.add_argument("--canary-sha256")
    for key in ("queue", "historical", "parent", "fixed", "base-kit", "kit-23", "kit-25"):
        main_parser.add_argument("--" + key, type=lambda s: Path(s).resolve(), required=True)
    args = parser.parse_args()
    os.umask(0o077)
    if args.command == "native":
        return worker(args)
    pilot = None
    if args.phase == "full":
        require(
            args.accepted_canary and args.canary_sha256,
            "Full replay requires the accepted pilot and digest",
        )
        pilot = json.loads(checked(args.accepted_canary, args.canary_sha256))
        require(
            pilot["records"] == 1
            and pilot["h12"]["bacdive_id"] == CANARY
            and pilot["native_output"]["september"]["merged_september_row_digests"] == {"match": 6},
            "Expected genuine single-original-strain pilot with six original physical row matches",
        )
    with (args.kg_data / "data/merged/20260929/merged-kg_edges.tsv").open("rb") as handle:
        header_bytes = handle.readline()
    require(digest(header_bytes) == HEADER, "Unexpected September merged header")
    header = header_bytes.decode().rstrip("\r\n").split("\t")
    args.out.mkdir(mode=0o700)
    originals, records = select(
        args.queue, args.kg_data / "data/raw/bacdive_strains.json", args.phase
    )
    serialized = encoded(records)
    codes = {
        replay.previous.KG_REV: args.historical,
        replay.CURRENT: args.parent,
        replay.REPAIR: args.fixed,
    }
    kits = {
        replay.previous.BASE_SHA: args.base_kit,
        single.PARENT_KIT: args.kit_23,
        single.NEW_KIT: args.kit_25,
    }
    for arm, (revision, kit_sha) in single.ARMS.items():
        subprocess.run(
            [
                sys.executable,
                "-I",
                "-B",
                __file__,
                "native",
                "--arm",
                arm,
                "--kg-code",
                codes[revision],
                "--kg-data",
                args.kg_data,
                "--kit",
                kits[kit_sha],
                "--out",
                args.out / arm,
            ],
            input=serialized,
            check=True,
        )
    decision = assess(args.out, originals, records, header)
    if pilot:
        require(
            pilot["h12"] == decision["h12"], "Full native replay changed the separate H-12 pilot"
        )
    output = {
        "source": {
            "queue_sha256": QUEUE,
            "bacdive_sha256": replay.RAW,
            "selected_projection_sha256": digest(serialized),
            "arms": single.ARMS,
        },
        "records": len(originals),
        "eligible_originals": 6 * len(originals),
        **decision,
        "scientific_credit": 0,
        "release_admission": 0,
    }
    result = encoded(output)
    path = args.out / "result.json"
    save_once(path, result)
    replay.read_private(path, result)
    print(digest(result))


if __name__ == "__main__":
    main()

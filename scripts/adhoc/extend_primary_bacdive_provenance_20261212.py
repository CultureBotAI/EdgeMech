"""Extend the 759-census BacDive provenance inventory, EdgeMech #321, 2026-12-12.

Compare the frozen physical and citation ledgers with retained mapping bytes.
Save one private control before the full projection; preserve the seven prior gaps.
"""

import argparse
import csv
import io
import json
from pathlib import Path

from extend_task105_physical_census_20261211 import save_packet
from nonblind_six_axis_coverage_20261209 import pinned, private_readback, require, sha
from prepare_bacdive_citation_20261208 import encoded, save_once

PRIOR = "primary-bacdive-provenance-759-20261212"
CENSUS = "task154-census-273-20261212"
CIT = "task154-citation-attachment-273-20261212"
CASES = (7611, 7614, 7625)
LABEL = "infores:bacdive"
PINS = {
    PRIOR + "/HANDOFF.sha256": "c051f92fd953e04e69bafb5eaddb506fffb66293fbe7f9d7fa12f3aac98ec2f2",
    CENSUS + "/HANDOFF.sha256": "dbc474d32adc8df05495b68c2759f47ba75b76c9cd757192d173422c4cbf30d9",
    CIT + "/HANDOFF.sha256": "c06cfaf2f6dd9044a0703def8b3bfa26fd4d81bdaee1a1a67e5938271dfaa170",
    "bacdive-ec-input-catalogue-20261211/full.json": "27f7d19da17c67ac816b230f97465d20680d9e5423dce701393c1651926a464c",
    "residual-48-own-source-20261210/source/mappings.tsv": "f39e9753fe2879877b2cba51c9896f44515f3a5785e790deb0d0bd5ca02c9379",
}


def indexed(blob, ncols):
    result = {}
    for line in blob.decode().splitlines():
        fields = line.split("\t")
        ordinal = int(fields[0])
        require(len(fields) == ncols and ordinal not in result, "Repeated original or unexpected columns")
        result[ordinal] = fields
    return result


def receipt(root, n, ledger, physical, case, mappings, lines):
    entry, roles = case["entry"], case["citation_roles"]
    report = json.loads(pinned(root / entry["report_path"], entry["report_sha256"]))
    packet = root / "remaining-ec-input-source-packets-20261211" / "v2" / str(n) / "neutral/SOURCE.json"
    neutral = json.loads(pinned(packet, case["neutral_member_sha256"]["neutral/SOURCE.json"]))
    identity = [str(n), neutral["occurrence_id"], neutral["release"]["row_sha256"]]
    require(ledger[:5] == identity + [LABEL, "authored"] and physical == identity + ["authored"]
            and ledger[7:] == [entry["report_path"], entry["report_sha256"]], "Different citation or physical ownership")
    for obj in (entry, report, mappings):
        require([str(obj["ordinal"]), obj["occurrence_id"], obj["row_sha256"]] == identity, "Different source original")
    require(neutral["ordinal"] == n == neutral["release"]["ordinal"] and mappings["eligible"] is True
            and sha(neutral["release"]["row"].encode()) == identity[2], "Different physical control")
    producer = neutral["producer"]
    require(mappings["producer"] == [{"ordinal": producer["ordinal"], "sha256": producer["row_sha256"]}]
            and producer["physical_line"] == roles["producer_line"] == producer["ordinal"] + 1
            and sha(producer["row"].encode()) == roles["producer_row_sha256"] == producer["row_sha256"],
            "Different admitted producer")
    positions = roles["compiled_positions"]
    for source_rows in (neutral["immediate_compiled_mapping"], mappings["mappings"]):
        require([{k: pos[k] for k in ("line", "sha256")} for pos in source_rows] == positions,
                "Different compiled positions")
    require(positions and len({p["line"] for p in positions}) == len(positions)
            and roles["compiled_source_sha256"] == neutral["source_pins"]["mapping"] == sha(lines),
            "Different compiled source member")
    source_lines = lines.splitlines(keepends=True)
    for pos in positions:
        require(1 < pos["line"] <= len(source_lines) and sha(source_lines[pos["line"]-1]) == pos["sha256"],
                "Different compiled source row bytes")
    bib, = roles["master_bibliographies"]
    master, = neutral["rhea_v141_context"]
    ids = bib["ordered_pubmed_ids"]
    require(master["master"] == bib["master"] and bib["citation_property"] == "http://rdf.rhea-db.org/citation"
            and master["record"][bib["citation_property"]] == ["http://rdf.ncbi.nlm.nih.gov/pubmed/"+u for u in ids]
            and len(ids) == len(set(ids)) and roles["dated_literal_same_item_readback"] ==
            {u: "NO_LITERAL_SAME_ITEM_DOI" for u in ids}, "Different master bibliography positions")
    require(roles["field_owned_compiled_doi"] == roles["field_owned_compiled_pmid"] == []
            and roles["release_publications"] == roles["producer_publications"] == ""
            and case["new_field_bindings"] == case["scientific_reviews_added_by_index"] == 0,
            "Different immediate source role or increment")
    return {"ordinal": n, "occurrence_id": identity[1], "row_sha256": identity[2],
            "report_path": ledger[7], "report_sha256": ledger[8], "neutral_sha256": case["neutral_member_sha256"]["neutral/SOURCE.json"],
            "producer_line": roles["producer_line"], "producer_row_sha256": roles["producer_row_sha256"],
            "compiled_positions": positions, "master_bibliography": bib, "dated_same_item_doi_matches": 0}


def run(args):
    root, out = args.root, args.out
    pins = PINS.copy()
    for dirname in (PRIOR, CENSUS, CIT):
        manifest = pinned(root / dirname / "HANDOFF.sha256", pins[dirname + "/HANDOFF.sha256"])
        for line in manifest.decode().splitlines():
            token, name = line.split("  ")
            pins[f"{dirname}/{name}"] = token

    def read(name):
        return pinned(root / name, pins[name])

    physical = indexed(read(CENSUS + "/handoff/exact-764.tsv"), 4)
    authored = indexed(read(CENSUS + "/handoff/authored-273.tsv"), 3)
    header, raw = read(CIT + "/index-764.tsv").split(b"\n", 1)
    require(header.split(b"\t") == b"ordinal occurrence_id row_sha256 primary_knowledge_source census_role report_group record_resolution report_path report_sha256".split(),
            "Different citation index columns")
    ledger = indexed(raw, 9)
    require(len(physical) == len(ledger) == 764 and ledger.keys() == physical.keys()
            and len(authored) == 273, "Different current census")
    roles = {r["entry"]["ordinal"]: r for r in json.loads(read(CIT + "/SOURCE-ROLES.json"))}
    mapped = {r["ordinal"]: r for r in json.loads(read("bacdive-ec-input-catalogue-20261211/full.json"))["rows"]}
    lines = read("residual-48-own-source-20261210/source/mappings.tsv")

    def one(n):
        require(authored[n] == physical[n][:3], "Different authored projection")
        return receipt(root, n, ledger[n], physical[n], roles[n], mapped[n], lines)

    pilot = encoded(one(CASES[0]))
    control = out / "pilot-7611.json"
    if args.phase == "pilot":
        save_once(control, pilot)
        private_readback(control, pilot)
        return
    require(args.pilot_sha256 and pinned(control, args.pilot_sha256) == pilot, "Different saved control")
    checked = [one(n) for n in CASES]
    require(checked[0] == json.loads(pilot), "Control changed")
    for n, row in ledger.items():
        require(physical[n] == row[:3]+[row[4]], "Different physical identity or role")
    primary = [row for row in ledger.values() if row[3] == LABEL]
    prior = read(PRIOR + "/primary-759.tsv")
    recovered = "".join("\t".join(row)+"\n" for row in primary if int(row[0]) not in CASES).encode()
    require(recovered == prior, "Previous primary rows changed")
    reports = "".join(f"{r[8]}  {r[7]}\n" for r in primary).encode()
    for r in primary:
        pinned(root / r[7], r[8])
    gaps = read(PRIOR + "/remaining-seven.tsv")
    missing = indexed(gaps, 3)
    require(len(missing) == 7 and all(physical[n] == row+["historical_only"] and ledger[n][3] == LABEL
            for n, row in missing.items()), "Different historical exclusions")
    counts, = [r for r in csv.DictReader(io.StringIO(read(CIT + "/sources-764.tsv").decode()), delimiter="\t")
               if r["primary_knowledge_source"] == LABEL]
    total = len(primary)
    eligible = int(counts["eligible"])
    require(total == int(counts["documented_or_reported"])
            and eligible - total == int(counts["outside_documented_or_reported"]), "Different denominator")
    summary = {"source": LABEL, "census": len(physical), "authored_census": len(authored), "eligible": eligible,
               "enrolled_primary": total, "outside_enrolled_primary": eligible-total,
               "with_field_or_compiler_position": total-len(missing), "unresolved_historical": len(missing),
               "source_counts": counts, "added": checked, "new_doi_assignments": 0, "new_assessments": 0}
    projected = "".join("\t".join(r)+"\n" for r in primary).encode()
    save_packet(out, {"pilot-7611.json": pilot, "summary.json": encoded(summary), "primary-764.tsv": projected,
                      "remaining-seven.tsv": gaps, "reports-277.sha256": reports, "input-seals.json": encoded(PINS)})


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("phase", choices=("pilot", "full"))
    p.add_argument("root", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--pilot-sha256")
    run(p.parse_args())

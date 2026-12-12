"""Bind Task153 source, public return and physical-pilot bytes for the private census.

EdgeMech #321, 2026-12-12. Read the sealed predecessor and original neutral
packet from the dated evidence root and save the contract for the stock join.
"""

import argparse
import json
from pathlib import Path

from nonblind_six_axis_coverage_20261209 import pinned, require, sha
from prepare_bacdive_citation_20261208 import save_once

PILOT = "3164b8d334c098c6277d49119744c8d00e6410a6ceb8f208254b2a74e8ce6e4d"
PRIOR = "c795878902f249148c7aab15c38036123033e1bd2f47dd3979e0eab15f9d5220"
RETURN = "7601e83b0540c1b4364659bbab5a79ad2260cff4741c2f459bf7911fc15bc2ab"
PACKET = "6eec62994c9e3b2009f192d131cbe32b8542d5e382e0ac8061472694f2aed321"


def prepare(root, owner_path, out):
    packet = root / "assay-glycerol-reagent-2906461-20261211"
    owner = json.loads(pinned(owner_path, RETURN))
    case = owner["case"]
    pilot, = json.loads(pinned(out / "physical-pilot.json", PILOT))["rows"]
    pinned(root / "task151-census-268-20261212/HANDOFF.sha256", PRIOR)
    require(case["original"] == pilot["ordinal"] == 2906461 and pilot["eligible"] is True
            and case["occurrence"] == pilot["occurrence_id"] and case["release_row_sha256"] == pilot["row_sha256"],
            "Independent physical and public identities differ")
    seal = pinned(packet / "HANDOFF.sha256", PACKET)
    inputs = {}
    for line in seal.decode().splitlines():
        digest, name = line.split("  ")
        raw = pinned(packet / name, digest)
        if name.startswith("neutral/"):
            inputs[Path(name).name] = {"sha256": digest, "bytes": len(raw)}
    require(len(inputs) == 11 and case["case_handoff_sha256"] == PACKET, "Incorrect input scope")
    work = out / "workflow"
    contract = dict(task=153, ordinal=2906461, public_return_profile="selected_source_runtime",
                    primary_knowledge_source="infores:assay-metadata", previous_exact=759, previous_authored=268,
                    predecessor_seal_sha256=PRIOR, public_final_sha256=RETURN, physical_pilot_sha256=PILOT,
                    private_note_sha256=sha((work / "operator-readback.md").read_bytes()),
                    neutral_release_filename="RELEASE.tsv", source_packet_sha256=PACKET,
                    source_roles=case["source_roles"], reading_attribution=case["source_extent_by_reader"],
                    neutral_files=inputs)
    data = (json.dumps(contract, indent=2) + "\n").encode()
    save_once(work / "enrollment-contract.json", data)
    print(sha(data))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "owner-return", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    prepare(args.root, args.owner_return, args.out)

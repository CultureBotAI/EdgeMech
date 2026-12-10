"""Attach dated history and source strain identity to the private cached-body intake, 2026-12-10."""

import argparse
import json
from pathlib import Path

from cached_bacdive_shape_queue_20261210 import CANARY_SHA, digest, encoded, private_read, save_once
from verify_bacdive_citation_sidecars_20261208 import RAW_SHA, iter_records, nested_entries

FULL = "5aa53d1c6960b5c6b9f61aecdc842ad5f14a1e62998ee28fc60dae2bbc963b1c"
SOURCES = {
    "historical": ("historical-source-time-224/full.json",
                   "261f06ef982376c50c948b5351f3ce865dc39c359a27ce854487656e48eedbd9"),
    "taxonomy": ("taxonomy-cache-review/named-full.json",
                 "9bcb1bcbdc068d4c6976960e9b395decf92e35222bd782d7b43784d29d59a20a"),
    "substrates": ("alpha-glucosidase-7526/history-alone/two-case-historical.json",
                   "dc2f299477cc46180d6c845db3c59365d92ff669f9c798b72d91f57b68781ed5"),
    "assembly": ("assembly-crosswalk-8143194/history-only.json",
                 "5aa2b18e65eb4c16a36a5ce58db1bb9e68d168620346db458f1c0226d7f19abb"),
    "authored85": ("authored-source-coverage-20261210/full.json",
                   "084d9eb552ad4f882ca082b8b05233571b690ee73cf4b5e4f9afd30c2095e8ce"),
    "task29": ("m5-native-task28-29-roster-20261210/full-post595.json",
               "2f7cff68530e9dd31e157bb97062423ad2d37fb00cecc0db65c5fbe1bd0cc28b"),
    "ten": ("m5-prospective-calibration-213-readonly/package215-02-identity-only.txt",
            "874fe809111c44fa6cb69b696b0c699bceba1f9b259571f235a4d5cfb9fc74d2"),
}


def screen_ids(root):
    data = {}
    for key, (path, sha) in SOURCES.items():
        raw = (root / path).read_bytes()
        if digest(raw) != sha:
            raise ValueError(f"Unexpected history source {key}")
        data[key] = raw.decode().splitlines() if key == "ten" else json.loads(raw)
    rows = [r["occurrence_id"] for r in data["historical"]["rows"] if r["eligible"]]
    rows.extend(r["occurrence_id"] for r in data["taxonomy"]["rows"]
                if r["individual_producer_review"] is not None)
    rows.extend(r["release_occurrence_id"] for r in data["substrates"]["rows"])
    rows.append(data["assembly"]["original"]["occurrence_id"])
    authored = {r["occurrence_id"] for key in ("authored85", "task29") for r in data[key]["rows"]}
    if len(set(rows)) != 488 or len(authored) != 112 or len(set(data["ten"])) != 10:
        raise ValueError("Unexpected historical membership")
    return {"historical_488": set(rows), "authored_112": authored, "frozen_ten": set(data["ten"])}


def screen(root, raw, queue):
    ids = screen_ids(root)
    result = []
    wanted = {}
    for c in queue["cases"]:
        f = c["field"]
        index, = f["raw_record_indices"]
        wanted.setdefault(index, []).append(c)
    for i, record in iter_records(raw):
        if i not in wanted:
            continue
        for c in wanted.pop(i):
            f = c["field"]
            if f["bacdive_id"] != record["General"]["BacDive-ID"]:
                raise ValueError("Source strain identity differs")
            names = [{"pointer": path, "species": values.get("species"),
                      "strain_designation": values.get("strain designation"),
                      "type_strain": values.get("type strain")}
                     for path, values in nested_entries(record, "Name and taxonomic classification", f"/{i}")]
            matches = [label for label, members in ids.items() if f["occurrence_id"] in members]
            result.append({"ordinal": f["row_number"], "occurrence_id": f["occurrence_id"],
                           "row_sha256": f["row_sha256"], "bacdive_id": f["bacdive_id"],
                           "raw_index": i, "names": names, "qualifying": c["qualifying"],
                           "cached_papers": c["cached_papers"], "prior_matches": matches})
    if wanted:
        raise ValueError("Missing original strain")
    return sorted(result, key=lambda item: item["ordinal"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--raw", type=Path, required=True)
    parser.add_argument("--queue", type=Path, required=True)
    parser.add_argument("--verified-screen-canary", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    raw = private_read(args.queue)
    sha = digest(raw)
    expected = FULL if args.verified_screen_canary else CANARY_SHA
    if sha != expected:
        raise ValueError("Supply the expected private queue")
    canary = None
    if args.verified_screen_canary:
        pilot_data = private_read(args.verified_screen_canary)
        if digest(pilot_data) != SCREEN_CANARY:
            raise ValueError("Use the approved screening pilot")
        canary = json.loads(pilot_data)
    rows = screen(args.root, args.raw, json.loads(raw))
    if canary and not all(r in rows for r in canary["rows"]):
        raise ValueError("Screening pilot differs")
    result = {"queue_sha256": sha, "raw_sha256": RAW_SHA, "sources": {k: v[1] for k, v in SOURCES.items()},
              "rows": rows, "qualifying_outside_named_prior_sets": sum(r["qualifying"] and not r["prior_matches"]
                                                                        for r in rows),
              "native_reservations_checked": False, "review_credit": 0}
    payload = encoded(result)
    save_once(args.out, payload)
    if private_read(args.out) != payload:
        raise ValueError("Saved screening result differs")
    print(digest(payload))


SCREEN_CANARY = "423d5e2fe55dae1cf36fb20017ebda64a32043a359871f1a0d9e56ee2db06bc3"

if __name__ == "__main__":
    main()

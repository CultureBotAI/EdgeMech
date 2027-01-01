"""Check Task134's census successor against saved case-level field evidence.

Inputs are two citation-index TSVs and the individual or grouped JSON source
attachments. Emits JSON on stdout for a private handoff, 2026-12-11.
"""

import argparse
import csv
import hashlib
import io
import json
from pathlib import Path

# Expected bytes from the independently sealed Task105 and Task126 indexes and
# source handoffs. The directories may differ between M1 and M5.
PREVIOUS_INDEX = "b1cdfa345bda202de312410091f380cb78809d31465765dc992bd73423e127df"
CURRENT_INDEX = "7b83e954ce6ec347ab64d4036000490b0b0158b5e1ba838795839f951b1bb7ca"
SOURCE_HASHES = {
    "5a383274668bd72c64a3bd70ff0e8350e2ba4d6c91f2ecda79bb56b5b9791ab7",  # Task126
    "d833069b0e19dd929950c22aa6392719eb3d2438cb02f0adc46e465943c2cdd6",  # Task116
    "a5d611cc33b39294a5bc3f491f0b6a4a94c88816c8590e0413de164f53cad8f8",  # Task110
    "6e3273d49202871e0e6976439a7eb6c5865bf81b89dd277c03b26b21376e76e1",  # Task112
    "a8c3326ef6a130ed596f516fb639ea98c4b79f02e21c39652c2b70d09351b0d7",  # Task111
    "bb257394aa307d5ab4e67384317a7aeea3c056c552f1eb81d284157c1488fb45",  # Task84
    "1f0bf1ae3e2037345b3e1cd14d1426b836e4b0a1f255b936340ad14e189e568e",  # Task120
    "9d0694f73421afc7256b91da65df1e3470a3e26921d03390e0498cfaf9627056",  # Task107
}


def verified_bytes(path, expected_digests):
    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if digest not in expected_digests:
        raise ValueError(f"Unexpected digest for {path}: {digest}")
    return raw, digest


def identity(row):
    return int(row["ordinal"]), row["occurrence_id"], row["row_sha256"]


def census(path, expected_digest):
    raw, _ = verified_bytes(path, {expected_digest})
    rows = list(csv.DictReader(io.StringIO(raw.decode("utf-8")), delimiter="\t"))
    result = {identity(row): row for row in rows}
    if len({key[0] for key in result}) != len(rows):
        raise ValueError(f"Duplicate ordinal in {path}")
    return result


def field_evidence(attachment):
    if "citation_roles" in attachment:
        roles = attachment["citation_roles"]
        return {
            "field_pointer": roles["field_pointer"],
            "reference_id": roles.get("immediate_reference_id"),
            "reference_pointer": roles.get("immediate_reference_item"),
            "article_dois": roles["direct_article_dois"],
        }
    # The Task107 precursor stored its direct-field binding as a TSV-shaped list.
    binding = attachment["immediate_bacdive_field_binding"]
    if (int(binding[0]), *binding[1:3]) != identity(attachment["entry"]):
        raise ValueError("Task107 binding and attachment identities differ")
    return {
        "field_pointer": binding[4],
        "reference_id": binding[6],
        "reference_pointer": binding[5],
        "article_dois": [binding[7]],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("previous", type=Path)
    parser.add_argument("current", type=Path)
    parser.add_argument("attachments", type=Path, nargs="+")
    parser.add_argument("--only-ordinal", type=int)
    args = parser.parse_args()
    previous = census(args.previous, PREVIOUS_INDEX)
    current = census(args.current, CURRENT_INDEX)
    for key, old in previous.items():
        new = current[key]
        for column in ("primary_knowledge_source", "census_role", "report_sha256"):
            if old[column] != new[column]:
                raise ValueError(f"Predecessor differs for {key} at {column}")
    added = {
        key for key, row in current.items()
        if key not in previous and row["primary_knowledge_source"] == "infores:bacdive"
    }
    if args.only_ordinal is not None:
        added = {key for key in added if key[0] == args.only_ordinal}
        if len(added) != 1:
            raise ValueError("Canary must identify one new primary BacDive original")

    evidence = {}
    for path in args.attachments:
        raw, attachment_digest = verified_bytes(path, SOURCE_HASHES)
        items = json.loads(raw)
        for item in items if isinstance(items, list) else [items]:
            entry = item["entry"]
            key = identity(entry)
            if key not in added:
                continue
            if key in evidence:
                raise ValueError(f"Duplicate source attachment for {key}")
            for column in ("primary_knowledge_source", "census_role", "report_sha256"):
                if entry[column] != current[key][column]:
                    raise ValueError(f"Source attachment differs for {key} at {column}")
            field = field_evidence(item)
            if not field["field_pointer"].startswith("/"):
                raise ValueError(f"No native field pointer for {key}")
            if field["article_dois"] and not (field["reference_id"] and field["reference_pointer"]):
                raise ValueError(f"Article without a field-specific reference for {key}")
            evidence[key] = {
                "ordinal": key[0], "occurrence_id": key[1], "row_sha256": key[2],
                "report_sha256": entry["report_sha256"], "census_role": entry["census_role"],
                "attachment": f"{path.parent.name}/{path.name}",
                "attachment_sha256": attachment_digest, **field,
            }
    if added != evidence.keys():
        raise ValueError(f"Missing source evidence for {sorted(added - evidence.keys())}")
    print(json.dumps({
        "previous_census": len(previous), "current_census": len(current),
        "previous_primary_bacdive": sum(r["primary_knowledge_source"] == "infores:bacdive" for r in previous.values()),
        "current_primary_bacdive": sum(r["primary_knowledge_source"] == "infores:bacdive" for r in current.values()),
        "source_rows": [evidence[key] for key in sorted(evidence)],
    }, indent=2))


if __name__ == "__main__":
    main()

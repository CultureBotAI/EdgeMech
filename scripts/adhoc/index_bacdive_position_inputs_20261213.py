"""Read sealed planner inputs for the release-wide BacDive work index, 2026-12-13.

The inputs JSON pins a physical census, work roster, effective PMID assignments
and frozen native item inventory. Return the indexer's keys, census and record roles.
"""

import gzip
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from join_portable_doi_census_20261211 import tsv_rows
from verify_bacdive_med_completeness_20261210 import checked_file, require

NATIVE_ITEMS_SHA = "6bdb20085dac1d41e56597451589bdbd24e27739f8eb94f0545da36157286be6"


def physical_entries(blob):
    entries = []
    occurrences = set()
    previous = 0
    for line in blob.decode().splitlines():
        number, urn, row_hash, role = line.split("\t")
        ordinal = int(number)
        require(ordinal > previous and urn not in occurrences
                and re.fullmatch(r"urn:kg-microbe:occurrence:v1:[0-9a-f]{64}", urn)
                and re.fullmatch(r"[0-9a-f]{64}", row_hash)
                and role in {"historical_only", "authored", "authored_and_historical",
                             "reported_only", "m1_only_six_axis"}, "Invalid physical ledger")
        occurrences.add(urn)
        previous = ordinal
        entries.append({"ordinal": ordinal, "occurrence_id": urn, "row_sha256": row_hash})
    require(entries, "Empty physical ledger")
    return entries


def position_roles(works, items, native):
    by_pointer = {row["item"]: row for row in native}
    require(len(native) == len(by_pointer), "Duplicate native item")
    counts = Counter()
    external = defaultdict(set)
    assigned = {}
    for item in items:
        pointer, role, pmid = item["item_pointer"], item["native_role"], item["pmid"]
        original = by_pointer.pop(pointer, None)
        require(original and original["pmids"] == [pmid] and original["source_role"] == role
                and original["bacdive_id"] == int(item["v11_bacdive_id"]), "Native item differs")
        if key := item["v11_effective_doi"]:
            require(role in {"reference", "bibliography"} and assigned.setdefault(pmid, key) == key,
                    "Conflicting PMID assignment")
            counts[key, role] += 1
            record = "/" + pointer.split("/")[1]
            external[record].add((key, f"record_pmid_only_{role}"))
    require(not by_pointer, "Incomplete native item table")

    keys = []
    used_pointers = {r["item"] for r in native}
    for work in works:
        key = work["doi"]
        keys.append(key)
        for role, field in (("reference", "v11_pmid_only_numbered_reference_items"),
                            ("bibliography", "v11_pmid_only_bibliography_items")):
            require(counts.pop((key, role), 0) == int(work[field]), "Work/item counts differ")
        pointer, pmid = work["numbered_title_pointer"], work["numbered_title_attributed_pmid"]
        if int(work["numbered_title_items"]):
            require(int(work["numbered_title_items"]) == 1 and pmid.isdecimal()
                    and re.fullmatch(r"/\d+/Reference/\d+", pointer) and pointer not in used_pointers
                    and assigned.setdefault(pmid, key) == key, "Invalid numbered-title attribution")
            used_pointers.add(pointer)
            external[pointer.rsplit("/", 2)[0]].add((key, "record_numbered_title"))
        else:
            require(not pointer and not pmid, "Unexpected numbered-title metadata")
    require(not counts and keys and keys == sorted(set(keys)), "Unexpected or duplicate work key")
    return keys, external


def position_inputs(root, contract_path, sha):
    root = root.resolve(strict=True)
    pins = json.loads(checked_file(root / contract_path, sha))

    def member(name):
        path = (root / Path(pins[name]["path"])).resolve(strict=True)
        require(path.is_relative_to(root), f"{name} resolves outside the evidence root")
        return checked_file(path, pins[name]["sha256"])

    require(pins["pmid_inventory"]["sha256"] == NATIVE_ITEMS_SHA, "Unexpected native inventory")
    native = json.loads(gzip.decompress(member("pmid_inventory")))["rows"]
    keys, external = position_roles(tsv_rows(member("roster")), tsv_rows(member("pmid_items")), native)
    return keys, physical_entries(member("ledger")), external

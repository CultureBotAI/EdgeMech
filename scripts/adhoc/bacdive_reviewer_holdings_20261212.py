"""Read dated native DOI holdings and external DOI/PMID observations, 2026-12-12.

Inputs are pinned private catalogue reports, controls and selector lists. Return
native host/DOI/record rows, external host/DOI/PMID flags and relative input pins.
The 08 UTC M5 native observation reuses the owner's verified 06 UTC object array.
"""

import gzip
import json
import re

from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

HOUR = "library-bacdive-availability-0800-20261212"
PREVIOUS = "library-bacdive-availability-0600-20261212"
EXT = {"m1": HOUR + "/external-469", "m5": "v10-external-work-holdings-20261212/m5"}
NATIVE = {"m1": HOUR + "/m1-full.json", "m5": PREVIOUS + "/m5-full.json"}
COMPARISON = HOUR + "/HOST-COMPARISON.json"
ROSTER = "all-bacdive-doi-locators/roster-full/typed-doi-keys.txt.gz"
SELECTORS = EXT["m5"] + "/selectors.json"
V10 = "e48896764b568d279ef463f1a1327894d3f54e175c5b0d6d3de189a6ff4bde64"
CONTROL = ("10.1128/msphere.00237-17", "28776041")
FIRST = ("10.37527/2005.55.2.009", "16335227")
CONTROL_RECORD = "2edabccfcac07dd0e726822d05ab61bb50963421dd85c0800717620663aa9e3c"
CONTROL_OBJECT = "4c1b88c218fe1ea3853ea9eb66cac2f8593b26fa65c78a649ce0b54112dd1489"
PINS = {
    ROSTER: "82fadd10ca92289a5253388bc1f272c553f79f285f2bef344f79115d513237f0",
    COMPARISON: "7968557750b97f60bffa566ef38f096fb2842aed7f5cda9b59b89c5d5c145564",
    NATIVE["m1"]: "860d8c5304f3c3a0640ea3f57ea151660c45578a20ee35312ef027c0abfa9cdc",
    NATIVE["m5"]: "ac55675ff78bd9e60ebf332c37d01a2a5810cb4284ccf368ab3b21c7e147e9d4",
    EXT["m1"] + "/positive.json": "98f36fc04406f562c56b849eb921f09c1a98e7cb457cd7cd0450edb803e167e0",
    EXT["m1"] + "/first.json": "6131a32c750bf88f4c9ff6e3c3231d0229ec6cf9487552afd62418e53eda89e3",
    EXT["m1"] + "/full.json": "834872585c4717e417a9aa681eafbc0685ad08082fb2568614336e8ffdc2092d",
    EXT["m5"] + "/positive.json": "730c30f12f95b2d5b4e1b7a1bde61f48692bf7e3980941cc1a8b88426fec44ff",
    EXT["m5"] + "/first.json": "b165e8d510ca19bccfc77af568b0d58d5f1ad6777b979db786b5a37d343b2a78",
    EXT["m5"] + "/full.json": "4346940089127d1e9e6b2057ed5853c245d8aa6b53200e8f6f86ed2bccb7a1c4",
    SELECTORS: "910cef43c3ed3698610974bb51c1fed919b1f0c434bab1cd581541ad1835bb01",
}


def native_rows(host, report, boundary, roster):
    require(report["host"] == host and report["selected_roster_keys"] == len(roster)
            and report["roster_sha256"] == PINS[ROSTER], "Different native host or roster")
    objects = report["objects"]
    packed = json.dumps(objects, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"
    require(digest(packed.encode()) == boundary["ordered_objects_jq_cS_lf_sha256"],
            "Native ordered objects differ from the 08 UTC measurement")
    cutoff = boundary["native_finished"]
    if host == "m1":
        require(boundary["full_report_sha256"] == PINS[NATIVE[host]]
                and cutoff == report["finished"].replace("+00:00", "Z"), "M1 native cutoff differs")
    else:
        require(boundary["full_report_sha256"] == "14c9d5f0254022f9b21b5d2406d80ba227b333bb81a36ad3e2f7b2e05787326b"
                and boundary["owner_compared_06_to_08_utc"] == "2026-12-12T08:49:41Z",
                "Missing M5 06-to-08 comparison")
    rows = []
    for obj in objects:
        require(type(obj["size_bytes"]) is int and obj["size_bytes"] > 0, "Invalid native size")
        require(obj["state"] in {"verified_local_bytes", "catalog_only"}, "Unknown native state")
        for doi in obj["matching_dois"]:
            require(doi in roster, "Native matched DOI outside the literal roster")
            rows.append((host, doi, obj["state"], obj["kind"], obj["record_sha256"],
                         obj["object_sha256"], obj["size_bytes"], cutoff))
    require(len({(r[1], r[4]) for r in rows}) == len(rows), "Duplicate native DOI/record")
    require((host, CONTROL[0], "verified_local_bytes", "fulltext", CONTROL_RECORD,
             CONTROL_OBJECT, 141076, cutoff) in rows, "Native publication control differs")
    return rows


def selector_flags(host, row):
    records = row["records"]
    if host == "m5":
        present = {r["record_sha256"] for r in records}
        for key in ("doi_records", "pmid_records"):
            ids = row[key]
            require(isinstance(ids, list) and all(isinstance(v, str) and re.fullmatch("[a-f0-9]{64}", v)
                    and v in present for v in ids), "Expected exact M5 selector record arrays")
        return bool(row["doi_records"]), bool(row["pmid_records"])
    flags = row["doi_match"], row["pmid_match"]
    require(all(type(v) is bool for v in flags), "Expected typed M1 selector flags")
    matched = {selector for record in records for selector in record["matched"]}
    require(flags == ("doi:" + row["doi"] in matched, "pmid:" + row["pmid"] in matched),
            "Exact M1 selector records disagree with the saved flags")
    return flags


def external_rows(host, full, positive, first, selected):
    prefix = EXT[host]
    require(full["node"] == host and full["table_sha256"] == V10
            and full["positive_sha256"] == PINS[prefix + "/positive.json"]
            and full["first_sha256"] == PINS[prefix + "/first.json"], "Different external source")
    for control in (positive, first):
        require(control.get("node", control.get("host")) == host
                and control["catalog_sha256"] == full["catalog_sha256"], "Different external control catalogue")
    pos = positive["result"]
    require((pos["doi"], pos["pmid"]) == CONTROL and selector_flags(host, pos) == (True, True)
            and any(r["record_sha256"] == CONTROL_RECORD and r["object_sha256"] == CONTROL_OBJECT
                    and r["size_bytes"] == 141076 and r["state"] == "verified_local_bytes"
                    and r["kind"] == "fulltext" for r in pos["records"]), "External publication control differs")
    pilot = first["result"]
    require((pilot["doi"], pilot["pmid"]) == FIRST, "Wrong first external work")
    if host == "m5":
        require(full["selectors_sha256"] == PINS[SELECTORS], "Different external selector list")
    rows = []
    observed = set()
    for r in full["results"]:
        pair = r["doi"], r["pmid"]
        require(pair in selected and pair not in observed and r["literal_overlap"] is selected[pair],
                "Unknown, repeated or wrongly classified external selector")
        observed.add(pair)
        flags = selector_flags(host, r)
        if pair == FIRST:
            require(flags == selector_flags(host, pilot), "First external selector flags differ")
        cutoff = r["measured_at_utc"].replace("+00:00", "Z") if host == "m5" else full["catalog_finished_utc"]
        rows.append((host, *pair, *flags, cutoff))
    require(observed == set(selected) and FIRST in observed, "Incomplete external selector coverage")
    return rows


def load_holdings(root):
    """Return native and external rows separately, with the SHA-256 of every input read."""
    def read(name):
        return json.loads(checked_file(root / name, PINS[name]))

    roster = set(gzip.decompress(checked_file(root / ROSTER, PINS[ROSTER])).decode().splitlines())
    selection = read(SELECTORS)
    selected = {(s["doi"], s["pmid"]): s["doi"] in roster for s in selection}
    require(len(roster) == 84671 and len(selected) == len(selection) == 469 and sum(selected.values()) == 7
            and all(s["literal_overlap"] is selected[s["doi"], s["pmid"]] for s in selection),
            "Unexpected external selectors or native overlap")
    boundary = read(COMPARISON)
    require(boundary["roster_sha256"] == PINS[ROSTER] and boundary["roster_keys"] == len(roster),
            "Different 08 UTC comparison roster")
    native, external = [], []
    for host in ("m1", "m5"):
        native.extend(native_rows(host, read(NATIVE[host]), boundary[host], roster))
        positive = read(EXT[host] + "/positive.json")
        first = read(EXT[host] + "/first.json")
        external.extend(external_rows(host, read(EXT[host] + "/full.json"), positive, first, selected))
    return native, external, dict(PINS)

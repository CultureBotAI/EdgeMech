"""Extend the saved external-record citation comparison with a pinned item table.

EdgeMech #321, 2026-12-11. Inputs are the earlier source inventory, its result,
and a successor bibliography table. Outputs are private record-context counts.
"""

import argparse
import gzip
import json
import re
from pathlib import Path

import overlay_external_record_citation_coverage_20261211 as prior


BASE_RESULT_SHA256 = "b1e4e7ff7a57ef92eb99a1c388adea2053e6568d3b8a5303f032c8e810aae262"


def later_items(old_table, new_table, crosswalk, previous_items, control=None):
    old, new = prior.rows(old_table), prior.rows(new_table)
    old_fields, new_fields = old.fieldnames, new.fieldnames
    prior.require(old_fields and new_fields and len(set(new_fields)) == len(new_fields)
                  and new_fields[:len(old_fields)] == old_fields, "Changed predecessor header")
    decisions = [name for name in new_fields if re.fullmatch(r"v[0-9]+_confirmed_doi", name)]
    versions = [int(name.split("_")[0][1:]) for name in decisions]
    prior.require(len(versions) > 1 and versions == list(range(4, 4 + len(versions))),
                  "Missing or unordered cumulative DOI columns")
    native = {row["item_pointer"]: row for row in crosswalk["rows"]}
    prior.require(len(native) == len(crosswalk["rows"]), "Repeated native pointer")
    occupied = {item.pointer for item in previous_items}
    doi_by_pmid = {}
    for item in previous_items:
        if item.pointer in native:
            pmid = native[item.pointer]["pmid"]
            prior.require(doi_by_pmid.setdefault(pmid, item.doi) == item.doi,
                          "Conflicting predecessor article DOI for one PMID")
    seen = set()
    additions = []
    for earlier, later in zip(old, new, strict=True):
        prior.require(None not in later and None not in later.values()
                      and all(earlier[k] == later[k] for k in old_fields),
                      "Changed predecessor item")
        pointer = later["item_pointer"]
        prior.require(pointer not in seen, "Duplicate residual pointer")
        seen.add(pointer)
        if control is not None and pointer != control:
            continue
        original = native[pointer]
        parent = original["raw_record_pointer"]
        role = original["source_role"]
        prior.require((parent, role, original["pmid"]) ==
                      (later["record_pointer"], later["native_role"], later["pmid"]),
                      "Native item identity differs")
        assigned = ""
        route = ""
        for name in decisions:
            value = later[name]
            if assigned:
                prior.require(value == assigned, "Existing assignment changed")
            elif value:
                prior.require(value == value.strip().lower() and re.fullmatch(r"10\.\d{4,9}/\S+", value),
                              "Malformed assigned DOI")
                assigned, route = value, name
        if assigned:
            pmid = original["pmid"]
            prior.require(doi_by_pmid.setdefault(pmid, assigned) == assigned,
                          "Conflicting article DOI for one PMID")
        if assigned and not earlier[decisions[0]]:
            prior.require(pointer not in occupied, "Previously assigned native position")
            additions.append(prior.Item(original["bacdive_id"], int(parent[1:]), pointer,
                                        assigned, role, route))
    return additions


def run(args):
    sources = prior.SOURCES

    def load(name):
        return prior.checked(args.root / name, sources[name])

    external = load(prior.POP + "external-record-dois.tsv.gz")
    originals = load(prior.POP + "originals.tsv.gz")
    prior.require(json.loads(load(prior.POP + "summary.json"))["outputs"] ==
                  {name: sources[prior.POP + name] for name in
                   ("external-record-dois.tsv.gz", "originals.tsv.gz")}, "Population seal differs")
    known = load("microbedecoder-attribute-roster-overlap-20261211/external-keys.txt")
    maps = prior.population(external, originals, known)
    crosswalk = json.loads(gzip.decompress(load("pmid-only-item-source-crosswalk-20261211/full.json.gz")))
    titles = json.loads(load("native-noid-citation-title-inventory-20261211/singleton-full.json"))
    old_table = load(prior.V4 + "item-attributions-v4.tsv.gz")
    base_items = prior.attribution_items(load(prior.V4 + "doi-lookup-v4.tsv.gz"), old_table, crosswalk, titles)
    baseline = json.loads(prior.checked(args.previous, BASE_RESULT_SHA256))
    base_result = prior.measured(base_items, maps)
    prior.require(baseline["inputs"] == sources and all(baseline[k] == v for k, v in base_result.items()),
                  "Predecessor result differs")
    new_table = prior.checked(args.items, args.items_sha256)
    control = later_items(old_table, new_table, crosswalk, base_items, args.control_pointer)
    prior.require(len(control) == 1, "Control must select one newly attributed item")
    pilot = prior.measured(control, maps)
    prior.require(pilot["union"]["items"] == 1, "Control must match a retained external record")
    provenance = {"population_inputs": sources, "successor_table_sha256": args.items_sha256,
                  "previous_result_sha256": BASE_RESULT_SHA256, "scope": baseline["scope"]}
    pilot_bytes = prior.encoded({**provenance, "control": control[0]._asdict(), **pilot})
    if args.phase == "pilot":
        prior.save_once(args.out / "pilot.json", pilot_bytes)
        return
    prior.require((args.out / "pilot.json").read_bytes() == pilot_bytes, "Persisted control differs")
    added = later_items(old_table, new_table, crosswalk, base_items)
    prior.require(control[0] in added, "Full run did not reproduce control")
    combined = prior.measured(base_items + added, maps)
    prior.save_once(args.out / "full.json", prior.encoded({
        **provenance, "pilot_sha256": prior.digest(pilot_bytes), "baseline": base_result,
        "new_source_positions": len(added), "additional_context": prior.measured(added, maps),
        "all_source_positions": len(base_items) + len(added), "combined_context": combined,
    }))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("phase", choices=("pilot", "full"))
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--previous", type=Path, required=True)
    p.add_argument("--items", type=Path, required=True)
    p.add_argument("--items-sha256", required=True)
    p.add_argument("--control-pointer", required=True)
    p.add_argument("--out", type=Path, required=True)
    run(p.parse_args())


if __name__ == "__main__":
    main()

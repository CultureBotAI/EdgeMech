"""Compare #737/#741 record-context DOI keys to the 16:04 library snapshot, 2026-12-10.

Inputs are the two compressed identifier audits, frozen two-host holdings and
the documented dataset rule. Write private aggregate counts after a saved pilot.
"""

import argparse
import gzip
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

from bacdive_private_report_20261210 import publish

COHORTS = {
    "deposit": ("37c0124f51f527adc03d905334b155afb1d7c7662541a40869ca6f5d563617af", "corroborated_record_identity"),
    "series": ("4c67ec8ef150dd06bf4a49890d68f1f43556a70ad15f232ce990525e840615cf", "verified_series_separator"),
}
HOLDINGS = "cd3119d955bb36397c49e4d60331bc1b5ced79b599e71bb9ca2673aa3b671a1d"
RESOURCE_RULE = "73a8d18fbd0389223742a212b38abac1d20c8263d0984b7f4e5eb0ba689c248e"


def read(path, expected, *, compressed=False):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError("Source digest differs from the enrolled receipt")
    return json.loads(gzip.decompress(data) if compressed else data)


def members(receipt, accepted):
    observations = {}
    for occurrence in receipt["occurrences"]:
        line = occurrence["native_line"]
        source = receipt["sources"][str(line)]
        if source["status"] != accepted:
            continue
        ordinal = occurrence["ordinal"]
        if ordinal in observations:
            raise ValueError("Repeated approved ordinal")
        keys = source["typed_record_keys"]
        if not isinstance(keys, list) or any(not isinstance(key, str) or not key for key in keys):
            raise ValueError("Expected typed record DOI keys")
        observations[ordinal] = (occurrence["occurrence_id"], line, frozenset(keys))
    return observations


def summarize(population, holdings, dataset):
    record_keys = {line: keys for _, line, keys in population.values()}
    if any(record_keys[line] != keys for _, line, keys in population.values()):
        raise ValueError("A native source row has conflicting DOI sets")
    incidences = Counter(key for _, _, keys in population.values() for key in keys)
    roster = set(incidences)

    def reach(selected):
        return {
            "keys": len(roster & selected),
            "source_rows": sum(not keys.isdisjoint(selected) for keys in record_keys.values()),
            "originals": sum(not keys.isdisjoint(selected) for _, _, keys in population.values()),
        }

    hosts = {}
    resources = holdings["resources"]
    for name, machines in (("m1", ["m1"]), ("m5", ["m5"]), ("either", ["m1", "m5"])):
        kinds = {key: {obj["kind"] for host in machines for obj in resources[key][host]}
                 for key in roster & resources.keys()}
        available = {key for key, values in kinds.items() if values}
        body = {key for key, values in kinds.items() if values & {"pdf", "fulltext"}}
        hosts[name] = {
            "any_verified_object": reach(available),
            "pdf_or_fulltext": reach(body),
            "pdf_or_fulltext_without_lpsn_database_article": reach(body - {holdings["database_article_doi"]}),
            "pdf_or_fulltext_with_dataset_identifier": reach({key for key in body if dataset.fullmatch(key)}),
            "by_held_key": {key: {"kinds": sorted(kinds[key]), "originals": incidences[key]} for key in sorted(available)},
        }
    return {
        "corroborated_originals": len(population), "corroborated_source_rows": len(record_keys),
        "typed_doi": reach(roster),
        "straininfo_dataset_doi": reach({key for key in roster if dataset.fullmatch(key)}),
        "other_resource_type_unclassified_by_rule": reach({key for key in roster if not dataset.fullmatch(key)}),
        "holdings": hosts,
    }


def report(groups, holdings, dataset, ordinal):
    selected = {name: {n: row for n, row in members.items() if ordinal is None or n == ordinal}
                for name, members in groups.items()}
    combined = {}
    for group in selected.values():
        if combined.keys() & group.keys():
            raise ValueError("Overlapping approved originals")
        combined.update(group)
    if ordinal is not None and len(combined) != 1:
        raise ValueError("Pilot must select one corroborated original")
    if len({identifier for identifier, _, _ in combined.values()}) != len(combined):
        raise ValueError("Repeated occurrence identity")
    return {
        "one_ordinal": ordinal, "input_sha256": {**{k: v[0] for k, v in COHORTS.items()},
                                                "holdings": HOLDINGS, "resource_rule": RESOURCE_RULE},
        "cohorts": {name: summarize(group, holdings, dataset) for name, group in selected.items()},
        "combined": summarize(combined, holdings, dataset), "scientific_reviews_added": 0,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in (*COHORTS, "holdings", "resource-rule", "out"):
        parser.add_argument("--" + key, required=True, type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--one-ordinal", type=int)
    mode.add_argument("--pilot", type=Path)
    args = parser.parse_args()
    groups = {name: members(read(getattr(args, name), sha, compressed=True), accepted)
              for name, (sha, accepted) in COHORTS.items()}
    holdings = read(args.holdings, HOLDINGS)
    rule = re.compile(read(args.resource_rule, RESOURCE_RULE)["normalized_key_regex"])
    if args.pilot:
        pilot_bytes = args.pilot.read_bytes()
        prior = json.loads(pilot_bytes)
        if not isinstance(prior, dict) or type(prior.get("one_ordinal")) is not int:
            raise ValueError("A one-original pilot is required")
        checked = report(groups, holdings, rule, prior["one_ordinal"])
        if pilot_bytes != (json.dumps(checked, sort_keys=True, indent=2) + "\n").encode():
            raise ValueError("The complete one-original pilot must match")
    result = report(groups, holdings, rule, args.one_ordinal)
    data = (json.dumps(result, sort_keys=True, indent=2) + "\n").encode()
    publish(args.out, data, allow_identical=True)
    print(hashlib.sha256(data).hexdigest())


if __name__ == "__main__":
    main()

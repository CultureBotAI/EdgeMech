"""Join explicitly public return identities to the September 731 census. Task106, 2026-12-11.

The private, dated inventory records both the bytes and the reviewed disposition of
each input. Only the listed local files are opened. Output is administrative metadata.
"""

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

from bacdive_private_report_20261210 import publish
from lookup_release_bacdive_citations_20261209 import (
    CENSUS,
    MEMBER,
    RELEASE,
    SCOPE,
    digest,
    open_lookup,
)

INVENTORY = "0b14a39dd6bf00972a9ac71f59697c9a42227f677126f9a9a7b3cfcba126043d"
LEDGER = "fd157f0568685fa371d8661693f306f2c31a1d54d4b629e3b0092f43df3dc72a"
HOLDS = "42126a77186b6e67fbb03aae366803ee583582804eee74d18d1f82517b5b2f0b"
PILOT = "939be0d39e712502ffc286c95572866c68e55e0e144c738e89759f92baaf703f"
ACCEPTED = "ACCEPTED_COMPLETED_ORDINARY_SIX_AXIS_ASSESSMENT_WITH_INDEPENDENT_READBACK"
ANCILLARY = {
    "prior_projection_readback",
    "earlier_case_addendum",
    "registration",
    "initial_only",
    "status_only",
}


def require(condition, description):
    if not condition:
        raise ValueError(description)


def pinned(path, expected):
    data = path.read_bytes()
    require(digest(data) == expected, f"Changed bytes: {path.name}")
    return data


def rows(data):
    return [line.split("\t") for line in data.decode().splitlines()]


def identity(record, ordinal="ordinal", row="row_sha256"):
    return int(record[ordinal]), record["occurrence_id"], record[row]


def completions(layout, doc):
    """Read affirmative case-level fields only. Ancillary inputs are classified by exact hash."""
    if layout in ANCILLARY:
        return []
    require(doc["visibility"] in {"PUBLIC", "PUBLIC_STATUS_ONLY"}, "Input lacks a public boundary")
    if layout == "public_relay":
        require(
            doc["existing_cmc_public_completion"]["public_completion_sha256"]
            == "37f61ed1952d659f206256cbd3c04a6266cb64d7b3cd2189ae1df704d654ced8"
            and doc["task91_final_public_status"]["sha256"]
            == "0534e1d5b205037148be759823f7645064d9b54be7eeb830cc2f781c6a44598e",
            "Linked public final documents differ",
        )
        return []
    if layout.startswith("accepted_cases_") or layout == "accepted_case":
        cases = [doc["case"]] if layout == "accepted_case" else doc["cases"]
        expected = 1 if layout == "accepted_case" else int(layout.rsplit("_", 1)[1])
        require(
            len(cases) == expected and all(c["state"] == ACCEPTED for c in cases), "Case acceptance"
        )
        return [identity(c["identity"]) for c in cases]
    if layout == "accepted_disposition":
        c = doc["case_disposition"]
        require(
            c["disposition"]
            == "ACCEPTED_ONE_COMPLETED_ORDINARY_SIX_AXIS_ASSESSMENT_WITH_INDEPENDENT_READBACK"
            and c["ordinary_originals_accepted"] == 1,
            "Ordinary completion disposition",
        )
        return [identity(c["identity"])]
    if layout == "single_terminal":
        c = doc["case"]
        require(
            c["completion"]["status"] == "COMPLETED" and c["public_independent_receipt"]["sha256"],
            "Public completion and independent receipt",
        )
        return [identity(c["original"])]
    if layout == "single_bounded":
        c = doc["ordinary_assessment"]
        require(
            c["distinct_completed_originals"] == 1
            and c["independent_native_terminal_readback"]
            == c["independent_source_artifact_readback"]
            == "BOUNDED_PASS",
            "Public single-case readbacks",
        )
        return [(int(doc["case_owner"]["original"]), None, None)]
    if layout == "lewin_terminal":
        c = doc["ordinary_completion"]
        require(
            c["status"] == "COMPLETE_WITH_SOURCE_AND_LITERATURE_LIMITS"
            and c["finite_original_count"] == 1,
            "Public historical completion",
        )
        return [(int(doc["original"]), None, None)]
    cases = doc["cases"]
    if layout == "accepted_artifacts":
        require(
            len(cases) == 3
            and all(
                c["disposition"]
                == "ACCEPTED_COMPLETED_ORDINARY_SIX_AXIS_ARTIFACTS_WITH_RETAINED_LIMITS"
                and c["ordinary_completion_delta"] == 1
                and int(c["identity"]["row_number"]) == c["ordinal"]
                and c["identity"]["physical_sha"] == c["identity"]["row_sha256"]
                for c in cases
            ),
            "Accepted artifacts",
        )
        return [identity(c["identity"], "row_number") for c in cases]
    if layout == "eight_finals":
        require(
            len(cases) == 8
            and all(
                c["disposition"] == "ORDINARY_COMPLETE_BOUNDED_SOURCE_ARTIFACT_AND_RUNTIME_READBACK"
                and c["native_completed_utc"]
                and c["outer_exit_code"] == 0
                and c["independent_runtime_receipt_sha256"]
                and c["source_owner_receipt_sha256"]
                for c in cases
            ),
            "Eight independent terminals",
        )
        return [identity(c, "original") for c in cases]
    if layout == "twelve_finals":
        require(
            len(cases) == 12
            and all(
                c["native_completed_utc"]
                and c["outer_exit_code"] == 0
                and c["source_review"]["status"]
                == "PASS_WITH_EXPLICIT_ACCESS_AND_PROVENANCE_LIMITS"
                and c["runtime_review"]["status"] == "BOUNDED_PASS"
                for c in cases
            ),
            "Twelve independent terminals",
        )
        return [identity(c, "original", "release_row_sha256") for c in cases]
    if layout == "five_finals":
        require(
            len(cases) == 5
            and all(
                c["native_completion_utc"]
                and c["process_status"].startswith("COMPLETED_")
                and c["independent_native_readback"]
                == c["independent_source_readback"]
                == "PASS_WITHIN_SCOPE"
                for c in cases
            ),
            "Five public terminals",
        )
        return [identity(c, row="release_row_sha256") for c in cases]
    if layout == "task67_reported":
        require(
            len(cases) == 4
            and all(
                c["reported_completion_status"]
                == "REPORTED_ALREADY_COMPLETED_WITH_INDEPENDENT_FINAL"
                for c in cases
            ),
            "Four public reported completions",
        )
        return [identity(c, "release_ordinal", "physical_row_sha256") for c in cases]
    raise ValueError(f"Unrecognized public evidence layout: {layout}")


def json_bytes(value):
    return (json.dumps(value, indent=2, sort_keys=True) + "\n").encode()


def run(args):
    inventory = rows(pinned(args.inventory, INVENTORY))
    ledger = {int(n): (urn, sha, role) for n, urn, sha, role in rows(pinned(args.ledger, LEDGER))}
    holds = set(map(int, pinned(args.holds, HOLDS).splitlines()))
    require(
        len(ledger) == 731 and len(holds) == 4 and holds.isdisjoint(ledger),
        "Census and separate holds",
    )
    sources = defaultdict(list)
    for layout, expected, name in inventory:
        if args.pilot and expected != PILOT:
            continue
        root, relative = name.split("/", 1)
        raw = pinned({"B": args.history, "H": args.returns}[root] / relative, expected)
        if layout == "prior52":
            cases = [(int(n), urn, sha) for n, urn, sha in rows(raw)]
            require(
                len(cases) == len({t[0] for t in cases}) == 52, "Historical public identity index"
            )
        else:
            cases = completions(layout, json.loads(raw))
        require(len(cases) == len({t[0] for t in cases}), "Repeated original within one return")
        for n, urn, sha in cases:
            if layout == "prior52":
                basis = "prior_verified_index_triple"
            elif urn is None:
                basis = "reported_ordinal_resolved_on_release"
            else:
                basis = "reported_triple"
            sources[n].append((name, urn, sha, basis))

    output = []
    appearances = []
    with open_lookup(
        args.census,
        args.history / "selected-review-scope-v1",
        args.history / "doi-full.sqlite",
        args.history / "doi-full-readback-v2.json",
    ) as reader:
        for n, evidence in sorted(sources.items()):
            physical = reader.lookup(n)
            urn, sha = physical["occurrence_id"], physical["row_sha256"]
            for name, reported_urn, reported_sha, basis in evidence:
                if reported_urn is not None:
                    require(
                        (urn, sha) == (reported_urn, reported_sha),
                        f"Public identity mismatch for {n}",
                    )
                appearances.append((n, name, basis))
            if n in ledger:
                census_urn, census_sha, role = ledger[n]
                require((urn, sha) == (census_urn, census_sha), f"Census identity mismatch for {n}")
            else:
                role = "already_held" if n in holds else "outside_census_and_holds"
            output.append((n, urn, sha, physical["scope_disposition"], role))
    pilot_row = next(row for row in output if row[0] == 14399241)
    pilot = json_bytes(
        {
            "ordinal": pilot_row[0],
            "occurrence_id": pilot_row[1],
            "row_sha256": pilot_row[2],
            "scope": pilot_row[3],
            "role": pilot_row[4],
            "public_return_sha256": PILOT,
        }
    )
    pilot_path = args.output / "verified-pilot.json"
    if args.pilot:
        require(len(output) == 1 and pilot_row[3:] == ("eligible", "authored"), "Task106 pilot")
        publish(pilot_path, pilot, allow_identical=True)
        return
    require(pilot_path.read_bytes() == pilot, "Reopened pilot differs from the full join")
    require(len({r[1] for r in output}) == len(output), "Occurrence URN reused")
    counts = Counter((row[3], row[4]) for row in output)
    for filename, header, records in (
        ("distinct.tsv", "ordinal\toccurrence_id\trow_sha256\teligibility\tcensus_role", output),
        ("appearances.tsv", "ordinal\tpublic_input\tidentity_basis", appearances),
    ):
        data = "\n".join([header, *("\t".join(map(str, r)) for r in records)]) + "\n"
        publish(args.output / filename, data.encode(), allow_identical=True)
    summary = {
        "scope": "pinned public returns, explicitly linked public documents and verified prior 52-case index",
        "census_sha256": LEDGER,
        "four_other_holds_sha256": HOLDS,
        "public_inventory_sha256": INVENTORY,
        "release_manifest_sha256": RELEASE,
        "release_member_sha256": MEMBER,
        "census_manifest_sha256": CENSUS,
        "eligibility_manifest_sha256": SCOPE,
        "verified_distinct": len(output),
        "case_appearances": len(appearances),
        "case_input_documents": len({a[1] for a in appearances}),
        "input_documents": len(inventory),
        "by_eligibility_and_role": [
            {"scope": s, "role": r, "count": n} for (s, r), n in sorted(counts.items())
        ],
        "eligible_outside_census_and_holds": [
            r[0] for r in output if r[3:] == ("eligible", "outside_census_and_holds")
        ],
        "eligible_already_held": [r[0] for r in output if r[3:] == ("eligible", "already_held")],
        "additional_scientific_credit": 0,
    }
    publish(args.output / "summary.json", json_bytes(summary), allow_identical=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("returns", "history", "inventory", "ledger", "holds", "census", "output"):
        parser.add_argument("--" + option, required=True, type=Path)
    parser.add_argument("--pilot", action="store_true")
    run(parser.parse_args())

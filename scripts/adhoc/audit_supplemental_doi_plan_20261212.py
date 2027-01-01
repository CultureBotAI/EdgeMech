"""Independently audit native DOI record covers, EdgeMech #321, 2026-12-12.

Read a plan, source Parquets and census inputs. Validate the complete residual
incidence relation, reductions and optimal cardinality. Print a JSON audit with
physical record witnesses. Optional GLPK checks the unreduced binary model.
"""

import argparse
import csv
import gzip
import hashlib
import io
import itertools
import json
import re
import subprocess
from collections import defaultdict
from pathlib import Path

import duckdb


def require(ok, message):
    if not ok:
        raise ValueError(message)


def csv_gz(path):
    with gzip.open(path, "rt", newline="") as stream:
        yield from csv.DictReader(stream)


def read_pinned(path, expected):
    data = path.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    require(digest == expected, "Unexpected SHA-256 for " + path.name)
    return data


def prior_supplemental_routes(rows):
    prior = defaultdict(dict)
    seen = set()
    for row in rows:
        scope, doi, route = row["scope"], row["doi"], row["route"]
        record = int(row["bacdive_id"])
        require(doi and record > 0, "Invalid previous DOI or record")
        require(
            route in {"in_census", "required_record", "supplemental_record"},
            "Unknown previous route",
        )
        require((scope, doi) not in seen, "Repeated prior key")
        seen.add((scope, doi))
        by_doi = prior[scope]
        if route == "supplemental_record":
            by_doi[doi] = record
    return prior


def verify_certificate(members, plan, prior):
    """Rebuild all surviving candidate sets; enumerate the final small components."""
    require(
        type(plan["keys"]) is int and plan["keys"] == len(members),
        "Declared key count disagrees with source",
    )
    require(
        type(plan["prior_records"]) is int and plan["prior_records"] == len(set(prior.values())),
        "Declared prior record count disagrees with source",
    )
    assigned = plan["record_for_key"]
    selected = set(plan["records"])
    require(set(assigned) == set(members), "Assignment keys differ from residual DOI keys")
    require(all(r in members[k] for k, r in assigned.items()), "Non-native DOI assignment")
    require(
        set(assigned.values()) == selected and len(selected) == len(plan["records"]),
        "Selected record set differs from assigned records",
    )
    remaining = {doi: set(records) for doi, records in members.items()}
    lower = 0
    forced_counts = []
    for stage in plan["reductions"]:
        inverse = defaultdict(set)
        for key, records in remaining.items():
            for record in records:
                inverse[record].add(key)
        replacement = {int(r): int(s) for r, s in stage["replacement"].items()}
        for old, new in replacement.items():
            require(
                old in inverse and new in inverse and inverse[old] <= inverse[new],
                "Invalid record dominance",
            )
            seen = {old}
            while new in replacement:
                require(new not in seen, "Replacement cycle")
                seen.add(new)
                new = replacement[new]
        reduced = {k: records - replacement.keys() for k, records in remaining.items()}
        require(all(reduced.values()), "Dominance removed all candidates for a key")
        singletons = {k: next(iter(records)) for k, records in reduced.items() if len(records) == 1}
        require(stage["single_choice"] == singletons, "Forced witnesses disagree")
        forced = set(singletons.values())
        lower += len(forced)
        forced_counts.append(len(forced))
        remaining = {k: records for k, records in reduced.items() if records.isdisjoint(forced)}

    seen_keys, seen_records, component_optima = set(), set(), []
    for part in plan["components"]:
        keys = set(part["keys"])
        require(keys and keys <= remaining.keys() and not keys & seen_keys, "Bad component keys")
        records = set.union(*(remaining[k] for k in keys))
        require(not seen_records & records, "Components reuse a record")
        seen_keys.update(keys)
        seen_records.update(records)
        component_cover = set(part["records"])
        require(
            component_cover <= records and len(component_cover) == len(part["records"]),
            "Invalid component records",
        )
        upper = len(component_cover)
        require(
            all(remaining[k].intersection(component_cover) for k in keys), "Uncovered component"
        )
        packed = part["disjoint_keys"]
        require(set(packed) <= keys and len(set(packed)) == len(packed), "Invalid packed keys")
        require(
            sum(len(remaining[k]) for k in packed)
            == len(set().union(*(remaining[k] for k in packed))),
            "Intersecting packed keys",
        )
        bound = len(packed)
        if bound < upper and part["exact"]:
            require(len(records) <= 20, "Component exceeds bounded independent enumeration")
            # A cover of any size below the claimed upper bound can be extended to size upper-1.
            require(
                not any(
                    all(remaining[k].intersection(choice) for k in keys)
                    for choice in itertools.combinations(records, upper - 1)
                ),
                "A smaller component cover exists",
            )
            bound = upper
        require(bound == part["lower_bound"], "Component lower bound disagrees")
        lower += bound
        component_optima.append([len(keys), len(records), bound, upper])
    require(seen_keys == set(remaining), "Unexamined component keys")
    require(
        lower <= len(selected)
        and (lower, len(selected), lower == len(selected))
        == (plan["lower_bound"], plan["upper_bound"], plan["optimal"]),
        "Incorrect global bounds",
    )
    return {
        "lower": lower,
        "upper": len(selected),
        "forced_by_round": forced_counts,
        "components_key_count_record_count_lower_upper": component_optima,
    }


def exact_mip(executable, members):
    """Use GLPK on the original full incidence, without any candidate pruning."""
    if not members:
        return 0
    records = sorted(set.union(*members.values()))
    names = {r: f"x{i}" for i, r in enumerate(records)}
    variables = list(names.values())
    objective = [
        " ".join("+ " + x for x in variables[i : i + 10]) for i in range(0, len(variables), 10)
    ]
    lines = ["Minimize", "cost: " + "\n".join(objective), "Subject To"]
    for i, candidates in enumerate(members.values()):
        lines.append(f"k{i}: " + " ".join("+ " + names[r] for r in sorted(candidates)) + " >= 1")
    lines.extend(["Binary", "\n".join(variables), "End"])
    result = subprocess.run(
        [str(executable), "--lp", "/dev/stdin", "--write", "/dev/stdout", "--tmlim", "90"],
        input="\n".join(lines) + "\n",
        text=True,
        capture_output=True,
        check=True,
        timeout=100,
    )
    final = re.search(r"^s mip (\d+) (\d+) o (\d+)$", result.stdout, re.M)
    require(final is not None, "GLPK did not certify optimality")
    n_keys, n_records, objective = map(int, final.groups())
    require((n_keys, n_records) == (len(members), len(records)), "GLPK model dimensions disagree")
    return objective


def get_witnesses(connection, chosen, witness_path, bridge_path, partitions):
    if not chosen:
        return []
    connection.execute("CREATE TEMP TABLE selected(id BIGINT)")
    connection.executemany("INSERT INTO selected VALUES (?)", [(r,) for r in sorted(chosen)])
    rows = connection.execute(
        """
        SELECT w.bacdive_id, w.release_ordinal, w.occurrence_id, w.row_sha256
        FROM read_parquet(?) w JOIN selected s ON w.bacdive_id=s.id
        WHERE w.locator_role='subject' AND EXISTS (
            SELECT 1 FROM read_parquet(?) b WHERE b.locator_role='subject'
            AND (b.bacdive_id,b.row_number,b.occurrence_id)=(w.bacdive_id,w.release_ordinal,w.occurrence_id))
        ORDER BY 1
    """,
        [str(witness_path), str(bridge_path)],
    ).fetchall()
    require(
        len(rows) == len(chosen) and {r[0] for r in rows} == chosen,
        "Missing or ambiguous subject witness",
    )
    connection.execute(
        "CREATE TEMP TABLE witnessed(id BIGINT,ordinal BIGINT,urn VARCHAR,digest VARCHAR)"
    )
    connection.executemany("INSERT INTO witnessed VALUES (?,?,?,?)", rows)
    verified = connection.execute(
        """
        SELECT w.id, p.source_row FROM read_parquet(?) p INNER JOIN witnessed w
        ON (p.row_number,p.occurrence_id,p.row_sha256)=(w.ordinal,w.urn,w.digest)
    """,
        [partitions],
    ).fetchall()
    require(
        len(verified) == len(rows) and {v[0] for v in verified} == chosen,
        "Physical identity mismatch",
    )
    digests = {r[0]: r[3] for r in rows}
    for record, data in verified:
        require(
            hashlib.sha256(data).hexdigest() == digests[record]
            and data.split(b"\t", 1)[0] == f"kgmicrobe.strain:bacdive_{record}".encode(),
            "Physical bytes or subject differs",
        )
    return rows


def audit(args):
    census_data = read_pinned(args.census, args.census_sha256)
    excluded_data = read_pinned(args.exclusions, args.exclusions_sha256)
    con = duckdb.connect()
    raw = defaultdict(set)
    for doi, role, r in con.execute(
        "SELECT DISTINCT normalized_doi,role,bacdive_id FROM read_parquet(?)", [str(args.mentions)]
    ).fetchall():
        require(
            doi and role in {"reference_doi", "bibliography_doi"} and r > 0, "Invalid native pair"
        )
        raw[doi].add(r)
    with io.StringIO(census_data.decode(), newline="") as f:
        census = {int(row[0]) for row in csv.reader(f, delimiter="\t")}
    excluded = set(excluded_data.decode().splitlines())
    require(excluded <= raw.keys(), "Excluded keys outside native universe")
    data = json.loads(args.plan.read_bytes())
    pilot = data.get("pilot")
    scopes = {data["scope"]: pilot} if pilot is not None else data["scopes"]
    required_scopes = (
        {"all_literal"} if pilot is not None else {"all_literal", "excluding_straininfo"}
    )
    require(set(scopes) == required_scopes, "Invalid scope list")
    supplied = defaultdict(lambda: defaultdict(set))
    for row in csv_gz(args.candidates):
        ids = supplied[row["scope"]][row["doi"]]
        r = int(row["bacdive_id"])
        require(r not in ids, "Duplicate candidate")
        ids.add(r)
    prior = prior_supplemental_routes(csv_gz(args.routes))
    require(
        set(supplied) <= set(prior) == {"all_literal", "excluding_straininfo"},
        "Unknown input scope",
    )
    for path, key in ((args.candidates, "candidates"), (args.routes, "routes")):
        require(
            hashlib.sha256(path.read_bytes()).hexdigest() == data["inputs"][key],
            "Plan input pin differs",
        )
    results, chosen = {}, set()
    for scope, plan in scopes.items():
        native = {k: v for k, v in raw.items() if scope == "all_literal" or k not in excluded}
        forced = {next(iter(v)) for v in native.values() if len(v) == 1} - census
        paid = forced | census
        residual = {k: v for k, v in native.items() if v.isdisjoint(paid)}
        if pilot is not None:
            require(len(plan["record_for_key"]) == 1, "Pilot must contain exactly one key")
            key = next(iter(plan["record_for_key"]))
            residual = {key: residual[key]}
            supplied[scope] = {key: supplied[scope][key]}
            prior[scope] = {key: prior[scope][key]}
        require(residual == supplied[scope], "Candidate membership differs from native residual")
        require(
            residual.keys() == prior[scope].keys()
            and all(prior[scope][k] in v for k, v in residual.items()),
            "Previous plan has missing or non-native assignments",
        )
        result = verify_certificate(residual, plan, prior[scope])
        if args.glpsol:
            result["independent_glpk_optimum"] = exact_mip(args.glpsol, residual)
            require(
                result["lower"] <= result["independent_glpk_optimum"] <= result["upper"],
                "GLPK optimum lies outside the certified interval",
            )
        result.update(
            {
                "keys": len(residual),
                "candidate_pairs": sum(map(len, residual.values())),
                "prior_records": len(set(prior[scope].values())),
                "mandatory_records": len(forced),
                "total_additional_records": len(forced) + result["upper"],
            }
        )
        results[scope] = result
        chosen.update(plan["records"])
    eligible = json.loads(args.eligibility.read_bytes())
    full_manifest = json.loads(args.native_manifest.read_bytes())
    require(
        eligible["graph_occurrences"]["excluded"]["any_explicit_locator"] == 0,
        "Explicit locators can be ineligible",
    )
    require(
        eligible["release_manifest_sha256"] == full_manifest["release_manifest_sha256"]
        and eligible["edge_member_sha256"] == full_manifest["release_edge_member_sha256"],
        "Native and eligibility releases differ",
    )
    pins = [
        (args.eligibility, full_manifest["eligibility_join_sha256"]),
        (args.bridge, eligible["bridge_sha256"]),
        (args.witnesses, full_manifest["witnesses"]["sha256"]),
        (args.mentions, full_manifest["mentions"]["sha256"]),
    ]
    for path, expected in pins:
        with path.open("rb") as f:
            require(
                hashlib.file_digest(f, "sha256").hexdigest() == expected,
                "Unexpected hash for " + path.name,
            )
    rows = get_witnesses(con, chosen, args.witnesses, args.bridge, args.partitions)
    return {
        "scopes": results,
        "records": [
            dict(zip(("bacdive_id", "ordinal", "occurrence_id", "row_sha256"), r)) for r in rows
        ],
        "release_manifest_sha256": eligible["release_manifest_sha256"],
        "edge_member_sha256": eligible["edge_member_sha256"],
        "census_sha256": args.census_sha256,
        "exclusions_sha256": args.exclusions_sha256,
        "record_witnesses_verified": len(rows),
        "plan_sha256": hashlib.sha256(args.plan.read_bytes()).hexdigest(),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in [
        "plan",
        "candidates",
        "routes",
        "mentions",
        "census",
        "exclusions",
        "witnesses",
        "bridge",
        "eligibility",
        "native-manifest",
    ]:
        parser.add_argument("--" + key, type=Path, required=True)
    parser.add_argument(
        "--partitions",
        required=True,
        help="Parquet path or wildcard for frozen release row bytes and identities",
    )
    parser.add_argument("--census-sha256", required=True, help="Trusted sealed census input digest")
    parser.add_argument(
        "--exclusions-sha256", required=True, help="Trusted sealed key exclusions input digest"
    )
    parser.add_argument(
        "--glpsol", type=Path, help="GLPK executable for a second integer optimization"
    )
    print(json.dumps(audit(parser.parse_args()), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()

"""Join a frozen source-position map with two dated library inventories and a physical census.

EdgeMech #321, 2026-12-11. A private pinned contract names the inputs and one
actual original. Emit bibliographic counts and opaque locators for the unique
body-backed sources outside the census. No biological field values are read out.
"""
import argparse
import csv
import gzip
import io
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from authored_publication_worklist_20261210 import encoded
from bacdive_private_report_20261210 import publish
from bacdive_seven_family_key_union_20261211 import candidates
from catalog_bacdive_dois_20261209 import doi_literals
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

TIERS = ("body", "abstract", "other_bytes", "catalog_only", "unlisted")
COLUMNS = ("ordinal", "row_sha256", "reference_item", "doi", "m1", "m5", "prior_scope", "named_control")


def holdings(doc, host, roster):
    require(doc["host"] == host and doc["only_doi"] is None
            and doc["roster_sha256"] == roster and doc["selected_roster_keys"] == 84671, "Different host measurement")
    tiers = defaultdict(set)
    for item in doc["objects"]:
        require(item["doi_alias_count"] == 1 and len(item["matching_dois"]) == 1, "Ambiguous DOI aliases")
        doi, = item["matching_dois"]
        require(item["state"] in {"verified_local_bytes", "catalog_only"}, "Unknown availability state")
        if item["state"] == "catalog_only":
            tier = "catalog_only"
        elif item["kind"] in {"pdf", "fulltext"}:
            tier = "body"
        elif item["kind"] == "abstract":
            tier = "abstract"
        else:
            tier = "other_bytes"
        tiers[doi].add(tier)
    return tiers


def identity_table(data):
    out = {}
    for n, identifier, sha, *_ in csv.reader(io.StringIO(data.decode()), delimiter="\t"):
        require(int(n) not in out, "Repeated prior original")
        out[int(n)] = (identifier, sha)
    return out


def bound_items(row, envelope):
    """Check every candidate DOI against its uniquely resolved, same-record numbered source item."""
    direct, common, possible = candidates(row)
    owners = defaultdict(set)
    for candidate in row["candidates"]:
        resolved = set()
        for binding in candidate["reference_bindings"]:
            pointer, = binding["candidate_items"]
            require(re.fullmatch(rf"/{envelope['record_index']}/Reference(?:/(?:0|[1-9][0-9]*))?", pointer),
                    "Invalid numbered reference pointer")
            item = envelope["citation_items"].get(pointer)
            # The sparse citation table omits items having no DOI or PMID.
            if item is None:
                continue
            require(item["role"] == "reference_doi", "Wrong source item role")
            for locator, raw, doi in item["dois"]:
                require(locator == pointer + "/doi~1url" and isinstance(raw, str)
                        and list(doi_literals(raw)) == [(raw, 0, len(raw), doi)],
                        "Different typed DOI locator or token")
                resolved.add(doi)
                owners[doi].add(pointer)
        require(resolved == set(candidate["doi"]), "Source references disagree with candidate DOIs")
    return direct, common, possible, owners


def levels(keys, lookup):
    return set().union(*(lookup.get(key, {"unlisted"}) for key in keys))


def best(observations):
    return min(observations, key=TIERS.index, default="no_field_doi")


def measure(blob, control, full, maps, census, prior, prior_sources):
    stats, works, census_hits, prior_hits = Counter(), defaultdict(set), Counter(), Counter()
    seen, roster, multiple_keys = set(), [], set()
    body_overlap = {"census": set(), "prior": set()}
    inclusive = Counter()
    held_positions = defaultdict(set)
    with gzip.GzipFile(fileobj=io.BytesIO(blob)) as stream:
        for line in stream:
            envelope = json.loads(line)
            for row in envelope["originals"]:
                ordinal = row["ordinal"]
                if not full and ordinal != control["ordinal"]:
                    continue
                require(ordinal not in seen, "Repeated eligible ordinal")
                seen.add(ordinal)
                identity = (row["occurrence_id"], row["row_sha256"])
                for previous in (census, prior):
                    if ordinal in previous:
                        require(identity == previous[ordinal], "Original identity differs across inputs")
                direct, common, possible, owners = bound_items(row, envelope)
                unique = len(row["candidates"]) == 1
                scope = "one_position" if unique else "alternatives"
                stats[scope, "originals"] += 1
                if ordinal in census:
                    census_hits[scope] += 1
                if ordinal in prior:
                    prior_hits[scope] += 1
                for host, lookup in maps.items():
                    observations = levels(possible, lookup)
                    tier = best(observations)
                    stats[scope, host, tier] += 1
                    for kind in observations:
                        inclusive[scope, host, kind] += 1
                        if unique and kind in {"abstract", "body"}:
                            candidate, = row["candidates"]
                            held_positions[host, kind].add((envelope["record_index"], candidate["source"],
                                                            tuple(candidate["position"])))
                    if not unique:
                        stats["common_to_all_alternatives", host, best(levels(common, lookup))] += 1
                for doi in possible:
                    works[scope].add(doi)
                    if not unique and doi not in common:
                        multiple_keys.add(doi)
                if not unique:
                    continue
                for doi in sorted(direct):
                    if "body" not in maps["union"].get(doi, set()):
                        continue
                    require(len(owners[doi]) == 1, "Body-backed DOI has multiple immediate reference items")
                    pointer, = owners[doi]
                    old = ordinal in prior
                    if ordinal in census:
                        body_overlap["census"].add(ordinal)
                    if old:
                        body_overlap["prior"].add(ordinal)
                    if ordinal not in census:
                        roster.append((ordinal, row["row_sha256"], pointer, doi,
                                       best(levels({doi}, maps["m1"])), best(levels({doi}, maps["m5"])),
                                       "prior_original" if old else ("prior_work" if doi in prior_sources else "outside_prior"),
                                       ordinal == control["ordinal"]))
            if not full and control["ordinal"] in seen:
                break
    rows = sorted(roster)
    controls = [list(r[:6]) for r in rows if r[0] == control["ordinal"]]
    require(controls == [[control[key] for key in COLUMNS[:6]]], "Single original, source item or holdings differ")
    totals = {" ".join(k): v for k, v in sorted(stats.items())}
    overlaps = {}
    for name, table in (("census", census_hits), ("prior", prior_hits)):
        overlaps[name] = {k: table[k] for k in ("one_position", "alternatives")}
        overlaps[name]["unique_body_backed"] = len(body_overlap[name])
    body_keys = {r[3] for r in rows}
    output = {"originals": len(seen), "rows_by_best_availability": totals, "overlaps": overlaps,
              "rows_by_inclusive_availability": {" ".join(k): v for k, v in sorted(inclusive.items())},
              "distinct_held_single_source_positions": {" ".join(k): len(v) for k, v in sorted(held_positions.items())},
              "distinct_keys_by_position_count": {k: len(v) for k, v in works.items()},
              "distinct_keys_on_some_alternatives": len(multiple_keys), "listed_originals": len({r[0] for r in rows}),
              "listed_doi_keys": len(body_keys), "listed_keys_from_prior_worklist": len(body_keys & prior_sources)}
    buf = io.StringIO()
    writer = csv.writer(buf, delimiter="\t", lineterminator="\n")
    writer.writerow(COLUMNS)
    writer.writerows(rows)
    return output, buf.getvalue().encode()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("phase", choices=("pilot", "full"))
    for name in ("root", "out", "contract"):
        p.add_argument("--" + name, type=Path, required=True)
    p.add_argument("--contract-sha", required=True)
    args = p.parse_args()
    c = json.loads(checked_file(args.contract, args.contract_sha))
    source = {role: checked_file(args.root / path, sha) for role, (path, sha) in c["inputs"].items()}
    maps = {h: holdings(json.loads(source[h]), h, c["roster_sha256"]) for h in ("m1", "m5")}
    maps["union"] = {key: maps["m1"].get(key, set()) | maps["m5"].get(key, set())
                     for key in set(maps["m1"]) | set(maps["m5"])}
    census, prior = (identity_table(source[k]) for k in ("census", "prior_originals"))
    prior_sources = set(json.loads(source["prior_works"])["sources"])
    require((len(census), len(prior), len(prior_sources)) == tuple(c["previous_counts"]), "Wrong prior populations")

    def result(full):
        summary, table = measure(source["family"], c["control"], full, maps, census, prior, prior_sources)
        if full:
            require(summary["originals"] == c["expected_originals"], "Wrong source population")
        summary.update(contract_sha256=args.contract_sha, body_roster_sha256=digest(table))
        return encoded(summary), table

    args.out.mkdir(mode=0o700, parents=True, exist_ok=True)
    pilot = result(False)
    for name, data in zip(("pilot.json", "pilot.tsv"), pilot, strict=True):
        if args.phase == "pilot":
            publish(args.out / name, data, allow_identical=True)
        else:
            require((args.out / name).read_bytes() == data, "Saved bibliographic control differs")
    if args.phase == "full":
        for name, data in zip(("full.json", "body-backed.tsv"), result(True), strict=True):
            publish(args.out / name, data, allow_identical=True)


if __name__ == "__main__":
    main()

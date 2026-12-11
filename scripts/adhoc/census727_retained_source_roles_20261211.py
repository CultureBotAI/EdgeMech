"""Project retained source citations onto the sealed 414-case remainder, 2026-12-11.

Read only the pinned Task103 roster and prior source maps. Write an independent
private pilot or full role projection for the 727-census attachment PR.
"""

import argparse
import csv
import gzip
import hashlib
import io
import json
import subprocess
from collections import Counter
from contextlib import contextmanager
from pathlib import Path

from bacdive_private_report_20261210 import publish

ROSTER = "task103-citation-index-727-20261211/index-414.tsv"
BACTO = "bactotraits-native-citation-lookup-20261210/full-732.json.gz"
DEPOSITS = "bactotraits-deposit-identity-20261210/full-737.json.gz"
ATCC = "bactotraits-atcc-identifiers-20261210/full.json.gz"
LPSN = "lpsn-release-native-mentions-20261210/full-portable.json.gz"
LPSN_FIELDS = "wei-gu-publication-endpoints-20261210/nine-lpsn-publication-fields.json"
PREGO = "prego-publication-habitats-20261210/full-archive.json"
MED = "prego-native-pmid-metadata-20261210/full.json.gz"
RHEA = "rhea-product-med-citation-join-20261211/full.json.gz"
RHEA_INPUT = "rhea-release-input-chemistry-20261210/full.json"
RHEA_XREF = "rhea-release-xref-sources-20261210/full-final.json"
LITERATURE = "literature-463-bacdive-citations-20261210/full-certified.json"
ASSEMBLY = "microbedecoder-assembly-bacdive-8143194/strain-bound.json"
PINS = {
    ROSTER: "af05cf018b76d28abb6d3372292975f667b416666aab9fa489aee5d50129ac5c",
    BACTO: "e06226a43d651346f642fa2a2b84357fb9fdb5ee201262d7d4bfe459d31963d8",
    DEPOSITS: "37c0124f51f527adc03d905334b155afb1d7c7662541a40869ca6f5d563617af",
    ATCC: "4c67ec8ef150dd06bf4a49890d68f1f43556a70ad15f232ce990525e840615cf",
    LPSN: "36444c3bef43a98bd5984469917598aafc6ec8e6fa23e2b39834d6182adadaaf",
    LPSN_FIELDS: "466648be9d3fbbe14243653f5508bc16b06a5d5a708640709a571a7a8310bfdd",
    PREGO: "39ad81ff7f10a2afbdb9d3380767228dd2daa229b5bd6a22dc6d8741785f1b47",
    MED: "12b3c602d8e3a975cf8d7093df6830f64d6362fdf9201d2f3b45f7a76474b22d",
    RHEA: "d156a9d11e71f115f4fffd1b66661c2b17ed8e34be08ccab53661dc6a47092fc",
    RHEA_INPUT: "a5614e7efafc83d8c8506b2865ac2e253fff3029a1f98cfdc0ad354f6da35f9f",
    RHEA_XREF: "0281146b629b9c669fa35993a5383db4a42239224994c699920e9630770f72d6",
    LITERATURE: "3c3486e122911ef9b5e4d08f419392afb266cec766908321b8510f70dfe4cee7",
    ASSEMBLY: "82e0464256d9820f897bace7a0702c72bdac15a7065b300a26ed496bbc6b20cf",
}
PILOT = 16836090


@contextmanager
def verified(root, name):
    with (root / name).open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != PINS[name]:
            raise ValueError(f"Input digest mismatch: {name}")
        stream.seek(0)
        yield stream


def small_json(root, name):
    with verified(root, name) as stream:
        if name.endswith(".gz"):
            with gzip.open(stream) as decoded:
                return json.load(decoded)
        return json.load(stream)


# Stream the large maps with jq. Only matched array records or requested
# dictionary entries cross the pipe into Python.
ROWS = """
fromstream(2 | truncate_stream(inputs | select(.[0][0] == $section)))
| select($wanted[(.ordinal|tostring)])
"""
KEYS = """
reduce (inputs | select(length == 2 and .[0][0] == $section and $wanted[.[0][1]]))
as $event ({}; setpath($event[0][1:]; $event[1]))
"""


def read_table(root, name, section, wanted, query):
    selectors = json.dumps(dict.fromkeys(map(str, wanted), True))
    command = [
        "jq",
        "-cn",
        "--stream",
        "--arg",
        "section",
        section,
        "--argjson",
        "wanted",
        selectors,
        query,
    ]
    with verified(root, name) as stream:
        if name.endswith(".gz"):
            with subprocess.Popen(["gzip", "-dc"], stdin=stream, stdout=subprocess.PIPE) as unpack:
                result = subprocess.run(
                    command, stdin=unpack.stdout, capture_output=True, check=True
                )
                unpack.stdout.close()
                if unpack.wait() != 0:
                    raise ValueError(f"Decompression failed: {name}")
        else:
            result = subprocess.run(command, stdin=stream, capture_output=True, check=True)
    return [json.loads(line) for line in result.stdout.splitlines()]


def checked_case(cases, row):
    case = cases[row["ordinal"]]
    if (case["occurrence_id"], case["row_sha256"]) != (row["occurrence_id"], row["row_sha256"]):
        raise ValueError(f"Inconsistent physical identity at {row['ordinal']}")
    return case


def role(kind, name, value, **context):
    return {"kind": kind, "role": name, "value": value, **context}


def attachment(case, source, evidence, roles):
    case["attachments"].append({"source": source, "evidence": evidence, "roles": roles})


def source_fields(row, *fields):
    return {k: row[k] for k in fields}


def collect(root, cases):
    def by_source(name):
        return [n for n, case in cases.items() if case["primary_knowledge_source"] == name]

    bacto = by_source("infores:bactotraits")
    if bacto:
        for row in read_table(root, BACTO, "rows", bacto, ROWS):
            case = checked_case(cases, row)
            roles = [role("doi", "record_typed_key", k) for k in row["record_typed_keys"]]
            roles.extend(role("doi", "field_typed_key", k) for k in row["field_typed_keys"])
            attachment(case, BACTO, row, roles)
        for name in (DEPOSITS, ATCC):
            rows = read_table(root, name, "occurrences", bacto, ROWS)
            if rows:
                (sources,) = read_table(
                    root, name, "sources", [r["native_line"] for r in rows], KEYS
                )
                for row in rows:
                    source = sources[str(row["native_line"])]
                    roles = [
                        role("doi", "deposit_corroboration_record_typed_key", k)
                        for k in source["typed_record_keys"]
                    ]
                    attachment(
                        checked_case(cases, row),
                        name,
                        {"native_line": row["native_line"], "source": source},
                        roles,
                    )

    lpsn = by_source("infores:lpsn")
    if lpsn:
        taxa = {f"lpsn:{r['id']}": r for r in small_json(root, LPSN_FIELDS)}
        for row in read_table(root, LPSN, "originals", lpsn, ROWS):
            case = checked_case(cases, row)
            native = taxa[row["taxon"]]
            doi = native["publication_doi"]
            if row["publication"] != "doi:" + doi or row["status"] != "exact":
                raise ValueError(f"Native LPSN publication identity differs at {row['ordinal']}")
            attachment(case, LPSN, row, [role("doi", "native_mentions_subject", doi)])
            attachment(
                case,
                LPSN_FIELDS,
                native,
                [
                    role("doi", "taxon_publication_doi", doi),
                    role("pmid", "taxon_publication_pmid", native["publication_pmid"]),
                    role("doi", "ijsem_list_doi", native["ijsem_list_doi"]),
                ],
            )

    prego = by_source("infores:prego")
    if prego:
        med = small_json(root, MED)
        observations = {r["ordinal"]: r for r in med["occurrences"]}
        for row in read_table(root, PREGO, "rows", prego, ROWS):
            case = checked_case(cases, row)
            roles = [role("pmid", "native_source_pmid", p) for p in row["source_pmids"]]
            attachment(case, PREGO, row, roles)
            target = observations.get(row["ordinal"])
            if target is None:
                continue
            checked_case(cases, target)
            if target["source_pmids"] != row["source_pmids"]:
                raise ValueError(f"PREGO native PMID list differs at {row['ordinal']}")
            for pmid in target["selected_native_pmids"]:
                article = med["articles"][pmid]
                for response, observed in article["observations"].items():
                    if observed["pmid"] != pmid:
                        raise ValueError("MED returned a different PMID")
                    roles = (
                        [
                            role(
                                "doi",
                                "external_med_doi_for_native_pmid",
                                observed["doi"],
                                pmid=pmid,
                            )
                        ]
                        if observed["doi"]
                        else []
                    )
                    attachment(
                        case,
                        MED,
                        {
                            "source_pmid": pmid,
                            "response_sha256": response,
                            "status": article["status"],
                            "observed": observed,
                        },
                        roles,
                    )

    rhea = by_source("infores:rhea")
    if rhea:
        bindings = []
        for name, section in (
            (RHEA, "physical_originals"),
            (RHEA_INPUT, "rows"),
            (RHEA_XREF, "rows"),
        ):
            bindings.extend((name, r) for r in read_table(root, name, section, rhea, ROWS))
        (reactions,) = read_table(
            root, RHEA, "reactions", [r["subject"] for _, r in bindings], KEYS
        )
        pmids = {p for reac in reactions.values() for p in reac["pmids"]}
        (pairing,) = read_table(root, RHEA, "native_pmid_evidence", pmids, KEYS)
        for name, row in bindings:
            case = checked_case(cases, row)
            reaction = reactions.get(row["subject"])
            if reaction is None:
                attachment(
                    case,
                    name,
                    {
                        "subject": row["subject"],
                        "scope": "Subject absent from the retained product citation map",
                    },
                    [],
                )
                continue
            evidence = {
                "physical_subject_source": name,
                "subject": row["subject"],
                "reaction": reaction,
                "same_item_status_by_pmid": {p: pairing[p] for p in reaction["pmids"]},
            }
            roles = [role("pmid", "native_reaction_pmid", p) for p in reaction["pmids"]]
            attachment(case, RHEA, evidence, roles)

    literature = by_source("infores:microbedecoder-literature")
    if literature:
        doc = small_json(root, LITERATURE)
        for row in doc["rows"]:
            if row["ordinal"] not in literature:
                continue
            native = doc["native_rows"][str(row["native_record"])]
            roles = [
                role("doi", "producer_paper_" + k, doi)
                for k, values in row["paper_keys_by_role"].items()
                for doi in values
            ]
            raw = doc["bacdive_records"].get(str(native["owner_raw_index"]))
            if raw:
                for hit in raw["doi_occurrences"]:
                    if hit.get("normalized_doi"):
                        roles.append(
                            role(
                                "doi",
                                "strain_" + hit["role"],
                                hit["normalized_doi"],
                                raw_mention=hit,
                            )
                        )
            evidence = {"row": row, "native_owner": native}
            attachment(checked_case(cases, row), LITERATURE, evidence, roles)

    if 8143194 in cases:
        item = small_json(root, ASSEMBLY)
        case = checked_case(cases, item["release"])
        evidence = source_fields(
            item,
            "source_record",
            "source_identity",
            "bacdive_record_index",
            "identity",
            "evidence_extent",
        )
        roles = [
            role("doi", "strain_" + hit["role"], hit["normalized_doi"], raw_mention=hit)
            for hit in item["doi_mentions"]
        ]
        attachment(case, ASSEMBLY, evidence, roles)


def project(root, pilot):
    with verified(root, ROSTER) as stream:
        rows = list(csv.DictReader(io.StringIO(stream.read().decode()), delimiter="\t"))
    if len(rows) != 414 or len({r["ordinal"] for r in rows}) != 414:
        raise ValueError("Different 414-case roster")
    cases = {}
    for row in rows:
        n = int(row["ordinal"])
        if not pilot or n == PILOT:
            cases[n] = {
                **source_fields(
                    row, "occurrence_id", "row_sha256", "primary_knowledge_source", "census_role"
                ),
                "ordinal": n,
                "attachments": [],
            }
    collect(root, cases)
    counts = Counter(
        (r["kind"], r["role"]) for c in cases.values() for a in c["attachments"] for r in a["roles"]
    )
    return {
        "source_inputs": PINS,
        "cases": list(cases.values()),
        "cases_with_retained_role": sum(
            any(a["roles"] for a in c["attachments"]) for c in cases.values()
        ),
        "role_incidences": [
            {"kind": k, "role": r, "count": n} for (k, r), n in sorted(counts.items())
        ],
        "count_scope": "Count each retained identifier entry. A case, source and role may have "
        "several entries. Identifiers can recur within or across sources.",
        "scientific_reviews_added": 0,
    }


def encoded(value):
    return (json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--pilot", action="store_true")
    group.add_argument("--verified-pilot", type=Path)
    args = parser.parse_args()
    canary = project(args.root, True)
    if not any(a["roles"] for a in canary["cases"][0]["attachments"]):
        raise ValueError("Pilot must exercise a positive source role")
    if args.pilot:
        name, result = "pilot.json", canary
    else:
        if args.verified_pilot.read_bytes() != encoded(canary):
            raise ValueError("Saved one-case projection differs")
        name, result = "retained-source-roles-414.json", project(args.root, False)
        if next(c for c in result["cases"] if c["ordinal"] == PILOT) != canary["cases"][0]:
            raise ValueError("Full run differs from the positive canary")
    args.out.mkdir(mode=0o700, parents=True, exist_ok=True)
    publish(args.out / name, encoded(result), allow_identical=True)


if __name__ == "__main__":
    main()

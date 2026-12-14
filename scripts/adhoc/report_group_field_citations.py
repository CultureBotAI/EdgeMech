"""Group confirmed September field citations by source, predicate and indexed work.

Inputs are pinned release rows, the physical citation index, a dated review
cohort, and two saved holdings measurements. Writes three TSVs and measurement
metadata for EdgeMech coverage, 2026-12-14.
"""

import argparse
import csv
import gzip
import hashlib
import io
import json
from collections import Counter, defaultdict
from contextlib import contextmanager
from pathlib import Path

from bacdive_oxygen_citation_paths import PINS, RELEASE, verified_database
from bacdive_product_citation_coverage_20261213 import checked_bytes
from bacdive_product_citation_paths import MANIFEST_SHA
from build_qualified_field_pair_index import rows
from compare_bacdive_aerobe_pairs_1111_20261213 import staged_output
from kg_microbe_curation.identity import occurrence_id

INDEX = (
    "qualified-field-pair-index-1114-20261214/bacdive-qualified-physical-citations.sqlite",
    "e2b7bb22f6b497c1785a3f4a65a742841cc7f578a1d345c2396d7b8adc04a7ae",
)
GROUPS = (
    "non-subclass-ordinal-coverage-1116-20261214/groups.tsv",
    "cdf73798c0cb6d2dab977906048c37b1582b6f56435112ff5b0d39ec0d95ccee",
)
STATUS = (
    "non-subclass-ordinal-coverage-1116-20261214/coverage.bin",
    "9cdc8d4a6381e1153ef4b91e0c74d185d05ea526cc58d28ce6505291871d7743",
)
NATIVE_SHA = "82fadd10ca92289a5253388bc1f272c553f79f285f2bef344f79115d513237f0"
HOSTS = {
    "m1": (
        "native-doi-holdings-85186-20261213/m1-full.json",
        "f6d71ce7a8ca99998f1e76001bcb97c563f7c1b921d1a30b85dc097bc64b00d6",
    ),
    "m5": (
        "library-bacdive-availability-0600-20261212/m5-full.json",
        "ac55675ff78bd9e60ebf332c37d01a2a5810cb4284ccf368ab3b21c7e147e9d4",
    ),
}
COMPILATION = "10.1128/msphere.00237-17"
COHORTS = {"combined": 4, "public_m5": 16, "registered_m5": 64}
TEMP_ROOT = "bacdive-temperature-class-citation-coverage-1115-20261214"
TEMPERATURE = (
    f"{TEMP_ROOT}/comparison/full/candidate-pairs.tsv",
    "a577058c241400d3c597118202824faf533508f659f85be6eecc8192ceaa051d",
)
ROSTER = (
    f"{TEMP_ROOT}/downloads/publisher-inclusive/by-doi.tsv.gz",
    "1e195b843d47ab548adb5bd6c02763142e14e25a336d9f313731c983e032a7e4",
)


def read_pinned(root, operand):
    name, sha = operand
    return checked_bytes(root / name, sha)


def body_keys(root, aliases):
    bodies, dates = {}, {}
    for host, operand in HOSTS.items():
        report = json.loads(read_pinned(root, operand))
        if (
            report["host"],
            report["roster_sha256"],
            report["selected_roster_keys"],
            report["only_doi"],
        ) != (host, NATIVE_SHA, 84671, None):
            raise ValueError(f"Unexpected native roster for {host}")
        dates[host] = report["finished"]
        bodies[host] = {
            aliases[doi]
            for obj in report["objects"]
            if obj["state"] == "verified_local_bytes" and obj["kind"] in {"pdf", "fulltext"}
            for doi in obj["matching_dois"]
        }
    return bodies, dates


@contextmanager
def compressed_rows(path):
    with path.open("xb") as raw, gzip.GzipFile(filename="", fileobj=raw, mode="wb", mtime=0) as gz:
        with io.TextIOWrapper(gz, encoding="utf-8", newline="") as f:
            writer = csv.writer(f, delimiter="\t", lineterminator="\n")
            writer.writerow(
                (
                    "ordinal",
                    "occurrence_id",
                    "row_sha256",
                    "source",
                    "predicate",
                    "literal_doi",
                    "indexed_work",
                    "ordinal_status",
                    "m1_body",
                    "m5_body",
                    "temperature_keyword",
                )
            )
            yield writer


def collect(release, status, candidates, temperatures, groups, aliases, bodies, writer):
    counts = defaultdict(Counter)
    by_doi = defaultdict(Counter)
    found = 0
    whole = hashlib.sha256()
    with release.open("rb") as f:
        header = next(f)
        whole.update(header)
        columns = header.rstrip(b"\r\n").split(b"\t")
        source, predicate = columns.index(b"primary_knowledge_source"), columns.index(b"predicate")
        for n, raw in enumerate(f, 1):
            whole.update(raw)
            if n not in candidates:
                continue
            occurrence, sha, doi = candidates[n]
            work = aliases[doi]
            if hashlib.sha256(raw).hexdigest() != sha or status[n - 1] & 3 != 3:
                raise ValueError(f"Physical release or eligibility mismatch at {n}")
            fields = raw.rstrip(b"\n").split(b"\t", max(source, predicate) + 1)
            group = fields[source].decode(), fields[predicate].decode()
            if group not in groups:
                raise ValueError(f"Group absent from dated census at {n}")
            found += 1
            count = counts[*group, work]
            count["qualified_originals"] += 1
            by_doi[doi]["eligible"] += 1
            if n in temperatures:
                expected = occurrence_id(
                    manifest_sha256=MANIFEST_SHA,
                    member=Path(RELEASE).name,
                    member_sha256=PINS[RELEASE],
                    row_number=n,
                    row_sha256=sha,
                )
                if (
                    occurrence != expected
                    or fields[columns.index(b"object")].decode() != temperatures[n]
                ):
                    raise ValueError(f"Temperature keyword identity mismatch at {n}")
                count["temperature_keyword_originals"] += 1
            writer.writerow(
                (
                    n,
                    occurrence,
                    sha,
                    *group,
                    doi,
                    work,
                    status[n - 1],
                    int(work in bodies["m1"]),
                    int(work in bodies["m5"]),
                    int(n in temperatures),
                )
            )
            for name, bit in COHORTS.items():
                count[name + "_documented"] += bool(status[n - 1] & bit)
                count[name + "_authored"] += bool(status[n - 1] & (bit * 2))
                by_doi[doi][name] += bool(status[n - 1] & bit)
    if whole.hexdigest() != PINS[RELEASE] or n != len(status) or found != len(candidates):
        raise ValueError("Release or physical membership mismatch")
    return counts, by_doi


def reconcile(root, wanted, aliases, by_doi):
    seen = set()
    with gzip.open(io.BytesIO(read_pinned(root, ROSTER)), "rt", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f, delimiter="\t"):
            key = row["doi"]
            if key in seen or key not in aliases:
                raise ValueError(f"Roster identity mismatch for {key}")
            seen.add(key)
            if wanted is not None and aliases[key] != wanted:
                continue
            for column, group in (
                ("eligible", "eligible"),
                ("mixed", "combined"),
                ("public_m5", "public_m5"),
                ("registered_m5", "registered_m5"),
            ):
                if int(row[f"temperature_signed_union_{column}"]) != by_doi[key][group]:
                    raise ValueError(f"Qualified DOI count mismatch for {key} in {group}")
    if seen != aliases.keys():
        raise ValueError("The complete roster and the lookup have different DOI identities")


def write_tsv(path, fields, records):
    with path.open("x", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fields, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(records)


def build(root, release, out, wanted):
    if wanted is not None and not wanted.strip():
        raise ValueError("The selected work cannot be empty")
    groups = {(r["source"], r["predicate"]): r for r in rows(read_pinned(root, GROUPS))}
    status = read_pinned(root, STATUS)
    with verified_database(root / INDEX[0], INDEX[1]) as db:
        aliases = dict(db.execute("SELECT doi,indexed_work FROM works"))
        if wanted is not None and wanted not in aliases.values():
            raise ValueError("Work missing from the indexed roster")
        query = "SELECT ordinal,occurrence_id,row_sha256,doi FROM citation_coverage"
        args = ()
        if wanted is not None:
            query += " WHERE indexed_work=?"
            args = (wanted,)
        selected = {}
        for n, occurrence, sha, doi in db.execute(query, args):
            if n in selected:
                raise ValueError(f"This frozen index has multiple qualified works at ordinal {n}")
            selected[n] = occurrence, sha, doi
    temperatures = {}
    for r in rows(read_pinned(root, TEMPERATURE)):
        if r["reference_status"] != "same_doi_on_all_references":
            continue
        doi = r["doi"]
        if wanted is not None and aliases[doi] != wanted:
            continue
        n = int(r["ordinal"])
        if n in selected:
            raise ValueError(f"Temperature source duplicates an already included original at {n}")
        temperatures[n] = r["endpoint"]
        selected[n] = r["occurrence_id"], r["row_sha256"], doi
    bodies, dates = body_keys(root, aliases)
    with staged_output(out, directory=True) as destination:
        with compressed_rows(destination / "physical-citations.tsv.gz") as writer:
            counts, by_doi = collect(
                release, status, selected, temperatures, groups, aliases, bodies, writer
            )
        reconcile(root, wanted, aliases, by_doi)
        save(destination, counts, groups, bodies, wanted, dates)


def save(destination, counts, groups, bodies, wanted, dates):
    fields = [
        "qualified_originals",
        "temperature_keyword_originals",
        *(f"{name}_{scope}" for name in COHORTS for scope in ("documented", "authored")),
    ]
    articles = []
    totals = defaultdict(Counter)
    for (source, predicate, work), count in sorted(counts.items()):
        m1, m5 = work in bodies["m1"], work in bodies["m5"]
        articles.append(
            dict(
                source=source,
                predicate=predicate,
                indexed_work=work,
                **{field: count[field] for field in fields},
                m1_body=int(m1),
                m5_body=int(m5),
            )
        )
        group = totals[source, predicate]
        group["qualified_originals"] += count["qualified_originals"]
        group["temperature_keyword_originals"] += count["temperature_keyword_originals"]
        group["cited_works"] += 1
        group["any_host_body_originals"] += (m1 or m5) * count["qualified_originals"]
        group["m5_body_originals"] += m5 * count["qualified_originals"]
        if m5 and work != COMPILATION:
            group["m5_other_body_works"] += 1
            group["m5_other_body_originals"] += count["qualified_originals"]
            group["outside_combined_with_m5_other_body"] += (
                count["qualified_originals"] - count["combined_documented"]
            )
            group["outside_public_m5_with_m5_other_body"] += (
                count["qualified_originals"] - count["public_m5_documented"]
            )
    metrics = (
        "qualified_originals",
        "temperature_keyword_originals",
        "cited_works",
        "any_host_body_originals",
        "m5_body_originals",
        "m5_other_body_works",
        "m5_other_body_originals",
        "outside_combined_with_m5_other_body",
        "outside_public_m5_with_m5_other_body",
    )
    write_tsv(
        destination / "group-work.tsv",
        ["source", "predicate", "indexed_work", *fields, "m1_body", "m5_body"],
        articles,
    )
    write_tsv(
        destination / "groups.tsv",
        [*next(iter(groups.values())), *metrics],
        ({**r, **{key: totals[group][key] for key in metrics}} for group, r in groups.items()),
    )
    meta = {
        "selected_work": wanted,
        "cohort_cutoff": 1116,
        "host_finished": dates,
        "qualified_originals": sum(c["qualified_originals"] for c in counts.values()),
        "distinct_indexed_works": len({w for _, _, w in counts}),
        "group_work_rows": len(articles),
        "eligible_groups": len(groups),
        "group_scope": "All eligible non-subclass originals in the dated census. Citation columns use the selected work, or the complete 257-column source snapshot if unfiltered. Temperature citations inherit the reference on the General section.",
        "holdings_scope": "Verified PDF or fulltext in the saved native literal-roster audit, with documented DOI aliases reconciled. A zero indicates no body confirmed by that audit.",
    }
    (destination / "cutoff.json").write_text(json.dumps(meta, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--release", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument(
        "--work", help="One indexed DOI for the real control, or omit for the full population"
    )
    args = parser.parse_args()
    build(args.evidence, args.release, args.out, args.work)

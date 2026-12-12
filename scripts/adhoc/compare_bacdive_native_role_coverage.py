"""Join literal source roles, work holdings and physical witnesses, 2026-12-12.

Inputs are a native BacDive role partition (JSON), a per-work publication
holdings table, and a physical witness table (TSV). They may be gzip-compressed.
Outputs are a per-key roster, role counts and two bounded work lists for the
EdgeMech 809-case coverage comparison. All processing uses retained files.
"""

import argparse
import csv
import gzip
import io
import json
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

MENTIONS = ("unique_field_link", "unlinked_reference", "bibliography")
STATES = ("strict_in_census", "strict_only_outside", "alternatives_only", "zero_candidate")
COLUMNS = (
    "doi", "membership", "native_role", "straininfo_dataset", "eleven_family_partition",
    *MENTIONS, "m1_held", "m1_body", "indexed_pairs", "strict_pairs", "enrolled_strict_pairs",
    "physical_status", "selected_ordinal",
)


def open_text(path):
    opener = gzip.open if path.suffix == ".gz" else open
    return opener(path, "rt", encoding="utf-8", newline="")


def index(rows, selector, scope=None):
    keyed = {}
    for row in rows:
        if scope and row["scope"] != scope:
            continue
        key = row["doi"]
        if selector is not None and selector != key:
            continue
        if not key or key in keyed:
            raise ValueError(f"missing or duplicate DOI: {key!r}")
        keyed[key] = row
    return keyed


def compare(native, holdings, physical):
    if not holdings or holdings.keys() != physical.keys():
        raise ValueError("holdings and all_keys physical rosters must match")
    if any(row["membership"] not in {"literal_only", "both", "external_only"}
           for row in holdings.values()):
        raise ValueError("unexpected v11 membership")
    literal = {key for key, row in holdings.items() if row["membership"] != "external_only"}
    if native.keys() != literal:
        raise ValueError("native DOI set does not match literal-only plus shared members")
    result = []
    for key, holding in holdings.items():
        field = native.get(key)
        role = field["strongest_raw_role"] if field else "external_only"
        mentions = field["raw_mentions"] if field else {}
        dataset = field["straininfo_dataset"] if field else False
        if field and (type(dataset) is not bool or role not in mentions
                      or mentions.keys() - set(MENTIONS)
                      or any(type(n) is not int or n < 1 for n in mentions.values())):
            raise ValueError(f"invalid native role or counts for {key}")
        row = physical[key]
        indexed, strict, enrolled = (int(row[column]) for column in
                                     ("indexed_pairs", "sole_or_all_pairs", "already_enrolled_pairs"))
        if not 0 <= enrolled <= strict <= indexed:
            raise ValueError(f"invalid physical counts for {key}")
        if bool(strict) != bool(row["witness_ordinal"]):
            raise ValueError(f"physical witness and qualifying count disagree for {key}")
        expected_flag = str(int(enrolled > 0)) if strict else ""
        if row["witness_in_census"] != expected_flag:
            raise ValueError(f"physical witness census flag disagrees for {key}")
        held_records = set(filter(None, holding["held_publications"].split("|")))
        body_records = set(filter(None, holding["body_records"].split("|")))
        if not body_records <= held_records:
            raise ValueError(f"body outside verified publication set for {key}")
        status = (STATES[0] if enrolled else STATES[1] if strict
                  else STATES[2] if indexed else STATES[3])
        result.append(dict(zip(COLUMNS, (
            key, holding["membership"], role, int(dataset), field["partition"] if field else "",
            *(mentions.get(kind, 0) for kind in MENTIONS),
            int(bool(held_records)), int(bool(body_records)),
            indexed, strict, enrolled, status, row["witness_ordinal"],
        ), strict=True)))
    return result


def tsv(columns, rows):
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=columns, delimiter="\t", lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue().encode()


def reports(rows, directory):
    (directory / "work-roles.tsv.gz").write_bytes(gzip.compress(tsv(COLUMNS, rows), mtime=0))
    groups = defaultdict(lambda: [0] * 6)
    for r in rows:
        key = (r["membership"], r["native_role"], r["straininfo_dataset"], r["physical_status"])
        totals = groups[key]
        for i, n in enumerate((1, *[r[m] for m in MENTIONS], r["m1_held"], r["m1_body"])):
            totals[i] += n
    cols = ("membership", "native_role", "straininfo_dataset", "physical_status",
            "doi_keys", *MENTIONS, "m1_held_keys", "m1_body_keys")
    (directory / "role-counts.tsv").write_bytes(tsv(cols, (
        dict(zip(cols, (*key, *totals), strict=True)) for key, totals in sorted(groups.items())
    )))
    (directory / "held-bodies-without-strict.tsv").write_bytes(tsv(COLUMNS, (
        row for row in rows if row["m1_body"] and not row["strict_pairs"]
    )))
    (directory / "nondataset-field-without-strict.tsv").write_bytes(tsv(COLUMNS, (
        row for row in rows if row["unique_field_link"] and not row["straininfo_dataset"]
        and not row["strict_pairs"]
    )))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("native", "holdings", "physical", "out"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--doi", help="reduce all three inputs to one exact DOI for the control")
    args = parser.parse_args()
    with open_text(args.native) as src:
        native = index(json.load(src)["rows"], args.doi)
    with open_text(args.holdings) as src:
        holdings = index(csv.DictReader(src, delimiter="\t"), args.doi)
    with open_text(args.physical) as src:
        physical = index(csv.DictReader(src, delimiter="\t"), args.doi, scope="all_keys")
    rows = compare(native, holdings, physical)
    if args.out.exists():
        parser.error(f"output directory exists: {args.out}")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=args.out.parent) as temp:
        staging = Path(temp) / "output"
        staging.mkdir()
        reports(rows, staging)
        staging.rename(args.out)


if __name__ == "__main__":
    main()


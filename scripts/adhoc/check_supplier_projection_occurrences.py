"""Verify selected supplier projections against release lines and their occurrence identities.

Read a dated key-position worksheet, original TSVs, a scope bitmap and the release
manifest. Emit all agreeing physical targets and the per-key evidence behind the
comparison. Independent September reconciliation, 2026-12-14.
"""

import argparse
import csv
import hashlib
import json
import re
import tempfile
from collections import Counter, defaultdict
from operator import itemgetter
from pathlib import Path

from kg_microbe_curation.identity import occurrence_id

KEY = ("subject", "predicate", "object", "primary_knowledge_source")


def row(raw):
    if not raw.endswith(b"\n"):
        raise ValueError("missing line terminator")
    return raw.rstrip(b"\r\n").decode("utf8").split("\t")


def parse_header(raw):
    header = row(raw)
    if len(set(header)) != len(header):
        raise ValueError("duplicate column name")
    return header


def signature(fields, columns):
    return tuple(fields[pos] for pos in columns)


def write_table(path, header, rows):
    with path.open("x", newline="") as stream:
        writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def run(args):
    """Compare supplied worksheet rows. The caller authenticates its scope and source versions."""
    if not re.fullmatch(r"[0-9a-f]{64}", args.release_manifest_sha256):
        raise ValueError("expected a full release manifest digest")
    with args.positions.open(newline="") as source:
        targets = list(csv.DictReader(source, delimiter="\t"))
    by_file = defaultdict(dict)
    for r in targets:
        name = r["source"]
        line = int(r["line"])
        if line in by_file[name]:
            raise ValueError("duplicate source line")
        if r["ontology_occurrences"] != "1":
            raise ValueError("expected a single external ontology witness")
        by_file[name][line] = tuple(r[k] for k in KEY)
    if not targets:
        raise ValueError("empty source worksheet")
    by_key = defaultdict(list)
    file_sizes = {}
    for name, positions in by_file.items():
        path = (args.producers / name).resolve()
        if not path.is_relative_to(args.producers.resolve()):
            raise ValueError("source path is outside the supplied producer root")
        with path.open("rb") as stream:
            columns = parse_header(stream.readline())
            indices = [columns.index(k) for k in KEY]
            number = 1
            for number, raw in enumerate(stream, 2):
                if number not in positions:
                    continue
                fields = row(raw)
                if len(fields) != len(columns) or signature(fields, indices) != positions[number]:
                    raise ValueError(f"supplier tuple mismatch {name}:{number}")
                by_key[positions[number]].append(
                    (
                        name,
                        number,
                        hashlib.sha256(raw).hexdigest(),
                        dict(zip(columns, fields, strict=True)),
                    )
                )
        file_sizes[name] = number - 1
    if sum(map(len, by_key.values())) != len(targets):
        raise ValueError("missing requested producer positions")
    # Reopen the ontology witness itself for each selected four-cell key.
    ontology = defaultdict(list)
    with args.ontology.open("rb") as stream:
        header = parse_header(stream.readline())
        indices = [header.index(k) for k in KEY]
        for number, raw in enumerate(stream, 2):
            fields = row(raw)
            k = signature(fields, indices)
            if k in by_key:
                ontology[k].append(number)
    if set(ontology) != set(by_key) or any(len(v) != 1 for v in ontology.values()):
        raise ValueError("incomplete or non-unique ontology witness")
    manifest = json.loads(args.scope.read_bytes())
    flags = args.flags.read_bytes()
    if hashlib.sha256(flags).hexdigest() != manifest["status_sha256"]:
        raise ValueError("wrong bitmap digest")
    if (
        manifest["release_member"] != args.release.name
        or manifest["first_ordinal"] != 1
        or manifest["bits"]["eligible"] != 1
    ):
        raise ValueError("incompatible release member or bitmap coordinates")
    predicates = {k[1].encode() for k in by_key}
    candidates = defaultdict(list)
    release_hash = hashlib.sha256()
    with args.release.open("rb") as stream:
        first = stream.readline()
        release_hash.update(first)
        header = parse_header(first)
        indices = [header.index(k) for k in KEY]
        predicate_column = header.index("predicate")
        ordinal = 0
        # Read the release sequentially, including lines outside the worksheet.
        for ordinal, raw in enumerate(stream, 1):
            release_hash.update(raw)
            if (
                raw.rstrip(b"\r\n").split(b"\t", predicate_column + 1)[predicate_column]
                not in predicates
            ):
                continue
            fields = row(raw)
            k = signature(fields, indices)
            if k not in by_key:
                continue
            values = dict(zip(header, fields, strict=True))
            digest = hashlib.sha256(raw).hexdigest()
            occurrence = occurrence_id(
                manifest_sha256=args.release_manifest_sha256,
                member=manifest["release_member"],
                member_sha256=manifest["release_sha256"],
                row_number=ordinal,
                row_sha256=digest,
            )
            candidates[k].append((ordinal, digest, occurrence, flags[ordinal - 1], values))
    if (
        release_hash.hexdigest() != manifest["release_sha256"]
        or ordinal != len(flags)
        or ordinal != manifest["status_bytes"]
    ):
        raise ValueError("release hash/length mismatch")
    exact, all_links, details = [], [], Counter()
    for k, sources in by_key.items():
        for name, number, source_digest, source_fields in sources:
            matched = []
            for ordinal, digest, occurrence, flag, released in candidates[k]:
                difference = sorted(
                    col for col, value in source_fields.items() if value != released[col]
                )
                prefix = (name, number, source_digest, *k, ordinal, digest, occurrence, flag & 1)
                all_links.append((*prefix, "|".join(difference)))
                if not difference:
                    matched.append(
                        (*prefix, ontology[k][0], len(source_fields), len(candidates[k]))
                    )
                details[(name, "|".join(difference) or "all_equal")] += 1
            if len(matched) != 1:
                raise ValueError(
                    f"expected one exact target for {name}:{number}, got {len(matched)}"
                )
            exact.extend(matched)
    sort = itemgetter(0, 1, 7)
    header = [
        "transform",
        "source_line",
        "source_row_sha256",
        *KEY,
        "september_ordinal",
        "september_row_sha256",
        "september_occurrence_id",
        "eligibility_bit",
    ]
    target_counts = Counter(r[7] for r in exact)
    remaining = {p[0] for group in candidates.values() for p in group} - set(target_counts)
    suppliers_per_key = {
        key: len({source[0] for source in sources}) for key, sources in by_key.items()
    }
    summary = {
        "source_file_data_rows": file_sizes,
        "supplier_rows": len(exact),
        "keys": len(by_key),
        "keys_in_multiple_suppliers": sum(count > 1 for count in suppliers_per_key.values()),
        "all_matching_release_ordinals": sum(map(len, candidates.values())),
        "all_source_candidate_links": len(all_links),
        "exact_target_ordinals": len(target_counts),
        "source_rows_per_exact_target_distribution": dict(Counter(target_counts.values())),
        "source_rows_per_key_distribution": dict(Counter(map(len, by_key.values()))),
        "release_ordinals_per_key_distribution": dict(Counter(map(len, candidates.values()))),
        "supplier_rows_by_key_multiplicities": dict(
            Counter(
                f"{suppliers_per_key[k]}supplier/{len(candidates[k])}release"
                for k in by_key
                for _ in by_key[k]
            )
        ),
        "unselected_target_ordinals": len(remaining),
        "eligible_candidate_ordinals": len({r[7] for r in all_links if r[10]}),
        "difference_sets": {name + " " + fields: n for (name, fields), n in details.items()},
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    if args.out.exists():
        raise FileExistsError(args.out)
    with tempfile.TemporaryDirectory(dir=args.out.parent) as tmp:
        staged = Path(tmp) / "result"
        staged.mkdir()
        write_table(
            staged / "source-to-exact-target.tsv",
            header + ["ontology_line", "supplier_columns", "candidate_ordinals"],
            sorted(exact, key=sort),
        )
        write_table(
            staged / "source-to-all-targets.tsv",
            header + ["differing_supplier_fields"],
            sorted(all_links, key=sort),
        )
        (staged / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
        staged.rename(args.out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release-manifest-sha256", required=True)
    for arg in ("positions", "producers", "ontology", "release", "scope", "flags", "out"):
        parser.add_argument("--" + arg, type=Path, required=True)
    run(parser.parse_args())

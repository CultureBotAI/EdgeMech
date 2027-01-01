"""Map dated Figshare citations back to eligible native and earlier compiler pairs.

December 2026 private comparison at cutoff 1144. Read-only inputs are the signed
physical lookup, final row adjudication, alias roster and prior compiler reach.
Writes separate original, native witness, cited-work and aggregate tables.
"""

import argparse
import csv
import gzip
import hashlib
import json
import os
from collections import Counter, defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

import duckdb

FILES = {
    "source": ("figshare-incremental-publication-identities-1142-20261214/full/final.json",
               "ad512a9246e7c3a3ddba9e4dcc95b54470e1a0229752854e1d2b2438aa78c92b"),
    "database": ("release-citation-lookup-1144-20261214/full/citations.duckdb",
                 "feb62adfe9afd176a98edf592cc56365238c4241301eb0c128970c5248a093e4"),
    "standard": ("all-field-work-reading-1138-20261214/all-indexed-works.tsv",
                 "b1d6f94c931f61c3861d1ed15b9a4c78fca7e175e334f2f8fd4c33a0cecd391e"),
    "previous": ("compiler-and-native-original-work-reach-1137-20261214/full/original-work-pairs.tsv.gz",
                 "8deebfa53fd9062b6ae2718b6a6af98046c98ab6b9cc68763555931d4a05069c"),
    "roster": ("compiler-and-native-original-work-reach-1137-20261214/full/per-work-reach.tsv.gz",
               "484f26a71da23a59be06121c9b6c6bc662bafdd82a0c572bfe49d8d097521a4b"),
    "prior_totals": ("compiler-and-native-original-work-reach-1137-20261214/full/counts.json",
                     "4795181db77d8b220af758d4625b11fe993f4fd4e81827265d9f3be227b4bafc"),
    "field_source": ("bacdive-compilation-article-field-1135-20261214/full/occurrences.tsv",
                     "281cbda3027e4c2ec4f6da13cedd5a94a3caf9b6093049cadd89071f4b3dae84"),
}
COMPILER = "10.1128/msphere.00237-17"
HELD = {"no_article_identifier_in_cell", "unparsed_spelling_without_exact_doi_token",
        "different_literal_no_own_doi_in_three_med_collections"}


def input_files(root):
    paths = {}
    for key, (relative, digest) in FILES.items():
        path = root / relative
        with path.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
                raise ValueError(f"Different signed {key} input")
        paths[key] = path
    return paths


def table(path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", newline="") as stream:
        yield from csv.DictReader(stream, delimiter="\t")


def cited_key(row):
    role = row["relationship"]
    if role in HELD:
        return ""
    if role == "same_doi_token_in_decorated_cell":
        return row["type_publication_doi"]
    if role in {"same_reported_doi", "later_taxonomic_study_of_same_taxon", "publisher_equivalent_doi"}:
        if row["reported_doi"]:
            return row["reported_doi"]
    raise ValueError(f"Unaccounted source-cell relationship {role}")


def identify(x):
    return int(x["ordinal"]), x["occurrence_id"], x["row_sha256"]


def evidence(branches, native, previous):
    if not branches:
        return "source_cell_unresolved"
    if native and previous:
        return "already_native_and_compiler"
    if native:
        return "already_native_only"
    if previous:
        return "already_compiler_only"
    return "additional_to_native_and_compiler"


def compiler_pointer_flags(key, pointer, references, qualified, conditional):
    """Bind pointer-level flags to the compiler work, physical source and qualification."""
    if (qualified, conditional) not in {(0, 1), (1, 0)}:
        raise ValueError("Inconsistent qualified or conditional compiler source")
    source = int(key == COMPILER and pointer in references)
    return {"original_compiler_qualified": qualified, "original_compiler_conditional": conditional,
            "numbered_source_pointer": source, "numbered_owner_pointer": source * qualified,
            "numbered_conditional_pointer": source * conditional}


def write_rows(path, rows):
    with path.open("x", newline="") as stream:
        w = csv.DictWriter(stream, rows[0], delimiter="\t", lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def index_work_keys(paths):
    literal = {}
    for r in table(paths["standard"]):
        for key in (r["work"], *r["literal_dois"].split("|")):
            if key and literal.setdefault(key, r["work"]) != r["work"]:
                raise ValueError("Non-unique literal work index")
    roster = {r["publication_work"]: r for r in table(paths["roster"])}
    publication = {r["standard_indexed_work"]: k for k, r in roster.items() if r["standard_indexed_work"]}

    def canonical(key):
        standard = literal.get(key, key)
        return publication.get(standard, standard)

    if len(roster) != 85231 or any(canonical(k) != k for k in roster):
        raise ValueError("Invalid previously resolved publication roster")
    return roster, canonical


def physical(paths, source, canonical):
    identities = {identify(x)[0]: identify(x) for x in source}
    db = duckdb.connect(str(paths["database"]), read_only=True)
    try:
        if db.execute("select review_cutoff,pilot_ordinal from build_info").fetchall() != [(1144, None)]:
            raise ValueError("Expected full 1144 physical lookup")
        selected = list(identities)
        db.execute("create temporary table selected as select unnest(?) as ordinal", [selected])
        status = dict(db.execute("select ordinal,status from ordinal_status join selected using(ordinal)").fetchall())
        eligible = db.execute("select eligible_non_subclass from coverage_summary").fetchone()[0]
        loc = defaultdict(set)
        for n, occ, record in db.execute(
            "select ordinal,occurrence_id,bacdive_id from record_locators join selected using(ordinal)"
        ).fetchall():
            if occ != identities[n][1]:
                raise ValueError("Different locator occurrence")
            loc[n].add(int(record))
        fields = defaultdict(set)
        for n, occ, row_hash, work in db.execute(
            "select ordinal,occurrence_id,row_sha256,indexed_work from field_citations join selected using(ordinal)"
        ).fetchall():
            if (n, occ, row_hash) != identities[n]:
                raise ValueError("Different physical field identity")
            fields[n].add(canonical(work))
        native = defaultdict(lambda: defaultdict(list))
        for n, record, line, role, pointer, doi, work in db.execute("""
            select ordinal,bacdive_id,data_line,native_role,pointer,doi,indexed_work
              from record_locators join selected using(ordinal) join native_positions using(bacdive_id)
             where indexed_work is not null and indexed_work <> ''
             order by ordinal,data_line
        """).fetchall():
            native[n][canonical(work)].append(dict(bacdive_id=record, data_line=line, native_role=role,
                                                   native_pointer=pointer, effective_doi=doi, indexed_work=work))
    finally:
        db.close()
    if set(status) != set(identities) or any((mask & 3) != 3 for mask in status.values()):
        raise ValueError("Input contains an unlocated or ineligible original")
    return status, eligible, loc, fields, native


def run(root, destination, row_filter=None):
    paths = input_files(root)
    source = json.loads(paths["source"].read_bytes())["originals"]
    if row_filter is not None:
        source = [x for x in source if int(x["dataset_row"]) == row_filter]
    if not source or len(source) != len({int(x["ordinal"]) for x in source}):
        raise ValueError("Expected a nonempty set of unique physical originals")
    roster, canonical = index_work_keys(paths)
    past = defaultdict(dict)
    for p in table(paths["previous"]):
        key = p["publication_work"]
        if key not in roster or key in past[identify(p)]:
            raise ValueError("Invalid previously identified publication pair")
        past[identify(p)][key] = p["source_routes"]
    masks, eligible, loc, fields, native = physical(paths, source, canonical)
    field_source = {identify(x): x for x in table(paths["field_source"])}
    associations, pointers, works = [], [], defaultdict(Counter)
    for row in source:
        ident = identify(row)
        n = ident[0]
        record = int(row["bacdive_id"])
        earlier = field_source[ident]
        if record not in loc[n] or earlier["compiler_doi"] != COMPILER or earlier["family"] != row["family"]:
            raise ValueError("Original lacks its expected native record or compilation source")
        compiler_qualified = int(COMPILER in fields[n])
        compiler_conditional = int(earlier["compiler_conditional"])
        if int(earlier["compiler_qualified"]) != compiler_qualified:
            raise ValueError("Dated and current compiler-field qualifications differ")
        cited = canonical(cited_key(row))
        type_work = canonical(row["type_publication_doi"])
        prior = past[ident]
        native_cited = native[n].get(cited, [])
        disposition = evidence(cited, native_cited, cited in prior)
        references = {x + "/doi~1url" for x in row["compiler_reference_items"].split("|")}
        actual = {p["native_pointer"] for p in native[n][COMPILER] if p["bacdive_id"] == record}
        if not references <= actual:
            raise ValueError("Numbered compiler reference missing from the citing native record")
        roles = defaultdict(list)
        if cited:
            roles[cited].append("dataset_cited")
        roles[type_work].append("type_publication")
        roles[COMPILER].append("native_field_compiler_qualified" if compiler_qualified
                              else "native_compiler_source_conditional")
        for key, role in roles.items():
            for pos in native[n].get(key, []):
                flags = compiler_pointer_flags(key, pos["native_pointer"], references,
                                               compiler_qualified, compiler_conditional)
                pointers.append({"ordinal": n, "occurrence_id": ident[1], "row_sha256": ident[2],
                                 "publication_work": key, "roles": "|".join(role), **pos, **flags})
        if cited:
            works[cited]["physical_originals"] += 1
            works[cited][disposition] += 1
        associations.append({k: row[k] for k in ("ordinal", "occurrence_id", "row_sha256", "family", "raw_index",
                            "bacdive_id", "dataset_row", "field_pointers", "compiler_reference_items")} | {
            "status": masks[n], "source_cell": row["secondary_article_cell"], "relationship": row["relationship"],
            "reported_doi": row["reported_doi"], "cited_doi": cited_key(row), "cited_work": cited,
            "type_publication_doi": row["type_publication_doi"], "type_work": type_work,
            "native_compiler_reference_work": COMPILER, "compiler_qualified_field": compiler_qualified,
            "compiler_conditional_in_source": compiler_conditional,
            "qualified_works_on_original": "|".join(sorted(fields[n])), "cited_native_positions": len(native_cited),
            "previous_cited_routes": prior.get(cited, ""), "cited_is_qualified_field": int(cited in fields[n]),
            "type_native_positions": len(native[n].get(type_work, [])), "previous_type_routes": prior.get(type_work, ""),
            "type_is_qualified_field": int(type_work in fields[n]), "reach": disposition})
    classes = Counter(x["reach"] for x in associations)
    columns = ["already_native_and_compiler", "already_native_only", "already_compiler_only",
               "additional_to_native_and_compiler"]
    work_rows = []
    for k, counts in sorted(works.items()):
        prev = roster.get(k)
        prior_reach = int(prev["union_originals"]) if prev else 0
        prior_compiler = int(prev["compiler_originals"]) if prev else 0
        extra_compiler = counts["already_native_only"] + counts["additional_to_native_and_compiler"]
        work_rows.append({"publication_work": k, "in_prior_roster": int(prev is not None),
                          "physical_originals": counts["physical_originals"], **{c: counts[c] for c in columns},
                          "prior_compiler_originals": prior_compiler, "added_compiler_originals": extra_compiler,
                          "compiler_originals_with_current_scope": prior_compiler + extra_compiler,
                          "prior_eligible_originals": prior_reach,
                          "with_current_scope": prior_reach + counts[columns[-1]]})
    prior_counts = json.loads(paths["prior_totals"].read_bytes())
    extra_compiler = sum(work["added_compiler_originals"] for work in work_rows)
    new_compiler_works = [work["publication_work"] for work in work_rows
                          if not work["prior_compiler_originals"] and work["added_compiler_originals"]]
    totals = {"cutoff": 1144, "dataset_row_filter": row_filter, "eligible_release_originals": eligible,
              "data_rows": len({r["dataset_row"] for r in associations}), "eligible_originals_in_scope": len(source),
              "resolved_source_originals": len(source)-classes["source_cell_unresolved"],
              "distinct_cited_works": len(works),
              "originals_per_disposition": {c: classes[c] for c in [*columns, "source_cell_unresolved"]},
              "prior_compiler_pairs": prior_counts["resolved_compiler_pairs"],
              "compiler_pairs_with_current_scope": prior_counts["resolved_compiler_pairs"] + extra_compiler,
              "additional_compiler_pairs": extra_compiler,
              "new_work_keys_for_compiler_route": new_compiler_works,
              "compiler_works_with_current_scope": prior_counts["unique_compiler_works"] + len(new_compiler_works),
              "prior_native_and_compiler_pairs": prior_counts["expanded_original_work_pairs"],
              "with_current_scope": prior_counts["expanded_original_work_pairs"]+classes[columns[-1]],
              "additional_work_keys": sorted(set(works) - set(roster)),
              "additional_pairs_distinct_works": sum(bool(c[columns[-1]]) for c in works.values()),
              "originals_with_qualified_compiler": sum(r["compiler_qualified_field"] for r in associations),
              "originals_with_conditional_compiler": sum(r["compiler_conditional_in_source"] for r in associations),
              "cited_already_qualified_field": sum(r["cited_is_qualified_field"] for r in associations),
              "qualified_fields_added": 0, "reviews_added": 0}
    if len({(p["ordinal"], p["publication_work"], p["data_line"]) for p in pointers}) != len(pointers):
        raise ValueError("The same native position was counted twice on an original/work")
    if destination.exists():
        raise FileExistsError(destination)
    with TemporaryDirectory(dir=destination.parent) as temp:
        stage = Path(temp)/"result"
        stage.mkdir()
        write_rows(stage/"originals.tsv", associations)
        write_rows(stage/"native-witnesses.tsv", pointers)
        if work_rows:
            write_rows(stage/"cited-works.tsv", work_rows)
        (stage/"counts.json").write_text(json.dumps(totals, indent=2, sort_keys=True)+"\n")
        os.rename(stage, destination)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--dataset-row", type=int)
    args = parser.parse_args()
    run(args.evidence, args.output, args.dataset_row)

"""Independently count BacDive shape links using a catalogue-first relational join, 2026-12-09.

Compare one release ordinal or the selected population to finalized producer rows,
the frozen term sheet, retained raw morphology fields and unique reference entries.
Only aggregate counts leave memory. For the EdgeMech field-citation review.
"""

import argparse
import csv
import json
import re
import zlib
from collections import Counter, defaultdict
from io import StringIO
from pathlib import Path

from prepare_bacdive_citation_20261208 import encoded, save_once
from replay_bacdive_shape_pilot_20261209 import (
    CATALOG,
    FINAL,
    RAW,
    RELEASE,
    SCOPE,
    SHEET,
    pinned,
    require,
    sha,
    verified_tsv,
)
from verified_bacdive_catalog_20261209 import verified_catalog
from verify_bacdive_citation_sidecars_20261208 import iter_records


def terms_and_aliases(path):
    with StringIO(pinned(path, SHEET).decode(), newline="") as handle:
        rows = [r for r in csv.DictReader(handle, delimiter="\t") if r["parent classes (one strongly preferred)"] == "cell shape"]
    terms = {r["ID"] for r in rows}
    aliases = [(a, r["ID"]) for r in rows for a in r["bacdive keyword synonym"].split("|") if a]
    require(len(rows) == len(terms) == 30 and len(aliases) == len(dict(aliases)) == 19, "Changed shape identities")
    return {t.encode() for t in terms}, dict(aliases)


def eligible_ordinals(directory):
    scope = json.loads(pinned(directory / "selected-scope-manifest.json", SCOPE))
    last = 0
    data = bytearray()
    for p in scope["partitions"]:
        require(p["first"] == last + 1 and last % 8 == 0, "Unexpected scope layout")
        values = zlib.decompress(pinned(directory / p["file"], p["sha256"]))
        width = p["last"] - last
        require(width > 0 and len(values) == (width + 7) // 8 and
                (width % 8 == 0 or not values[-1] >> (width % 8)) and
                sha(values) == p["bitmap_sha256"], "Wrong bitmap")
        data.extend(values)
        last = p["last"]
    require(last == 17_637_435, "Wrong release extent")
    return data, scope


def cohort(header, stream, terms, columns, ordinal=None):
    subject, predicate, obj, relation, source = [header.index(k) for k in
        (b"subject", b"predicate", b"object", b"relation", b"primary_knowledge_source")]
    indices = [header.index(k) for k in columns]
    for n, line in enumerate(stream, 1):
        if ordinal is not None and n != ordinal:
            continue
        if b"infores:bacdive" not in line:
            continue
        record = line.rstrip(b"\r\n").split(b"\t")
        if record[source] != b"infores:bacdive" or record[predicate] != b"biolink:has_phenotype" or record[obj] not in terms:
            continue
        token = re.fullmatch(rb"kgmicrobe\.strain:bacdive_([1-9][0-9]*)", record[subject])
        yield n, int(token[1]) if token else None, record[obj].decode(), record[relation], tuple(record[k] for k in indices)


def section_objects(value, path):
    if isinstance(value, list):
        for i, item in enumerate(value):
            yield from section_objects(item, f"{path}/{i}")
    elif isinstance(value, dict):
        yield path, value


def shape_values(value, owner, path, obj):
    if isinstance(value, str):
        yield value, owner, obj
    elif isinstance(value, list):
        for i, item in enumerate(value):
            yield from shape_values(item, owner, f"{path}/{i}", obj)
    elif isinstance(value, dict) and "cell shape" in value:
        yield from shape_values(value["cell shape"], path, path + "/cell shape", value)


def raw_cells(record, index):
    for base, region in section_objects(record.get("Morphology"), f"/{index}/Morphology"):
        yield from section_objects(region.get("cell morphology"), base + "/cell morphology")


def reference_key(value):
    if type(value) not in (str, int):
        return None
    text = str(value).strip()
    return str(int(text)) if text.isascii() and text.isdigit() else None


def uncatalogued_owner(owner, by_id, reference_dois, known=()):
    """Resolve missing field links only through a unique raw entry in this record (#1890)."""
    if "@ref" not in owner:
        return {"raw_owner_has_no_at_ref"}, set()
    value = owner["@ref"]
    tokens = value if isinstance(value, list) else [value]
    result = set()
    dois = set()
    for token in tokens:
        key = reference_key(token)
        if key in known:
            continue
        pointers = by_id.get(key, ())
        if key is None:
            result.add("raw_invalid_reference")
        elif not pointers:
            result.add("raw_missing_reference")
        elif len(pointers) > 1:
            result.add("raw_ambiguous_reference")
        else:
            matches = reference_dois.get(key, ())
            for pointer, doi in matches:
                require(pointer == pointers[0], "Catalogue DOI and raw reference pointers differ")
                dois.add(doi)
            result.add("literal_bibliographic_doi" if matches else
                       "unique_raw_reference_without_literal_bibliographic_doi")
    return (result if tokens else {"raw_empty_reference_list"}), dois


def field_dois(catalog, wanted_ids):
    with verified_catalog(catalog, CATALOG) as conn:
        meta = dict(conn.execute("SELECT key, value FROM metadata"))
        require((meta["phase"], meta["raw_sha256"]) == ("full", RAW), "Unexpected catalogue lineage")
        rows = dict(conn.execute("SELECT record_index, bacdive_id FROM records"))
        by_owner = defaultdict(set)
        owner_states = defaultdict(dict)
        for i, owner, ref, multiplicity, doi in conn.execute("""
            WITH ref_counts AS (
                SELECT record_index, reference_id, min(pointer) AS pointer, count(*) AS n
                FROM reference_entries WHERE reference_id IS NOT NULL
                GROUP BY record_index,reference_id
            )
            SELECT DISTINCT f.record_index,f.owner_pointer,f.reference_id,coalesce(r.n,0),d.normalized_doi
            FROM field_reference_links AS f
            LEFT JOIN ref_counts AS r USING (record_index,reference_id)
            LEFT JOIN doi_occurrences AS d ON r.n=1 AND d.record_index=r.record_index AND d.reference_pointer=r.pointer
                AND d.reference_id=r.reference_id
                AND d.role IN ('reference_doi','bibliography_doi')
            WHERE f.owner_pointer LIKE '%/Morphology/%cell morphology%'
        """):
            if doi is not None:
                by_owner[i, owner].add(doi)
            state = ("invalid_reference" if ref is None else
                     "missing_reference" if not multiplicity else "ambiguous_reference" if multiplicity>1
                     else "literal_bibliographic_doi" if doi is not None else "unique_reference_without_literal_doi")
            owner_states[i, owner][ref] = state
        # The field link table is sparse. Keep a separate record-scoped lookup
        # from the same verified image, independent of field_reference_links.
        reference_dois = defaultdict(lambda: defaultdict(set))
        for i, ref, pointer, doi in conn.execute("""
            SELECT record_index, reference_id, reference_pointer, normalized_doi
            FROM doi_occurrences WHERE reference_id IS NOT NULL
            AND role IN ('reference_doi','bibliography_doi')
        """):
            if rows[i] in wanted_ids:
                reference_dois[i][ref].add((pointer, doi))
    return rows, by_owner, owner_states, reference_dois


def run(kg, scope_dir, catalog, ordinal):
    data = kg / "data"
    terms, alias = terms_and_aliases(data / "raw/metpo_sheet.tsv")
    graph = data / "merged/20260929"
    release = json.loads(pinned(graph / "manifest.json", RELEASE))
    producers = data / "transformed/bacdive"
    final = json.loads(pinned(producers / "source_finalization.json", FINAL))
    edge_sha = release["members"]["merged-kg_edges.tsv"]["sha256"]
    producer_sha = final["members"]["edges.tsv"]["sha256"]
    bitmap, scope = eligible_ordinals(scope_dir)
    require((scope["release_manifest_sha256"], scope["edge_member_sha256"]) == (RELEASE, edge_sha), "Scope differs")
    targets, excluded = [], 0
    with verified_tsv(producers / "edges.tsv", producer_sha) as (producer_header, producer_rows):
        columns = producer_header.rstrip(b"\r\n").split(b"\t")
        with verified_tsv(graph / "merged-kg_edges.tsv", edge_sha) as (release_header, release_rows):
            header = release_header.rstrip(b"\r\n").split(b"\t")
            for n, bid, term, rel, projection in cohort(header, release_rows, terms, columns, ordinal):
                pos, bit = divmod(n - 1, 8)
                if bitmap[pos] & 1 << bit:
                    targets.append((bid, term, rel, projection))
                else:
                    excluded += 1
        if ordinal is not None:
            require(len(targets) == 1, "Expected exactly one eligible case")
        wanted = {row[3] for row in targets}
        producer_counts = Counter(
            p for *_, p in cohort(columns, producer_rows, terms, columns) if p in wanted
        )
    wanted_ids = {row[0] for row in targets} - {None}
    row_ids, owner_dois, owner_states, reference_dois = field_dois(catalog, wanted_ids)
    records = defaultdict(list)
    for i, record in iter_records(data / "raw/bacdive_strains.json"):
        bid = record["General"]["BacDive-ID"]
        require(type(bid) is int, "Invalid raw strain identifier")
        if bid not in wanted_ids:
            continue
        require(row_ids.get(i) == bid, "Original strain differs from the DOI catalogue")
        shapes, states, literal_shapes, raw_values = {}, defaultdict(set), set(), 0
        by_id = defaultdict(list)
        for pointer, entry in section_objects(record.get("Reference"), f"/{i}/Reference"):
            by_id[reference_key(entry.get("@id"))].append(pointer)
        cells = list(raw_cells(record, i))
        shape_declared = any("cell shape" in cell for _, cell in cells)
        for base, cell in cells:
            for value, owner, obj in shape_values(cell.get("cell shape"), base, base + "/cell shape", cell):
                raw_values += 1
                term = alias.get(value.strip())
                if term:
                    shapes.setdefault(term, set()).update(owner_dois.get((i, owner), ()))
                    known = owner_states.get((i, owner), {})
                    states[term].update(known.values())
                    details, recovered = uncatalogued_owner(obj, by_id, reference_dois.get(i, {}), known)
                    states[term].update(details)
                    shapes[term].update(recovered)
                    if value in alias:
                        literal_shapes.add(term)
        detail = ("other_shape_spelling" if raw_values else "shape_key_without_literal" if shape_declared else
                  "cell_morphology_without_shape_key" if cells else "no_cell_morphology_object")
        records[bid].append((shapes, literal_shapes, states, detail))
    counts = Counter()
    unlinked = Counter()
    dois = set()
    only_trim = 0
    for bid, term, rel, p in targets:
        options = records.get(bid, [])
        if rel != b"RO:0002200":
            reason = "noncanonical_relation"
        elif producer_counts[p] != 1:
            reason = "producer_row_missing_or_ambiguous"
        elif len(options) != 1:
            reason = "strain_missing_or_ambiguous"
        elif term not in options[0][0]:
            reason = "no_exact_matching_shape_field"
            unlinked[options[0][3]] += 1
        else:
            keys = options[0][0][term]
            only_trim += term not in options[0][1]
            reason = "shape_field_with_linked_bibliographic_doi" if keys else "shape_field_without_unique_literal_bibliographic_doi"
            dois.update(keys)
            if not keys:
                unlinked["/".join(sorted(options[0][2][term]))] += 1
        counts[reason] += 1
    return {"ordinal": ordinal, "eligible": len(targets), "excluded": excluded, "dispositions": dict(counts),
            "distinct_uniquely_field_linked_bibliographic_dois": len(dois), "only_after_trimming": only_trim,
            "unlinked_source_details": dict(unlinked), "scientific_review_credit": 0, "generating_raw_version_certified": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("kg", "scope", "catalog", "output"):
        parser.add_argument("--" + key, required=True, type=Path)
    choice = parser.add_mutually_exclusive_group(required=True)
    choice.add_argument("--ordinal", type=int)
    choice.add_argument("--full", action="store_true")
    args = parser.parse_args()
    result = encoded(run(args.kg, args.scope, args.catalog, args.ordinal))
    save_once(args.output, result)
    require(args.output.read_bytes() == result, "Aggregate readback differs")
    print(sha(result))


if __name__ == "__main__":
    main()

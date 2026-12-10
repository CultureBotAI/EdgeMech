"""Adapt the three frozen cell-shape compilation traces for the holdings comparison, 2026-12-10.

Read #367 JSONL and the #369/#499 JSON overlays. Emit private occurrence evidence;
the caller checks source digests and the actual Figshare row and article column.
"""

import json
import re

COMPILER = "10.1128/msphere.00237-17"
LITERAL_MATCH = "strain_shape_and_original_article_doi_matched"


def _field_pointers(row):
    indices = set(row["raw_record_indices"])
    paths = set()
    for link in row["literal_compiler_source_paths"]:
        field = link["field_pointer"]
        owner = link["owner_pointer"]
        index = int(field.split("/")[1])
        ref = link["reference_pointer"]
        ids = [
            str(link[k])
            for k in ("field_raw_reference_id", "entry_raw_reference_id", "reference_id")
        ]
        if not (
            index in indices
            and field in row["retained_shape_by_pointer"]
            and field == owner + "/cell shape"
            and link["ref_pointer"] == owner + "/@ref"
            and re.fullmatch(rf"/{index}/Reference(?:/\d+)?", ref)
            and link["pointer"] == ref + "/doi~1url"
            and link["role"] == "reference_doi"
            and link["normalized_doi"] == link["raw_token"].lower() == COMPILER
            and len(set(ids)) == 1
        ):
            raise ValueError("Shape field or compiler reference differs")
        paths.add(field)
    if not paths:
        raise ValueError("No compiler-owned shape field")
    return sorted(paths)


def _bibliography(mentions, key, indices):
    matches = [
        m for m in mentions if m["role"] == "bibliography_doi" and m["normalized_doi"] == key
    ]
    for m in matches:
        pointer = m["pointer"]
        if (
            not re.fullmatch(
                r"/\d+/External links(?:/\d+)?/literature(?:/\d+)?/(?:doi|DOI)", pointer
            )
            or int(pointer.split("/")[1]) not in indices
            or m["reference_pointer"] is not None
            or m["raw_token"].lower() != key
        ):
            raise ValueError("Incorrect same-record bibliography pointer")
    return "present" if matches else "absent"


def _row(base, route, lead):
    fields = _field_pointers(base)
    candidates = {r["data_row"]: r["fields"] for r in base["compilation_row_candidates"]}
    if len(candidates) != len(base["compilation_row_candidates"]):
        raise ValueError("Duplicate physical shape candidate row")
    status = base["disposition"]
    key = base["computed_original_article_doi"]
    number = cell = None
    bib = "unassessed"
    if lead is not None:
        if (
            key is not None
            or lead["occurrence_id"] != base["occurrence_id"]
            or lead["row_sha256"] != base["row_sha256"]
            or lead["object"] != base["object"]
            or lead["retained_shape_by_pointer"] != base["retained_shape_by_pointer"]
        ):
            raise ValueError("Shape correction differs from original")
        if route == "shape_spelling":
            if (
                lead["source_reference_paths"] != base["literal_compiler_source_paths"]
                or lead["original_literal_disposition"] != status
            ):
                raise ValueError("Spelling correction changed field ownership or prior disposition")
            number, key = lead["source_data_row"], lead["normalized_doi"]
            source = candidates.get(number)
            if (
                source is None
                or source["cell shape"] != lead["compiled_literal"]
                or source["article doi"] != lead["compiled_doi_literal"]
            ):
                raise ValueError("Spelling correction differs from original candidate row")
            cell = source["article doi"]
            # This overlay records generic DOI agreement without a literal bibliography pointer.
            status = "qualified_shape_spelling"
        else:
            if (
                lead["literal_compiler_source_paths"] != base["literal_compiler_source_paths"]
                or lead["prior_disposition"] != status
                or lead["raw_record_index"] not in base["raw_record_indices"]
            ):
                raise ValueError("Compact correction changed field ownership or prior disposition")
            number, key = lead["dataset_row"], lead["doi"]
            source = lead["dataset_fields"]
            if number in candidates and candidates[number] != source:
                raise ValueError("Compact correction differs from original candidate row")
            cell = source["article doi"]
            bib = _bibliography(lead["same_record_doi_mentions"], key, base["raw_record_indices"])
            status = "qualified_compact_deposits"
    elif key is not None:
        if status != LITERAL_MATCH or len(candidates) != 1:
            raise ValueError("Unresolved original incorrectly has a shape article")
        ((number, source),) = candidates.items()
        cell = source["article doi"]
        bib = _bibliography(
            base["separate_same_record_bibliography_for_computed_doi"],
            key,
            base["raw_record_indices"],
        )
    elif status == LITERAL_MATCH:
        raise ValueError("Qualified shape match has no article")

    if key is not None:
        literal = re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", "", cell.strip(), flags=re.I)
        if type(number) is not int or number < 1 or literal.lower() != key or key == COMPILER:
            raise ValueError("Incorrect compiled article cell")
    elif lead is not None:
        raise ValueError("Shape correction has no article identifier")
    return {
        "ordinal": base["row_number"],
        "occurrence_id": base["occurrence_id"],
        "row_sha256": base["row_sha256"],
        "family": "shape",
        "tier": "strict" if key else "unresolved",
        "article_doi": key,
        "bibliography": bib,
        "source_route": route,
        "field_pointers": fields,
        "dataset_row": number,
        "dataset_article_cell": cell,
        "disposition": status,
    }


def shape_rows(base_jsonl_bytes, spelling_json, compact_json, *, ordinal=None):
    overlays = {}
    for source, route in ((spelling_json, "shape_spelling"), (compact_json, "shape_compact")):
        for lead in source["leads"]:
            n = lead["ordinal"]
            if ordinal is not None and n != ordinal:
                continue
            if n in overlays:
                raise ValueError("Overlapping shape corrections")
            overlays[n] = (route, lead)
    results = []
    seen = set()
    for line in base_jsonl_bytes.splitlines():
        base = json.loads(line)
        n = base["row_number"]
        if ordinal is not None and ordinal != n:
            continue
        if n in seen:
            raise ValueError("Duplicate original shape row")
        seen.add(n)
        route, lead = overlays.pop(n, ("shape_literal", None))
        results.append(_row(base, route, lead))
    if overlays:
        raise ValueError("Source occurrence absent from base shape inventory")
    return results

"""Read additional BacDive field citation maps for the September release, 2026-12-12.

Inputs are three pinned candidate maps and a pinned four-family JSONL projection.
For each qualified DOI in the projection, emit its field and numbered reference item.
"""

import re

from catalog_bacdive_dois_20261209 import doi_literals
from verify_bacdive_med_completeness_20261210 import require

EXTRA_MAPS = {
    "METPO:2000302": ("bacdive-positive-activity-citations-20261211/final/originals.jsonl.gz",
                      "c32bc4c5bb0f407da524c77258f7e4acd94d14a3985e24767e7732dac2569d96"),
    "METPO:2000303": ("bacdive-activity-field-citations-20261211/verified/originals.jsonl.gz",
                      "b585dff865c1aedda2f8e872ed2560d3391dc0a3b66fb577ad6fe9882b5f5c20"),
    "METPO:2000511": ("bacdive-observation-field-citations-20261211/verified/originals.jsonl.gz",
                      "6dce7c04660b4cc433aba55d02616fb25b3acd975951be9400256b5783a031f5"),
}
FOUR_SOURCE = ("bacdive-direct-field-population-20261211/verified/ordinal-field-citations.jsonl.gz",
               "928041d9083f19142e3281375f46ff012af5dadb793751f1874c86118b6f900e")

INDEX = r"(?:0|[1-9][0-9]*)"
NUMBERED_ITEM = re.compile(rf"/({INDEX})/Reference(?:/{INDEX})?")
MORPHOLOGY = rf"Morphology/cell morphology/(?:{INDEX}/)?"
FIELD_ROLES = {
    "deposit": (r"External links/culture collection no\.",
                {"unique_reference_items", "historical_encoding_unique_token"}),
    "gram": (MORPHOLOGY + "gram stain", {"matching_field_with_doi"}),
    "motility": (MORPHOLOGY + "motility", {"matching_field_with_doi"}),
    "shape": (MORPHOLOGY + "cell shape", {"shape_field_with_linked_bibliographic_doi"}),
}


def flat_bindings(row):
    """Yield (normalized DOI, field pointer, numbered item) from the qualified top-level links."""
    field_pattern, doi_statuses = FIELD_ROLES[row["transform"]]
    links = row["field_to_reference_item_and_doi"]
    require(isinstance(links, list) and isinstance(row["field_pointers"], list), "Expected field/owner arrays")
    seen = set()
    bindings = []
    for link in links:
        require(isinstance(link, list) and len(link) == 3, "Malformed field/owner/DOI tuple")
        field, item, doi = link
        owner = NUMBERED_ITEM.fullmatch(item) if isinstance(item, str) else None
        position = re.fullmatch(rf"/({INDEX})/{field_pattern}", field) if isinstance(field, str) else None
        require(owner and position and owner[1] == position[1] and field in row["field_pointers"],
                "Wrong field/numbered-item owner")
        require(doi is None or (isinstance(doi, str) and list(doi_literals(doi)) == [(doi, 0, len(doi), doi)]),
                "Expected a canonical DOI or a null numbered-item DOI")
        require((field, item, doi) not in seen, "Repeated field/owner/DOI tuple")
        seen.add((field, item, doi))
        if doi is not None:
            require(row["field_status"] in doi_statuses, "Field status does not qualify the DOI")
            bindings.append((doi, field, item))
    require(sorted({doi for doi, _, _ in bindings}) == row["direct_dois"], "Qualified direct DOI set differs")
    if bindings:
        record_index = bindings[0][1].split("/")[1]
        fields = row["field_pointers"]
        require(
            all(isinstance(p, str) and re.fullmatch(rf"/{record_index}/{field_pattern}", p)
                for p in fields) and len(set(fields)) == len(fields),
            "Wrong or repeated matching field in the position denominator",
        )
    yield from bindings

"""Compare the retained BacDive acid-test audit with the original species descriptions.

EdgeMech non-subclass review, 2026-12-13. Inputs are the pinned 421-row table
comparison, the chemical node projection and Long & Gu's publisher PDF.
Output preserves each original's table result, the exact-name comparison and
the qualification for any alternative chemical name in the species account.
The text_layer_term column preserves the matched spelling from Poppler's raw
text extraction, with whitespace collapsed. On printed page 2347 the methyl
glycosides render as α and β, while the extracted text contains Latin a and b.
"""

import argparse
import csv
import hashlib
import io
import re
import subprocess
from pathlib import Path

PDF_SHA = "107e086761c9b52d27f5cd5c30139f54378aae9ceac9e4cfb453c3c61dc6d6bb"
TEXT_SHA = "0f946caa51aaabc052173b380d5b1e42d775f0150d20dd2b2adc08ee4b91c646"
CASES_SHA = "52fc1b224b659966d25020ed083e649ee15e84e83c9d672b73eb636086df2005"
STUDY = {
    "jixianensis": "159-4",
    "baoqingensis": "47-3",
    "jiayinensis": "257-1",
    "zhaoyuanensis": "187-3",
    "lindianensis": "220-4",
    "huananensis": "151-2B",
    "tangyuanensis": "137-3",
    "fuyuanensis": "244-4",
    "tongjiangensis": "218-10",
    "fujinensis": "218-6",
    "mulengensis": "112-3",
}
HEADER = re.compile(r"DESCRIPTION OF LACTOBACILLUS\s+([A-Z]+) SP\. NOV\.")
NEGATIVE = re.compile(r"\bAcid\s+is\s+not\s+produced\s+from\s+([^.]+)\.")
TYPE = re.compile(r"\btype\s+strain\s+is\s+(?:strain\s+)?([0-9]+-[0-9]+B?)T\b", re.I)
CHEMICAL_SHA = "8175a828d7b421f3eaf3f7d2c87d87965d5dc8c82e0b9f4fc3c44a4b0753234f"
# Each entry specifies the exact local authority label, paper text-layer form,
# and relationship. The publisher PDF renders the a/b in methyl glycosides as
# Greek alpha/beta. Unspecified configurations retain a separate outcome.
NAME_ROUTES = {
    "CHEBI:15963": ("D-Adonitol", "D-adonitol", "chemical_synonym"),
    "CHEBI:16813": ("Dulcitol", "dulcitol", "chemical_synonym"),
    "CHEBI:320061": (
        "methyl alpha-D-glucopyranoside",
        "methyl a-D-glucopyranoside",
        "printed_anomer",
    ),
    "CHEBI:43943": (
        "methyl alpha-D-mannopyranoside",
        "methyl a-D-mannopyranoside",
        "synonym_and_printed_anomer",
    ),
    "CHEBI:74863": ("methyl beta-D-xylopyranoside", "methyl b-D-xylopyranoside", "printed_anomer"),
    "CHEBI:16808": ("2-ketogluconate", "2-keto-gluconate", "paper_configuration_unspecified"),
    "CHEBI:58143": ("5-ketogluconate", "5-keto-gluconate", "paper_configuration_unspecified"),
    "CHEBI:17268": ("Inositol", "inositol", "paper_configuration_unspecified"),
}
EXTRA = [
    "description_species",
    "description_page",
    "description_result",
    "text_layer_term",
    "authority_label",
    "name_evidence",
]


def verify_chemical_nodes(data):
    if hashlib.sha256(data).hexdigest() != CHEMICAL_SHA:
        raise ValueError("Chemical nodes differ from the frozen September projection")
    nodes = {
        row[0]: {row[2], *row[6].split("|")}
        for row in csv.reader(io.StringIO(data.decode()), delimiter="\t")
    }
    for ident, (label, _, _) in NAME_ROUTES.items():
        if label not in nodes[ident]:
            raise ValueError(f"Missing chemical authority name for {ident}")


def term_pattern(text):
    # At a printed line break, a hyphen can be discretionary or part of the name.
    # Insert neither synonyms nor missing stereochemical prefixes. Keep D-/L-
    # mandatory across wraps. All ordinary (within-line) hyphens stay literal.
    chunks = re.split(r"-[ \t]*\n[ \t]*", text.strip())
    parts = [re.escape(" ".join(chunk.split())) for chunk in chunks]
    pattern = parts[0]
    for left, right in zip(chunks, parts[1:]):
        mandatory = re.search(r"(?:^|[^a-zA-Z0-9])[DL]$", left, re.I)
        pattern += ("-" if mandatory else "-?") + right
    return re.compile(pattern, re.I)


def extract_sections(document):
    # In the raw text order the running footer interrupts the Fujinensis list.
    # Preserve the page break for the citation while removing only this footer.
    document = re.sub(
        r"(?m)^Long and Gu, Int J Syst Evol Microbiol 2019;69:2340–2353\n2351\f",
        "\f",
        document,
    )
    headings = list(HEADER.finditer(document))
    names = [heading[1].lower() for heading in headings]
    if names != list(STUDY):
        raise ValueError("The publisher's eleven species headings did not match")
    sections = {}
    for i, (name, heading) in enumerate(zip(names, headings, strict=True)):
        end = headings[i + 1].start() if i + 1 < len(headings) else len(document)
        section = document[heading.end() : end]
        type_strain = TYPE.search(section)
        if type_strain is None or type_strain[1] != STUDY[name]:
            raise ValueError(f"Missing type-strain identity in {name}")
        claims = list(NEGATIVE.finditer(section[: type_strain.start()]))
        if len(claims) != 1:
            raise ValueError(f"Expected one negative acid-production sentence for {name}")
        claim = claims[0]
        raw_terms = re.split(r",|\s+or\s+|\s+and\s+", claim[1])
        if any(not part.strip() for part in raw_terms):
            raise ValueError(f"Empty substrate in the negative list for {name}")
        terms = [(term_pattern(part), " ".join(part.split())) for part in raw_terms]
        page = 2346 + document.count("\f", 0, heading.end() + claim.start())
        last_page = page + claim[0].count("\f")
        pages = str(page) if page == last_page else f"{page}–{last_page}"
        sections[STUDY[name]] = (name, pages, terms)
    return sections


def annotate(row, sections):
    species, page, terms = sections[row["strain"]]
    matches = [text for pattern, text in terms if pattern.fullmatch(row["native_name"])]
    exact = bool(matches)
    authority = ""
    evidence = "native_name" if exact else "unresolved"
    if not exact and row["chemical"] in NAME_ROUTES:
        label, paper, route = NAME_ROUTES[row["chemical"]]
        matches = [text for pattern, text in terms if pattern.fullmatch(paper)]
        if matches:
            authority, evidence = label, route
    if len(matches) > 1:
        raise ValueError(f"Ambiguous matching chemical for {row['ordinal']}")
    return {
        **row,
        "description_species": species,
        "description_page": page,
        "description_result": "listed_negative" if exact else "no_exact_negative_name",
        "text_layer_term": matches[0] if matches else "",
        "authority_label": authority,
        "name_evidence": evidence,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("pdf", "cases", "chemical-nodes", "output"):
        parser.add_argument("--" + key, required=True, type=Path)
    parser.add_argument("--original", type=int, help="Compare only one verified original")
    args = parser.parse_args()
    verify_chemical_nodes(args.chemical_nodes.read_bytes())
    cases = args.cases.read_bytes()
    if hashlib.sha256(cases).hexdigest() != CASES_SHA:
        raise ValueError("Input cases differ from the verified 421-original audit")
    pdf = args.pdf.read_bytes()
    if hashlib.sha256(pdf).hexdigest() != PDF_SHA:
        raise ValueError("Input paper differs from the verified publisher PDF")
    text_bytes = subprocess.run(
        ["pdftotext", "-f", "7", "-l", "13", "-raw", "-", "-"],
        input=pdf,
        stdout=subprocess.PIPE,
        check=True,
    ).stdout
    if hashlib.sha256(text_bytes).hexdigest() != TEXT_SHA:
        raise ValueError("Text layer differs from the verified Poppler 26.06.0 extraction")
    sections = extract_sections(text_bytes.decode("utf-8"))
    reader = csv.DictReader(io.StringIO(cases.decode()), delimiter="\t")
    results = [
        annotate(row, sections)
        for row in reader
        if args.original is None or int(row["ordinal"]) == args.original
    ]
    if not results:
        raise ValueError("Requested original is absent from the source audit")
    with args.output.open("x", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle, fieldnames=reader.fieldnames + EXTRA, delimiter="\t", lineterminator="\n"
        )
        writer.writeheader()
        writer.writerows(results)


if __name__ == "__main__":
    main()

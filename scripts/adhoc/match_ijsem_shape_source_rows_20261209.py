"""Link BacDive identities to six allowed IJSEM compilation columns, 2026-12-09.

The #359 follow-up keeps literal dataset citations and rejects competing strain
identities, collection accessions, cell shapes and malformed article DOI cells.
"""
import csv
import hashlib
import io
import re
from collections import defaultdict

SIZE = 1_955_556
DATASET_SHA = "048599da1ffb97831989d7021c7636d76e18cd9756d150ed62a632e816ed4f26"
DATASET_MD5 = "75a60853a07c9f7588868e7a07a4e81f"
FIELDS = ("Genus name", "species name", "strain name", "culture collection codes", "cell shape", "article doi")
COMPILATION = "10.1128/msphere.00237-17"
# One accepted spelling per collection. Unlisted prefixes stay visible in raw
# fields but cannot supply an independent deposit. No cross-collection aliases.
COLLECTIONS = frozenset("ATCC CECT CCM CCUG CGMCC CIP DSM JCM KACC KCTC LMG NBRC NCIMB NRRL VKM".split())
EMPTY = {"", "-", "na", "n/a", "none", "unknown", "not available", "nd"}


def exact(value):
    if not isinstance(value, str):
        return ""
    clean = " ".join(value.split()).casefold()
    return "" if clean in EMPTY else clean


def deposit(token, delimiter):
    parts = token.strip().split(delimiter, 1)
    if len(parts) != 2 or not re.fullmatch(r"[A-Z][A-Z0-9]{1,11}", parts[0]):
        return None
    code = parts[1].strip()
    if not re.fullmatch(r"(?=[A-Z0-9./-]*\d)[A-Z0-9][A-Z0-9./-]*", code):
        return None
    return f"{parts[0]} {code}"


def deposits(value, source):
    sep, delim = ("|", "=") if source else (",", " ")
    return {d for token in value.split(sep) if (d := deposit(token, delim))}


def collections(accessions):
    grouped = defaultdict(set)
    for accession in accessions:
        collection, code = accession.split(" ", 1)
        grouped[collection].add(code)
    return grouped


def original_doi(literal):
    candidate = re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", "", literal.strip(), flags=re.I)
    # Accept one conventional, complete literal only. Trailing punctuation,
    # multiple DOIs, unmatched parentheses or white space remain unresolved.
    if (re.fullmatch(r"10\.[0-9]{4,9}/[A-Z0-9.()_:/;-]+", candidate, re.I)
            and candidate.count("(") == candidate.count(")") and not candidate.endswith((".", ":", ";", "/"))
            and candidate.lower().count("10.") == 1):
        return candidate.lower()
    return None


def literal_shape(value):
    word = exact(value)
    if re.fullmatch(r"[a-z]+(?:-shaped)?", word):
        return word.removesuffix("-shaped")
    return ""


class Compilation:
    def __init__(self, rows):
        self.rows = {}
        self.by_deposit = defaultdict(set)
        self.by_name = defaultdict(set)
        for number, fields in rows:
            self.rows[number] = fields
            for code in deposits(fields["culture collection codes"], True):
                if code.split(" ", 1)[0] in COLLECTIONS:
                    self.by_deposit[code].add(number)
            self.by_name[(self.species(fields), exact(fields["strain name"]))].add(number)

    @staticmethod
    def species(fields):
        return exact(fields["Genus name"] + " " + fields["species name"])

    @classmethod
    def read(cls, handle, fields=FIELDS):
        blob = handle.read(SIZE + 1)
        if (len(blob) != SIZE or hashlib.sha256(blob).hexdigest() != DATASET_SHA
                or hashlib.md5(blob, usedforsecurity=False).hexdigest() != DATASET_MD5):
            raise ValueError("Wrong Figshare v3 file 6994457")
        with io.TextIOWrapper(io.BytesIO(blob), encoding="latin-1", newline="") as stream:
            reader = csv.DictReader(stream, delimiter="\t")
            if not all(reader.fieldnames.count(k) == 1 for k in fields):
                raise ValueError("Missing or duplicate selected dataset columns")
            return cls((n, {k: r[k] for k in fields}) for n, r in enumerate(reader, 1))

    def literal_identity(self, species, designation, raw_deposits):
        accessions = set().union(*(deposits(x, False) for x in raw_deposits))
        raw_collections = collections(accessions)
        candidates = set().union(*(self.by_deposit.get(x, ()) for x in accessions))
        identity = exact(species), exact(designation)
        if all(identity):
            candidates.update(self.by_name.get(identity, ()))
        evidence = []
        for number in sorted(candidates):
            fields = self.rows[number]
            source_accessions = deposits(fields["culture collection codes"], True)
            dataset_collections = collections(source_accessions)
            shared = sorted(x for x in accessions & source_accessions if x.split(" ", 1)[0] in COLLECTIONS)
            conflicts = [
                {"collection": prefix, "raw_codes": sorted(raw_collections[prefix]),
                 "dataset_codes": sorted(dataset_collections[prefix])}
                for prefix in sorted(raw_collections.keys() & dataset_collections.keys())
                if raw_collections[prefix].isdisjoint(dataset_collections[prefix])
            ]
            evidence.append({
                "data_row": number, "fields": fields, "matching_deposits": shared,
                "conflicting_collection_accessions": conflicts,
                "same_taxon_name": bool(identity[0] and self.species(fields) == identity[0]),
                "same_designation": bool(identity[1] and exact(fields["strain name"]) == identity[1]),
            })
        if not evidence:
            return "no_candidate_source_row", evidence, None
        if len(evidence) != 1:
            return "competing_source_rows", evidence, None
        item, = evidence
        fields, shared = item["fields"], item["matching_deposits"]
        if item["conflicting_collection_accessions"]:
            return "conflicting_collection_accessions", evidence, None
        if (identity[1] and exact(fields["strain name"]) and not item["same_designation"]):
            return "conflicting_strain_designation", evidence, None
        if not ((shared and item["same_designation"] and item["same_taxon_name"])
                or len({x.split(" ", 1)[0] for x in shared}) >= 2):
            return "insufficient_independent_strain_identity", evidence, None
        return "literal_identity", evidence, item["data_row"]

    def match(self, species, designation, raw_deposits, raw_shapes):
        state, evidence, number = self.literal_identity(species, designation, raw_deposits)
        if number is None:
            return state, evidence, None
        fields = self.rows[number]
        value = literal_shape(fields["cell shape"])
        if not value or {literal_shape(x) for x in raw_shapes} != {value}:
            return "absent_or_incompatible_literal_cell_shape", evidence, None
        doi = original_doi(fields["article doi"])
        if not doi or doi == COMPILATION:
            return "absent_or_unusable_original_article_doi", evidence, None
        return "strain_shape_and_original_article_doi_matched", evidence, doi

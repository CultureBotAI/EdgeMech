"""Recover historical BactoTraits source-record citations for the September release.

Inputs are guarded native KG files, the raw BacDive array and the review catalogue.
This offline option supplements the per-occurrence reader. December 10, 2026.
"""

import csv
import hashlib
import io
import subprocess
from collections import Counter, defaultdict

import yaml
from verify_bacdive_citation_sidecars_20261208 import (
    accession_tokens,
    iter_records,
    nested_entries,
    raw_accessions,
)

COMMIT = "1408e7099d039026d7611c240938d8e177753406"
PINS = {
    "data/raw/BactoTraits_databaseV2_Jun2022.csv": "18316d7a0b6c2bef6fcb96a7659c2e3f3734c14786f383c2a93fefe2ae226a4b",
    "data/raw/metpo_sheet.tsv": "ec9700569bf5e83d39fe4c29f525c06d3c396adfad2ce0bf33072b8b1a1b1409",
    "kg_microbe/transform_utils/bacdive/tmp/bacdive.tsv": "51ff840ff12cea6b03f4a9552cab88f7004794046de1cbec5c65d6cdfbbf04ff",
    "data/transformed/bactotraits/edges.tsv": "4a794476d444592c67647594238b9e8b648b996218217c464ee8607462919040",
}
CONFIG = {
    "kg_microbe/transform_utils/custom_curies.yaml": "5000e55712898d21a4a4c12cec8b1d98a087cf69569827d3135dd9f7c5811696",
    "mappings/canonical/metpo_alias_mappings.tsv": "15c4aa67644fd0aac233dbc909cda0b8bbfcbc50bb998fc8bf3e06a7b19ace06",
}
FIELD_VALUES = {
    "G_negative": ("gram stain", "negative"),
    "G_positive": ("gram stain", "positive"),
    "S_rod": ("cell shape", "rod-shaped"),
}
SOURCE = "infores:bactotraits"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def verified(data, expected):
    if sha(data) != expected:
        raise ValueError("Historical BactoTraits input digest changed")
    return data


def archival(root, filename):
    output = subprocess.run(["git", "-C", str(root), "show", f"{COMMIT}:{filename}"],
                            check=True, capture_output=True).stdout
    return verified(output, CONFIG[filename])


def property_columns(root, header, sheet):
    """Keep source columns that map to one term in the frozen METPO sheet.

    Conflicting local alias declarations or alternative non-sheet source columns
    for an object cause the object to be withheld, including possible custom keys.
    """
    wanted = {key.lower() for key in header}
    terms = defaultdict(set)
    for row in csv.DictReader(sheet.decode().splitlines(), delimiter="\t"):
        for syn in row["bactotraits related synonym"].split("|"):
            syn = syn.strip().lower()
            if syn in wanted and row["ID"].startswith("METPO:"):
                terms[syn].add(row["ID"])
    unavailable = set()
    custom = yaml.safe_load(archival(root, "kg_microbe/transform_utils/custom_curies.yaml"))
    for section in custom.values():
        for name, obj in section.items():
            key = str(name).strip().lower()
            if key in wanted and key not in terms:
                unavailable.add(obj.get("curie"))
    aliases = archival(root, "mappings/canonical/metpo_alias_mappings.tsv")
    for row in csv.DictReader(aliases.decode().splitlines(), delimiter="\t"):
        for field in ("subject_label", "subject_label_normalized"):
            key = row[field].strip().lower()
            if key in wanted and terms.get(key) != {row["object_id"]}:
                unavailable.update(terms.get(key, set()) | {row["object_id"]})
    for values in terms.values():
        if len(values) > 1:
            unavailable.update(values)
    return {i: next(iter(terms[k.lower()])) for i, k in enumerate(header)
            if k.lower() in terms and terms[k.lower()].isdisjoint(unavailable)}


def observations(raw, idx):
    out = defaultdict(list)
    for path, item in nested_entries(raw.get("Morphology", {}), "cell morphology", f"/{idx}/Morphology"):
        refs = item.get("@ref", [])
        for name in {k for k, _ in FIELD_VALUES.values()}:
            if name in item:
                out[name].append((path + "/" + name, item[name], refs if isinstance(refs, list) else [refs]))
    return out


class NativeRoute:
    def __init__(self, root, db):
        def source(name):
            return verified((root / name).read_bytes(), PINS[name])

        self.db = db
        self._indices = {}
        self._mentions = {}
        cross = defaultdict(set)
        cross_file = source("kg_microbe/transform_utils/bacdive/tmp/bacdive.tsv")
        for r in csv.DictReader(io.StringIO(cross_file.decode()), delimiter="\t"):
            if r["ncbitaxon_id"]:
                cross[r["bacdive_id"]].add(r["ncbitaxon_id"])
        csv_bytes = source("data/raw/BactoTraits_databaseV2_Jun2022.csv").splitlines(keepends=True)
        reader = csv.reader((s.decode("latin-1") for s in csv_bytes), delimiter=";")
        next(reader)
        next(reader)
        header = [k.strip() for k in next(reader)]
        if header[1] != "Bacdive_ID" or len(set(header)) != len(header):
            raise ValueError("Unexpected native CSV header")
        columns = property_columns(root, header, source("data/raw/metpo_sheet.tsv"))
        self.columns = set(columns.values())
        self.candidates = defaultdict(list)
        native_ids = set()
        first = reader.line_num + 1
        for row in reader:
            line, first = first, reader.line_num + 1
            if len(row) < 2 or not row[1].isdecimal():
                continue
            if len(row) != len(header):
                raise ValueError("Unexpected native CSV record width")
            bid = int(row[1])
            native_ids.add(bid)
            taxa = cross.get("bacdive:" + str(bid), set())
            data = dict(native_line=line, native_row_sha256=sha(b"".join(csv_bytes[line - 1:first - 1])), bacdive_id=bid,
                        accessions=tuple(accession_tokens(row[2])), genus=row[8], species=row[9],
                        crosswalk_ambiguous=len(taxa) != 1)
            for i, obj in columns.items():
                if row[i] in {"", "NA", "0"}:
                    continue
                for taxon in taxa:
                    self.candidates[(taxon, obj)].append((data, i + 1, header[i], row[i]))

        self.raw = defaultdict(list)
        self.deposit_frequency = Counter()
        for idx, raw in iter_records(root / "data/raw/bacdive_strains.json"):
            bid = raw.get("General", {}).get("BacDive-ID")
            tokens = {a for _, raw_text, _ in raw_accessions(raw, idx) for a in accession_tokens(raw_text)}
            self.deposit_frequency.update(tokens)
            if bid in native_ids:
                tax = raw.get("Name and taxonomic classification", {})
                refs = defaultdict(list)
                for path, item in nested_entries(raw, "Reference", f"/{idx}"):
                    if "@id" in item:
                        refs[str(item["@id"])].append(path)
                self.raw[bid].append((idx, tokens, tax.get("genus"), tax.get("species"), observations(raw, idx), refs))

        prod = source("data/transformed/bactotraits/edges.tsv").splitlines(keepends=True)
        self.header = prod[0].decode().rstrip("\r\n").split("\t")
        self.producer = defaultdict(list)
        for line, raw in enumerate(prod[1:], 2):
            self.producer[tuple(raw.decode().rstrip("\r\n").split("\t"))].append((line, sha(raw)))

    def record_index(self, bid):
        if bid not in self._indices:
            self._indices[bid] = tuple(idx for (idx,) in self.db.execute(
                "SELECT record_index FROM records WHERE bacdive_id=? ORDER BY record_index", (bid,)))
        return self._indices[bid]

    def paper_mentions(self, idx):
        if idx not in self._mentions:
            self._mentions[idx] = tuple(self.db.execute(
                "SELECT role,normalized_doi,reference_pointer,reference_id FROM doi_occurrences "
                "WHERE record_index=? AND role IN ('reference_doi','bibliography_doi') ORDER BY pointer,start_char",
                (idx,)))
        return self._mentions[idx]

    def bind(self, fields):
        report = {"disposition": "outside_selected_producer_namespace", "field_status": "unchecked",
                  "field_references": [], "record_typed_keys": [], "field_typed_keys": []}
        if (fields["primary_knowledge_source"] != SOURCE or not fields["subject"].startswith("NCBITaxon:")
                or not fields["object"].startswith("METPO:")):
            return report
        projected = self.producer.get(tuple(fields.get(k, "") for k in self.header), [])
        if len(projected) != 1:
            return {**report, "disposition": "absent_or_ambiguous_archived_producer_row"}
        line, row_sha = projected[0]
        report.update(producer_line=line, producer_row_sha256=row_sha)
        obj = fields["object"]
        if obj not in self.columns:
            return {**report, "disposition": "unsupported_property_mapping"}
        matches = self.candidates.get((fields["subject"], obj), [])
        if len(matches) != 1:
            return {**report, "disposition": "ambiguous_native_row_or_column" if matches else "native_property_absent",
                    "candidate_count": len(matches)}
        native, column, name, cell = matches[0]
        bid = native["bacdive_id"]
        report.update(native_line=native["native_line"], native_row_sha256=native["native_row_sha256"],
                      source_column_index=column, source_column=name, source_value=cell, candidate_bacdive_id=bid)
        rows = self.raw.get(bid, [])
        if native["crosswalk_ambiguous"] or len(rows) != 1:
            return {**report, "disposition": "missing_or_ambiguous_strain"}
        idx, accessions, genus, species, obs, raw_refs = rows[0]
        if self.record_index(bid) != (idx,):
            raise ValueError("Raw array and authenticated catalogue disagree")
        deposits = set(native["accessions"])
        if (not deposits or not deposits <= accessions or not any(self.deposit_frequency[d] == 1 for d in deposits)
                or (genus, species) != (native["genus"], native["genus"] + " " + native["species"])):
            return {**report, "disposition": "strain_identity_not_reconciled"}
        mentions = self.paper_mentions(idx)
        report.update(disposition="strain_and_property_bound", record_index=idx,
                      matching_native_deposits=sorted(deposits),
                      unique_matching_deposits=sorted(d for d in deposits if self.deposit_frequency[d] == 1),
                      record_typed_keys=sorted({key for _, key, _, _ in mentions}))
        if name not in FIELD_VALUES:
            return report
        field, expected = FIELD_VALUES[name]
        owned = obs.get(field, [])
        if cell != "1" or not owned or any(value != expected for _, value, _ in owned):
            return {**report, "field_status": "raw_property_absent_or_discordant"}
        refs = []
        for path, _, ids in owned:
            if not ids:
                return {**report, "field_status": "raw_reference_unresolved"}
            for ref in ids:
                items = raw_refs.get(str(ref), [])
                if len(items) != 1:
                    return {**report, "field_status": "raw_reference_unresolved"}
                ptr = items[0]
                refs.append(dict(field=path, reference_id=str(ref), item=ptr,
                                 typed_keys=sorted({k for role, k, p, rid in mentions
                                                    if role == "reference_doi" and p == ptr and rid == str(ref)})))
        return {**report, "field_status": "matching_raw_field_and_unique_reference", "field_references": refs,
                "field_typed_keys": sorted({k for ref in refs for k in ref["typed_keys"]})}

    @staticmethod
    def source_pins():
        return {"historical_code_commit": COMMIT, "file_sha256": {**PINS, **CONFIG}}

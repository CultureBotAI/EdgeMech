"""Interpret bounded collection spellings for #493, 2026-12-09.

Inputs are the six IJSEM columns and an original #367 occurrence. Return a
candidate row and exact pointers or a specific hold. No collection aliases.
"""
import re
from collections import defaultdict

from match_ijsem_shape_source_rows_20261209 import (
    COLLECTIONS,
    COMPILATION,
    Compilation,
    deposit,
    exact,
    literal_shape,
    original_doi,
)

BANKS = COLLECTIONS | {"HAMBI"}
NUMBER = re.compile(r"[0-9]+T?")
DESIGNATION = re.compile(r"([A-Z][A-Z0-9.-]*?)[ ]*([0-9]+)(T?)")


def bank_token(literal):
    """Accept compact forms only for listed collections and numeric identifiers."""
    literal = literal.strip()
    if "=" in literal:
        parts = deposit(literal, "=")
        return tuple(parts.split(" ", 1)) if parts else None
    match = re.fullmatch(r"([A-Z]+)([0-9]+T?)", literal)
    if match and match[1] in BANKS:
        return match[1], match[2]
    return None


def raw_banks(fields):
    result = defaultdict(list)
    for field in fields:
        for literal in field["literal"].split(","):
            literal = literal.strip()
            parsed = deposit(literal, " ")
            if parsed:
                bank, code = parsed.split(" ", 1)
                result[bank].append((code, literal, field["pointer"]))
            elif (parsed := bank_token(literal)):
                bank, code = parsed
                result[bank].append((code, literal, field["pointer"]))
    return result


def designation_key(value):
    if not isinstance(value, str):
        return None
    match = DESIGNATION.fullmatch(value.strip())
    return (match[1], match[2], match[3]) if match else None


class CompactCompilation(Compilation):
    def __init__(self, rows):
        super().__init__(rows)
        self.possible = defaultdict(set)
        self.designations = defaultdict(set)
        for number, fields in self.rows.items():
            key = designation_key(fields["strain name"])
            if key:
                self.designations[self.species(fields), key].add(number)
                if key[2] == "T":
                    self.designations[self.species(fields), (*key[:2], "")].add(number)
            for literal in fields["culture collection codes"].split("|"):
                pair = bank_token(literal)
                if pair and pair[0] in BANKS:
                    self.possible[pair].add(number)
                    if NUMBER.fullmatch(pair[1]) and pair[1].endswith("T"):
                        self.possible[pair[0], pair[1][:-1]].add(number)

    def candidate_rows(self, row, raw, identity):
        candidates = {r["data_row"] for r in row["compilation_row_candidates"]}
        raw_designation = identity["strain_designation"]
        alternatives = [(raw_designation, identity["owner_pointer"] + "/strain designation")] if exact(raw_designation) else [
            (part.strip(), field["pointer"]) for field in row["raw_collection_fields"]
            for part in field["literal"].split(",")
        ]
        for literal, _ in alternatives:
            candidates.update(self.designations.get((exact(identity["species"]), designation_key(literal)), ()))
        for bank, tokens in raw.items():
            for code, _, _ in tokens:
                candidates.update(self.possible.get((bank, code), ()))
        return candidates, alternatives

    def compact_identity(self, row, owners, type_info, alias_owners):
        if len(row["raw_identity"]) != 1:
            return "taxon_name_unmatched", None
        identity, = row["raw_identity"]
        raw_designation = identity["strain_designation"]
        raw = raw_banks(row["raw_collection_fields"])
        candidates, alternatives = self.candidate_rows(row, raw, identity)
        if len(candidates) != 1:
            return ("competing_compilation_rows" if candidates else "no_candidate"), None
        number, = candidates
        fields = self.rows[number]
        if self.species(fields) != exact(identity["species"]):
            return "taxon_name_unmatched", None

        dataset = defaultdict(list)
        for token in fields["culture collection codes"].split("|"):
            pair = bank_token(token)
            if pair:
                dataset[pair[0]].append((pair[1], token.strip()))
            elif (prefix := re.match(r"^([A-Z]+)", token.strip())) and prefix[1] in raw:
                return "unresolved_shared_collection_spelling", None
        for field in row["raw_collection_fields"]:
            for token in field["literal"].split(","):
                token = token.strip()
                prefix = re.match(r"^([A-Z]+)", token)
                if prefix and prefix[1] in dataset and not (deposit(token, " ") or bank_token(token)):
                    return "unresolved_shared_collection_spelling", None
        witnesses = []
        changed = False
        type_suffix = False
        index, = row["raw_record_indices"]
        for bank in sorted(raw.keys() & dataset.keys()):
            seen_codes = {code for code, _, _ in raw[bank]}
            source_codes = {code for code, _ in dataset[bank]}
            if len(seen_codes) != 1 or len(source_codes) != 1:
                return "competing_codes_in_shared_collection", None
            code, = seen_codes
            printed, = source_codes
            stripped_type = printed != code
            if stripped_type and not (code.isascii() and code.isdigit() and printed == code + "T"):
                return "conflicting_collection_accessions", None
            if bank not in BANKS:
                if stripped_type:
                    return "unresolved_shared_collection_spelling", None
                continue
            if owners.get((bank, code)) != {index}:
                return "raw_deposit_owner_collision", None
            if stripped_type and owners.get((bank, printed)):
                return "literal_T_accession_present_in_raw", None
            tokens = sorted({token for _, token in dataset[bank]})
            changed |= stripped_type or any("=" not in token for token in tokens)
            type_suffix |= stripped_type
            witnesses.append({
                "collection": bank, "raw_code": code, "dataset_code": printed,
                "compilation_tokens": tokens, "type_marker_interpretation": stripped_type,
                "raw_tokens": [{"literal": literal, "pointer": pointer} for _, literal, pointer in raw[bank]],
            })
        if not changed or len(witnesses) < 2:
            return "fewer_than_two_independent_collections_or_no_new_spelling", None

        source_designation = fields["strain name"]
        source_key = designation_key(source_designation)
        aliases = []
        for literal, pointer in alternatives:
            candidate = designation_key(literal)
            if exact(literal) and exact(literal) == exact(source_designation):
                aliases.append((literal, pointer, False))
            elif candidate and source_key and candidate[:2] == source_key[:2]:
                if candidate[2] == source_key[2] or (not candidate[2] and source_key[2] == "T"):
                    aliases.append((literal, pointer, candidate[2] != source_key[2]))
        if not aliases:
            return "unconfirmed_strain_designation", None
        for literal, _, stripped in aliases:
            key = designation_key(literal)
            if key and alias_owners.get(key) != {index}:
                return "raw_designation_owner_collision", None
            if stripped and alias_owners.get(source_key):
                return "literal_T_designation_present_in_raw", None
        if not exact(raw_designation):
            used = {t["literal"] for w in witnesses for t in w["raw_tokens"]}
            aliases = [a for a in aliases if a[0] not in used]
            if not aliases:
                return "designation_repeats_a_deposit_witness", None
        type_suffix |= any(a[2] for a in aliases)
        if type_suffix and not (type_info and all(item["value"] == "yes" for item in type_info)):
            return "type_marker_without_positive_raw_type_status", None
        return "qualified_compact_identity", {
            "dataset_row": number, "dataset_fields": fields, "collection_witnesses": witnesses,
            "type_status": type_info, "designation_witnesses": [
                {"raw_literal": v, "pointer": p, "interpreted_terminal_type_marker": t} for v, p, t in aliases
            ],
        }

    def match_row(self, row, owners, type_info, alias_owners):
        state, witness = self.compact_identity(row, owners, type_info, alias_owners)
        if witness is None:
            return state, None
        fields = witness["dataset_fields"]
        shape = fields["cell shape"]
        shapes = set(row["retained_shape_by_pointer"].values())
        compatible = literal_shape(shape) and {literal_shape(s) for s in shapes} == {literal_shape(shape)}
        if not compatible and not (row["object"] == "METPO:1000668" and shapes == {"coccus-shaped"} and shape == "cocci"):
            return "incompatible_cell_shape", None
        doi = original_doi(fields["article doi"])
        if not doi or doi == COMPILATION:
            return "invalid_or_compiler_doi", None
        return "qualified_compact_deposit_bibliography", {**witness, "doi": doi}

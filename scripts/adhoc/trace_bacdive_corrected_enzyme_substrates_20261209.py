"""Reopen the finite September #1249/#1250 source adjudications and release rows.

2026-12-09. Inputs: original KG files, scope/history receipts and one private
bibliographical citation. Output: one private provisional case or a distinct
historical record. No organism record or experimental procedure is returned.
"""

import argparse
import csv
import gzip
import hashlib
import io
import json
import os
import stat
import tempfile
import zlib
from dataclasses import dataclass
from pathlib import Path

import yaml
from kg_microbe_curation.identity import occurrence_id

MANIFEST = "f585e55a616d3771f382c91c78713cb8d74812c7ba177576090ccd5f9e6654b2"
ARCHIVE = "158e7131025c7941ae98d70af5ca14d6efb69857ed019f7f61fa9b44279b2345"
CASES = {
    7526: ("EC:3.2.1.20", "CHEBI:91122", 220, [119], 1249),
    7532: ("EC:3.2.1.22", "CHEBI:546840", 222, [28, 120, 271], 1250),
}


def require(ok, label):
    if not ok:
        raise ValueError(label)


def digest(data):
    return hashlib.sha256(data).hexdigest()


@dataclass(frozen=True)
class Pinned:
    path: Path
    sha: str

    def verify(self):
        with self.path.open("rb") as stream:
            require(hashlib.file_digest(stream, "sha256").hexdigest() == self.sha, str(self.path))

    def read_bytes(self):
        data = self.path.read_bytes()
        require(digest(data) == self.sha, str(self.path))
        return data

    def read_text(self):
        return self.read_bytes().decode()

    def rows_at(self, *ordinals):
        """Hash the same byte stream that supplies the selected rows, bounded in memory."""
        require(ordinals and min(ordinals) > 0, "positive TSV data ordinals required")
        selected = set(ordinals)
        rows = {}
        with self.path.open("rb") as stream:
            header = stream.readline()
            names = header.decode().rstrip("\r\n").split("\t")
            sha = hashlib.sha256(header)
            for number in range(1, max(ordinals) + 1):
                data = stream.readline()
                require(data, "requested ordinal exceeds file")
                sha.update(data)
                if number in selected:
                    cells = data.decode().rstrip("\r\n").split("\t")
                    rows[number] = dict(zip(names, cells, strict=True)), digest(data)
            for block in iter(lambda: stream.read(4 << 20), b""):
                sha.update(block)
            require(sha.hexdigest() == self.sha, str(self.path))
        return [rows[n] for n in ordinals]


@dataclass(frozen=True)
class Inputs:
    kg: Path
    archive: Path
    evidence: Path
    scientific: Path | None = None

    def asset(self, path, sha, sources):
        # The archive and science directories may be nested under the other two.
        for label, root in (
            ("archive", self.archive),
            ("science", self.scientific),
            ("evidence", self.evidence),
            ("kg", self.kg),
        ):
            if root is not None and path.is_relative_to(root):
                role = f"{label}/{path.relative_to(root).as_posix()}"
                require(role not in sources or sources[role] == sha, "conflicting source role")
                sources[role] = sha
                return Pinned(path, sha)
        raise ValueError("unassigned input role")


def tsv(asset):
    return list(csv.DictReader(io.StringIO(asset.read_text(), newline=""), delimiter="\t"))


def json_lines(asset):
    for line in io.BytesIO(asset.read_bytes()):
        yield json.loads(line)


def one(values):
    rows = list(values)
    require(len(rows) == 1, "expected exactly one matching record")
    return rows[0]


def historical(ordinal, inputs):
    subject, obj, source_record, lines, issue = CASES[ordinal]
    sources = {}

    def pin(path, sha):
        return inputs.asset(path, sha, sources)

    base = inputs.kg / "data/merged/20260929"
    fresh = inputs.archive / "fresh-source-acceptance-1408"
    manifest = json.loads(pin(base / "manifest.json", MANIFEST).read_bytes())
    member = "merged-kg_edges.tsv"
    edgesha = manifest["members"][member]["sha256"]
    [(actual, rowsha)] = pin(base / member, edgesha).rows_at(ordinal)
    for path in (
        base / "merged-kg.tar.gz",
        inputs.archive / "production-rebuild/merged/merged-kg.tar.gz",
    ):
        pin(path, ARCHIVE).verify()
    actual_nonblank = {k: v for k, v in actual.items() if v}
    expected = {
        "subject": subject,
        "predicate": "biolink:has_input",
        "object": obj,
        "relation": "RO:0002233",
        "primary_knowledge_source": "infores:bacdive",
        "knowledge_level": "knowledge_assertion",
        "agent_type": "manual_agent",
    }
    require(actual_nonblank == expected and len(actual) == 30, "release row")
    oid = occurrence_id(
        manifest_sha256=MANIFEST,
        member=member,
        member_sha256=edgesha,
        row_number=ordinal,
        row_sha256=rowsha,
    )
    producer = pin(
        inputs.kg / "data/transformed/bacdive/edges.tsv",
        "94ad93a5f610338a9eaf6df4cfd5114779e54d9b9a82197fd9b029c94f3e0591",
    )
    [(prodrow, prodsha)] = producer.rows_at(source_record)
    require(len(prodrow) == 13 and {k: v for k, v in prodrow.items() if v} == expected, "producer")
    for filename, sha, number, target in [
        (
            "merged-assertions.jsonl",
            "c3b92e5aa0717240ee97dc94d11b9bec5833603ee05a3b38d696e4dbf215028e",
            ordinal,
            actual,
        ),
        (
            "source-assertions.jsonl",
            "a7caf2c936cf503b43eaa8c2da01a4e393fd35a2a4cc392729d6d0a06a145042",
            source_record,
            prodrow,
        ),
    ]:
        matches = (
            r
            for r in json_lines(pin(fresh / "source-projection-02" / filename, sha))
            if r["row"] == target
        )
        require(one(matches)["record"] == number, filename)
    pin(
        fresh / "source-projection-02/result.json",
        "c5526e13ab4b72ceab168baeac3c4310d440b96585cbf596ef5f3b29ccde0ce9",
    ).verify()
    accept = pin(
        fresh / "BACDIVE-EC-SOURCE-AND-MERGE-ACCEPTANCE.md",
        "90fa0ce4add9c17a0b53381c21fa80d290ae398eb84fd8c41903f6af7668c008",
    ).read_text()
    require(f"{subject} biolink:has_input {obj}" in accept, "individual correction acceptance")
    legacy = pin(
        inputs.archive / "worktree/kg_microbe/transform_utils/bacdive/tmp/bacdive_mappings.tsv",
        "f39e9753fe2879877b2cba51c9896f44515f3a5785e790deb0d0bd5ca02c9379",
    )
    policy = pin(
        inputs.kg / "mappings/canonical/bacdive_ec_substrate_corrections.tsv",
        "fe02d844d13f7a052d44d10e5568b264485ea0f4657c3cbf234389bf80d0eacb",
    )
    audit = pin(
        inputs.kg / "data/transformed/bacdive/ec_substrate_corrections.tsv",
        "2bacffd5a45300f6a18155369b6453b2581da477cbe62660cff71774131cd854",
    )
    matched = [a for a in tsv(audit) if json.loads(a["emitted_edge_json"]) == expected]
    require(sorted(int(a["source_line"]) for a in matched) == lines, "raw correction multiplicity")
    corrections = []
    for a in matched:
        line = int(a["source_line"])
        [(original, original_sha)] = legacy.rows_at(line - 1)
        p = one(p for p in tsv(policy) if p["correction_id"] == a["correction_id"])
        require(
            json.loads(a["source_row_json"]) == original
            and all(p[k] == v for k, v in original.items()),
            "raw/policy",
        )
        require(
            a["source_sha256"] == legacy.sha
            and a["policy_sha256"] == policy.sha
            and p["corrected_chebi_id"] == obj
            and json.loads(a["original_edge_json"]) == dict(expected, object="CHEBI:54684")
            and a["status"] == "corrected",
            "policy transition",
        )
        corrections.append(
            {
                "physical_line": line,
                "raw_row_sha256": original_sha,
                "raw": original,
                "policy_id": a["correction_id"],
                "withheld_source_fields": a["withheld_source_fields"],
            }
        )
    capsule = pin(
        inputs.evidence / "evidence-status-partition-224/full.json.gz",
        "36d2b549ff4aec09e9a86f3e0a9b27bc2bab4629c5eb53e31c0b00462171e027",
    )
    prior = json.loads(gzip.decompress(capsule.read_bytes()))
    require(prior["edge_member_sha256"] == edgesha, "history release")
    old = [r for part in prior["partitions"] for r in part["historical_rows"]]
    require(
        len(old) == 600
        and not any(r["ordinal"] == ordinal or r["occurrence_id"] == oid for r in old),
        "historical overlap",
    )
    earlier = json.loads(
        pin(
            inputs.evidence / "taxonomy-cache-review/named-full.json",
            "9bcb1bcbdc068d4c6976960e9b395decf92e35222bd782d7b43784d29d59a20a",
        ).read_bytes()
    )
    ten = [r for r in earlier["rows"] if r["individual_producer_review"] is not None]
    require(
        len(ten) == 10
        and not any(r["release_ordinal"] == ordinal or r["occurrence_id"] == oid for r in ten),
        "October taxonomy overlap",
    )
    scope = inputs.evidence / "selected-review-scope-v1"
    part = json.loads(
        pin(
            scope / "selected-scope-manifest.json",
            "cf35f1bbcae2014d2afd786863fb436cc5800207ad34dcd00be65069456fd6e8",
        ).read_bytes()
    )["partitions"][0]
    bits = zlib.decompress(pin(scope / part["file"], part["sha256"]).read_bytes())
    offset = ordinal - part["first"]
    require(
        0 <= offset <= part["last"] - part["first"]
        and digest(bits) == part["bitmap_sha256"]
        and bits[offset // 8] & (1 << (offset % 8)),
        "release eligibility",
    )
    if issue == 1249:
        ctx = pin(
            fresh / "issue286-context-join-02/backbone-with-context.jsonl",
            "182510290b7c05c7c7994cca5c299665220b270c204c291b9d86b0ae2f257dea",
        )
        check = one(x for x in json_lines(ctx) if x["original_id"] == "CAS-RN:3767-28-0")
        owner = one(
            x
            for x in check["current_non_cas_context_join"]["saved_bacdive_context"]
            if "fresh_ec_merged_assertions" in x
        )
        require(
            one(owner["fresh_ec_merged_assertions"])["row"] == actual
            and one(owner["fresh_ec_source_assertions"])["row"] == prodrow,
            "286 historical attribution",
        )
    else:
        note = pin(
            inputs.archive / "issue286-galactoside-review.md",
            "2f5f0da76228aef451b41110af4c0b1e7e1221f741d40bd6d7b1378ff9c83aad",
        ).read_text()
        require("28, 120 and 271" in note and "CHEBI:546840" in note, "1250 named rows")
    repo = "https://github.com/Knowledge-Graph-Hub/kg-microbe/issues/"
    return {
        "release_ordinal": ordinal,
        "release_occurrence_id": oid,
        "release_row_sha256": rowsha,
        "assertion": expected,
        "eligible": True,
        "producer_data_ordinal": source_record,
        "producer_row_sha256": prodsha,
        "source_corrections": corrections,
        "cutoff": prior["cutoff"],
        "historical_status": "precutoff_individual_producer_assessment_linked_to_original_release_occurrence",
        "precutoff_source": {
            "issue": f"{repo}{issue}",
            "opened_utc": "2026-09-29T11:54:59Z" if issue == 1249 else "2026-09-29T11:57:02Z",
            "candidate_preservation": f"{repo}1265#issuecomment-5904171308",
            "candidate_preservation_utc": "2026-09-30T04:40:45Z",
            "additional_individual_context": f"{repo}286#issuecomment-5904201640"
            if issue == 1249
            else None,
            "admitted_generating_commit": "1408e7099d039026d7611c240938d8e177753406",
        },
        "source_fidelity_boundary": "The effective enzyme/substrate assignment comes from the exact reviewed mapping policy applied to the original eight-cell legacy source. Strain records and their DOI lists are outside this route.",
        "overlap": {
            "four_historical_inventories": False,
            "ten_October_taxonomy_occurrences": False,
        },
        "historical_occurrences_supported": 1,
        "release_publications": [],
        "credits": {"calibration": 0, "scientific": 0, "production": 0},
        "source_sha256": sources,
    }


def scientific(result, inputs):
    sources = result["source_sha256"]

    def pin(path, sha):
        return inputs.asset(path, sha, sources)

    base = inputs.kg / "data/merged/20260929"
    manifest = json.loads(pin(base / "manifest.json", MANIFEST).read_bytes())
    nodes = pin(base / "merged-kg_nodes.tsv", manifest["members"]["merged-kg_nodes.tsv"]["sha256"])
    (subject, subject_sha), (obj, obj_sha) = nodes.rows_at(1142, 1090)
    require(
        subject["id"] == "EC:3.2.1.20"
        and subject["category"] == "biolink:MolecularActivity|biolink:Protein"
        and subject["name"] == "alpha-glucosidase"
        and subject["description"] == "",
        "released subject",
    )
    require(
        obj["id"] == "CHEBI:91122"
        and obj["category"] == "biolink:ChemicalEntity"
        and obj["name"] == "4-nitrophenyl alpha-D-glucopyranoside"
        and "β-" in obj["description"],
        "released object",
    )
    native = json.loads(
        pin(
            inputs.archive / "issue286-glucoside-authority.1cVWUE/native-authority.json",
            "71b06e518f68c9bc3f64aaa98a0688191787d4bb43d4007061b33ef372e68c65",
        ).read_bytes()
    )
    node = one(
        r["node"]
        for r in native["raw_selected_nodes_or_exact_identifier_references"]
        if r["node"]["id"].endswith("/CHEBI_91122")
    )
    props = {r["pred"].split("/")[-1]: r["val"] for r in node["meta"]["basicPropertyValues"]}
    current = json.loads(
        pin(
            inputs.scientific / "chebi-91122-public.json",
            "0560b4ad814ca9f1689e881f78d959fae2c568e717304d11f35c000389fcf788",
        ).read_bytes()
    )
    chem = current["chemical_data"]
    key = current["default_structure"]["standard_inchi_key"]
    require(
        props["charge"] == "0"
        and chem["charge"] == 0
        and chem["formula"] == props["generalized_empirical_formula"] == "C12H15NO8"
        and key == props["inchi_key_string"] == "IFBHRQDFSNCLOZ-ZIQFBCGOSA-N"
        and obj["name"] in [x["ascii_name"] for x in current["names"]["IUPAC NAME"]],
        "chemical identity",
    )
    model = yaml.safe_load(
        pin(
            inputs.scientific / "biolink-v4.4.2.yaml",
            "b6a1320772a92d69e84b8c700cd6386dffe45ed635c8197d61e22b6a6fa3b35e",
        ).read_bytes()
    )
    slot = model["slots"]["has input"]
    require(
        slot["domain"] == "biological process or activity"
        and slot["range"] == "named thing"
        and "RO:0002233" in slot["exact_mappings"]
        and model["classes"]["molecular activity"]["slot_usage"]["has input"]["range"]
        == "molecular entity"
        and model["classes"]["molecular entity"]["is_a"] == "chemical entity",
        "Biolink slot",
    )
    pub = json.loads(
        pin(
            inputs.scientific / "primary-1994-epmc.json",
            "d6cd734a03d4c2e740c102639f7af34d9cef81f1acf73ab4dcc77bcd11797b07",
        ).read_bytes()
    )
    cite = json.loads(
        pin(
            inputs.scientific / "literature-public-citation.json",
            "0ecf8ae1d26bb8942e88f8476579fe58f13af518b731e5e32873d2efcfa31171",
        ).read_bytes()
    )
    require(
        pub["id"] == cite["pmid"]
        and pub["doi"] == cite["doi"] == "10.1128/aem.60.9.3074-3078.1994"
        and pub["title"] == cite["title"]
        and cite["source_excerpt"] in pub["abstractText"],
        "direct activity study",
    )
    authored = json.loads(
        pin(
            inputs.scientific / "assessment.json",
            "07b86270794252f073f85ba7cc0d93ee8296b4785ca4060f697aedda10a9d86b",
        ).read_bytes()
    )
    require(
        authored["release_occurrence_id"] == result["release_occurrence_id"]
        and authored["release_row_sha256"] == result["release_row_sha256"]
        and authored["producer_row_sha256"] == result["producer_row_sha256"]
        and authored["publication"] == cite
        and authored["credits"] == result["credits"],
        "authored packet identity",
    )
    result.update(
        {
            "assessment_status": "nonblind_provisional",
            "publication": cite,
            "nodes": {
                "subject": {
                    "data_ordinal": 1142,
                    "sha256": subject_sha,
                    "name": subject["name"],
                    "categories": subject["category"],
                    "description": subject["description"],
                },
                "object": {
                    "data_ordinal": 1090,
                    "sha256": obj_sha,
                    "name": obj["name"],
                    "categories": obj["category"],
                    "description": obj["description"],
                    "formal_charge": chem["charge"],
                    "formula": chem["formula"],
                    "inchi_key": key,
                },
            },
            "authorities": {
                "chemistry": "https://www.ebi.ac.uk/chebi/CHEBI:91122",
                "activity": "https://iubmb.qmul.ac.uk/enzyme/EC3/2/1/20.html",
                "model": "https://raw.githubusercontent.com/biolink/biolink-model/v4.4.2/biolink-model.yaml",
            },
            "assessments": authored["assessments"],
        }
    )


def save(path, payload):
    data = (json.dumps(payload, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode()
    with tempfile.NamedTemporaryFile(dir=path.parent) as tmp:
        tmp.write(data)
        tmp.flush()
        os.fsync(tmp.fileno())
        try:
            os.link(tmp.name, path)
        except FileExistsError:
            pass
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
        mode = os.fstat(stream.fileno()).st_mode
        require(
            stat.S_ISREG(mode) and mode & 0o077 == 0 and stream.read() == data,
            "existing output type, permissions or bytes differ",
        )
    print(path, digest(data))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ordinal", type=int, choices=CASES)
    parser.add_argument("output", type=Path)
    for option in ("kg", "archive", "evidence"):
        parser.add_argument("--" + option, type=Path, required=True)
    parser.add_argument(
        "--scientific", type=Path, help="Also reopen the later private 7526 assessment"
    )
    args = parser.parse_args(argv)
    inputs = Inputs(
        args.kg.resolve(),
        args.archive.resolve(),
        args.evidence.resolve(),
        args.scientific.resolve() if args.scientific else None,
    )
    packet = historical(args.ordinal, inputs)
    if args.ordinal == 7526 and inputs.scientific is not None:
        scientific(packet, inputs)
    save(args.output, packet)


if __name__ == "__main__":
    main()

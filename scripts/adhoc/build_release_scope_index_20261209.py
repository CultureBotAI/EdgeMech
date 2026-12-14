"""Build or query the private, policy-neutral EdgeMech ordinal index (2026-12-09).

Read the frozen release census, admitted ontology input receipts, and two
historical ID lists. Write compressed one-byte flags for contiguous ordinals.
Inputs and outputs are private. This post-PR299 audit assigns no review credit.
"""

import argparse
import hashlib
import json
import zlib
from collections import Counter
from pathlib import Path

import duckdb
import pyarrow as pa
import pyarrow.csv as csv
import pyarrow.parquet as pq

CENSUS = "a2b8353349816fd067ab3a7112fd1c2f5ee9c02971591ea52f31e9b981cbdd2e"
AUTHORITY = "667070867f17dec5b1e3d1d4394dc99409e1b315d9bc4379fc2dbd69d053f908"
RELEASE = "f585e55a616d3771f382c91c78713cb8d74812c7ba177576090ccd5f9e6654b2"
MEMBER = "e6a846112ff8c769a8daa8a3c509c3390bd7b5e341c7998ce9188ebece9d4c9a"
CANDIDATES = "32522e9a12210217a15cbf17e6ef1be75234140480d010701a5abf7229cd56be"
QUOTES = "92c0a199facced0f9a82294a3707c1eb90b60061e4b1c158d87a138795108e55"
KEY = ("subject", "predicate", "object", "primary_knowledge_source")
CLASSES = ("unmatched", "subclass_of", "part_of_or_has_part", "other_ontology_tuple")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def checked(path, expected):
    data = path.read_bytes()
    if sha(data) != expected:
        raise ValueError(f"SHA-256 mismatch: {path}")
    return data


def save(path, data):
    with path.open("xb") as stream:
        stream.write(data)
    if path.read_bytes() != data:
        raise ValueError(f"Output readback failed: {path}")


def load_sources(args):
    census = json.loads(checked(args.census / "census-manifest.json", CENSUS))
    authority = json.loads(checked(args.authority, AUTHORITY))
    if (authority["release_manifest_sha256"] != RELEASE
            or authority["members"]["merged-kg_edges.tsv"]["sha256"] != MEMBER
            or census["source"]["manifest_sha256"] != RELEASE
            or census["source"]["edge_member_sha256"] != MEMBER):
        raise ValueError("Release input identities disagree")
    candidates = json.loads(checked(args.candidates, CANDIDATES))["candidate_union_ids"]
    quotes = json.loads(checked(args.quotes, QUOTES))["exact_release_links"]
    if len(set(candidates)) != 1287 or len({q["occurrence_id"] for q in quotes}) != 10:
        raise ValueError("Unexpected historical evidence sets")
    return census, authority, candidates, quotes


def load_keys(db, kg, authority):
    db.execute("CREATE TABLE all_keys(subject VARCHAR, predicate VARCHAR, object VARCHAR, primary_knowledge_source VARCHAR)")
    for name, descriptor in authority["admitted_ontology_edge_files"].items():
        data = checked(kg / name, descriptor["sha256"])
        if len(data) != descriptor["bytes"]:
            raise ValueError("Ontology input size mismatch")
        table = csv.read_csv(pa.BufferReader(data), parse_options=csv.ParseOptions(delimiter="\t", quote_char=False),
                             convert_options=csv.ConvertOptions(include_columns=KEY,
                                                                column_types=dict.fromkeys(KEY, pa.string())))
        db.register("incoming", table)
        db.execute("INSERT INTO all_keys SELECT * FROM incoming")
        db.unregister("incoming")
    db.execute("CREATE TABLE ontology AS SELECT DISTINCT * FROM all_keys")
    db.execute("DROP TABLE all_keys")
    db.execute("CREATE TABLE ontology_sources AS SELECT DISTINCT primary_knowledge_source FROM ontology")


def decode_flags(byte):
    if not 0 <= byte < 32:
        raise ValueError("Invalid ordinal-index byte")
    category = byte & 3
    return dict(ontology_tuple_class=CLASSES[category], exclude_under_subclass=category == 1,
                exclude_under_subclass_or_partonomy=category in (1, 2), exclude_under_all_ontology_tuples=category != 0,
                historical_candidate_ledger=bool(byte & 4), historical_ten_quote_pilot=bool(byte & 8),
                source_name_in_admitted_ontologies=bool(byte & 16))


def build(args):
    census, authority, candidates, quotes = load_sources(args)
    output = args.output
    output.mkdir(mode=0o700, parents=False, exist_ok=False)
    parts = census["partitions"] if args.full else census["partitions"][:1]
    descriptors = []
    flags_total = Counter()
    query = """
        WITH fields AS (SELECT row_number, occurrence_id, string_split(decode(source_row),chr(9)) f FROM input),
        edges AS (SELECT row_number, occurrence_id, f[1] AS subject, f[2] AS predicate, f[3] AS object,
                           f[5] AS primary_knowledge_source FROM fields)
        SELECT row_number, cast((CASE WHEN k.subject IS NULL THEN 0 WHEN e.predicate='biolink:subclass_of' THEN 1
                           WHEN e.predicate IN ('biolink:part_of','biolink:has_part') THEN 2 ELSE 3 END)
                   + 4 * (h.id IS NOT NULL)::INT + 8 * (q.id IS NOT NULL)::INT
                   + 16 * (s.primary_knowledge_source IS NOT NULL)::INT AS UTINYINT) AS flags
        FROM edges e LEFT JOIN ontology k USING (subject,predicate,object,primary_knowledge_source)
        LEFT JOIN ontology_sources s USING (primary_knowledge_source)
        LEFT JOIN history h ON e.occurrence_id=h.id LEFT JOIN quote_ids q ON e.occurrence_id=q.id
        ORDER BY row_number
    """
    if census["source"]["header"][:5] != ["subject", "predicate", "object", "relation", "primary_knowledge_source"]:
        raise ValueError("Unknown release field layout")
    with duckdb.connect(config={"threads": 2, "memory_limit": "1600MB", "max_temp_directory_size": "0B"}) as db:
        load_keys(db, args.kg, authority)
        db.execute("CREATE TABLE history AS SELECT unnest(?::VARCHAR[]) id", [candidates])
        db.execute("CREATE TABLE quote_ids AS SELECT unnest(?::VARCHAR[]) id", [[q["occurrence_id"] for q in quotes]])
        next_row = 1
        for batch_index in range(0, len(parts), 8):
            group = parts[batch_index:batch_index + 8]
            tables = []
            for part in group:
                data = checked(args.census / part["path"], part["sha256"])
                if len(data) != part["bytes"]:
                    raise ValueError("Census partition size mismatch")
                tables.append(pq.read_table(pa.BufferReader(data), columns=["row_number", "occurrence_id", "source_row"]))
            db.register("input", pa.concat_tables(tables))
            columns = db.sql(query).to_arrow_table()
            db.unregister("input")
            flags = columns.column("flags").combine_chunks().to_numpy().tobytes()
            numbers = columns.column("row_number").to_pylist()
            if numbers != list(range(next_row, next_row + sum(p["rows"] for p in group))):
                raise ValueError("Noncontiguous or repeated release ordinal")
            offset = 0
            for local_index, part in enumerate(group):
                if (part["first_row"], part["last_row"]) != (next_row, next_row + part["rows"] - 1):
                    raise ValueError("Unexpected census partition boundaries")
                block = flags[offset:offset + part["rows"]]
                compressed = zlib.compress(block, level=6)
                index = batch_index + local_index
                filename = f"ordinals-{index:04d}.zlib"
                save(output / filename, compressed)
                flags_total.update(block)
                descriptors.append(dict(index=index, first=next_row, last=part["last_row"], file=filename,
                                        census_partition_sha256=part["sha256"], sha256=sha(compressed),
                                        uncompressed_sha256=sha(block)))
                next_row += part["rows"]
                offset += part["rows"]
    result = dict(format="edgemech-release-ordinal-flags/v1", phase="full" if args.full else "first_partition",
                  release_manifest_sha256=RELEASE, member_sha256=MEMBER, census_manifest_sha256=CENSUS,
                  authority_sha256=AUTHORITY, candidate_ledger_sha256=CANDIDATES, historical_quote_sha256=QUOTES,
                  source_files=authority["admitted_ontology_edge_files"], builder_sha256=sha(Path(__file__).read_bytes()),
                  occurrences=next_row - 1, census_occurrences=census["source"]["source_rows"],
                  populations=dict(sorted(flags_total.items())), partitions=descriptors,
                  encoding={"codec": "zlib", "bytes_per_occurrence": 1, "class_mask": 3, "classes": CLASSES,
                            "historical_candidate_bit": 4, "historical_ten_quote_bit": 8, "ontology_source_name_bit": 16},
                  scientific_review_credit=0, baseline_frozen=False, exclusion_policy_selected=False,
                  semantics="Masks compare literal subject, predicate, object and primary knowledge source to the 14 "
                            "admitted ontology inputs. A matching tuple may have other contributing transforms; "
                            "a nonmatching tuple has no exact occurrence in these inputs. Historical flags identify "
                            "only the two named evidence sets. Each one-based ordinal is offset from its shard's first.")
    if args.full and result["occurrences"] != result["census_occurrences"]:
        raise ValueError("Incomplete full census")
    save(output / "manifest.json", (json.dumps(result, indent=2) + "\n").encode())
    print(output / "manifest.json", sha((output / "manifest.json").read_bytes()), result["occurrences"])


def lookup(index, manifest_sha256, ordinal):
    manifest = json.loads(checked(index / "manifest.json", manifest_sha256))
    if not 1 <= ordinal <= manifest["occurrences"] or manifest["format"] != "edgemech-release-ordinal-flags/v1":
        raise ValueError("Ordinal outside this index or unknown format")
    part = next(p for p in manifest["partitions"] if p["first"] <= ordinal <= p["last"])
    block = zlib.decompress(checked(index / part["file"], part["sha256"]))
    if len(block) != part["last"] - part["first"] + 1 or sha(block) != part["uncompressed_sha256"]:
        raise ValueError("Decoded shard differs from descriptor")
    return dict(ordinal=ordinal, member_sha256=manifest["member_sha256"],
                **decode_flags(block[ordinal - part["first"]]), baseline_frozen=False, scientific_review_credit=0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    create = modes.add_parser("build")
    for name in ("kg", "census", "authority", "candidates", "quotes", "output"):
        create.add_argument("--" + name, type=Path, required=True)
    create.add_argument("--full", action="store_true")
    get = modes.add_parser("get")
    get.add_argument("--index", type=Path, required=True)
    get.add_argument("--manifest-sha256", required=True)
    get.add_argument("--ordinal", type=int, required=True)
    args = parser.parse_args()
    if args.mode == "build":
        build(args)
    else:
        print(json.dumps(lookup(args.index, args.manifest_sha256, args.ordinal), indent=2))

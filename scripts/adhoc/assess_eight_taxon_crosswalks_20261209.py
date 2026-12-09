"""Replay eight individual, nonblind taxonomic crosswalk assessments for EdgeMech #470.

2026-12-09. Reopen the original row projections, frozen nomenclature and registry
evidence, and four previously inspected publications. Private files contain each
original's six judgments and a readback. No graph, reviewer or queue is updated.
"""

import argparse
import csv
import io
import json
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

import yaml
from corroborate_residual_gtdb_strain_identifiers_20261209 import INPUTS
from lookup_release_bacdive_citations_20261209 import checked
from plan_microbedecoder_assembly_locators_20261209 import CSV_SHA
from prepare_bacdive_citation_20261208 import digest, encoded
from supplement_assembly_citation_routes_20261209 import save_verified_private
from verify_assembly_citation_correction_20261209 import index, require

MODEL = "b6a1320772a92d69e84b8c700cd6386dffe45ed635c8197d61e22b6a6fa3b35e"
PROJECTIONS = {
    "released.csv": "18f84fe22878bfbdaec7e7b28b6768c2bec25f92571e10aefe6cd56c265b59d9",
    "eligibility.jsonl": "7a06d49e9899b58f7e4b34d65d9217b28558fb2f935ae0ad5ae37220a50076ef",
    "frozen-node-rows.tsv": "582aea00290effa568a539617ecd9fd8081afdc60938714420856313cac6bd9d",
    "frozen-producer-rows.tsv": "803bd80dcb632457f54f6e1a7b842d42c636054a967e7db5af91c9381f626049",
    "gold-declarations.tsv": "3bfd2ec24d7ae2b4f519251f82829c39584efb13fade179486eee33452fd1658",
    "taxonomy-lineages.tsv": "03ef1ce163c3596d2ce62e7ef68aabc2e8f0a18977e802aa7ac4923e17afc7be",
    "ncbi-taxdump-eight-ranks.tsv": "779c801f19da51ddd103eb06abbe4020e45f90290de308b58d4968ea98d8ed60",
}
# The final member of each triplet is the distinct assembly control in #454.
GROUPS = {15348: 7682713, 15362: 7750710, 20527: 7779195, 20503: 7961832}
CANARY = 7750709
UPSTREAM = {
    "ncbi_taxdump_archive": "2e9675bdb2c353aae185316319c23c06955eec1bbf9efed4e39875661ee8d2d1",
    "producer_edges": "5476c0d905ad454e90ff86ec40c175a04d7bbe0c8b1475a23a20cab0b52615f9",
    "release_nodes": "0e5aa4e0c510e1ad3476d4298f21189a61f20b73b385d6c1ba60bbb36dd8b3a5",
}
BASE = "remaining-assembly-citation-sources-20261209"
PROOFS = {
    15348: (
        f"{BASE}/case-7682713",
        "83e02950a55e19317d1087da7c7d50a73d25d71cd4bb0971f9455f9cfcf264ec",
    ),
    15362: (
        f"{BASE}/case-7750710",
        "2c0fd1001e6c869a70188aa2b59fb1ba9d28ff19cc0693778272993fedfbe2bd",
    ),
    20503: (
        f"{BASE}/case-7961832",
        "72c8d790822ae323ddf68fc06a523d150fc374bda8d32393a3a54949b63a4ef7",
    ),
    20527: (
        "parundibacterium-7779195",
        "c38217c327a90ef9490baeb5fccb7636f2efdb0f8d7c24fd9bc18ff7d4b89fd6",
    ),
}
TERREUM = "1148f8b5e8ed22173dfb583b6e28d723edbc1e08853d0f36540ebffbb95a533c"
COLUMNS = (
    "Genus",
    "Species",
    "Strain",
    "LPSN_ID",
    "NCBI_Genus",
    "NCBI_Species",
    "NCBI_Taxonomy_ID",
    "GOLD_Organism_ID",
    "GTDB_ID",
    "BacDive_ID",
)


def named_rows(data, delim):
    return list(csv.DictReader(io.StringIO(data.decode(), newline=""), delimiter=delim))


def numbered_rows(data):
    # The frozen extracts prefix each original TSV row (header included) with a data ordinal.
    lines = data.splitlines(keepends=True)
    header = lines[0].split(b"\t", 1)[1].decode().rstrip("\r\n").split("\t")
    result = []
    for line in lines[1:]:
        ordinal, raw = line.split(b"\t", 1)
        item = dict(zip(header, raw.decode().rstrip("\r\n").split("\t"), strict=True))
        result.append(dict(data_ordinal=int(ordinal), member_line_sha256=digest(raw), **item))
    return result


def load_sources(args):
    p = {name: checked(args.projections / name, value) for name, value in PROJECTIONS.items()}
    graph = named_rows(p["released.csv"], ",")
    native = {}
    data = checked(args.native, CSV_SHA)
    rows = csv.DictReader(io.StringIO(data.decode("utf-8", errors="surrogateescape"), newline=""))
    for n, row in enumerate(rows, 1):
        if n in GROUPS:
            native[n] = {k: row[k] for k in COLUMNS}
    require(native.keys() == GROUPS.keys(), "Missing a native source row")
    inventory = json.loads(checked(args.evidence / BASE / "full-v2.json", INPUTS["full"]))
    model = yaml.safe_load(checked(args.model, MODEL))
    slot = model["slots"]["close match"]
    cls = model["classes"]["organism taxon"]
    require(
        slot["symmetric"] is True
        and "skos:closeMatch" in slot["exact_mappings"]
        and slot["is_a"] == "related to at concept level"
        and cls["is_a"] == "named thing"
        and "strains or subspecies" in cls["description"],
        "Model definitions differ",
    )
    return dict(
        graph={int(r["row_number"]): r for r in graph},
        nodes=index(numbered_rows(p["frozen-node-rows.tsv"]), "id"),
        producer=numbered_rows(p["frozen-producer-rows.tsv"]),
        gold=index(named_rows(p["gold-declarations.tsv"], "\t"), "id"),
        lineage=named_rows(p["taxonomy-lineages.tsv"], "\t"),
        ranks={
            "NCBITaxon:" + n: {"rank": rank, "parent": "NCBITaxon:" + parent}
            for n, parent, rank in csv.reader(
                io.StringIO(p["ncbi-taxdump-eight-ranks.tsv"].decode()), delimiter="\t"
            )
        },
        native=native,
        eligible=index(
            [json.loads(line) for line in p["eligibility.jsonl"].splitlines()], "ordinal"
        ),
        inventory=index(inventory["occurrences"], "ordinal"),
        records=index(inventory["raw_records"], "bacdive_id"),
        release_pins={
            k: inventory[k]
            for k in (
                "release_manifest_sha256",
                "edge_member_sha256",
                "scope_manifest_sha256",
                "gss_sha256",
                "catalog_sha256",
                "raw_sha256",
            )
        },
    )


def normalize(value):
    return " ".join(value.split())


def evidence_for_group(root, n, assembly):
    dirname, pin = PROOFS[n]
    folder = root / dirname
    prior = json.loads(checked(folder / "assessment.json", pin))
    require(prior["ordinal"] == GROUPS[n], "Wrong assembly case witness")
    secondary = None
    if n in (15348, 15362):
        if n == 15348:
            p = prior["source_evidence"]["paper"]
            snippets, doi, xml_sha = p["exact_excerpts"], p["doi"], p["xml_sha256"]
            source_sha = prior["source_evidence"]["ncbi"]["original_sha256"]
        else:
            p = prior["primary"]
            snippets, doi, xml_sha = p["excerpts"], p["doi"], p["original_sha256"]
            source_sha = prior["independent_ncbi"]["original_sha256"]
        xml = ET.fromstring(checked(root / BASE / "case-7682713/xanthomonas-ncbi.xml", xml_sha))
        contents = normalize("".join(xml.find(".//article-meta/abstract").itertext()))
        require(
            xml.findtext(".//article-id[@pub-id-type='doi']") == doi
            and xml.find(".//body") is None,
            "Wrong article identity or indexed extent",
        )
        report_name = "assembly-metadata.json"
        locator = (
            "JATS front/article-meta/abstract, final sentence, corresponding strain and combination"
        )
    else:
        if n == 20503:
            primary, validation, _ = prior["independent_sources"]
            snippets, doi, xml_sha = (
                [primary["snippet"]],
                primary["doi"],
                prior["source_sha256"]["original-pubmed.xml"],
            )
            xml = ET.fromstring(checked(folder / "original-pubmed.xml", xml_sha))
            require(
                doi in [e.text for e in xml.findall(".//ArticleId[@IdType='doi']")],
                "Wrong primary DOI",
            )
            contents = normalize(
                " ".join("".join(el.itertext()) for el in xml.findall(".//AbstractText"))
            )
            report_name = "ncbi-original.json"
            locator = "PubMed indexed primary abstract, final sentence"
        else:
            sci = json.loads(checked(folder / "scientific-assessment.json", TERREUM))
            primary, validation = sci["evidence"][:2]
            snippets, doi, xml_sha = (
                [primary["snippet"]],
                primary["doi"],
                primary["original_sha256"],
            )
            (entry,) = json.loads(checked(folder / "epmc.json", xml_sha))["resultList"]["result"]
            require(entry["doi"] == doi, "Wrong original description DOI")
            # Europe PMC returns superscript markup inside abstractText.
            contents = normalize(
                "".join(ET.fromstring("<text>" + entry["abstractText"] + "</text>").itertext())
            )
            report_name = "ncbi-assembly.json"
            locator = "Europe PMC indexed primary abstract, final sentence"
        source_sha = prior["source_sha256"][report_name]
        vsha = "70a1c58739c64440b12821db3cf62c41e90410add535c3291e61a7f0020b785d"
        vxml = ET.fromstring(checked(root / BASE / "case-7961832/validation.xml", vsha))
        table = vxml.find(".//*[@id='IT1']")
        prefix = "Affinundibacterium amnicola" if n == 20503 else "Parundibacterium terreum"
        rows = [
            [normalize("".join(cell.itertext())) for cell in tr.findall("td")]
            for tr in table.findall(".//tr")
        ]
        (cells,) = [c for c in rows if c and c[0].startswith(prefix + " ")]
        require(
            vxml.findtext(".//article-id[@pub-id-type='doi']") == validation["doi"]
            and validation["snippet"] in cells[2]
            and "comb. nov." in cells[1],
            "Validation-list passage differs",
        )
        secondary = dict(
            doi=validation["doi"],
            sha256=vsha,
            locator=f"Published JATS Table IT1, {prefix}, cells 1–3",
            snippets=[validation["snippet"]],
            extent="full-text table; selected row only",
        )
    require(
        all(normalize(s) in contents for s in snippets),
        "Stored passage differs from primary abstract",
    )
    (report,) = json.loads(checked(folder / report_name, source_sha))["reports"]
    require(report["accession"] == assembly, "Independent registry refers to another assembly")
    org = report["organism"]
    return dict(
        prior_assembly_ordinal=GROUPS[n],
        prior_assessment_sha256=pin,
        primary=dict(
            doi=doi,
            sha256=xml_sha,
            locator=locator,
            snippets=snippets,
            extent="indexed primary abstract",
        ),
        validation_list=secondary,
        registry=dict(
            accession=report["accession"],
            paired=report["assembly_info"]["paired_assembly"]["accession"],
            organism=org["organism_name"],
            taxid=org["tax_id"],
            strain=org["infraspecific_names"]["strain"],
            sha256=source_sha,
            pointer="/reports/0/organism",
        ),
    )


def producer_route(edge, native, producer, declarations):
    target = edge["target"]
    (p,) = [
        r
        for r in producer
        if (r["source_record"], r["subject"], r["object"], r["original_object"])
        == (edge["source_record"], edge["subject"], target, edge["original_object"])
    ]
    require(
        p["predicate"] == edge["predicate"] == "biolink:close_match"
        and p["relation"] == "skos:closeMatch"
        and p["primary_knowledge_source"] == "infores:microbedecoder",
        "Producer relation differs",
    )
    number = "NCBITaxon:" + native["NCBI_Taxonomy_ID"]
    gold = "gold:" + native["GOLD_Organism_ID"]
    declaration = declarations[gold]
    if edge["original_object"]:
        require(
            edge["original_object"] == gold and declaration["xref"] == target == number,
            "Folded GOLD mapping differs",
        )
        route, column = "gold_folded_to_ncbitaxon", "GOLD_Organism_ID"
    elif target == number:
        route, column = "native_numeric_ncbitaxon", "NCBI_Taxonomy_ID"
    else:
        require(target == gold and declaration["xref"] == number, "Literal GOLD mapping differs")
        route, column = "native_gold_organism", "GOLD_Organism_ID"
    return dict(
        route=route,
        column=column,
        literal=native[column],
        producer_data_row=p["data_ordinal"],
        producer_row_sha256=p["member_line_sha256"],
        original_object=p["original_object"],
        producer_source_record=p["source_record"],
        gold_declaration=declaration,
        compare_taxon=number,
    )


def compact_node(n):
    return {
        k: n[k] for k in ("data_ordinal", "member_line_sha256", "id", "name", "category", "xref")
    }


def assess(root, src, n, ordinal):
    edge = src["graph"][ordinal]
    native = src["native"][n]
    require(
        ordinal in (GROUPS[n] - 2, GROUPS[n] - 1)
        and edge["source_record"] == f"sha256:{CSV_SHA}#record={n}",
        "Assembly control or wrong logical source row",
    )
    route = producer_route(edge, native, src["producer"], src["gold"])
    base = src["inventory"][GROUPS[n]]
    require(
        base["native_row"] == n
        and native["LPSN_ID"] == base["native_lpsn"]
        and edge["subject"] == "lpsn:" + base["released_lpsn"]
        and base["native_bacdive_id"] == native["BacDive_ID"]
        and base["gss_rows"][native["LPSN_ID"]]["record_lnk"] == base["released_lpsn"],
        "Nomenclatural link or record differs",
    )
    subject, obj = (
        compact_node(src["nodes"][edge["subject"]]),
        compact_node(src["nodes"][edge["target"]]),
    )
    proof = evidence_for_group(root, n, base["assembly"])
    reg = proof["registry"]
    correct = f"NCBITaxon:{reg['taxid']}"
    bad = route["compare_taxon"]
    lineage = {k: [r for r in src["lineage"] if r["child"] == k] for k in (correct, bad)}
    ranks = {key: src["ranks"][key] for key in (correct, bad)}
    require(
        ranks[correct]["rank"] == "species"
        and all(ranks[key]["parent"] == lineage[key][1]["id"] for key in ranks),
        "Verified taxonomy rank or immediate parent differs",
    )
    require(
        subject["name"] == reg["organism"] == lineage[correct][0]["name"]
        and correct not in {r["id"] for r in lineage[bad]}
        and bad not in {r["id"] for r in lineage[correct]}
        and lineage[bad][0]["name"] == src["nodes"][bad]["name"]
        and reg["strain"] in {s.strip() for s in native["Strain"].split(";")}
        and subject["category"] == obj["category"] == "biolink:OrganismTaxon",
        "Lineage or node mismatch",
    )
    if obj["id"].startswith("gold:"):
        require(
            obj["name"] == route["gold_declaration"]["name"] and obj["xref"] == bad,
            "GOLD declaration and graph node differ",
        )
    require(
        src["eligible"][ordinal]["status"] == "eligible_without_such_evidence_in_these_inventories",
        "Historical scope differs",
    )
    raw = dict(src["records"][int(native["BacDive_ID"])])
    raw["typed_mentions"] = [
        {k: v for k, v in m.items() if k != "reference_title"} for m in raw["typed_mentions"]
    ]
    require(
        [c["raw_index"] for c in base["raw_record_candidates"]] == [raw["raw_index"]],
        "Raw DOI owner differs",
    )
    source_witness = dict(
        scope="bibliography of the source strain; provides zero support for the released target",
        ownership_basis=(
            "The prior occurrence-bound assembly assessment records the independently checked collection-deposit bridge."
            if n in (20503, 20527)
            else "The original native BacDive ID and source strain's directly matched collection deposit identify this record."
        ),
        **raw,
    )
    target_basis = (
        "Frozen NCBI taxonomy"
        if obj["id"].startswith("NCBITaxon:")
        else "Frozen GOLD organism declaration"
    )
    mapping = {
        "gold_folded_to_ncbitaxon": "The producer folded the GOLD organism to its declared NCBITaxon cross-reference and preserved the original GOLD identifier.",
        "native_numeric_ncbitaxon": "The producer carried the native numeric NCBI identifier into the taxon endpoint.",
        "native_gold_organism": "The producer carried the native GOLD organism identifier into the GOLD endpoint.",
    }[route["route"]]
    qualifier = ""
    if obj["id"] == "gold:Go0022704":
        qualifier = " GOLD labels MH30360; the NCBI xref labels 83457. Their exact strain equivalence remains unresolved."
    if obj["id"] == "gold:Go0009442":
        qualifier = " The GOLD strain label is more specific than its NCBI species cross-reference."
    gss = base["gss_rows"][base["released_lpsn"]]
    require(
        " ".join((gss["genus_name"], gss["sp_epithet"])) == subject["name"], "Accepted name differs"
    )
    sections = {
        "claim": dict(
            category="CONTRADICTED_AS_STATED",
            rationale=f"The source strain belongs to {subject['name']} ({correct}). The selected target {obj['id']} denotes {obj['name']}. The two frozen taxon lineages are distinct.",
        ),
        "literature": dict(
            category="PARTIAL",
            rationale="The identified DOI passage establishes the source strain's nomenclatural identity. The versioned registry, source declarations and frozen taxonomy establish the target mismatch. The cited papers do not compare these two graph endpoints.",
        ),
        "relation": dict(
            category="INCORRECT",
            rationale="Biolink 4.4.2 close match is a symmetric mapping for semantically similar concepts. Both taxon nodes have suitable broad endpoint types. The distinct lineages contradict the asserted match in either direction.",
        ),
        "subject_node": dict(
            category="CORRECT",
            identity="CORRECT",
            node_category="CORRECT",
            selection_for_claim="intended source taxon",
            rationale=f"The released LPSN label {subject['name']} agrees with its accepted GSS record and the independent organism on {reg['accession']}. OrganismTaxon represents the species.",
        ),
        "object_node": dict(
            category="CORRECT",
            identity="CORRECT",
            node_category="CORRECT",
            selection_for_claim="INCORRECT",
            rationale=f"{target_basis} identifies {obj['id']} as {obj['name']}. OrganismTaxon covers species and named strains. The correctly represented node is the wrong target for this source strain."
            + qualifier,
        ),
        "source_fidelity": dict(
            category="SUPPORTED",
            rationale=f"{mapping} The released edge agrees with the checked producer row. The native field already selects a different lineage. The separately reported NCBI_Species label also disagrees with the source strain. Its text plays no part in assigning this endpoint. The producer supplies the predicate.",
        ),
    }
    return dict(
        format="edgemech.individual-nonblind-taxon-crosswalk/v1",
        ordinal=ordinal,
        occurrence_id=edge["occurrence_id"],
        original_row_sha256=edge["row_sha256"],
        assertion=edge,
        source_route=route,
        native_record=n,
        native=native,
        nodes=dict(subject=subject, object=obj),
        gss=base["gss_rows"],
        registry_and_literature=proof,
        frozen_ncbi_lineages=lineage,
        source_and_numeric_target_ranks=ranks,
        source_bacdive_bibliography=source_witness,
        six_axes=sections,
        history=src["eligible"][ordinal],
        history_extent="Four bounded pre-cutoff inventories only.",
        scientific_credit=0,
        calibration_credit=0,
        production_credit=0,
    )


def run(args):
    src = load_sources(args)
    records = []
    for n, control in GROUPS.items():
        for ordinal in (control - 2, control - 1):
            if args.phase == "canary" and ordinal != CANARY:
                continue
            item = assess(args.evidence, src, n, ordinal)
            data = encoded(item)
            outfile = args.out / str(ordinal) / "assessment.json"
            save_verified_private(outfile, data)
            saved = json.loads(checked(outfile, digest(data)))
            require(
                saved["ordinal"] == ordinal and len(saved["six_axes"]) == 6,
                "Saved assessment differs",
            )
            readback = dict(
                ordinal=ordinal,
                occurrence_id=saved["occurrence_id"],
                original_row_sha256=saved["original_row_sha256"],
                assessment_sha256=digest(data),
                source_route=saved["source_route"]["route"],
                raw_doi_mentions=len(saved["source_bacdive_bibliography"]["typed_mentions"]),
                categories={k: v["category"] for k, v in saved["six_axes"].items()},
                scientific_credit=0,
                calibration_credit=0,
                production_credit=0,
            )
            save_verified_private(outfile.with_name("readback.json"), encoded(readback))
            records.append(readback)
    require(len(records) == (1 if args.phase == "canary" else 8), "Incomplete original set")
    summary = dict(
        phase=args.phase,
        occurrences=records,
        source_methods=dict(sorted(Counter(r["source_route"] for r in records).items())),
        checked_projections=PROJECTIONS,
        upstream_members=UPSTREAM,
        other_pins=src["release_pins"],
        biolink_4_4_2=MODEL,
        scientific_credit=0,
        calibration_credit=0,
        production_credit=0,
    )
    save_verified_private(args.out / "readback.json", encoded(summary))
    print(digest(encoded(summary)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", required=True, choices=("canary", "full"))
    for arg in ("evidence", "projections", "native", "model", "out"):
        parser.add_argument("--" + arg, required=True, type=Path)
    run(parser.parse_args())

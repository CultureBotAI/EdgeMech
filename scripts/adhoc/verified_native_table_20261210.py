"""Check private native tables of verified artifacts for the nonblind ledger, December 2026.

Inputs are pre-enrolled immutable case files, an explicit receipt layout and a native
final with an independently observed caller. Output is the case-specific review extent.
"""

import json
import re
from datetime import datetime

import nonblind_six_axis_coverage_20261209 as core
import task19_deposit_assessments_20261210 as prior
from task18_deposit_assessments_20261210 import members


def checked_value(observed, expected, label):
    core.require(type(observed) is type(expected) and observed == expected, f"Different {label}")


def verify_authored_axis_evidence(tag, item, *, structured):
    if structured:
        locators = item.get("locators")
        core.require(
            isinstance(locators, list) and locators
            and all(isinstance(loc, str) and loc.strip() for loc in locators)
            and all(isinstance(item.get(k), str) and item[k].strip() for k in ("reason", "uncertainty")),
            f"Missing authored locators, reason or uncertainty for {tag}",
        )
    else:
        core.require(
            any(item.get(k) for k in ("locators", "evidence_locators", "source_locators", "evidence", "sources"))
            and any(item.get(k) for k in ("limits", "uncertainty", "uncertainties", "limitations"))
            and any(item.get(k) for k in ("reasoning", "finding", "primary_basis", "reasons", "reason")),
            f"Missing author scope or interpretation of {tag}",
        )


def verify_saved_tables(profile, outputs, value):
    for location, fields in profile.get("saved_scalar_tables", {}).items():
        observed = value(location)
        names = set(outputs) - set(fields["omitted"])
        core.require(names and set(fields["omitted"]) <= set(outputs) and set(observed) == names,
                     f"Different reopened files at {location}")
        for name in sorted(names):
            checked_value(observed[name], outputs[name][fields["field"]], f"{location} {name}")
    for location, omit in profile["saved_tables"].items():
        table = value(location)
        if isinstance(table, list):
            name_key = profile.get("saved_member_name", "path")
            named = {r[name_key]: {"bytes": r["bytes"], "sha256": r["sha256"]} for r in table}
            core.require(len(named) == len(table), "Repeated native saved artifact")
            table = named
        core.require(
            set(omit) <= outputs.keys()
            and table == {n: v for n, v in outputs.items() if n not in omit},
            f"Different saved output table at {location}",
        )


def tsv(values):
    return ("\t".join(values) + "\n").encode()


def verify_measured_endpoints(profile, value, inputs, original):
    for role, location in profile.get("measured_endpoints", {}).items():
        core.require(role in {"subject", "object"}, "Unknown released endpoint role")
        member = f"released-{role}.tsv"
        endpoint = value(location)
        checked_value(endpoint["id"], original[role], f"{role} original endpoint")
        checked_value(core.sha(tsv(endpoint)), inputs["NODE-HEADER.tsv"], f"{member} header")
        checked_value(core.sha(tsv(endpoint.values())), inputs[member], member)


def verify_located_endpoint_description(reading, data, inputs, original):
    """Compare all native node cells, preserving a cited description as a separate field."""
    names = {"NODE-HEADER.tsv", "released-subject.tsv", "released-object.tsv", "METPO-TERM.tsv"}
    for name in names:
        checked_value(core.sha(data[name]), inputs[name], name)
    header = data["NODE-HEADER.tsv"].decode().removesuffix("\n").split("\t")
    checked_value(reading["header"], "NODE-HEADER.tsv line 1", "node header locator")
    for role in ("subject", "object"):
        name = f"released-{role}.tsv"
        source = dict(zip(header, data[name].decode().removesuffix("\n").split("\t"), strict=True))
        checked_value(source["id"], original[role], f"{role} original endpoint")
        projected = dict(reading[role])
        checked_value(projected.pop("source"), name + " line 1", name)
        checked_value(list(projected), header, f"ordered {role} fields")
        if role == "object":
            cited = projected["description"]
            checked_value(cited["exact_field"], f"{name} line 1, column {header.index('description') + 1}",
                          "object description locator")
            core.require(isinstance(cited["interpretation"], str) and cited["interpretation"].strip(),
                         "Missing separate interpretation")
            terms = [line.split("\t") for line in data["METPO-TERM.tsv"].decode().splitlines()]
            defs = [r[terms[0].index("definition")] for r in terms[1:] if r[0] == source["id"]]
            checked_value(defs, [source["description"]], "registered object definition")
            projected["description"] = source["description"]
        checked_value(projected, source, f"all {role} cells")
    return names


def verify_endpoint_cell_counts(reading, data, inputs, original):
    """Compare published physical source coordinates and per-column counts with the registered TSVs."""
    members = {"NODE-HEADER.tsv", "released-subject.tsv", "released-object.tsv"}
    for name in members:
        checked_value(core.sha(data[name]), inputs[name], name)
    header = data["NODE-HEADER.tsv"].decode().removesuffix("\n").split("\t")
    checked_value(reading["column_schema"], f"NODE-HEADER.tsv:1, columns 1–{len(header)}", "node header scope")
    for role in ("subject", "object"):
        name = f"released-{role}.tsv"
        item = reading[role]
        cells = data[name].decode().removesuffix("\n").split("\t")
        checked_value(len(cells), len(header), name)
        checked_value(cells[header.index("id")], original[role], f"released {role} identifier")
        checked_value(item["exact_row"], f"{name}:1", "endpoint row locator")
        checked_value(item["sha256"], inputs[name], "authored endpoint digest")
        checked_value(item["bytes"], len(data[name]), "endpoint size")
        populated = [i for i, cell in enumerate(cells, 1) if cell]
        empty = [i for i, cell in enumerate(cells, 1) if not cell]
        core.require(json.dumps(item["populated_columns"]) == json.dumps(populated)
                     and json.dumps(item["empty_columns"]) == json.dumps(empty),
                     "Different endpoint column positions")
        if role == "object":
            counts = [len(cell.split("|")) if cell else 0 for cell in cells]
            core.require(json.dumps(item["pipe_separated_value_counts_in_column_order"]) == json.dumps(counts),
                         "Different endpoint value counts")
    return members


def corrected_outer_window(authority, data, refs):
    correction = authority["outer_window_correction"]
    name, index, caller = correction["document"], correction["index"], authority["caller_record"]
    final = authority["independent_final"]
    amended, indexed = data[name].decode(), data[index].decode()
    for original in (index, caller):
        expression = rf"(?<![\w./-]){re.escape(original)} \(SHA256([0-9a-f]{{64}})\)"
        checked_value(re.findall(expression, amended), [refs[original]["sha256"]], f"outer correction {original}")
    for original in (caller, final):
        expression = rf"(?m)^- {re.escape(original)} — SHA256([0-9a-f]{{64}})\.$"
        checked_value(re.findall(expression, indexed), [refs[original]["sha256"]], f"independent index {original}")
    lower, upper = correction["window"]
    observed = re.findall(r"exit0 was observed between Root's measured clocks"
                          r"(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z) and"
                          r"((?:\d{4}-\d{2}-\d{2}T)?\d{2}:\d{2}:\d{2}Z)\.", amended)
    core.require(len(observed) == 1, "Missing or repeated measured outer-window declaration")
    start, stop = observed[0]
    if "T" not in stop:
        stop = start.split("T")[0] + "T" + stop
    caller_tool = f"caller{authority['caller']}/tool{authority['exit_tool']}"
    core.require(re.findall(r"(?<![\w/-])caller\d+/tool[\w-]+", amended) == [caller_tool]
                 and (start, stop) == (lower, upper)
                 and datetime.fromisoformat(lower) <= datetime.fromisoformat(upper),
                 "Different corrected caller, tool, exit or measured observation window")
    return {"window_utc": [lower, upper], "source": refs[name], "amended_index": refs[index],
            "amended_caller_observation": refs[caller]}


def annotated_fields(entries):
    """Recover ordered column names and values from native [name, value, interpretation] rows."""
    fields = {}
    for name, value, interpretation in entries:
        core.require(
            isinstance(name, str) and name and name not in fields and isinstance(value, str)
            and isinstance(interpretation, str) and interpretation,
            "Missing or repeated annotated release field",
        )
        fields[name] = value
    return fields


def receipt_rows(outputs, final, *, digest_only=False, digest_first=False, bullets=False,
                 entry_counts=None, sized_bullets=None, simple_bullets=False):
    if simple_bullets:
        for name, item in outputs.items():
            matches = re.findall(rf"(?m)^- {re.escape(name)}[ \t]+([^\n]+)$", final)
            checked_value(matches, [item["sha256"]], f"independent artifact {name}")
        return
    if sized_bullets is not None:
        core.require(set(sized_bullets) <= set(outputs), "Unknown sized output")
        for name, item in outputs.items():
            size = "," + str(item["bytes"]) + "B" if name in sized_bullets else ""
            matches = re.findall(rf"(?m)^- {re.escape(name)}(?=[:,])[^\n]*$", final)
            checked_value(matches, [f"- {name}{size}: {item['sha256']}."], f"observed output {name}")
        return
    if bullets:
        for name, item in outputs.items():
            lines = re.findall(
                rf"(?m)^- {re.escape(name)} ([a-f0-9]{{64}})(?:;(\d+) bytes(?:,(\d+) entries)?)?\.$",
                final,
            )
            core.require(len(re.findall(rf"(?m)^- {re.escape(name)} ", final)) == 1
                         and len(lines) == 1 and lines[0][0] == item["sha256"]
                         and (not lines[0][1] or int(lines[0][1]) == item["bytes"]),
                         f"Different independent artifact: {name}")
            expected = (entry_counts or {}).get(name)
            actual = int(lines[0][2]) if lines[0][2] else None
            checked_value(actual, expected, f"independent entry count for {name}")
        return
    if digest_only:
        observed = re.findall(r"(?m)^\|[ \t]*([^|\s]+)[ \t]*\|[ \t]*([a-f0-9]{64})[ \t]*\|$", final)
        rows = [(n, h) for n, h in observed if n not in {"events.jsonl", "cli.stderr", "cli.stderr,0bytes"}]
        core.require(sorted(rows) == sorted((n, v["sha256"]) for n, v in outputs.items()),
                     "Different independent output digests")
        return
    pattern = r"(?m)^\|[ \t]*([^|\s]+)[ \t]*\|[ \t]*(\d+|retained stream)[ \t]*\|[ \t]*([a-f0-9]{64})[ \t]*\|$"
    if digest_first:
        pattern = r"(?m)^\|[ \t]*([^|\s]+)[ \t]*\|[ \t]*([a-f0-9]{64})[ \t]*\|[ \t]*(\d+)[ \t]*\|$"
    rows = [
        (n, h, count) if digest_first else (n, count, h)
        for n, count, h in re.findall(pattern, final)
        if n not in ("events.jsonl", "cli.stderr")
    ]
    expected = [(n, str(value["bytes"]), value["sha256"]) for n, value in outputs.items()]
    core.require(sorted(rows) == sorted(expected), "Different independent artifact table")


def indexed_exit(caller, number, clock, final_name, final_sha, observed):
    """Require one matching terminal and one attributed exit line for this original."""
    lines = caller.splitlines()
    terminal = f"|{number}|{clock}|{final_name}|{final_sha}|"
    return (
        [line for line in lines if line.startswith(f"|{number}|")] == [terminal]
        and [line for line in lines if line.startswith(f"-{number} ")] == [f"-{number} {observed}"]
    )


def verified_categories(readback, axes, *, line_citations=False, match_key="valid", value_member=False,
                        path_keys=False, category_valid=False):
    if path_keys:
        checked_value(readback, {f"axes.{k}.category": v for k, v in axes.items()}, "saved category paths")
        return
    if category_valid:
        checked_value({k: v["category"] for k, v in readback.items() if v["valid"] is True}, axes, "valid axis values")
        checked_value(len(readback), len(axes), "valid axis count")
        return
    if value_member:
        checked_value({key: item["value"] for key, item in readback.items() if item["member"] is True},
                      axes, "per-axis enum membership")
        checked_value(len(readback), len(axes), "enum membership count")
        return
    if line_citations:
        core.require(
            all(re.fullmatch(r"[0-9]+(?:[–, -]+[0-9]+)*", v["excerpt_lines"]) for v in readback.values()),
            "Missing enum source lines",
        )
        checked_value({k: v["value"] for k, v in readback.items()}, axes, "cited enum readback")
        return
    if isinstance(readback, list):
        expected = {f"axes.{key}.category": value for key, value in axes.items()}
        actual = {item["path"]: item["value"] for item in readback if item[match_key] is True}
        core.require(len(actual) == len(readback) and actual == expected, "Different enum readback")
    else:
        if readback and all(isinstance(v, dict) for v in readback.values()):
            core.require(
                all(v["passed"] is True for v in readback.values()), "Failed authored enum check"
            )
            readback = {k: v["category"] for k, v in readback.items()}
        checked_value(readback, axes, "enum readback")


def verify(authority, data, refs, entry, row, details):
    number, identifier = core.identify(entry)
    profile = authority["receipt_table"]
    docs = {name: json.loads(body) for name, body in data.items() if name.endswith(".json")}

    def value(location):
        filename, pointer = location.split("#", 1)
        return core.at_pointer(docs[filename], pointer)

    version = authority.get("attempt", "01")
    regname, task = f"REGISTRATION-{number}-{version}.json", f"TASK-{number}-{version}.md"
    control_dir = profile.get("control_directory", "control")
    endname = profile.get("completion_file", "COMPLETION.json")
    reg = docs[regname]
    inputs = members(data["INPUTS.sha256"])
    controls = {
        control_dir + "/" + name: refs[name]["sha256"] for name in ("INPUTS.sha256", regname, task)
    }
    original = value(profile["ordered_fields"])
    extra_inputs = set()
    if profile.get("numbered_continuation_rows"):
        from verified_native_continuation_20261210 import source_projection

        original, extra_inputs = source_projection(original, inputs, data, number, reg["comparator_only_ordinal"])
    elif "saved_edge_table" in profile:
        name = profile["saved_edge_table"]
        core.require(original.startswith(name + " line 2,"), "Different saved edge locator")
        header, physical = data[name].decode().splitlines()
        original = dict(zip(header.split("\t"), physical.split("\t"), strict=True))
        node_header, subject, obj = data[profile["saved_node_table"]].splitlines(keepends=True)
        core.require(core.sha(node_header) == inputs["NODE-HEADER.tsv"]
                     and core.sha(subject) == inputs["released-subject.tsv"]
                     and core.sha(obj) == inputs["released-object.tsv"], "Different saved native endpoints")
    elif "sparse_fields" in profile:
        sparse = profile["sparse_fields"]
        header = "EDGE-HEADER.tsv"
        extra_inputs.add(header)
        checked_value(refs[header]["sha256"], inputs[header], "registered sparse header")
        columns = data[header].decode().rstrip("\n").split("\t")
        names = [f"{i} {name}" for i, name in enumerate(columns, 1)] if sparse["numbered"] else columns
        populated, empty = original[sparse["present"]], original[sparse["blank"]]
        checked_value([name for name in names if name not in populated], empty, "ordered blank fields")
        core.require(set(populated) <= set(names) and all(isinstance(v, str) and v for v in populated.values()),
                     "Different populated source fields")
        original = {column: populated.get(name, "") for column, name in zip(columns, names, strict=True)}
    elif profile.get("field_format") == "annotated_columns":
        original = annotated_fields(original)
    row_bytes = tsv(original.values())
    row_hash = core.sha(row_bytes)
    verify_measured_endpoints(profile, value, inputs, original)
    if "located_endpoint_description" in profile:
        extra_inputs.update(verify_located_endpoint_description(
            value(profile["located_endpoint_description"]), data, inputs, original))
    if "endpoint_cell_counts" in profile:
        extra_inputs.update(verify_endpoint_cell_counts(value(profile["endpoint_cell_counts"]), data, inputs, original))
    if "outer_window_correction" in authority:
        correction = authority["outer_window_correction"]
        extra_inputs.update((correction["document"], correction["index"]))
    for member, location in profile.get("source_digests", {}).items():
        checked_value(value(location), inputs[member], member)
    zeroes = dict(scientific=0, production=0, calibration=0)
    axes = core.categories(row["axes"])
    expected = {
        "inputs": inputs,
        "control_hashes": controls,
        "bare_control_hashes": {n.rsplit("/", 1)[-1]: h for n, h in controls.items()},
        "target_list": [number],
        "task_sha": refs[task]["sha256"],
        "registration_sha": refs[regname]["sha256"],
        "input_count": len(inputs),
        "input_and_control_count": len(inputs) + len(controls),
        "manifest_sha": refs["INPUTS.sha256"]["sha256"],
        "row_hash": row_hash,
        "row_bytes": len(row_bytes),
        "header_bytes": len(tsv(original)),
        "populated_fields": len(original) - list(original.values()).count(""),
        "fields": 30,
        "empty_fields": list(original.values()).count(""),
        "endpoint_count": 2,
        "axis_count": len(axes),
        "case_count": 1,
        "no_new": 0,
        "control_count": len(controls),
        "physical_line": number + 1,
        "enum_sha": inputs[profile.get("enum_member", "CATEGORIES-excerpt.txt")],
        "zero_credits": zeroes,
        "assessment_sha": refs["ASSESSMENT.json"]["sha256"],
        "readback_sha": refs["READBACK.json"]["sha256"],
        "readback_bytes": len(data["READBACK.json"]),
        "assessment_bytes": len(data["ASSESSMENT.json"]),
        "report_bytes": len(data["REPORT.md"]),
        "provenance_bytes": len(data[profile["provenance_file"]]),
    }
    if "acceptance_sha" in profile["bind"]:
        expected["acceptance_sha"] = refs["ACCEPTANCE.json"]["sha256"]
    if "prospective_scope" in profile or profile.get("independent_json"):
        core.require(
            reg.get("state", "prospective_nonblind_assessment") == "prospective_nonblind_assessment"
            and all(row.get(k, "nonblind") == "nonblind" for k in ("review_mode", "mode"))
            and reg["dispatch_owner"] == "Root" and reg["assessment_targets"] == 1
            and (profile.get("independent_json") or profile["prospective_scope"] in data[authority["prospective"]].decode())
            and any("nonblind" in data[name].decode().lower() for name in
                    (authority["prospective"], authority["independent_final"])),
            "Different independently registered nonblind scope",
        )
    else:
        core.require(reg["state"] == "prospective_nonblind_assessment"
            and row[profile["mode_field"]] == profile.get("mode_value", "prospective_nonblind_assessment")
            and row[profile["mode_field"]] in (
            "prospective_nonblind_assessment",
            "single nonblind assessment",
            "nonblind, offline, single September original occurrence",
            "September positive original, exposed nonblind assessment",
            "nonblind",
        ), "Different registered nonblind mode")
    core.require(
        reg["ordinal"] == number
        and reg["occurrence_id"] == identifier
        and row == docs["ASSESSMENT.json"]
        and reg["original_release_row_sha256"] == inputs[profile["release_member"]] == row_hash
        and core.sha(tsv(original)) == inputs[profile.get("edge_header", "EDGE-HEADER.tsv")]
        and len(original) == 30
        and reg["manifest_sha256"] == expected["manifest_sha"]
        and reg["task_sha256"] == refs[task]["sha256"]
        and sorted(reg["readable_controls"]) == sorted(controls),
        "Different original, registration, or completed case",
    )
    checked_value(reg["research_files"], len(inputs), "registered research input count")
    checked_value(reg["new_literal_quote_allowance"], 0, "new quotation allowance")
    for name, doc in docs.items():
        if profile.get("independent_json") and name in (authority["independent_final"], authority["prospective"]):
            continue  # Both observer schemas are verified separately against the native author and controls.
        if name == "ASSESSMENT.json" and "nested_identity" in profile:
            number_path, id_path = profile["nested_identity"]
            checked_value(core.at_pointer(doc, number_path), number, "original ordinal")
            checked_value(core.at_pointer(doc, id_path), identifier, "original occurrence")
            checked_value(doc.get("ordinal", number), number, "declared original ordinal")
            checked_value(doc.get("occurrence_id", identifier), identifier, "declared original occurrence")
        elif "ordinal" in doc:
            core.require(
                core.identify(doc) == (number, identifier), f"Different identity in {name}"
            )
        else:
            core.require(doc.get("occurrence_id") == identifier, f"Different identity in {name}")
        nested_scope = name == "ASSESSMENT.json" and profile.get("credit_in_scope")
        prior.check_zero(doc, required=name in (regname, "ASSESSMENT.json", endname) and not nested_scope)
        if nested_scope:
            prior.check_zero(doc["scope"], required=True)
        core.require(doc.get("origin", "M5") == "M5", f"Different origin in {name}")
    for field, locations in profile["bind"].items():
        for location in locations:
            checked_value(value(location), expected[field], location)
    for field, location in profile.get("text_digest", {}).items():
        checked_value(re.findall(r"\b[a-f0-9]{64}\b", value(location)), [expected[field]], location)
    if "row_text" in row.get("release", {}):
        checked_value(row["release"]["row_text"], row_bytes.decode(), "literal released row")
    if "owner_acceptance_utc" in row:
        core.require(
            docs["ACCEPTANCE.json"]["accepted_utc"]
            == row["owner_acceptance_utc"]
            == docs[endname]["owner_accepted_utc"],
            "Different accepted native start",
        )
    for location, required in profile["literal"].items():
        checked_value(value(location), required, location)
    if "measured_interval" in profile:
        interval = profile["measured_interval"]
        start, repeated, stop, readback = [value(loc) for loc in interval["clocks"]]
        checked_value(start, repeated, "measured acceptance")
        first, last, reopened = [datetime.fromisoformat(v) for v in (start, stop, readback)]
        core.require(first <= last <= reopened, "Different measured native clock order")
        seconds = (last - first).total_seconds()
        core.require(seconds.is_integer(), "Unrepresentable native measured seconds")
        for location in interval["seconds"]:
            checked_value(value(location), int(seconds), location)
    if "literature_role_counts" in profile:
        pins = value(profile["literature_role_counts"])
        doi_members = [*pins["bibliography"], *pins["reference_dois"], pins["record_version"]]
        core.require(
            len({m["pointer"] for m in doi_members}) == len(doi_members)
            and all(m["doi"] for m in doi_members),
            "Different typed source citation pointers",
        )
        checked_value(value(profile["measured_citation_count"]), len(doi_members), "typed DOI count")
    if "input_pin_copy" in profile:
        core.require(
            data[profile["input_pin_copy"]] == data["INPUTS.sha256"],
            "Different native research inventory",
        )
    if "scoped_input_pins" in profile:
        expected_sources = dict(controls)
        expected_sources.update({"reviewer-input/" + name: sha for name, sha in inputs.items()})
        saved = data[profile["scoped_input_pins"]]
        if profile.get("pins_from_output"):
            # Compare manifest text only. Never resolve a parent's path from a native receipt.
            lines = saved.decode().splitlines()
            core.require(all(re.fullmatch(r"[a-f0-9]{64}  \.\./(?:control|reviewer-input)/[^/]+", line)
                             for line in lines), "Different output-relative source pins")
            saved = "\n".join(line.replace("  ../", "  ", 1) for line in lines).encode()
        core.require(
            members(saved) == expected_sources,
            "Different registered source/control pins",
        )
    if "named_input_pins" in profile:
        declared = value(profile["named_input_pins"])
        pairs = [(item["file"], item["sha256"]) for item in declared]
        expected_pairs = list(inputs.items())
        if profile.get("unordered_input_pins"):
            pairs, expected_pairs = sorted(pairs), sorted(expected_pairs)
        core.require(pairs == expected_pairs, "Different named research input pins")
    if "control_pin_table" in profile:
        declared = value(profile["control_pin_table"])
        measured = {f"{control_dir}/{n}": {"bytes": len(data[n]), "sha256": refs[n]["sha256"]}
                    for n in (regname, task, "INPUTS.sha256")}
        checked_value(sorted(declared, key=lambda v: v["file"]),
                      [{"file": key, **measured[key]} for key in sorted(measured)], "control pin table")
    saved_categories = value(profile["enum_values"])
    if profile.get("enum_detail_readback"):
        for key, observed in saved_categories.items():
            checked_value(sorted(observed["detail_keys_verified"]), sorted(row["axes"][key]["details"]),
                          f"authored detail keys for {key}")
            core.require(observed["content_checked"] and observed["disposition"], "Missing native axis readback")
        saved_categories = {key: item["category"] for key, item in saved_categories.items()}
    if "enum_check_field" in profile:
        checked_value(set(saved_categories), set(axes), "independently reopened axis names")
        saved_categories = {
            key: item["category"] for key, item in saved_categories.items()
            if item[profile["enum_check_field"]] is True
        }
    verified_categories(
        saved_categories, axes,
        line_citations=profile.get("enum_line_citations", False),
        match_key=profile.get("enum_match_key", "valid"),
        value_member=profile.get("enum_value_member", False),
        path_keys=profile.get("enum_path_keys", False),
        category_valid=profile.get("enum_category_valid", False),
    )
    for tag in axes:
        verify_authored_axis_evidence(tag, row["axes"][tag], structured=profile.get("independent_json", False))
    if "continuation" in authority:
        from verified_native_continuation_20261210 import read_continuation

        details["independent_disposition"] = read_continuation(
            authority, data, refs, row, inputs, controls, axes, value, extra_inputs
        )
        return row_hash, axes
    if profile.get("independent_json"):
        from verified_native_json_review_20261210 import verify_review

        review = verify_review(authority, data, refs, reg, row, original, inputs, controls, axes, value)
        details["independent_disposition"] = review
        return row_hash, axes
    final_name = authority["independent_final"]
    final = data[final_name].decode()
    caller_name = authority["caller_record"]
    caller = data[caller_name].decode()
    prospective = authority["prospective"]
    approval = final.split("\n\n")[1]
    if "scope_statement" in profile:
        source_scope = profile["scope_statement"].startswith(("PASS at ", "PASS for ")) and profile["scope_statement"] in approval
    else:
        source_scope = (
            re.search(r"\bPASS at (?:actual own-case (?:input/)?process|ACTUAL INPUT/ISOLATION)\b", approval)
            and "SOURCE-BOUND ARTIFACT" in approval and "NATIVE TERMINAL" in approval
        )
    core.require(
        source_scope
        and identifier in (data[prospective].decode() if profile.get("id_in_pinned_prospective") else final)
        and refs[prospective]["sha256"] in final
        and "task_complete" in final
        and authority["completed"] in final
        and "turn.completed" in final,
        "Different independent source and terminal review",
    )
    if "independent_axis_order" in profile:
        marker = profile["independent_axis_order"]
        separator = profile.get("axis_vector_separator", "; ")
        vector = separator.join(axes[k] for k in ("claim", "literature", "relation", "subject_node", "object_node", "source_fidelity"))
        core.require(marker + vector in final, "Different independent ordered categories")
    for tag, category in axes.items():
        if profile.get("independent_category_bullets"):
            label = tag.replace("_", " ").capitalize()
            observed = re.findall(rf"(?m)^- {label}: ([A-Z_]+)\.$", final)
            checked_value(observed, [category], f"independent {tag}")
        elif "independent_axis_order" not in profile:
            core.require(
                re.search(rf"\b{tag}(?:\s+|[ \t]*\|[ \t]*){category}\b", final), f"Independent {tag} differs",
            )
    output_names = set(refs) - {
        regname,
        task,
        "INPUTS.sha256",
        final_name,
        caller_name,
        prospective,
        *authority.get("supplements", []),
        *authority.get("later_corrections", []),
        *extra_inputs,
    }
    outputs = {
        name: {"bytes": len(data[name]), "sha256": refs[name]["sha256"]} for name in output_names
    }
    receipt_rows(outputs, final, digest_only=profile.get("independent_digest_table", False),
                 digest_first=profile.get("independent_digest_first", False),
                 sized_bullets=profile.get("independent_sized_bullets"),
                 simple_bullets=profile.get("independent_simple_bullets", False),
                 bullets=profile.get("independent_bullets", False),
                 entry_counts={profile["scoped_input_pins"]: len(inputs) + len(controls)}
                 if "scoped_input_pins" in profile else {})
    verify_saved_tables(profile, outputs, value)
    if caller_name != final_name:
        bound = refs[final_name]["sha256"] in caller
        if authority.get("indexed_caller"):
            bound = indexed_exit(caller, number, authority["completed"], final_name,
                                 refs[final_name]["sha256"], authority["observed_exit"])
        elif "shared_native_identity" in authority:
            bound = same_native_terminal(
                final, caller, authority["shared_native_identity"], authority["completed"]
            )
        elif "shared_completion_member" in authority:
            member = authority["shared_completion_member"]
            bound = (
                member == endname
                and member in outputs
                and named_completion_receipt(
                    caller, member, refs[member]["sha256"], authority["completed"],
                    size=len(data[member]) if authority.get("caller_binds_member_size") else None,
                )
            )
        core.require(
            final_name in caller and bound,
            "Different outer-exit final",
        )
    core.require(
        authority["observed_exit"] in caller
        and str(authority["caller"]) in authority["observed_exit"]
        and authority["exit_tool"] in authority["observed_exit"]
        and re.search(r"\bexit(?:ed)?\s*0\b", authority["observed_exit"], re.I),
        "Missing enrolled outer exit zero",
    )
    for name in authority.get("supplements", []):
        core.require(refs[name]["sha256"] in final, "Unbound supplemental process record")
    for name in authority.get("later_corrections", []):
        correction = data[name].decode()
        core.require(final_name in correction and refs[final_name]["sha256"] in correction,
                     "Later correction refers to a different final")
    details["independent_disposition"] = {
        "independent_final": refs[final_name],
        "prospective_review": refs[prospective],
        "caller_record": refs[caller_name],
        "caller": {
            "id": authority["caller"],
            "exit_code": 0,
            "tool": authority["exit_tool"],
            "task_complete_utc": authority["completed"],
        },
        "verdict": approval,
        "registered_research_inputs": len(inputs),
        "literature": row["axes"]["literature"],
        "source_fidelity": row["axes"]["source_fidelity"],
        "relation_basis": row["axes"]["relation"],
        "source_provenance": refs[profile["provenance_file"]],
        "supplements": [refs[name] for name in authority.get("supplements", [])],
    }
    for name, pointer in profile.get("additional_scope", {}).items():
        details["independent_disposition"][name] = value(pointer)
    if authority.get("later_corrections"):
        details["independent_disposition"]["later_corrections"] = [refs[n] for n in authority["later_corrections"]]
    if "outer_window_correction" in authority:
        details["independent_disposition"]["corrected_outer_observation"] = corrected_outer_window(authority, data, refs)
    if "qualification_text" in profile:
        qualifier = profile["qualification_text"]
        core.require(qualifier and final.count(qualifier) == 1, "Missing independent scope qualification")
        details["independent_disposition"]["independent_qualification"] = qualifier
    return row_hash, axes


def same_native_terminal(final, caller, identity, completed):
    """Join two separately byte-authenticated receipts using their native session, turn and terminal."""
    values = [identity["session"], identity["turn"]]
    return (
        values[0] != values[1]
        and all(re.fullmatch(r"[\da-f]{8}(?:-[\da-f]{4}){3}-[\da-f]{12}", v) for v in values)
        and all(v in final and v in caller for v in [*values, completed])
        and "turn.completed" in final and "turn.completed" in caller
    )


def named_completion_receipt(caller, member, digest, terminal, *, size=None):
    """Check the caller's explicit reference to the exact native completion already in the final table."""
    binding = (
        rf"{re.escape(member)}[ \t]+SHA256[ \t]+{digest}"
        if size is None else rf"{re.escape(member)}{size}B[ \t]+SHA256{digest}"
    )
    return (
        terminal in caller
        and re.search(rf"(?<![\w./-]){binding}(?![\w-])", caller) is not None
    )

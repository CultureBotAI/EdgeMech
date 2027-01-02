"""Publication boundaries and scientific-identity regressions for the sample browser."""

import copy
import csv
import io
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from edgemech import site

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def inputs():
    revision = site.git(ROOT, "rev-parse", "HEAD").decode().strip()
    values, provenance = site.read_inputs(ROOT, revision)
    return values, provenance, revision


def test_tree_assets_are_required_and_unlisted_files_stay_private(inputs, tmp_path, monkeypatch):
    module_path = Path(site.__file__)
    local_module = tmp_path / module_path.name
    shutil.copyfile(module_path, local_module)
    assets = tmp_path / "site_assets"
    shutil.copytree(module_path.with_name("site_assets"), assets)
    monkeypatch.setattr(site, "__file__", str(local_module))
    (assets / "mech-tree" / "unused.txt").write_text("unpublished fixture")
    published = tmp_path / "complete"
    site.build(ROOT, published, inputs[2], canary=True)
    for name in ("mech-tree.js", "mech-tree.css", "portable-adapter.js", "LICENSE-CODE"):
        assert (published / "mech-tree" / name).read_bytes() == (assets / "mech-tree" / name).read_bytes()
        assert (published / "mech-tree" / name).stat().st_size
    tree = (published / "tree.html").read_text()
    assert "ONE-RECORD CANARY" in tree and "BUILD_SCOPE" not in tree
    assert 'href="index.html"' in tree and 'href="catalogue/1.html"' in tree
    assert 'href="tree.html"' in (published / "index.html").read_text()
    assert 'href="../tree.html"' in (published / "catalogue/1.html").read_text()
    assert not (published / "mech-tree" / "unused.txt").exists()
    (assets / "mech-tree" / "portable-adapter.js").unlink()
    incomplete = tmp_path / "missing-asset"
    with pytest.raises(FileNotFoundError, match="portable-adapter.js"):
        site.build(ROOT, incomplete, inputs[2], canary=True)
    assert not incomplete.exists()


def test_public_scope_and_independent_assessment_axes(inputs):
    data = site.project(*inputs)
    assert data["counts"]["public_sample"] == 10000
    assert data["counts"]["retained"] == 8500
    assert data["counts"]["omitted"] == 1500
    assert sum("review" in row for row in data["records"]) == 100
    first = data["records"][0]
    assert first["content_accuracy_verdict"] == "accurate_direct_evidence"
    assert first["review"]["source_fidelity"]["verdict"] == "NOT_ASSESSABLE"
    assert first["review"]["scientific_support"]["verdict"] == "NOT_ASSESSABLE"
    assert data["census"]["counts"]["exact_eligible"] == 0
    assert data["census"]["occurrences"] == 17637435


def test_assay_context_is_editorial_and_bound_to_one_real_occurrence(inputs):
    data = site.project(*inputs)
    row, = [r for r in data["records"] if "assay_context" in r]
    assert row == site.project(*inputs, canary=True)["records"][0]
    assert row["subject"] == "kgmicrobe.strain:bacdive_171442"
    assert row["predicate"] == "METPO:2000511"
    assert row["object"] == "kgmicrobe.assay:API_20E_CIT"
    assert row["row_number"] == 4127777
    note = row["assay_context"]
    assert note["summary"] == (
        "This edge records API 20E citrate assay provenance. BacDive reports a positive "
        "result, which is represented separately by the citrate assimilation edge. "
        "The observation predicate itself does not encode polarity."
    )
    assert "no unique event ID" in note["limit"] and "source-level evidence" in note["limit"]
    assert "November 12" in note["limit"] and "September 29" in note["limit"]
    assert "reference 117337" in note["source"]
    assert all(x in note["companion"] for x in ("6098653", "6098662", "CHEBI:30769", "METPO:2000002"))
    original = inputs[0][site.FIRST][0]
    for axis in ("source_fidelity", "scientific_support"):
        assert row["review"][axis] == site.assessment(original[axis])
    assert "assay_context" not in row["review"]
    assert "CHEBI:30769" not in site.csv_bytes([row]).decode()
    assert row["content"] == site.content_vector(row)


@pytest.mark.parametrize("change", [
    "negative", "different_record", "different_well", "different_occurrence",
    "different_row", "ambiguous", "no_evidence", "other_manifest", "other_member",
])
def test_unverified_assay_context_is_withheld(inputs, change):
    values = inputs[0]
    sample = values[site.SAMPLE][0].copy()
    ledger = copy.deepcopy(values[site.FIRST][0])
    release = values[site.CENSUS]["source"].copy()
    evidence = ledger["source_fidelity"]["evidence"]
    if change == "negative":
        evidence[0]["quote"] = '"CIT": "-"'
    elif change == "different_record":
        evidence[0]["locator"] = "171298"
    elif change == "different_well":
        sample["object"] = ledger["object"] = "kgmicrobe.assay:API_20E_INO"
    elif change == "different_occurrence":
        sample["occurrence_id"] = "urn:kg-microbe:occurrence:v1:" + "f" * 64
    elif change == "different_row":
        sample["row_number"] += 1
    elif change == "ambiguous":
        evidence.append(dict(evidence[0], quote='"CIT": "-"'))
    elif change == "no_evidence":
        evidence.clear()
    elif change == "other_manifest":
        release["manifest_sha256"] = "0" * 64
    else:
        release["edge_member_sha256"] = "0" * 64
    assert site.assay_context(sample, ledger, release) is None


def test_original_claim_is_not_replaced_by_curated_change(inputs):
    data = site.project(*inputs)
    changed = next(row for row in data["records"] if "curated_change" in row)
    assert changed["predicate"] == "biolink:close_match"
    assert changed["curated_change"]["predicate"] == "biolink:same_as"
    assert changed["occurrence_id"] in {row["occurrence_id"] for row in inputs[0][site.SAMPLE]}


def test_content_describes_only_published_sample_documentation(inputs):
    from edgemech.claw_facets.facets import verify

    assert len(verify(ROOT / "src/edgemech/claw_facets")) == 40
    rows = site.project(*inputs)["records"]
    counts = site.CONTENT.counts(row["content"] for row in rows)
    assert [counts["change"][key] for key in ("present", "missing")] == [1559, 8441]
    assert [counts["review"][key] for key in ("present", "unassessed")] == [100, 9900]
    assert [counts["applicability"][key] for key in ("present", "missing", "unassessed")] == [50, 50, 9900]
    for row in rows:
        assert (row["content"][0] == "+") == ("curated_change" in row)
        if "review" not in row:
            assert row["content"][1:] == "??"
        else:
            note = any(axis.get("scientific_applicability") and axis.get("applicability_reason")
                       for axis in (row["review"]["source_fidelity"], row["review"]["scientific_support"]))
            assert row["content"][1:] == ("++" if note else "+-")


def test_public_projection_excludes_quotes_private_paths_and_source_rows(inputs):
    raw = site.encode(site.project(*inputs))
    assert b'"quote"' not in raw
    assert b"/Users/" not in raw
    assert b'"curated_source_record"' not in raw
    assert b'"source_snapshot_date":"2026-09-29"' in raw


@pytest.mark.parametrize("mutation,message", [
    ("duplicate", "duplicate occurrence"),
    ("outside", "outside the public sample"),
    ("axis", "assessment axes differ"),
    ("nested", "different occurrence"),
    ("claim", "claim differs"),
    ("census", "do not reconcile"),
])
def test_reject_inconsistent_bindings(inputs, mutation, message):
    values, provenance, revision = inputs
    values = copy.deepcopy(values)
    if mutation == "duplicate":
        values[site.SAMPLE].append(values[site.SAMPLE][0])
    elif mutation == "outside":
        values[site.FIRST][0]["occurrence_id"] = "urn:kg-microbe:occurrence:v1:" + "a" * 64
    elif mutation == "axis":
        values[site.SCIENCE].pop()
    elif mutation == "nested":
        values[site.FIRST][0]["source_fidelity"]["occurrence_id"] = "wrong"
    elif mutation == "claim":
        values[site.FIRST][0]["predicate"] = "wrong"
    else:
        values[site.CENSUS]["counts"]["exact_eligible"] += 1
    with pytest.raises(ValueError, match=message):
        site.project(values, provenance, revision)


def test_reject_uncommitted_source_bytes(inputs, monkeypatch):
    monkeypatch.setattr(site, "git", lambda *_args: b"mismatched")
    with pytest.raises(ValueError, match="uncommitted or mismatched"):
        site.read_inputs(ROOT, inputs[2])


def test_csv_neutralizes_formula_cells_and_preserves_multiline_text(inputs):
    row = site.project(*inputs, canary=True)["records"][0]
    row["subject_label"] = ' =HYPERLINK("https://example.invalid")\nnext line'
    rows = list(csv.DictReader(io.StringIO(site.csv_bytes([row]).decode())))
    assert rows[0]["subject_label"] == "'" + row["subject_label"]
    assert rows[0]["occurrence_id"] == row["occurrence_id"]
    assert rows[0]["source_fidelity"] == "NOT_ASSESSABLE"


def test_canary_build_persists_one_real_record_and_is_reproducible(inputs, tmp_path):
    first, second = tmp_path / "first", tmp_path / "second"
    one = site.build(ROOT, first, inputs[2], canary=True)
    two = site.build(ROOT, second, inputs[2], canary=True)
    assert one == two
    assert one["record_facets_revision"] == (site.CONTENT_RELEASE / "REVISION").read_text().strip()
    release = one["record_facets_source"]
    assert release["revision"] == one["record_facets_revision"]
    assert release["repository"] == "https://github.com/CultureBotAI/culturebotai-claw"
    assert release["manifest_sha256"] == site.digest((site.CONTENT_RELEASE / "release.json").read_bytes())
    for name in ("facets.py", "record-facets.js", "record-facets.css"):
        assert release["files"][name] == site.digest((site.CONTENT_RELEASE / name).read_bytes())
        if not name.endswith(".py"):
            assert release["files"][name] == site.digest((first / name).read_bytes())
    data = json.loads((first / "sample.json").read_bytes())
    assert data["content_profile"] == site.CONTENT_PROFILE
    assert data["content_states"] == {name: label for name, _, label in site.STATES.values()}
    interactive, static = (first / "index.html").read_text(), (first / "catalogue/1.html").read_text()
    assert "CONTENT_CONTROLS" not in interactive and "CONTENT_LEGEND" not in interactive
    assert interactive.count("data-content-filter=") == len(site.CONTENT_PROFILE["features"])
    assert 'id="content-legend" hidden' in interactive and 'class="mech-content-legend"' in static
    assert "mech-content-strip" in static and "record-facets.css" in static
    assert data["canary"] is True and len(data["records"]) == 1
    assert data["records"][0]["review"]["source_fidelity"]
    note = data["records"][0]["assay_context"]
    assert static.count('class="assay-context"') == 1
    assert note["summary"] in static and note["companion"] in static
    assert (first / "catalogue/1.html").stat().st_size > 0
    assert "ONE-RECORD CANARY" in (first / "index.html").read_text()
    with pytest.raises(ValueError, match="output already exists"):
        site.build(ROOT, first, inputs[2])


CITATION_REPORTS = json.loads((ROOT / "tests/fixtures/edge_citation_reports.json").read_text())


def report_pin(source):
    prefix = site.REPOSITORY + "/blob/"
    assert source["url"].startswith(prefix)
    revision, path = source["url"][len(prefix):].split("/", 1)
    assert re.fullmatch("[0-9a-f]{40}", revision)
    assert re.fullmatch("[0-9a-f]{40}", source["blob"])
    assert re.fullmatch(r"docs/(validation|reviews)/[a-z0-9-]+\.md", path)
    return revision, path


@pytest.mark.parametrize("canary", [True, False])
def test_review_scope_and_citation_populations(inputs, tmp_path, canary):
    output = tmp_path / "pages"
    site.build(ROOT, output, inputs[2], canary=canary)
    data = json.loads((output / "sample.json").read_bytes())
    page = (output / "index.html").read_text()
    scope = page.split('id="review-scope"', 1)[1].split("</section>", 1)[0]
    for term in ("independent calibration", "triple matches", "purposive", "unassessed"):
        assert term in scope
    counts = site.CONTENT.counts(row["content"] for row in data["records"])["review"]
    assert counts["present"] == sum("review" in row for row in data["records"])
    assert counts["unassessed"] == sum("review" not in row for row in data["records"])
    for state in ("present", "unassessed"):
        assert f'href="?content-review={state}#browse">{counts[state]:,} ' in scope
    coverage = page.split('id="citation-coverage"', 1)[1].split("</section>", 1)[0]
    assert "no scientific approval" in coverage and "add no sample rows" in coverage
    assert "September 29, 2026" in coverage and "December 13" in coverage
    cards = re.findall(r"<article>(.*?)</article>", coverage, re.S)
    assert len(cards) == len(CITATION_REPORTS) == 3
    assert "December 9" in cards[2]
    qualifiers = ("non-subclass index", "through a strain record", "attached to the matching shape observation")
    for card, source, qualifier in zip(cards, CITATION_REPORTS, qualifiers, strict=True):
        report_pin(source)
        assert qualifier in source["evidence"]
        assert re.findall(r'href="([^"]+)"', card) == [source["url"]]
        assert re.findall(r"\b\d{1,3}(?:,\d{3})+\b", card) == source["counts"]
        for count in source["counts"]:
            assert count in re.findall(r"\b\d{1,3}(?:,\d{3})+\b", source["evidence"])


def require_report_commit(root, revision):
    probe = subprocess.run(
        ["git", "rev-parse", "--verify", "--quiet", revision + "^{object}"], cwd=root, capture_output=True
    )
    if probe.returncode == 1 and not probe.stderr:
        if site.git(root, "rev-parse", "--is-shallow-repository").strip() == b"true":
            pytest.skip(f"Shallow checkout lacks historical report revision {revision}")
        pytest.fail(f"Missing report revision in full checkout: {revision}")
    probe.check_returncode()
    assert probe.stdout.decode().strip() == revision
    assert site.git(root, "cat-file", "-t", revision).strip() == b"commit", "Expected a report commit"


def test_report_commit_guards(tmp_path):
    missing = "0" * 40
    full = tmp_path / "full"
    site.git(tmp_path, "init", "--quiet", "--bare", str(full))
    with pytest.raises(pytest.fail.Exception, match="Missing report revision"):
        require_report_commit(full, missing)
    shallow = tmp_path / "shallow"
    site.git(tmp_path, "clone", "--quiet", "--no-checkout", "--depth=1", "--no-tags",
             ROOT.as_uri(), str(shallow))
    with pytest.raises(pytest.skip.Exception, match="Shallow checkout"):
        require_report_commit(shallow, missing)
    require_report_commit(shallow, site.git(shallow, "rev-parse", "HEAD").decode().strip())
    for repo in (full, shallow):
        blob = subprocess.check_output(["git", "-C", str(repo), "hash-object", "-w", "--stdin"],
                                       input=b"report").decode().strip()
        with pytest.raises(AssertionError, match="Expected a report commit"):
            require_report_commit(repo, blob)


@pytest.mark.parametrize("source", CITATION_REPORTS, ids=["population", "strain", "observation"])
def test_citation_source_excerpts_match_pinned_git_blobs(source):
    revision, path = report_pin(source)
    require_report_commit(ROOT, revision)
    target = f"{revision}:{path}"
    assert site.git(ROOT, "rev-parse", target).decode().strip() == source["blob"]
    assert source["evidence"] in site.git(ROOT, "show", target).decode()


def test_modified_component_cannot_stage_or_replace_a_sample(inputs, tmp_path, monkeypatch):
    previous = tmp_path / "published"
    before = site.build(ROOT, previous, inputs[2], canary=True)
    vendor = shutil.copytree(site.CONTENT_RELEASE, tmp_path / "vendor")
    (vendor / "record-facets.js").write_text("different presentation asset")
    monkeypatch.setattr(site, "CONTENT_RELEASE", vendor)
    candidate = tmp_path / "candidate"
    with pytest.raises(ValueError, match="differ from the pinned release"):
        site.build(ROOT, candidate, inputs[2], canary=True)
    assert not candidate.exists()
    assert not list(tmp_path.glob(".edge-pages-*"))
    assert json.loads((previous / "build-receipt.json").read_bytes()) == before


def test_static_catalogue_escapes_untrusted_labels(inputs, tmp_path):
    data = site.project(*inputs, canary=True)
    data["records"][0]["subject_label"] = '<img src=x onerror="alert(1)">'
    data["records"][0]["assay_context"]["source"] = "<script>hidden</script>"
    site.catalogue(data, tmp_path)
    html = (tmp_path / "catalogue/1.html").read_text()
    assert "&lt;img" in html and "<img" not in html
    assert "&lt;script&gt;" in html and "<script>" not in html


def test_large_manifest_provenance_uses_raw_file_with_visible_line_and_hash(inputs, tmp_path):
    data = site.project(*inputs, canary=True)
    source = next(item for item in data["provenance"] if item["path"] == site.SAMPLE)
    assert source["bytes"] > 7_000_000  # Too large for a GitHub blob line view.
    assert source["download_url"] == f"{site.RAW_REPOSITORY}/{inputs[2]}/{site.SAMPLE}"
    row = data["records"][0]
    assert inputs[0][site.SAMPLE][row["source_line"] - 1]["occurrence_id"] == row["occurrence_id"]
    site.catalogue(data, tmp_path)
    html = (tmp_path / "catalogue/1.html").read_text()
    assert f'href="{source["download_url"]}"' in html
    assert f'Source line {row["source_line"]} (1-based)' in html
    assert source["sha256"] in html
    assert "Exact source row" not in html and "#L" not in html

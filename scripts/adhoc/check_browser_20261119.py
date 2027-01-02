"""Render and verify Edge Pages output; local inputs/screenshots/receipt; 2026-11-19.

Requires Playwright and its Chromium runtime. No external navigation or data retrieval.
"""

from __future__ import annotations

import argparse
import functools
import gzip
import hashlib
import json
import threading
from collections import Counter
from datetime import UTC, datetime
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import sync_playwright


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *_args):
        pass


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--canary", action="store_true")
    parser.add_argument("--browser", help="Optional installed Chromium/Chrome executable")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    raw = (args.site / "sample.json").read_bytes()
    data = json.loads(raw)
    expected = 1 if args.canary else 10000
    assert len(data["records"]) == expected and data["canary"] == args.canary
    receipt = json.loads((args.site / "build-receipt.json").read_bytes())
    for path, descriptor in receipt["outputs"].items():
        payload = (args.site / path).read_bytes()
        assert len(payload) == descriptor["bytes"]
        assert hashlib.sha256(payload).hexdigest() == descriptor["sha256"]
    server = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(
        QuietHandler, directory=str(args.site.resolve())))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}/"
    checks, errors = [], []
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(executable_path=args.browser)
            page = browser.new_page(viewport={"width": 1440, "height": 1000})
            page.on("pageerror", lambda error: errors.append(str(error)))
            if args.canary:
                sample_id = data["records"][0]["occurrence_id"]
                unknown = dict(data["records"][0], disposition="unexpected")
                page.route("**/sample.json", lambda route: route.fulfill(json={"records": [unknown]}), times=1)
                page.goto(url + "tree.html#record=" + sample_id)
                page.get_by_role("alert").wait_for()
                page.get_by_role("button", name="Retry").click()
                page.get_by_role("link", name="Open full record").wait_for()
                assert page.locator(".mt-primary-id").inner_text() == sample_id
            page.goto(url)
            page.get_by_role("link", name="Browse the sample disposition tree").click()
            assert page.url == url + "tree.html"
            for asset in ("mech-tree.css", "mech-tree.js", "portable-adapter.js", "LICENSE-CODE"):
                assert page.request.get(url + "mech-tree/" + asset).ok
            assert ("ONE-RECORD CANARY" in page.locator("main").inner_text()) == args.canary
            assert "BUILD_SCOPE" not in page.locator("main").inner_text()
            page.get_by_role("link", name="Paginated sample catalogue").click()
            page.get_by_role("link", name="Sample disposition tree").click()
            page.get_by_role("link", name="EdgeMech sample browser").click()
            page.get_by_role("link", name="Browse the sample disposition tree").click()
            chart = page.locator(".mt-chart-link")
            chart.first.wait_for()
            by_id = {row["occurrence_id"]: row for row in data["records"]}
            assert len(by_id) == expected
            reasons = Counter(row["disposition"] for row in by_id.values())
            assert all(code == "retained" or code.startswith("omit_") for code in reasons)
            expected_counts = {"Retained": reasons["retained"]}
            omissions = sum(n for code, n in reasons.items() if code.startswith("omit_"))
            if omissions:
                expected_counts["Omitted"] = omissions
            if not args.canary:
                assert len(reasons) == 6
                assert expected_counts == {"Retained": data["counts"]["retained"], "Omitted": data["counts"]["omitted"]}
            labels = chart.locator(".mt-chart-name strong").all_text_contents()
            counts = [int(value.replace(",", "")) for value in chart.locator(".mt-count").all_text_contents()]
            assert len(labels) == len(expected_counts)
            assert dict(zip(labels, counts, strict=True)) == expected_counts
            for label in labels:
                page.goto(url + "tree.html")
                chart.filter(has=page.get_by_text(label, exact=True)).click()
                page.locator(".mt-record").first.click()
                selected = page.locator(".mt-primary-id").inner_text()
                selected_row = by_id[selected]
                if label == "Retained":
                    assert selected_row["disposition"] == "retained"
                else:
                    assert selected_row["disposition"].startswith("omit_")
                triple = " · ".join(selected_row.get(key + "_label") or selected_row[key]
                                    for key in ("subject", "predicate", "object"))
                assert page.locator(".mt-pane h2").inner_text() == triple
                page.get_by_role("link", name="Open full record").click()
                page.locator("#detail").get_by_text(selected, exact=True).first.wait_for()
                target = urlsplit(page.url)
                assert parse_qs(target.query)["id"] == [selected] and target.fragment == "detail"
                page.go_back()
                page.get_by_role("link", name="Open full record").wait_for()
                assert page.locator(".mt-primary-id").inner_text() == selected
            checks.append("Sample disposition tree counts, occurrence permalink and Back")
            page.goto(url)
            page.wait_for_function("!document.getElementById('query').disabled")
            assert f"/ {expected:,} published sample occurrences" in page.locator(
                "#result-count").inner_text()
            assert page.locator("#results tbody tr").count() == min(expected, 50)
            codes = {"+": "present", "-": "missing", "?": "unassessed", "/": "inapplicable"}
            strips = page.locator("#results .mech-content-strip")
            assert strips.count() == min(expected, 50)
            first_vector = data["records"][0]["content"]
            assert strips.first.locator(":scope > span").evaluate_all(
                "cells => cells.map(cell => cell.dataset.state)") == [codes[code] for code in first_vector]
            selects = page.locator("[data-content-filter]")
            assert selects.count() == 3
            for index in (0, 2):
                selects.nth(index).select_option(codes[first_vector[index]])
            mixed = sum(row["content"][0] == first_vector[0] and row["content"][2] == first_vector[2]
                        for row in data["records"])
            assert page.locator("#result-count").inner_text().startswith(f"{mixed:,} matching")
            page.reload()
            page.wait_for_selector("#content-controls:not([hidden])")
            assert page.locator("#result-count").inner_text().startswith(f"{mixed:,} matching")
            assert [selects.nth(i).input_value() for i in (0, 2)] == [codes[first_vector[i]] for i in (0, 2)]
            page.locator("button[type=reset]").click()
            page.goto(url + "?content-change=unassessed")
            page.wait_for_selector("#content-controls:not([hidden])")
            assert page.locator("#empty").is_visible() and selects.first.input_value() == "unassessed"
            page.locator("button[type=reset]").click()
            if not args.canary:
                selects.nth(1).select_option("unassessed")
                assert page.locator("#result-count").inner_text().startswith("9,900 matching")
                page.locator("button[type=reset]").click()
            checks.append("shared content strip, combined filters, cold bookmarks and reset")
            for key, value in (("change", "inapplicable"), ("review", "missing"), ("change", "invalid")):
                page.goto(url + f"?ctx=sample&content-{key}={value}")
                page.wait_for_selector("#content-controls:not([hidden])")
                select = page.locator(f'[data-content-filter="{key}"]')
                assert select.input_value() == ("" if value == "invalid" else value)
                count = expected if value == "invalid" else 0
                assert page.locator("#result-count").inner_text().startswith(f"{count:,} matching")
                page.locator("button[type=reset]").click()
                assert "ctx=sample" in page.url and "content-" not in page.url
                assert page.locator("option[data-empty-bookmark]").count() == 0
            page.goto(url + "?ctx=sample&content-change=unassessed")
            page.wait_for_selector("#content-controls:not([hidden])")
            first = data["records"][0]
            selects.first.select_option(codes[first_vector[0]])
            assert not selects.first.locator("option[data-empty-bookmark]").count()
            page.go_back()
            assert selects.first.input_value() == "unassessed" and page.locator("#empty").is_visible()
            page.go_forward()
            assert selects.first.input_value() == codes[first_vector[0]]
            page.locator("#transform").select_option(first["origin_transform"])
            combined = sum(row["origin_transform"] == first["origin_transform"] and
                           row["content"][0] == first_vector[0] for row in data["records"])
            assert page.locator("#result-count").inner_text().startswith(f"{combined:,} matching")
            page.locator("button[type=reset]").click()
            checks.append("persisted outputs and sample counts")
            page.locator("#results tbody a").first.click()
            assert page.locator("#detail").is_visible()
            assert (page.locator("#detail .mech-content-strip").get_attribute("aria-label")
                    == page.locator("#results .mech-content-strip").first.get_attribute("aria-label"))
            assert "Sample SHA-256" in page.locator("#detail-body").inner_text()
            manifest = next(item for item in data["provenance"]
                            if item["path"].endswith("/manifest.jsonl"))
            source_link = page.get_by_role("link", name="Open full source manifest (JSONL)")
            assert source_link.get_attribute("href") == manifest["download_url"]
            assert "#L" not in source_link.get_attribute("href")
            assert f'Source line: {data["records"][0]["source_line"]} (1-based)' in page.locator(
                "#detail-body").inner_text()
            assert manifest["sha256"] in page.locator("#detail-body").inner_text()
            assert page.locator("#detail .assessments article").count() == 2
            detail_url = page.url
            page.reload()
            page.wait_for_function("!document.getElementById('query').disabled")
            assert page.locator("#detail").is_visible() and page.url == detail_url
            checks.append("populated detail and stable URL refresh")
            note = first["assay_context"]
            assert sum("assay_context" in row for row in data["records"]) == 1
            context = page.locator("#detail-body > aside.assay-context")
            assert context.is_visible() and note["heading"] in context.inner_text()
            assert note["summary"] in context.inner_text() and note["limit"] in context.inner_text()
            context.locator("summary").click()
            assert note["source"] in context.inner_text() and note["companion"] in context.inner_text()
            assert "Recorded reviewer" not in context.inner_text()
            panels = page.locator("#detail .assessments article")
            for i, axis in enumerate(("source_fidelity", "scientific_support")):
                authored = first["review"][axis]
                panel = panels.nth(i).inner_text()
                assert authored["rationale"] in panel and authored["adjudicating_model"] in panel
                assert "Not assessable" in panel and note["summary"] not in panel
            if not args.canary:
                page.locator("#results tbody a").nth(1).click()
                assert page.locator("#detail").is_visible() and context.count() == 0
            checks.append("separate CIT context, signed companion and unchanged historical panels")
            page.locator("#query").fill('<img src=x onerror="alert(1)">')
            assert page.locator("#empty").is_visible()
            assert page.locator("#results tbody tr").count() == 0
            assert page.locator("#results img").count() == 0
            page.locator("button[type=reset]").click()
            assert page.locator("#detail").is_hidden()
            checks.append("literal markup query, empty state, reset")
            if not args.canary:
                page.locator("#cohort").select_option("assessed")
                assert page.locator("#result-count").inner_text().startswith("100 matching")
                page.locator("#science").select_option("SUPPORTED")
                expected_support = sum(row.get("review", {}).get("scientific_support", {}).get(
                    "verdict") == "SUPPORTED" for row in data["records"])
                assert page.locator("#result-count").inner_text().startswith(
                    f"{expected_support} matching")
                with page.expect_download() as download_info:
                    page.locator("#download-filtered").click()
                download = download_info.value
                destination = args.output / "filtered.csv"
                download.save_as(destination)
                assert destination.stat().st_size > 0
                checks.append("independent axis filters and persisted filtered CSV")
                page.locator("button[type=reset]").click()
                page.locator("#cohort").select_option("unreviewed")
                assert page.locator("#result-count").inner_text().startswith("9,900 matching")
                page.locator("#next").click()
                assert "Page 2" in page.locator("#page-label").inner_text()
                page.reload()
                page.wait_for_function("!document.getElementById('query').disabled")
                assert "Page 2" in page.locator("#page-label").inner_text()
                checks.append("unreviewed scope and paginated URL state")
            page.locator("button[type=reset]").click()
            page.locator("#query").focus()
            page.keyboard.press("Tab")
            assert page.locator("#transform").evaluate("el => el === document.activeElement")
            checks.append("keyboard filter navigation")
            # #1864, 2026-12-26. Follow both review links on the persisted build.
            desktop = page.viewport_size
            for state, count in (("present", 1 if args.canary else 100),
                                 ("unassessed", 0 if args.canary else 9900)):
                page.locator("#transform").select_option(index=1)
                page.locator("#query").fill("review-link-reset")
                assert page.locator("#transform").input_value()
                assert page.locator("#query").input_value() == "review-link-reset"
                link = page.locator(f'#review-scope a[href="?content-review={state}#browse"]')
                assert link.inner_text().startswith(f"{count:,} ")
                link.focus()
                page.keyboard.press("Enter")
                page.wait_for_url(f"**/?content-review={state}#browse")
                page.wait_for_selector("#content-controls:not([hidden])")
                assert page.locator('[data-content-filter="review"]').input_value() == state
                assert not page.locator("#query").input_value()
                assert not page.locator("#transform").input_value()
                assert parse_qs(urlsplit(page.url).query) == {"content-review": [state]}
                assert page.locator("#result-count").inner_text().startswith(f"{count:,} matching")
                page.locator("button[type=reset]").click()
            checks.append("keyboard links to both historical assessment groups")
            page.goto(url + "#citation-coverage")
            page.wait_for_function("!document.getElementById('query').disabled")
            reports = Path(__file__).resolve().parents[2] / "tests/fixtures/edge_citation_reports.json"
            targets = [report["url"] for report in json.loads(reports.read_text())]
            links = page.locator("#citation-coverage article a")
            assert links.evaluate_all("links => links.map(a => a.href)") == targets
            assert urlsplit(page.url).fragment == "citation-coverage"
            for width in (320, 390, 1440):
                page.set_viewport_size({"width": width, "height": 900})
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                assert page.locator("#citation-coverage").evaluate(
                    "section => section.scrollWidth <= section.clientWidth")
            checks.append("citation reports and sample navigation fit 320, 390 and 1440 pixels")
            page.set_viewport_size(desktop)
            page.goto(url)
            page.wait_for_function("!document.getElementById('query').disabled")
            assert page.url == url and page.viewport_size == desktop
            page.screenshot(path=str(args.output / "desktop.png"), full_page=True)
            page.set_viewport_size({"width": 390, "height": 844})
            page.goto(url)
            page.wait_for_function("!document.getElementById('query').disabled")
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            page.locator("#results tbody a").first.click()
            page.locator("#detail .assay-context summary").click()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            page.screenshot(path=str(args.output / "mobile.png"), full_page=True)
            checks.append("390px mobile layout and detail containment")
            nojs = browser.new_context(java_script_enabled=False)
            fallback = nojs.new_page()
            fallback.goto(url)
            assert fallback.locator("#content-legend").is_hidden()
            fallback.get_by_role("link", name="Browse without JavaScript").click()
            assert fallback.locator(".mech-content-legend").is_visible()
            assert fallback.locator("tbody tr").count() == min(expected, 100)
            assert fallback.locator("tbody .mech-content-strip").count() == min(expected, 100)
            assert "Historical assessment notes:" in fallback.locator(
                "tbody .mech-content-strip").first.get_attribute("aria-label")
            source_links = fallback.get_by_role("link", name="Full source manifest (JSONL)")
            assert source_links.count() == min(expected, 100)
            assert source_links.first.get_attribute("href") == manifest["download_url"]
            assert "Source line 1 (1-based)" in fallback.locator("tbody").inner_text()
            assert manifest["sha256"] in fallback.locator("main").inner_text()
            fallback.locator("tbody .assay-context summary").click()
            assert note["companion"] in fallback.locator("tbody .assay-context").inner_text()
            fallback.set_viewport_size({"width": 390, "height": 844})
            assert fallback.evaluate("document.documentElement.scrollWidth <= innerWidth")
            checks.append("JavaScript-disabled catalogue with pinned raw manifest, line and hash")
            failed = browser.new_page()
            failed.route("**/sample.json", lambda route: route.fulfill(status=503, body="unavailable"))
            failed.goto(url)
            failed.wait_for_selector("#load-error:not([hidden])")
            assert failed.locator("#query").is_disabled()
            assert failed.locator("#results tbody tr").count() == 0
            assert failed.locator("#content-legend").is_hidden()
            for mode in ("counts", "component", "render"):
                broken = browser.new_page()
                broken.on("pageerror", lambda error: errors.append(str(error)))
                if mode == "component":
                    broken.route("**/record-facets.js", lambda route: route.abort())
                elif mode == "counts":
                    stale = dict(data, records=[dict(row, content="---") for row in data["records"]])
                    def serve_sample(payload, route):
                        route.fulfill(json=payload)

                    broken.route("**/sample.json", functools.partial(serve_sample, stale))
                else:
                    broken.add_init_script("""const original = Element.prototype.insertAdjacentHTML;
                      Element.prototype.insertAdjacentHTML = function(position, html) {
                        if (this.tagName === 'TD') throw Error('fixture render failed');
                        return original.call(this, position, html);
                      };""")
                broken.goto(url)
                broken.wait_for_selector("#load-error:not([hidden])")
                assert broken.locator("#filters input:enabled, #filters select:enabled, #filters button:enabled").count() == 0
                assert broken.locator("#results tbody tr").count() == 0
                assert broken.locator("#content-controls").is_hidden()
                assert broken.locator("#content-legend").is_hidden()
                broken.evaluate("dispatchEvent(new PopStateEvent('popstate'))")
                assert broken.locator("#result-count").inner_text() == "Sample unavailable"
                broken.close()
            restricted = browser.new_page()
            restricted.on("pageerror", lambda error: errors.append(str(error)))
            restricted.add_init_script("""history.pushState = history.replaceState = () => {
              throw new DOMException('History unavailable', 'SecurityError'); };""")
            restricted.goto(url)
            restricted.wait_for_selector("#content-controls:not([hidden])")
            restricted.locator("#query").fill("no-match-example")
            assert restricted.locator("#empty").is_visible()
            restricted.locator("button[type=reset]").click()
            assert restricted.locator("#result-count").inner_text().startswith(f"{expected:,} matching")
            restricted.close()
            checks.append("failed asset load gives explicit error and no inferred results")
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
    assert not errors, errors
    result = {"date": datetime.now(UTC).date().isoformat(), "source_commit": data["source_commit"],
              "canary": args.canary, "records": expected, "checks": checks,
              "browser_errors": errors, "sample_bytes": len(raw),
              "sample_gzip_bytes": len(gzip.compress(raw, mtime=0)),
              "published_output_bytes": sum(item["bytes"] for item in receipt["outputs"].values()),
              "builder": receipt["builder"],
              "sample_sha256": hashlib.sha256(raw).hexdigest()}
    (args.output / "receipt.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()

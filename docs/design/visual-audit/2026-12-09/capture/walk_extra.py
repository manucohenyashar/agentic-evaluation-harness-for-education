"""Supplemental captures: PS9 parking drill (Route B import), Parked with items, Mark examples."""
import sys
import time

import walk_shots as w  # same argv: origin outdir

REPO = w.REPO
PS9 = REPO / "docs" / "live-tests" / "sample-materials" / "pdf" / "PS9-FORCES-01"
ROSTER = (REPO / "docs" / "live-tests" / "config" / "ps9-roster.txt")
PKG = REPO / "docs" / "live-tests" / "config" / "ps9-forces-01.aehpkg"


def ps9_version():
    for p in w.get("/api/v1/context").get("packages", []):
        if p.get("package_id") == "PS9-FORCES-01" and p.get("published_version_id"):
            return p["published_version_id"]
    return None


def main():
    with w.sync_playwright() as pw:
        browser = pw.chromium.launch(channel="msedge", headless=True)
        page = browser.new_context(viewport={"width": 1440, "height": 900}).new_page()
        page.set_default_timeout(15000)
        # Class via import file
        try:
            w.go(page, "#/class", "60-class-two")
            page.get_by_label("Class name").fill("ps9-class")
            page.locator('input[name="consent"][value="synthetic"]').check()
            page.get_by_text("Import a class list file").click()
            time.sleep(0.5)
            page.locator("main input[type=file]").first.set_input_files(str(ROSTER))
            time.sleep(2)
            w.shot(page, "61-class-import-preview")
            page.get_by_role("button", name="Make the class").click()
            time.sleep(3)
            w.shot(page, "62-class-two-made")
        except Exception as e:  # noqa: BLE001
            w.log(f"class: {e}")
        # Route B import
        try:
            w.go(page, "#/package?class=ps9-class", "63-package-before-import")
            page.locator("#import-backup").set_input_files(str(PKG))
            time.sleep(1)
            page.get_by_role("button", name="Import the test").click()
            time.sleep(1.5)
            w.shot(page, "64-import-dialog", full=False)
            w.dialog(page).get_by_role("button", name="Import").click()
            time.sleep(4)
            w.shot(page, "65-after-import")
        except Exception as e:  # noqa: BLE001
            w.log(f"import: {e}")
        v = ps9_version()
        w.log(f"ps9 version {v}")
        if v:
            try:
                w.go(page, "#/papers?class=ps9-class", "66-papers-ps9")
                page.locator("#papers-version").select_option(value=v)
                page.locator("#papers-test").set_input_files(str(PS9 / "01-test-paper.pdf"))
                sheets = sorted((PS9 / "answer-sheets").glob("*.pdf"))
                page.locator("#papers-sheets").set_input_files([str(s) for s in sheets])
                page.get_by_role("button", name="Read the papers").click()
                w.dialog(page).get_by_role("button", name="Read them").click()
                w.wait(lambda: any(j.get("kind") == "paper_intake" and j.get("state") in ("succeeded", "failed")
                                   and "ps9" in str(j).lower() for j in w.jobs()), "ps9 reading", 900)
                time.sleep(15)
                page.reload()
                w.settle(page)
                w.shot(page, "67-papers-ps9-parked")
                w.go(page, "#/parked?class=ps9-class", "68-parked-items")
            except Exception as e:  # noqa: BLE001
                w.log(f"ps9 papers: {e}")
        try:
            w.go(page, "#/package/examples?class=eng7-class&package=ENG7-READ-01", "69-mark-examples")
        except Exception as e:  # noqa: BLE001
            w.log(f"examples: {e}")
        try:
            w.go(page, "#/package/view?class=eng7-class&package=ENG7-READ-01", "70-test-rubrics")
            w.go(page, "#/class?class=eng7-class", "71-class-list")
        except Exception as e:  # noqa: BLE001
            w.log(f"misc: {e}")
        w.log("EXTRA DONE")


main()

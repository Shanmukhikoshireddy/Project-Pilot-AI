"""Chromium/browser workflow using real HTTP. The fixture path is for tests only.

Default: genuine Next.js, FastAPI and browser, with test fixtures for embeddings and storage.
PP_BROWSER_LIVE=1 uses the real backend with the pre-seeded demo database and model.
"""

import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request
from contextlib import ExitStack
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def wait_url(url, proc, timeout=55):
    until = time.monotonic() + timeout
    while time.monotonic() < until:
        if proc.poll() is not None:
            raise RuntimeError(f"Test server exited with code {proc.returncode}.")
        try:
            with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(
                url, timeout=2
            ) as response:
                if response.status == 200:
                    return
        except OSError:
            time.sleep(0.15)
    raise RuntimeError(f"Test server readiness timed out at {url}.")


def run_server(stack, args, cwd, env):
    logfile = stack.enter_context(tempfile.TemporaryFile(mode="w+b"))
    proc = subprocess.Popen(args, cwd=cwd, env=env, stdout=logfile, stderr=subprocess.STDOUT)

    def close():
        if proc.poll() is None:
            if os.name == "nt":
                subprocess.run(
                    ["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True, check=False
                )
                proc.wait(timeout=10)
                return
            proc.terminate()
            try:
                proc.wait(timeout=8)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()

    stack.callback(close)
    return proc, logfile


class BrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        stack = ExitStack()
        cls.addClassCleanup(stack.close)
        env = os.environ.copy()
        cls.live = env.get("PP_BROWSER_LIVE") == "1"
        backend_port = port()
        backend = f"http://127.0.0.1:{backend_port}"
        target = "projectpilot.api:app" if cls.live else "tests.browser_api:app"
        bp, blog = run_server(
            stack,
            [
                sys.executable,
                "-m",
                "uvicorn",
                target,
                "--host",
                "127.0.0.1",
                "--port",
                str(backend_port),
            ],
            ROOT / "backend",
            env,
        )
        try:
            wait_url(backend + "/api/workspace", bp)
        except Exception:
            blog.seek(0)
            print(blog.read().decode(errors="replace"))
            raise
        front_port = port()
        cls.url = f"http://127.0.0.1:{front_port}"
        node = shutil.which("node")
        if not node:
            raise RuntimeError("Node 24 is required.")
        cli = ROOT / "frontend/node_modules/next/dist/bin/next"
        if not cli.is_file():
            raise RuntimeError("Run npm ci in frontend before running the browser tests.")
        # Rewrites are compiled with this test's isolated FastAPI port.
        args = [node, str(cli), "dev", "--hostname", "127.0.0.1", "--port", str(front_port)]
        fp, flog = run_server(
            stack,
            args,
            ROOT / "frontend",
            env | {"BACKEND_ORIGIN": backend, "NEXT_TELEMETRY_DISABLED": "1"},
        )
        try:
            wait_url(cls.url, fp, 100)
        except Exception:
            flog.seek(0)
            print(flog.read().decode(errors="replace"))
            raise
        pw = stack.enter_context(sync_playwright())
        executable = env.get("CHROMIUM_PATH") or None
        cls.browser = pw.chromium.launch(headless=True, executable_path=executable)
        stack.callback(cls.browser.close)

    def setUp(self):
        self.context = self.browser.new_context(
            viewport={"width": 1360, "height": 900}, reduced_motion="reduce"
        )
        self.addCleanup(self.context.close)
        self.page = self.context.new_page()
        self.errors = []
        self.page.on("pageerror", lambda e: self.errors.append(str(e)))
        self.page.set_default_timeout(12000 if not self.live else 50000)
        self.page.goto(self.url)
        expect(self.page.get_by_role("button", name="Load sample story")).to_be_enabled()

    def tearDown(self):
        self.assertEqual(self.errors, [], "Unexpected browser JavaScript errors.")

    def load(self, key="reporting"):
        self.page.get_by_role("button", name="Load sample story").click()
        dialog = self.page.get_by_role("dialog")
        dialog.locator(f'[data-sample="{key}"]').click()
        expect(dialog).not_to_be_visible()

    def submit(self):
        self.page.get_by_role("button", name="Analyze and recommend").click()
        expect(self.page.get_by_role("heading", name="Recommended owners")).to_be_visible(
            timeout=60000 if self.live else 10000
        )

    def shortlist(self):
        return self.page.locator(".shortlist article[data-candidate]")

    def test_01_enter_story_and_view_source_evidence(self):
        self.page.get_by_label("Story title").fill("Investigate inconsistent monthly totals")
        self.page.get_by_label("Description", exact=True).fill(
            "The monthly dashboard shows a different sales total from the exported report for the same period. Investigate the discrepancy before the QA handoff."
        )
        self.page.get_by_label("Acceptance criteria").fill(
            "Identify where the figures diverge and verify that the dashboard and export totals agree for the same month."
        )
        self.page.get_by_label("Deadline").fill("2026-12-11")
        self.page.get_by_label("Est. hours").fill("6")
        self.submit()
        expect(self.page.get_by_role("heading", name="Story analysis")).to_be_visible()
        card = self.page.locator('.shortlist [data-candidate="dev-priya"]')
        expect(card).to_contain_text("2 h left")
        card.locator("summary").click()
        expect(card.locator("blockquote").filter(has_text="FIN-104")).to_be_visible()
        expect(card.locator(".daily-line")).to_contain_text("12-07")

    def test_02_domains_change_and_old_results_disappear(self):
        self.load()
        self.submit()
        self.load("accessibility")
        expect(self.page.get_by_role("heading", name="Story analysis")).to_have_count(0)
        self.submit()
        expect(self.page.locator('.shortlist [data-candidate="dev-leena"]')).to_be_visible()
        expect(self.page.locator('.shortlist [data-candidate="dev-priya"]')).to_have_count(0)

    def test_03_missing_effort_and_partial_shortlist(self):
        self.load()
        self.page.get_by_label("Est. hours").fill("")
        self.submit()
        expect(self.shortlist()).to_have_count(0)
        expect(
            self.page.locator("details.other")
            .filter(has=self.page.locator("summary").filter(has_text="Needs confirmation"))
            .first
        ).to_be_visible()
        self.page.get_by_label("Est. hours").fill("10")
        self.submit()
        expect(self.shortlist()).to_have_count(1)
        expect(self.shortlist()).to_contain_text("0 h left")

    def test_04_form_validation_focus_and_keyboard_dialog(self):
        self.page.get_by_role("button", name="Analyze and recommend").click()
        expect(self.page.get_by_label("Story title")).to_be_focused()
        expect(self.page.locator("#error-title")).to_contain_text("3–160")
        button = self.page.get_by_role("button", name="Matching guide")
        button.focus()
        self.page.keyboard.press("Enter")
        expect(self.page.get_by_role("dialog")).to_be_visible()
        self.page.keyboard.press("Escape")
        expect(button).to_be_focused()

    def test_05_api_failure_and_retry(self):
        self.load()
        self.page.route(
            "**/api/recommendations",
            lambda route: route.fulfill(status=503, json={"detail": "Index is warming up."}),
            times=1,
        )
        self.page.get_by_role("button", name="Analyze and recommend").click()
        expect(self.page.locator("#result-region").get_by_role("alert")).to_contain_text(
            "Index is warming up."
        )
        self.page.get_by_role("button", name="Retry analysis").click()
        expect(self.page.get_by_role("heading", name="Recommended owners")).to_be_visible(
            timeout=60000 if self.live else 10000
        )

    def test_06_late_result_cannot_replace_an_edited_story(self):
        self.load()
        held = []
        self.page.route("**/api/recommendations", lambda route: held.append(route), times=1)
        self.page.get_by_role("button", name="Analyze and recommend").click()
        expect(self.page.get_by_role("heading", name="Analyzing story")).to_be_visible()
        self.assertEqual(len(held), 1)
        self.page.get_by_label("Story title").fill("Entirely different work")
        expect(self.page.get_by_role("heading", name="Analyzing story")).to_have_count(0)
        held[0].fulfill(status=503, json={"detail": "Outdated response"})
        expect(self.page.locator("#result-region").get_by_role("alert")).to_have_count(0)
        self.load("release")
        self.submit()
        expect(self.page.locator('.shortlist [data-candidate="dev-jon"]')).to_be_visible()

    def test_07_mobile_blank_state_and_no_horizontal_scroll(self):
        self.page.set_viewport_size({"width": 375, "height": 760})
        self.load()
        self.page.get_by_label("Story title").fill("Ceramic glaze chemistry")
        self.page.get_by_label("Description", exact=True).fill(
            "Investigate glaze vitrification in a pottery kiln."
        )
        self.page.get_by_label("Acceptance criteria").fill(
            "Record the kiln temperature at vitrification."
        )
        self.submit()
        expect(self.shortlist()).to_have_count(0)
        expect(self.page.locator(".shortlist")).to_contain_text("threshold")
        self.assertTrue(self.page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"))

    def test_08_workspace_failure_can_be_retried(self):
        self.page.route("**/api/workspace", lambda r: r.fulfill(status=502, body="Unavailable"))
        self.page.reload()
        expect(self.page.locator("#result-region").get_by_role("alert")).to_contain_text(
            "Workspace unavailable"
        )
        self.page.unroute("**/api/workspace")
        self.page.get_by_role("button", name="Reload workspace").click()
        expect(self.page.get_by_role("button", name="Load sample story")).to_be_enabled()

    def test_09_desktop_and_mobile_layout_with_realistic_content(self):
        folder = os.environ.get("PP_SCREENSHOTS")
        if folder:
            dest = Path(folder)
            dest.mkdir(parents=True, exist_ok=True)
            self.page.screenshot(path=str(dest / "workspace.png"), full_page=True)
        self.load()
        self.submit()
        if folder:
            self.page.screenshot(path=str(dest / "assessment.png"), full_page=True)
        self.page.set_viewport_size({"width": 375, "height": 760})
        expect(self.page.get_by_role("heading", name="Recommended owners")).to_be_visible()
        self.assertTrue(self.page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"))


if __name__ == "__main__":
    unittest.main(verbosity=2)

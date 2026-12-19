# SPDX-License-Identifier: MIT
"""Exercise the renderer as a child process in an isolated npm project."""

import base64
import hashlib
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import unittest

from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[1]


class ActionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        area = tempfile.TemporaryDirectory()
        cls.addClassCleanup(area.cleanup)
        cls.project = Path(area.name)
        for name in ("package.json", "package-lock.json"):
            shutil.copyfile(ROOT / name, cls.project / name)
        subprocess.run([shutil.which("npm"), "ci", "--no-bin-links", "--ignore-scripts",
                        "--no-audit", "--no-fund"], cwd=cls.project, check=True, timeout=180)

    def setUp(self):
        area = tempfile.TemporaryDirectory()
        self.addCleanup(area.cleanup)
        self.work = Path(area.name) / "my project"
        self.work.mkdir()
        self.results = Path(area.name) / "results"
        self.summary = Path(area.name) / "summary"
        (self.work / "README.md").write_text("# Tide Atlas\n\nField guide\n", encoding="utf8")

    def call(self, script, ok, fields):
        env = dict(os.environ, GITHUB_WORKSPACE=str(self.work), GITHUB_OUTPUT=str(self.results),
                   GITHUB_SERVER_URL="https://github.com", GITHUB_STEP_SUMMARY=str(self.summary))
        env.update({"PDF_" + key: value for key, value in fields.items()})
        result = subprocess.run(["node", ROOT / script], cwd=self.project, env=env,
                                text=True, encoding="utf8", capture_output=True, timeout=110)
        self.assertEqual(result.returncode, 0 if ok else 1, result.stdout + result.stderr)
        return result.stdout + result.stderr

    def render(self, ok=True, **options):
        self.results.unlink(missing_ok=True)
        settings = dict(SOURCE="README.md", OUTPUT="document.pdf", PREVIEW="false",
                        PAPER="A4", THEME="field", STRICT_IMAGES="false", MAX_PAGES="100",
                        CSS="", IMAGES="", FONT="", EXPECTED="")
        log = self.call("render.mjs", ok, {**settings, **options})
        if not ok:
            self.assertFalse(self.results.exists(), log)
            return log
        head, body = self.results.read_text("utf8").split("files<<END_PDF_FILES\n")
        rows = body.splitlines()
        self.assertEqual(rows[-1], "END_PDF_FILES")
        d = dict(row.split("=", 1) for row in head.splitlines())
        d["files"] = rows[:-1]
        path = self.work / d["pdf"]
        self.assertEqual(d["sha256"], hashlib.sha256(path.read_bytes()).hexdigest())
        self.assertEqual(len(PdfReader(path).pages), int(d["pages"]))
        return d

    def test_default_and_multiple_pages(self):
        result = self.render()
        self.assertEqual(result["files"], ["document.pdf"])
        self.assertEqual(result["previews"], "")
        self.assertEqual(result["pages"], "1")
        self.assertIn("Tide Atlas", PdfReader(self.work / "document.pdf").pages[0].extract_text())
        (self.work / "guide.markdown").write_text("# One\n\n## Two\n", encoding="utf8")
        (self.work / "print.css").write_text("h2 {break-before: page}", encoding="utf8")
        options = dict(SOURCE="guide.markdown", OUTPUT="Book shelf/Atlas.pdf", PREVIEW="true",
                       THEME="ink", PAPER="Letter", CSS="print.css")
        self.assertIn("PAGE_LIMIT", self.render(False, MAX_PAGES="1", **options))
        self.assertFalse((self.work / "Book shelf").exists())
        result = self.render(**options)
        self.assertEqual(result["pages"], "2")
        self.assertEqual(result["previews"], "Book shelf/Atlas-pages")
        self.assertEqual(result["files"], [options["OUTPUT"], "Book shelf/Atlas-pages/page-0001.png",
                                           "Book shelf/Atlas-pages/page-0002.png"])
        for name in result["files"][1:]:
            image = (self.work / name).read_bytes()
            self.assertEqual(image[:8], b"\x89PNG\r\n\x1a\n")
            self.assertEqual(struct.unpack(">II", image[16:24]), (816, 1056))

    def test_missing_image_and_explicit_assets(self):
        folder = self.work / "docs"
        folder.mkdir()
        (folder / "dot.png").write_bytes(base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="))
        (folder / "guide.md").write_text("# Guide\n\n![Landmark](dot.png)", encoding="utf8")
        font = next((self.project / "node_modules/fullbleed").rglob("DMSerifDisplay-Regular.ttf"))
        shutil.copyfile(font, self.work / "book.ttf")
        opts = dict(SOURCE="docs/guide.md")
        self.assertEqual(self.render(**opts)["skipped-images"], "1")
        opts.update(OUTPUT="book.pdf", STRICT_IMAGES="true", THEME="studio")
        self.assertIn("print as labels", self.render(False, **opts))
        self.assertFalse((self.work / "book.pdf").exists())
        result = self.render(IMAGES="dot.png", FONT="book.ttf", **opts)
        self.assertEqual(result["skipped-images"], "0")
        self.assertIn("Guide", PdfReader(self.work / "book.pdf").pages[0].extract_text())
        (folder / "guide.htm").write_text('<p>Map</p><img src="assets/dot.png" alt="Mark">', encoding="utf8")
        self.render(SOURCE="docs/guide.htm", OUTPUT="map.pdf", IMAGES="dot.png", FONT="book.ttf")
        self.assertIn("Map", PdfReader(self.work / "map.pdf").pages[0].extract_text())

    def test_cli_and_action_print_the_same_markdown(self):
        shutil.copyfile(ROOT / "examples/notes.md", self.work / "README.md")
        cli = self.project / "node_modules/fullbleed/src/cli.cjs"
        subprocess.run(["node", cli, "markdown", "README.md", "-o", "local.pdf"],
                       cwd=self.work, capture_output=True, check=True, timeout=110)
        result = self.render(PREVIEW="true")
        self.assertEqual((self.work / "local.pdf").read_bytes(), (self.work / result["pdf"]).read_bytes())

    def test_existing_outputs_stay_intact(self):
        existing = self.work / "document.pdf"
        existing.write_bytes(b"reviewed")
        self.assertIn("overwrite", self.render(False, PREVIEW="true"))
        self.assertEqual(existing.read_bytes(), b"reviewed")
        self.assertFalse((self.work / "document-pages").exists())
        pages = self.work / "book-pages"
        pages.mkdir()
        (pages / "private").write_bytes(b"unrelated")
        self.assertIn("already exists", self.render(False, OUTPUT="book.pdf", PREVIEW="true"))
        self.assertFalse((self.work / "book.pdf").exists())
        self.assertEqual(list(pages.iterdir()), [pages / "private"])

    def test_invalid_inputs(self):
        (self.work / "invalid.md").write_bytes(b"\xff")
        for key, value in [
            ("OUTPUT", "a.pdf\nanother.pdf"), ("SOURCE", "../outside.md"), ("SOURCE", "invalid.md"),
            ("OUTPUT", ".hidden/a.pdf"), ("OUTPUT", "docs/*/a.pdf"), ("OUTPUT", "NUL.pdf"),
            ("CSS", "/style.css"), ("IMAGES", "../secret.png"), ("FONT", "C:/font.ttf"),
            ("EXPECTED", "123"), ("MAX_PAGES", "0"), ("MAX_PAGES", "1001"),
            ("PAPER", "B3"), ("THEME", "unknown"), ("PREVIEW", "1"), ("STRICT_IMAGES", "yes"),
        ]:
            with self.subTest(key=key, value=value):
                log = self.render(False, **{key: value})
                self.assertNotIn("another.pdf", log)
        self.assertFalse((self.work / "document.pdf").exists())

    @unittest.skipIf(os.name == "nt", "Symlink creation can require Windows privileges")
    def test_symlinks(self):
        (self.work / "link.md").symlink_to(self.work / "README.md")
        (self.work / "alias").symlink_to(self.work.parent, target_is_directory=True)
        self.assertIn("regular file", self.render(False, SOURCE="link.md"))
        self.assertIn("symlink", self.render(False, OUTPUT="alias/book.pdf"))
        self.assertFalse((self.work.parent / "book.pdf").exists())

    def test_review_after_upload(self):
        before = self.render()
        (self.work / "README.md").write_text("# Revision\n", encoding="utf8")
        after = self.render(OUTPUT="revision.pdf", EXPECTED=before["sha256"])
        self.assertNotEqual(before["sha256"], after["sha256"])
        url = "https://github.com/example/demo/actions/runs/1/artifacts/123"
        inputs = dict(SHA=after["sha256"], PAGES="1", SKIPPED="0", DOWNLOAD=url)
        self.call("report.mjs", False, dict(inputs, EXPECTED=before["sha256"]))
        result = self.summary.read_text("utf8")
        for value in ("PDF changed", url, before["sha256"], after["sha256"]):
            self.assertIn(value, result)
        self.assertTrue((self.work / "revision.pdf").exists())
        self.call("report.mjs", True, dict(inputs, EXPECTED=after["sha256"].upper()))
        self.assertIn("PDF matches", self.summary.read_text("utf8"))


if __name__ == "__main__":
    unittest.main(verbosity=2)

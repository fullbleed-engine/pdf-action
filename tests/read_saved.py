# SPDX-License-Identifier: MIT
"""Read the actual saved documents with a separate PDF reader on hosted runners."""

from hashlib import sha256
import json
import os
from pathlib import Path
from pypdf import PdfReader


def check(name, dest, preview, upload):
    result = json.loads(os.environ[name])
    path = Path(dest)
    assert result["pdf"] == dest
    assert sha256(path.read_bytes()).hexdigest() == result["sha256"]
    assert result["pages"] == "1"
    assert result["skipped-images"] == "0"
    assert result.get("previews", "") == preview
    if preview:
        image = Path(preview) / "page-0001.png"
        assert image.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
    if upload:
        expected = "{GITHUB_SERVER_URL}/{GITHUB_REPOSITORY}/actions/runs/{GITHUB_RUN_ID}/artifacts/"
        assert result["artifact-url"].startswith(expected.format_map(os.environ))
    else:
        assert not result.get("artifact-url")
    pdf = PdfReader(path)
    assert len(pdf.pages) == 1
    page = pdf.pages[0]
    assert (round(page.mediabox.width), round(page.mediabox.height)) == (595, 842)
    return page.extract_text()


assert not Path("node_modules").exists()
guide = check("GUIDE", "printed notes/Guide.pdf", "printed notes/Guide-pages", True)
assert all(word in guide for word in ("Field notes", "Beacon Hill", "1 / 1"))
invoice = check("INVOICE", "invoice.pdf", "", False)
assert "NS-1042" in invoice and "1,870.00" in invoice
assert not Path("invoice-pages").exists()
if os.environ["RUNNER_OS"] == "Linux":
    assert os.environ["CHANGED_OUTCOME"] == "failure"
    assert check("CHANGED", "revised/Invoice.pdf", "revised/Invoice-pages", True) == invoice
    assert Path("revised/Invoice.pdf").read_bytes() == Path("invoice.pdf").read_bytes()
print("Saved file hashes, page sizes, text and step outputs verified.")

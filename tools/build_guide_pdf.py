#!/usr/bin/env python3
# Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
# Licensed under the PolyForm Noncommercial License 1.0.0. No warranty.
"""Make docs/lokwalls-guide.pdf from README.md and HOW_EPOXYLOK_WORKS.md (for each release).
Needs the `markdown` package and Google Chrome or Chromium. Usage: python3 tools/build_guide_pdf.py"""
import os
import shutil
import subprocess
import sys
import tempfile

import markdown

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CSS = """
body { font-family: 'DejaVu Sans', Arial, sans-serif; font-size: 10.5pt; line-height: 1.45; color: #1b1d1f; margin: 0 18mm; }
h1 { font-size: 22pt; margin-top: 0; } h2 { font-size: 15pt; border-bottom: 2px solid #0b6e6e; padding-bottom: 3px; margin-top: 22px; }
h3 { font-size: 12pt; } img { max-width: 100%; max-height: 120mm; display: block; margin: 8px auto; }
table { border-collapse: collapse; width: 100%; font-size: 9pt; margin: 8px 0; } td, th { border: 1px solid #c9c6bf; padding: 4px 6px; vertical-align: top; }
th { background: #eef4f3; } code { background: #f1efea; padding: 0 3px; font-size: 9pt; } pre { background: #f1efea; padding: 8px; white-space: pre-wrap; font-size: 8.5pt; }
blockquote { border-left: 4px solid #e0a23a; margin: 8px 0; padding: 2px 12px; background: #fbf6ea; }
.page { page-break-before: always; }
"""


def main():
    parts = []
    for i, name in enumerate(("README.md", "HOW_EPOXYLOK_WORKS.md")):
        with open(os.path.join(ROOT, name), encoding="utf-8") as fh:
            text = fh.read()
        html = markdown.markdown(text, extensions=["tables", "fenced_code"])
        parts.append(('<div class="page">%s</div>' if i else "%s") % html)
    page = ('<!DOCTYPE html><html><head><meta charset="utf-8"><title>LoK Walls guide</title><style>%s</style>'
            '</head><body>%s</body></html>' % (CSS, "\n".join(parts)))
    work = tempfile.mkdtemp()
    try:
        src = os.path.join(ROOT, "guide.tmp.html")        # beside the README so its picture links work
        with open(src, "w", encoding="utf-8") as fh:
            fh.write(page)
        out = os.path.join(ROOT, "docs", "lokwalls-guide.pdf")
        chrome = shutil.which("google-chrome") or shutil.which("chromium") or shutil.which("chromium-browser")
        if not chrome:
            sys.exit("Needs Google Chrome or Chromium.")
        subprocess.run([chrome, "--headless", "--no-sandbox", "--disable-gpu", "--user-data-dir=" + work,
                        "--no-pdf-header-footer", "--print-to-pdf=" + out, "file://" + src],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=180)
        print(out, os.path.getsize(out) // 1024, "KB")
    finally:
        if os.path.exists(os.path.join(ROOT, "guide.tmp.html")):
            os.remove(os.path.join(ROOT, "guide.tmp.html"))
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()

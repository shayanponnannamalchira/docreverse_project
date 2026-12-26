"""Print docs/report/report.html to docs/Project_Report.pdf with Chrome or Edge.

The page uses the Sitka and Bahnschrift fonts that come with Windows; elsewhere it falls back to similar ones.
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "docs" / "report"
CANDIDATES = ["chrome", "google-chrome", "chromium", "msedge",
              r"C:\Program Files\Google\Chrome\Application\chrome.exe",
              r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"]


def main() -> int:
    browser = next((found for c in CANDIDATES if (found := shutil.which(c) or (c if os.path.isfile(c) else None))), None)
    if not browser:
        print("Chrome or Edge is needed to print the report.", file=sys.stderr)
        return 2
    tests = unittest.defaultTestLoader.discover(str(ROOT / "tests"), top_level_dir=str(ROOT)).countTestCases()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        page = Path(tmp) / "report.html"
        page.write_text((SOURCE / "report.html").read_text(encoding="utf-8").replace("@TESTS@", str(tests)), encoding="utf-8")
        for image in SOURCE.glob("*.png"):
            shutil.copy(image, tmp)
        run = [browser, "--headless=new", f"--user-data-dir={tmp}/profile", "--virtual-time-budget=4000", "--no-pdf-header-footer"]
        dom = subprocess.run([*run, "--dump-dom", page.as_uri()], capture_output=True, text=True, encoding="utf-8", timeout=60).stdout
        check = re.search(r'data-check="([^"]*)"', dom)
        if not check or check.group(1) != "ok":
            print(f"Layout problem: {check.group(1) if check else 'the page did not render'}", file=sys.stderr)
            return 1
        subprocess.run([*run, f"--print-to-pdf={ROOT / 'docs' / 'Project_Report.pdf'}", page.as_uri()], capture_output=True, timeout=60, check=True)
    print(f"Wrote docs/Project_Report.pdf ({tests} tests)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

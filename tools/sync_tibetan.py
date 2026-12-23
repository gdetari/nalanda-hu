"""Embed the two editable Hungarian references in the standalone HTML. Requires markdown-it-py[plugins] CLI."""
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "tibeti-atiras.html"
html = TOOL.read_text(encoding="utf8")

entries = {}
for n, row in enumerate((ROOT / "TIBETI-EGYBEIRAS.md").read_text(encoding="utf8").splitlines(), 1):
    if not row.startswith("|") or row.startswith(("| Wylie", "|---")):
        continue
    wylie, reading, note = (part.strip() for part in row.strip("|").split("|"))
    wylie = wylie.replace("’", "'")
    if wylie in entries:
        raise ValueError(f"Repeated entry on line {n}: {wylie}")
    if not re.fullmatch("[-a-záéíóöőúüű ]+", reading) or not note:
        raise ValueError(f"Invalid entry on line {n}")
    entries[wylie] = json.dumps([wylie, reading, note], ensure_ascii=False).replace("<", r"\u003c")
if not entries:
    raise ValueError("Missing dictionary")

guide = subprocess.check_output(["markdown-it", "--enable-tables", str(ROOT / "TIBETI-ATIRAS.md")], text=True)
if "<table>" not in guide:
    raise RuntimeError("Enable Markdown tables")
guide = guide[guide.index("<h2>"):].replace('href="TIBETI-EGYBEIRAS.md"', 'href="#szotar"')

result = html
for left, right, value in (
    ("<!--guide:start-->", "<!--guide:end-->", guide),
    ("/*dictionary:start*/", "/*dictionary:end*/", "[\n " + ",\n ".join(entries.values()) + "\n]"),
):
    if result.count(left) != 1 or result.count(right) != 1:
        raise ValueError("Missing or duplicated template markers")
    result = result.split(left)[0] + left + value + right + result.split(right)[1]

if "--check" in sys.argv:
    if html != result:
        raise SystemExit("The embedded references are out of date")
elif html != result:
    TOOL.write_text(result, encoding="utf8")
print(f"{len(entries)} fixed entries")

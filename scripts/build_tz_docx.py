"""Convert docs/tz-sms-v2.md (limited Markdown subset) to .docx for sign-off.

Run from repo root: backend/.venv/Scripts/python scripts/build_tz_docx.py
"""

import re
import sys
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt

BOLD_RE = re.compile(r"\*\*(.+?)\*\*")


def add_runs(paragraph, text: str) -> None:
    pos = 0
    for match in BOLD_RE.finditer(text):
        if match.start() > pos:
            paragraph.add_run(text[pos : match.start()])
        paragraph.add_run(match.group(1)).bold = True
        pos = match.end()
    if pos < len(text):
        paragraph.add_run(text[pos:])


def is_table_line(line: str) -> bool:
    return line.startswith("|") and line.endswith("|")


def parse_table_row(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip("|").split("|")]


def build(md_path: Path, out_path: Path) -> None:
    lines = md_path.read_text(encoding="utf-8").splitlines()
    document = Document()
    style = document.styles["Normal"]
    style.font.name = "Times New Roman"
    style.font.size = Pt(11)

    i = 0
    while i < len(lines):
        line = lines[i].rstrip()
        if not line.strip() or line.strip() == "---":
            i += 1
            continue
        if line.startswith("### "):
            document.add_heading(line[4:], level=3)
        elif line.startswith("## "):
            document.add_heading(line[3:], level=2)
        elif line.startswith("# "):
            heading = document.add_heading(line[2:], level=1)
            heading.alignment = WD_ALIGN_PARAGRAPH.CENTER
        elif is_table_line(line):
            rows = []
            while i < len(lines) and is_table_line(lines[i].rstrip()):
                cells = parse_table_row(lines[i].rstrip())
                if not all(re.fullmatch(r":?-{3,}:?", c) for c in cells):
                    rows.append(cells)
                i += 1
            i -= 1
            columns = max(len(r) for r in rows)
            table = document.add_table(rows=len(rows), cols=columns)
            table.style = "Table Grid"
            for r, row in enumerate(rows):
                for c, cell_text in enumerate(row):
                    cell_paragraph = table.cell(r, c).paragraphs[0]
                    add_runs(cell_paragraph, cell_text)
                    if r == 0:
                        for run in cell_paragraph.runs:
                            run.bold = True
        elif line.startswith("> "):
            paragraph = document.add_paragraph(style="Intense Quote")
            add_runs(paragraph, line[2:])
        elif re.match(r"^\d+\. ", line):
            paragraph = document.add_paragraph(style="List Number")
            add_runs(paragraph, re.sub(r"^\d+\. ", "", line))
        elif line.startswith("- "):
            paragraph = document.add_paragraph(style="List Bullet")
            add_runs(paragraph, line[2:])
        else:
            paragraph = document.add_paragraph()
            add_runs(paragraph, line)
        i += 1

    document.save(out_path)
    print(f"written: {out_path}")


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    build(root / "docs" / "tz-sms-v2.md", root / "docs" / "tz-sms-v2.docx")
    sys.exit(0)

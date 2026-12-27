"""Find and display numbered formulas, figures and tables from the original PDF."""

from __future__ import annotations

import base64
import re
from pathlib import Path
from typing import Iterator
from xml.etree import ElementTree as ET

_NUMBER = re.compile(r"\((\d+[a-z]?(?:\.\d+)*)\)$", re.I)
CAPTION = re.compile(r"^(?:Fig(?:ure)?\.?\s+[A-Z]?\d+[.:]|Table\s+[A-Z]?\d+[.:\s])", re.I)


def reader():
    try:
        import pymupdf
    except ImportError as exc:
        raise ValueError(
            "PDF manuscripts require PyMuPDF. Run pl.py install-packages --pdf."
        ) from exc
    return pymupdf


def _picture(page, box, title, kind):
    return dict(page=page.number + 1, box=box, text=title, style="", visual=kind, clip=list(box))


def _region(group):
    boxes = [b["box"] for b in group]
    return (
        min(r[0] for r in boxes),
        min(r[1] for r in boxes),
        max(r[2] for r in boxes),
        max(r[3] for r in boxes),
    )


def _equation(block):
    for text, box in block["lines"]:
        match = _NUMBER.fullmatch(text)
        if match and box[0] > block["width"] * 0.65:
            return match[1], (box[1] + box[3]) / 2
    return None


def _prose(block):
    """Do not turn an adjacent sentence or heading into part of the formula."""
    return re.search(r"\b[A-Za-z]{3,}\s+[A-Za-z]{3,}\b", block["text"])


def _math_piece(block, top, bottom):
    y, y1 = block["box"][1::2]
    return y1 > top and y < bottom and len(block["text"]) < 80 and not _prose(block)


def _nearby(blocks, b, center, labels):
    group = [b]
    for other in blocks:
        top, bottom = other["box"][1::2]
        if other is b or _equation(other) or len(other["text"]) > 160 or _prose(other):
            continue
        distance = max(top - center, center - bottom, 0)
        if distance <= b["size"] * 1.6 and all(
            distance <= max(top - y, y - bottom, 0) for _, (_, y) in labels
        ):
            group.append(other)
    return group


def _equations(page, blocks):
    """Group pieces of a display at the same height as its right-hand number."""
    labels = [(b, mark) for b in blocks if (mark := _equation(b))]
    for b, (number, center) in labels:
        group = _nearby(blocks, b, center, labels)
        left, top, right, bottom = _region(group)
        # A display may span multiple baselines, including limits above and below a fraction.
        for part in blocks:
            if part not in group and not _equation(part) and _math_piece(part, top, bottom):
                group.append(part)
        left, top, right, bottom = _region(group)
        for member in group:
            if member in blocks:
                blocks.remove(member)
        box = (left - 5, top - 5, right + 4, bottom + 5)
        yield _picture(page, box, "Equation " + number, "equation")


def _key(b):
    return b["page"], b["box"][1], b["box"][0]


def _tables(page, blocks):
    for b in list(blocks):
        if b not in blocks or not b["text"].startswith("Table ") or not CAPTION.match(b["text"]):
            continue
        group = [b]
        for other in blocks[blocks.index(b) + 1 :]:
            if (
                other["size"] > b["size"] + 0.4
                or other["box"][1] - group[-1]["box"][3] > 3 * b["size"]
            ):
                break
            group.append(other)
        if len(group) < 3:
            continue
        for member in group:
            blocks.remove(member)
        x, y, x1, y1 = _region(group)
        yield _picture(page, (x - 5, y - 5, x1 + 5, y1 + 5), b["text"], "table")


def page_rows(page, blocks):
    rows = list(_tables(page, blocks))
    rows.extend(_equations(page, blocks))
    for im in page.get_image_info():
        x, y, x1, y1 = im["bbox"]
        if x1 - x > page.rect.width * 0.25 and y1 - y > page.rect.height * 0.05:
            rows.append(
                _picture(page, im["bbox"], f"Illustration on page {page.number+1}", "image")
            )
    # Preserve author order for prose and columns. Insert each display before the next line.
    for row in sorted(rows, key=_key):
        index = next((i for i, b in enumerate(blocks) if b["box"][1] > row["box"][1]), len(blocks))
        blocks.insert(index, row)
    return blocks


def pictures(path: Path, paragraphs: list[dict]) -> Iterator[tuple[str, bytes]]:
    """The PNG of each formula, figure and table, with the id of its paragraph."""
    pdf = reader()
    with pdf.open(str(path)) as doc:
        for p in paragraphs:
            if "clip" not in p:
                continue
            page = doc[p["page"] - 1]
            rect = pdf.Rect(p["clip"]) & page.rect
            if rect.is_empty or rect.width * rect.height > 4_000_000:
                raise ValueError("Invalid PDF image dimensions")
            pix = page.get_pixmap(matrix=pdf.Matrix(2, 2), clip=rect, annots=False)
            yield p["id"], pix.tobytes("png")


def images(path: Path, paragraphs: list[dict]) -> dict[str, str]:
    return {
        para_id: "data:image/png;base64," + base64.b64encode(png).decode("ascii")
        for para_id, png in pictures(path, paragraphs)
    }


def append_node(article, para, images):
    if para.get("sidebar"):
        side = article.find("details")
        if side is None:
            side = ET.SubElement(article, "details")
            ET.SubElement(side, "summary").text = "Publisher notes and author information"
        ET.SubElement(side, "div").text = para["text"]
        return
    tag = "h" + str(para["level"]) if para["kind"] == "heading" else "p"
    node = ET.SubElement(article, tag, {"data-para": para["id"], "data-page": str(para["page"])})
    if "end_page" in para:
        node.set("data-end-page", str(para["end_page"]))
    if "visual" in para:
        node.set("data-visual", para["visual"])
        ET.SubElement(node, "img", src=images[para["id"]], alt=para["text"])
    else:
        node.text = para["text"]

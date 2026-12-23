"""Read selectable PDF manuscripts with page locations and original display mathematics."""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

from pl_pdf_display import CAPTION, page_rows, reader

_BIB = re.compile(r"^(?:\[\d+\]|\d{1,3}[.)]\s|.{1,220}?\((?:19|20)\d\d[a-z]?\)\.)")
_SUPER = str.maketrans("0123456789−+-", "⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺⁻")


def _line(line):
    text = ""
    for span in line["spans"]:
        token = span["text"]
        if span["flags"] & 1 and re.fullmatch("[−+0-9-]+", token):
            token = token.translate(_SUPER)
        text += token
    return " ".join(text.split())


def _join(a, b):
    if a.endswith("-") and b[:1].islower():
        return a[:-1] + b
    if a.endswith(("‐", "-", "/")) or b.startswith(("+)", "+,", "+ ")):
        return a + b
    return (a + " " + b).strip()


def _blocks(page):
    pdf = reader()
    for group in page.get_text("dict", flags=pdf.TEXTFLAGS_TEXT)["blocks"]:
        lines = []
        for line in group["lines"]:
            text = _line(line)
            if text:
                lines.append((text, line["bbox"]))
        if not lines:
            continue
        span = group["lines"][0]["spans"][0]
        text = ""
        for part, _ in lines:
            text = _join(text, part)
        text = re.sub(
            r"(×\s*10|\bcm|\bm/s|\bmW/m|\bs)(−\d+)\b",
            lambda m: m[1] + m[2].translate(_SUPER),
            text,
        )
        yield dict(
            text=text,
            lines=lines,
            box=group["bbox"],
            page=page.number + 1,
            size=span["size"],
            bold=bool(span["flags"] & 16),
            width=page.rect.width,
            height=page.rect.height,
        )


def _margin(b):
    x, y, right, bottom = b["box"]
    if (
        bottom < b["height"] * 0.11
        or y > b["height"] * 0.9
        or right < b["width"] * 0.06
        or x > b["width"] * 0.94
    ):
        return re.sub(r"\d+", "#", b["text"])
    return ""


def _body(pages):
    counts = Counter(key for blocks in pages for key in {_margin(b) for b in blocks} if key)
    for blocks in pages:
        yield [
            b for b in blocks if counts[_margin(b)] < 2 and not (_margin(b) and b["text"].isdigit())
        ]


def _reference_text(lines):
    text = ""
    for line in lines:
        text = _join(text, line)
    text = re.sub(r"https?://\s*doi\.\s*org/\s*", "https://doi.org/", text, flags=re.I)
    head, sep, doi = text.partition("https://doi.org/")
    if sep:
        return head + sep + doi.replace(" ", "").replace("‐", "-")
    return text


def _references(blocks):
    """A reference can wrap into the next PDF block or continue on the following page."""
    current = []
    entry = {}
    for b in blocks:
        if "lines" not in b:
            raise ValueError(f"Unexpected display in the bibliography on page {b['page']}")
        for text, box in b["lines"]:
            if current and (
                _BIB.match(text)
                or box[0] <= entry["left"] + 1
                and re.match(r"^[^\s,]+,\s*[A-Z]\.", text)
            ):
                yield dict(entry, text=_reference_text(current))
                current = []
            if not current:
                entry = dict(page=b["page"], left=box[0], style="BibItem")
            current.append(text)
    if current:
        yield dict(entry, text=_reference_text(current))


def _heading(b, title, outline):
    text = b["text"]
    if b["page"] == 1 and text == title:
        return "Title"
    if text in outline:
        return "Heading" + str(min(6, outline[text]))
    if (
        b["bold"]
        and len(text) < 110
        and not text.endswith((".", ",", ":"))
        and not CAPTION.match(text)
    ):
        return "Heading2"
    return ""


def _combine(blocks):
    """Join continuations around page breaks and floating figures before splitting sentences."""
    pending = None
    floats = []
    for b in blocks:
        if b.get("visual") in {"image", "table"} or CAPTION.match(b["text"]) or b.get("sidebar"):
            floats.append(b)
            continue
        if pending:
            if _continuation(pending, b):
                if pending.get("end_page", pending["page"]) != b["page"]:
                    pending.setdefault("breaks", []).append((len(pending["text"]), b["page"]))
                pending["text"] = _join(pending["text"], b["text"])
                pending["end_page"] = b["page"]
                continue
            yield pending
        yield from floats
        floats = []
        pending = b
    if pending:
        yield pending
    yield from floats


def _continuation(a, b):
    if a["style"] or b["style"] or "visual" in a or "visual" in b:
        return False
    if a["text"].endswith((".", "?", "!", ":")):
        return False
    if b["page"] != a.get("end_page", a["page"]):
        return True
    return bool(b["text"][:1].islower() or b["text"].startswith("+"))


def _sentences(row):
    if row.get("visual") or row["style"]:
        yield row
        return
    text = row["text"]
    start = 0
    for cut in re.finditer(r"(?<=[.!?])\s+(?=[A-ZΑ-Ω]|\d+[.] [A-Z])", text):
        if re.search(
            r"(?:\b(?:St|Dr|Fig|Eq|Prof|Figure \d+)|(?:^|[.!?] )\d+)\.$", text[: cut.start()]
        ):
            continue
        if re.search(r"\b[A-Z]\.$", text[: cut.start()]) and not re.match(
            r"(?:Here|The|This|These|In|Generally|Comparisons|We)\b", text[cut.end() :]
        ):
            continue
        yield _part(row, start, cut.start())
        start = cut.end()
    yield _part(row, start, len(text))


def _part(row, start, end):
    part = dict(row, text=row["text"][start:end])
    part.pop("end_page", None)
    for offset, page in row.get("breaks", []):
        if start >= offset:
            part["page"] = page
        elif end > offset:
            part["end_page"] = page
    return part


def _split(blocks, ref_head, after_ref):
    starts = [
        i for i, b in enumerate(blocks) if ref_head.fullmatch(b["text"]) and not b.get("visual")
    ]
    if not starts:
        return blocks, [], []
    start = starts[-1]
    for index in starts[:-1]:
        blocks[index]["style"] = ""
    if blocks[start]["text"].casefold() == "reference" and not any(
        _BIB.match(b["text"]) for b in blocks[start + 1 : start + 4]
    ):
        blocks[start]["style"] = ""
        return blocks, [], []
    blocks[start]["style"] = "Heading1"
    end = next(
        (
            i
            for i in range(start + 1, len(blocks))
            if blocks[i]["style"].startswith("Heading") and after_ref.match(blocks[i]["text"])
        ),
        len(blocks),
    )
    if end < len(blocks):
        blocks[end]["style"] = "Heading1"
    return blocks[: start + 1], blocks[start + 1 : end], blocks[end:]


def _ordered(doc, pages):
    outline = {text: level for level, text, _ in doc.get_toc()}
    title = doc.metadata.get("title")
    for page, blocks in zip(doc, _body(pages)):
        main = []
        side = []
        margin = [
            b for b in blocks if b["box"][2] < 0.3 * b["width"] and b["box"][0] < 0.17 * b["width"]
        ]
        has_column = (len(margin) >= 2 or any(len(b["text"]) > 150 for b in margin)) and any(
            b["box"][0] >= 0.25 * b["width"] and len(b["text"]) > 200 for b in blocks
        )
        for b in blocks:
            b["style"] = _heading(b, title, outline)
            # A narrow margin column can overlap the title or the start of the references.
            if has_column and b in margin and b["style"] != "Title":
                b["sidebar"] = True
                b["style"] = "Contents"
                side.append(b)
            else:
                main.append(b)
        ordered = page_rows(page, main)
        if ordered and ordered[0]["style"] == "Title":
            yield ordered.pop(0)
        yield from side
        yield from ordered


def parse(path: Path, ref_head, after_ref) -> list[dict]:
    pdf = reader()
    with pdf.open(str(path)) as doc:
        pages = [list(_blocks(page)) for page in doc]
        if not pages or not all(pages):
            raise ValueError("A page has no selectable text. Supply a searchable PDF.")
        body, refs, post = _split(list(_ordered(doc, pages)), ref_head, after_ref)
        result = [s for b in _combine(body) for s in _sentences(b)]
        result.extend(_references(refs))
        result.extend(post)
        return result

"""Produce a local reading copy and an ordered inventory of manuscript passages."""

from __future__ import annotations

import base64
import hashlib
import re
import subprocess
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit
from xml.etree import ElementTree as ET

import pl_ingest
import pl_pdf_display
from pl_equations import show_number, split_display, stack_equations
from pl_xml import parse_xml


def digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _convert(content: bytes, fmt: str) -> bytes:
    try:
        html = subprocess.check_output(
            [
                "pandoc",
                "--sandbox",
                "--fail-if-warnings",
                "--mathml",
                "--wrap=none",
                "--from",
                fmt,
                "--to",
                "html5",
            ],
            input=content,
        )
    except FileNotFoundError as exc:
        raise ValueError("Install Pandoc 3.8 to read Markdown and LaTeX.") from exc
    return html


def _article(content: bytes, fmt: str) -> ET.Element:
    html = _convert(content, fmt)
    html = html.replace(b' xmlns="http://www.w3.org/1998/Math/MathML"', b"")
    root = parse_xml(b"<article>" + html + b"</article>")
    for math in root.findall('.//math[@display="block"]'):
        stack_equations(math)
        show_number(math)
    return root


def _pandoc(path: Path, base: str) -> ET.Element:
    fmt = "latex-raw_tex" if path.suffix.lower() == ".tex" else "gfm-raw_html"
    root = _article(path.read_bytes(), fmt)
    for node in root.iter():
        _secure(node, path.parent, base)
    return root


def display_equations(expressions: list[str]) -> str:
    """Render display formulas for the paragraph-based citation view, offline."""
    content = "\n\n".join(expressions).encode()
    root = _article(content, "gfm-raw_html")
    equations = list(root.iter("math"))
    if len(equations) != len(expressions):
        raise ValueError("Could not typeset every display equation")
    for equation in equations:
        equation.tail = None
        for node in equation.iter():
            if node.tag == "img":
                raise ValueError("Unexpected image in equation")
            _secure(node, Path(), "")
    return "".join(ET.tostring(e, encoding="unicode", method="html") for e in equations)


def _image(parent: Path, src: str) -> str:
    target = (parent / src).resolve()
    if Path(src).is_absolute() or not target.is_relative_to(parent.resolve()):
        raise ValueError("Figures must be inside the manuscript directory")
    types = {".jpg": "jpeg", ".jpeg": "jpeg", ".png": "png", ".gif": "gif", ".webp": "webp"}
    if target.suffix.lower() not in types:
        raise ValueError("Use a local PNG, JPEG, GIF or WebP figure")
    content = base64.b64encode(target.read_bytes()).decode("ascii")
    return f"data:image/{types[target.suffix.lower()]};base64,{content}"


def _relative_link(base: str, href: str) -> str:
    """Resolve a file link only within the explicitly selected repository revision."""
    if not re.fullmatch(
        r"https://github\.com/[\w-]+/[\w.-]+/blob/(?:[a-f0-9]{40}|[a-f0-9]{64})/[^?#]+",
        base,
    ):
        raise ValueError("Use a GitHub file URL with a full commit for the link base")
    pin = "/".join(base.split("/")[:7]) + "/"
    result = urljoin(base, href)
    path = unquote(urlsplit(result).path)
    if (
        not result.startswith(pin)
        or "\\" in path
        or any(part in {".", ".."} for part in path.split("/"))
        or not path.isprintable()
    ):
        raise ValueError("Manuscript link leaves the pinned revision")
    return result


def _secure(node: ET.Element, parent: Path, base: str) -> None:
    # Raw markup is disabled at the reader. Restrict active output even for TeX links.
    if node.tag in {
        "script",
        "style",
        "iframe",
        "embed",
        "object",
        "base",
        "form",
        "svg",
        "link",
        "meta",
    }:
        raise ValueError(f"Unsafe document element {node.tag}")
    if node.tag == "img":
        node.set("src", _image(parent, node.attrib["src"]))
    for key, value in list(node.attrib.items()):
        if key.startswith("on") or key in {"srcset", "srcdoc", "action", "formaction"}:
            raise ValueError("Unsafe manuscript attribute")
        if key == "style":
            del node.attrib[key]
        if key.endswith("href") and not value.startswith(("#", "https://", "http://")):
            if base and node.tag == "a" and not urlsplit(value).scheme:
                node.set(key, _relative_link(base, value))
            else:
                del node.attrib[key]


def _plain(path: Path, paragraphs: list[dict] | None = None) -> ET.Element:
    article = ET.Element("article")
    paras = pl_ingest.ingest(path)["paragraphs"] if paragraphs is None else paragraphs
    if path.suffix.lower() == ".pdf":
        images = pl_pdf_display.images(path, paras)
        for para in paras:
            pl_pdf_display.append_node(article, para, images)
        return article
    for para in paras:
        tag = "h2" if para["kind"] == "heading" else "p"
        node = ET.SubElement(article, tag)
        node.text = para["text"]
        if path.suffix.lower() == ".docx":
            node.set("data-word-para", para["id"])
    return article


def passage_hash(kind: str, text: str, image_hash: str = "") -> str:
    """A revised PDF equation can keep the same number while the formula changes."""
    return digest(kind + "\n" + text + ("\n" + image_hash if image_hash else ""))


def label(node: ET.Element) -> str:
    if node.tag == "tr":
        return " | ".join(label(cell) for cell in node)
    if node.tag == "img":
        return node.get("alt", "")
    if node.tag == "math":
        return node.findtext(".//annotation") or "".join(node.itertext())
    text = node.text or ""
    for child in node:
        text += label(child) + (child.tail or "")
    return text.strip() if node.tag in {"p", "td", "th", "caption", "figcaption"} else text


def _parts(node: ET.Element):
    if node.tag == "p" and node.find('math[@display="block"]') is not None:
        yield from split_display(node)
        return
    if node.tag != "p" or len(node) or not node.text or node.get("data-para"):
        yield node
        return
    pieces = re.split(r"(?<=[.!?])(?=\s+[A-Z\u0391-\u03a9\u2133])", node.text)
    node.text = None
    offset = 0
    for piece in pieces:
        part = ET.SubElement(node, "span")
        part.text = piece
        if "data-word-para" in node.attrib:
            part.set("data-word-para", node.attrib["data-word-para"])
            part.set("data-word-offset", str(offset + len(piece) - len(piece.lstrip())))
        offset += len(piece)
        yield part


def _pdf_details(node: ET.Element) -> dict:
    if "data-page" not in node.attrib:
        return {}
    details: dict = {"page": int(node.attrib["data-page"]), "para": node.attrib["data-para"]}
    if node.get("data-end-page"):
        details["end_page"] = int(node.attrib["data-end-page"])
    img = node.find("img")
    if img is not None:
        details["image_hash"] = digest(img.attrib["src"])
    return details


@dataclass
class Paper:
    article: ET.Element
    items: list[dict] = field(default_factory=list)
    targets: list[ET.Element] = field(default_factory=list)
    headings: list[dict] = field(default_factory=list)
    references: list[str] = field(default_factory=list)

    def add(self, node: ET.Element, section: str, lines: list[int]) -> None:
        text = label(node).strip()
        if not text:
            return
        kind = {"tr": "row", "caption": "caption", "figcaption": "caption"}.get(
            node.tag, "sentence"
        )
        if node.find('math[@display="block"]') is not None:
            kind = "equation"
        elif node.find("img") is not None:
            kind = "equation" if node.get("data-visual") == "equation" else "caption"
        details = _pdf_details(node)
        if "data-word-para" in node.attrib:
            details.update(
                para=node.attrib["data-word-para"], offset=int(node.attrib["data-word-offset"])
            )
        fingerprint = passage_hash(kind, text, details.get("image_hash", ""))
        key = digest(section + "\n" + fingerprint)[:20]
        self.items.append(
            dict(id=key, section=section, kind=kind, text=text, hash=fingerprint, **details)
        )
        if lines:
            self.items[-1].update(start=min(lines), end=max(lines))
        self.targets.append(node[-1] if node.tag == "tr" else node)


def _list_text(node: ET.Element) -> bool:
    """Keep inline formatting but let nested blocks supply their own markers."""
    if any(c.tag in {"p", "ul", "ol"} for c in node):
        return False
    return not (
        node.find(".//a") is not None
        and all(link.get("href", "").startswith("#") for link in node.iter("a"))
    )


def _blocks(root: ET.Element):
    for node in root:
        if node.tag in ("p", "caption", "figcaption", "h1", "h2", "h3", "h4", "h5", "h6"):
            yield node
        elif node.tag == "tbody":
            yield from node.findall("tr")
        elif node.tag == "li" and _list_text(node):
            yield node
        else:
            yield from _blocks(node)


class _Positions(HTMLParser):
    """Collect line numbers only. Pandoc may emit multiple data-pos attributes."""

    def __init__(self) -> None:
        super().__init__()
        self.blocks: dict[str, list[list[int]]] = {
            tag: [] for tag in ("p", "tr", "li", "figcaption", "caption")
        }
        self.active: list[tuple[str, list[int]]] = []

    def handle_starttag(self, tag, attrs):
        if tag in self.blocks:
            lines: list[int] = []
            self.blocks[tag].append(lines)
            self.active.append((tag, lines))
        if self.active:
            for name, value in attrs:
                if name == "data-pos":
                    for start, end, col in re.findall(r"(\d+):\d+-(\d+):(\d+)", value):
                        last = max(int(start), int(end) - int(col == "1"))
                        self.active[-1][1].extend([int(start), last])

    def handle_endtag(self, tag):
        if self.active and self.active[-1][0] == tag:
            self.active.pop()


def _locations(article: ET.Element, path: Path) -> dict:
    positions = _Positions()
    positions.feed(_convert(path.read_bytes(), "gfm-raw_html+sourcepos").decode())
    positions.close()
    result: dict[ET.Element, list[int]] = {}
    for tag, marked in positions.blocks.items():
        plain = list(article.iter(tag))
        if len(plain) != len(marked):
            raise ValueError(f"Cannot align Markdown source lines for {tag}")
        result.update(zip(plain, marked))
    return result


def _group_rows(article: ET.Element, locations: dict) -> None:
    """Combine continuations only for tables the author says use empty leading cells."""
    for body in article.iter("tbody"):
        previous = None
        for row in list(body):
            if label(row[0]):
                previous = row
                continue
            if previous is None or len(previous) != len(row):
                raise ValueError("A continuation needs a preceding row of equal width")
            for target, cell in zip(previous, row):
                if label(cell):
                    ET.SubElement(target, "br").tail = cell.text
                    target.extend(cell)
            if row in locations:
                locations[previous].extend(locations[row])
            body.remove(row)


def read_paper(
    path: Path,
    group_rows: bool = False,
    end_before: str = "",
    link_base: str = "",
    paragraphs: list[dict] | None = None,
) -> Paper:
    """Read a manuscript. Give the saved ``paragraphs`` of a PDF to skip splitting it again."""
    rich = path.suffix.lower() in {".md", ".markdown", ".tex"}
    if link_base:
        _relative_link(link_base, "")
    paper = Paper(_pandoc(path, link_base) if rich else _plain(path, paragraphs))
    locations = {}
    if path.suffix.lower() in {".md", ".markdown"}:
        locations = _locations(paper.article, path)
    if group_rows:
        _group_rows(paper.article, locations)
    _inventory(paper, locations, end_before)
    _distinct_ids(paper.items)
    return paper


def _inventory(paper: Paper, locations: dict, end_before: str) -> None:
    section = ""
    bibliography = 0
    finished = False
    for node in _blocks(paper.article):
        if re.fullmatch("h[1-6]", node.tag):
            section = label(node).strip()
            if end_before and section == end_before:
                finished = True
            anchor = "heading-" + str(len(paper.headings) + 1)
            if not node.get("id"):
                node.set("id", anchor)
            paper.headings.append(
                dict(title=section, level=int(node.tag[1]), anchor=node.get("id"))
            )
            level = int(node.tag[1])
            if pl_ingest.REF_HEAD.fullmatch(section):
                bibliography = level
            elif level <= bibliography:
                bibliography = 0
        elif bibliography:
            paper.references.append(ET.tostring(node, encoding="unicode"))
        elif not finished and label(node).strip().casefold() != "table of contents":
            for part in _parts(node):
                paper.add(part, section, locations.get(node, []))
    if end_before and not finished:
        raise ValueError(f"Missing end heading: {end_before}")


def _distinct_ids(items: list[dict]) -> None:
    seen: dict[str, int] = {}
    for item in items:
        key = item["id"]
        seen[key] = seen.get(key, 0) + 1
        if seen[key] > 1:
            item["id"] = f"{key}-{seen[key]}"

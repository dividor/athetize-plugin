"""Produce a local reading copy and an ordered inventory of manuscript passages."""

from __future__ import annotations

import base64
import hashlib
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit
from xml.etree import ElementTree as ET

import pl_ingest
from pl_xml import parse_xml


def digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _pandoc(path: Path, base: str) -> ET.Element:
    fmt = "latex-raw_tex" if path.suffix.lower() == ".tex" else "gfm-raw_html"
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
            input=path.read_bytes(),
        )
    except FileNotFoundError as exc:
        raise ValueError("Install Pandoc 3.8 to read Markdown and LaTeX.") from exc
    html = html.replace(b' xmlns="http://www.w3.org/1998/Math/MathML"', b"")
    root = parse_xml(b"<article>" + html + b"</article>")
    for node in root.iter():
        _secure(node, path.parent, base)
    return root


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


def _plain(path: Path) -> ET.Element:
    article = ET.Element("article")
    for para in pl_ingest.ingest(path)["paragraphs"]:
        tag = "h2" if para["kind"] == "heading" else "p"
        ET.SubElement(article, tag).text = para["text"]
    return article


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


def _split_display(node: ET.Element):
    children = list(node)
    text = node.text
    node.text = None
    for child in children:
        node.remove(child)
    part = ET.SubElement(node, "span")
    part.text = text
    for child in children:
        if child.tag == "math" and child.get("display") == "block":
            yield part
            equation = ET.SubElement(node, "span")
            equation.append(child)
            yield equation
            part = ET.SubElement(node, "span")
            part.text = child.tail
            child.tail = None
        else:
            part.append(child)
    yield part


def _parts(node: ET.Element):
    if node.tag == "p" and node.find('math[@display="block"]') is not None:
        yield from _split_display(node)
        return
    if node.tag != "p" or len(node) or not node.text:
        yield node
        return
    pieces = re.split(r"(?<=[.!?])(?=\s+[A-Z\u0391-\u03a9\u2133])", node.text)
    node.text = None
    for piece in pieces:
        part = ET.SubElement(node, "span")
        part.text = piece
        yield part


@dataclass
class Paper:
    article: ET.Element
    items: list[dict] = field(default_factory=list)
    targets: list[ET.Element] = field(default_factory=list)
    headings: list[dict] = field(default_factory=list)
    references: list[str] = field(default_factory=list)

    def add(self, node: ET.Element, section: str) -> None:
        text = label(node).strip()
        if not text:
            return
        kind = {"tr": "row", "caption": "caption", "figcaption": "caption"}.get(
            node.tag, "sentence"
        )
        if node.find('math[@display="block"]') is not None:
            kind = "equation"
        elif node.find("img") is not None:
            kind = "caption"
        fingerprint = digest(kind + "\n" + text)
        key = digest(section + "\n" + fingerprint)[:20]
        self.items.append(dict(id=key, section=section, kind=kind, text=text, hash=fingerprint))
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


def _group_rows(article: ET.Element) -> None:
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
            body.remove(row)


def read_paper(
    path: Path, group_rows: bool = False, end_before: str = "", link_base: str = ""
) -> Paper:
    rich = path.suffix.lower() in {".md", ".markdown", ".tex"}
    if link_base:
        _relative_link(link_base, "")
    paper = Paper(_pandoc(path, link_base) if rich else _plain(path))
    if group_rows:
        _group_rows(paper.article)
    section = ""
    bibliography = False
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
            bibliography = section.casefold() in {"references", "bibliography", "works cited"}
        elif bibliography:
            paper.references.append(ET.tostring(node, encoding="unicode"))
        elif not finished and label(node).strip().casefold() != "table of contents":
            for part in _parts(node):
                paper.add(part, section)
    if end_before and not finished:
        raise ValueError(f"Missing end heading: {end_before}")
    _distinct_ids(paper.items)
    return paper


def _distinct_ids(items: list[dict]) -> None:
    seen: dict[str, int] = {}
    for item in items:
        key = item["id"]
        seen[key] = seen.get(key, 0) + 1
        if seen[key] > 1:
            item["id"] = f"{key}-{seen[key]}"

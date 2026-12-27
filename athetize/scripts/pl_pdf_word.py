"""Make a Word copy of a PDF manuscript, so that its edits and comments can be exported.

The copy holds the text that was checked, one Word paragraph for each paragraph of paper.json,
and a picture of every formula, figure and table from the PDF. It does not repeat the
publisher's page layout, and its page header says so.
"""

from __future__ import annotations

import re
import zipfile
from pathlib import Path
from typing import NamedTuple
from xml.sax.saxutils import escape, quoteattr

import pl_pdf_display
import pl_text
from pl_docx_comments import _xml_safe
from pl_docx_package import CONTENT_TYPES_PART, DOCUMENT_PART, REL_NS, RELS_PART, W_NS
from pl_workspace import Work

FILE_NAME = "manuscript_from_pdf.docx"
HEADER = "Athetize review copy of the PDF. The PDF has the published layout."

_XML = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
_PACKAGE = "http://schemas.openxmlformats.org/package/2006"
_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml."
_DRAWING = "http://schemas.openxmlformats.org/drawingml/2006"
_LINK = re.compile(r"https?://[!-~]+")
# Word measures pictures in EMU. A PDF point is 1/72 inch.
_EMU = 914400
_WIDEST, _TALLEST, _ENLARGE = 6.4, 7.3, 1.2


class _Style(NamedTuple):
    """How a kind of paragraph looks. Sizes are half points and spaces are twentieths."""

    name: str
    size: int
    bold: bool = False
    before: int = 0
    after: int = 80
    extra: str = ""


_KEEP = "<w:keepNext/>"
_STYLES = {
    "Title": _Style("Title", 36, True, after=160, extra=_KEEP),
    **{
        f"Heading{level}": _Style(f"heading {level}", 32 - 2 * level, True, 240, 120, _KEEP)
        for level in range(1, 5)
    },
    "PublisherNotes": _Style("Publisher notes", 20),
    "Legend": _Style("Figure legend", 21),
    "Reference": _Style("Reference entry", 21, after=100, extra="<w:keepLines/>"),
    "Picture": _Style("Picture", 20, before=60, after=100, extra="<w:keepLines/>"),
}
_SMALL = '<w:i/><w:sz w:val="18"/>'
_LAYOUT = {
    "Reference": '<w:ind w:left="288" w:hanging="288"/>',
    "Picture": '<w:jc w:val="center"/>',
}


def _styles_xml() -> str:
    rows = [
        f'<w:styles xmlns:w="{W_NS}"><w:docDefaults><w:rPrDefault><w:rPr>'
        '<w:rFonts w:ascii="Cambria" w:hAnsi="Cambria" '
        'w:eastAsia="Cambria" w:cs="Cambria"/><w:sz w:val="24"/>'
        "</w:rPr></w:rPrDefault><w:pPrDefault><w:pPr>"
        '<w:spacing w:after="80" w:line="264" w:lineRule="auto"/>'
        "</w:pPr></w:pPrDefault></w:docDefaults>"
        '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/>'
        "</w:style>"
    ]
    for key, style in _STYLES.items():
        outline = f'<w:outlineLvl w:val="{int(key[-1]) - 1}"/>' if key[-1].isdigit() else ""
        rows.append(
            f'<w:style w:type="paragraph" w:styleId="{key}"><w:name w:val="{style.name}"/>'
            f'<w:basedOn w:val="Normal"/><w:pPr>{style.extra}'
            f'<w:spacing w:before="{style.before}" w:after="{style.after}"/>'
            f'{_LAYOUT.get(key, "")}{outline}</w:pPr>'
            f'<w:rPr>{"<w:b/>" if style.bold else ""}<w:sz w:val="{style.size}"/></w:rPr></w:style>'
        )
    return _XML + "".join(rows) + "</w:styles>"


def _style_of(para: dict, first: bool) -> str:
    if "visual" in para:
        return "Picture"
    if para["kind"] == "heading":
        level = para.get("level", 1)
        return "Title" if first and level == 1 else f"Heading{min(max(level - 1, 1), 4)}"
    if para.get("sidebar"):
        return "PublisherNotes"
    if para["kind"] == "reference":
        return "Reference"
    return "Legend" if pl_pdf_display.CAPTION.match(para["text"]) else "Normal"


def _run(text: str, look: str = "") -> str:
    look = f"<w:rPr>{look}</w:rPr>" if look else ""
    return f'<w:r>{look}<w:t xml:space="preserve">{escape(_xml_safe(text))}</w:t></w:r>'


class _Links:
    """The document's relationships: its fixed parts, its pictures and the addresses it cites."""

    def __init__(self) -> None:
        self.rows: list[str] = []
        for kind in ("styles", "header", "footer"):
            self.add(kind, f"{kind}.xml")

    def add(self, kind: str, target: str, outside: bool = False) -> str:
        rid = f"rId{len(self.rows) + 1}"
        mode = ' TargetMode="External"' if outside else ""
        self.rows.append(
            f'<Relationship Id="{rid}" Type="{REL_NS}/{kind}" Target={quoteattr(target)}{mode}/>'
        )
        return rid

    def xml(self) -> str:
        rows = "".join(self.rows)
        return f'{_XML}<Relationships xmlns="{_PACKAGE}/relationships">{rows}</Relationships>'


def _linked(text: str, links: _Links) -> str:
    """A reference entry whose addresses can be followed."""
    out, end = "", 0
    for match in _LINK.finditer(text):
        address = match[0].rstrip(".,;:)]>")
        out += _run(text[end : match.start()]) if match.start() > end else ""
        end = match.start() + len(address)
        rid = links.add("hyperlink", address, outside=True)
        shown = _run(address, '<w:color w:val="195870"/><w:u w:val="single"/>')
        out += f'<w:hyperlink r:id="{rid}">{shown}</w:hyperlink>'
    return out + (_run(text[end:]) if end < len(text) else "")


def _picture(para: dict, number: int, rid: str) -> str:
    left, top, right, bottom = para["clip"]
    wide, high = right - left, bottom - top
    width = min(_WIDEST, _TALLEST * wide / high, _ENLARGE * wide / 72)
    size = f'cx="{round(width * _EMU)}" cy="{round(width * high / wide * _EMU)}"'
    words = quoteattr(_xml_safe(para["text"]))
    return (
        f'<w:r><w:drawing><wp:inline><wp:extent {size}/><wp:docPr id="{number}" '
        f'name="Picture {number}" descr={words}/><a:graphic>'
        f'<a:graphicData uri="{_DRAWING}/picture"><pic:pic><pic:nvPicPr>'
        f'<pic:cNvPr id="{number}" name="{para["id"]}.png"/><pic:cNvPicPr/></pic:nvPicPr>'
        f'<pic:blipFill><a:blip r:embed="{rid}"/><a:stretch><a:fillRect/></a:stretch>'
        f'</pic:blipFill><pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext {size}/></a:xfrm>'
        '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic></a:graphicData>'
        "</a:graphic></wp:inline></w:drawing></w:r><w:r><w:br/></w:r>"
        + _run(para["text"], "<w:i/>")
    )


def media_name(para_id: str) -> str:
    return f"word/media/{para_id}.png"


def _document_xml(paragraphs: list[dict], links: _Links) -> str:
    body = []
    for number, para in enumerate(paragraphs, 1):
        style = _style_of(para, number == 1)
        if style == "Picture":
            target = media_name(para["id"]).removeprefix("word/")
            content = _picture(para, number, links.add("image", target))
        elif style == "Reference":
            content = _linked(para["text"], links)
        else:
            content = _run(para["text"])
        body.append(f'<w:p><w:pPr><w:pStyle w:val="{style}"/></w:pPr>{content}</w:p>')
    return (
        f'{_XML}<w:document xmlns:w="{W_NS}" xmlns:r="{REL_NS}" '
        f'xmlns:wp="{_DRAWING}/wordprocessingDrawing" xmlns:a="{_DRAWING}/main" '
        f'xmlns:pic="{_DRAWING}/picture"><w:body>{"".join(body)}<w:sectPr>'
        '<w:headerReference w:type="default" r:id="rId2"/>'
        '<w:footerReference w:type="default" r:id="rId3"/><w:pgSz w:w="12240" w:h="15840"/>'
        '<w:pgMar w:top="1440" w:right="1440" w:bottom="1440" w:left="1440" w:header="720" '
        'w:footer="720" w:gutter="0"/></w:sectPr></w:body></w:document>'
    )


def _fixed_parts() -> dict[str, str]:
    """The parts that do not depend on the paper's text."""
    kinds = [("document.main", "document"), ("styles", "styles")]
    kinds += [("header", "header"), ("footer", "footer")]
    overrides = "".join(
        f'<Override PartName="/word/{name}.xml" ContentType="{_TYPE}{kind}+xml"/>'
        for kind, name in kinds
    )
    page = '<w:fldSimple w:instr=" PAGE "><w:r><w:t>1</w:t></w:r></w:fldSimple>'
    return {
        CONTENT_TYPES_PART: f'{_XML}<Types xmlns="{_PACKAGE}/content-types">'
        '<Default Extension="rels" '
        'ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Default Extension="png" ContentType="image/png"/>'
        f"{overrides}</Types>",
        "_rels/.rels": f'{_XML}<Relationships xmlns="{_PACKAGE}/relationships">'
        f'<Relationship Id="rId1" Type="{REL_NS}/officeDocument" Target="{DOCUMENT_PART}"/>'
        "</Relationships>",
        "word/styles.xml": _styles_xml(),
        "word/header.xml": f'{_XML}<w:hdr xmlns:w="{W_NS}"><w:p><w:pPr><w:jc w:val="right"/>'
        f"</w:pPr>{_run(HEADER, _SMALL)}</w:p></w:hdr>",
        "word/footer.xml": f'{_XML}<w:ftr xmlns:w="{W_NS}"><w:p><w:pPr><w:jc w:val="center"/>'
        f"</w:pPr>{page}</w:p></w:ftr>",
    }


def make_copy(work: Work, paper: dict) -> Path:
    """Write the Word copy of the PDF that was checked into the check folder."""
    pdf = work.p("manuscript.pdf")
    if pl_text.sha256_file(pdf) != paper["sha256"]:
        raise ValueError("The saved PDF has changed since ingest.")
    paragraphs = paper["paragraphs"]
    links = _Links()
    parts = _fixed_parts()
    parts[DOCUMENT_PART] = _document_xml(paragraphs, links)
    parts[RELS_PART] = links.xml()
    out = work.p(FILE_NAME)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, text in parts.items():
            archive.writestr(name, text)
        for para_id, png in pl_pdf_display.pictures(pdf, paragraphs):
            archive.writestr(media_name(para_id), png, zipfile.ZIP_STORED)
    return out


def share_pictures(plan: dict, paper: dict) -> None:
    """Take pictures out of the download that the report page already shows.

    The browser puts them back when it makes the Word file, so the report holds each one once.
    """
    shown = {media_name(p["id"]): p["id"] for p in paper["paragraphs"] if "visual" in p}
    for name in shown:
        del plan["files"][name]
    plan["pictures"] = shown

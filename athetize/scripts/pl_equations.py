"""Lay out Pandoc display math without changing the TeX used for review anchors."""

from __future__ import annotations

import re
from xml.etree import ElementTree as ET

_RELATIONS = {"=", "≈", "≃", "≡", "∝", "≔", "≤", "≥", "<", ">"}


def _operators(tokens: list[ET.Element]):
    """Ignore operators inside arguments, tuples, indices and other subexpressions."""
    depth = 0
    for index, token in enumerate(tokens):
        # A closing parenthesis can itself have a subscript or exponent.
        base = token[0] if token.tag in {"msub", "msup", "msubsup"} else token
        if base.tag != "mo":
            continue
        if base.text in {"(", "[", "{", "⟨", "⌊", "⌈"}:
            depth += 1
        elif base.text in {")", "]", "}", "⟩", "⌋", "⌉"}:
            depth -= 1
        elif depth == 0 and token.tag == "mo":
            yield index, token.text


def _lines(tokens: list[ET.Element]):
    """Break at a comma only when another equation follows it."""
    start = 0
    relation = comma = None
    for index, op in _operators(tokens):
        if op == "," and relation is not None:
            comma = index
        if op not in _RELATIONS:
            continue
        if comma is not None:
            left = comma + 1
            while left < index and tokens[left].tag == "mspace":
                left += 1
            if left < index:
                yield tokens[start:relation], tokens[relation:comma]
                start = left
            comma = None
        if relation is None or relation < start:
            relation = index
    if relation is not None:
        yield tokens[start:relation], tokens[relation:]


def _aligned(table: ET.Element) -> None:
    """Keep Pandoc's two alignment columns and leave matrices and continuations alone."""
    rows = []
    for row in table:
        if len(row) != 2 or not len(row[1]):
            return
        if row[1][0].tag != "mo" or row[1][0].text not in _RELATIONS:
            return
        for left, right in _lines(list(row[1])):
            line = ET.Element("mtr")
            ET.SubElement(line, "mtd", row[0].attrib).extend(left or list(row[0]))
            ET.SubElement(line, "mtd", row[1].attrib).extend(right)
            rows.append(line)
    for line in rows[:-1]:
        if line[1][-1].tag == "mo" and line[1][-1].text == ",":
            del line[1][-1]
    table[:] = rows


def stack_equations(math: ET.Element) -> None:
    """Keep one math element, annotation and review marker per source display."""
    semantics = math.find("semantics")
    if semantics is None:
        return
    body = semantics[0]
    if body.tag == "mtable" and r"\begin{aligned}" in semantics.findtext("annotation", ""):
        _aligned(body)
    if body.tag != "mrow":
        return
    lines = list(_lines(list(body)))
    if len(lines) > 1:
        table = ET.Element("mtable", displaystyle="true")
        for left, right in lines:
            ET.SubElement(ET.SubElement(table, "mtr"), "mtd").extend(left + right)
        semantics[0] = table


def show_number(math: ET.Element) -> None:
    """Pandoc preserves the tag in the annotation but omits it from the visible formula."""
    semantics = math.find("semantics")
    if semantics is None:
        return
    tag = re.search(r"\\tag\{([A-Za-z0-9.-]+)\}\s*$", semantics.findtext("annotation", ""))
    if tag:
        row = ET.Element("mrow")
        row.append(semantics[0])
        ET.SubElement(row, "mspace", width="1em")
        ET.SubElement(row, "mtext").text = f"({tag[1]})"
        semantics[0] = row


def split_display(node: ET.Element):
    """Separate block equations from surrounding text for individual review."""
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

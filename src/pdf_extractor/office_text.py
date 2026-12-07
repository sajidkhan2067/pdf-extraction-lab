"""Native Office text boundaries and conservative SpreadsheetML escape decoding."""

import re

WORD_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
ESCAPE = re.compile(r"_x([0-9a-fA-F]{4})_")


def paragraph_text(paragraph):
    """Keep run tabs/breaks; nested paragraphs have their own native references."""
    pieces = []

    def visit(node):
        if node is not paragraph and node.tag == f"{{{WORD_NS}}}p":
            return
        tag = node.tag
        if tag == f"{{{WORD_NS}}}t":
            pieces.append(node.text or "")
        elif tag == f"{{{WORD_NS}}}tab":
            pieces.append("\t")
        elif tag in {f"{{{WORD_NS}}}br", f"{{{WORD_NS}}}cr"}:
            pieces.append("\n")
        elif tag == f"{{{WORD_NS}}}noBreakHyphen":
            pieces.append("\u2011")
        elif tag == f"{{{WORD_NS}}}softHyphen":
            pieces.append("\u00ad")
        elif tag == f"{{{WORD_NS}}}pPr" or tag == f"{{{WORD_NS}}}rPr":
            return  # Tab-stop definitions are formatting, not run-content tabs.
        else:
            for child in node:
                visit(child)

    visit(paragraph)
    return "".join(pieces)


def decode_xstring(value):
    """Decode Office CR/underscore escapes once; retain ambiguous escapes visibly."""
    uncertain = False

    def replace(match):
        nonlocal uncertain
        code = int(match[1], 16)
        if code == 0x005F and re.match(r"x[0-9a-fA-F]{4}_", value[match.end() :]):
            return "_"
        if code == 0x000D:
            return "\r"
        uncertain = True
        return match[0]

    return ESCAPE.sub(replace, value), uncertain

"""Recover embedded form XML text without executing scripts or claiming layout."""

import re

import pymupdf as fitz
from lxml import etree

from .models import Block, Finding, Source


def recover(path, raw_dir):
    blocks, findings = [], []
    with fitz.open(path) as document:
        kind, ref = document.xref_get_key(document.pdf_catalog(), "AcroForm")
        if kind != "xref":
            return blocks, findings
        kind, value = document.xref_get_key(int(ref.split()[0]), "XFA")
        if kind == "null":
            return blocks, findings
        packets = (
            [("xdp", value.split()[0])]
            if kind == "xref"
            else re.findall(r"\(([^)]+)\)\s*(\d+)\s+0\s+R", value)
        )
        for name, ref in packets:
            if name not in {"template", "datasets", "xdp"}:
                continue
            try:
                data = document.xref_stream(int(ref))
                if not data or len(data) > 50 * 1024 * 1024:
                    raise ValueError("XML packet size limit")
                root = etree.fromstring(
                    data, parser=etree.XMLParser(resolve_entities=False, no_network=True)
                )
                tree = root.getroottree()
                (raw_dir / f"xfa_{name}.xml").write_bytes(data)
                if name in {"template", "xdp"}:
                    for i, element in enumerate(
                        root.xpath('//*[local-name()="draw" or local-name()="field"]')
                    ):
                        values = element.xpath(
                            './*[local-name()="value"]/*[local-name()="text" or local-name()="exData"] | ./*[local-name()="caption"]/*[local-name()="value"]/*[local-name()="text" or local-name()="exData"]'
                        )
                        text = "\n".join("".join(v.itertext()).strip() for v in values).strip()
                        if text:
                            blocks.append(
                                Block(
                                    id=f"xfa:{name}:{i}",
                                    kind="xfa_template_text",
                                    raw_text=text,
                                    sources=[
                                        Source(
                                            native_ref=f"pdf:xref:{ref}:{tree.getpath(element)}",
                                            coordinate_space="xfa_xml",
                                        )
                                    ],
                                    attributes={
                                        "processing_mode": "template_only",
                                        "xfa_name": element.get("name"),
                                        "visibility": "conditional_or_template",
                                        "xfa_hierarchy": [
                                            x.get("name")
                                            for x in reversed(list(element.iterancestors()))
                                            if x.get("name")
                                        ],
                                    },
                                )
                            )
                if name in {"datasets", "xdp"}:
                    for i, element in enumerate(root.iter()):
                        if len(element) or not element.text or not element.text.strip():
                            continue
                        if name == "xdp" and not any(
                            etree.QName(a).localname == "datasets" for a in element.iterancestors()
                        ):
                            continue
                        blocks.append(
                            Block(
                                id=f"xfa:{name}:value:{i}",
                                kind="xfa_form_value",
                                raw_text=element.text.strip(),
                                sources=[
                                    Source(
                                        native_ref=f"pdf:xref:{ref}:{tree.getpath(element)}",
                                        coordinate_space="xfa_xml",
                                    )
                                ],
                                attributes={"processing_mode": "template_form_data"},
                            )
                        )
            except Exception as exc:
                findings.append(
                    Finding(
                        code="XFA_XML_FAILED",
                        severity="error",
                        message=f"Embedded form XML could not be read: {type(exc).__name__}.",
                    )
                )
    if blocks:
        findings.append(
            Finding(
                code="XFA_PARTIAL_NATIVE_RECOVERY",
                message="Embedded form captions and stored dataset values were recovered without executing scripts. Conditional visibility, calculations, Adobe layout and filled-form rendering remain unverified.",
                evidence={"xml_blocks": len(blocks), "rendered_page_mapping": False},
            )
        )
    return blocks, findings

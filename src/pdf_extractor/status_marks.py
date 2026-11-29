"""Retain standalone document status marks across parser selection changes."""

import re

from .models import Block, Finding, Source

STATUS = re.compile(
    r"^(DRAFT|REVOKED|OBSOLETE|SUPERSEDED|UNCONTROLLED\s+COPY|NOT\s+FOR\s+CLINICAL\s+USE|"
    r"RESEARCH\s+USE\s+ONLY|FOR\s+INVESTIGATIONAL\s+USE\s+ONLY|CONFIDENTIAL|VOID|EXPIRED)$",
    re.I,
)


def collect(result):
    """Record presence, not legal validity or inferred approval status."""
    for page in result.pages:
        if page.status == "excluded":
            continue
        evidence = {
            line["text"].strip().upper(): line["bbox"]
            for line in page.native_lines
            if STATUS.fullmatch(line["text"].strip())
        }
        for text in page.native_text.splitlines():
            text = text.strip()
            if STATUS.fullmatch(text):
                evidence.setdefault(text.upper(), None)
        for index, (text, box) in enumerate(evidence.items()):
            existing = next(
                (
                    b
                    for b in result.blocks
                    if b.active
                    and b.raw_text.strip().upper() == text
                    and any(s.page == page.page for s in b.sources)
                ),
                None,
            )
            if existing:
                existing.kind = "document_status"
                existing.furniture = False
                block = existing
            else:
                block = Block(
                    id=f"p{page.page}:status:{index}",
                    kind="document_status",
                    raw_text=text,
                    sources=[Source(page=page.page, bbox=box, native_ref="native_status_text")],
                )
                result.blocks.append(block)
            block.attributes["status_mark_presence"] = True
            result.findings.append(
                Finding(
                    code="DOCUMENT_STATUS_REVIEW",
                    severity="warning" if text == "CONFIDENTIAL" else "error",
                    message="Standalone document status text is retained. Verify its visible meaning, revision and approval context before using this page for Q/A.",
                    sources=block.sources,
                    element_ids=[block.id],
                    evidence={"text": text, "presence_does_not_certify_status": True},
                )
            )

"""Evidence-backed printed numbering, distinct from immutable physical pages.

Scores rank heuristics; they are not calibrated probabilities. Never fill an
unobserved label from an offset or choose one page from a duplicate label.
"""

import json
import re
import unicodedata
from collections import Counter, defaultdict

from . import ocr
from .exports import atomic
from .models import Finding, PageCitation, PageNumberCandidate, PageNumbering, Source

TOKEN = r"(?:[A-Za-z]{1,8}[-.]\d{1,6}|\d{1,4}-\d{1,6}|\d{1,6}|[ivxlcdmIVXLCDM]{1,15})"
MARKER = re.compile(
    rf"(?<!\w)(?:page|pg\.?|p\.)\s*(?P<label>{TOKEN})"
    r"(?:\s*(?:of|/)\s*(?P<total>\d{1,6}))?(?!\w|\.\d)",
    re.I,
)
TOTAL = re.compile(rf"^(?P<label>{TOKEN})\s*(?:of|/)\s*(?P<total>\d{{1,6}})$", re.I)
ROMAN = re.compile(r"M{0,3}(?:CM|CD|D?C{0,3})(?:XC|XL|L?X{0,3})(?:IX|IV|V?I{0,3})$")


def clean(text):
    text = unicodedata.normalize("NFKC", text)
    text = re.sub(r"[\u2010-\u2015\u2212]", "-", text)
    return " ".join(text.split())


def parse_label(label):
    label = clean(label)
    if re.fullmatch(r"\d{1,6}", label):
        return "decimal", "", int(label)
    match = re.fullmatch(r"([A-Za-z]{1,8}[-.]|\d{1,4}-)(\d{1,6})", label)
    if match:
        return "prefixed_decimal", match[1], int(match[2])
    upper = label.upper()
    if upper and ROMAN.fullmatch(upper):
        values = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}
        total = sum(
            -values[c] if i + 1 < len(upper) and values[c] < values[upper[i + 1]] else values[c]
            for i, c in enumerate(upper)
        )
        return "roman", "", total
    return None


def label_key(label):
    parsed = parse_label(label)
    return (parsed[0], parsed[1], parsed[2]) if parsed else (clean(label),)


def candidates(page, lines, method="native_text", margin=0.13):
    output = []
    lines = list(lines)
    # Some PDFs split "Page" and its number into separate nearby text lines.
    joined = []
    for line in lines:
        if clean(line.get("text", "")).casefold() not in {"page", "pg.", "pg", "p."}:
            continue
        a = line.get("bbox")
        if not a:
            continue
        for other in lines:
            b = other.get("bbox")
            if not b or not parse_label(clean(other.get("text", ""))):
                continue
            horizontal = abs((a[1] + a[3] - b[1] - b[3]) / 2) <= 5 and -2 <= b[0] - a[2] <= 20
            vertical = abs((a[0] + a[2] - b[0] - b[2]) / 2) <= 30 and -2 <= b[1] - a[3] <= 6
            if horizontal or vertical:
                joined.append(
                    {
                        "text": line["text"] + " " + other["text"],
                        "bbox": [
                            min(a[0], b[0]),
                            min(a[1], b[1]),
                            max(a[2], b[2]),
                            max(a[3], b[3]),
                        ],
                        "confidence": min(
                            line.get("confidence", 100), other.get("confidence", 100)
                        ),
                    }
                )
    lines.extend(joined)
    for line in lines:
        text, box = clean(line.get("text", "")), line.get("bbox")
        if not text or not box:
            continue
        x0, y0, x1, y1 = box
        if not (0 <= x0 <= x1 <= page.width + 2 and 0 <= y0 <= y1 <= page.height + 2):
            continue
        center = (y0 + y1) / 2
        region = "header" if center <= page.height * margin else "footer"
        if region == "footer" and center < page.height * (1 - margin):
            continue
        matches = []
        slash_total = False
        for match in MARKER.finditer(text):
            prefix_text = text[: match.start()].strip()
            if re.search(
                r"\b(?:see|on|refer|references?|contents|section|from|through)\b", prefix_text, re.I
            ):
                continue
            if prefix_text and not prefix_text.endswith(("|", ";", ":")):
                continue
            matches.append(match)
        if not matches:
            match = TOTAL.fullmatch(text)
            matches = [match] if match else []
            slash_total = bool(match and "/" in text and not re.search(r"\bof\b", text, re.I))
        entries = [
            (m["label"], int(m["total"]) if m["total"] else None, not slash_total) for m in matches
        ]
        if not entries:
            token = text.strip("- |()[]")
            if parse_label(token):
                entries = [(token, None, False)]
            elif "|" in text:
                parts = [part.strip() for part in text.split("|")]
                entries = [
                    (part, None, False) for part in [parts[0], parts[-1]] if parse_label(part)
                ]
        for label, total, explicit in entries:
            scheme, prefix, value = parse_label(label)
            confidence = line.get("confidence")
            reliable = (
                not page.invisible_text and page.bad_character_fraction <= 0.01
                if method == "native_text"
                else confidence is not None and confidence >= 55
            )
            output.append(
                PageNumberCandidate(
                    label=label,
                    raw_text=line.get("text", ""),
                    scheme=scheme,
                    prefix=prefix,
                    value=value,
                    total=total,
                    source=Source(page=page.page, bbox=tuple(box)),
                    region=region,
                    method=method,
                    explicit=explicit,
                    reliable=reliable,
                    ocr_confidence=confidence,
                    evidence=["explicit_page_marker" if explicit else "isolated_margin_label"],
                )
            )
    return output


def _neighbor(a, b, page_index):
    if not a.reliable or not b.reliable or (a.scheme, a.prefix) != (b.scheme, b.prefix):
        return False
    if b.value - a.value != b.source.page - a.source.page or a.region != b.region:
        return False
    pa, pb = page_index[a.source.page], page_index[b.source.page]
    xa = (a.source.bbox[0] + a.source.bbox[2]) / (2 * pa.width)
    xb = (b.source.bbox[0] + b.source.bbox[2]) / (2 * pb.width)
    # Allow ordinary alignment and mirrored odd/even folios.
    return abs(xa - xb) <= 0.16 or abs(xa + xb - 1) <= 0.16


def reconcile(pages):
    """Rank observed candidates, then record conflicts and numbering segments."""
    page_index = {p.page: p for p in pages}
    by_page = {p.page: p.numbering.candidates for p in pages}
    all_candidates = [c for p in pages for c in p.numbering.candidates]
    adjacency = defaultdict(set)
    indexed = {id(c): c for c in all_candidates}
    for candidate in all_candidates:
        for other in by_page.get(candidate.source.page + 1, []):
            if _neighbor(candidate, other, page_index):
                adjacency[id(candidate)].add(id(other))
                adjacency[id(other)].add(id(candidate))
    chain_lengths = {}
    for key in indexed:
        if key in chain_lengths:
            continue
        pending, component = [key], set()
        while pending:
            current = pending.pop()
            if current not in component:
                component.add(current)
                pending.extend(adjacency[current] - component)
        length = len({indexed[k].source.page for k in component})
        chain_lengths.update(dict.fromkeys(component, length))
    for candidate in all_candidates:
        page = page_index[candidate.source.page]
        candidate.evidence = candidate.evidence[:1]
        score = 0.80 if candidate.explicit else 0.30
        if candidate.total is not None:
            score += 0.06
        length = chain_lengths[id(candidate)]
        if length >= 2:
            candidate.evidence.append("adjacent_number_sequence")
            score += 0.36 if length >= 3 else 0.22
        if page.label and label_key(page.label) == label_key(candidate.label):
            candidate.evidence.append("pdf_label_agreement")
            score += 0.34
        if candidate.method == "rendered_ocr" and (candidate.ocr_confidence or 0) < 85:
            score -= 0.12
        if not candidate.reliable or (
            candidate.total is not None
            and (candidate.total < 1 or candidate.value > candidate.total)
        ):
            score = 0
        candidate.score = round(min(1, max(0, score)), 2)

    findings = []
    for page in pages:
        numbering = page.numbering
        if numbering.status in {"unavailable", "not_checked"}:
            continue
        groups = defaultdict(list)
        for c in numbering.candidates:
            groups[label_key(c.label)].append(c)
        ranked = sorted(
            (
                max(group, key=lambda c: (c.score, c.method == "native_text"))
                for group in groups.values()
            ),
            key=lambda c: c.score,
            reverse=True,
        )
        qualified = [c for c in ranked if c.score >= 0.62]
        numbering.selected, numbering.pdf_label_agrees = None, None
        if len(qualified) > 1:
            numbering.status, numbering.confidence = "ambiguous", "low"
            findings.append(
                Finding(
                    code="PRINTED_PAGE_NUMBER_AMBIGUOUS",
                    message="Conflicting supported page numbers were observed. No printed label was selected.",
                    sources=[c.source for c in qualified],
                    evidence={"labels": [c.label for c in qualified]},
                )
            )
        elif qualified:
            selected = qualified[0]
            numbering.selected, numbering.status = selected, "observed"
            numbering.confidence = "high" if selected.score >= 0.9 else "medium"
            if page.label:
                numbering.pdf_label_agrees = label_key(page.label) == label_key(selected.label)
                if not numbering.pdf_label_agrees:
                    findings.append(
                        Finding(
                            code="PDF_PRINTED_PAGE_LABEL_MISMATCH",
                            message="The PDF metadata label differs from the observed printed label. Physical source mapping is unchanged.",
                            sources=[selected.source],
                            evidence={"pdf_label": page.label, "printed_label": selected.label},
                        )
                    )
        else:
            numbering.status = "candidate" if ranked else "not_detected"
            numbering.confidence = "low" if ranked else "none"
        for c in numbering.candidates:
            if c.total is not None and (c.total < 1 or c.value > c.total):
                findings.append(
                    Finding(
                        code="PRINTED_PAGE_TOTAL_INVALID",
                        message="A page-number candidate exceeds its printed total or has an invalid total.",
                        sources=[c.source],
                        evidence={"label": c.label, "total": c.total},
                    )
                )

    for kind in ["pdf_label", "printed_label"]:
        labels = defaultdict(list)
        for p in pages:
            label = (
                p.label
                if kind == "pdf_label"
                else (p.numbering.selected.label if p.numbering.selected else None)
            )
            if label:
                labels[(label,) if kind == "pdf_label" else label_key(label)].append(p.page)
        for group in labels.values():
            if len(group) > 1:
                findings.append(
                    Finding(
                        code="PDF_PAGE_LABEL_DUPLICATE"
                        if kind == "pdf_label"
                        else "PRINTED_PAGE_LABEL_DUPLICATE",
                        severity="info",
                        message="A label refers to multiple physical pages. Lookup returns every match.",
                        sources=[Source(page=p) for p in group],
                        evidence={"kind": kind, "physical_pages": group},
                    )
                )

    segments, previous = [], None
    for page in pages:
        current = page.numbering.selected
        if current is None:
            previous = None
            continue
        continuous = previous and (
            (previous.scheme, previous.prefix) == (current.scheme, current.prefix)
            and current.value - previous.value == current.source.page - previous.source.page
        )
        if not continuous:
            if previous and (previous.scheme, previous.prefix) == (current.scheme, current.prefix):
                restart = current.value <= previous.value
                findings.append(
                    Finding(
                        code="PRINTED_PAGE_NUMBER_RESTART"
                        if restart
                        else "PRINTED_PAGE_NUMBER_GAP",
                        severity="info" if restart else "warning",
                        message="Observed printed numbering restarts."
                        if restart
                        else "Observed printed numbering is discontinuous; this does not establish that a PDF page is missing.",
                        sources=[previous.source, current.source],
                        evidence={"previous": previous.label, "current": current.label},
                    )
                )
            segments.append(
                {
                    "scheme": current.scheme,
                    "prefix": current.prefix,
                    "physical_pages": [],
                    "first_label": current.label,
                    "last_label": current.label,
                    "review_state": "unverified",
                }
            )
        elif (
            previous.total is not None
            and current.total is not None
            and previous.total != current.total
        ):
            findings.append(
                Finding(
                    code="PRINTED_PAGE_TOTAL_CHANGED",
                    message="The printed page total changes within a consecutive numbering sequence. Review for merged documents or recognition errors.",
                    sources=[previous.source, current.source],
                    evidence={"previous_total": previous.total, "current_total": current.total},
                )
            )
        segments[-1]["physical_pages"].append(page.page)
        segments[-1]["last_label"] = current.label
        previous = current
    return findings, segments


def analyze(result, path, raw, chosen, options, progress):
    for page in result.pages:
        page.numbering = PageNumbering()
        if not options.detect_printed_pages:
            continue
        if page.engine == "xfa_xml":
            page.numbering.status = "unavailable"
            continue
        page.numbering.status = "not_detected"
        page.numbering.candidates = candidates(
            page, page.native_lines, margin=options.page_number_margin
        )
        needs_ocr = (
            not page.native_text.strip()
            or page.invisible_text
            or page.bad_character_fraction > 0.01
            or (page.image_coverage > 0.5 and not page.numbering.candidates)
        ) and page.status != "blank"
        if not needs_ocr:
            continue
        if not options.page_number_ocr:
            page.numbering.ocr_status = "disabled"
            continue
        if page.page not in chosen:
            page.numbering.ocr_status = "not_selected"
            continue
        progress(
            f"Reading printed page numbers on physical page {page.page}",
            page.page,
            len(result.pages),
        )
        checkpoint = raw / f"page_number_{page.page:05}.json"
        fingerprint = {
            "sha256": result.sha256,
            "page": page.page,
            "margin": options.page_number_margin,
            "languages": options.ocr_languages,
            "algorithm": 1,
        }
        try:
            cached = json.loads(checkpoint.read_text()) if checkpoint.exists() else {}
            if cached.get("fingerprint") == fingerprint:
                lines = cached["lines"]
            else:
                lines = ocr.recognize_page_bands(
                    path, page.page, options.ocr_languages, options.page_number_margin
                )
                atomic(checkpoint, json.dumps({"fingerprint": fingerprint, "lines": lines}))
            page.numbering.ocr_status = "success"
            page.numbering.candidates.extend(
                candidates(page, lines, "rendered_ocr", options.page_number_margin)
            )
        except Exception as exc:
            page.numbering.ocr_status = "failed"
            result.findings.append(
                Finding(
                    code="PAGE_NUMBER_OCR_FAILED",
                    message="Printed-number OCR failed; no page number is inferred from neighboring pages.",
                    sources=[Source(page=page.page)],
                    evidence={"reason": type(exc).__name__},
                )
            )
    findings, result.pagination_segments = reconcile(result.pages)
    result.findings.extend(findings)
    result.summary["page_numbering"] = dict(Counter(p.numbering.status for p in result.pages))


def mark_furniture(result):
    by_page = {p.page: p for p in result.pages}
    for block in result.blocks:
        source = next((s for s in block.sources if s.page and s.bbox), None)
        if not source or source.page not in by_page:
            continue
        selected = by_page[source.page].numbering.selected
        if not selected or clean(block.raw_text) != clean(selected.raw_text):
            continue
        # Do not remove a header line that also contains unrelated substantive text.
        if not (
            parse_label(clean(block.raw_text).strip("- |()[]"))
            or MARKER.fullmatch(clean(block.raw_text))
            or TOTAL.fullmatch(clean(block.raw_text))
        ):
            continue
        a, b = source.bbox, selected.source.bbox
        if min(a[2], b[2]) > max(a[0], b[0]) and min(a[3], b[3]) > max(a[1], b[1]):
            block.attributes["kind_before_page_number"] = block.kind
            block.kind, block.furniture = "page_number", True


def citation(page):
    selected = page.numbering.selected
    parts = []
    if page.label:
        parts.append("PDF label " + page.label)
    if selected:
        parts.append("printed " + selected.label)
    return PageCitation(
        physical_page=page.page,
        physical_index=page.page - 1,
        pdf_label=page.label or None,
        printed_label=selected.label if selected else None,
        printed_status=page.numbering.status,
        printed_confidence=page.numbering.confidence,
        display=f"PDF page {page.page}" + (" (" + "; ".join(parts) + ")" if parts else ""),
    )


def resolve(pages, kind, value):
    if kind not in {"physical_page", "physical_index", "pdf_label", "printed_label"}:
        raise ValueError("Specify physical_page, physical_index, pdf_label or printed_label")
    if kind.startswith("physical_"):
        if not re.fullmatch(r"\d+", str(value)):
            raise ValueError("A physical page reference must be an integer")
        number = int(value) + (1 if kind == "physical_index" else 0)
        if number < 1:
            raise ValueError("Physical pages start at 1; physical indices start at 0")
        matches = [p for p in pages if p.page == number]
    elif kind == "pdf_label":
        if not str(value):
            raise ValueError("A label must not be empty")
        matches = [p for p in pages if p.label and p.label == str(value)]
    else:
        if not clean(str(value)):
            raise ValueError("A label must not be empty")
        matches = [
            p
            for p in pages
            if (
                p.label
                if kind == "pdf_label"
                else p.numbering.selected.label
                if p.numbering.selected
                else ""
            )
            and label_key(p.label if kind == "pdf_label" else p.numbering.selected.label)
            == label_key(str(value))
        ]
    return {
        "kind": kind,
        "value": str(value),
        "status": "resolved" if len(matches) == 1 else "ambiguous" if matches else "not_found",
        "matches": [citation(p).model_dump(mode="json") for p in matches],
    }

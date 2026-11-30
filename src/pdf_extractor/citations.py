"""Validate answer citation IDs against the exact retrieved records."""

import hashlib
import json
import math


def validate_reference(record, citation):
    reference = {k: v for k, v in citation.items() if k != "citation_id"}
    data = json.dumps(
        [record["document_sha256"], record["extraction_id"], reference],
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    )
    expected = "cite:" + hashlib.sha256(data.encode()).hexdigest()[:24]
    if citation["citation_id"] != expected:
        raise ValueError("Citation metadata changed after its ID was generated")


def source_problem(source, pages):
    if source.page is None:
        return None if source.native_ref else "SOURCE_LOCATION_UNAVAILABLE"
    page = pages.get(source.page)
    if page is None:
        return "SOURCE_PAGE_METADATA_MISSING"
    if page.status in {"excluded", "failed"}:
        return "SOURCE_PAGE_NOT_PROCESSED"
    if source.bbox:
        x0, y0, x1, y1 = source.bbox
        if (
            not all(math.isfinite(x) for x in source.bbox)
            or x1 <= x0
            or y1 <= y0
            or x0 < -2
            or y0 < -2
            or x1 > page.width + 2
            or y1 > page.height + 2
        ):
            return "SOURCE_BOX_INVALID"
    return None


def registry(records):
    citations = {}
    chunks = {}
    for record in records:
        for citation in record["citations"]:
            validate_reference(record, citation)
            entry = {
                **citation,
                "extraction_id": record["extraction_id"],
                "retrieval_generation": record["retrieval_generation"],
            }
            existing = citations.get(citation["citation_id"])
            if existing is not None and existing != entry:
                raise ValueError("A citation ID refers to conflicting evidence")
            citations[citation["citation_id"]] = entry
            chunks.setdefault(citation["citation_id"], []).append(record["chunk_id"])
    return [
        {**entry, "supporting_chunk_ids": list(dict.fromkeys(chunks[key]))}
        for key, entry in citations.items()
    ]


def resolve(records, citation_ids):
    """No source URL, page or title is supplied by the answer model.

    Pass only the records actually given to the model. This validates membership
    and known-risk gates; it does not check whether an answer follows the text.
    """
    allowed = {}
    for record in records:
        if record["blocked_for_qa"] or record["record_type"] == "metadata_only":
            continue
        for citation in record["citations"]:
            validate_reference(record, citation)
            key = citation["citation_id"]
            entry = {
                **citation,
                "extraction_id": record["extraction_id"],
                "retrieval_generation": record["retrieval_generation"],
            }
            if key in allowed and allowed[key] != entry:
                raise ValueError("Conflicting citation generations")
            allowed[key] = entry
    resolved = []
    for key in dict.fromkeys(citation_ids):
        if key not in allowed:
            raise ValueError("Unknown or blocked citation ID: " + key)
        entry = allowed[key]
        path = entry["section_path"]
        if path and path[0] == entry["document_title"]:
            path = path[1:]
        section = " > ".join(path)
        context = entry.get("table_caption") or section
        label = entry["document_title"] + (" | " + context if context else "")
        label += " | " + entry["display"]
        resolved.append({**entry, "label": label})
    return resolved

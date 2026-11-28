"""Selected source-reviewed facts and documented counterexamples, not corpus accuracy.

Expected values were read from the original public page images. Matching here
only verifies those selected fields. No full gold transcription is implied.
"""

import json
from pathlib import Path

from pdf_extractor.layout import canonical
from pdf_extractor.models import Result

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results/medtech"


def main():
    manifest = json.loads((OUT / "sources.json").read_text())
    sources = {s["key"]: s for s in manifest if s["key"] != "discovered"}
    results = {}
    checks = []

    def result(key):
        if key not in results:
            source = sources[key]
            path = OUT / "runs" / source["sha256"][:16] / "document.json"
            results[key] = Result.model_validate_json(path.read_text())
        return results[key]

    def record(key, page, challenge, expected, observed, passed, kind="fact"):
        source = sources[key]
        checks.append(
            {
                "id": f"A{len(checks) + 1:03}",
                "source_id": source["id"],
                "key": key,
                "pages": page if isinstance(page, list) else [page],
                "challenge": challenge,
                "expected": expected,
                "observed": observed,
                "status": "pass" if passed else "fail",
                "kind": kind,
                "source_url": source["url"],
                "source_sha256": source["sha256"],
                "method": "Expected fact read from original public page; assertion checks this selected fact only.",
            }
        )

    def cell(key, page, row_key, col, expected, challenge, header=None):
        matches = [
            (t, i, row)
            for t in result(key).table_fragments
            if t.page == page
            for i, row in enumerate(t.rows)
            if row and canonical(row[0]) == row_key and (not header or header in t.headers[col])
        ]
        observed = (
            canonical(matches[0][2][col]) if len(matches) == 1 else f"{len(matches)} matching rows"
        )
        record(key, page, challenge, expected, observed, observed == expected)

    cell("darco", 3, "Preface", 2, "Introduction", "Contents entry remains a data row")
    cell("darco", 3, "Chapter 1", 1, "5-7", "Contents page range")
    cell("darco", 4, "2.7mm", 1, "Full, Short", "Screw option belongs to its diameter")
    cell("darco", 4, "2.7mm", 2, "8mm-34mm", "Length range remains a range")
    cell("darco", 4, "3.5mm", 2, "8mm-60mm", "Correct diameter-to-length association")
    cell("advanta", 21, "Advanta Dx PCR MM (102-1458)", 1, "57.6", "Assay component value")
    cell("advanta", 21, "Advanta Dx FLR (102-1457)", 1, "5.8", "Assay component decimal")
    cell("advanta", 21, "Advanta Dx PCR Water (102-0369)", 1, "51.8", "Assay component value")
    cell("advanta", 21, "Total", 1, "115.2", "Assay table total retained")
    table = next(t for t in result("advanta").table_fragments if t.page == 21)
    record(
        "advanta",
        21,
        "Microlitre unit remains in the column header",
        "μL",
        table.headers[1],
        "μL" in canonical(table.headers[1]),
    )
    cell(
        "ssed_restylane",
        14,
        "Mean (SD)",
        1,
        "2.189 (0.8542)",
        "Mean and standard deviation remain paired",
        "Initial Treatment",
    )
    cell(
        "ssed_restylane",
        14,
        "Mean (SD)",
        3,
        "2.910 (1.2666)",
        "Grouped-header total-volume association",
        "Total Injected Volume",
    )
    cell("ssed_restylane", 14, "Median", 2, "0.750", "Trailing zero and optional treatment column")
    table = next(t for t in result("ssed_molecular").table_fragments if t.page == 30)
    row = next(row for row in table.rows if canonical(row[1]) == "NTRK2")
    record(
        "ssed_molecular",
        30,
        "NTRK2 molecular count",
        "5.93",
        canonical(row[4]),
        canonical(row[4]) == "5.93",
    )
    record(
        "ssed_molecular",
        30,
        "NTRK2 read count stays in a different column",
        "46.67",
        canonical(row[5]),
        canonical(row[5]) == "46.67",
    )
    monitor = next(t for t in result("philips_config").table_fragments if t.page == 42)
    expected = ["Arrhythmia", "x", "x", "On", "On", "Off", "Off", "Off", "Off", "On"]
    record(
        "philips_config",
        42,
        "Merged profile settings follow drawn cell spans",
        expected,
        monitor.rows[0],
        monitor.rows[0] == expected,
    )
    record(
        "philips_config",
        42,
        "Header includes model group and adult profile",
        "MP2/X2 / Profile Adult",
        monitor.headers[3],
        "MP2/X2 / Profile Adult" in monitor.headers[3],
    )
    record(
        "philips_config",
        42,
        "Original model cells retained after span repair",
        True,
        bool(monitor.parser_cells),
        bool(monitor.parser_cells),
        "provenance",
    )
    cell("philips_config", 42, "VTach HR", 3, "100", "Adult profile value under nested header")
    cell("philips_config", 42, "VTach HR", 4, "120", "Paediatric profile differs from adult")
    cell("philips_config", 42, "VTach HR", 5, "150", "Neonatal profile differs from adult")
    cryo = next(
        t for t in result("cryo_ifu").table_fragments if t.page == 4 and "Handle Color" in t.headers
    )
    row = next(
        row
        for row in cryo.rows
        if canonical(row[0]) == "IceSeed Cryoablation Needle 1.5"
        and canonical(row[1]) == "Straight"
    )
    record(
        "cryo_ifu",
        4,
        "Needle length in a two-column IFU",
        "175 mm",
        canonical(row[2]),
        canonical(row[2]) == "175 mm",
    )
    record(
        "cryo_ifu",
        4,
        "Needle colour belongs to the same row",
        "Black",
        canonical(row[3]),
        canonical(row[3]) == "Black",
    )
    blocks = [
        b
        for b in result("cryo_ifu").blocks
        if b.active and not b.furniture and any(s.page == 4 for s in b.sources)
    ]
    names = [canonical(b.raw_text) for b in blocks]
    ordered = names.index("Materials") < names.index("Operating Principle")
    record(
        "cryo_ifu",
        4,
        "Left-column section precedes right-column section",
        True,
        ordered,
        ordered,
        "reading_order",
    )
    lisa = result("lisa_sscp")
    cell(
        "lisa_sscp",
        4,
        "Manufacturer Name",
        1,
        "Backbone",
        "First key/value field remains data rather than a column heading",
    )
    joined = next(
        (t for t in lisa.tables if len(t.fragment_ids) == 2 and "Basic UDI-DI" in t.headers), None
    )
    record(
        "lisa_sscp",
        [4, 5],
        "UDI table continuation assembled across pages",
        True,
        bool(joined),
        joined is not None,
        "continuation",
    )
    if joined:
        index = next(i for i, row in enumerate(joined.rows) if canonical(row[0]) == "BB-LISA-1-108")
        record(
            "lisa_sscp",
            5,
            "Continued row retains its device identifier",
            "376024863LISA106G5",
            canonical(joined.rows[index][2]),
            canonical(joined.rows[index][2]) == "376024863LISA106G5",
        )
        cells = {c.id: c for t in lisa.table_fragments for c in t.cells}
        pages = sorted(
            {s.page for cid in joined.row_cell_ids[index][2] for s in cells[cid].sources}
        )
        record(
            "lisa_sscp",
            5,
            "Joined cell still cites physical page 5",
            [5],
            pages,
            pages == [5],
            "provenance",
        )
    linked = any(
        any(s.page == 7 for s in next(b for b in lisa.blocks if b.id == link["from"]).sources)
        and any(s.page == 8 for s in next(b for b in lisa.blocks if b.id == link["to"]).sources)
        for link in lisa.paragraph_links
    )
    record(
        "lisa_sscp",
        [7, 8],
        "Paragraph continuation link retains both original blocks",
        True,
        linked,
        linked,
        "continuation",
    )
    protocol = result("protocol_predict")
    paragraph = next(
        b
        for b in protocol.blocks
        if b.active and any(s.page == 9 for s in b.sources) and "As DRG" in b.raw_text
    )
    path = [canonical(x) for x in paragraph.section_path]
    record(
        "protocol_predict",
        [8, 9],
        "Subsection scope survives an eight-page parser batch boundary",
        "1.4 Rational",
        path,
        "1.4 Rational" in path,
        "hierarchy",
    )
    corrected = [
        canonical(b.raw_text)
        for b in protocol.blocks
        if b.kind == "section_header"
        and any(s.page == 25 for s in b.sources)
        and canonical(b.raw_text).startswith("11.3")
    ]
    record(
        "protocol_predict",
        25,
        "Visible heading recovered through rendered OCR routing",
        "11.3 Annual progress report",
        corrected,
        "11.3 Annual progress report" in corrected,
        "hierarchy",
    )
    certificate = result("iso_certificate")
    text = canonical(
        " ".join(b.raw_text for b in certificate.blocks if any(s.page == 1 for s in b.sources))
    )
    for expected, challenge in [
        ("2090418", "Certificate identifier"),
        ("1 July 2027", "Certificate expiry date"),
        ("16 March 2026", "Certificate effective date"),
    ]:
        record(
            "iso_certificate",
            1,
            challenge,
            expected,
            expected if expected in text else "not found",
            expected in text,
        )
    scan = result("powerpro2_doc")
    text = canonical(
        " ".join(c.raw_text for t in scan.table_fragments if t.page == 1 for c in t.cells)
    )
    record(
        "powerpro2_doc",
        1,
        "Scanned declaration document identifier",
        "M0000004885",
        "M0000004885" if "M0000004885" in text else "not found",
        "M0000004885" in text,
    )
    # Counterexamples stay visible and are not counted as successful extraction.
    unresolved = [
        {
            "source_id": sources["darco"]["id"],
            "key": "darco",
            "pages": [2],
            "issue": "Cover title text was detected as a small one-column table. This is a layout false positive, retained with an ambiguity finding.",
            "status": "unresolved_false_positive",
            "detector": "TABLE_OR_TITLE_AMBIGUOUS",
        },
        {
            "source_id": sources["advanta"]["id"],
            "key": "advanta",
            "pages": [21],
            "issue": "Table 5 is not reconstructed as a structured table despite near-complete text coverage.",
            "status": "unresolved_extraction_error",
            "detector": "UNRESOLVED_TABLE_CAPTION",
        },
        {
            "source_id": sources["darco"]["id"],
            "key": "darco",
            "pages": [4],
            "issue": "Short/long screw alternatives are flattened inside cells; paired subrow semantics remain unverified.",
            "status": "unresolved_relationship",
            "detector": "TABLE_SUBROW_ALIGNMENT_UNVERIFIED",
        },
        {
            "source_id": sources["iso_certificate"]["id"],
            "key": "iso_certificate",
            "pages": [1],
            "issue": "Decorative background contributes extraneous OCR text. Selected certificate fields match; complete text precision is not established.",
            "status": "unresolved_extra_text",
            "detector": "OCR_TEXT_DISAGREEMENT",
        },
        {
            "source_id": sources["knee_prices"]["id"],
            "key": "knee_prices",
            "pages": [1, 2],
            "issue": "Very dense price schedule disagrees with the native drawn grid; row and column associations require review.",
            "status": "unresolved_table_structure",
            "detector": "TABLE_VECTOR_GRID_DISAGREEMENT",
        },
        {
            "source_id": sources["mdcg_work"]["id"],
            "key": "mdcg_work",
            "pages": [1, 2, 3, 4, 5, 6],
            "issue": "Headerless continuation fragments and internal group headings remain candidates rather than one certified logical table.",
            "status": "unresolved_continuation",
            "detector": "POSSIBLE_TABLE_CONTINUATION",
        },
    ]
    payload = {
        "scope": "Selected source-reviewed facts only. This is not overall extraction accuracy.",
        "checks": checks,
        "known_unresolved": unresolved,
        "facts_passed": sum(x["status"] == "pass" for x in checks),
        "facts_total": len(checks),
    }
    (OUT / "manual_checks.json").write_text(json.dumps(payload, indent=2))
    print(
        payload["facts_passed"],
        "of",
        payload["facts_total"],
        "selected assertions;",
        len(unresolved),
        "known unresolved cases",
    )
    for check in checks:
        if check["status"] != "pass":
            print("FAILED", check["id"], check["challenge"], check["observed"])


if __name__ == "__main__":
    main()

"""Document an open-ended failure catalogue with honest, per-pattern evidence."""

import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if __package__ in {None, ""}:
    sys.path.insert(0, str(ROOT))

from benchmarks.corner_cases.catalogue import (  # noqa: E402
    ADDITIONS,
    BASE_COMMIT,
    GROUP_ACCEPTANCE,
    SCENARIOS,
    UPDATES,
)

# status, representative source key, challenge, current handling or boundary
CASES = {
    "Input and representation": [
        (
            "source_observed",
            "darco",
            "Born-digital PDF",
            "Native evidence and structured layout parsing.",
        ),
        (
            "spot_checked",
            "powerpro2_doc",
            "Image-only scanned PDF",
            "Rendered OCR; selected identifier checked against source.",
        ),
        (
            "source_observed",
            "iso_certificate",
            "Native text over a large decorative background",
            "Independent OCR disagreement; extra OCR text remains a known problem.",
        ),
        (
            "source_observed",
            "protocol_predict",
            "Document mixing visible content and black bands",
            "Dark-band review hint; no inference of blacked-out content.",
        ),
        (
            "source_observed",
            "licence_fee",
            "XFA placeholder page",
            "Embedded XML recovery, explicitly partial.",
        ),
        (
            "not_validated",
            "",
            "Encrypted PDF with a correct password",
            "Password path implemented; no public password fixture used.",
        ),
        (
            "not_validated",
            "",
            "Encrypted PDF with missing or wrong password",
            "Explicit password-required error; not public-corpus tested.",
        ),
        (
            "not_validated",
            "",
            "Corrupt xref or truncated object stream",
            "Reader errors and repaired-file warning; no damaged public source benchmark.",
        ),
        (
            "not_validated",
            "",
            "Damaged but reader-repairable PDF",
            "Repair status reported; cannot certify recovered objects.",
        ),
        (
            "not_validated",
            "",
            "Embedded PDF portfolio or attachments",
            "Attachment count reported; no recursive parsing.",
        ),
        (
            "not_validated",
            "",
            "Optional content layers",
            "Layer existence reported; visibility-dependent content needs review.",
        ),
        (
            "not_validated",
            "",
            "Tagged PDF logical structure conflicts with visible layout",
            "Not a validated tag-tree fidelity implementation.",
        ),
        (
            "not_validated",
            "",
            "Native DOCX headings and tables",
            "Docling adapter implemented; this corpus contains only public PDFs.",
        ),
        ("not_validated", "", "Legacy binary DOC", "LibreOffice required; not executed here."),
        (
            "unit_only",
            "",
            "Empty or unsupported upload",
            "HTTP input validation checked without generating a PDF.",
        ),
        (
            "unit_only",
            "",
            "Malformed or excessive table dimensions",
            "Allocation bound and original-cell retention checked with model objects.",
        ),
    ],
    "Page layout and reading order": [
        (
            "source_observed",
            "protocol_predict",
            "Single-column narrative",
            "Page-local layout with document-wide section state.",
        ),
        (
            "spot_checked",
            "cryo_ifu",
            "Two-column text with tables and figures",
            "Selected left-before-right ordering checked on page 4.",
        ),
        (
            "not_validated",
            "",
            "Three or more interleaved text columns",
            "Recursive gutter logic exists; no independent public gold check.",
        ),
        (
            "source_observed",
            "mdcg_work",
            "Landscape tabular pages",
            "Displayed page geometry retained.",
        ),
        (
            "not_validated",
            "",
            "Mixed page sizes in one file",
            "Each page carries its own size; no separate gold case.",
        ),
        (
            "not_validated",
            "",
            "Rotated native pages",
            "Rotation mapping implemented; no public gold case in this run.",
        ),
        (
            "not_validated",
            "",
            "Rotated scanned text",
            "OCR routing; independent quality may flag failure; no public gold case.",
        ),
        (
            "not_validated",
            "",
            "Skewed or warped scans",
            "No certified deskew or dewarping implementation.",
        ),
        (
            "not_validated",
            "",
            "CropBox differs from MediaBox",
            "Reader display geometry used; no public gold coordinate test.",
        ),
        (
            "source_observed",
            "cryo_ifu",
            "Figure inserted into a text column",
            "Retained source crop; chart semantics remain unverified.",
        ),
        (
            "source_observed",
            "philips_config",
            "Full-width table among text",
            "Spanning bands preserved while ordering column regions.",
        ),
        (
            "not_validated",
            "",
            "Sidebar or floating callout overlaps body",
            "Geometric ordering can be ambiguous; no certified relation graph.",
        ),
        (
            "source_observed",
            "cryo_ifu",
            "Vertical marginal text or printer marks",
            "Retained source; may be excluded as furniture imperfectly.",
        ),
        (
            "source_observed",
            "iso_certificate",
            "Background graphics resemble characters",
            "Known extra-text defect; source review required.",
        ),
        (
            "source_observed",
            "darco",
            "Large blank gaps",
            "Blank space does not itself create a section.",
        ),
        (
            "not_validated",
            "",
            "Overlapping text layers or exact duplicate glyphs",
            "Not exhaustively deduplicated; underlying page evidence retained.",
        ),
    ],
    "Headings and document scope": [
        (
            "spot_checked",
            "lisa_sscp",
            "Numbered section and subsection paths",
            "Selected table inherits the 1.3 heading scope.",
        ),
        (
            "source_observed",
            "ssed_restylane",
            "Roman-numbered sections",
            "Parser levels and outline hints; complete hierarchy not gold-scored.",
        ),
        (
            "source_observed",
            "darco",
            "Unnumbered styled headings",
            "Model heading classification and hierarchy stage enabled.",
        ),
        (
            "spot_checked",
            "protocol_predict",
            "Section continuing across parser batches",
            "Subsection 1.4 on physical pages 8 and 9 checked.",
        ),
        (
            "source_observed",
            "lisa_sscp",
            "Section continues over several physical pages",
            "Global state persists until another heading; arbitrary parentage still unverified.",
        ),
        (
            "unit_only",
            "",
            "Forty-page uninterrupted section state",
            "State logic tested using model objects, not generated PDFs.",
        ),
        (
            "unit_only",
            "",
            "Excluded pages may contain missing headings",
            "Context reset at unprocessed gaps; no invented parent continuity.",
        ),
        (
            "spot_checked",
            "darco",
            "Table of contents mistaken for header rows",
            "Contents entries retained after role repair.",
        ),
        (
            "source_observed",
            "philips_config",
            "Running header resembles a section title",
            "Repeated margin text and parser furniture labels suppressed.",
        ),
        (
            "spot_checked",
            "protocol_predict",
            "Visible heading partially lost to OCR",
            "The specific Annual-progress heading was recovered through rendered OCR routing and source checked.",
        ),
        (
            "unresolved",
            "pmcf_evaluation",
            "Section label inside a form grid",
            "Preserved cell plus warning; nested scope not automatically reconstructed.",
        ),
        (
            "not_validated",
            "",
            "Two independent numbering schemes restart",
            "No certified semantic disambiguation across appendices.",
        ),
        (
            "not_validated",
            "",
            "Heading implied by meaning without typographic cues",
            "No general semantic heading oracle.",
        ),
        (
            "not_validated",
            "",
            "PDF bookmark points to the wrong visible heading",
            "Exact-title outline hints only; bad bookmarks can still mislead.",
        ),
        (
            "source_observed",
            "lisa_sscp",
            "Heading depth skips a level",
            "A warning exposes missing parent levels; no fabricated heading title.",
        ),
        (
            "spot_checked",
            "lisa_sscp",
            "Paragraph continues across page break",
            "Pages 7 and 8 linked without replacing original blocks.",
        ),
    ],
    "Tables and relationships": [
        (
            "unresolved",
            "darco",
            "Cover title mistaken for a small one-column table",
            "Title/table ambiguity is flagged; the source cells are retained rather than silently deleted.",
        ),
        (
            "spot_checked",
            "advanta",
            "Simple component/value table",
            "Selected decimal values and total checked.",
        ),
        (
            "spot_checked",
            "ssed_restylane",
            "Nested grouped column headers",
            "Selected mean/SD cells and header associations checked.",
        ),
        (
            "spot_checked",
            "philips_config",
            "Merged cells spanning multiple columns",
            "Drawn-grid agreement repairs selected profile settings.",
        ),
        (
            "source_observed",
            "philips_config",
            "Row-spanning header cells",
            "Native vector-grid spans retained where dimensions and text agree.",
        ),
        (
            "spot_checked",
            "lisa_sscp",
            "Repeated headers across adjacent pages",
            "A specific UDI continuation assembled with per-cell source pages.",
        ),
        (
            "unresolved",
            "mdcg_work",
            "Continuation without repeated headers",
            "Aligned fragments flagged; automatic merge withheld.",
        ),
        (
            "unresolved",
            "knee_prices",
            "Very dense multi-page fourteen-column schedule",
            "Layout and vector grid disagree; affected chunks blocked for Q/A.",
        ),
        (
            "unresolved",
            "advanta",
            "Watermark prevents table structure detection",
            "Table 5 omission flagged even though text coverage is high.",
        ),
        (
            "unresolved",
            "darco",
            "Multiple options or subrows flattened in one cell",
            "Short/long alternatives flagged; pair mapping remains unverified.",
        ),
        (
            "source_observed",
            "pmcf_evaluation",
            "Blank form grid with no recovered cells",
            "Source region retained as a finding, not an empty logical data table.",
        ),
        (
            "source_observed",
            "canada_doc",
            "Header-only form awaiting user values",
            "No values invented for blank fields.",
        ),
        (
            "source_observed",
            "lisa_sscp",
            "Key/value grid misclassified as column headers",
            "Generic model header roles can be wrong; complete form semantics unverified.",
        ),
        (
            "source_observed",
            "ssed_molecular",
            "Long identifiers wrapped over several lines",
            "Raw strings and cell evidence retained; full identifier precision not scored.",
        ),
        (
            "source_observed",
            "cryo_ifu",
            "More than one table on a page",
            "Separate fragment identities and source boxes.",
        ),
        (
            "source_observed",
            "cryo_ifu",
            "Table embedded within a figure or diagram",
            "Source crop retained; model may use figure caption for the table region.",
        ),
        (
            "not_validated",
            "",
            "Horizontal panels with repeated row keys",
            "Key-based assembly implemented; no public source gold case.",
        ),
        (
            "not_validated",
            "",
            "Row split across a page boundary",
            "Blank-key ambiguity flags review; general row stitching not implemented.",
        ),
        (
            "not_validated",
            "",
            "Nested table inside a table cell",
            "Not a certified nested-table representation.",
        ),
        (
            "not_validated",
            "",
            "Continuation after an intervening full-page image",
            "Explicit continued marker required; not public gold-tested.",
        ),
        (
            "not_validated",
            "",
            "A second table reuses the same caption number",
            "Caption, scope and gap checks reduce joins; no universal guarantee.",
        ),
        (
            "not_validated",
            "",
            "Borderless table indistinguishable from columns of prose",
            "Learned table detection; vector fallback cannot establish its grid.",
        ),
        (
            "source_observed",
            "mdcg_work",
            "Internal group heading spans an entire table",
            "Preserved as source cells; row role may remain ambiguous.",
        ),
        (
            "not_validated",
            "",
            "Table changes schema halfway through continuation",
            "Schema conflict finding withholds merge.",
        ),
        (
            "unit_only",
            "",
            "Invalid spans and overlapping grid positions",
            "Error findings retain original cells; model-object tests.",
        ),
    ],
    "Text, values and OCR": [
        (
            "spot_checked",
            "advanta",
            "Decimal values with units in a header",
            "Selected values and microlitre header retained.",
        ),
        (
            "spot_checked",
            "ssed_restylane",
            "Trailing zero and mean/SD pairs",
            "Selected exact source strings checked.",
        ),
        (
            "unit_only",
            "",
            "Negative signs versus typographic minus",
            "Explicit numeric parser and source strings; no float coercion.",
        ),
        (
            "unit_only",
            "",
            "Missing dash versus numeric zero",
            "Missing remains distinct from zero.",
        ),
        (
            "unit_only",
            "",
            "Locale-ambiguous numbers",
            "Ambiguous commas/decimals rejected by numeric conversion.",
        ),
        (
            "unit_only",
            "",
            "Inequalities, ranges and unit-bearing strings",
            "Raw strings retained; simple numeric coercion rejects them.",
        ),
        (
            "source_observed",
            "knee_prices",
            "Spaces inside a printed number",
            "Raw evidence retained; strict conversion refuses ambiguous spacing.",
        ),
        (
            "source_observed",
            "lisa_sscp",
            "Percentage, comparator and confidence range in one cell",
            "Text retained; no certified semantic decomposition.",
        ),
        (
            "source_observed",
            "cryo_ifu",
            "Degree symbols and symbol labels",
            "Original text and source crop retained.",
        ),
        (
            "source_observed",
            "ssed_molecular",
            "Scientific gene and variant identifiers",
            "Selected columns checked, complete transcription not established.",
        ),
        (
            "source_observed",
            "implant_card",
            "Multiple languages in one document",
            "Raw text retained without translation; language hints are heuristic.",
        ),
        (
            "not_validated",
            "",
            "Non-English scans without language packs",
            "English OCR cannot certify them; install appropriate packs.",
        ),
        (
            "not_validated",
            "",
            "Tiny, blurred or severely compressed print",
            "Quality diagnostics may flag it; no comprehensive public gold corpus.",
        ),
        (
            "not_validated",
            "",
            "Handwritten values or signature transcription",
            "Source crop only; handwriting and identity are unverified.",
        ),
        (
            "source_observed",
            "powerpro2_doc",
            "Handwritten signature on an otherwise typed form",
            "Retained visually, never treated as verified identity or transcription.",
        ),
        (
            "not_validated",
            "",
            "Correct alphabet but wrong native character mapping",
            "Can evade bad-character tests; rendered comparison is imperfect.",
        ),
    ],
    "Evidence and operational limits": [
        (
            "spot_checked",
            "lisa_sscp",
            "Cell still points to page 5 after merging",
            "Explicit original source-page assertion and browser inspection.",
        ),
        (
            "source_observed",
            "protocol_predict",
            "Printed pagination differs from physical page count",
            "Citations use physical pages; printed numbers are source text.",
        ),
        (
            "source_observed",
            "advanta",
            "Document is marked revoked or outdated",
            "Source text preserved; corpus membership is not a clinical-use endorsement.",
        ),
        (
            "source_observed",
            "iso_certificate",
            "Document version and certificate dates",
            "Source hashes prevent silent replacement; selected dates checked.",
        ),
        (
            "source_observed",
            "licence_fee",
            "Conditional XFA visibility and computed fields",
            "Explicit partial mode; calculations and hidden branches not executed.",
        ),
        (
            "source_observed",
            "licence_fee",
            "XFA contains base64 images and scripts",
            "Only text-bearing fields and dataset leaves read; image/script execution excluded.",
        ),
        (
            "not_validated",
            "",
            "AcroForm checkboxes with off or hidden states",
            "Widget values exposed where supplied; all state semantics not gold-tested.",
        ),
        (
            "not_validated",
            "",
            "PDF annotations affect interpretation",
            "Annotation content preserved; no complete editorial relationship graph.",
        ),
        (
            "source_observed",
            "cryo_ifu",
            "Chart or isotherm values embedded in graphics",
            "Crop and labels retained; scientific meaning not extracted as certified data.",
        ),
        (
            "not_validated",
            "",
            "Equation, chemical structure or reaction diagram",
            "No certified formula or chemical-semantic extraction.",
        ),
        (
            "unit_only",
            "",
            "Document-wide source digest integrity",
            "Every downloaded public PDF checked against its recorded SHA-256.",
        ),
        (
            "unit_only",
            "",
            "Upload, source preview and portable exports",
            "API exercised with an actual public PDF.",
        ),
        (
            "unit_only",
            "",
            "Reviewer status survives reload and export",
            "Persistence checked through the API and browser.",
        ),
        (
            "source_observed",
            "advanta",
            "High token recall hides a structural failure",
            "Documented counterexample: complete-looking text without Table 5 structure.",
        ),
        (
            "not_validated",
            "",
            "A thousand pages of full learned OCR/layout extraction",
            "Bounded batches are implemented; this scale is not claimed as tested.",
        ),
        (
            "not_validated",
            "",
            "All private templates and every future corner-case combination",
            "Public proxies cannot establish this coverage or universal accuracy.",
        ),
    ],
}


def build_rows(root=ROOT):
    """Preserve original IDs/statuses and add scoped current evidence, not passes."""
    manifest = json.loads((root / "results/medtech/sources.json").read_text())
    sources = {s["key"]: s for s in manifest if s["key"] != "discovered"}
    rows = []
    for group, cases in CASES.items():
        for status, key, challenge, handling in cases:
            source = sources.get(key)
            rows.append(
                {
                    "id": f"C{len(rows) + 1:03}",
                    "group": group,
                    "status": status,
                    "challenge": challenge,
                    "handling": handling,
                    "source_id": source["id"] if source else None,
                    "source_url": source["url"] if source else None,
                    "legacy_status": status,
                    "priority": "P1" if group == "Input and representation" else "P0",
                    "acceptance": GROUP_ACCEPTANCE[group],
                    "acceptance_evaluated": False,
                    "evidence": ["results/medtech/manual_checks.json"]
                    if status == "spot_checked"
                    else ["TEST_REPORT.md"]
                    if status == "unit_only"
                    else ["results/medtech/sources.json"]
                    if source
                    else [],
                }
            )
    for group, priority, cases in ADDITIONS:
        for challenge, acceptance in cases:
            rows.append(
                {
                    "id": f"C{len(rows) + 1:03}",
                    "group": group,
                    "priority": priority,
                    "challenge": challenge,
                    "acceptance": acceptance,
                    "acceptance_evaluated": False,
                    "status": "not_validated",
                    "handling": "Required acceptance is defined; no new original-document test is claimed.",
                    "source_id": None,
                    "source_url": None,
                    "evidence": [],
                }
            )
    by_id = {row["id"]: row for row in rows}
    by_source_id = {source["id"]: source for source in sources.values()}
    for identifier, update in UPDATES.items():
        by_id[identifier].update(update)
        source = by_source_id.get(update.get("source_id"))
        if source:
            by_id[identifier]["source_url"] = source["url"]
    return rows


def audit(root=ROOT):
    rows = build_rows(root)
    paths = sorted({path for row in rows for path in row["evidence"]})
    missing = [path for path in paths if not (root / path).is_file()]
    if missing:
        raise ValueError("Missing audit evidence: " + ", ".join(missing))
    evidence = {path: hashlib.sha256((root / path).read_bytes()).hexdigest() for path in paths}
    return {
        "schema": "corner-case-audit-1.0",
        "audited_application_commit": BASE_COMMIT,
        "scope": "Evidence audit and acceptance plan, no new PDF extraction run",
        "case_count": len(rows),
        "legacy_status_counts": dict(
            Counter(row["legacy_status"] for row in rows if "legacy_status" in row)
        ),
        "current_evidence_state_counts": dict(Counter(row["status"] for row in rows)),
        "full_pattern_acceptance_completed": 0,
        "accuracy_claim": False,
        "exhaustive_claim": False,
        "evidence_file_sha256": evidence,
        "cases": rows,
        "compound_scenarios": [
            {
                "id": id,
                "challenge": title,
                "case_ids": cases,
                "status": "not_validated",
                "source_sha256": None,
                "acceptance": "An original public PDF must exhibit every listed factor. Independently annotate critical text, relations, values, scope and citations. A simple-case pass is not a compound-case pass.",
            }
            for id, title, cases in SCENARIOS
        ],
    }


def main():
    result = audit()
    rows = result["cases"]
    output = ROOT / "benchmarks/corner_cases"
    output.mkdir(parents=True, exist_ok=True)
    (output / "coverage.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    (output / "summary.json").write_text(
        json.dumps(
            {
                key: value
                for key, value in result.items()
                if key not in {"cases", "evidence_file_sha256"}
            },
            indent=2,
            ensure_ascii=False,
        )
        + "\n"
    )
    lines = [
        "# Corner-case catalogue",
        "",
        f"Current audit: {len(rows)} named patterns plus {len(result['compound_scenarios'])} explicitly untested compound scenarios. This is an open-ended risk register, not passing tests or an exhaustive list of possible PDFs.",
        "",
        "Evidence was audited against application commit `"
        + BASE_COMMIT
        + "`. No new PDF extraction was performed in this audit. The historical MedTech snapshot under `results/medtech/coverage.json` is preserved separately.",
        "",
        "**Spot checked** means selected source facts or specifically scoped geometry/Office assertions, not the full pattern. **Source observed** means presence only. **Unit only** retains the historical label for software/API evidence. **Unresolved** includes known primary failures even if a reviewed alternative corrected one source. **Not validated** remains untested. Every full-pattern acceptance criterion below still requires broader original-source validation.",
        "",
        "P0 cases can silently change a fact, relationship, qualifier, scope or citation. P1 cases focus on availability or explicitly unsupported content. Priority is a proposed engineering order, not severity measured in a benchmark.",
        "",
        "See [the validation plan](docs/CORNER_CASE_VALIDATION_PLAN.md) for priorities, metrics, original-source requirements and compound testing. Machine-readable rows and evidence digests are in [coverage.json](benchmarks/corner_cases/coverage.json).",
        "",
    ]
    for group in dict.fromkeys(row["group"] for row in rows):
        lines.extend(
            [
                "## " + group,
                "",
                "| ID | Priority | Challenge | Evidence state | Current boundary | Required acceptance |",
                "| --- | --- | --- | --- | --- | --- |",
            ]
        )
        for row in rows:
            if row["group"] == group:
                state = row["status"].replace("_", " ") + (
                    "; " + row["source_id"] if row["source_id"] else ""
                )
                lines.append(
                    f"| {row['id']} | {row['priority']} | {row['challenge']} | {state} | {row['handling']} | {row['acceptance']} |"
                )
        lines.append("")
    lines.extend(
        [
            "## Compound scenarios",
            "",
            "Each scenario below is unvalidated. Passing its ingredients separately does not pass the combination.",
            "",
        ]
    )
    for scenario in result["compound_scenarios"]:
        lines.append(
            f"- {scenario['id']}: {scenario['challenge']} ({', '.join(scenario['case_ids'])})."
        )
    (ROOT / "CORNER_CASES.md").write_text("\n".join(lines) + "\n")
    print(len(rows), "catalogued patterns; evidence audit, not new extraction tests")
    print(result["current_evidence_state_counts"])


if __name__ == "__main__":
    main()

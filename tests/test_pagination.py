"""Page identity and numbering rules use model objects, never generated PDFs."""

import csv
import io
import json
import zipfile

import pytest
from pydantic import ValidationError

from pdf_extractor import chunking, exports, page_labels, pagination
from pdf_extractor.models import Block, Options, Page, PageNumbering, Result, Source


def page(number, *texts, label="", y=775):
    p = Page(page=number, width=600, height=800, label=label)
    lines = [{"text": t, "bbox": [270, y, 330, y + 10]} for t in texts]
    p.numbering = PageNumbering(status="not_detected", candidates=pagination.candidates(p, lines))
    return p


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("0", ("decimal", "", 0)),
        ("007", ("decimal", "", 7)),
        ("iv", ("roman", "", 4)),
        ("XIV", ("roman", "", 14)),
        ("A-12", ("prefixed_decimal", "A-", 12)),
        ("2-4", ("prefixed_decimal", "2-", 4)),
    ],
)
def test_supported_printed_formats(raw, expected):
    assert pagination.parse_label(raw) == expected


@pytest.mark.parametrize("raw", ["2026/11/27", "1.2", "1 mg", "IVX", "Copyright 2026"])
def test_dates_values_and_invalid_roman_are_not_labels(raw):
    assert pagination.parse_label(raw) is None


def test_physical_fields_are_derived_and_labels_do_not_change_them():
    p = page(12, "Page 9", label="A-3")
    pagination.reconcile([p])
    payload = p.model_dump()
    assert (payload["physical_page"], payload["physical_index"], payload["pdf_label"]) == (
        12,
        11,
        "A-3",
    )
    assert Page.model_validate(payload).page == 12
    assert pagination.citation(p).printed_label == "9"
    with pytest.raises(ValidationError):
        Source(page=0)


def test_explicit_total_and_metadata_conflict_are_kept_separate():
    p = page(12, "Page 9 of 20", label="12")
    findings, _ = pagination.reconcile([p])
    assert p.numbering.selected.label == "9"
    assert p.numbering.selected.total == 20
    assert p.numbering.pdf_label_agrees is False
    assert any(f.code == "PDF_PRINTED_PAGE_LABEL_MISMATCH" for f in findings)
    assert pagination.citation(p).physical_page == 12


def test_two_supported_numbers_remain_ambiguous():
    p = page(5, "Page 1 of 20", "Page 7 of 30")
    findings, _ = pagination.reconcile([p])
    assert p.numbering.status == "ambiguous" and p.numbering.selected is None
    assert any(f.code == "PRINTED_PAGE_NUMBER_AMBIGUOUS" for f in findings)
    assert pagination.resolve([p], "printed_label", "1")["status"] == "not_found"


def test_bare_footers_need_sequence_evidence_and_allow_mirrored_positions():
    pages = [page(i, str(i + 10)) for i in range(1, 4)]
    for i, p in enumerate(pages):
        p.numbering.candidates[0].source.bbox = (
            (20, 775, 40, 785) if i % 2 else (560, 775, 580, 785)
        )
    pagination.reconcile(pages)
    assert [p.numbering.selected.label for p in pages] == ["11", "12", "13"]
    isolated = page(1, "2026")
    pagination.reconcile([isolated])
    assert isolated.numbering.status == "candidate" and isolated.numbering.selected is None


def test_body_numbers_and_contents_references_are_not_footer_candidates():
    p = page(1)
    assert pagination.candidates(p, [{"text": "Page 23", "bbox": [20, 300, 70, 310]}]) == []
    p = page(1, "Introduction ............... 23")
    pagination.reconcile([p])
    assert p.numbering.selected is None


def test_page_cross_references_near_the_margin_do_not_compete_with_the_folio():
    p = page(44, "44", '(See "Configuring Alarm Recordings" on page 101)', label="44")
    findings, _ = pagination.reconcile([p])
    assert p.numbering.selected.label == "44"
    assert all(c.label != "101" for c in p.numbering.candidates)
    assert not any(f.code == "PRINTED_PAGE_NUMBER_AMBIGUOUS" for f in findings)


def test_changing_total_is_reported_without_changing_physical_positions():
    pages = [page(1, "Page 1 of 2"), page(2, "Page 2 of 3")]
    findings, _ = pagination.reconcile(pages)
    assert any(f.code == "PRINTED_PAGE_TOTAL_CHANGED" for f in findings)
    assert [p.page for p in pages] == [1, 2]


def test_assay_fraction_does_not_compete_with_a_corroborated_page_number():
    pages = [page(7, "7"), page(8, "8", "0/3"), page(9, "9")]
    pagination.reconcile(pages)
    assert pages[1].numbering.selected.label == "8"
    pages = [page(i, f"{i}/3") for i in range(1, 4)]
    pagination.reconcile(pages)
    assert [p.numbering.selected.label for p in pages] == ["1", "2", "3"]


def test_split_page_marker_and_number_are_rejoined_with_evidence_box():
    p = page(2)
    lines = [
        {"text": "Page", "bbox": [270, 775, 300, 785]},
        {"text": "2", "bbox": [305, 775, 315, 785]},
    ]
    p.numbering.candidates = pagination.candidates(p, lines)
    pagination.reconcile([p])
    assert p.numbering.selected.label == "2"
    assert p.numbering.selected.source.bbox == (270, 775, 315, 785)


def test_missing_labels_are_not_filled_and_restarts_return_every_match():
    pages = [page(1, "Page 1"), page(2), page(3, "Page 1"), page(4, "Page 2")]
    findings, segments = pagination.reconcile(pages)
    assert pages[1].numbering.selected is None
    answer = pagination.resolve(pages, "printed_label", "1")
    assert answer["status"] == "ambiguous"
    assert [x["physical_page"] for x in answer["matches"]] == [1, 3]
    assert any(f.code == "PRINTED_PAGE_LABEL_DUPLICATE" for f in findings)
    assert segments[0]["physical_pages"] == [1]


def test_contiguous_restart_gap_and_roman_transition_have_distinct_events():
    pages = [
        page(1, "Page i"),
        page(2, "Page ii"),
        page(3, "Page 1"),
        page(4, "Page 3"),
        page(5, "Page 1"),
    ]
    findings, segments = pagination.reconcile(pages)
    codes = [f.code for f in findings]
    assert codes.count("PRINTED_PAGE_NUMBER_GAP") == 1
    assert codes.count("PRINTED_PAGE_NUMBER_RESTART") == 1
    assert segments[0]["scheme"] == "roman"


def test_position_change_does_not_report_a_number_gap():
    pages = [page(1, "Page 1"), page(2, "Page 2", y=20)]
    findings, segments = pagination.reconcile(pages)
    assert not any(f.code == "PRINTED_PAGE_NUMBER_GAP" for f in findings)
    assert len(segments) == 1


def test_invalid_total_and_unreliable_ocr_do_not_become_observed():
    p = page(1, "Page 9 of 2")
    findings, _ = pagination.reconcile([p])
    assert p.numbering.selected is None
    assert any(f.code == "PRINTED_PAGE_TOTAL_INVALID" for f in findings)
    p = page(1)
    p.numbering.candidates = pagination.candidates(
        p, [{"text": "Page 1", "bbox": [270, 775, 330, 785], "confidence": 40}], "rendered_ocr"
    )
    pagination.reconcile([p])
    assert p.numbering.selected is None


def test_hidden_native_text_cannot_certify_a_visible_printed_number():
    p = page(1, label="1")
    p.invisible_text = True
    p.numbering.candidates = pagination.candidates(
        p, [{"text": "Page 1", "bbox": [270, 775, 330, 785]}]
    )
    pagination.reconcile([p])
    assert p.numbering.selected is None


def test_reference_lookup_requires_namespace_and_never_returns_first_duplicate():
    pages = [page(1, label="A-1"), page(2, label="A-1")]
    assert pagination.resolve(pages, "pdf_label", "A-1")["status"] == "ambiguous"
    assert pagination.resolve(pages, "physical_index", "0")["matches"][0]["physical_page"] == 1
    assert pagination.resolve(pages, "physical_page", "2")["matches"][0]["physical_index"] == 1
    for kind, value in [
        ("page", "1"),
        ("physical_page", "0"),
        ("physical_page", "1.5"),
        ("pdf_label", ""),
    ]:
        with pytest.raises(ValueError):
            pagination.resolve(pages, kind, value)


def test_pdf_label_lookup_preserves_exact_case_and_leading_zero_distinctions():
    pages = [page(1, label="01"), page(2, label="1"), page(3, label="A"), page(4, label="a")]
    assert pagination.resolve(pages, "pdf_label", "01")["matches"][0]["physical_page"] == 1
    assert pagination.resolve(pages, "pdf_label", "1")["matches"][0]["physical_page"] == 2
    assert pagination.resolve(pages, "pdf_label", "A")["matches"][0]["physical_page"] == 3
    assert pagination.resolve(pages, "pdf_label", "a")["matches"][0]["physical_page"] == 4


def test_structured_pdf_label_reader_preserves_unicode_and_uncovered_pages(monkeypatch):
    class Reader:
        root_object = {"/PageLabels": {"/Nums": [1, {"/S": "/D", "/P": "Ω(1)/"}]}}
        page_labels = ["incorrect extrapolation", "Ω(1)/1", "Ω(1)/2"]

    monkeypatch.setattr(page_labels, "PdfReader", lambda *a, **k: Reader())
    labels, findings = page_labels.read("not-a-generated-pdf", 3)
    assert labels == ["", "Ω(1)/1", "Ω(1)/2"] and findings == []
    Reader.root_object = {}
    assert page_labels.read("unused", 3) == (["", "", ""], [])


def test_malformed_label_metadata_is_flagged_without_losing_physical_pages(monkeypatch):
    class Reader:
        root_object = {"/PageLabels": {"/Nums": [0, {"/S": "/D"}, 0, {}]}}

    monkeypatch.setattr(page_labels, "PdfReader", lambda *a, **k: Reader())
    labels, findings = page_labels.read("unused", 2)
    assert labels == ["", ""] and findings[0].code == "PDF_PAGE_LABEL_READ_FAILED"


def test_cyclic_label_tree_is_rejected():
    tree = {"/Kids": []}
    tree["/Kids"].append(tree)
    with pytest.raises(ValueError):
        page_labels._starts(tree)


def test_ocr_failure_and_excluded_scan_do_not_infer_printed_labels(monkeypatch, tmp_path):
    pages = [
        Page(page=i, width=600, height=800, image_coverage=1, status="processed") for i in [1, 2]
    ]
    result = Result(
        document_id="test",
        filename="original.pdf",
        title="Test",
        sha256="abc",
        options={},
        pages=pages,
    )

    def fail(*args, **kwargs):
        raise RuntimeError("OCR unavailable")

    monkeypatch.setattr(pagination.ocr, "recognize_page_bands", fail)
    pagination.analyze(result, "not-a-generated-file", tmp_path, {1}, Options(), lambda *args: None)
    assert pages[0].numbering.ocr_status == "failed"
    assert pages[1].numbering.ocr_status == "not_selected"
    assert all(p.numbering.selected is None for p in pages)
    assert any(f.code == "PAGE_NUMBER_OCR_FAILED" for f in result.findings)


def test_page_map_exports_and_chunks_retain_distinct_reference_types(tmp_path):
    p = page(12, "Page 9", label="12")
    findings, segments = pagination.reconcile([p])
    result = Result(
        document_id="test",
        filename="original.pdf",
        title="Test",
        sha256="abc",
        options={},
        pages=[p],
        findings=findings,
        pagination_segments=segments,
        blocks=[
            Block(id="b", kind="text", raw_text="Clinical evidence", sources=[Source(page=12)])
        ],
    )
    result.chunks = chunking.build(result, 3000)
    exports.write(result, tmp_path)
    mapping = json.loads((tmp_path / "pagination.json").read_text())
    assert mapping["pages"][0]["physical_page"] == 12
    assert mapping["pages"][0]["printed_label"] == "9"
    assert result.chunks[0].page_references[0].physical_page == 12
    rows = list(
        csv.DictReader(io.StringIO((tmp_path / "page_map.csv").read_text(encoding="utf-8-sig")))
    )
    assert rows[0]["pdf_label"] == "12" and rows[0]["printed_label"] == "9"
    with zipfile.ZipFile(tmp_path / "extraction.zip") as archive:
        assert {"pagination.json", "page_map.csv"} <= set(archive.namelist())

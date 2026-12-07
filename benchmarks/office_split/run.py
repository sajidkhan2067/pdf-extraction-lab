"""Check original public Office files directly and in a generated ZIP container."""

import argparse
import hashlib
import importlib.metadata
import json
import platform
import zipfile
from collections import Counter
from pathlib import Path

from lxml import etree

from benchmarks.formats.run import evaluate, workbook_preservation
from pdf_extractor import archives, retrieval
from pdf_extractor.models import Options, Result
from pdf_extractor.service import extract

ROOT = Path(__file__).resolve().parents[2]
SOURCES = Path(__file__).with_name("sources.json")


def save(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def comparable(result):
    """Normalize archive provenance before comparing content and citation locations.

    Container identity intentionally participates in generation/chunk/citation IDs.
    Check the actual container metadata separately instead of expecting equal IDs.
    """
    normalized = result.model_copy(update={"container_provenance": {}})
    data = normalized.model_dump(mode="json", exclude={"summary"})
    return {"document": data, "records": retrieval.build(normalized)}


def native_contract(result, folder):
    failures, supplemental = [], 0
    assert result.pages == [], "Native Word/workbook extraction cannot invent PDF pages"
    for record in retrieval.build(result):
        assert not record["physical_pages"]
        for citation in record["citations"]:
            assert citation["physical_page"] is None and citation["bbox"] is None
            assert citation["document_sha256"] == result.sha256
            ref = citation["native_ref"] or ""
            if ref.startswith("docx:"):
                _, part, xpath = ref.split(":", 2)
                xml = etree.parse(
                    str(folder / "raw/office_parts" / Path(part).name),
                    etree.XMLParser(resolve_entities=False, no_network=True),
                )
                namespaces = {k: v for k, v in xml.getroot().nsmap.items() if k}
                if len(xml.xpath(xpath, namespaces=namespaces)) != 1:
                    failures.append("Supplemental part reference does not resolve: " + ref)
                supplemental += 1
    with zipfile.ZipFile(folder / "extraction.zip") as archive:
        original = archive.read("raw/original" + Path(result.filename).suffix)
        assert hashlib.sha256(original).hexdigest() == result.sha256
    return {"supplemental_xml_references_checked": supplemental, "failures": failures}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Use a new directory so earlier evidence is not overwritten")
    args.output.mkdir(parents=True)
    entries = json.loads(SOURCES.read_text())
    report = {
        "application_version": retrieval.EXPORTER_VERSION,
        "accuracy_claim": False,
        "scope": "Ten original public Office documents. Native preservation and citation checks, not independent full visual transcription or universal accuracy. The ZIP is an integration container assembled from those same original bytes, not an additional public document. No PDF/CAD model inference is rerun here.",
        "environment": {
            "python": platform.python_version(),
            "packages": {
                name: importlib.metadata.version(name)
                for name in ("docling", "firecrawl-anydoc", "openpyxl", "lxml")
            },
        },
        "runs": [],
    }
    direct_results = {}
    bundle = args.output / "public-office-integration.zip"
    with zipfile.ZipFile(bundle, "w", zipfile.ZIP_DEFLATED) as archive:
        for entry in entries:
            source = ROOT / entry["path"]
            assert hashlib.sha256(source.read_bytes()).hexdigest() == entry["sha256"]
            name = f"public/{entry['key']}{entry['suffix']}"
            archive.write(source, name)
            folder = args.output / "direct" / entry["key"]
            print(entry["key"], "starting", flush=True)
            result = extract(source, folder, Options(), filename=name)
            direct_results[name] = result
            run = {
                "source": entry["key"],
                "format": entry["suffix"],
                "source_sha256": entry["sha256"],
                "matches_historical_source": entry["baseline_matches"],
                **evaluate(result, folder),
                "native_contract": native_contract(result, folder),
            }
            if entry["suffix"] == ".xlsx":
                run["workbook_preservation"] = workbook_preservation(source, folder)
            report["runs"].append(run)
            save(args.output / "report.json", report)
            print(
                entry["key"],
                run["records"],
                "records",
                run["blocked_records"],
                "blocked",
                flush=True,
            )
        # Controlled scope probes, not public documents or CAD extraction tests.
        archive.writestr("scope/not-supported.dwg", b"controlled unsupported member")
        archive.writestr("scope/nested.zip", b"controlled unexpanded member")
    archive_folder = args.output / "archive"
    manifest = archives.extract(bundle, archive_folder, Options())
    comparisons = []
    for member in manifest["members"]:
        if member["name"] not in direct_results:
            continue
        assert member["status"] == "complete", member
        folder = archive_folder / member["output"]
        child = Result.model_validate_json((folder / "document.json").read_text())
        expected = direct_results[member["name"]]
        context = {
            "archive_sha256": manifest["archive_sha256"],
            "archive_filename": bundle.name,
            "member": member["name"],
            "member_sha256": expected.sha256,
        }
        assert child.container_provenance == context
        assert all(r["container_provenance"] == context for r in retrieval.build(child))
        comparisons.append(
            {
                "member": member["name"],
                "canonical_content_and_citations_identical": comparable(child)
                == comparable(expected),
                "source_sha256_identical": child.sha256 == expected.sha256 == member["sha256"],
                "archive_provenance_verified": True,
            }
        )
    statuses = {m["name"]: m["status"] for m in manifest["members"]}
    assert statuses["scope/not-supported.dwg"] == "unsupported"
    assert statuses["scope/nested.zip"] == "nested_archive_not_expanded"
    report["zip_integration"] = {
        "container_kind": "generated_zip_of_unmodified_public_office_files",
        "comparison_policy": "Archive provenance is verified separately and removed before generation/citation-ID comparison. Actual IDs intentionally differ between direct and archived uploads.",
        "member_statuses": dict(Counter(statuses.values())),
        "comparisons": comparisons,
    }
    failures = []
    for run in report["runs"]:
        failures.extend(run["citation_contract"]["failures"])
        failures.extend(run["native_contract"]["failures"])
        failures.extend(run.get("workbook_preservation", {}).get("mismatches", []))
    failures.extend(
        "ZIP/direct content differs: " + c["member"]
        for c in comparisons
        if not c["canonical_content_and_citations_identical"] or not c["source_sha256_identical"]
    )
    assert len(comparisons) == len(entries)
    report["failures"] = failures
    save(args.output / "report.json", report)
    if failures:
        raise SystemExit("Check report.json: preservation or citation contract failed")


if __name__ == "__main__":
    main()

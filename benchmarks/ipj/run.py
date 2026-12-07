"""Compare native IPJ projections with original XML nodes and source references."""

import argparse
import hashlib
import json
import zipfile
from pathlib import Path

from lxml import etree

from pdf_extractor import retrieval
from pdf_extractor.models import Options
from pdf_extractor.service import extract

ROOT = Path(__file__).resolve().parents[2]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Use a new output directory")
    args.output.mkdir(parents=True)
    report = {
        "application_version": retrieval.EXPORTER_VERSION,
        "accuracy_claim": False,
        "scope": "Two original public UTF-16 Inventor projects from related academic robot projects, not two independent MedTech designs. XML node/value and XPath checks, source-byte retention and metadata-only Q/A gates. No Inventor model loading, PDF conversion, reference resolution or full semantic project validation.",
        "runs": [],
    }
    for source in json.loads(Path(__file__).with_name("sources.json").read_text()):
        path, folder = ROOT / source["path"], args.output / source["key"]
        assert hashlib.sha256(path.read_bytes()).hexdigest() == source["sha256"]
        result = extract(path, folder, Options(), filename=source["filename"])
        tree = etree.parse(str(path))
        data = json.loads((folder / "ipj/project.json").read_text())
        assert len(data["entries"]) == len(list(tree.getroot().iter()))
        for entry in data["entries"]:
            nodes = tree.xpath(entry["xpath"], namespaces=entry["namespaces"])
            assert len(nodes) == 1
            assert nodes[0].text == entry["text"] and nodes[0].tail == entry["tail"]
            assert dict(nodes[0].attrib) == entry["attributes"]
        records = retrieval.build(result)
        assert result.pages == [] and all(c.blocked_for_qa for c in result.chunks)
        assert records and all(r["blocked_for_qa"] for r in records)
        references = 0
        for record in records:
            assert not record["physical_pages"]
            for citation in record["citations"]:
                references += 1
                assert citation["document_sha256"] == source["sha256"]
                assert citation["physical_page"] is None and citation["bbox"] is None
                assert citation["page_reference_kind"] == "native_inventor_project"
                assert (
                    len(
                        tree.xpath(
                            citation["native_ref"].removeprefix("ipj:"),
                            namespaces=citation["native_namespaces"],
                        )
                    )
                    == 1
                )
        with zipfile.ZipFile(folder / "extraction.zip") as archive:
            assert archive.read("ipj/original.ipj") == path.read_bytes()
            assert "source.pdf" not in archive.namelist()
        report["runs"].append(
            {
                "source": source["key"],
                "source_sha256": source["sha256"],
                "encoding": data["encoding"],
                "schema_revision": data["schema_revision"],
                "xml_nodes_checked": len(data["entries"]),
                "project_paths": data["project_paths"],
                "records": len(records),
                "blocked_records": len(records),
                "native_citations_checked": references,
                "failures": [],
            }
        )
        (args.output / "report.json").write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n"
        )
        print(source["key"], len(data["entries"]), "XML nodes", references, "citations", flush=True)


if __name__ == "__main__":
    main()

"""Load completed real public MedTech extractions into the local review interface."""

import json
import shutil
from pathlib import Path

from pdf_extractor.exports import atomic, write
from pdf_extractor.models import Result
from pdf_extractor.storage import JobStore

ROOT = Path(__file__).resolve().parents[1]


def main():
    store = JobStore(ROOT / "data")
    existing = {j.get("public_example") for j in store.list()}
    sources = json.loads((ROOT / "results/medtech/sources.json").read_text())
    wanted = {"darco", "advanta", "philips_config", "lisa_sscp", "powerpro2_doc"}
    for source in sources:
        if source["key"] not in wanted and not (
            source["family"] == "electronic_submission_template"
            and "Non-In Vitro" in source["title"]
        ):
            continue
        run = ROOT / "results/medtech/runs" / source["sha256"][:16]
        if not (run / "document.json").exists():
            continue
        example_key = source["key"] if source["key"] != "discovered" else source["id"]
        prior = next((j for j in store.list() if j.get("public_example") == example_key), None)

        def fingerprint(finding):
            return json.dumps(
                {
                    "code": finding["code"],
                    "elements": finding["element_ids"],
                    "sources": finding["sources"],
                },
                sort_keys=True,
            )

        reviewed = {}
        if prior:
            old_folder = store.directory(prior["id"])
            if (old_folder / "review.json").exists():
                old_reviews = json.loads((old_folder / "review.json").read_text())
                old_result = json.loads((old_folder / "document.json").read_text())
                reviewed = {
                    fingerprint(f): old_reviews[f["id"]]
                    for f in old_result["findings"]
                    if f["id"] in old_reviews
                }
        result = json.loads((run / "document.json").read_text())
        job = prior or store.create(
            "Public example - " + source["title"] + ".pdf", result["options"]
        )
        destination = store.directory(job["id"])
        for name in [
            "document.json",
            "document.md",
            "issues.json",
            "chunks.jsonl",
            "extraction.zip",
            "source.pdf",
        ]:
            shutil.copyfile(run / name, destination / name)
        for name in ["images", "tables"]:
            if (run / name).exists():
                shutil.copytree(run / name, destination / name, dirs_exist_ok=True)
        current = Result.model_validate(result)
        retained = {}
        for finding in current.findings:
            saved = reviewed.get(fingerprint(finding.model_dump(mode="json")))
            if saved:
                finding.status, finding.review_note = saved["status"], saved["note"]
                retained[finding.id] = saved
        if reviewed:
            atomic(destination / "review.json", json.dumps(retained, indent=2))
        write(current, destination)
        store.update(
            job["id"],
            status="complete",
            public_example=example_key,
            options=result["options"],
            source_url=source["url"],
            message=f"Public PDF example. Parsed {result['summary']['pages_processed']} of {source['pages']} physical pages. Review findings against the original.",
            summary=result["summary"],
            done=1,
            total=1,
        )
        existing.add(source["key"])
        print(source["key"], job["id"])


if __name__ == "__main__":
    main()

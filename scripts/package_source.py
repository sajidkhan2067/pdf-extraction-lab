"""Package source and measured summaries, without models, uploads or public PDFs."""

import tomllib
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    destination = ROOT / "PDF_Extraction_Lab_Source.zip"
    files = []
    for name in ["src", "scripts", "tests", "docs"]:
        files.extend(
            p for p in (ROOT / name).rglob("*") if p.is_file() and "__pycache__" not in p.parts
        )
    files.extend(
        p for p in ROOT.glob("*") if p.is_file() and p.suffix in {".md", ".toml", ".sh", ".yaml"}
    )
    files.extend(
        p
        for p in [
            ROOT / "Dockerfile",
            ROOT / "LICENSE",
            ROOT / "package.json",
            ROOT / ".gitignore",
            ROOT / ".dockerignore",
        ]
        if p.exists()
    )
    for name in [
        "sources.json",
        "download_failures.json",
        "screening_plan.json",
        "evaluation.json",
        "manual_checks.json",
        "coverage.json",
        "summary.json",
    ]:
        path = ROOT / "results/medtech" / name
        if path.exists():
            files.append(path)
    files.extend((ROOT / "results/medtech/evaluations").glob("M*.json"))
    if (ROOT / "results/repository_checks.json").exists():
        files.append(ROOT / "results/repository_checks.json")
    if (ROOT / "results/pagination/evaluation.json").exists():
        files.append(ROOT / "results/pagination/evaluation.json")
    files.extend((ROOT / "results/pagination/documents").glob("M*.json"))
    for path in ROOT.glob("results/*tests*.log"):
        files.append(path)
    version = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
    for path in ROOT.glob(f"dist/pdf_extraction_lab-{version}-*.whl"):
        files.append(path)
    with zipfile.ZipFile(destination, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(set(files)):
            archive.write(path, "pdf_extraction_lab/" + str(path.relative_to(ROOT)))
    print(destination, destination.stat().st_size)


if __name__ == "__main__":
    main()

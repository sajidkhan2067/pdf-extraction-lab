"""Bounded offline Granite inference; preserve native JSON and verbatim DocLang."""

import json
import sys
import time
from pathlib import Path

from .granite import make_converter


def convert(source, destination, settings):
    started = time.perf_counter()
    result = make_converter(settings).convert(source, raises_on_error=False)
    predictions = []
    for page in result.pages:
        response = page.predictions.vlm_response
        predictions.append(
            {
                "local_page": page.page_no,
                "prediction": response.model_dump(mode="json") if response else None,
            }
        )
    destination.with_suffix(".granite-predictions.json").write_text(
        json.dumps(predictions, ensure_ascii=False, indent=2)
    )
    try:
        import resource

        peak_rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    except ImportError:
        peak_rss = None
    destination.with_suffix(".granite-runtime.json").write_text(
        json.dumps(
            {
                "device": settings.get("device"),
                "wall_seconds": round(time.perf_counter() - started, 3),
                "peak_process_rss_kib": peak_rss,
                "peak_rss_platform": "Linux KiB; macOS reports bytes",
                "pages": len(predictions),
            },
            indent=2,
        )
    )
    data = result.document.export_to_dict()
    data["_pdf_lab"] = {"granite": settings, "status": result.status.value}
    destination.write_text(json.dumps(data, ensure_ascii=False))
    if result.status.value != "success" or result.errors:
        raise RuntimeError("GRANITE_CONVERSION_INCOMPLETE: " + str(result.errors)[:1000])
    expected = settings.get("expected_pages")
    if expected is not None and (
        len(predictions) != expected
        or {p["local_page"] for p in predictions} != set(range(1, expected + 1))
    ):
        raise RuntimeError("GRANITE_CONVERSION_INCOMPLETE: missing or repeated batch page")
    if not predictions or any(
        p["prediction"] is None or "</doclang>" not in p["prediction"]["text"] for p in predictions
    ):
        raise RuntimeError("GRANITE_DOCLANG_INCOMPLETE: no complete DocLang page")


def main():
    source, destination, settings = map(Path, sys.argv[1:])
    convert(source, destination, json.loads(settings.read_text()))


if __name__ == "__main__":
    main()

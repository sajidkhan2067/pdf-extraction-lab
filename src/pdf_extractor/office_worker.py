"""Local Anydoc AST serialization. No hosted parsing API is invoked."""

import json
import sys
from pathlib import Path

FIELDS = {
    "Document": ("blocks", "notes"),
    "Block": ("kind", "level", "anchor", "content", "list", "table", "blocks", "lang", "text"),
    "Inline": (
        "kind",
        "text",
        "style",
        "content",
        "target",
        "alt",
        "source",
        "anchor",
        "note_id",
        "checked",
    ),
    "Style": ("bold", "italic", "strike", "code"),
    "LinkTarget": ("kind", "value"),
    "ImageSource": ("kind", "url", "asset_id"),
    "List": ("marker", "start", "items"),
    "ListItem": ("blocks", "marker_label"),
    "Table": ("grid", "header_rows", "kind"),
    "CellSlot": ("kind", "cell", "origin_row", "origin_col"),
    "Cell": ("blocks", "col_span", "row_span"),
    "Note": ("id", "kind", "blocks"),
}


def serialize(value):
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, list):
        return [serialize(item) for item in value]
    return {key: serialize(getattr(value, key)) for key in FIELDS[type(value).__name__]}


def main():
    import anydoc

    source, output = map(Path, sys.argv[1:3])
    document = anydoc.to_document(source.read_bytes())
    data = serialize(document)
    assets = output.parent / "assets"
    assets.mkdir(exist_ok=True)
    data["assets"] = []
    for asset in document.assets:
        # The extension is never taken from the upload or embedded part name.
        name = f"asset_{asset.id:05}.bin"
        (assets / name).write_bytes(asset.data)
        data["assets"].append(
            {
                "id": asset.id,
                "media_type": asset.media_type,
                "origin_part": asset.origin_part,
                "file": f"assets/{name}",
                "bytes": len(asset.data),
            }
        )
    output.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()

"""Read explicit PDF label metadata with a structured PDF reader.

Do not substitute a physical page number for absent metadata. Read string
prefixes through pypdf so PDF escapes and Unicode are decoded as PDF objects.
"""

from pypdf import PdfReader

from .models import Finding


def _starts(tree):
    starts, visited = [], set()

    def walk(reference, depth=0):
        node = reference.get_object() if hasattr(reference, "get_object") else reference
        if depth > 40 or len(visited) >= 10000 or id(node) in visited:
            raise ValueError("cyclic or oversized page-label number tree")
        visited.add(id(node))
        if not isinstance(node, dict):
            raise ValueError("invalid page-label node")
        if "/Nums" in node:
            numbers = node["/Nums"]
            if not isinstance(numbers, list) or len(numbers) % 2 or "/Kids" in node:
                raise ValueError("invalid page-label number array")
            for index in range(0, len(numbers), 2):
                start, rule = numbers[index : index + 2]
                rule = rule.get_object() if hasattr(rule, "get_object") else rule
                if isinstance(start, bool) or not isinstance(start, int) or start < 0:
                    raise ValueError("invalid page-label range start")
                if not isinstance(rule, dict) or rule.get("/S", "") not in {
                    "",
                    "/D",
                    "/r",
                    "/R",
                    "/a",
                    "/A",
                }:
                    raise ValueError("unsupported page-label rule")
                starts.append(start)
        elif "/Kids" in node:
            for child in node["/Kids"]:
                walk(child, depth + 1)
        else:
            raise ValueError("empty page-label number tree")

    walk(tree)
    if not starts or starts != sorted(set(starts)):
        raise ValueError("empty, duplicate or unordered page-label ranges")
    return starts


def read(path, count):
    labels = [""] * count
    try:
        reader = PdfReader(path, strict=False)
        tree = reader.root_object.get("/PageLabels")
        if tree is None:
            return labels, []
        starts = _starts(tree)
        supplied = reader.page_labels
        if len(supplied) != count:
            raise ValueError("page-label count differs from physical page count")
        # A partial number tree must not label preceding pages by extrapolation.
        for index, label in enumerate(supplied):
            if index >= starts[0]:
                labels[index] = str(label)
        return labels, []
    except Exception as exc:
        return labels, [
            Finding(
                code="PDF_PAGE_LABEL_READ_FAILED",
                message="Explicit PDF page labels could not be safely read; physical page references remain available.",
                evidence={"reason": type(exc).__name__, "detail": str(exc)[:200]},
            )
        ]

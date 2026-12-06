"""Narrow identifier evidence, never barcode-image decoding or value synthesis."""

import re


def valid(value):
    if not re.fullmatch(r"\d{14}", value):
        return False
    return sum(int(x) * (3 if i % 2 == 0 else 1) for i, x in enumerate(value)) % 10 == 0


def key_column(headers):
    indices = [
        i for i, h in enumerate(headers) if re.sub(r"\s+", "", h).casefold() in {"gtin", "udi-di"}
    ]
    return indices[0] if len(indices) == 1 else None


def continuation(a, b):
    column = key_column(a.headers)
    if column is None or len(a.rows) < 3 or len(b.rows) < 3:
        return False
    keys = [r[column].strip() for r in [*a.rows, *b.rows]]
    return all(valid(v) for v in keys) and len(set(keys)) == len(keys)


def restore_barcode_labels(table, values):
    """Remove OCR bars only when both parsers already contain the same valid ID."""
    if not values or len(values[0]) != table.num_cols:
        return []
    headers = [str(v or "") for v in values[0]]
    key = key_column(headers)
    barcode_columns = [
        i
        for i, h in enumerate(headers)
        if re.sub(r"\s+", "", h).casefold() in {"udibarcode", "barcode"}
    ]
    if key is None or len(barcode_columns) != 1:
        return []
    barcode = barcode_columns[0]
    cells = {(c.row, c.col): c for c in table.cells}
    changes = []
    for row in range(1, len(values)):
        native = values[row]
        cell, identifier = cells.get((row, barcode)), str(native[key] or "").strip()
        key_cell = cells.get((row, key))
        if not cell or not key_cell or cell.col_span != 1 or cell.row_span != 1:
            continue
        label = re.fullmatch(r"\(01\)\s*(\d{14})", str(native[barcode] or "").strip())
        observed = re.findall(r"\d{14,}", cell.raw_text)
        if not (
            valid(identifier)
            and key_cell.raw_text.strip() == identifier
            and label
            and label[1] == identifier
            and observed == [identifier]
        ):
            continue
        desired = str(native[barcode]).strip()
        if cell.raw_text == desired:
            continue
        if not table.parser_cells:
            table.parser_cells = [c.model_copy(deep=True) for c in table.cells]
        cell.parser_text = cell.parser_text if cell.parser_text is not None else cell.raw_text
        cell.raw_text = desired
        changes.append(cell.id)
    return changes

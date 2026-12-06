"""Source-preserving grid normalization and conservative page continuation assembly."""

import re
from copy import deepcopy

from .gtin import continuation as gtin_continuation
from .gtin import key_column as gtin_key_column
from .layout import bounds, canonical
from .models import Finding, LogicalTable

TABLE_ID = re.compile(r"\btable\s+([A-Z]?[-.]?\d+(?:[.\-]\d+)*[a-z]?|[IVXLC]+)\b", re.I)


def attach_captions(tables, blocks):
    index = {b.id: b for b in blocks}
    used = set()
    for t in tables:
        block = index[t.id]
        t.section_id, t.section_path = block.section_id, block.section_path.copy()
        captions = [index[r] for r in block.attributes.get("caption_refs", []) if r in index]
        if not captions and t.bbox:
            captions = [
                b
                for b in blocks
                if b.id not in used
                and b.kind == "caption"
                and TABLE_ID.search(b.raw_text)
                and any(s.page == t.page for s in b.sources)
                and -10 <= t.bbox[1] - bounds(b)[3] <= 65
            ]
            captions.sort(key=lambda b: abs(t.bbox[1] - bounds(b)[3]))
        if captions:
            t.caption = " ".join(b.raw_text for b in captions)
            used.update(b.id for b in captions)
            for b in captions:
                b.attributes["table_id"] = t.id
            match = TABLE_ID.search(t.caption)
            t.identity = match[1].casefold() if match else None
            t.continued = bool(re.search(r"continued|\bcont\.", t.caption, re.I))


def normalize(t):
    findings = []
    t.headers, t.rows, t.row_cell_ids = [], [], []
    if t.num_rows <= 0 or t.num_cols <= 0 or not t.cells:
        return [
            Finding(
                code="TABLE_REGION_WITHOUT_CELLS",
                message="A detected region has no recovered cells. It may be a blank form grid or a missed table.",
                element_ids=[t.id],
            )
        ]
    if t.num_rows * t.num_cols > 500_000:
        return [
            Finding(
                code="TABLE_GRID_LIMIT",
                severity="error",
                message="The detected grid exceeds the normalization limit; original cells remain available.",
                element_ids=[t.id],
            )
        ]
    grid = [[""] * t.num_cols for _ in range(t.num_rows)]
    refs = [[[] for _ in range(t.num_cols)] for _ in range(t.num_rows)]
    for cell in t.cells:
        if (
            cell.row < 0
            or cell.col < 0
            or cell.row_span <= 0
            or cell.col_span <= 0
            or cell.row + cell.row_span > t.num_rows
            or cell.col + cell.col_span > t.num_cols
        ):
            findings.append(
                Finding(
                    code="INVALID_CELL_SPAN",
                    severity="error",
                    message="A cell span exceeds the grid or is nonpositive. Source cells are retained.",
                    element_ids=[t.id, cell.id],
                    sources=cell.sources,
                )
            )
        for r in range(max(0, cell.row), min(t.num_rows, cell.row + cell.row_span)):
            for c in range(max(0, cell.col), min(t.num_cols, cell.col + cell.col_span)):
                if refs[r][c] and grid[r][c] != cell.raw_text:
                    findings.append(
                        Finding(
                            code="OVERLAPPING_CELLS",
                            severity="error",
                            message="Different cells occupy the same grid position.",
                            element_ids=[t.id, cell.id],
                        )
                    )
                grid[r][c] = cell.raw_text
                refs[r][c].append(cell.id)
    depth = max((c.row + c.row_span for c in t.cells if c.column_header), default=0)
    contents = (
        t.num_cols == 3
        and len(grid) >= 2
        and all(re.fullmatch(r"\d+(?:\s*[-–]\s*\d+)?", row[1].strip()) for row in grid)
        and any(re.match(r"^(preface|chapter\s+\d+|appendix\b)", row[0], re.I) for row in grid)
        and all(row[2].strip() for row in grid)
    )
    if contents:
        depth = 0
        findings.append(
            Finding(
                code="CONTENTS_HEADER_ROLES_REPAIRED",
                severity="info",
                message="Page references identify a contents list; its entries remain data rather than inferred headers.",
                element_ids=[t.id],
            )
        )
    field_names = {
        "manufacturer name",
        "manufacturer",
        "legal manufacturer name",
        "address",
        "country",
        "website",
        "protocol id",
        "short title",
        "version",
        "sponsor",
        "study title",
        "date",
    }
    key_value = (
        t.num_cols == 2
        and len(grid) >= 3
        and canonical(grid[0][0]).rstrip(":").casefold()
        in {"manufacturer name", "legal manufacturer name", "protocol id"}
        and sum(canonical(row[0]).rstrip(":").casefold() in field_names for row in grid) >= 3
    )
    if key_value:
        depth = 0
        findings.append(
            Finding(
                code="KEY_VALUE_HEADER_ROLES_REPAIRED",
                severity="info",
                message="Several explicit form-field labels identify a key/value grid. The first field remains data rather than an inferred column header; source flags are retained.",
                element_ids=[t.id],
            )
        )
    t.header_depth = min(depth, t.num_rows)
    for col in range(t.num_cols):
        labels = []
        for row in range(t.header_depth):
            label = canonical(grid[row][col])
            if label and (not labels or labels[-1] != label):
                labels.append(label)
        t.headers.append(
            ["Entry", "Page", "Title"][col]
            if contents
            else ["Field", "Value"][col]
            if key_value
            else " / ".join(labels) or f"Column {col + 1}"
        )
    for r in range(t.header_depth, t.num_rows):
        if t.header_depth and grid[r] in grid[: t.header_depth]:
            continue
        t.rows.append(grid[r])
        t.row_cell_ids.append(refs[r])
    if not t.header_depth and not contents and not key_value:
        findings.append(
            Finding(
                code="TABLE_HEADERS_UNKNOWN",
                message="Header roles are unknown. Generic labels do not establish semantic column meanings.",
                element_ids=[t.id],
            )
        )
    return findings


def _new(t):
    return LogicalTable(
        id="logical:" + t.id,
        caption=t.caption or "Untitled table",
        fragment_ids=[t.id],
        section_id=t.section_id,
        section_path=t.section_path.copy(),
        headers=t.headers.copy(),
        rows=deepcopy(t.rows),
        row_cell_ids=deepcopy(t.row_cell_ids),
    )


def _base(caption):
    return canonical(re.sub(r"\(?continued\)?", "", caption, flags=re.I)).casefold()


def _boundary(a, b, blocks, pages):
    if (
        not a.page
        or b.page != a.page + 1
        or a.section_id != b.section_id
        or a.headers != b.headers
        or not a.rows
        or not b.rows
        or not a.bbox
        or not b.bbox
        or all(re.fullmatch(r"Column \d+", h) for h in a.headers)
    ):
        return False
    pa, pb = pages[a.page], pages[b.page]
    if (
        a.bbox[3] < pa.height * 0.75
        or b.bbox[1] > pb.height * 0.25
        or any(abs(a.bbox[i] / pa.width - b.bbox[i] / pb.width) > 0.03 for i in (0, 2))
    ):
        return False

    def body(number):
        return [
            x
            for x in blocks
            if x.active
            and not x.furniture
            and x.kind != "caption"
            and not (x.kind == "picture" and bounds(x)[3] < pages[number].height * 0.15)
            and any(s.page == number for s in x.sources)
        ]

    before, after = body(a.page), body(b.page)
    if (
        not before
        or not after
        or max(before, key=lambda item: bounds(item)[3]).id != a.id
        or min(after, key=lambda item: bounds(item)[1]).id != b.id
    ):
        return False
    pattern = re.compile(r"^(.*?)(\d+)(?:\((\d+)\))?$")
    if gtin_key_column(a.headers) is not None:
        return gtin_continuation(a, b)
    x, y = pattern.fullmatch(a.rows[-1][0].strip()), pattern.fullmatch(b.rows[0][0].strip())
    return bool(
        x and y and x[1] == y[1] and (int(x[2]), int(x[3] or 0)) < (int(y[2]), int(y[3] or 0))
    )


def assemble(fragments, blocks, pages):
    attach_captions(fragments, blocks)
    findings = [finding for t in fragments for finding in normalize(t)]
    tables, index = [], {t.id: t for t in fragments}
    page_index = {p.page: p for p in pages}
    for fragment in fragments:
        if not fragment.headers:
            continue
        previous = None
        if fragment.identity:
            previous = next(
                (
                    t
                    for t in reversed(tables)
                    if index[t.fragment_ids[0]].identity == fragment.identity
                    and t.section_id == fragment.section_id
                ),
                None,
            )
        elif tables:
            prior = index[tables[-1].fragment_ids[-1]]
            if _boundary(prior, fragment, blocks, page_index):
                previous = tables[-1]
                fragment.identity = prior.identity = prior.identity or "boundary-chain:" + prior.id
                fragment.caption = prior.caption or previous.caption
                fragment.continued = True
                findings.append(
                    Finding(
                        code="TABLE_CONTINUATION_INFERRED",
                        message="Aligned boundary fragments with increasing row keys or distinct valid GTINs support a tentative continuation. The boundary-chain identity is inferred, not printed.",
                        element_ids=[prior.id, fragment.id],
                    )
                )
        if previous:
            prior = index[previous.fragment_ids[-1]]
            same_caption = _base(previous.caption) == _base(fragment.caption)
            caption_remainder = TABLE_ID.sub("", _base(fragment.caption)).strip(" .:;-()")
            explicit_short_continuation = (
                fragment.continued
                and not caption_remainder
                and fragment.page
                and prior.page
                and fragment.page == prior.page + 1
                and fragment.num_cols == prior.num_cols
                and fragment.headers == previous.headers
                and fragment.bbox
                and prior.bbox
                and all(abs(fragment.bbox[i] - prior.bbox[i]) < 12 for i in (0, 2))
            )
            same_caption = same_caption or explicit_short_continuation
            gap = (
                not fragment.page
                or not prior.page
                or fragment.page <= prior.page
                or (fragment.page > prior.page + 1 and not fragment.continued)
            )
            if gap or not same_caption:
                findings.append(
                    Finding(
                        code="TABLE_ID_REUSED_OR_GAP",
                        message="A repeated table number has changed context or intervening pages; fragments remain separate.",
                        element_ids=[prior.id, fragment.id],
                    )
                )
                previous = None
        if previous:
            ak, bk = [r[0] for r in previous.rows], [r[0] for r in fragment.rows]
            horizontal = (
                ak
                and bk
                and all(ak)
                and all(bk)
                and len(set(ak)) == len(ak)
                and len(set(bk)) == len(bk)
                and set(ak) == set(bk)
                and previous.headers[0] == fragment.headers[0]
                and not set(previous.headers[1:]) & set(fragment.headers[1:])
            )
            if horizontal:
                other = {
                    r[0]: (r, ids)
                    for r, ids in zip(fragment.rows, fragment.row_cell_ids, strict=True)
                }
                for row, ids in zip(previous.rows, previous.row_cell_ids, strict=True):
                    rr, ii = other[row[0]]
                    row.extend(rr[1:])
                    ids.extend(deepcopy(ii[1:]))
                    ids[0].extend(ii[0])
                previous.headers.extend(fragment.headers[1:])
                action = "horizontal_panels"
            else:
                if (
                    not fragment.header_depth
                    and fragment.continued
                    and fragment.num_cols == len(previous.headers)
                ):
                    fragment.headers = previous.headers.copy()
                    findings.append(
                        Finding(
                            code="CONTINUED_HEADERS_INHERITED",
                            severity="info",
                            message="An explicit continued fragment inherited the previous table's header paths.",
                            element_ids=[fragment.id],
                        )
                    )
                if previous.headers != fragment.headers:
                    findings.append(
                        Finding(
                            code="TABLE_SCHEMA_CONFLICT",
                            message="Matching table identities have different header paths; joining was withheld.",
                            element_ids=[fragment.id],
                        )
                    )
                    previous = None
                elif fragment.rows and not fragment.rows[0][0].strip():
                    findings.append(
                        Finding(
                            code="SPLIT_ROW_UNCERTAIN",
                            message="A blank row key may be a split row. Automatic stitching was withheld.",
                            element_ids=[fragment.id],
                        )
                    )
                    previous = None
                else:
                    previous.rows.extend(deepcopy(fragment.rows))
                    previous.row_cell_ids.extend(deepcopy(fragment.row_cell_ids))
                    action = "vertical"
            if previous:
                previous.fragment_ids.append(fragment.id)
                previous.joins.append(
                    {"action": action, "from": prior.id, "to": fragment.id, "verified": False}
                )
                findings.append(
                    Finding(
                        code="TABLE_JOIN_REVIEW",
                        severity="info",
                        message="Automatically assembled "
                        + action.replace("_", " ")
                        + "; inspect all source fragments.",
                        element_ids=[previous.id, fragment.id],
                    )
                )
                continue
        tables.append(_new(fragment))
    for a, b in zip(fragments, fragments[1:], strict=False):
        if (
            a.page
            and b.page == a.page + 1
            and a.section_id == b.section_id
            and a.num_cols == b.num_cols
            and a.num_cols >= 2
            and not any(a.id in t.fragment_ids and b.id in t.fragment_ids for t in tables)
        ):
            if a.bbox and b.bbox and all(abs(a.bbox[i] - b.bbox[i]) < 12 for i in (0, 2)):
                findings.append(
                    Finding(
                        code="POSSIBLE_TABLE_CONTINUATION",
                        message="Aligned adjacent fragments may continue a table. Missing headers, split rows or conflicting schemas prevent a supported automatic join.",
                        element_ids=[a.id, b.id],
                    )
                )
    return tables, findings

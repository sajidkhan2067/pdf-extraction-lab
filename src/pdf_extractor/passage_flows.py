"""Semantic prose boundaries and exact, repeatable lead-ins for native lists."""

SOFT_GROUPS = frozenset(
    {"list", "ordered_list", "unordered_list", "inline", "paragraph", "unspecified"}
)
LIST_GROUPS = frozenset({"list", "ordered_list", "unordered_list"})


def group_path(block, labels=None):
    native = block.attributes.get("native_structure", {})
    return tuple(
        (native.get("document_id"), a["ref"])
        for a in native.get("ancestors", [])
        if a["ref"].startswith("#/groups/")
        and (a.get("label") in labels if labels is not None else a.get("label") not in SOFT_GROUPS)
    )


def compatible(left, right):
    previous = [s.page for s in left.sources if s.page]
    following = [s.page for s in right.sources if s.page]
    gap = previous and following and min(following) > max(previous) + 1
    return (
        left.section_id == right.section_id
        and not gap
        and left.attributes.get("processing_mode", "content")
        == right.attributes.get("processing_mode", "content")
        and group_path(left) == group_path(right)
    )


def list_contexts(blocks):
    """Keep colon lead-ins and explicit native parent items; never invent text."""
    result, remembered, previous = {}, {}, None
    native_index = {
        (info.get("document_id"), info.get("self_ref")): b
        for b in blocks
        if (info := b.attributes.get("native_structure"))
    }
    for block in blocks:
        if not block.active or block.furniture:
            continue
        if block.kind in {"table", "table_detail", "picture", "caption", "title", "section_header"}:
            previous = None
            continue
        path = group_path(block, LIST_GROUPS)
        is_list = block.kind == "list_item" or bool(path)
        if is_list:
            key = (block.section_id, path)
            prior_list = previous is not None and previous.id in result
            adjacent = previous is not None and compatible(previous, block)
            if not adjacent or not prior_list:
                remembered.pop(key, None)
            if key not in remembered:
                lead = []
                if adjacent and previous.raw_text.rstrip().endswith(":"):
                    lead = [*result.get(previous.id, []), previous]
                elif adjacent and prior_list and path:
                    parent = group_path(previous, LIST_GROUPS)
                    if parent and path[: len(parent)] == parent:
                        lead = result[previous.id].copy()
                remembered[key] = lead
            context = remembered[key].copy()
            info = block.attributes.get("native_structure", {})
            for ancestor in info.get("ancestors", []):
                parent = native_index.get((info.get("document_id"), ancestor["ref"]))
                if ancestor.get("label") == "list_item" and parent is not None:
                    context.append(parent)
            result[block.id] = list({b.id: b for b in context}.values())
        previous = block
    return result

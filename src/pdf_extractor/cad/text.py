"""Serialize native MTEXT stacks without concatenating mixed-number digits."""

import re


def serialize_stacks(raw, parser_plain_text):
    """Return text, token evidence and whether any stack remains uninterpreted.

    Only unsigned proper integer fractions using a visible fraction divider are
    serialized as fractions. No rounding, unit conversion, reduction or field
    evaluation occurs. Caret stacks can be tolerances, so remain unresolved.
    """
    from ezdxf.tools.text import MTextParser, TokenType

    if "\\S" not in raw:
        return parser_plain_text, {}, False
    tokens = list(MTextParser(raw))
    if not any(t.type == TokenType.STACK for t in tokens):
        return parser_plain_text, {}, False
    parts, stacks, offset, unresolved, after_fraction = [], [], 0, False, False

    def append(value):
        nonlocal offset
        parts.append(value)
        offset += len(value)

    for token in tokens:
        kind = token.type
        if kind == TokenType.STACK:
            numerator, denominator, divider = token.data
            numeric = (
                divider in {"/", "#"}
                and re.fullmatch(r"[0-9]{1,16}", numerator) is not None
                and re.fullmatch(r"[0-9]{1,16}", denominator) is not None
                and 0 <= int(numerator) < int(denominator)
            )
            separator = bool(numeric and parts and parts[-1] and parts[-1][-1] in "0123456789")
            if separator:
                append(" ")
            start = offset
            append(numerator + ("/" if numeric else divider) + denominator)
            stacks.append(
                {
                    "numerator": numerator,
                    "denominator": denominator,
                    "native_divider": divider,
                    "text_span": [start, offset],
                    "serialization": "numeric_fraction" if numeric else "uninterpreted_stack",
                    "leading_boundary_inserted": separator,
                }
            )
            unresolved |= not numeric
            after_fraction = numeric
        elif kind == TokenType.WORD:
            if after_fraction and token.data[:1] in "0123456789":
                append(" ")
            append(token.data)
            after_fraction = False
        elif kind in {TokenType.SPACE, TokenType.NBSP}:
            append(" ")
            after_fraction = False
        elif kind == TokenType.TABULATOR:
            append("    ")
            after_fraction = False
        elif kind in {TokenType.NEW_PARAGRAPH, TokenType.NEW_COLUMN}:
            append("\n")
            after_fraction = False
    return (
        "".join(parts),
        {
            "method": "mtext_stack_tokens_v1",
            "parser_plain_text": parser_plain_text,
            "stacks": stacks,
        },
        unresolved,
    )

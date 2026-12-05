"""Apply findings to their evidence scope, including dependent heading context."""

from dataclasses import dataclass, field

BLOCKING_CODES = frozenset(
    {
        "OCR_LOW_QUALITY",
        "NATIVE_OCR_NUMERIC_DISAGREEMENT",
        "BLACK_BANDS_REVIEW",
        "OCR_HEADING_UNCERTAIN",
        "TABLE_NATIVE_SUBROWS_RECOVERED",
        "CALLOUT_SECTION_SCOPE_UNVERIFIED",
        "EXTRACTED_CHARACTER_UNCERTAIN",
    }
)

# These diagnoses cannot identify a complete set of affected source elements.
PAGE_WIDE_CODES = frozenset(
    {
        "PARSER_FAILED",
        "EMPTY_EXTRACTION",
        "UNRESOLVED_TABLE_CAPTION",
        "OCR_LOW_QUALITY",
        "NATIVE_OCR_NUMERIC_DISAGREEMENT",
        "BLACK_BANDS_REVIEW",
    }
)


@dataclass
class State:
    blocked: bool = False
    codes: set[str] = field(default_factory=set)

    def include(self, other):
        self.blocked |= other.blocked
        self.codes.update(other.codes)


class Index:
    def __init__(self, result):
        self.elements, self.pages, self.document = {}, {}, State()
        blocks = {b.id: b for b in result.blocks}
        sections = {s.id: s for s in result.sections}

        def dependent(section_id, root):
            visited = set()
            while section_id in sections and section_id not in visited:
                if section_id == root:
                    return True
                visited.add(section_id)
                section_id = sections[section_id].parent_id
            return section_id == root

        for finding in result.findings:
            state = State(
                finding.severity == "error" or finding.code in BLOCKING_CODES, {finding.code}
            )
            elements = set(finding.element_ids)
            for identifier in finding.element_ids:
                heading = blocks.get(identifier)
                if heading and heading.kind in {"title", "section_header"}:
                    scope = heading.section_id
                    elements.update(b.id for b in result.blocks if dependent(b.section_id, scope))
                    elements.update(
                        t.id for t in result.table_fragments if dependent(t.section_id, scope)
                    )
            for identifier in elements:
                self.elements.setdefault(identifier, State()).include(state)
            if not elements or finding.code in PAGE_WIDE_CODES:
                pages = {s.page for s in finding.sources if s.page}
                for page in pages:
                    self.pages.setdefault(page, State()).include(state)
                if not pages:
                    self.document.include(state)

    def assess(self, elements, pages):
        state = State()
        state.include(self.document)
        for identifier in elements:
            state.include(self.elements.get(identifier, State()))
        for page in pages:
            state.include(self.pages.get(page, State()))
        return state

"""Bounded native-text traversal; never read external references or execute fields."""

import math
import re

from .contracts import (
    MAX_ANNOTATIONS,
    MAX_CHARACTERS,
    MAX_ENTITIES,
    MAX_PAGES,
    Annotation,
    CadError,
    Issue,
)
from .text import serialize_stacks

TEXT_TYPES = {"TEXT", "MTEXT", "ATTRIB", "ATTDEF"}
OPAQUE_TYPES = {
    "ACAD_TABLE",
    "OLE2FRAME",
    "OLEFRAME",
    "PDFUNDERLAY",
    "DWFUNDERLAY",
    "DGNUNDERLAY",
    "IMAGE",
    "TOLERANCE",
}


def collect(doc, manifest, selected=None):
    from ezdxf import bbox
    from ezdxf.addons.drawing import Frontend, RenderContext
    from ezdxf.addons.drawing.recorder import Recorder

    drawing_context, recorder = RenderContext(doc), Recorder()
    frontend = Frontend(drawing_context, recorder)

    available = [layout.name for layout in doc.layouts]
    if selected == []:
        raise CadError("CAD_LAYOUT_SELECTION: an explicit layout selection must not be empty")
    if selected and (len(selected) != len(set(selected)) or set(selected) - set(available)):
        raise CadError("CAD_LAYOUT_SELECTION: choose unique existing layout names")
    chosen = selected or available
    if len(chosen) > MAX_PAGES:
        raise CadError("CAD_LAYOUT_LIMIT: too many layouts")
    counters = {"visited_entities": 0, "characters": 0, "hidden_annotations": 0}

    def issue(code, message, layout, handles):
        # Aggregate repeated diagnostics without an unbounded issue log.
        if len(manifest.issues) < 1000:
            manifest.issues.append(
                Issue(code=code, message=message, layout=layout, handles=handles)
            )
        else:
            raise CadError("CAD_DIAGNOSTIC_LIMIT: excessive unresolved content")

    def visit(entities, layout, chain=(), names=(), inherited_layer="0", visible=True):
        for entity in entities:
            counters["visited_entities"] += 1
            if counters["visited_entities"] > MAX_ENTITIES:
                raise CadError("CAD_ENTITY_LIMIT: expanded drawing exceeds the entity budget")
            kind = entity.dxftype()
            origin = entity.origin_of_copy or entity
            handle = origin.dxf.get("handle", "virtual")
            handles = (*chain, str(handle))
            layer_name = entity.dxf.get("layer", "0")
            if layer_name == "0":
                layer_name = inherited_layer
            layer = doc.layers.get(layer_name) if layer_name in doc.layers else None
            shown = visible and not entity.dxf.get("invisible", 0)
            if kind in {"ATTRIB", "ATTDEF"}:
                shown = shown and not entity.is_invisible
            if layer:
                shown = shown and not layer.is_off() and not layer.is_frozen()
            if entity.has_extension_dict:
                keys = set(entity.get_extension_dict().keys())
                if keys & {"ACAD_FILTER", "ACAD_CONTEXT_DATA_MANAGER"}:
                    issue(
                        "CAD_VISIBILITY_CONTEXT_UNRESOLVED",
                        "Clipping or annotative context is not applied to this text rendition.",
                        layout,
                        list(handles),
                    )
            if kind == "INSERT":
                name = entity.dxf.name
                block = doc.blocks.get(name)
                if block is None or block.block.is_xref or block.block.is_xref_overlay:
                    issue(
                        "CAD_EXTERNAL_OR_MISSING_BLOCK",
                        "An external or missing block was not loaded.",
                        layout,
                        list(handles),
                    )
                    continue
                if len(names) >= 32 or name in names:
                    raise CadError("CAD_BLOCK_RECURSION: cyclic or excessive block nesting")
                if entity.mcount > MAX_ENTITIES - counters["visited_entities"]:
                    raise CadError("CAD_ENTITY_LIMIT: INSERT array exceeds the expansion budget")
                instances = entity.multi_insert() if entity.mcount > 1 else [entity]
                for i, instance in enumerate(instances):
                    prefix = (*handles, f"instance:{i}")
                    visit(instance.attribs, layout, prefix, (*names, name), layer_name, shown)
                    skipped = []
                    try:
                        virtual = instance.virtual_entities(
                            skipped_entity_callback=lambda e, why, skipped=skipped: skipped.append(
                                why
                            )
                        )
                        visit(virtual, layout, prefix, (*names, name), layer_name, shown)
                    except CadError:
                        raise
                    except (ValueError, ArithmeticError) as error:
                        issue(
                            "CAD_BLOCK_TRANSFORM_UNRESOLVED",
                            type(error).__name__,
                            layout,
                            list(handles),
                        )
                    if skipped:
                        issue(
                            "CAD_BLOCK_CONTENT_SKIPPED",
                            "Some transformed block entities could not be expanded.",
                            layout,
                            list(handles),
                        )
                continue
            if shown and kind == "LINE":
                start, end = list(entity.dxf.start), list(entity.dxf.end)
                if all(math.isfinite(v) for v in [*start, *end]) and (
                    abs(start[2]) < 1e-8
                    and abs(end[2]) < 1e-8
                    and (abs(start[0] - end[0]) < 1e-8 or abs(start[1] - end[1]) < 1e-8)
                ):
                    manifest.grid_rules.append(
                        {
                            "layout": layout,
                            "handles": list(handles),
                            "start": start[:2],
                            "end": end[:2],
                        }
                    )
            if kind in OPAQUE_TYPES or "PROXY" in kind:
                issue(
                    "CAD_OPAQUE_CONTENT",
                    f"{kind} may contain text; native annotation extraction cannot inspect it.",
                    layout,
                    list(handles),
                )
            if kind in {"DIMENSION", "LEADER", "MLEADER", "MULTILEADER"}:
                try:
                    visit(entity.virtual_entities(), layout, handles, names, layer_name, shown)
                except CadError:
                    raise
                except (ValueError, AttributeError, ArithmeticError) as error:
                    issue(
                        "CAD_ANNOTATION_GEOMETRY_UNRESOLVED",
                        type(error).__name__,
                        layout,
                        list(handles),
                    )
                continue
            if kind not in TEXT_TYPES:
                continue
            if kind == "ATTDEF" and not entity.is_const:
                continue  # A variable attribute definition is not its instance value.
            if kind == "MTEXT":
                text = entity.all_columns_plain_text()
                raw = entity.all_columns_raw_content()
            elif kind in {"ATTRIB", "ATTDEF"} and entity.has_embedded_mtext_entity:
                embedded = entity.virtual_mtext_entity()
                text, raw = embedded.all_columns_plain_text(), embedded.all_columns_raw_content()
            else:
                text, raw = entity.plain_text(), entity.dxf.text
            rich = kind == "MTEXT" or (
                kind in {"ATTRIB", "ATTDEF"} and entity.has_embedded_mtext_entity
            )
            derivation, unresolved = {}, False
            if rich:
                text, derivation, unresolved = serialize_stacks(raw, text)
            if not text.strip():
                continue
            if "%<" in raw:
                issue(
                    "CAD_FIELD_NOT_EVALUATED",
                    "A dynamic field expression is retained literally; its displayed value is not established.",
                    layout,
                    list(handles),
                )
            if re.search(r"\\U\+[0-9A-Fa-f]{4}", text):
                issue(
                    "CAD_TEXT_ESCAPE_UNRESOLVED",
                    "A Unicode escape remains literal; its displayed interpretation is not established.",
                    layout,
                    list(handles),
                )
            if unresolved:
                issue(
                    "CAD_STACKED_TEXT_UNINTERPRETED",
                    "A stack is not a supported unsigned proper numeric fraction. Original MTEXT codes and stack tokens are retained; its mathematical interpretation is unresolved.",
                    layout,
                    list(handles),
                )
            insert = list(entity.dxf.get("insert", (0, 0, 0)))
            extrusion = list(entity.dxf.get("extrusion", (0, 0, 1)))
            height = entity.dxf.get("char_height" if kind == "MTEXT" else "height", None)
            rotation = entity.dxf.get("rotation", None)
            if not all(
                math.isfinite(v)
                for v in [
                    *insert,
                    *extrusion,
                    *([height] if height is not None else []),
                    *([rotation] if rotation is not None else []),
                ]
            ):
                raise CadError("CAD_NONFINITE_GEOMETRY: invalid annotation coordinates")
            counters["characters"] += len(text)
            if (
                len(manifest.annotations) >= MAX_ANNOTATIONS
                or counters["characters"] > MAX_CHARACTERS
            ):
                raise CadError("CAD_TEXT_LIMIT: annotation inventory exceeds the content budget")
            counters["hidden_annotations"] += int(not shown)
            text_bounds = []
            try:
                extent = bbox.extents([entity], fast=True)
                if extent.has_data:
                    text_bounds = [
                        extent.extmin.x,
                        extent.extmin.y,
                        extent.extmax.x,
                        extent.extmax.y,
                    ]
                    if rich:
                        recorder.records.clear()
                        frontend.draw_entity(entity, drawing_context.resolve_all(entity))
                        ink = recorder.player().bbox()
                        if ink.has_data:
                            text_bounds = [ink.extmin.x, ink.extmin.y, ink.extmax.x, ink.extmax.y]
                    if not all(math.isfinite(v) for v in text_bounds):
                        text_bounds = []
            except (ValueError, ArithmeticError, AttributeError):
                pass  # Missing bounds leave viewport membership explicitly unresolved.
            manifest.annotations.append(
                Annotation(
                    id=f"cad:annotation:{len(manifest.annotations):06}",
                    layout=layout,
                    entity_type=kind,
                    handles=list(handles),
                    layer=layer_name,
                    raw_text=raw,
                    text=text,
                    text_derivation=derivation,
                    tag=entity.dxf.get("tag", "") if kind in {"ATTRIB", "ATTDEF"} else "",
                    insert=insert,
                    extrusion=extrusion,
                    bounds=text_bounds,
                    height=height,
                    rotation=rotation,
                    visible=bool(shown),
                )
            )

    for name in chosen:
        manifest.layouts.append({"name": name, "pages": []})
        visit(doc.layouts.get(name), name)
    if "Model" not in chosen and any(doc.layouts.get(n).query("VIEWPORT") for n in chosen):
        visit(doc.modelspace(), "Model")
    from .grids import recover
    from .viewports import expand

    recover(manifest)
    expand(doc, manifest)
    manifest.counters = counters
    if not any(a.visible for a in manifest.annotations):
        raise CadError(
            "CAD_NO_NATIVE_TEXT: no visible native annotations; outlined or raster text needs a CAD export/OCR route"
        )

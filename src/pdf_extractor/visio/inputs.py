"""Recognize Visio containers before invoking the external import filter."""

import importlib.util
import re
import zipfile

from lxml import etree

from .contracts import MAX_BYTES, SUFFIXES, VisioError


def identify(path):
    suffix = path.suffix.lower()
    if suffix not in SUFFIXES:
        raise VisioError("VISIO_FORMAT_UNSUPPORTED: only VSD and VSDX are enabled")
    if not 0 < path.stat().st_size <= MAX_BYTES:
        raise VisioError("VISIO_INPUT_SIZE: input must be between 1 byte and 100 MiB")
    if suffix == ".vsd":
        if importlib.util.find_spec("olefile") is None:
            raise VisioError("VISIO_DEPENDENCIES_REQUIRED: install the optional [visio] extra")
        import olefile

        try:
            with olefile.OleFileIO(path) as package:
                if package.exists("EncryptedPackage") or package.exists("EncryptionInfo"):
                    raise VisioError("VISIO_ENCRYPTED: provide an approved decrypted export")
                if not package.exists("VisioDocument"):
                    raise VisioError("VISIO_CONTAINER_INVALID: missing native Visio stream")
        except VisioError:
            raise
        except (OSError, ValueError) as exc:
            raise VisioError("VISIO_CONTAINER_INVALID: not a recognized binary Visio file") from exc
        return "vsd"
    try:
        with zipfile.ZipFile(path) as package:
            entries = package.infolist()
            names = [e.filename for e in entries]
            if len(entries) > 2000 or sum(e.file_size for e in entries) > 512 * 1024 * 1024:
                raise VisioError("VISIO_PACKAGE_LIMIT: oversized Visio package")
            if len(names) != len(set(names)):
                raise VisioError("VISIO_PACKAGE_DUPLICATE: duplicate parts are ambiguous")
            for entry in entries:
                if (
                    "\\" in entry.filename
                    or entry.filename.startswith("/")
                    or re.match(r"^[A-Za-z]:", entry.filename)
                    or any(p in {"", ".", ".."} for p in entry.filename.rstrip("/").split("/"))
                ):
                    raise VisioError("VISIO_PACKAGE_PATH: unsafe package part name")
                if entry.flag_bits & 1:
                    raise VisioError("VISIO_ENCRYPTED: encrypted parts are unsupported")
                if entry.file_size > MAX_BYTES:
                    raise VisioError("VISIO_PACKAGE_LIMIT: oversized package part")
                if entry.file_size > 1024 * 1024 and entry.file_size > 1000 * max(
                    1, entry.compress_size
                ):
                    raise VisioError("VISIO_PACKAGE_LIMIT: excessive compression ratio")
            if not {"[Content_Types].xml", "visio/document.xml", "visio/pages/pages.xml"} <= set(
                names
            ):
                raise VisioError("VISIO_CONTAINER_INVALID: required Visio parts are missing")
            xml = etree.fromstring(
                package.read("[Content_Types].xml"),
                etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False),
            )
            if xml.getroottree().docinfo.doctype:
                raise VisioError("VISIO_XML_DTD: document types are unsupported")
            if not any(
                e.get("PartName") == "/visio/document.xml"
                and e.get("ContentType") == "application/vnd.ms-visio.drawing.main+xml"
                for e in xml
            ):
                raise VisioError("VISIO_CONTENT_TYPE: expected a non-macro Visio drawing")
    except (zipfile.BadZipFile, etree.XMLSyntaxError) as exc:
        raise VisioError("VISIO_CONTAINER_INVALID: invalid VSDX package") from exc
    return "vsdx"

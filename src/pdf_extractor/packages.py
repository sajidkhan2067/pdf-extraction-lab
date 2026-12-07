"""Bounded ZIP access without extracting attacker-supplied paths or loading XML entities."""

import re
import stat
import zipfile
from pathlib import PurePosixPath

from lxml import etree

MAX_MEMBERS = 2_000
MAX_MEMBER_BYTES = 100 * 1024 * 1024
MAX_TOTAL_BYTES = 512 * 1024 * 1024


def safe_name(name):
    if (
        not name
        or "\\" in name
        or "\x00" in name
        or re.match(r"^[A-Za-z]:", name)
        or name.startswith("/")
        or any(p in {"", ".", ".."} for p in name.rstrip("/").split("/"))
    ):
        raise ValueError("UNSAFE_ARCHIVE_PATH: absolute, ambiguous or parent paths are rejected")
    return str(PurePosixPath(name))


class Package:
    def __init__(self, path):
        if path.stat().st_size > MAX_MEMBER_BYTES:
            raise ValueError("PACKAGE_INPUT_LIMIT: package exceeds 100 MiB")
        try:
            self.archive = zipfile.ZipFile(path)
            entries = self.archive.infolist()
            if len(entries) > MAX_MEMBERS:
                raise ValueError("PACKAGE_MEMBER_LIMIT: package exceeds 2,000 entries")
            self.entries = {}
            total = 0
            for entry in entries:
                name = safe_name(entry.filename)
                if name in self.entries:
                    raise ValueError("DUPLICATE_PACKAGE_MEMBER: duplicate names are ambiguous")
                mode = entry.external_attr >> 16
                if stat.S_ISLNK(mode) or (stat.S_IFMT(mode) not in {0, stat.S_IFREG, stat.S_IFDIR}):
                    raise ValueError("UNSAFE_ARCHIVE_MEMBER: links and special files are rejected")
                if entry.file_size > MAX_MEMBER_BYTES:
                    raise ValueError("PACKAGE_MEMBER_LIMIT: expanded member exceeds 100 MiB")
                total += entry.file_size
                if total > MAX_TOTAL_BYTES:
                    raise ValueError("PACKAGE_EXPANSION_LIMIT: expanded package exceeds 512 MiB")
                if entry.file_size > 1024 * 1024 and entry.file_size > 1000 * max(
                    1, entry.compress_size
                ):
                    raise ValueError("PACKAGE_COMPRESSION_LIMIT: excessive compression ratio")
                self.entries[name] = entry
        except BaseException:
            if hasattr(self, "archive"):
                self.archive.close()
            raise

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.archive.close()

    def read(self, name):
        entry = self.entries[name]
        if entry.flag_bits & 1:
            raise ValueError(
                "ENCRYPTED_ARCHIVE_MEMBER: decrypt and upload through an approved route"
            )
        with self.archive.open(entry) as stream:
            data = stream.read(MAX_MEMBER_BYTES + 1)
            if len(data) > MAX_MEMBER_BYTES:
                raise ValueError("PACKAGE_MEMBER_LIMIT: expanded member exceeds 100 MiB")
        if len(data) != entry.file_size:
            raise ValueError("PACKAGE_MEMBER_SIZE_MISMATCH: incomplete member")
        return data

    def xml(self, name):
        root = etree.fromstring(
            self.read(name),
            parser=etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False),
        )
        if root.getroottree().docinfo.doctype:
            raise ValueError("PACKAGE_XML_DTD: document types are not accepted in Office parts")
        return root

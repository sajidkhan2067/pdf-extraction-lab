"""Local single-user job store with opaque IDs and atomic metadata writes."""

import json
import re
import threading
import uuid
from datetime import UTC, datetime

from .exports import atomic


class JobStore:
    def __init__(self, root):
        self.root = root.resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()

    def directory(self, identifier):
        if not re.fullmatch(r"[0-9a-f]{32}", identifier):
            raise FileNotFoundError("Unknown job")
        path = self.root / identifier
        if not path.is_dir():
            raise FileNotFoundError("Unknown job")
        return path

    def create(self, filename, options):
        identifier = uuid.uuid4().hex
        path = self.root / identifier
        path.mkdir()
        job = {
            "id": identifier,
            "filename": filename,
            "options": options,
            "status": "queued",
            "message": "Waiting to extract",
            "done": 0,
            "total": 1,
            "created_at": datetime.now(UTC).isoformat(),
            "error": None,
        }
        atomic(path / "job.json", json.dumps(job, indent=2))
        return job

    def read(self, identifier):
        with self.lock:
            return json.loads((self.directory(identifier) / "job.json").read_text())

    def update(self, identifier, **changes):
        with self.lock:
            job = self.read(identifier)
            job.update(changes)
            atomic(self.directory(identifier) / "job.json", json.dumps(job, indent=2))
            return job

    def list(self):
        jobs = []
        for file in self.root.glob("*/job.json"):
            try:
                jobs.append(json.loads(file.read_text()))
            except (ValueError, OSError):
                continue
        return sorted(jobs, key=lambda x: x["created_at"], reverse=True)

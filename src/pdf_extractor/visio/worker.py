"""Bound resource consumption for a local LibreOffice Draw conversion."""

import json
import os
import subprocess
import sys
from pathlib import Path

from .contracts import MAX_PDF_BYTES


def main():
    executable, source, output, profile, metadata = sys.argv[1:]
    if os.name == "posix":
        import resource

        resource.setrlimit(resource.RLIMIT_FSIZE, (MAX_PDF_BYTES, MAX_PDF_BYTES))
        memory = 4 * 1024 * 1024 * 1024
        resource.setrlimit(resource.RLIMIT_AS, (memory, memory))
    # A private profile prevents forwarding work to an unrelated running instance.
    version = subprocess.run(
        [executable, "--version"], check=True, capture_output=True, text=True, timeout=10
    ).stdout.strip()
    subprocess.run(
        [
            executable,
            "-env:UserInstallation=" + Path(profile).as_uri(),
            "--headless",
            "--nodefault",
            "--norestore",
            "--nofirststartwizard",
            "--infilter=Visio Document",
            "--convert-to",
            "pdf:draw_pdf_Export",
            "--outdir",
            output,
            source,
        ],
        check=True,
    )
    Path(metadata).write_text(json.dumps({"version": version}) + "\n")


if __name__ == "__main__":
    main()

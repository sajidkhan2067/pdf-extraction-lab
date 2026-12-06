"""Build the optional pinned CAD reader once, outside document processing."""

import argparse
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dotnet", default="dotnet", help="Approved .NET 10 SDK executable")
    parser.add_argument("--output", type=Path, default=ROOT / "build/cad_bridge")
    parser.add_argument("--nuget-config", type=Path, help="Approved internal feed configuration")
    args = parser.parse_args()
    project = ROOT / "tools/CadTextBridge/CadTextBridge.csproj"
    output = args.output.resolve()
    env = {
        **os.environ,
        "DOTNET_CLI_TELEMETRY_OPTOUT": "1",
        "DOTNET_SKIP_FIRST_TIME_EXPERIENCE": "1",
    }
    restore = [
        args.dotnet,
        "restore",
        str(project),
        "--runtime",
        "linux-x64",
        "-p:SelfContained=true",
        "--locked-mode",
    ]
    if args.nuget_config:
        restore.extend(["--configfile", str(args.nuget_config.resolve())])
    subprocess.run(restore, check=True, env=env)
    subprocess.run(
        [
            args.dotnet,
            "publish",
            str(project),
            "--no-restore",
            "--configuration",
            "Release",
            "--runtime",
            "linux-x64",
            "--self-contained",
            "true",
            "--output",
            str(output),
        ],
        check=True,
        env=env,
    )
    subprocess.run([str(output / "CadTextBridge"), "--version"], check=True, env=env)
    print("Set PDF_LAB_CAD_BRIDGE to " + str(output / "CadTextBridge"))


if __name__ == "__main__":
    main()

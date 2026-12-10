#!/usr/bin/env python3
"""Verify an extracted macOS archive and run the app's own smoke tests."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import plistlib
import subprocess
import tempfile


SMOKES = (
    "track-types",
    "engine-view-capabilities",
    "focused-defaults",
    "transition-pair-import-options",
    "translation-file",
    "translation-no-file",
    "mld5-false-uv-audio",
    "mld5-continuous-audio",
    "mld5-render-order-ui",
    "world-source-assembly",
    "ustx-importer",
    "ust-fidelity",
    "project-safety",
    "wav-export-options",
)


def verify(archive, reports):
    expected = archive.with_suffix(".zip.sha256").read_text(encoding="ascii").split()[0]
    if hashlib.sha256(archive.read_bytes()).hexdigest() != expected:
        raise SystemExit(f"Archive checksum mismatch: {archive}")

    with tempfile.TemporaryDirectory(prefix="hachi-extracted-") as directory:
        extracted = Path(directory)
        subprocess.run(["ditto", "-x", "-k", archive, extracted], check=True)
        manifest = json.loads((extracted / "file-manifest.json").read_text(encoding="utf-8"))
        for entry in manifest:
            file = extracted / entry["path"]
            if file.stat().st_size != entry["bytes"] or hashlib.sha256(file.read_bytes()).hexdigest() != entry["sha256"]:
                raise SystemExit(f"Package manifest mismatch: {entry['path']}")

        app = extracted / "HachiShifter Next.app"
        subprocess.run(["codesign", "--verify", "--deep", "--strict", app], check=True)
        with (app / "Contents/Info.plist").open("rb") as plist:
            executable = app / "Contents/MacOS" / plistlib.load(plist)["CFBundleExecutable"]
        architecture = subprocess.check_output(["lipo", "-archs", executable], text=True).strip()
        if architecture != "arm64":
            raise SystemExit(f"Expected arm64 executable, got {architecture}")
        linked = subprocess.check_output(["otool", "-L", executable], text=True)
        if "@rpath/libonnxruntime." not in linked:
            raise SystemExit("Expected an app-relative ONNX Runtime dependency")

        failed = []
        for case in SMOKES:
            output = reports / case
            output.mkdir()
            log = output / "output.log"
            env = {**os.environ, "HACHI_TEST_SETTINGS_DIR": str(output / "settings")}
            with log.open("wb") as stream:
                try:
                    result = subprocess.run(
                        [executable, f"--smoke-{case}", output], cwd=extracted, env=env,
                        stdout=stream, stderr=subprocess.STDOUT, timeout=180, check=False,
                    )
                    status = result.returncode
                except subprocess.TimeoutExpired:
                    status = "timeout"
            print(f"{case}: {'PASS' if status == 0 else f'FAIL ({status})'}", flush=True)
            if status != 0:
                failed.append(case)
                print(log.read_text(errors="replace")[-4000:], flush=True)
        if failed:
            raise SystemExit(f"{len(failed)} smoke checks failed. Logs: {reports}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--logs", type=Path, default=Path("validation/macos"))
    args = parser.parse_args()
    args.logs.mkdir(parents=True, exist_ok=True)
    reports = Path(tempfile.mkdtemp(prefix="smoke-", dir=args.logs.resolve()))
    print(f"Smoke logs: {reports}", flush=True)
    verify(args.archive.resolve(), reports)


if __name__ == "__main__":
    main()

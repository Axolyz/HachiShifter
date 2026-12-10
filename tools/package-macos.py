#!/usr/bin/env python3
"""Stage and archive an Apple Silicon app-only build."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import plistlib
import shutil
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parent.parent
APP_NAME = "HachiShifter Next.app"
PACKAGE = "HachiShifterNext-macos-arm64-app"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("build_directory", type=Path, nargs="?", default=ROOT / "build-macos")
    parser.add_argument("--output", type=Path, default=ROOT / "dist")
    args = parser.parse_args()

    bundle = args.build_directory / "HachiShifterNext_artefacts" / "Release" / APP_NAME
    archive = args.output / f"{PACKAGE}.zip"
    checksum = archive.with_suffix(".zip.sha256")
    if archive.exists() or checksum.exists():
        parser.error(f"Package already exists in {args.output}; use a fresh output directory")
    if not (bundle / "Contents/Info.plist").is_file():
        parser.error(f"Missing Release application: {bundle}")

    build_source = args.build_directory / "hachi-build-source.txt"
    if not build_source.is_file():
        parser.error("Run tools/build-macos.sh before packaging")
    commit, upstream, source_dirty = build_source.read_text(encoding="ascii").splitlines()
    dirty = source_dirty == "true"
    repository = os.environ.get("GITHUB_REPOSITORY")
    server = os.environ.get("GITHUB_SERVER_URL", "https://github.com")

    args.output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="hachi-package-", dir=args.output) as temporary:
        temp = Path(temporary)
        stage = temp / "stage"
        stage.mkdir()
        staged_app = stage / APP_NAME
        subprocess.run(["ditto", bundle, staged_app], check=True)

        contents = staged_app / "Contents"
        with (contents / "Info.plist").open("rb") as plist:
            info = plistlib.load(plist)
        executable = contents / "MacOS" / info["CFBundleExecutable"]
        dylibs = list((contents / "Frameworks").glob("libonnxruntime.*.dylib"))
        catalog = contents / "Resources/lang/translations.tsv"
        if len(dylibs) != 1 or not executable.is_file() or not catalog.is_file():
            parser.error("Application must contain the executable, ONNX Runtime and translation catalog")
        for file in contents.rglob("*"):
            if file.name in {"models", "engines", "site-packages"} or file.suffix.lower() in {
                ".onnx", ".npz", ".pt", ".pth", ".ckpt", ".safetensors",
            }:
                parser.error(f"Unexpected payload in app-only build: {file.relative_to(contents)}")

        subprocess.run(["codesign", "--force", "--sign", "-", dylibs[0]], check=True)
        subprocess.run(["codesign", "--force", "--sign", "-", staged_app], check=True)
        subprocess.run(["codesign", "--verify", "--deep", "--strict", staged_app], check=True)

        shutil.copy2(ROOT / "LICENSE", stage / "LICENSE")
        for relative in (
            "assets/toolbar-icons/LICENSE.txt", "docs/licenses/ciglet-NOTICE.txt",
            "third_party/libllsm2/LICENSE", "third_party/world/LICENSE.txt",
            "third_party/signalsmith-stretch/LICENSE.txt",
            "third_party/signalsmith-stretch/signalsmith-linear/LICENSE.txt",
        ):
            destination = stage / "licenses" / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / relative, destination)

        write_json(stage / "build-info.json", {
            "platform": "macOS", "architecture": "arm64", "profile": "app-only",
            "bundleIdentifier": info["CFBundleIdentifier"], "bundleVersion": info["CFBundleVersion"],
            "sourceCommit": commit, "sourceDirty": dirty, "upstreamCommit": upstream or None,
            "source": f"{server}/{repository}/tree/{commit}" if repository else None,
            "modelsIncluded": False, "diffSingerEngineIncluded": False, "signing": "ad-hoc",
            "translationSHA256": digest(catalog), "executableSHA256": digest(executable),
        })
        write_json(stage / "file-manifest.json", [
            {"path": file.relative_to(stage).as_posix(), "bytes": file.stat().st_size, "sha256": digest(file)}
            for file in sorted(stage.rglob("*")) if file.is_file()
        ])

        staged_archive = temp / archive.name
        subprocess.run(["ditto", "-c", "-k", "--sequesterRsrc", stage, staged_archive], check=True)
        staged_checksum = temp / checksum.name
        staged_checksum.write_text(f"{digest(staged_archive)}  {archive.name}\n", encoding="ascii")
        staged_archive.rename(archive)
        staged_checksum.rename(checksum)
    print(archive.resolve())


if __name__ == "__main__":
    main()

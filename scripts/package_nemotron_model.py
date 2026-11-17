#!/usr/bin/env python3
"""Write a Tralive import ZIP for the validated Nemotron Spanish ONNX export."""
import argparse
import hashlib
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

MODEL_ID = "nemotron_labs_unified_es"
MANIFEST = "tralive-asr-models-v1.txt"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("export", type=Path)
    parser.add_argument("notices", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    files = {name: args.export / name for name in (
        "encoder.int8.onnx", "decoder.onnx", "joiner.onnx", "tokens.txt")}
    files.update({name: args.notices / name for name in (
        "LICENSE.md", "README.md", "bias.md", "explainability.md", "privacy.md", "safety.md")})
    temporary = args.destination.with_suffix(".partial.zip")
    hashes = {name: digest(path) for name, path in files.items()}
    with ZipFile(temporary, "w", ZIP_DEFLATED, compresslevel=1) as archive:
        for name, path in files.items():
            archive.write(path, f"{MODEL_ID}/{name}")
        archive.writestr(MANIFEST, "".join(
            f"{hashes[name]}\t{path.stat().st_size}\t{MODEL_ID}/{name}\n"
            for name, path in files.items()))
    with ZipFile(temporary) as archive:
        for name, sha in hashes.items():
            with archive.open(f"{MODEL_ID}/{name}") as stream:
                assert hashlib.file_digest(stream, "sha256").hexdigest() == sha, name
    temporary.replace(args.destination)
    print(json.dumps({"bytes": args.destination.stat().st_size, "sha256": digest(args.destination),
                      "files": hashes}, indent=2))


if __name__ == "__main__":
    main()

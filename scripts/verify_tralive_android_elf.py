#!/usr/bin/env python3
"""Audit the shared-library graph and ARM64 load-segment alignment of a Tralive APK."""
import argparse
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile

SHERPA_ORT = "libtralive_sherpa_ort.so"
MOONSHINE_ORT = "libtralive_moonshine_ort.so"
MADLAD_ORT = "libonnxruntime.so"


def readelf(file, opt):
    return subprocess.check_output(["readelf", opt, str(file)], text=True)


def inspect(apk, madlad, arm64_only=False):
    alignment_failures = []
    with TemporaryDirectory() as temp, ZipFile(apk) as package:
        architectures = [("arm64-v8a", "AArch64")]
        if arm64_only:
            packaged = {p.split("/")[1] for p in package.namelist() if p.startswith("lib/") and p.endswith(".so")}
            if packaged != {"arm64-v8a"}:
                raise ValueError(f"Expected only arm64-v8a, found {sorted(packaged)}")
        else:
            architectures.append(("x86_64", "Advanced Micro Devices X86-64"))
        for abi, machine in architectures:
            prefix = f"lib/{abi}/"
            libs = {}
            for entry in package.infolist():
                if not entry.filename.startswith(prefix) or not entry.filename.endswith(".so"):
                    continue
                name = Path(entry.filename).name
                if name in libs:
                    raise ValueError(f"Duplicate {abi} library {name}")
                file = Path(temp) / name
                with package.open(entry) as payload, file.open("wb") as target:
                    while data := payload.read(262144):
                        target.write(data)
                if not any(machine in line for line in readelf(file, "-h").splitlines() if "Machine:" in line):
                    raise ValueError(f"Incorrect ELF architecture for {abi}/{name}")
                dynamic = readelf(file, "-dW")
                dependencies = re.findall(r"\(NEEDED\).*?\[(.*?)\]", dynamic)
                soname = re.findall(r"\(SONAME\).*?\[(.*?)\]", dynamic)
                libs[name] = (dependencies, soname)
                if abi == "arm64-v8a":
                    alignments = [int(line.split()[-1], 16) for line in readelf(file, "-lW").splitlines()
                                  if line.strip().startswith("LOAD ")]
                    if not alignments or min(alignments) < 16384:
                        alignment_failures.append(name)
                file.unlink()

            for provider in (SHERPA_ORT, MOONSHINE_ORT):
                if libs[provider][1] != [provider]:
                    raise ValueError(f"{abi}: unexpected SONAME for {provider}")
            check_dependency(libs, "libsherpa-onnx-jni.so", SHERPA_ORT)
            check_dependency(libs, "libmoonshine.so", MOONSHINE_ORT)
            for engine in ("libsherpa-onnx-jni.so", "libmoonshine.so", "libmoonshine-jni.so"):
                if MADLAD_ORT in libs[engine][0]:
                    raise ValueError(f"{abi}/{engine} still links to the generic ONNX Runtime")
            if madlad:
                check_dependency(libs, "libonnxruntime4j_jni.so", MADLAD_ORT)
                tokenizer = "libtralive_sentencepiece.so"
                if tokenizer not in libs or "libc++_shared.so" in libs[tokenizer][0]:
                    raise ValueError(f"{abi}: missing the static-runtime SentencePiece library")
            print(f"{abi}: verified {len(libs)} native libraries and the expected direct dependencies.")
    if alignment_failures:
        print("ARM64 libraries with LOAD alignment below 16 KiB:", ", ".join(sorted(alignment_failures)))
    else:
        print("All ARM64 native libraries have load-segment alignment of at least 16 KiB.")
    return not alignment_failures


def check_dependency(libs, library, provider):
    if provider not in libs or provider not in libs[library][0]:
        raise ValueError(f"{library} does not link to the packaged {provider}")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("apk", type=Path)
    cli.add_argument("--madlad", action="store_true")
    cli.add_argument("--require-16k", action="store_true")
    cli.add_argument("--arm64-only", action="store_true")
    args = cli.parse_args()
    aligned = inspect(args.apk, args.madlad, args.arm64_only)
    if args.require_16k and not aligned:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

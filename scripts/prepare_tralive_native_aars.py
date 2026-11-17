#!/usr/bin/env python3
"""Keep each vendor's Android ONNX ABI available to its own JNI library."""
import argparse
from hashlib import file_digest
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

MAVEN = "https://repo.maven.apache.org/maven2"
ORT = "libonnxruntime.so"
ABIS = {"arm64-v8a", "armeabi-v7a", "x86_64"}


def tool(*args):
    return subprocess.check_output(args, text=True).strip()


def download(group, artifact, version, work):
    filename = f"{artifact}-{version}.aar"
    target = work / filename
    url = f"{MAVEN}/{group.replace('.', '/')}/{artifact}/{version}/{filename}"
    subprocess.run(
        ["curl", "--fail", "--location", "--retry", "4", "--retry-all-errors",
         "--connect-timeout", "15", "--max-time", "180", "--output", str(target), url],
        check=True,
    )
    with target.open("rb") as source:
        print(f"{file_digest(source, 'sha256').hexdigest()}  {filename}", flush=True)
    return target


def is_runtime(name):
    pieces = name.split("/")
    return len(pieces) == 3 and pieces[0] == "jni" and pieces[1] in ABIS and pieces[2] == ORT


def patch_native(name, data, replacement, work):
    parts = name.split("/")
    if len(parts) != 3 or parts[0] != "jni" or parts[1] not in ABIS or not name.endswith(".so"):
        return name, data, False
    temporary = work / "native.so"
    temporary.write_bytes(data)
    opts = ("patchelf", "--page-size", "16384" if parts[1] == "arm64-v8a" else "4096")
    if is_runtime(name):
        tool(*opts, "--set-soname", replacement, str(temporary))
        assert tool("patchelf", "--print-soname", str(temporary)) == replacement
        return "/".join(parts[:2] + [replacement]), temporary.read_bytes(), False
    needed = tool("patchelf", "--print-needed", str(temporary)).splitlines()
    if ORT not in needed:
        return name, data, False
    tool(*opts, "--replace-needed", ORT, replacement, str(temporary))
    dependencies = tool("patchelf", "--print-needed", str(temporary)).splitlines()
    assert ORT not in dependencies and replacement in dependencies, name
    print(f"{name} links to {replacement}", flush=True)
    return name, temporary.read_bytes(), True


def prepare(vendor, runtime, output, replacement, work):
    links = set()
    bases = set()
    with ZipFile(vendor) as original, ZipFile(runtime) as runtime_aar, \
            ZipFile(output, "w", compression=ZIP_DEFLATED, compresslevel=1) as target:
        for entry in original.infolist():
            # Pull just the pinned C runtime. Its Android Java bindings would
            # conflict with the separate official package used by MADLAD.
            if not entry.is_dir() and not is_runtime(entry.filename):
                name, data, linked = patch_native(entry.filename, original.read(entry), replacement, work)
                target.writestr(name, data)
                if linked:
                    links.add(name.split("/")[1])
        for name in runtime_aar.namelist():
            if is_runtime(name):
                destination, data, _ = patch_native(name, runtime_aar.read(name), replacement, work)
                target.writestr(destination, data)
                bases.add(name.split("/")[1])
    if not {"arm64-v8a", "x86_64"}.issubset(links) or not links.issubset(bases):
        raise ValueError(f"{vendor.name}: native linkage coverage {sorted(links)} with runtimes {sorted(bases)}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--sherpa-aar", type=Path, help="Use a source-built Sherpa AAR with its own pinned runtime.")
    args = parser.parse_args()
    args.destination.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory() as temporary:
        work = Path(temporary)
        sherpa = args.sherpa_aar or download("com.bihe0832.android", "lib-sherpa-onnx", "8.6.10", work)
        sherpa_ort = args.sherpa_aar or download("com.bihe0832.android", "lib-onnx", "8.5.4", work)
        moonshine = download("ai.moonshine", "moonshine-voice", "0.1.6", work)
        prepare(sherpa, sherpa_ort, args.destination / "tralive-sherpa.aar", "libtralive_sherpa_ort.so", work)
        prepare(moonshine, moonshine, args.destination / "tralive-moonshine.aar", "libtralive_moonshine_ort.so", work)


if __name__ == "__main__":
    main()

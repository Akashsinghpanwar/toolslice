"""Release artifact content gate; run from a clean, reviewed Git checkout.

This does not publish artifacts. It verifies tracked tutorials, examples,
fixtures, tests, and runtime code against the locally built sdist and wheel.
"""
from __future__ import annotations

import argparse
from email.parser import BytesParser
from pathlib import Path, PurePosixPath
import subprocess
import tarfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
TOP = {"LICENSE", "README.md", "GUIDE.md", "CHANGELOG.md",
       "CONTRIBUTING.md", "RELEASING.md", "MANIFEST.in", "pyproject.toml"}
SDIST_METADATA = {"PKG-INFO", "setup.cfg"} | {
    "toolslice.egg-info/" + name for name in
    ("PKG-INFO", "SOURCES.txt", "dependency_links.txt", "entry_points.txt", "top_level.txt", "requires.txt")
}
WHEEL_METADATA = {"METADATA", "WHEEL", "entry_points.txt", "top_level.txt", "RECORD", "licenses/LICENSE"}


def tracked_files() -> set[str]:
    paths = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT)
    return {p.decode("utf-8") for p in paths.split(b"\0") if p}


def verify(wheel: Path, sdist: Path) -> tuple[int, int]:
    tracked = tracked_files()
    runtime = {p for p in tracked if p.startswith("toolslice/")}
    sources = TOP | runtime | {p for p in tracked if p.startswith(("examples/", "docs/", "tests/", "skills/"))}
    if not runtime or not sources <= tracked:
        raise ValueError("expected tracked source and runtime files")
    with tarfile.open(sdist, "r:gz") as archive:
        members = archive.getmembers()
        if not members:
            raise ValueError("empty source archive")
        names = [PurePosixPath(m.name) for m in members]
        roots = {n.parts[0] for n in names if n.parts}
        if len(roots) != 1 or any(n.is_absolute() or ".." in n.parts for n in names):
            raise ValueError("invalid source archive paths")
        by_path = {}
        for member, name in zip(members, names):
            if member.isdir():
                continue
            if not member.isfile() or len(name.parts) < 2:
                raise ValueError("unexpected non-file in source archive")
            relative = str(PurePosixPath(*name.parts[1:]))
            if relative in by_path:
                raise ValueError("duplicate source archive path")
            by_path[relative] = member
        if set(by_path) - sources - SDIST_METADATA:
            raise ValueError("unexpected file in source archive; inspect archive before distribution")
        for file in sorted(sources):
            member = by_path.get(file)
            if member is None:
                raise ValueError(f"source archive missing tracked file: {file}")
            if archive.extractfile(member).read() != (ROOT / file).read_bytes():
                raise ValueError(f"source archive differs from checkout: {file}")
        if "PKG-INFO" not in by_path:
            raise ValueError("source metadata missing")
        info = archive.extractfile(by_path["PKG-INFO"]).read()
        source_metadata = BytesParser().parsebytes(info)
    with zipfile.ZipFile(wheel) as archive:
        names = archive.namelist()
        if len(set(names)) != len(names) or any(PurePosixPath(n).is_absolute()
                                                or ".." in PurePosixPath(n).parts for n in names):
            raise ValueError("invalid or duplicate wheel paths")
        for file in sorted(runtime):
            if file not in names:
                raise ValueError(f"wheel missing runtime file: {file}")
            if archive.read(file) != (ROOT / file).read_bytes():
                raise ValueError(f"wheel differs from checkout: {file}")
        metadata_files = [n for n in names if n.endswith(".dist-info/METADATA")]
        if len(metadata_files) != 1:
            raise ValueError("wheel requires one metadata file")
        prefix = metadata_files[0].removesuffix("METADATA")
        expected_metadata = {prefix + name for name in WHEEL_METADATA}
        if not expected_metadata <= set(names):
            raise ValueError("wheel metadata file missing")
        if set(names) - runtime - expected_metadata:
            raise ValueError("unexpected file in wheel; inspect archive before distribution")
        if prefix + "licenses/LICENSE" not in names or archive.read(prefix + "licenses/LICENSE") != (ROOT / "LICENSE").read_bytes():
            raise ValueError("wheel license missing or differs from checkout")
        wheel_metadata = BytesParser().parsebytes(archive.read(metadata_files[0]))
        for metadata in (source_metadata, wheel_metadata):
            if metadata["Name"] != "toolslice" or not metadata["Version"]:
                raise ValueError("invalid distribution identity")
            # The core is dependency-free. The only declared dependency is
            # deliberately constrained to the optional tokenizer extra.
            requirements = ["".join(r.split()).replace("'", '"')
                            for r in metadata.get_all("Requires-Dist", [])]
            if requirements != ['tiktoken>=0.7;extra=="tokens"'] or metadata.get_all("Provides-Extra", []) != ["tokens"]:
                raise ValueError("unexpected runtime dependency or tokenizer extra metadata")
        if source_metadata["Version"] != wheel_metadata["Version"]:
            raise ValueError("source and wheel versions differ")
    return len(sources), len(runtime)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("wheel", type=Path)
    p.add_argument("sdist", type=Path)
    args = p.parse_args()
    source_count, runtime_count = verify(args.wheel, args.sdist)
    print(f"Verified {source_count} tracked source files and {runtime_count} wheel runtime files.")


if __name__ == "__main__":
    main()

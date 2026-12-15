"""Archive a validated static build and promote or roll back a local release pointer."""

import argparse
import json
import re
import shutil
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory

from ..phase5a.workflow import canonical
from ..phase5b.publish import signature
from ..sources import PipelineError
from .inputs import ROOT, WORK, digest
from .publish import atomic_file


def inventory(site):
    output = {}
    for file in sorted(site.rglob("*")):
        if file.is_symlink():
            raise PipelineError("Static build contains a symbolic link")
        if file.is_file():
            name = file.relative_to(site).as_posix()
            if (
                not re.fullmatch(r"[a-zA-Z0-9_.\/-]+", name)
                or ".." in PurePosixPath(name).parts
            ):
                raise PipelineError("Invalid static build filename")
            output[name] = signature(file.read_bytes())
    if "index.html" not in output:
        raise PipelineError("Static build has no index")
    return output


def archive(site, vault):
    site = site.resolve()
    payload = canonical({"schema": 1, "files": inventory(site)})
    version = digest(payload)
    root = vault / "bundles"
    root.mkdir(parents=True, exist_ok=True)
    target = root / version
    if not target.exists():
        with TemporaryDirectory(dir=root) as temp:
            candidate = Path(temp) / version
            shutil.copytree(site, candidate / "site", symlinks=True)
            (candidate / "manifest.json").write_bytes(payload)
            verify(candidate, version)
            candidate.rename(target)
    verify(target, version)
    return version


def verify(package, version):
    if (
        package.is_symlink()
        or (package / "site").is_symlink()
        or (package / "manifest.json").is_symlink()
    ):
        raise PipelineError("Unsafe archived release")
    contents = (package / "manifest.json").read_bytes()
    if digest(contents) != version:
        raise PipelineError("Archived static build manifest does not match its digest")
    manifest = json.loads(contents)
    if manifest != {"schema": 1, "files": inventory(package / "site")}:
        raise PipelineError("Archived static assets failed verification")


def promote(vault, version):
    if not re.fullmatch(r"[a-f0-9]{64}", version):
        raise PipelineError("Use a complete hexadecimal release digest")
    verify(vault / "bundles" / version, version)
    atomic_file(vault / "current.json", canonical({"schema": 1, "version": version}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("archive", "promote", "rollback"))
    parser.add_argument("digest", nargs="?")
    options = parser.parse_args()
    vault = WORK / "release-vault"
    if options.action == "archive":
        print(archive(ROOT / "dist", vault))
    elif options.digest:
        promote(vault, options.digest)
        print(f"Verified and selected local build {options.digest}")
    else:
        parser.error("A verified archive digest is required")

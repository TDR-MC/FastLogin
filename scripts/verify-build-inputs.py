#!/usr/bin/env python3
#
# SPDX-License-Identifier: MIT
#
# The MIT License (MIT)
#
# Copyright (c) 2026 TDR-MC contributors
#
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:
#
# The above copyright notice and this permission notice shall be included in all
# copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
# SOFTWARE.
#
"""Fail a FastLogin build when a locked Maven or vendored input has drifted."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from xml.etree import ElementTree


ROOT = Path(__file__).resolve().parents[1]
LOCK = ROOT / "docs" / "BUILD_INPUTS.json"


def file_hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify(path: Path, expected: str, label: str, errors: list[str]) -> None:
    if not path.is_file():
        errors.append(f"{label}: missing {path}")
    elif file_hash(path) != expected:
        errors.append(f"{label}: SHA-256 mismatch for {path}")


def resolution_batches(artifacts: list[dict]) -> list[list[dict]]:
    """Keep every locked version, with each G:A appearing once per Maven model."""
    batches: list[list[dict]] = []
    occurrences: dict[str, int] = {}
    for artifact in artifacts:
        coordinate = artifact["coordinate"]
        index = occurrences.get(coordinate, 0)
        occurrences[coordinate] = index + 1
        if index == len(batches):
            batches.append([])
        batches[index].append(artifact)
    return batches


def resolver_project(lock: dict, artifacts: list[dict]) -> ElementTree.Element:
    """Create one conflict-free project without touching the FastLogin POMs."""
    project = ElementTree.Element("project")
    for key, value in (
        ("modelVersion", "4.0.0"),
        ("groupId", "ru.tdr.build"),
        ("artifactId", "fastlogin-input-resolver"),
        ("version", "1"),
    ):
        ElementTree.SubElement(project, key).text = value
    repositories = ElementTree.SubElement(project, "repositories")
    for source in lock["repositories"]:
        repository = ElementTree.SubElement(repositories, "repository")
        ElementTree.SubElement(repository, "id").text = source["id"]
        ElementTree.SubElement(repository, "url").text = source["url"]
    dependencies = ElementTree.SubElement(project, "dependencies")
    for artifact in artifacts:
        group_id, artifact_id = artifact["coordinate"].split(":", 1)
        dependency = ElementTree.SubElement(dependencies, "dependency")
        ElementTree.SubElement(dependency, "groupId").text = group_id
        ElementTree.SubElement(dependency, "artifactId").text = artifact_id
        ElementTree.SubElement(dependency, "version").text = artifact["version"]
        exclusions = ElementTree.SubElement(dependency, "exclusions")
        exclusion = ElementTree.SubElement(exclusions, "exclusion")
        ElementTree.SubElement(exclusion, "groupId").text = "*"
        ElementTree.SubElement(exclusion, "artifactId").text = "*"
    return project


def resolve_locked(lock: dict, maven_repo: Path, maven_bin: str) -> int:
    """Fetch all locked versions without Maven mediation or source compilation."""
    with tempfile.TemporaryDirectory(prefix="fastlogin-inputs-") as directory:
        for index, artifacts in enumerate(resolution_batches(lock["maven"])):
            pom = Path(directory) / f"pom-{index}.xml"
            ElementTree.ElementTree(resolver_project(lock, artifacts)).write(
                pom, encoding="utf-8", xml_declaration=True
            )
            command = [
                maven_bin,
                "--batch-mode",
                "--no-snapshot-updates",
                "--strict-checksums",
                f"-Dmaven.repo.local={maven_repo}",
                "-f",
                str(pom),
                "org.apache.maven.plugins:maven-dependency-plugin:3.7.0:resolve",
                "-DexcludeTransitive=true",
            ]
            try:
                result = subprocess.run(command, check=False).returncode
            except FileNotFoundError:
                print(f"Maven executable not found: {maven_bin}", file=sys.stderr)
                return 1
            if result != 0:
                return result
    return 0


def tree_paths(module: str, candidate_2641: bool) -> tuple[Path, Path]:
    build = ROOT / module / "target"
    if candidate_2641:
        build = build / "mc-26.4.1-candidate"
    suffix = "-26.4.1" if candidate_2641 and module in {"bukkit", "velocity"} else ""
    return build / "dependency-tree.txt", ROOT / "docs" / "dependency-tree" / f"{module}{suffix}.txt"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--maven-repo",
        type=Path,
        default=Path.home() / ".m2" / "repository",
        help="Maven local repository (default: ~/.m2/repository)",
    )
    parser.add_argument("--resolve", action="store_true", help="resolve locked JARs without compiling sources")
    parser.add_argument("--maven-bin", default="mvn", help="Maven executable for --resolve")
    parser.add_argument("--mc-26.4.1", dest="candidate_2641", action="store_true",
                        help="verify the mc-26.4.1-candidate graph and additional locked inputs")
    args = parser.parse_args()
    lock = json.loads(LOCK.read_text(encoding="utf-8"))
    if args.candidate_2641:
        extra = json.loads((ROOT / "docs" / "BUILD_INPUTS.26.4.1.json").read_text(encoding="utf-8"))
        lock["maven"].extend(extra["maven"])
    if args.resolve and resolve_locked(lock, args.maven_repo, args.maven_bin) != 0:
        return 1
    errors: list[str] = []
    count = 0

    for artifact in lock["maven"]:
        relative_dir = Path(artifact["repository_path"])
        if relative_dir.is_absolute() or ".." in relative_dir.parts:
            errors.append(f"invalid Maven path: {relative_dir}")
            continue
        artifact_dir = args.maven_repo / relative_dir
        versions = {artifact["version"], artifact["resolved_version"]}
        for version in versions:
            for extension in ("jar", "pom"):
                name = f'{artifact["artifact_id"]}-{version}.{extension}'
                verify(
                    artifact_dir / name,
                    artifact[f"{extension}_sha256"],
                    artifact["coordinate"],
                    errors,
                )
                count += 1

    for artifact in lock["vendored"]:
        relative_path = Path(artifact["path"])
        if relative_path.is_absolute() or ".." in relative_path.parts:
            errors.append(f"invalid vendored path: {relative_path}")
            continue
        verify(ROOT / relative_path, artifact["sha256"], str(relative_path), errors)
        count += 1

    for module in ("core", "bukkit", "bungee", "velocity"):
        actual, expected = tree_paths(module, args.candidate_2641)
        if not actual.is_file():
            errors.append(f"{module}: generate dependency tree before verification")
        elif actual.read_bytes() != expected.read_bytes():
            errors.append(f"{module}: resolved dependency tree differs from lock")
        count += 1

    for error in errors:
        print(error, file=sys.stderr)
    if errors:
        print(f"Build-input verification failed: {len(errors)} error(s)", file=sys.stderr)
        return 1
    print(f"Build-input verification passed: {count} files match SHA-256")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

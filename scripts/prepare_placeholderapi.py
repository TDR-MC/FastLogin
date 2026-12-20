#!/usr/bin/env python3
#
# SPDX-License-Identifier: MIT
#
# The MIT License (MIT)
#
# Copyright (c) 2015-2024 games647 and contributors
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

# PlaceholderAPI dependency checks Copyright (c) 2026 TDR-MC contributors
"""Hydrate only the provided PlaceholderAPI 2.11.6 compile dependency in CI."""
import argparse
import hashlib
import os
from pathlib import Path
import tempfile
from urllib.request import build_opener, HTTPRedirectHandler, Request

RELATIVE = Path("me/clip/placeholderapi/2.11.6")
BASENAME = "placeholderapi-2.11.6"
PUBLISHED_JAR = "b20cb09db1cd79f76b9172e5114dfde6f34c558069e3bd7b72b14f718bc5dffd"
PUBLISHED_POM = "12537a6e697a7f0407ab6cd282667d8a13482bbdab01119cc5cb81bf9e320823"
MODRINTH_JAR = "bfea0f235da9e9d576577215acb50c74bb8122e03dcd988315b61145c7b61727"
MIRROR_POM = "6e4adb97ace58900104132e5a6f149dd5849aa32eab20b5d5de228bfe8e935dc"
JAR_URL = "https://cdn.modrinth.com/data/lKEzGugV/versions/vkuwyUC6/PlaceholderAPI-2.11.6.jar"
POM_URL = "https://repo.minebench.de/me/clip/placeholderapi/2.11.6/placeholderapi-2.11.6.pom"
LIMIT = 1024 * 1024


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise ValueError("unexpected redirect for locked artifact")


def fetch(url):
    request = Request(url, headers={"User-Agent": "FastLogin build (+https://github.com/TDR-MC/FastLogin)"})
    with build_opener(NoRedirect).open(request, timeout=30) as response:
        if response.status != 200:
            raise ValueError("unexpected response for locked artifact")
        return response.read(LIMIT + 1)


def checked(data, allowed):
    if len(data) > LIMIT or hashlib.sha256(data).hexdigest() not in allowed:
        raise ValueError("PlaceholderAPI 2.11.6 checksum mismatch")
    return data


def prepare(repo, offline=False):
    target = repo / RELATIVE
    for part in (target, *target.parents):
        if part.is_symlink():
            raise ValueError("linked Maven repository location")
    pending = {}
    for ext, allowed in (("jar", (PUBLISHED_JAR, MODRINTH_JAR)), ("pom", (PUBLISHED_POM, MIRROR_POM))):
        path = target / (BASENAME + "." + ext)
        if path.is_symlink():
            raise ValueError("linked dependency")
        if path.is_file():
            with path.open("rb") as stream:
                checked(stream.read(LIMIT + 1), allowed)
        elif offline or path.exists():
            raise ValueError("absent or invalid locked dependency")
        elif ext == "jar":
            pending[path] = checked(fetch(JAR_URL), (MODRINTH_JAR,))
        else:
            pom = checked(fetch(POM_URL), (MIRROR_POM,))
            # The mirror uses LF. Recover and verify the original Maven POM.
            pending[path] = checked(pom.replace(b"\n", b"\r\n"), (PUBLISHED_POM,))
    if pending:
        target.mkdir(parents=True, exist_ok=True)
        for path, data in pending.items():
            with tempfile.NamedTemporaryFile(dir=target) as staged:
                staged.write(data)
                staged.flush()
                # Never replace a concurrently installed artifact.
                os.link(staged.name, path)
        prepare(repo, offline=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--maven-repo", type=Path, default=Path.home() / ".m2" / "repository")
    parser.add_argument("--offline", action="store_true", help="only verify the cached files")
    args = parser.parse_args()
    prepare(args.maven_repo, args.offline)
    print("PlaceholderAPI compile inputs verified")

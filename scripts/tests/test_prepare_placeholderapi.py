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
"""Offline and negative cases for the CI-only PlaceholderAPI input."""
import hashlib
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import prepare_placeholderapi as prep


def digest(data):
    return hashlib.sha256(data).hexdigest()


class PlaceholderTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name)
        self.jar = self.repo / prep.RELATIVE / (prep.BASENAME + ".jar")
        self.pom = self.jar.with_suffix(".pom")
        self.other = self.repo / "unrelated.jar"
        self.other.write_bytes(b"untouched")
        overrides = patch.multiple(prep, PUBLISHED_JAR=digest(b"original"), MODRINTH_JAR=digest(b"jar"),
                                   PUBLISHED_POM=digest(b"pom\r\n"), MIRROR_POM=digest(b"pom\n"))
        overrides.start()
        self.addCleanup(overrides.stop)

    def tearDown(self):
        self.assertEqual(self.other.read_bytes(), b"untouched")
        self.assertTrue(all(f in (self.other, self.jar, self.pom)
                            for f in self.repo.rglob("*") if f.is_file()))

    def test_fill_then_offline(self):
        with patch.object(prep, "fetch", side_effect=[b"jar", b"pom\n"]) as fetch:
            prep.prepare(self.repo)
            self.assertEqual([x.args[0] for x in fetch.call_args_list], [prep.JAR_URL, prep.POM_URL])
            prep.prepare(self.repo, offline=True)
        self.assertEqual(self.jar.read_bytes(), b"jar")
        self.assertEqual(self.pom.read_bytes(), b"pom\r\n")

    def test_existing_maven_inputs_preserved(self):
        self.jar.parent.mkdir(parents=True)
        self.jar.write_bytes(b"original")
        self.pom.write_bytes(b"pom\r\n")
        with patch.object(prep, "fetch", side_effect=AssertionError):
            prep.prepare(self.repo)
        self.assertEqual(self.jar.read_bytes(), b"original")

    def test_poisoned_downloads_never_published(self):
        for responses in ([b"corrupt"], [b"jar", b"corrupt"]):
            with patch.object(prep, "fetch", side_effect=responses), self.assertRaises(ValueError):
                prep.prepare(self.repo)
            self.assertFalse(self.jar.exists())
            self.assertFalse(self.pom.exists())

    def test_offline_missing_and_corrupt_cache(self):
        with patch.object(prep, "fetch", side_effect=AssertionError):
            with self.assertRaises(ValueError):
                prep.prepare(self.repo, offline=True)
            self.jar.parent.mkdir(parents=True)
            self.jar.write_bytes(b"corrupt")
            with self.assertRaises(ValueError):
                prep.prepare(self.repo)
            self.assertEqual(self.jar.read_bytes(), b"corrupt")

    def test_linked_path_rejected(self):
        self.jar.parent.mkdir(parents=True)
        self.jar.symlink_to(self.other)
        with self.assertRaises(ValueError):
            prep.prepare(self.repo)

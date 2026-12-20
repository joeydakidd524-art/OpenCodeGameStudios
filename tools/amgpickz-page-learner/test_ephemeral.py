#!/usr/bin/env python3
"""Tests for ephemeral.py - run: python3 -m unittest test_ephemeral"""
import tempfile
import unittest
from pathlib import Path

import ephemeral


class EphemeralTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.old = ephemeral.REGISTRY
        ephemeral.REGISTRY = self.root / "data" / "ephemeral.json"
        self.src = self.root / "drafts" / "2026-01-01.md"
        self.src.parent.mkdir(parents=True)
        self.mirror = self.root / "Download" / "2026-01-01.md"
        self.mirror.parent.mkdir(parents=True)

    def tearDown(self):
        ephemeral.REGISTRY = self.old
        self.tmp.cleanup()

    @staticmethod
    def write(path, text):
        path.write_text(text, encoding="utf-8")

    def test_unused_file_expires_with_mirror(self):
        self.write(self.src, "post one")
        self.write(self.mirror, "post one")
        ephemeral.track(self.src, self.mirror)
        deleted, kept = ephemeral.expire(ttl_minutes=0)
        self.assertEqual(deleted, [str(self.src)])
        self.assertEqual(kept, [])
        self.assertFalse(self.src.exists())
        self.assertFalse(self.mirror.exists())
        self.assertEqual(ephemeral._load(), [])

    def test_file_within_ttl_survives(self):
        self.write(self.src, "post one")
        ephemeral.track(self.src)
        deleted, _ = ephemeral.expire(ttl_minutes=8)
        self.assertEqual(deleted, [])
        self.assertTrue(self.src.exists())
        self.assertEqual(len(ephemeral._load()), 1)

    def test_edited_file_is_kept(self):
        self.write(self.src, "post one")
        ephemeral.track(self.src)
        self.write(self.src, "post one - edited by me")
        deleted, kept = ephemeral.expire(ttl_minutes=0)
        self.assertEqual(deleted, [])
        self.assertEqual(kept, [str(self.src)])
        self.assertTrue(self.src.exists())
        self.assertEqual(ephemeral._load(), [])

    def test_retrack_updates_snapshot_and_window(self):
        self.write(self.src, "a")
        ephemeral.track(self.src)
        first = ephemeral._load()[0]["created"]
        self.write(self.src, "bb")
        ephemeral.track(self.src)
        entries = ephemeral._load()
        self.assertEqual(len(entries), 1)
        self.assertGreaterEqual(entries[0]["created"], first)
        self.assertEqual(entries[0]["snap"], ephemeral._snapshot(self.src))

    def test_edited_mirror_is_kept(self):
        self.write(self.src, "post one")
        self.write(self.mirror, "post one")
        ephemeral.track(self.src, self.mirror)
        self.write(self.mirror, "post one - edited in Downloads")
        deleted, kept = ephemeral.expire(ttl_minutes=0)
        self.assertEqual(deleted, [])
        self.assertEqual(kept, [str(self.src)])
        self.assertTrue(self.src.exists())
        self.assertTrue(self.mirror.exists())

    def test_bot_rewrite_restarts_the_window(self):
        self.write(self.src, "post one")
        ephemeral.track(self.src)
        first = ephemeral._load()[0]["created"]
        self.write(self.src, "post one\npost two")
        ephemeral.track(self.src)
        entry = ephemeral._load()[0]
        self.assertGreaterEqual(entry["created"], first)
        deleted, _ = ephemeral.expire(ttl_minutes=8)
        self.assertEqual(deleted, [])
        self.assertTrue(self.src.exists())

    def test_moved_file_is_not_deleted(self):
        self.write(self.src, "post one")
        ephemeral.track(self.src)
        moved = self.root / "kept.md"
        self.src.rename(moved)
        deleted, kept = ephemeral.expire(ttl_minutes=0)
        self.assertEqual(deleted, [])
        self.assertEqual(kept, [str(self.src)])
        self.assertTrue(moved.exists())
        self.assertEqual(ephemeral._load(), [])


if __name__ == "__main__":
    unittest.main()

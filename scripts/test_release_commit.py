"""Tests for release_commit.py: the commit-building logic, with no network."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from release_commit import (  # noqa: E402
    RAW_DIFF_ARGS,
    Change,
    ReleaseCommitError,
    check_made_commit,
    commit_payload,
    parse_raw_diff,
    tree_entries,
)

BLOB_A = "a" * 40
BLOB_B = "b" * 40
ZERO = "0" * 40


def record(src_mode: str, dst_mode: str, dst_sha: str, status: str, path: str) -> bytes:
    return f":{src_mode} {dst_mode} {ZERO} {dst_sha} {status}\0{path}\0".encode()


class ParseRawDiffTest(unittest.TestCase):
    def test_modify_add_and_delete(self) -> None:
        raw = (
            record("100644", "100644", BLOB_A, "M", "packages/x/package.json")
            + record("000000", "100644", BLOB_B, "A", "packages/x/CHANGELOG.md")
            + record("100644", "000000", ZERO, "D", ".changeset/gone.md")
        )
        self.assertEqual(
            parse_raw_diff(raw),
            [
                Change("packages/x/package.json", "100644", BLOB_A),
                Change("packages/x/CHANGELOG.md", "100644", BLOB_B),
                Change(".changeset/gone.md", "100644", None),
            ],
        )

    def test_empty_diff_has_no_changes(self) -> None:
        self.assertEqual(parse_raw_diff(b""), [])

    def test_submodule_entry_is_refused(self) -> None:
        raw = record("000000", "160000", BLOB_A, "A", "vendor/sub")
        with self.assertRaises(ReleaseCommitError):
            parse_raw_diff(raw)

    def test_symlink_is_kept(self) -> None:
        raw = record("000000", "120000", BLOB_A, "A", "link")
        self.assertEqual(parse_raw_diff(raw), [Change("link", "120000", BLOB_A)])


class RawDiffArgsTest(unittest.TestCase):
    def test_blob_ids_are_not_abbreviated(self) -> None:
        self.assertIn("--no-abbrev", RAW_DIFF_ARGS)

    def test_no_abbrev_is_before_the_refs(self) -> None:
        self.assertEqual(RAW_DIFF_ARGS[-1], "HEAD")


class PayloadTest(unittest.TestCase):
    def test_payload_names_no_author_or_committer(self) -> None:
        payload = commit_payload("chore: version packages", "t" * 40, "p" * 40)
        self.assertEqual(
            payload,
            {"message": "chore: version packages", "tree": "t" * 40, "parents": ["p" * 40]},
        )
        self.assertNotIn("author", payload)
        self.assertNotIn("committer", payload)

    def test_deletion_is_a_null_sha_entry(self) -> None:
        entries = tree_entries([Change(".changeset/gone.md", "100644", None)])
        self.assertEqual(
            entries,
            [{"path": ".changeset/gone.md", "mode": "100644", "type": "blob", "sha": None}],
        )


class CheckMadeCommitTest(unittest.TestCase):
    TREE = "c" * 40

    def reply(self, tree: str = TREE, verified: object = True) -> dict[str, object]:
        return {
            "sha": "d" * 40,
            "tree": {"sha": tree},
            "verification": {"verified": verified, "reason": "valid"},
        }

    def test_verified_matching_commit_is_returned(self) -> None:
        self.assertEqual(check_made_commit(self.reply(), self.TREE), "d" * 40)

    def test_unverified_commit_is_refused(self) -> None:
        with self.assertRaises(ReleaseCommitError):
            check_made_commit(self.reply(verified=False), self.TREE)

    def test_tree_mismatch_is_refused(self) -> None:
        with self.assertRaises(ReleaseCommitError):
            check_made_commit(self.reply(tree="e" * 40), self.TREE)


if __name__ == "__main__":
    unittest.main()

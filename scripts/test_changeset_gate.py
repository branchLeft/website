"""Tests for changeset_gate.py. Run: python3 -m unittest scripts/test_changeset_gate.py"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import changeset_gate as gate  # noqa: E402

GOOD = '---\n"branchleft-website": minor\n---\nA reader sees this change.\n'


class ShippedSurfaceTest(unittest.TestCase):
    def test_source_content_and_assets_are_shipped(self) -> None:
        for path in (
            "app/routes/about.tsx",
            "public/favicon-32.png",
            "brand/branchLeft-logo.png",
            "server/metrics.mjs",
            "deploy/compose.yml",
            "Dockerfile",
            "package.json",
            "vite.config.ts",
        ):
            self.assertTrue(gate.is_shipped(path), path)

    def test_tests_docs_lockfile_and_ci_tooling_are_not_shipped(self) -> None:
        for path in (
            "app/lib/meta.test.ts",
            "app/routes/x.spec.tsx",
            "tests/home.spec.ts",
            "README.md",
            "deploy/RUNBOOK-app1-website.md",
            "pnpm-lock.yaml",
            "deploy/ci/compose_smoke.py",
            "scripts/changeset_gate.py",
            ".github/workflows/ci.yml",
            ".changeset/quiet-owls.md",
        ):
            self.assertFalse(gate.is_shipped(path), path)


class FragmentTest(unittest.TestCase):
    def test_fragment_path_is_one_level_under_changeset_dir(self) -> None:
        self.assertTrue(gate.is_fragment(".changeset/brave-cats.md"))
        self.assertFalse(gate.is_fragment(".changeset/README.md"))
        self.assertFalse(gate.is_fragment(".changeset/sub/a.md"))

    def test_well_formed_fragment_passes(self) -> None:
        self.assertIsNone(gate.fragment_error(GOOD))

    def test_empty_front_matter_is_a_valid_opt_out(self) -> None:
        self.assertIsNone(gate.fragment_error("---\n---\n"))

    def test_bump_none_and_old_bump_key_fail(self) -> None:
        self.assertIsNotNone(gate.fragment_error("---\nbump: none\n---\nQuiet.\n"))
        self.assertIsNotNone(gate.fragment_error("---\nbump: minor\n---\nX\n"))

    def test_bad_bump_value_fails(self) -> None:
        text = '---\n"branchleft-website": huge\n---\nX\n'
        self.assertIsNotNone(gate.fragment_error(text))

    def test_other_package_name_fails(self) -> None:
        text = '---\n"other-pkg": patch\n---\nX\n'
        self.assertIsNotNone(gate.fragment_error(text))

    def test_missing_front_matter_fails(self) -> None:
        self.assertIsNotNone(gate.fragment_error("bump: minor\nSummary\n"))

    def test_extra_key_fails(self) -> None:
        text = '---\n"branchleft-website": minor\n"other": patch\n---\nSummary\n'
        self.assertIsNotNone(gate.fragment_error(text))

    def test_missing_summary_fails(self) -> None:
        text = '---\n"branchleft-website": patch\n---\n\n'
        self.assertIsNotNone(gate.fragment_error(text))


class ReleasePullRequestTest(unittest.TestCase):
    def test_release_pull_request_is_exempt(self) -> None:
        changes = [("M", "package.json"), ("A", "CHANGELOG.md"), ("D", ".changeset/c.md")]
        self.assertTrue(
            gate.is_release_pull_request(
                gate.RELEASE_BRANCH, gate.RELEASE_AUTHOR, changes, lambda _: True
            )
        )

    def test_other_branch_or_author_is_not_exempt(self) -> None:
        changes = [("D", ".changeset/c.md")]
        self.assertFalse(
            gate.is_release_pull_request("feature/x", gate.RELEASE_AUTHOR, changes, lambda _: True)
        )
        self.assertFalse(
            gate.is_release_pull_request(
                gate.RELEASE_BRANCH, "branchleft-agent[bot]", changes, lambda _: True
            )
        )

    def test_release_pull_request_with_code_change_is_not_exempt(self) -> None:
        changes = [("D", ".changeset/c.md"), ("M", "app/routes/x.tsx")]
        self.assertFalse(
            gate.is_release_pull_request(
                gate.RELEASE_BRANCH, gate.RELEASE_AUTHOR, changes, lambda _: True
            )
        )

    def test_package_json_must_differ_only_in_version(self) -> None:
        self.assertTrue(
            gate.only_version_differs('{"a": 1}', '{"a": 1, "version": "0.0.1"}')
        )
        self.assertFalse(
            gate.only_version_differs('{"a": 1}', '{"a": 2, "version": "0.0.1"}')
        )


class CheckTest(unittest.TestCase):
    def run_check(self, changes: list[gate.Change], text: str = GOOD) -> list[str]:
        return gate.check(changes, lambda _: text)

    def test_shipped_change_without_fragment_fails(self) -> None:
        problems = self.run_check([("M", "app/routes/about.tsx")])
        self.assertEqual(len(problems), 1)
        self.assertIn("app/routes/about.tsx", problems[0])

    def test_shipped_change_with_added_fragment_passes(self) -> None:
        changes = [("M", "app/routes/about.tsx"), ("A", ".changeset/c.md")]
        self.assertEqual(self.run_check(changes), [])

    def test_edited_existing_fragment_does_not_count(self) -> None:
        changes = [("M", "app/routes/about.tsx"), ("M", ".changeset/c.md")]
        self.assertNotEqual(self.run_check(changes), [])

    def test_no_shipped_change_passes_without_fragment(self) -> None:
        self.assertEqual(self.run_check([("M", "tests/home.spec.ts")]), [])

    def test_malformed_added_fragment_fails_even_without_shipped_change(self) -> None:
        problems = self.run_check(
            [("A", ".changeset/c.md")], '---\n"branchleft-website": huge\n---\nX\n'
        )
        self.assertEqual(len(problems), 1)
        self.assertIn(".changeset/c.md", problems[0])

    def test_removed_fragment_is_not_checked(self) -> None:
        self.assertEqual(self.run_check([("D", ".changeset/old.md")]), [])


if __name__ == "__main__":
    unittest.main()

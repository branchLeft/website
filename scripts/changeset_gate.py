#!/usr/bin/env python3
"""Fail a pull request that changes shipped website surface with no changeset fragment.
Usage: changeset_gate.py [--base REF]    (REF defaults to origin/main)
       changeset_gate.py --self-test     (proves the matcher still matches)

A fragment is `.changeset/<slug>.md` in Changesets' format: front matter with
one line, `"branchleft-website": major|minor|patch`, then a one-line summary.
An empty front matter (`---` then `---`, as `changesets --empty` writes) is the
opt-out for a change a reader cannot see. The gate counts only fragments the
pull request adds; a malformed added fragment fails in any pull request.

The one exemption is changesets' own release pull request: head branch
`changeset-release/main`, opened by the branchleft-release App, whose diff only
bumps `version` in the root package.json, writes the root CHANGELOG.md and
deletes .changeset/*.md. Anything else on that branch is gated like any other PR.

Shipped surface is the website's source, content and public assets. Tests,
docs (`*.md`), lockfiles, CI tooling under `deploy/ci/` and `.changeset/`
itself are not shipped.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path, PurePosixPath

FRAGMENT_DIR = ".changeset"
PACKAGE = "branchleft-website"
BUMPS = frozenset({"major", "minor", "patch"})
RELEASE_BRANCH = "changeset-release/main"
# The login the release workflow opens its pull request as: the branchleft-release
# App. Not github-actions[bot] (GITHUB_TOKEN opens no CI) and not
# branchleft-agent[bot] (a different identity, not exempt).
RELEASE_AUTHOR = "branchleft-release[bot]"
VERSION_PATTERN = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+(-[0-9A-Za-z.-]+)?")
SHIPPED_DIRS = frozenset({"app", "brand", "public", "server", "deploy"})
SHIPPED_FILES = frozenset(
    {"Dockerfile", "package.json", "react-router.config.ts", "vite.config.ts"}
)
CI_TOOLING = ("deploy", "ci")
TEST_MARKERS = (".test.", ".spec.")
MAX_NAMED = 5

Change = tuple[str, str]


def is_shipped(path: str) -> bool:
    """True when a changed path is website surface a reader or the host runs."""
    parts = PurePosixPath(path).parts
    if not parts or parts[0] == FRAGMENT_DIR:
        return False
    if path.endswith(".md"):
        return False
    if any(marker in parts[-1] for marker in TEST_MARKERS):
        return False
    if parts[: len(CI_TOOLING)] == CI_TOOLING:
        return False
    if len(parts) == 1:
        return parts[0] in SHIPPED_FILES
    return parts[0] in SHIPPED_DIRS


def is_fragment(path: str) -> bool:
    parts = PurePosixPath(path).parts
    return (
        len(parts) == 2
        and parts[0] == FRAGMENT_DIR
        and parts[1].endswith(".md")
        and parts[1] != "README.md"
    )


def fragment_error(text: str) -> str | None:
    """Return why a fragment is malformed, or None when it is well formed."""
    lines = text.splitlines()
    if not lines or lines[0] != "---":
        return "front matter must open with a line of ---"
    if "---" not in lines[1:]:
        return "front matter has no closing ---"
    end = lines.index("---", 1)
    keys = [line for line in lines[1:end] if line.strip()]
    if not keys:
        return None  # `changesets --empty`: the opt-out, no summary needed
    if len(keys) != 1:
        return f"front matter must hold exactly one line, \"{PACKAGE}\": bump"
    key, _, value = keys[0].partition(":")
    if key.strip().strip("\"'") != PACKAGE:
        return f"front matter must name {PACKAGE}, not {key.strip()!r}"
    bump = value.strip()
    if bump not in BUMPS:
        return f"bump must be one of major, minor, patch (got {bump!r})"
    if not any(line.strip() for line in lines[end + 1 :]):
        return "the one-line summary after the front matter is required"
    return None


def is_release_pull_request(
    head_ref: str | None,
    author: str | None,
    changes: list[Change],
    version_only: Callable[[str], bool],
    symlinks: frozenset[str] = frozenset(),
) -> bool:
    """True only for changesets' release PR, judged by branch, author and diff."""
    if head_ref != RELEASE_BRANCH or author != RELEASE_AUTHOR or not changes:
        return False
    for status, path in changes:
        if path in symlinks:
            return False
        if path == "package.json":
            allowed = status == "M" and version_only(path)
        elif path == "CHANGELOG.md":
            allowed = status in ("A", "M")
        elif is_fragment(path):
            allowed = status == "D"
        else:
            allowed = False
        if not allowed:
            return False
    return True


def only_version_differs(before: str, after: str) -> bool:
    """True when two package.json texts differ in nothing but a plain semver `version`."""
    try:
        old, new = json.loads(before), json.loads(after)
    except ValueError:
        return False
    if not isinstance(old, dict) or not isinstance(new, dict):
        return False
    version = new.get("version")
    if not isinstance(version, str) or not VERSION_PATTERN.fullmatch(version):
        return False
    old.pop("version", None)
    new.pop("version", None)
    return old == new


def check(changes: list[Change], read: Callable[[str], str]) -> list[str]:
    """Return the failure messages for a diff; an empty list means it passes.

    `changes` holds (status, path) with status A, M or D, renames not detected.
    `read(path)` returns the fragment's text as it stands on the pull request.
    """
    added = [path for status, path in changes if status == "A" and is_fragment(path)]
    problems = [
        f"{path}: {error}"
        for path in added
        if (error := fragment_error(read(path))) is not None
    ]
    if problems:
        return problems
    shipped = sorted(path for _, path in changes if is_shipped(path))
    if shipped and not added:
        named = ", ".join(shipped[:MAX_NAMED])
        return [
            f"Changed shipped surface ({named}) with no changeset added. "
            f"Add .changeset/<slug>.md naming {PACKAGE} with a bump and a summary, "
            "or an empty front matter (`changesets --empty`) if no reader sees the change."
        ]
    return []


def self_test() -> int:
    """Prove the matcher fails the bare change and passes the opt-ins."""
    good = f'---\n"{PACKAGE}": minor\n---\nA reader sees this.\n'
    empty = "---\n---\n"
    failures: list[str] = []
    if not check([("M", "app/routes/about.tsx")], lambda _: good):
        failures.append("shipped change with no fragment passed")
    if check(
        [("M", "app/routes/about.tsx"), ("A", ".changeset/c.md")], lambda _: good
    ):
        failures.append("shipped change with a fragment failed")
    if check([("M", "tests/home.spec.ts")], lambda _: good):
        failures.append("test-only change failed")
    if check([("M", "README.md"), ("M", "pnpm-lock.yaml")], lambda _: good):
        failures.append("docs or lockfile change failed")
    if check([("M", "deploy/ci/compose_smoke.py")], lambda _: good):
        failures.append("CI tooling change failed")
    if check([("A", ".changeset/c.md")], lambda _: empty):
        failures.append("empty opt-out failed")
    if not check([("A", ".changeset/c.md")], lambda _: "---\nbump: patch\n---\nX\n"):
        failures.append("old bump: format passed")
    if not check([("A", ".changeset/c.md")], lambda _: f'---\n"{PACKAGE}": huge\n---\nX\n'):
        failures.append("bad bump value passed")
    if not check([("A", ".changeset/c.md")], lambda _: f'---\n"{PACKAGE}": patch\n---\n'):
        failures.append("fragment with no summary passed")
    if not check([("M", "app/a.tsx"), ("A", ".changeset/c.md")], lambda _: "no fm"):
        failures.append("malformed fragment passed")
    rel = [("M", "package.json"), ("A", "CHANGELOG.md"), ("D", ".changeset/c.md")]
    if not is_release_pull_request(RELEASE_BRANCH, RELEASE_AUTHOR, rel, lambda _: True):
        failures.append("genuine release pull request was not exempted")
    if is_release_pull_request("feature/x", RELEASE_AUTHOR, rel, lambda _: True):
        failures.append("non-release branch was exempted")
    if is_release_pull_request(RELEASE_BRANCH, "branchleft-agent[bot]", rel, lambda _: True):
        failures.append("agents' App identity was exempted")
    if is_release_pull_request(RELEASE_BRANCH, RELEASE_AUTHOR, rel + [("M", "app/a.tsx")], lambda _: True):
        failures.append("release PR touching app code was exempted")
    if is_release_pull_request(RELEASE_BRANCH, RELEASE_AUTHOR, [("M", "package.json")], lambda _: False):
        failures.append("release PR with a non-version package.json change was exempted")
    for failure in failures:
        print(f"self-test: {failure}", file=sys.stderr)
    if failures:
        return 1
    print("changeset gate self-test: ok")
    return 0


def _git_text(args: list[str], root: Path) -> str:
    return subprocess.run(
        ["git", *args], cwd=root, check=True, capture_output=True, text=True
    ).stdout


def _raw_changes(out: str) -> tuple[list[Change], frozenset[str]]:
    """(status, path) per changed file, and the paths now holding a symlink.

    Parses `git diff --raw -z` output: `:oldmode newmode oldsha newsha STATUS`
    then NUL, then the path. Renames are a delete and an add.
    """
    tokens = out.split("\0")
    changes: list[Change] = []
    symlinks: set[str] = set()
    index = 0
    while index + 1 < len(tokens) and tokens[index]:
        fields = tokens[index].split()
        path = tokens[index + 1]
        changes.append((fields[-1], path))
        if fields[1] == "120000":
            symlinks.add(path)
        index += 2
    return changes, frozenset(symlinks)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base", default="origin/main")
    parser.add_argument("--head-ref", default=None, help="the PR's head branch name")
    parser.add_argument("--author", default=None, help="the PR author's login")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args(argv)
    if args.self_test:
        return self_test()
    root = Path(__file__).resolve().parent.parent
    out = _git_text(["diff", "--raw", "-z", "--no-renames", f"{args.base}...HEAD"], root)
    changes, symlinks = _raw_changes(out)
    merge_base = _git_text(["merge-base", args.base, "HEAD"], root).strip()

    def version_only(path: str) -> bool:
        before = _git_text(["show", f"{merge_base}:{path}"], root)
        return only_version_differs(before, _git_text(["show", f"HEAD:{path}"], root))

    if is_release_pull_request(args.head_ref, args.author, changes, version_only, symlinks):
        print("changeset gate: ok (release pull request)")
        return 0

    def read(path: str) -> str:
        return _git_text(["show", f"HEAD:{path}"], root)

    problems = check(changes, read)
    if not problems:
        print("changeset gate: ok")
        return 0
    for problem in problems:
        print(f"::error::{problem}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())

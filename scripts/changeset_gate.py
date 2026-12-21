#!/usr/bin/env python3
"""Fail a pull request that changes shipped website surface with no changeset fragment.
Usage: changeset_gate.py [--base REF]    (REF defaults to origin/main)
       changeset_gate.py --self-test     (proves the matcher still matches)

A fragment is `.changeset/<slug>.md`: front matter holding exactly one key,
`bump: major|minor|patch|none`, then a one-line summary. `bump: none` is the
opt-out for a change a reader cannot see. The gate counts only fragments the
pull request adds; a malformed added fragment fails in any pull request.

Shipped surface is the website's source, content and public assets. Tests,
docs (`*.md`), lockfiles, CI tooling under `deploy/ci/` and `.changeset/`
itself are not shipped.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path, PurePosixPath

FRAGMENT_DIR = ".changeset"
BUMPS = frozenset({"major", "minor", "patch", "none"})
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
    keys = lines[1:end]
    if len(keys) != 1:
        return "front matter must hold exactly one key, bump"
    key, _, value = keys[0].partition(":")
    if key.strip() != "bump":
        return "front matter must hold exactly one key, bump"
    bump = value.strip()
    if bump not in BUMPS:
        return f"bump must be one of major, minor, patch, none (got {bump!r})"
    if not any(line.strip() for line in lines[end + 1 :]):
        return "the one-line summary after the front matter is required"
    return None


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
            "Add .changeset/<slug>.md with `bump:` and a summary, "
            "or `bump: none` if no reader sees the change."
        ]
    return []


def self_test() -> int:
    """Prove the matcher fails the bare change and passes the opt-ins."""
    good = "---\nbump: minor\n---\nA reader sees this.\n"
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
    if check([("A", ".changeset/c.md")], lambda _: "---\nbump: none\n---\nQuiet.\n"):
        failures.append("bump none opt-out failed")
    if not check([("A", ".changeset/c.md")], lambda _: "---\nbump: huge\n---\nX\n"):
        failures.append("bad bump value passed")
    if not check([("A", ".changeset/c.md")], lambda _: "---\nbump: patch\n---\n"):
        failures.append("fragment with no summary passed")
    if not check([("M", "app/a.tsx"), ("A", ".changeset/c.md")], lambda _: "no fm"):
        failures.append("malformed fragment passed")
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


def _changes(base: str, root: Path) -> list[Change]:
    """(status, path) per changed file, from `-z` output so paths are never quoted."""
    out = _git_text(
        ["diff", "--name-status", "--no-renames", "-z", f"{base}...HEAD"], root
    )
    tokens = [token for token in out.split("\0") if token]
    return [(tokens[i], tokens[i + 1]) for i in range(0, len(tokens) - 1, 2)]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base", default="origin/main")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args(argv)
    if args.self_test:
        return self_test()
    root = Path(__file__).resolve().parent.parent
    changes = _changes(args.base, root)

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

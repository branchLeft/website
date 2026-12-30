#!/usr/bin/env python3
"""Commit the release bump to the release branch through GitHub's API, so GitHub signs it.

Usage: release_commit.py --repo OWNER/NAME --branch NAME --message MSG [--repo-dir DIR]
Reads the release App's installation token from the APP_TOKEN environment variable.

The working tree (after `pnpm version-packages`) is compared with HEAD, which is main.
If nothing differs, nothing is written and changed=false is reported. Otherwise each
changed file is uploaded as a blob, one tree is built on main's tree, and one commit
is made with main as its only parent and no author or committer field. A commit that a
GitHub App creates through the REST API that way is signed by GitHub, so the release
commit verifies without a signing key on the runner. The branch is then created, or
force-moved to that commit, as the release branch is rebuilt from main on every run.

Refuses, before the branch moves, when GitHub's tree differs from the local tree or
GitHub does not report the commit as verified.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote

API_ROOT = "https://api.github.com"
ALLOWED_MODES = ("100644", "100755", "120000")
ZERO_MODE = "000000"


class ReleaseCommitError(Exception):
    """A refusal. The message names what happened; nothing was moved."""


@dataclass(frozen=True)
class Change:
    path: str
    mode: str
    blob: str | None  # None for a deletion


# `--no-abbrev` matters: raw diff output abbreviates blob ids to 7 characters by
# default, and the blob upload checks GitHub's full id against the one it sent.
RAW_DIFF_ARGS = ("diff", "--cached", "--no-renames", "--no-abbrev", "--raw", "-z", "HEAD")


def parse_raw_diff(raw: bytes) -> list[Change]:
    """Parse `git diff --cached --no-renames --raw -z` output into changes.

    Each record is `:src_mode dst_mode src_sha dst_sha status` then NUL, then the path.
    """
    fields = raw.split(b"\0")
    changes: list[Change] = []
    i = 0
    while i + 1 < len(fields) and fields[i]:
        meta = fields[i].decode("ascii", "replace")
        try:
            path = fields[i + 1].decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ReleaseCommitError("a changed path is not UTF-8") from exc
        i += 2
        src_mode, dst_mode, _src_sha, dst_sha, _status = meta[1:].split(" ")
        if dst_mode == ZERO_MODE:
            if src_mode not in ALLOWED_MODES:
                raise ReleaseCommitError(f"{path} is a {src_mode} entry; only files and symlinks can be committed")
            changes.append(Change(path, src_mode, None))
        elif dst_mode in ALLOWED_MODES:
            changes.append(Change(path, dst_mode, dst_sha))
        else:
            raise ReleaseCommitError(f"{path} is a {dst_mode} entry; only files and symlinks can be committed")
    return changes


def tree_entries(changes: list[Change]) -> list[dict[str, Any]]:
    """The API tree entries for the changes. A deletion carries a null sha."""
    return [
        {"path": c.path, "mode": c.mode, "type": "blob", "sha": c.blob}
        for c in changes
    ]


def commit_payload(message: str, tree: str, parent: str) -> dict[str, Any]:
    """The body of POST /git/commits. It names no author and no committer, so GitHub signs it."""
    return {"message": message, "tree": tree, "parents": [parent]}


def check_made_commit(reply: dict[str, Any], local_tree: str) -> str:
    """The new commit's sha, if GitHub built the local tree and verified the commit."""
    tree = reply.get("tree")
    tree_sha = tree.get("sha") if isinstance(tree, dict) else None
    if tree_sha != local_tree:
        raise ReleaseCommitError(f"GitHub built tree {tree_sha}, the local tree is {local_tree}; nothing was moved")
    verification = reply.get("verification")
    if not isinstance(verification, dict) or verification.get("verified") is not True:
        reason = verification.get("reason", "no reason") if isinstance(verification, dict) else "no reason"
        raise ReleaseCommitError(f"GitHub did not verify the release commit ({reason}); no branch was moved")
    sha = reply.get("sha")
    if not isinstance(sha, str):
        raise ReleaseCommitError("GitHub's commit reply has no sha")
    return sha


def api(token: str, method: str, path: str, body: dict[str, Any] | None = None) -> tuple[int, dict[str, Any]]:
    """One GitHub REST call. Returns (status, JSON object); an error answer is returned, not raised."""
    data = None if body is None else json.dumps(body).encode("utf-8")
    request = urllib.request.Request(API_ROOT + path, data=data, method=method)
    request.add_header("Authorization", "token " + token)
    request.add_header("Accept", "application/vnd.github+json")
    request.add_header("X-GitHub-Api-Version", "2022-11-28")
    if data is not None:
        request.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            status = response.status
            raw = response.read()
    except urllib.error.HTTPError as exc:
        status = exc.code
        raw = exc.read()
    reply = json.loads(raw) if raw else {}
    return status, reply if isinstance(reply, dict) else {}


def git(repo_dir: str, *args: str) -> bytes:
    done = subprocess.run(["git", "-C", repo_dir, *args], capture_output=True, check=False)
    if done.returncode != 0:
        detail = done.stderr.decode("utf-8", "replace").strip()
        raise ReleaseCommitError(f"git {args[0]} failed: {detail or 'no output'}")
    return done.stdout


def local_changes(repo_dir: str) -> tuple[list[Change], str]:
    """Stage everything, then return the changes against HEAD and the local tree id."""
    git(repo_dir, "add", "-A")
    changes = parse_raw_diff(git(repo_dir, *RAW_DIFF_ARGS))
    tree = git(repo_dir, "write-tree").decode("ascii").strip()
    return changes, tree


def upload_blob(token: str, base: str, repo_dir: str, sha: str) -> str:
    content = git(repo_dir, "cat-file", "blob", sha)
    status, reply = api(token, "POST", f"{base}/git/blobs", {
        "content": base64.b64encode(content).decode("ascii"),
        "encoding": "base64",
    })
    if status != 201 or reply.get("sha") != sha:
        raise ReleaseCommitError(f"uploading blob {sha[:12]} failed: HTTP {status}")
    return sha


def publish(token: str, repo: str, branch: str, message: str, repo_dir: str) -> tuple[bool, str]:
    """Create or move the release branch. Returns (changed, new commit sha or '')."""
    base = f"/repos/{repo}"
    head = git(repo_dir, "rev-parse", "HEAD").decode("ascii").strip()
    main_tree = git(repo_dir, "rev-parse", "HEAD^{tree}").decode("ascii").strip()
    changes, local_tree = local_changes(repo_dir)
    if not changes:
        return False, ""

    status, reply = api(token, "GET", f"{base}/git/commits/{head}")
    if status != 200 or reply.get("tree", {}).get("sha") != main_tree:
        raise ReleaseCommitError(f"GitHub's commit {head[:12]} does not match the local checkout; nothing was moved")

    entries: list[dict[str, Any]] = []
    for change in changes:
        if change.blob is not None:
            upload_blob(token, base, repo_dir, change.blob)
        entries.append(tree_entries([change])[0])
    status, reply = api(token, "POST", f"{base}/git/trees", {"base_tree": main_tree, "tree": entries})
    if status != 201 or not isinstance(reply.get("sha"), str):
        raise ReleaseCommitError(f"building the release tree failed: HTTP {status}")
    tree_sha = str(reply["sha"])
    if tree_sha != local_tree:
        raise ReleaseCommitError(f"GitHub built tree {tree_sha}, the local tree is {local_tree}; nothing was moved")

    status, reply = api(token, "POST", f"{base}/git/commits", commit_payload(message, tree_sha, head))
    if status != 201:
        raise ReleaseCommitError(f"creating the release commit failed: HTTP {status}")
    commit_sha = check_made_commit(reply, local_tree)

    ref = f"{base}/git/ref/heads/{quote(branch, safe='/')}"
    status, _ = api(token, "GET", ref)
    if status == 404:
        status, reply = api(token, "POST", f"{base}/git/refs", {"ref": "refs/heads/" + branch, "sha": commit_sha})
        if status != 201:
            raise ReleaseCommitError(f"creating branch {branch} failed: HTTP {status}")
    else:
        status, reply = api(token, "PATCH", f"{base}/git/refs/heads/{quote(branch, safe='/')}",
                            {"sha": commit_sha, "force": True})
        if status != 200:
            raise ReleaseCommitError(f"moving branch {branch} failed: HTTP {status}")
    return True, commit_sha


def write_output(changed: bool, sha: str) -> None:
    """Set the step outputs the workflow reads, when run under GitHub Actions."""
    target = os.environ.get("GITHUB_OUTPUT")
    if not target:
        return
    with open(target, "a", encoding="utf-8") as handle:
        handle.write(f"changed={'true' if changed else 'false'}\n")
        if sha:
            handle.write(f"sha={sha}\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Commit the release bump through the API so GitHub signs it.")
    parser.add_argument("--repo", required=True, help="OWNER/NAME")
    parser.add_argument("--branch", required=True, help="the release branch to rebuild from HEAD")
    parser.add_argument("--message", required=True)
    parser.add_argument("--repo-dir", default=".", help="the checkout holding the version bump")
    args = parser.parse_args(argv)
    token = os.environ.get("APP_TOKEN", "")
    if not token:
        print("release_commit: refused: APP_TOKEN is not set", file=sys.stderr)
        return 1
    try:
        changed, sha = publish(token, args.repo, args.branch, args.message, args.repo_dir)
    except ReleaseCommitError as exc:
        print(f"release_commit: refused: {exc}", file=sys.stderr)
        return 1
    write_output(changed, sha)
    print(f"changed={'true' if changed else 'false'} sha={sha or '-'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

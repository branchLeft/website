# Changesets

Every pull request that changes shipped website surface (source under `app/` and `server/`, assets under `public/` and `brand/`, `deploy/`, `Dockerfile`, `package.json`, and the build config) adds one fragment here, so the record of what changed lives in one place.

Create `.changeset/<slug>.md`, with any slug not already taken:

```markdown
---
"branchleft-website": minor
---

One line saying what a reader sees change.
```

- The one front matter line names the package, `"branchleft-website"`, and its bump: `major`, `minor` or `patch`. An empty front matter (`---` then `---`) is the opt-out for a change no reader sees.
- The summary after the front matter is required.
- This README is not a fragment.

The release workflow opens a "chore: version packages" pull request from these fragments on `main`, using `@changesets/cli`; merging it consumes them and bumps `version` in `package.json`. The CI `changeset-gate` job fails a pull request that changes shipped surface with no fragment added, and any added fragment that is malformed. Editing a fragment already on `main` does not count. Tests, docs, lockfiles and `.changeset/` itself are not shipped surface. The gate is `scripts/changeset_gate.py`; see [RELEASING.md](../RELEASING.md).

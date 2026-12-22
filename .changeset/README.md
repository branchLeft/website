# Changesets

Every pull request that changes shipped website surface (source under `app/` and `server/`, assets under `public/` and `brand/`, `deploy/`, `Dockerfile`, `package.json`, and the build config) adds one fragment here, so the record of what changed lives in one place.

Create `.changeset/<slug>.md`, with any slug not already taken:

```markdown
---
bump: minor
---

One line saying what a reader sees change.
```

- `bump` is the only front matter key: `major`, `minor`, `patch` or `none`. `none` is the opt-out for a change no reader sees.
- The summary after the front matter is required.
- This README is not a fragment.

The CI `changeset-gate` job fails a pull request that changes shipped surface with no fragment added, and any added fragment that is malformed. Editing a fragment already on `main` does not count. Tests, docs, lockfiles and `.changeset/` itself are not shipped surface. The gate is `scripts/changeset_gate.py`; see [RELEASING.md](../RELEASING.md).

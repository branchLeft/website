# Releasing

The website has no package release. A merge to `main` is the production deploy: the `deploy` job in `.github/workflows/ci.yml` pins app1 to the pushed image digest.

## What each change records

1. A pull request that changes shipped surface adds one `.changeset/<slug>.md` fragment with `bump:` and a one-line summary. Use `bump: none` when no reader sees the change. See [`.changeset/README.md`](.changeset/README.md).
2. The `changeset-gate` job runs `scripts/changeset_gate.py` on the pull request and fails it when a fragment is missing or malformed.
3. Merge. Nothing else is cut: there is no release pull request, no tag and no changelog file. The fragments are the record of what changed, read from `.changeset/` on `main`.

Nothing here needs an owner step, environment or secret.

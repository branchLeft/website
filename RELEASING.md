# Releasing

The website has no package release. A merge to `main` is the production deploy: the `deploy` job in `.github/workflows/ci.yml` pins app1 to the pushed image digest.

## What each change records

1. A pull request that changes shipped surface adds one `.changeset/<slug>.md` fragment naming `"branchleft-website"` with a bump (`patch`, `minor` or `major`) and a one-line summary. Use an empty front matter (`---` then `---`, as `pnpm changeset --empty` writes) when no reader sees the change. See [`.changeset/README.md`](.changeset/README.md).
2. The `changeset-gate` job runs `scripts/changeset_gate.py` on the pull request and fails it when a fragment is missing or malformed.
3. Merge. The release workflow then opens or updates a "chore: version packages" pull request from the pending fragments; merging it consumes them and bumps the version. It does not tag or publish.

Nothing here needs an owner step, environment or secret.

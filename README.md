# branchLeft website

The website at [branchleft.co.uk](https://branchleft.co.uk). branchLeft is the company behind PublicPress, its platform for independent and local journalism, and this site is where it introduces itself and its work.

## Run and test

Installing needs a GitHub token with `read:packages` in your user-level `~/.npmrc`, because the `@branchleft` packages come from GitHub Packages. Use the Node version in `.nvmrc` and pnpm.

```sh
pnpm install --frozen-lockfile
pnpm dev
pnpm typecheck
pnpm test:unit --run --coverage
pnpm exec playwright install --with-deps chromium webkit
pnpm test:e2e
```

The install, type check and tests are the commands CI runs.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Report a security problem privately, as the [security policy](https://github.com/branchLeft/.github/blob/main/SECURITY.md) describes; do not open a public issue.

[MIT](LICENSE). The branchLeft name and brand assets are not part of that grant; see [NOTICE.md](NOTICE.md).

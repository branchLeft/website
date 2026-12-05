// @vitest-environment node

import { describe, expect, it } from 'vitest';

import { readRepoFile } from './test-helpers/repo-text';

// The base image digest is the index of node:26.14.0-alpine (alpine 3.25), the
// base the image scan was run against on 2026-12-05. Its zlib is already 1.4-r0;
// the npm-bundled tar, glob and minimatch findings have no npm release that
// carries a fix (npm 12.2.3 still bundles tar 7.5.x), so the pins below stand.
const SCANNED_BASE_DIGEST =
  'sha256:454d0b047f8c94058fee4e5c4c05c6ff84eb61989321c334cbb6f343f295a9eb';

const dockerfile = readRepoFile('Dockerfile');
const packageJson = JSON.parse(readRepoFile('package.json')) as {
  packageManager: string;
};

function fromLines(source: string): string[] {
  return source.split('\n').filter((line) => /^FROM\s/.test(line));
}

// The image each FROM names: the word after FROM, unless it is an earlier stage alias.
function externalImages(source: string): string[] {
  const aliases = new Set<string>();
  const images: string[] = [];
  for (const line of fromLines(source)) {
    const [, image, , alias] = line.trim().split(/\s+/);
    if (!aliases.has(image)) images.push(image);
    if (alias) aliases.add(alias);
  }
  return images;
}

describe('Dockerfile pins', () => {
  it('pins every external base image by digest, never by tag alone', () => {
    const images = externalImages(dockerfile);
    expect(images.length).toBeGreaterThan(0);
    for (const image of images) {
      expect(image).toMatch(/@sha256:[0-9a-f]{64}$/);
    }
  });

  it('uses the scanned base digest for the base image', () => {
    const baseLine = fromLines(dockerfile)[0];
    expect(baseLine).toBe(`FROM node:26.14.0-alpine@${SCANNED_BASE_DIGEST} AS base`);
  });

  it('pins zlib to the alpine release (3.24 and 3.25) that fixes CVE-2026-4738', () => {
    expect(dockerfile).toMatch(/^RUN apk add --no-cache zlib=1\.4-r0$/m);
  });

  it('pins the global npm release that carries the fixed bundled packages', () => {
    expect(dockerfile).toMatch(/^RUN npm install --global npm@12\.2\.2$/m);
  });

  it('takes the pnpm release from package.json packageManager, never a literal in the Dockerfile', () => {
    expect(packageJson.packageManager).toMatch(/^pnpm@\d+\.\d+\.\d+$/);
    expect(dockerfile).not.toMatch(/pnpm@\d+\.\d+\.\d+/);
    expect(dockerfile).toMatch(/^RUN .*require\('\.\/package\.json'\)\.packageManager/m);
  });
});

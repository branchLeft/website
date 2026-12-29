// @vitest-environment node

import { describe, expect, it } from "vitest";

import { readRepoFile } from "./test-helpers/repo-text";

// The base image digest is the index of node:26.15.1-alpine, the base the image
// scan was run against on 2026-12-29: it clears the node CVE that 26.14.0 carried.
// The npm-bundled tar, glob and minimatch findings are removed from the runtime
// image rather than fixed upstream (npm 12.2.3 still bundles tar 7.5.x).
const SCANNED_BASE_DIGEST =
  "sha256:5f34ae846dc28d3666d2929d94301a3cf79ca946c36f467525ee869dfb171e33";

const dockerfile = readRepoFile("Dockerfile");
const packageJson = JSON.parse(readRepoFile("package.json")) as {
  packageManager: string;
};

function fromLines(source: string): string[] {
  return source.split("\n").filter((line) => /^FROM\s/.test(line));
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

describe("Dockerfile pins", () => {
  it("pins every external base image by digest, never by tag alone", () => {
    const images = externalImages(dockerfile);
    expect(images.length).toBeGreaterThan(0);
    for (const image of images) {
      expect(image).toMatch(/@sha256:[0-9a-f]{64}$/);
    }
  });

  it("uses the scanned base digest for the base image", () => {
    const baseLine = fromLines(dockerfile)[0];
    expect(baseLine).toBe(
      `FROM node:26.15.1-alpine@${SCANNED_BASE_DIGEST} AS base`,
    );
  });

  it("pins zlib to the alpine release (3.24 and 3.25) that fixes CVE-2026-4738", () => {
    expect(dockerfile).toMatch(/^RUN apk add --no-cache zlib=1\.4-r0 \\$/m);
  });

  it("upgrades busybox and ssl_client past their High findings in the base", () => {
    expect(dockerfile).toMatch(
      /^ {4}&& apk upgrade --no-cache busybox busybox-binsh ssl_client$/m,
    );
  });

  it("pins the global npm release that carries the fixed bundled packages", () => {
    expect(dockerfile).toMatch(/^RUN npm install --global npm@12\.2\.2$/m);
  });

  it("removes the node image npm from the runtime stage, after its FROM base", () => {
    const runtime = dockerfile.slice(dockerfile.lastIndexOf("\nFROM base\n"));
    expect(runtime).toMatch(
      /^RUN rm -rf \/usr\/local\/lib\/node_modules\/npm /m,
    );
    expect(runtime).not.toMatch(/npm install --global/);
  });

  it("takes the pnpm release from package.json packageManager, never a literal in the Dockerfile", () => {
    expect(packageJson.packageManager).toMatch(/^pnpm@\d+\.\d+\.\d+$/);
    expect(dockerfile).not.toMatch(/pnpm@\d+\.\d+\.\d+/);
    expect(dockerfile).toMatch(
      /^RUN .*require\('\.\/package\.json'\)\.packageManager/m,
    );
  });
});

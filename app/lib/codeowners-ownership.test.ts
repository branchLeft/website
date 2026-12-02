// @vitest-environment node

import { existsSync, readdirSync, readFileSync } from 'node:fs';
import { resolve } from 'node:path';

import { describe, expect, it } from 'vitest';

// Proof for .github/CODEOWNERS. GitHub applies the LAST matching pattern, so
// this reads the file, matches each sample path the way GitHub does, and says
// whether the owner team owns it. The file is read from CODEOWNERS_FILE when
// that is set (to prove an older copy of the file), else from .github/CODEOWNERS.

const OWNER = '@branchLeft/branchleft-admin';

interface Rule {
  pattern: string;
  owners: string[];
}

const CATCH_ALLS = new Set(['*', '**', '/*', '/**', '**/*']);

function rootFile(relative: string): string {
  return resolve(new URL('../..', import.meta.url).pathname, relative);
}

function codeownersPath(): string {
  const override = process.env.CODEOWNERS_FILE;
  return override ? resolve(process.cwd(), override) : rootFile('.github/CODEOWNERS');
}

function parseRules(source: string): Rule[] {
  const rules: Rule[] = [];
  for (const raw of source.split('\n')) {
    const line = raw.trim();
    if (line === '' || line.startsWith('#')) continue;
    const [pattern, ...owners] = line.split(/\s+/);
    rules.push({ pattern, owners });
  }
  return rules;
}

// A gitignore-style pattern as GitHub reads it in CODEOWNERS: a leading slash
// anchors to the root, a trailing slash means a directory and everything under
// it, a pattern with no slash matches at any depth, `*` stays inside one path
// segment and `**` crosses segments.
function patternRegex(pattern: string): RegExp {
  const anchored = pattern.startsWith('/');
  let body = pattern.replace(/^\/+/, '');
  const directoryOnly = body.endsWith('/');
  body = body.replace(/\/+$/, '');
  if (!anchored && !body.includes('/')) body = `**/${body}`;
  let out = '';
  let i = 0;
  while (i < body.length) {
    if (body.startsWith('**/', i)) {
      out += '(?:.*/)?';
      i += 3;
    } else if (body.startsWith('/**', i) && i + 3 === body.length) {
      out += '/.*';
      i += 3;
    } else if (body[i] === '*') {
      out += '[^/]*';
      i += 1;
    } else if (body[i] === '?') {
      out += '[^/]';
      i += 1;
    } else {
      out += body[i].replace(/[.+^${}()|[\]\\]/g, '\\$&');
      i += 1;
    }
  }
  const tail = directoryOnly ? '/.*' : '(?:/.*)?';
  return new RegExp(`^${out}${tail}$`);
}

function ownersOf(rules: Rule[], path: string): string[] {
  let found: string[] = [];
  for (const rule of rules) {
    if (patternRegex(rule.pattern).test(path)) found = rule.owners;
  }
  return found;
}

const source = readFileSync(codeownersPath(), 'utf8');
const rules = parseRules(source);

// One path per kept class. Each names the class it proves.
const OWNED: ReadonlyArray<readonly [string, string]> = [
  ['.github/CODEOWNERS', 'CODEOWNERS itself'],
  ['CLAUDE.md', 'agent instructions'],
  ['.claude/.gitignore', 'agent instructions directory'],
  ['.github/workflows/ci.yml', 'CI and scan config: .github/'],
  ['.github/workflows/codeql.yml', 'CI and scan config: .github/'],
  ['.github/workflows/standards.yml', 'CI and scan config: .github/'],
  ['.github/workflows/docs-lint.yml', 'CI and scan config: .github/'],
  ['.github/actions/setup-pnpm-node/action.yml', 'CI and scan config: .github/'],
  ['.github/dependabot.yml', 'CI and scan config: .github/'],
  ['.standardsignore', 'standards exemption'],
  ['.standards.mode', 'standards exemption'],
  ['.docs-lint.yml', 'standards exemption'],
  ['.standards-db-tooling', 'standards exemption'],
  ['app/routes/home.tsx', 'human-facing prose'],
  ['app/routes/about.tsx', 'human-facing prose'],
  ['app/routes/solutions.pricing.tsx', 'human-facing prose'],
  ['app/routes/privacy.tsx', 'human-facing prose'],
  ['app/routes/terms.tsx', 'human-facing prose'],
  ['LICENSE', 'licence'],
  ['NOTICE.md', 'licence'],
  ['README.md', 'human-facing prose'],
];

// One path per released class, and the paths that matched by name only.
const UNOWNED: ReadonlyArray<readonly [string, string]> = [
  ['tools/floors.tsv', 'released: coverage floors'],
  ['vitest.config.ts', 'released: test config'],
  ['playwright.config.ts', 'released: test config'],
  ['eslint.config.js', 'released: lint config'],
  ['tsconfig.json', 'released: type config'],
  ['.pre-commit-config.yaml', 'released: lint config'],
  ['.prettierignore', 'released: format config'],
  ['.gitignore', 'released'],
  ['app/lib/codeowners-ownership.test.ts', 'released: test'],
  ['package.json', 'released: dependency bumps land on agent review'],
  ['pnpm-workspace.yaml', 'released'],
  ['.npmrc', 'released'],
  ['Dockerfile', 'released'],
  ['deploy/compose.yml', 'released'],
  ['app/lib/sendContactEmail.server.ts', 'released'],
  ['app/routes.ts', 'released: route table'],
  ['app/components/Button.tsx', 'released: components'],
  ['public/robots.txt', 'released: public files'],
  ['pnpm-lock.yaml', 'lockfile'],
  ['deploy/RUNBOOK-app1-website.md', 'engineering doc'],
  ['app/lib/dockerfile-pins.test.ts', 'test of a released file'],
  ['app/lib/ci-attestation-job.test.ts', 'released: test of a CI workflow'],
  ['app/lib/ci-playwright-install.test.ts', 'released: test of a CI workflow'],
  ['tests/home.spec.ts', 'end-to-end test'],
  ['app/styles/theme.css', 'styles'],
  ['app/lib/security-headers.ts', 'no class names it'],
  ['vite.config.ts', 'build config'],
  ['.nvmrc', 'version pin'],
  ['tests/approval-flow.spec.ts', 'name only: approv'],
  ['app/lib/guard-notes.ts', 'name only: guard'],
  ['scripts/format.py', 'name only: scripts directory'],
];

describe('CODEOWNERS file shape', () => {
  it('has rules', () => {
    expect(rules.length).toBeGreaterThan(0);
  });

  it('has no catch-all line', () => {
    expect(rules.filter((rule) => CATCH_ALLS.has(rule.pattern))).toEqual([]);
  });

  it('names only the owner team on every line', () => {
    for (const rule of rules) {
      expect(rule.owners, rule.pattern).toEqual([OWNER]);
    }
  });
});

describe('CODEOWNERS ownership of sample paths', () => {
  it.each(OWNED)('owns %s (%s)', (path) => {
    expect(ownersOf(rules, path)).toEqual([OWNER]);
  });

  it.each(UNOWNED)('does not own %s (%s)', (path) => {
    expect(ownersOf(rules, path)).toEqual([]);
  });
});

function automationFiles(): string[] {
  const found: string[] = [];
  const workflows = rootFile('.github/workflows');
  if (existsSync(workflows)) {
    for (const name of readdirSync(workflows)) {
      if (/\.ya?ml$/.test(name)) found.push(`.github/workflows/${name}`);
    }
  }
  const actions = rootFile('.github/actions');
  if (existsSync(actions)) {
    for (const dir of readdirSync(actions)) {
      for (const leaf of ['action.yml', 'action.yaml']) {
        if (existsSync(rootFile(`.github/actions/${dir}/${leaf}`))) {
          found.push(`.github/actions/${dir}/${leaf}`);
        }
      }
    }
  }
  return found.sort();
}

// Every workflow and local action sits under .github/, so each must be owned. A
// new file there is covered by the one directory line, and this test turns red
// if that line is ever narrowed.
describe('CODEOWNERS owns every workflow and local action', () => {
  const files = automationFiles();

  it('finds the workflows', () => {
    expect(files.length).toBeGreaterThan(0);
  });

  it.each(files)('%s is owned', (path) => {
    expect(ownersOf(rules, path)).toEqual([OWNER]);
  });
});

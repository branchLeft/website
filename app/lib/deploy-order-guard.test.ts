// @vitest-environment node

import { describe, expect, it } from 'vitest';

import { ciJobBlock, readRepoFile } from './test-helpers/repo-text';

// The deploy job's first step refuses to deploy over a newer commit. A job that
// queued late must not put an older commit back, so the step runs before the image
// push moves `latest`. The workflow is read as text, the way deploy-attestation.test.ts
// reads it.
const WORKFLOW_PATH = '.github/workflows/ci.yml';
// Both jobs that pin an image: build (the push) and deploy (the attest and pin to app1).
const DEPLOY_JOBS = ['build', 'deploy'];
const STEP_NAME = 'Refuse to deploy over a newer commit';
const USES =
  /^uses: branchLeft\/github-workflows\/\.github\/actions\/deploy-order@[0-9a-f]{40} # v\d+\.\d+\.\d+$/;

const workflow = readRepoFile(WORKFLOW_PATH);

// The step's lines, from its `- name:` line (six spaces in) to the next step.
function stepLines(job: string[], name: string): string[] {
  const start = job.findIndex((line) => line.trim() === `- name: ${name}`);
  if (start === -1) return [];
  const body = [job[start]];
  for (const line of job.slice(start + 1)) {
    if (/^ {6}- /.test(line)) break;
    body.push(line);
  }
  return body;
}

// The first step item of the job, whatever it is called.
function firstStepLine(job: string[]): string | undefined {
  return job.find((line) => /^ {6}- /.test(line));
}

// The value of a `with:` input, read from a step's lines.
function input(step: string[], key: string): string | undefined {
  const match = new RegExp(`^ {10}${key}:\\s*(.+?)\\s*$`, 'm').exec(step.join('\n'));
  return match?.[1].replace(/^'(.*)'$/, '$1');
}

// The keys under the job's `permissions:` mapping, as written.
function jobPermissions(job: string[]): string[] {
  const at = job.findIndex((line) => line === '    permissions:');
  if (at === -1) return [];
  const keys: string[] = [];
  for (const line of job.slice(at + 1)) {
    if (!/^ {6}\S/.test(line)) break;
    keys.push(line.trim());
  }
  return keys;
}

// Every problem with the guard in one job, named by the job. Empty when it is right.
function guardProblems(source: string, job: string): string[] {
  const block = ciJobBlock(source, job);
  if (block === null) return [`job "${job}" is missing`];
  const problems: string[] = [];
  const nameLine = block.find((line) => /^ {4}name: /.test(line));
  const displayName = nameLine?.replace(/^ {4}name: /, '').trim() ?? '';
  const first = firstStepLine(block);
  const step = stepLines(block, STEP_NAME);
  if (step.length === 0) {
    problems.push(`job "${job}" has no step named "${STEP_NAME}"`);
  } else if (first !== step[0]) {
    problems.push(`job "${job}": the deploy-order step is not its first step`);
  }
  const uses = step.find((line) => /^ {8}uses: /.test(line))?.trim() ?? '';
  if (!USES.test(uses))
    problems.push(`job "${job}": the deploy-order step is not pinned by commit`);
  if (input(step, 'job-name') !== displayName) {
    problems.push(`job "${job}": job-name does not equal its name "${displayName}"`);
  }
  const permissions = jobPermissions(block);
  for (const scope of ['actions: read', 'contents: read']) {
    if (!permissions.includes(scope)) problems.push(`job "${job}" lacks ${scope}`);
  }
  return problems;
}

// The workflow with one named step removed from one job, for the sabotage case.
function withoutStep(source: string, name: string, job: string): string {
  const lines = source.split('\n');
  const jobAt = lines.findIndex((line) => line === `  ${job}:`);
  const start = lines.findIndex(
    (line, i) => i > jobAt && line === `      - name: ${name}`
  );
  let end = start + 1;
  while (end < lines.length && !/^ {6}- /.test(lines[end]) && !/^ {2}\S/.test(lines[end])) end++;
  return [...lines.slice(0, start), ...lines.slice(end)].join('\n');
}

describe('website deploy job refuses to deploy over a newer commit', () => {
  for (const job of DEPLOY_JOBS) {
    it(`job "${job}" runs the pinned deploy-order action first, with the job name and both read scopes`, () => {
      expect(guardProblems(workflow, job)).toEqual([]);
    });

    it(`job "${job}" is named when the step is removed`, () => {
      const problems = guardProblems(withoutStep(workflow, STEP_NAME, job), job);
      expect(problems.join('\n')).toContain(`job "${job}"`);
      expect(problems.length).toBeGreaterThan(0);
    });
  }
});

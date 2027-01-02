// @vitest-environment node

import { describe, expect, it } from 'vitest';

import { ciJobBlock, ciStepBlock, readRepoFile } from './test-helpers/repo-text';

// The workflow can be dispatched from main to deploy a named commit, for a rollback. The
// deploy job is the only job a dispatch runs. The workflow is read as text, the way
// deploy-order-guard.test.ts reads it.
const WORKFLOW_PATH = '.github/workflows/ci.yml';
const DEPLOY_JOB = 'build';
const DEPLOY_ORDER_STEP = 'Refuse to deploy over a newer commit';
const PASSED_STEP = 'Refuse a commit that did not pass its checks on main';
const CHECKOUT_REF = 'ref: ${{ inputs.commit || github.sha }}';
const COMMIT_WITH = 'commit: ${{ inputs.commit }}';
const ALLOW_WITH = 'allow-older-commit: ${{ inputs.allow-older-commit }}';
// The only runs of the deploy job: a push to main after checks and e2e pass, or a dispatch
// from main that skipped both. Anything else, including a pull request, is refused.
const DEPLOY_IF =
  "!cancelled() && github.ref == 'refs/heads/main' && ((github.event_name == 'push' && needs.checks.result == 'success' && needs.e2e.result == 'success') || (github.event_name == 'workflow_dispatch' && needs.checks.result == 'skipped' && needs.e2e.result == 'skipped'))";

const workflow = readRepoFile(WORKFLOW_PATH);

// The lines of one input under `workflow_dispatch: inputs:`, trimmed, or null when absent.
function dispatchInput(source: string, name: string): string[] | null {
  const lines = source.split('\n');
  const start = lines.findIndex((line) => line === `      ${name}:`);
  if (start === -1) return null;
  const body: string[] = [];
  for (const line of lines.slice(start + 1)) {
    if (/^ {0,6}\S/.test(line)) break;
    body.push(line.trim());
  }
  return body;
}

// The job's `if:` expression, its continuation lines folded to one line of single spaces.
function jobIf(job: string[]): string {
  const at = job.findIndex((line) => line.startsWith('    if:'));
  if (at === -1) return '';
  const parts = [job[at].replace(/^ {4}if:\s*/, '')];
  for (const line of job.slice(at + 1)) {
    if (!/^ {6}\S/.test(line)) break;
    parts.push(line.trim());
  }
  return parts
    .join(' ')
    .replace(/^>-\s*/, '')
    .replace(/\s+/g, ' ')
    .trim();
}

// The `ref:` of every checkout in the job, undefined where a checkout names none.
function checkoutRefs(job: string[]): (string | undefined)[] {
  const refs: (string | undefined)[] = [];
  job.forEach((line, i) => {
    if (!/^ {8}uses: actions\/checkout@/.test(line)) return;
    const following: string[] = [];
    for (const next of job.slice(i + 1)) {
      if (/^ {6}- /.test(next)) break;
      following.push(next.trim());
    }
    refs.push(following.find((item) => item.startsWith('ref:')));
  });
  return refs;
}

// Every line of every `run:` script in the file, with the lines of a folded or literal block.
function runScriptLines(source: string): string[] {
  const lines = source.split('\n');
  const out: string[] = [];
  for (let i = 0; i < lines.length; i++) {
    const match = /^( *)run:(.*)$/.exec(lines[i]);
    if (match === null) continue;
    const indent = match[1].length;
    if (match[2].trim() !== '' && !/^\s*[|>]/.test(match[2])) out.push(match[2]);
    for (let j = i + 1; j < lines.length; j++) {
      const line = lines[j];
      if (line.trim() !== '' && line.length - line.trimStart().length <= indent) break;
      out.push(line);
    }
  }
  return out;
}

// Every problem with the deploy job's dispatch wiring. Empty when it is right.
function deployProblems(source: string): string[] {
  const job = ciJobBlock(source, DEPLOY_JOB);
  if (job === null) return [`job "${DEPLOY_JOB}" is missing`];
  const problems: string[] = [];
  if (jobIf(job) !== DEPLOY_IF) {
    problems.push('the deploy condition is not a push to main or a dispatch from main');
  }
  const refs = checkoutRefs(job);
  if (refs.length === 0) problems.push('the deploy job has no checkout');
  for (const ref of refs) {
    if (ref !== CHECKOUT_REF) problems.push(`a deploy checkout uses ${ref ?? 'no ref'}`);
  }
  const step = ciStepBlock(job, DEPLOY_ORDER_STEP).map((line) => line.trim());
  for (const line of [COMMIT_WITH, ALLOW_WITH]) {
    if (!step.includes(line)) problems.push(`the deploy-order step lacks "${line}"`);
  }
  const at = (name: string) => job.findIndex((line) => line === `      - name: ${name}`);
  const passed = at(PASSED_STEP);
  if (passed === -1 || passed > at('Checkout')) {
    problems.push('nothing before the checkout asks whether the named commit passed its checks');
    return problems;
  }
  const guard = ciStepBlock(job, PASSED_STEP).map((line) => line.trim());
  for (const line of [
    "if: github.event_name == 'workflow_dispatch'",
    'COMMIT: ${{ inputs.commit }}',
    'if [ "$passed" = 2 ]; then',
    'exit 1',
  ]) {
    if (!guard.includes(line)) problems.push(`the passed-checks step lacks "${line}"`);
  }
  for (const text of ['head_sha=$COMMIT&event=push&branch=main', '.conclusion == "success"']) {
    if (!guard.join('\n').includes(text)) {
      problems.push(`the passed-checks step lacks "${text}"`);
    }
  }
  for (const needed of ['checks', 'e2e']) {
    const name = ciJobBlock(source, needed)?.find((line) => line.startsWith('    name: '));
    const quoted = `"${name?.replace('    name: ', '')}"`;
    if (!guard.join('\n').includes(quoted)) {
      problems.push(`the passed-checks step does not ask for the ${needed} job`);
    }
  }
  return problems;
}

describe('ci.yml can deploy a named commit on main by dispatch', () => {
  it('declares workflow_dispatch with a required commit and a flag that defaults to false', () => {
    expect(workflow).toMatch(/^ {2}workflow_dispatch:$/m);
    expect(dispatchInput(workflow, 'commit')).toEqual(
      expect.arrayContaining(['required: true', 'type: string'])
    );
    expect(dispatchInput(workflow, 'allow-older-commit')).toEqual(
      expect.arrayContaining(['default: false', 'type: boolean'])
    );
  });

  it('runs the deploy job only from a push to main or a dispatch from main', () => {
    expect(deployProblems(workflow)).toEqual([]);
  });

  it('skips checks and e2e on a dispatch, so only the deploy needs run', () => {
    for (const job of [
      'checks',
      'e2e',
      'docker-build',
      'compose-smoke',
      'verify-package-attestations',
    ]) {
      const block = ciJobBlock(workflow, job);
      expect(block, job).not.toBeNull();
      expect(jobIf(block ?? []), job).toBe(
        "${{ !cancelled() && needs.changeset-gate.result != 'failure' && github.event_name != 'workflow_dispatch' }}"
      );
    }
  });

  it('checks out the named commit in every deploy checkout', () => {
    const job = ciJobBlock(workflow, DEPLOY_JOB) ?? [];
    expect(checkoutRefs(job).length).toBeGreaterThan(0);
    for (const ref of checkoutRefs(job)) expect(ref).toBe(CHECKOUT_REF);
  });

  it('passes both dispatch inputs to the deploy-order action', () => {
    const job = ciJobBlock(workflow, DEPLOY_JOB) ?? [];
    const step = ciStepBlock(job, DEPLOY_ORDER_STEP).map((line) => line.trim());
    expect(step).toContain(COMMIT_WITH);
    expect(step).toContain(ALLOW_WITH);
  });

  it('never interpolates inputs into a run script', () => {
    const offending = runScriptLines(workflow).filter((line) => line.includes('inputs.'));
    expect(offending).toEqual([]);
  });

  it('names the problem when the deploy checkout ignores the named commit', () => {
    const sabotaged = workflow.replace(CHECKOUT_REF, 'ref: ${{ github.sha }}');
    expect(sabotaged).not.toBe(workflow);
    expect(deployProblems(sabotaged)).toContain('a deploy checkout uses ref: ${{ github.sha }}');
  });

  it('names the problem when a cancelled run would still deploy', () => {
    const sabotaged = workflow.replace(
      '      !cancelled() && github.ref',
      '      always() && github.ref'
    );
    expect(sabotaged).not.toBe(workflow);
    expect(deployProblems(sabotaged)).toContain(
      'the deploy condition is not a push to main or a dispatch from main'
    );
  });

  it('names the problem when an input does not reach the deploy-order action', () => {
    const sabotaged = workflow.replace(`          ${COMMIT_WITH}\n`, '');
    expect(sabotaged).not.toBe(workflow);
    expect(deployProblems(sabotaged).join('\n')).toContain(COMMIT_WITH);
  });

  it('names the problem when the named commit need not have passed its checks', () => {
    const removed = workflow.replace(`      - name: ${PASSED_STEP}\n`, '      - name: Other\n');
    expect(removed).not.toBe(workflow);
    expect(deployProblems(removed)).toContain(
      'nothing before the checkout asks whether the named commit passed its checks'
    );
    const anyResult = workflow.replace('select(.conclusion == "success") | ', '');
    expect(anyResult).not.toBe(workflow);
    expect(deployProblems(anyResult).join('\n')).toContain('.conclusion == "success"');
    const renamed = workflow.replace('    name: End-to-end tests\n', '    name: Browser tests\n');
    expect(renamed).not.toBe(workflow);
    expect(deployProblems(renamed)).toContain(
      'the passed-checks step does not ask for the e2e job'
    );
  });

  it('names the problem when an input is interpolated into a run script', () => {
    const sabotaged = workflow.replace(
      '        run: |\n',
      '        run: |\n          echo ${{ inputs.commit }}\n'
    );
    expect(sabotaged).not.toBe(workflow);
    expect(runScriptLines(sabotaged).some((line) => line.includes('inputs.'))).toBe(true);
  });
});

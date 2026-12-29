// @vitest-environment node

import { describe, expect, it } from 'vitest';

import { ciJobBlock, readRepoFile } from './test-helpers/repo-text';

// The image scan sits between the push and the attest-and-deploy job. Deploy runs
// only when scan passed, so an image with an uncovered critical or high finding is
// never attested or pinned on app1. The workflow is read as text, the way
// deploy-order-guard.test.ts reads it.
const WORKFLOW_PATH = '.github/workflows/ci.yml';
const BUILD_JOB = 'build';
const SCAN_JOB = 'scan';
const DEPLOY_JOB = 'deploy';
const SCAN_USES =
  /^uses: branchLeft\/github-workflows\/\.github\/workflows\/image-scan\.yml@[0-9a-f]{40} # v\d+\.\d+\.\d+$/;
const SCAN_IMAGE = 'image: ghcr.io/branchleft/website@${{ needs.build.outputs.digest }}';
const DEPLOY_IF =
  "if: ${{ !cancelled() && needs.build.result == 'success' && needs.scan.result == 'success' }}";
const DEPLOY_NEEDS = 'needs: [build, scan]';

// Every problem with the scan gate in one workflow source. Empty when the gate holds.
export function scanGateProblems(source: string): string[] {
  const problems: string[] = [];
  const build = ciJobBlock(source, BUILD_JOB);
  const scan = ciJobBlock(source, SCAN_JOB);
  const deploy = ciJobBlock(source, DEPLOY_JOB);
  if (build === null) problems.push(`job "${BUILD_JOB}" is missing`);
  if (scan === null) {
    problems.push(`job "${SCAN_JOB}" is missing`);
  } else {
    if (!scan.includes('    needs: build')) problems.push(`job "${SCAN_JOB}" does not need build`);
    const uses = scan.find((line) => /^ {4}uses: /.test(line))?.trim() ?? '';
    if (!SCAN_USES.test(uses)) {
      problems.push(`job "${SCAN_JOB}" does not call image-scan.yml pinned by commit`);
    }
    if (!scan.some((line) => line.trim() === SCAN_IMAGE.trim())) {
      problems.push(`job "${SCAN_JOB}" does not scan the digest that build pushed`);
    }
  }
  if (deploy === null) {
    problems.push(`job "${DEPLOY_JOB}" is missing`);
  } else {
    if (!deploy.some((line) => line.trim() === DEPLOY_NEEDS)) {
      problems.push(`job "${DEPLOY_JOB}" does not need ${SCAN_JOB}`);
    }
    if (!deploy.some((line) => line.trim() === DEPLOY_IF)) {
      problems.push(`job "${DEPLOY_JOB}" does not require ${SCAN_JOB} to succeed`);
    }
  }
  return problems;
}

// The workflow with one line replaced, for the sabotage cases. Throws when the line is
// absent, so a stale search cannot pass vacuously.
function replaced(source: string, from: string, to: string): string {
  if (!source.includes(from)) throw new Error(`sabotage target not found: ${from}`);
  return source.replace(from, to);
}

const workflow = readRepoFile(WORKFLOW_PATH);

describe('website image scan gates the attest and deploy job', () => {
  it('the workflow has the scan gate in place', () => {
    expect(scanGateProblems(workflow)).toEqual([]);
  });

  it('is red when deploy no longer needs scan', () => {
    const sabotaged = replaced(workflow, DEPLOY_NEEDS, 'needs: [build]');
    expect(scanGateProblems(sabotaged).join('\n')).toContain(`"${DEPLOY_JOB}" does not need`);
  });

  it('is red when deploy no longer requires scan to succeed', () => {
    const sabotaged = replaced(workflow, DEPLOY_IF, "if: ${{ !cancelled() }}");
    expect(scanGateProblems(sabotaged).join('\n')).toContain('does not require');
  });

  it('is red when scan checks a digest other than the one build pushed', () => {
    const sabotaged = replaced(
      workflow,
      SCAN_IMAGE,
      'image: ghcr.io/branchleft/website:latest'
    );
    expect(scanGateProblems(sabotaged).join('\n')).toContain('does not scan the digest');
  });
});

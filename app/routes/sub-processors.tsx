import * as React from 'react';
import { LegalSection } from '../components/LegalSection';
import { buildMeta } from '../lib/meta';
import {
  formatRegisterUpdated,
  SUBPROCESSORS,
  type Stated,
  type SubProcessor,
} from '../lib/subprocessors';

export function meta() {
  return [
    ...buildMeta({
      title: 'Sub-processors — branchLeft',
      description: 'The sub-processors branchLeft uses to process personal data.',
      path: '/sub-processors',
    }),
    // Unlisted until the owner links the page: kept out of search results.
    { name: 'robots', content: 'noindex' },
  ];
}

function LocationValue({ location }: { location: Stated }): React.JSX.Element {
  return location.state === 'stated' ? <>{location.text}</> : <>Being confirmed</>;
}

function SubProcessorSection({ entry }: { entry: SubProcessor }): React.JSX.Element {
  return (
    <LegalSection id={entry.id} title={entry.name}>
      <p>
        <strong>What it does:</strong> {entry.purpose}
      </p>
      <p>
        <strong>Personal data:</strong> {entry.data}
      </p>
      <p>
        <strong>Where:</strong> <LocationValue location={entry.location} />
      </p>
      {entry.notes.map((note) => (
        <p key={note}>{note}</p>
      ))}
    </LegalSection>
  );
}

export default function SubProcessors(): React.JSX.Element {
  return (
    <main className="long-form legal-page">
      <header>
        <h1>Sub-processors</h1>
        <p className="eyebrow legal-page__meta">Last updated: {formatRegisterUpdated()}</p>
      </header>

      {SUBPROCESSORS.map((entry) => (
        <SubProcessorSection key={entry.id} entry={entry} />
      ))}
    </main>
  );
}

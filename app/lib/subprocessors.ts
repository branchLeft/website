/**
 * The public sub-processor list for /sub-processors.
 *
 * Source: the sub-processor register, `registers/subprocessors.yaml` in
 * branchLeft/ghost-platform-docs, version 2, updated 2026-12-16 (read from
 * origin/main). Change a fact in the register first, then here, and raise
 * the version below to match.
 *
 * Deliberately not listed: Stripe (a tenant's own payment provider, not a
 * branchLeft sub-processor) and Healthchecks.io (excluded until the owner
 * confirms its Article 28 status).
 */

export const REGISTER_UPDATED = { year: 2026, month: 12, day: 16 } as const;

/** A field the register states, or one whose owner confirmation is still open. */
export type Stated =
  { readonly state: 'stated'; readonly text: string } | { readonly state: 'being-confirmed' };

export const BEING_CONFIRMED: Stated = { state: 'being-confirmed' };

export function stated(text: string): Stated {
  return { state: 'stated', text };
}

export interface SubProcessor {
  /** Anchor and React key. Unique across the list. */
  readonly id: string;
  /** The supplier's name as the register gives it. */
  readonly name: string;
  /** What the supplier does for branchLeft. */
  readonly purpose: string;
  /** The personal data it handles. */
  readonly data: string;
  /** Country or region where it processes that data. */
  readonly location: Stated;
  /** Further register statements a reader needs beside the fields above. */
  readonly notes: readonly string[];
}

export const SUBPROCESSORS: readonly SubProcessor[] = [
  {
    id: 'hetzner-online-gmbh',
    name: 'Hetzner Online GmbH',
    purpose:
      'Hosting for branchLeft services: Ghost instances, the database, media object storage, and the outbound-mail delivery host.',
    data: 'Data held in the Ghost instances and database, media files, and outbound mail while it is delivered.',
    location: stated('Germany (data centres in Germany)'),
    notes: ['No international transfer applies to this hosting.'],
  },
  {
    id: 'ovhcloud',
    name: 'OVHcloud',
    purpose:
      'Planned: object storage for the second copy of backups, held off the primary host, and branchLeft document storage. The storage has not been set up yet.',
    data: 'Once in use: encrypted database dumps, copies of media files, and branchLeft document storage.',
    location: stated('London, United Kingdom'),
    notes: [
      'Transfer basis for sending EU-hosted data to this UK location: being confirmed.',
      "An unresolved Ontario production-order ruling against OVHcloud's French parent is a standing data-sovereignty risk against this same account, for as long as OVHcloud's pending appeal has not succeeded.",
    ],
  },
  {
    id: 'sweego',
    name: 'Sweego',
    purpose:
      "Outbound email provider for Ghost's transactional and newsletter email, for a tenant that chooses it.",
    data: 'Message data for the transactional and newsletter email sent through it.',
    location: BEING_CONFIRMED,
    notes: ['How long Sweego keeps message data: being confirmed.'],
  },
];

/** The required string fields of a listed entry that are empty or missing. */
export function missingFields(entry: SubProcessor): string[] {
  const missing: string[] = [];
  if (!entry.id.trim()) missing.push('id');
  if (!entry.name.trim()) missing.push('name');
  if (!entry.purpose.trim()) missing.push('purpose');
  if (!entry.data.trim()) missing.push('data');
  if (entry.location.state === 'stated' && !entry.location.text.trim()) missing.push('location');
  if (!Array.isArray(entry.notes)) missing.push('notes');
  return missing;
}

const MONTHS = [
  'January',
  'February',
  'March',
  'April',
  'May',
  'June',
  'July',
  'August',
  'September',
  'October',
  'November',
  'December',
];

/** The register's update date as shown on the page, for example 16 December 2026. */
export function formatRegisterUpdated(): string {
  const { day, month, year } = REGISTER_UPDATED;
  return `${day} ${MONTHS[month - 1]} ${year}`;
}

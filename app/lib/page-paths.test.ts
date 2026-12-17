import { describe, expect, it } from 'vitest';
import routes from '../routes';
import { PAGE_PATHS } from './page-paths';

// Routes deliberately excluded from PAGE_PATHS/the sitemap: resource routes
// (see page-paths.ts's module comment), the catch-all 404, and old addresses
// that only redirect (routes/moved.tsx).
const RESOURCE_ROUTE_PATHS = new Set([
  'logo.svg',
  'sitemap.xml',
  'theme',
  '*',
  'solutions/local-news',
  'solutions/affordable-websites',
]);

// Real pages kept out of the sitemap on purpose. /sub-processors is noindex and
// unlinked until the owner links it; add it to PAGE_PATHS only then.
const UNLISTED_PATHS = new Set(['sub-processors']);

function routeConfigPaths(): string[] {
  return routes
    .map((r) => r.path)
    .filter(
      (path): path is string =>
        typeof path === 'string' && !RESOURCE_ROUTE_PATHS.has(path) && !UNLISTED_PATHS.has(path)
    )
    .map((path) => `/${path}`);
}

describe('PAGE_PATHS vs app/routes.ts', () => {
  it('lists every indexable route in routes.ts, and nothing extra', () => {
    const fromRoutes = new Set(routeConfigPaths());
    // The index route has no `path` in RouteConfig — it's always `/`.
    fromRoutes.add('/');

    expect(new Set(PAGE_PATHS)).toEqual(fromRoutes);
  });
});

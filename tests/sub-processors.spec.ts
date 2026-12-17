import { expect, test } from '@playwright/test';
import { checkA11y } from './a11y';

test('renders the sub-processor list and passes a11y', async ({ page }) => {
  await page.goto('/sub-processors');
  await expect(page.getByRole('heading', { level: 1, name: 'Sub-processors' })).toBeVisible();
  await expect(page.getByRole('heading', { level: 2, name: 'OVHcloud' })).toBeVisible();
  await expect(page.getByText('Being confirmed').first()).toBeVisible();
  await checkA11y(page);
});

test('is marked noindex and is not in the sitemap', async ({ page, request }) => {
  await page.goto('/sub-processors');
  await expect(page.locator('meta[name="robots"]')).toHaveAttribute('content', 'noindex');

  const sitemap = await (await request.get('/sitemap.xml')).text();
  expect(sitemap).not.toContain('/sub-processors');
});

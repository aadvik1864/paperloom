import { test, expect } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';

const unavailable = { message: "Paperloom's data services are temporarily unavailable. Please try again shortly.", code: 'service_unavailable' };

test('the website stays navigable and explains unavailable data services', async ({ page }) => {
  await page.route('**/api/**', route => route.fulfill({ status: 503, json: unavailable }));
  await page.goto('/');
  await expect(page.getByRole('heading', { name: 'Good research deserves to be read.' })).toBeVisible();
  await expect(page.getByRole('status')).toContainText('Some features are temporarily unavailable');
  await expect(page.getByRole('heading', { name: 'The library couldn’t load' })).toBeVisible();
  await page.getByRole('link', { name: 'About', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'About Paperloom', exact: true })).toBeVisible();
  await page.getByRole('link', { name: 'Sign in', exact: true }).click();
  await page.getByLabel('Profile Name', { exact: true }).fill('Unavailable test profile');
  await page.getByLabel('Password', { exact: true }).fill('Unused-test-password');
  await page.getByRole('button', { name: 'Sign In', exact: true }).click();
  await expect(page.getByRole('alert')).toContainText(unavailable.message);
  await expect(page.getByRole('heading', { name: 'Welcome', exact: true })).toBeVisible();
});

test('visitors can retry when data services recover', async ({ page }) => {
  let restored = false;
  await page.route('**/api/**', route => route.fulfill(restored
    ? { json: { papers: [], blogs: [], categories: [], page: 1, pages: 1, total: 0 } }
    : { status: 503, json: unavailable }));
  await page.goto('/');
  await expect(page.getByRole('status')).toBeVisible();
  restored = true;
  await page.getByRole('button', { name: 'Check again', exact: true }).click();
  await expect(page.getByRole('status')).toHaveCount(0);
  await page.getByRole('button', { name: 'Try again', exact: true }).first().click();
  await expect(page.getByRole('heading', { name: 'The next chapter starts with you' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'The library couldn’t load' })).toHaveCount(0);
});

test('the unavailable notice is accessible on mobile', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.route('**/api/**', route => route.fulfill({ status: 503, json: unavailable }));
  await page.goto('/');
  await expect(page.getByRole('status')).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  const accessibility = await new AxeBuilder({ page }).analyze();
  expect(accessibility.violations.map(violation => ({
    id: violation.id,
    nodes: violation.nodes.map(node => ({ target: node.target, summary: node.failureSummary })),
  }))).toEqual([]);
});
